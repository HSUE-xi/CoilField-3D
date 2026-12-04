"""Bounded preview grids, shared field API and portable HTML export."""

from dataclasses import asdict, dataclass
from html import escape
import json

import numpy as np
import plotly.io as pio

from src.physics import Coil, calculate_field
from src.physics.model import finite_scalar, integer_at_least


@dataclass(frozen=True)
class SimulationSettings:
    radius_m: float = 0.1
    current_A: float = 1.0
    turns: int = 100
    mode: str = "single"
    spacing_m: float = 0.1
    extent_m: float = 0.15
    vector_n: int = 7
    slice_n: int = 41
    segments: int = 360
    exclusion_m: float = 1e-4
    slice_coordinates_m: tuple[float, float, float] = (0.0, 0.0, 0.0)

    def __post_init__(self):
        # The physical parameters use precisely the A-group validation.
        coil = Coil(self.radius_m, self.current_A, self.turns, (0, 0, 0))
        for key in ("radius_m", "current_A", "turns"):
            object.__setattr__(self, key, getattr(coil, key))
        if self.mode not in ("single", "pair"):
            raise ValueError("mode must be single or pair")
        for key in ("spacing_m", "extent_m", "exclusion_m"):
            value = finite_scalar(getattr(self, key), key)
            if value < 0 or (key != "spacing_m" and value == 0):
                raise ValueError(f"{key} is outside the valid range")
            object.__setattr__(self, key, value)
        for key, low, high in (("vector_n", 3, 11), ("slice_n", 3, 81),
                               ("segments", 16, 1440)):
            value = integer_at_least(getattr(self, key), key, low)
            if value > high or (key != "segments" and value % 2 == 0):
                raise ValueError(f"{key} exceeds preview limits or is not odd")
            object.__setattr__(self, key, value)
        try:
            coordinates = tuple(finite_scalar(v, "slice_coordinates_m")
                                for v in self.slice_coordinates_m)
        except TypeError as exc:
            raise ValueError("slice_coordinates_m must contain three numbers") from exc
        if len(coordinates) != 3 or any(abs(v) > self.extent_m for v in coordinates):
            raise ValueError("slice_coordinates_m must be within the observation cube")
        object.__setattr__(self, "slice_coordinates_m", coordinates)

    def coils(self):
        centers = [(0, 0, 0)] if self.mode == "single" else [
            (0, 0, -self.spacing_m/2), (0, 0, self.spacing_m/2)
        ]
        return tuple(Coil(self.radius_m, self.current_A, self.turns, c) for c in centers)


def compute_simulation(settings: SimulationSettings) -> dict:
    """Compute a volume and three slices once through calculate_field."""
    volume_axis = np.linspace(-settings.extent_m, settings.extent_m, settings.vector_n)
    volume = np.stack(np.meshgrid(volume_axis, volume_axis, volume_axis,
                                  indexing="ij"), axis=-1).reshape(-1, 3)
    axis = np.linspace(-settings.extent_m, settings.extent_m, settings.slice_n)
    a, b = np.meshgrid(axis, axis, indexing="xy")
    slices = {}
    for (plane, fixed_axis), coordinate in zip(
        (("xy", 2), ("xz", 1), ("yz", 0)), settings.slice_coordinates_m
    ):
        points = np.empty((settings.slice_n**2, 3), dtype=np.float64)
        free = [index for index in range(3) if index != fixed_axis]
        points[:, free[0]], points[:, free[1]] = a.ravel(), b.ravel()
        points[:, fixed_axis] = coordinate
        slices[plane] = points
    counts = [len(volume), *(len(p) for p in slices.values())]
    combined = np.concatenate([volume, *slices.values()])
    field = calculate_field(combined, settings.coils(), segments=settings.segments,
                            exclusion_m=settings.exclusion_m)
    batches = np.split(field, np.cumsum(counts)[:-1])
    return {"volume": (volume, batches[0]),
            "slices": {name: (points, values) for (name, points), values
                       in zip(slices.items(), batches[1:])}}


def export_html(figures: dict, settings: SimulationSettings) -> str:
    """Self-contained report with inline Plotly JS and allowlisted SI metadata."""
    parameters = escape(json.dumps(asdict(settings), ensure_ascii=False, indent=2))
    parts = ["<!doctype html><html lang='zh-Hant'><head><meta charset='utf-8'>",
             "<meta name='viewport' content='width=device-width, initial-scale=1'>",
             "<title>線圈磁場模擬結果</title></head><body>",
             "<h1>線圈磁場模擬結果</h1>",
             "<p>位置：m；色階：μT。方向箭頭已正規化；無效點留白或省略。</p>",
             f"<details><summary>計算參數（SI）</summary><pre>{parameters}</pre></details>"]
    for index, (name, figure) in enumerate(figures.items()):
        parts.append(f"<h2>{escape(name)}</h2>")
        parts.append(pio.to_html(figure, full_html=False, include_plotlyjs=index == 0,
                                 div_id=f"field-{index}", config={"displaylogo": False}))
    parts.append("</body></html>")
    return "\n".join(parts)
