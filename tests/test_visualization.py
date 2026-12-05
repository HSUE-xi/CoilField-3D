"""Check plotted physical quantities, coordinates, masks and portable export."""

from dataclasses import replace
from html.parser import HTMLParser
import re
import unittest
from unittest.mock import patch

import numpy as np
from numpy.testing import assert_allclose, assert_array_equal
import plotly.graph_objects as go

from src.physics import Coil, calculate_field
from src.visualization import (SimulationSettings, compute_simulation, export_html,
                               plot_field_3d, plot_slice)


def slice_points(plane, coordinate=0.03):
    axes = {"xy": (0, 1, 2), "xz": (0, 2, 1), "yz": (1, 2, 0)}
    first, second, fixed = axes[plane]
    a, b = np.meshgrid([-0.1, 0, 0.1], [-0.2, 0.2], indexing="xy")
    points = np.empty((6, 3))
    points[:, first], points[:, second] = a.ravel(), b.ravel()
    points[:, fixed] = coordinate
    return points


class PlotTests(unittest.TestCase):
    def test_three_plane_coordinate_mapping_and_shuffled_order(self):
        for plane, names in (("xy", ("x", "y")), ("xz", ("x", "z")), ("yz", ("y", "z"))):
            with self.subTest(plane=plane):
                points = slice_points(plane)
                field = np.zeros_like(points)
                field[:, 2] = np.arange(1, 7)*1e-6
                permutation = [4, 0, 5, 2, 1, 3]
                fig = plot_slice(points[permutation], field[permutation],
                                 plane=plane, coordinate_m=0.03)
                self.assertIsInstance(fig, go.Figure)
                assert_allclose(fig.data[0].z, [[1, 2, 3], [4, 5, 6]])
                self.assertEqual(fig.layout.xaxis.title.text, f"{names[0]} (m)")
                self.assertEqual(fig.layout.yaxis.title.text, f"{names[1]} (m)")
                assert_allclose(fig.layout.xaxis.range, [-0.1, 0.1])
                assert_allclose(fig.layout.yaxis.range, [-0.2, 0.2])
                self.assertEqual(fig.layout.xaxis.constrain, "domain")

    def test_heatmap_uses_norm_and_preserves_nan_gaps(self):
        points = slice_points("xy")
        field = np.tile([3e-6, -4e-6, 0], (6, 1))
        field[1] = np.nan
        field[2] = 0
        fig = plot_slice(points, field, plane="xy", coordinate_m=0.03)
        self.assertAlmostEqual(fig.data[0].z[0][0], 5)
        self.assertTrue(np.isnan(fig.data[0].z[0][1]))
        self.assertEqual(fig.data[0].z[0][2], 0)
        self.assertFalse(fig.data[0].connectgaps)
        self.assertFalse(fig.data[0].hoverongaps)
        self.assertEqual(fig.layout.meta["invalid_count"], 1)

    def test_current_reversal_reverses_arrows_but_not_point_color(self):
        points = np.array([[0, 0, 0], [0.02, 0.01, 0.04]])
        coil = Coil(0.1, 1, 100, (0, 0, 0))
        field = calculate_field(points, [coil])
        forward = plot_field_3d(points, field, [coil])
        reverse = plot_field_3d(points, -field, [replace(coil, current_A=-1)])
        cones = [f.data[1] for f in (forward, reverse)]
        for axis in ("u", "v", "w"):
            assert_allclose(getattr(cones[1], axis), -np.asarray(getattr(cones[0], axis)))
        assert_allclose(forward.data[0].marker.color, reverse.data[0].marker.color)

    def test_direction_arrows_are_equal_length_and_colors_are_microtesla(self):
        points = np.array([[0, 0, 0], [0.1, 0.1, 0.1]])
        field = np.array([[0, 0, 1e-6], [0, 3e-6, 4e-6]])
        figure = plot_field_3d(points, field, [])
        cones = figure.data[1]
        lengths = np.linalg.norm(np.column_stack((cones.u, cones.v, cones.w)), axis=1)
        assert_allclose(lengths, [0.011, 0.011])
        tips = np.column_stack((cones.x, cones.y, cones.z))
        assert_allclose(np.linalg.norm(tips-points, axis=1), [0.05, 0.05])
        assert_allclose((tips-points)/0.05, field/np.linalg.norm(field, axis=1)[:, None])
        self.assertEqual(cones.anchor, "tip")
        shafts = figure.data[2]
        shaft_points = np.column_stack((shafts.x, shafts.y, shafts.z)).reshape(-1, 3, 3)
        assert_allclose(shaft_points[:, 0], points)
        assert_allclose(shaft_points[:, 1], points+0.82*(tips-points))
        self.assertTrue(np.isnan(shaft_points[:, 2]).all())
        self.assertFalse(shafts.connectgaps)
        assert_allclose(figure.data[0].marker.color, [1, 5])
        self.assertEqual(cones.sizemode, "raw")
        self.assertFalse(cones.showscale)

    def test_nan_and_zero_vectors_do_not_produce_invalid_cones(self):
        points = np.array([[0, 0, 0], [0.1, 0, 0], [0, 0.1, 0]])
        field = np.array([[0, 0, 0], [np.nan]*3, [np.inf, 0, 0]])
        figure = plot_field_3d(points, field, [])
        self.assertEqual([trace.type for trace in figure.data], ["scatter3d"])
        assert_array_equal(figure.data[0].marker.color, [0])
        self.assertEqual(figure.layout.meta["invalid_count"], 2)
        empty = plot_field_3d(np.empty((0, 3)), np.empty((0, 3)), [])
        self.assertEqual(len(empty.data), 0)

    def test_coil_geometry_uses_radius_and_translated_center(self):
        coil = Coil(0.2, -1, 30, (0.1, 0.2, 0.3))
        fig = plot_field_3d(np.empty((0, 3)), np.empty((0, 3)), [coil])
        wire = fig.data[0]
        assert_allclose((np.asarray(wire.x)-0.1)**2+(np.asarray(wire.y)-0.2)**2, 0.2**2)
        assert_allclose(wire.z, 0.3)
        self.assertAlmostEqual(wire.x[0], wire.x[-1])
        self.assertAlmostEqual(wire.y[0], wire.y[-1])

    def test_rejects_missing_duplicate_nonregular_or_off_plane_points(self):
        points = slice_points("xy")
        missing = points[:-1]
        duplicate = points.copy()
        duplicate[0] = duplicate[1]
        uneven = points.copy()
        uneven[uneven[:, 0] == 0, 0] = 0.025
        off_plane = points.copy()
        off_plane[0, 2] += 1e-5
        for bad in (missing, duplicate, uneven, off_plane):
            with self.subTest(points=bad), self.assertRaises(ValueError):
                plot_slice(bad, np.zeros_like(bad), plane="xy", coordinate_m=0.03)

    def test_invalid_plot_options_and_shapes(self):
        points = slice_points("xy")
        for plane in ("XY", "xx", None, []):
            with self.subTest(plane=plane), self.assertRaises(ValueError):
                plot_slice(points, np.zeros_like(points), plane=plane, coordinate_m=0.03)
        for coordinate in (np.nan, np.inf, True, "0.03"):
            with self.subTest(coordinate=coordinate), self.assertRaises(ValueError):
                plot_slice(points, np.zeros_like(points), plane="xy", coordinate_m=coordinate)
        for pts, field in (([[0, 0]], [[0, 0, 0]]),
                           ([[0, np.nan, 0]], [[0, 0, 0]]),
                           ([[0, 0, 0]], [[1j, 0, 0]])):
            with self.subTest(points=pts), self.assertRaises(ValueError):
                plot_field_3d(pts, field, [])
        with self.assertRaises(ValueError):
            plot_field_3d(points, np.zeros_like(points), [None])


