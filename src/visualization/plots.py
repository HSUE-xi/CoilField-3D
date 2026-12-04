"""Render supplied SI fields without solving or writing files."""

from numbers import Real

import numpy as np
import plotly.graph_objects as go

from src.physics import Coil

_PLANES = {"xy": (0, 1, 2), "xz": (0, 2, 1), "yz": (1, 2, 0)}
_AXES = ("x", "y", "z")


def _arrays(points, B):
    try:
        if np.iscomplexobj(points) or np.iscomplexobj(B):
            raise ValueError("complex values are not supported")
        points = np.asarray(points, dtype=np.float64)
        field = np.asarray(B, dtype=np.float64)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError("points and B must be real arrays of shape (P, 3)") from exc
    if points.ndim != 2 or points.shape[1] != 3 or field.shape != points.shape:
        raise ValueError("points and B must have the same shape (P, 3)")
    if not np.isfinite(points).all():
        raise ValueError("points must be finite")
    return points, field


def plot_field_3d(points, B, coils) -> go.Figure:
    """Normalized direction cones and separate magnitude-colored sample dots."""
    points, field = _arrays(points, B)
    try:
        coils = tuple(coils)
    except TypeError as exc:
        raise ValueError("coils must be a sequence of Coil objects") from exc
    if not all(isinstance(c, Coil) for c in coils):
        raise ValueError("coils must contain only Coil objects")
    valid = np.isfinite(field).all(axis=1)
    positions, values = points[valid], field[valid]
    magnitude = np.hypot(np.hypot(values[:, 0], values[:, 1]), values[:, 2])
    fig = go.Figure()
    if len(positions):
        fig.add_trace(go.Scatter3d(
            x=positions[:, 0], y=positions[:, 1], z=positions[:, 2],
            mode="markers", name="磁場強度", customdata=values * 1e6,
            marker=dict(size=3, color=magnitude * 1e6, colorscale="Viridis",
                        cmin=0, cmax=float(magnitude.max()*1e6) or 1,
                        colorbar=dict(title="|B| (μT)", thickness=14)),
            hovertemplate="x=%{x:.4g} m<br>y=%{y:.4g} m<br>z=%{z:.4g} m"
                          "<br>Bx=%{customdata[0]:.4g} μT"
                          "<br>By=%{customdata[1]:.4g} μT"
                          "<br>Bz=%{customdata[2]:.4g} μT<extra></extra>",
        ))
        nonzero = magnitude > 0
        if np.any(nonzero):
            spacings = []
            for axis in range(3):
                steps = np.diff(np.unique(points[:, axis]))
                spacings.extend(steps[steps > 1e-12])
            arrow_length = 0.6 * min(spacings) if spacings else (
                0.1 * max((c.radius_m for c in coils), default=0.1)
            )
            directions = values[nonzero] / magnitude[nonzero, None] * arrow_length
            locations = positions[nonzero]
            fig.add_trace(go.Cone(
                x=locations[:, 0], y=locations[:, 1], z=locations[:, 2],
                u=directions[:, 0], v=directions[:, 1], w=directions[:, 2],
                anchor="tail", sizemode="raw", sizeref=1, showscale=False,
                colorscale=[[0, "#2563eb"], [1, "#2563eb"]],
                name="正規化方向", hoverinfo="skip",
            ))
    angles = np.linspace(0, 2*np.pi, 181)
    for index, coil in enumerate(coils, 1):
        x, y, z = coil.center_m
        color = "#f97316" if coil.current_A >= 0 else "#db2777"
        fig.add_trace(go.Scatter3d(
            x=x+coil.radius_m*np.cos(angles), y=y+coil.radius_m*np.sin(angles),
            z=np.full_like(angles, z), mode="lines", name=f"線圈 {index}",
            line=dict(color=color, width=6),
            hovertemplate=f"線圈 {index}<br>I={coil.current_A:g} A"
                          f"<br>N={coil.turns}<extra></extra>",
        ))
    invalid = len(points) - int(valid.sum())
    fig.update_layout(
        template="plotly_white", title="三維磁場｜等長箭頭為方向，點色為強度",
        scene=dict(xaxis_title="x (m)", yaxis_title="y (m)", zaxis_title="z (m)",
                   aspectmode="data", camera=dict(eye=dict(x=1.1, y=1.1, z=0.8))),
        margin=dict(l=0, r=20, t=65, b=40), height=570,
        legend=dict(orientation="h", y=1.05),
        annotations=[dict(text=f"排除 {invalid} 點；零磁場不繪製方向箭頭",
                          x=0, y=-0.03, xref="paper", yref="paper", showarrow=False)],
        meta=dict(invalid_count=invalid, normalized_directions=True),
    )
    return fig


