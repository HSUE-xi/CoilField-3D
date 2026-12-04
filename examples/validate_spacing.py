"""Reproduce the default three-dimensional study and sensitivity experiments."""

import csv
from dataclasses import replace
from pathlib import Path

import numpy as np

from src.optimization import (StudySettings, optimize_spacing, run_spacing_study,
                               sample_sphere, study_files)


def confirm_candidates(output):
    rows = []
    for sphere_ratio in (0.2, 0.3):
        points = sample_sphere(0.1*sphere_ratio, 21)
        result = optimize_spacing(radius_m=0.1, current_A=1, turns=100, points=points,
                                   ratios=np.array([0.996, 0.998, 1.0, 1.002]), segments=720)
        rows.extend({"sphere_radius_ratio": sphere_ratio, "grid_n": 21, **row}
                    for row in result["rows"])
        print(f"confirmation a/R={sphere_ratio}: best tested d/R={result['best_ratio']:.6f}",
              flush=True)
    with (output / "spacing_confirmation.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    base = StudySettings()
    variants = [("default", base),
                ("segments_90", replace(base, segments=90)),
                ("segments_180", replace(base, segments=180)),
                ("segments_720", replace(base, segments=720)),
                ("grid_21", replace(base, grid_n=21)),
                ("sphere_0.1R", replace(base, sphere_radius_ratio=0.1)),
                ("sphere_0.3R", replace(base, sphere_radius_ratio=0.3))]
    output = Path("results")
    output.mkdir(exist_ok=True)
    rows = []
    for name, settings in variants:
        study = run_spacing_study(settings)
        if name == "default":
            for filename, content in study_files(study, settings).items():
                (output / filename).write_text(content, encoding="utf-8", newline="")
        best, baseline = study["best"], study["helmholtz"]
        if not (0.9 <= best["ratio"] <= 1.1 and best["u_rms"] <= baseline["u_rms"]):
            raise RuntimeError("Unexpected default-region spacing result")
        rows.append({"experiment": name, "sphere_radius_ratio": settings.sphere_radius_ratio,
                     "grid_n": settings.grid_n, "sample_count": len(study["points"]),
                     "segments": settings.segments, "best_ratio": best["ratio"],
                     "best_u_rms": best["u_rms"], "helmholtz_u_rms": baseline["u_rms"],
                     "improvement_percent": study["improvement_percent"],
                     "scan_runtime_s": sum(r["runtime_s"] for phase in ("coarse", "fine")
                                           for r in study[phase]["rows"])})
        print(f"{name}: points={len(study['points'])}, best d/R={best['ratio']:.6f}, "
              f"u_rms={best['u_rms']:.9e}, baseline={baseline['u_rms']:.9e}", flush=True)
    with (output / "spacing_sensitivity.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    confirm_candidates(output)
    print("Spacing validation: PASS", flush=True)


if __name__ == "__main__":
    main()
