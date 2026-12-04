"""Like-for-like plots of the search and its Helmholtz reference."""

import numpy as np
import plotly.graph_objects as go

from src.physics import Coil, calculate_field
from src.visualization import plot_slice


def plot_spacing_scan(study):
    figure = go.Figure()
    for phase, label, color in (("coarse", "粗掃", "#64748b"),
                                ("fine", "細掃", "#2563eb")):
        rows = study[phase]["rows"]
        figure.add_trace(go.Scatter(x=[r["ratio"] for r in rows],
                                    y=[100*r["u_rms"] for r in rows],
                                    mode="lines+markers", name=label, line=dict(color=color)))
    for key, name, color in (("helmholtz", "亥姆霍茲 d/R=1", "#f97316"),
                              ("best", "掃描最佳候選", "#16a34a")):
        row = study[key]
        figure.add_trace(go.Scatter(x=[row["ratio"]], y=[100*row["u_rms"]],
                                    mode="markers", name=name,
                                    marker=dict(size=12, color=color, symbol="diamond")))
    figure.update_layout(template="plotly_white", title="固定三維球域的間距掃描",
                          xaxis_title="d/R（無因次）", yaxis_title="向量 RMS 不均勻度（%）",
                          legend=dict(orientation="h"), height=430)
    return figure


def comparison_slices(study, settings):
    """Same XZ grid, precision and color scale; circle marks the target ball."""
    radius = settings.radius_m*settings.sphere_radius_ratio
    axis = np.linspace(-radius, radius, 41)
    x, z = np.meshgrid(axis, axis, indexing="xy")
    points = np.column_stack((x.ravel(), np.zeros(x.size), z.ravel()))
    figures = {}
    maximum = 0.0
    minimum = np.inf
    for key, label in (("helmholtz", "亥姆霍茲配置"), ("best", "最佳掃描配置")):
        row = study[key]
        spacing = row["spacing_m"]
        coils = [Coil(settings.radius_m, settings.current_A, settings.turns,
                      (0, 0, sign*spacing/2)) for sign in (-1, 1)]
        field = calculate_field(points, coils, segments=settings.segments,
                                exclusion_m=settings.exclusion_m)
        finite = np.isfinite(field).all(axis=1)
        if np.any(finite):
            values = np.linalg.norm(field[finite], axis=1)*1e6
            maximum = max(maximum, float(values.max()))
            minimum = min(minimum, float(values.min()))
        figure = plot_slice(points, field, plane="xz", coordinate_m=0)
        figure.update_layout(title=f"{label}｜d/R={row['ratio']:g}")
        figure.add_shape(type="circle", x0=-radius, x1=radius, y0=-radius, y1=radius,
                          line=dict(color="#f97316", width=2, dash="dash"))
        figures[label] = figure
    if not np.isfinite(minimum) or maximum == 0:
        minimum, maximum = 0.0, 1.0
    elif minimum == maximum:
        padding = max(maximum*1e-6, 1e-9)
        minimum, maximum = max(0.0, minimum-padding), maximum+padding
    for figure in figures.values():
        figure.update_traces(zmin=minimum, zmax=maximum, selector=dict(type="heatmap"))
    return figures
