"""SI-only numerical APIs; no plotting, caching, or implicit point removal."""

from time import perf_counter

import numpy as np

from src.physics import Coil, calculate_field
from src.physics.model import finite_scalar, integer_at_least


def _array(values, name, columns=None):
    try:
        if np.iscomplexobj(values):
            raise ValueError("complex data")
        result = np.asarray(values, dtype=np.float64)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError(f"{name} must contain finite real numbers") from exc
    if (not result.size or not np.isfinite(result).all()
            or (columns is not None and (result.ndim != 2 or result.shape[1] != columns))):
        raise ValueError(f"{name} must be nonempty, finite and have the required shape")
    return result


def sample_sphere(radius_m: float, grid_n: int = 11) -> np.ndarray:
    """Return lexicographic (x,y,z) grid points inside a centered closed ball.

    The inclusion test uses integer grid coordinates, avoiding arbitrary
    floating tolerances at the sphere boundary. All retained points have equal
    weights; this is not an exact volume quadrature rule.
    """
    radius_m = finite_scalar(radius_m, "radius_m")
    grid_n = integer_at_least(grid_n, "grid_n", 3)
    if radius_m <= 0:
        raise ValueError("radius_m must be > 0")
    if grid_n % 2 == 0:
        raise ValueError("grid_n must be odd")
    half = grid_n // 2
    axis = np.arange(-half, half+1, dtype=np.int64)
    indices = np.stack(np.meshgrid(axis, axis, axis, indexing="ij"), axis=-1).reshape(-1, 3)
    inside = np.sum(indices*indices, axis=1) <= half*half
    step = radius_m / half
    if step == 0:
        raise ValueError("radius_m and grid_n exceed the numerical range")
    return indices[inside].astype(np.float64) * step


def evaluate_uniformity(B: np.ndarray, *, min_mean_T=1e-12) -> dict:
    """Vector RMS and maximum deviations relative to the mean field norm."""
    field = _array(B, "B", columns=3)
    threshold = finite_scalar(min_mean_T, "min_mean_T")
    if threshold <= 0:
        raise ValueError("min_mean_T must be > 0")
    scale = float(np.max(np.abs(field)))
    if scale == 0:
        raise ValueError("mean field must exceed min_mean_T")
    try:
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            normalized = field / scale
            # Center the sum for exact constant-field zeros and better stability.
            mean = normalized[0] + np.mean(normalized-normalized[0], axis=0)
            mean_norm = float(np.linalg.norm(mean))
            magnitude = scale * mean_norm
            if not np.isfinite(magnitude) or magnitude <= threshold:
                raise ValueError("mean field must be finite and exceed min_mean_T")
            deviations = np.linalg.norm(normalized-mean, axis=1)
            return {"mean_B_T": (mean*scale).tolist(), "mean_norm_T": magnitude,
                    "u_rms": float(np.sqrt(np.mean(deviations**2))/mean_norm),
                    "u_max": float(deviations.max()/mean_norm), "sample_count": len(field)}
    except FloatingPointError as exc:
        raise ValueError("B exceeds the numerical range") from exc


def optimize_spacing(*, radius_m: float, current_A: float, turns: int,
                     points: np.ndarray, ratios: np.ndarray, segments=360,
                     exclusion_m=1e-4) -> dict:
    """Evaluate ordered positive d/R candidates on exactly the same SI points."""
    template = Coil(radius_m, current_A, turns, (0, 0, 0))
    if template.current_A <= 0:
        raise ValueError("current_A must be > 0 for spacing optimization")
    points = _array(points, "points", columns=3)
    ratios = _array(ratios, "ratios")
    if (ratios.ndim != 1 or np.any(ratios <= 0)
            or np.any(ratios[1:] <= ratios[:-1])):
        raise ValueError("ratios must be a positive, strictly increasing one-dimensional array")
    segments = integer_at_least(segments, "segments", 16)
    exclusion_m = finite_scalar(exclusion_m, "exclusion_m")
    if exclusion_m <= 0:
        raise ValueError("exclusion_m must be > 0")
    rows = []
    for candidate in ratios:
        ratio = float(candidate)
        start = perf_counter()
        try:
            spacing = template.radius_m * ratio
            if not np.isfinite(spacing):
                raise ValueError("spacing_m exceeds the numerical range")
            coils = [Coil(template.radius_m, template.current_A, template.turns,
                          (0, 0, sign*spacing/2)) for sign in (-1, 1)]
            field = calculate_field(points, coils, segments=segments, exclusion_m=exclusion_m)
            metrics = evaluate_uniformity(field)
        except ValueError as exc:
            raise ValueError(f"ratio={ratio:g}: {exc}") from exc
        elapsed = perf_counter()-start
        mean = metrics["mean_B_T"]
        rows.append({"ratio": ratio, "spacing_m": spacing,
                     "u_rms": metrics["u_rms"], "u_max": metrics["u_max"],
                     "mean_Bx_T": mean[0], "mean_By_T": mean[1], "mean_Bz_T": mean[2],
                     "mean_norm_T": metrics["mean_norm_T"],
                     "sample_count": metrics["sample_count"], "segments": segments,
                     "runtime_s": elapsed})
    best = min(rows, key=lambda row: (row["u_rms"], row["ratio"]))
    return {"best_ratio": best["ratio"], "best_spacing_m": best["spacing_m"],
            "best_u_rms": best["u_rms"],
            "boundary_best": best["ratio"] in (rows[0]["ratio"], rows[-1]["ratio"]),
            "rows": rows}