class SimulationTests(unittest.TestCase):
    def setUp(self):
        self.settings = SimulationSettings(vector_n=3, slice_n=5)

    def test_single_and_pair_use_the_existing_api_and_correct_slices(self):
        for mode in ("single", "pair"):
            settings = replace(self.settings, mode=mode,
                               slice_coordinates_m=(0.01, -0.02, 0.03))
            with patch("src.visualization.simulation.calculate_field", wraps=calculate_field) as solve:
                result = compute_simulation(settings)
                self.assertEqual(solve.call_count, 1)
            self.assertEqual(result["volume"][0].shape, (27, 3))
            for (plane, axis), coordinate in zip((("xy", 2), ("xz", 1), ("yz", 0)),
                                                 settings.slice_coordinates_m):
                points, field = result["slices"][plane]
                assert_allclose(points[:, axis], coordinate)
                assert_allclose(field, calculate_field(points, settings.coils()), equal_nan=True)
            self.assertEqual(len(settings.coils()), 1 if mode == "single" else 2)

    def test_invalid_settings_fail_before_solving(self):
        for changes in ({"radius_m": 0}, {"vector_n": 4}, {"slice_n": 83},
                        {"segments": 15}, {"exclusion_m": 0}, {"spacing_m": -1},
                        {"extent_m": np.nan}, {"slice_coordinates_m": (1, 0, 0)},
                        {"slice_coordinates_m": None}, {"mode": "other"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                replace(self.settings, **changes)

    def test_report_is_self_contained_and_preserves_all_four_figures(self):
        result = compute_simulation(self.settings)
        figures = {"3D": plot_field_3d(*result["volume"], self.settings.coils())}
        for plane, data in result["slices"].items():
            figures[plane] = plot_slice(*data, plane=plane, coordinate_m=0)
        report = export_html(figures, self.settings)
        self.assertIn("<html lang='zh-Hant'>", report)
        self.assertEqual(len(re.findall(r'Plotly.newPlot\(\s*"field-\d"', report)), 4)
        class ScriptSources(HTMLParser):
            def __init__(self):
                super().__init__()
                self.sources = []

            def handle_starttag(self, tag, attrs):
                if tag == "script":
                    self.sources.extend(value for key, value in attrs if key == "src")

        parser = ScriptSources()
        parser.feed(report)
        self.assertEqual(parser.sources, [])
        for index in range(4):
            self.assertIn(f'id="field-{index}"', report)
        self.assertIn('"radius_m"', report.replace("&quot;", '"'))

    def test_three_heatmaps_share_the_same_color_scale(self):
        from app import build_figures
        result = compute_simulation(self.settings)
        figures = build_figures(result, self.settings)
        maxima = [figure.data[0].zmax for name, figure in figures.items() if name != "三維向量圖"]
        self.assertEqual(len(set(maxima)), 1)


if __name__ == "__main__":
    unittest.main()
