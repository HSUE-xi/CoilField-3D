"""Validated, immutable coil parameters in SI units."""

from dataclasses import dataclass
from numbers import Integral, Real

import numpy as np


def finite_scalar(value, name: str) -> float:
    """Accept finite real scalars, rejecting booleans and complex numbers."""
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a finite real number")
    try:
        result = float(value)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError(f"{name} must be a finite real number") from exc
    if not np.isfinite(result):
        raise ValueError(f"{name} must be finite")
    return result


def integer_at_least(value, name: str, minimum: int) -> int:
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Integral):
        raise ValueError(f"{name} must be an integer >= {minimum}")
    if value < minimum:
        raise ValueError(f"{name} must be an integer >= {minimum}")
    return int(value)


@dataclass(frozen=True)
class Coil:
    """Thin circular coil; positive current is CCW when viewed from +z.

    Turns are coincident ideal loops, not a finite-width winding. Geometry is
    parallel to the XY plane and center_m is measured in metres.
    """

    radius_m: float
    current_A: float
    turns: int
    center_m: tuple[float, float, float]

    def __post_init__(self):
        radius = finite_scalar(self.radius_m, "radius_m")
        if radius <= 0:
            raise ValueError("radius_m must be > 0")
        current = finite_scalar(self.current_A, "current_A")
        turns = integer_at_least(self.turns, "turns", 1)
        try:
            center = tuple(self.center_m)
        except TypeError as exc:
            raise ValueError("center_m must contain three finite numbers") from exc
        if len(center) != 3:
            raise ValueError("center_m must contain three finite numbers")
        center = tuple(finite_scalar(v, "center_m") for v in center)
        object.__setattr__(self, "radius_m", radius)
        object.__setattr__(self, "current_A", current)
        object.__setattr__(self, "turns", turns)
        object.__setattr__(self, "center_m", center)
