"""Coarse/fine scans, independent Helmholtz baseline, and portable exports."""

import csv
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from io import BytesIO, StringIO
import json
import platform
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np

from src.physics import Coil
from src.physics.model import finite_scalar, integer_at_least
from .core import optimize_spacing, sample_sphere


@dataclass(frozen=True)
class StudySettings:
    radius_m: float = 0.1
    current_A: float = 1.0
    turns: int = 100
    sphere_radius_ratio: float = 0.2
    grid_n: int = 11
    ratio_min: float = 0.5
    ratio_max: float = 1.5
    coarse_step: float = 0.02
    fine_step: float = 0.002
    fine_half_width: float = 0.02
    segments: int = 360
    exclusion_m: float = 1e-4

    def __post_init__(self):
        coil = Coil(self.radius_m, self.current_A, self.turns, (0, 0, 0))
        for key in ("radius_m", "current_A", "turns"):
            object.__setattr__(self, key, getattr(coil, key))
        if self.current_A <= 0:
            raise ValueError("current_A must be > 0")
        for key in ("sphere_radius_ratio", "ratio_min", "ratio_max", "coarse_step",
                    "fine_step", "fine_half_width", "exclusion_m"):
            value = finite_scalar(getattr(self, key), key)
            if value <= 0:
                raise ValueError(f"{key} must be > 0")
            object.__setattr__(self, key, value)
        if self.ratio_min >= self.ratio_max:
            raise ValueError("ratio_min must be smaller than ratio_max")
        if (self.fine_step > self.coarse_step or self.fine_step < 1e-6
                or self.coarse_step > (self.ratio_max-self.ratio_min)*(1+1e-12)):
            raise ValueError("scan steps are outside the valid range")
        # Bound interactive workload; the lower-level scan API is not restricted.
        if ((self.ratio_max-self.ratio_min)/self.coarse_step > 200
                or 2*self.fine_half_width/self.fine_step > 200):
            raise ValueError("scan exceeds the interactive candidate limit")
        for key, lower, upper in (("grid_n", 3, 31), ("segments", 16, 1440)):
            value = integer_at_least(getattr(self, key), key, lower)
            if value > upper or (key == "grid_n" and value % 2 == 0):
                raise ValueError(f"{key} is outside study limits")
            object.__setattr__(self, key, value)
        if not np.isfinite(self.sphere_radius_ratio*self.radius_m):
            raise ValueError("sphere radius exceeds the numerical range")


def _interval(lower, upper, step, include=()):
    count = int(np.floor((upper-lower)/step+1e-10))
    values = [lower+i*step for i in range(count+1)] + [upper]
    values.extend(value for value in include if lower <= value <= upper)
    # Ratios are recorded to 12 decimal places; UI steps are at least 1e-6.
    return np.unique(np.round(values, 12))


def run_spacing_study(settings: StudySettings) -> dict:
    points = sample_sphere(settings.radius_m*settings.sphere_radius_ratio, settings.grid_n)
    common = dict(radius_m=settings.radius_m, current_A=settings.current_A,
                  turns=settings.turns, points=points, segments=settings.segments,
                  exclusion_m=settings.exclusion_m)
    coarse_ratios = _interval(settings.ratio_min, settings.ratio_max,
                              settings.coarse_step, include=(1.0,))
    coarse = optimize_spacing(**common, ratios=coarse_ratios)
    fine_ratios = _interval(max(settings.ratio_min, coarse["best_ratio"]-settings.fine_half_width),
                            min(settings.ratio_max, coarse["best_ratio"]+settings.fine_half_width),
                            settings.fine_step, include=(coarse["best_ratio"], 1.0))
    fine = optimize_spacing(**common, ratios=fine_ratios)
    by_ratio = {row["ratio"]: row for row in coarse["rows"]+fine["rows"]}
    rows = [by_ratio[key] for key in sorted(by_ratio)]
    best = min(rows, key=lambda row: (row["u_rms"], row["ratio"]))
    helmholtz = by_ratio.get(1.0)
    if helmholtz is None:
        helmholtz = optimize_spacing(**common, ratios=np.array([1.0]))["rows"][0]
    improvement = (100*(helmholtz["u_rms"]-best["u_rms"])/helmholtz["u_rms"]
                   if helmholtz["u_rms"] > 0 else None)
    return {"points": points, "coarse": coarse, "fine": fine, "rows": rows,
            "best": best, "helmholtz": helmholtz, "improvement_percent": improvement,
            "boundary_best": best["ratio"] in (settings.ratio_min, settings.ratio_max),
            "baseline_in_range": settings.ratio_min <= 1 <= settings.ratio_max}


def _csv(rows):
    handle = StringIO(newline="")
    writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    return handle.getvalue()


def study_files(study: dict, settings: StudySettings) -> dict[str, str]:
    """Export only scientific settings/data; never serialize the host environment."""
    comparison = [{"configuration": label, **study[key]}
                  for label, key in (("helmholtz", "helmholtz"), ("best_scanned", "best"))]
    points = [dict(zip(("x_m", "y_m", "z_m"), row.tolist())) for row in study["points"]]
    parameters = {"settings": asdict(settings), "sample_count": len(points),
                  "sampling": "integer_grid_closed_ball_equal_weights_ij",
                  "ratio_decimal_places": 12, "min_mean_T": 1e-12,
                  "best": study["best"], "helmholtz": study["helmholtz"],
                  "boundary_best": study["boundary_best"],
                  "baseline_in_range": study["baseline_in_range"],
                  "improvement_percent": study["improvement_percent"],
                  "python_version": platform.python_version(), "numpy_version": np.__version__,
                  "generated_at": datetime.now(timezone(timedelta(hours=8))).isoformat(),
                  "algorithm": "fixed_ball_coarse_fine_spacing_v1"}
    return {"spacing_coarse.csv": _csv(study["coarse"]["rows"]),
            "spacing_fine.csv": _csv(study["fine"]["rows"]),
            "spacing_comparison.csv": _csv(comparison),
            "spacing_points.csv": _csv(points),
            "spacing_parameters.json": json.dumps(parameters, indent=2, allow_nan=False)+"\n"}


def study_zip(study: dict, settings: StudySettings) -> bytes:
    buffer = BytesIO()
    with ZipFile(buffer, "w", compression=ZIP_DEFLATED) as archive:
        for name, content in study_files(study, settings).items():
            archive.writestr(name, content.encode("utf-8"))
    return buffer.getvalue()
