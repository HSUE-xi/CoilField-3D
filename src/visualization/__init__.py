"""Pure Plotly figures and reusable simulation setup for the B-group UI."""

from .plots import plot_field_3d, plot_slice
from .simulation import SimulationSettings, compute_simulation, export_html

__all__ = ["plot_field_3d", "plot_slice", "SimulationSettings",
           "compute_simulation", "export_html"]
