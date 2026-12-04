"""Static magnetic fields of circular coils parallel to the XY plane."""

from .model import Coil
from .solver import MU0, calculate_field

__all__ = ["Coil", "MU0", "calculate_field"]