def plot_slice(points, B, *, plane: str, coordinate_m: float) -> go.Figure:
    """Reconstruct a complete regular slice grid independently of input order."""
    points, field = _arrays(points, B)
    if not isinstance(plane, str) or plane not in _PLANES:
        raise ValueError("plane must be xy, xz or yz")
    if (isinstance(coordinate_m, (bool, np.bool_))
            or not isinstance(coordinate_m, Real) or not np.isfinite(coordinate_m)):
        raise ValueError("coordinate_m must be finite")
    horizontal, vertical, fixed = _PLANES[plane]
    if not len(points) or not np.all(np.abs(points[:, fixed]-coordinate_m) <= 1e-10):
        raise ValueError("points must lie on the requested slice plane")
    xs, xi = np.unique(points[:, horizontal], return_inverse=True)
    ys, yi = np.unique(points[:, vertical], return_inverse=True)
    for axis in (xs, ys):
        if len(axis) < 2:
            raise ValueError("points must form a two-dimensional regular grid")
        steps = np.diff(axis)
        if not np.allclose(steps, steps[0], rtol=1e-7, atol=1e-12):
            raise ValueError("points must form a regular grid")
    cells = yi*len(xs) + xi
    if len(points) != len(xs)*len(ys) or len(np.unique(cells)) != len(points):
        raise ValueError("points must form a complete grid without duplicates")
    valid = np.isfinite(field).all(axis=1)
    values = np.full(len(points), np.nan)
    values[valid] = np.linalg.norm(field[valid], axis=1)*1e6
    grid = np.full((len(ys), len(xs)), np.nan)
    grid[yi, xi] = values
    maximum = float(np.max(values[valid])) if np.any(valid) else 0
    fig = go.Figure(go.Heatmap(
        x=xs, y=ys, z=grid, colorscale="Viridis", zmin=0, zmax=maximum or 1,
        colorbar=dict(title="|B| (μT)"), hoverongaps=False, connectgaps=False,
        hovertemplate=f"{_AXES[horizontal]}=%{{x:.4g}} m"
                      f"<br>{_AXES[vertical]}=%{{y:.4g}} m"
                      "<br>|B|=%{z:.5g} μT<extra></extra>",
    ))
    count = int((~valid).sum())
    fig.update_layout(
        template="plotly_white",
        title=f"{plane.upper()} 截面｜{_AXES[fixed]}={coordinate_m:g} m",
        xaxis=dict(title=f"{_AXES[horizontal]} (m)",
                   range=[float(xs[0]), float(xs[-1])], constrain="domain"),
        yaxis=dict(title=f"{_AXES[vertical]} (m)", scaleanchor="x", scaleratio=1,
                   range=[float(ys[0]), float(ys[-1])], constrain="domain"),
        plot_bgcolor="#e2e8f0", height=510, margin=dict(l=55, r=45, t=60, b=70),
        annotations=[dict(text=f"空白為無效／排除區：{count} 點",
                          x=0, y=-0.19, xref="paper", yref="paper", showarrow=False)],
        meta=dict(invalid_count=count, plane=plane, coordinate_m=float(coordinate_m)),
    )
    return fig
