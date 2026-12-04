"""Biot-Savart integration using closed polygon chord midpoints."""

import numpy as np

from .model import Coil, finite_scalar, integer_at_least

# Teaching approximation specified by the project, in H/m.
MU0 = 4.0 * np.pi * 1e-7


def _points_array(points) -> np.ndarray:
    try:
        if np.iscomplexobj(points):
            raise ValueError("points must be real")
        result = np.asarray(points, dtype=np.float64)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("points must be a finite real array of shape (P, 3)") from exc
    # Accept [] as an empty batch as well as an explicit (0, 3) array.
    if result.shape == (0,):
        result = result.reshape(0, 3)
    if result.ndim != 2 or result.shape[1] != 3:
        raise ValueError("points must have shape (P, 3)")
    if not np.isfinite(result).all():
        raise ValueError("points must contain only finite numbers")
    return result


def _add_coil(field, points, coil, segments, exclusion_m, chunk_size):
    # Work relative to the coil center, keeping geometry independent of its
    # translation. roll explicitly closes the final chord to the first vertex.
    angles = 2.0 * np.pi * np.arange(segments) / segments
    vertices = coil.radius_m * np.column_stack(
        (np.cos(angles), np.sin(angles), np.zeros(segments))
    )
    dl = np.roll(vertices, -1, axis=0) - vertices
    midpoints = vertices + 0.5 * dl
    lengths_sq = np.einsum("ij,ij->i", dl, dl)
    if np.any(lengths_sq <= 0):
        raise ValueError("radius_m and segments produce unresolvable chords")
    coefficient = (MU0 / (4.0 * np.pi)) * coil.current_A * coil.turns
    if not np.isfinite(coefficient):
        raise ValueError("current_A and turns exceed the numerical range")

    for start in range(0, len(points), chunk_size):
        stop = min(start + chunk_size, len(points))
        local = points[start:stop] - np.asarray(coil.center_m)
        block = field[start:stop]

        # Closest point on each finite chord (not just its midpoint).
        from_start = local[:, None, :] - vertices[None, :, :]
        t = np.einsum("psj,sj->ps", from_start, dl) / lengths_sq
        t = np.clip(t, 0.0, 1.0)
        closest = from_start - t[:, :, None] * dl[None, :, :]
        near = np.any(np.linalg.norm(closest, axis=2) <= exclusion_m, axis=1)
        block[near] = np.nan

        # A point invalid for any earlier coil stays invalid for the sum.
        valid = ~near & np.isfinite(block).all(axis=1)
        if not np.any(valid):
            continue
        displacement = local[valid, None, :] - midpoints[None, :, :]
        distance = np.linalg.norm(displacement, axis=2)
        cross = np.cross(dl[None, :, :], displacement)
        contribution = np.sum(cross / distance[:, :, None] ** 3, axis=1)
        block[valid] += coefficient * contribution


def calculate_field(
    points, coils, *, segments=360, exclusion_m=1e-4, chunk_size=256
) -> np.ndarray:
    """Return Bx, By, Bz in teslas for an ordered batch of SI positions.

    All coils are parallel to XY. The output is float64 with shape (P, 3).
    Points within exclusion_m of any active coil's polygonal chord are NaN
    in all three components. Zero-current coils do not exclude points.
    Invalid input raises ValueError; no input arrays are modified.
    """
    points = _points_array(points)
    segments = integer_at_least(segments, "segments", 16)
    chunk_size = integer_at_least(chunk_size, "chunk_size", 1)
    exclusion_m = finite_scalar(exclusion_m, "exclusion_m")
    if exclusion_m <= 0:
        raise ValueError("exclusion_m must be > 0")
    try:
        coils = tuple(coils)
    except TypeError as exc:
        raise ValueError("coils must be a sequence of Coil objects") from exc
    if not all(isinstance(coil, Coil) for coil in coils):
        raise ValueError("coils must contain only Coil objects")
    field = np.zeros(points.shape, dtype=np.float64)
    if not len(points):
        return field
    try:
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            for coil in coils:
                if coil.current_A != 0:
                    _add_coil(field, points, coil, segments, exclusion_m, chunk_size)
    except (FloatingPointError, OverflowError) as exc:
        raise ValueError("points or coil parameters exceed the numerical range") from exc
    return field
