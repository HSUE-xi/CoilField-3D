"""Physical invariants, fixed-domain scanning, failure handling and exports."""

import csv
from dataclasses import asdict, replace
from io import BytesIO, StringIO
import json
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import numpy as np
from numpy.testing import assert_allclose, assert_array_equal

from src.optimization import (StudySettings, evaluate_uniformity, optimize_spacing,
                               run_spacing_study, sample_sphere, study_files, study_zip)
from src.optimization.plots import comparison_slices, plot_spacing_scan
from src.physics import Coil, calculate_field


class SamplingTests(unittest.TestCase):
    def test_closed_sphere_grid_order_symmetry_center_and_count(self):
        points = sample_sphere(0.02, 11)
        self.assertEqual(points.shape, (515, 3))
        self.assertEqual(points.dtype, np.dtype("float64"))
        self.assertEqual(len(np.unique(points, axis=0)), len(points))
        self.assertTrue(np.all(np.linalg.norm(points, axis=1) <= 0.02+1e-16))
        self.assertEqual(np.count_nonzero(np.all(points == 0, axis=1)), 1)
        assert_array_equal(points, points[np.lexsort((points[:, 2], points[:, 1], points[:, 0]))])
        assert_allclose(points, -points[::-1], atol=0)
        assert_allclose(sample_sphere(0.04, 11), points*2, atol=0)
        self.assertEqual(len(sample_sphere(0.02, 3)), 7)

    def test_invalid_sphere_parameters(self):
        for radius, grid in ((0, 11), (-1, 11), (np.nan, 11), (1, 2), (1, 4),
                             (1, True), (1, 11.0)):
            with self.subTest(radius=radius, grid=grid), self.assertRaises(ValueError):
                sample_sphere(radius, grid)


class UniformityTests(unittest.TestCase):
    def test_constant_field_exact_zero_and_known_nonuniform_field(self):
        constant = evaluate_uniformity(np.tile([1.0, 2.0, 3.0], (101, 1)))
        self.assertEqual(constant["u_rms"], 0)
        self.assertEqual(constant["u_max"], 0)
        result = evaluate_uniformity([[0, 0, 1], [0, 0, 3]])
        self.assertEqual(result["mean_B_T"], [0, 0, 2])
        self.assertEqual(result["mean_norm_T"], 2)
        self.assertAlmostEqual(result["u_rms"], 0.5)
        self.assertAlmostEqual(result["u_max"], 0.5)
        self.assertEqual(result["sample_count"], 2)

    def test_vector_metric_detects_direction_changes_despite_equal_norms(self):
        result = evaluate_uniformity([[1, 0, 1], [-1, 0, 1]])
        self.assertAlmostEqual(result["u_rms"], 1)
        self.assertAlmostEqual(result["u_max"], 1)

    def test_metric_is_scale_invariant_without_overflow(self):
        field = np.array([[1., 0., 2.], [0., 1., 3.]])
        original = evaluate_uniformity(field)
        for factor in (-2, 3, 1e200):
            result = evaluate_uniformity(field*factor)
            self.assertAlmostEqual(result["u_rms"], original["u_rms"])
            self.assertAlmostEqual(result["u_max"], original["u_max"])

    def test_invalid_empty_zero_mean_and_nonfinite_fields_rejected(self):
        for field in ([], [[0, 0, 0]], [[1, 0, 0], [-1, 0, 0]],
                      [[0, 0, 1e-12]], [[0, 0, np.nan]], [[0, np.inf, 1]],
                      [1, 2, 3], [[1j, 0, 1]], [[0, 1]]):
            with self.subTest(field=field), self.assertRaises(ValueError):
                evaluate_uniformity(field)
        for threshold in (0, -1, np.inf, True):
            with self.subTest(threshold=threshold), self.assertRaises(ValueError):
                evaluate_uniformity([[0, 0, 1]], min_mean_T=threshold)


class ScanTests(unittest.TestCase):
    def setUp(self):
        self.points = sample_sphere(0.02, 5)
        self.options = dict(radius_m=0.1, current_A=1.0, turns=100,
                            points=self.points, ratios=np.array([0.5, 1, 1.5]), segments=90)

    def test_helmholtz_beats_far_spacing_and_matches_analytic_center(self):
        result = optimize_spacing(**self.options)
        self.assertEqual(result["best_ratio"], 1)
        self.assertFalse(result["boundary_best"])
        center = calculate_field([[0, 0, 0]], [Coil(0.1, 1, 100, (0, 0, z))
                                               for z in (-0.05, 0.05)])
        analytic = (4/5)**1.5*4*np.pi*1e-7*100/0.1
        self.assertLess(abs(center[0, 2]/analytic-1), 0.005)
        self.assertTrue(all(row["runtime_s"] >= 0 for row in result["rows"]))
        self.assertTrue(all(row["sample_count"] == len(self.points) for row in result["rows"]))

    def test_scan_uses_identical_points_and_does_not_mutate_inputs(self):
        original = self.points.copy()
        with patch("src.optimization.core.calculate_field", wraps=calculate_field) as solve:
            optimize_spacing(**self.options)
        self.assertEqual(solve.call_count, 3)
        self.assertTrue(all(call.args[0] is self.points for call in solve.call_args_list))
        assert_array_equal(self.points, original)

    def test_exact_ties_choose_smallest_ratio_and_flag_boundary(self):
        uniform = np.tile([0., 0., 1e-3], (len(self.points), 1))
        with patch("src.optimization.core.calculate_field", return_value=uniform):
            result = optimize_spacing(**self.options)
        self.assertEqual(result["best_ratio"], 0.5)
        self.assertTrue(result["boundary_best"])

    def test_invalid_candidate_fails_with_ratio_instead_of_dropping_points(self):
        field = np.ones_like(self.points)
        field[0] = np.nan
        with patch("src.optimization.core.calculate_field", return_value=field):
            with self.assertRaisesRegex(ValueError, "ratio=0.5"):
                optimize_spacing(**self.options)

    def test_illegal_parameters_and_ratios(self):
        for ratios in ([], [1, 1], [1.2, 1], [0, 1], [-1], [[1]], [np.nan], [np.inf], [1j]):
            with self.subTest(ratios=ratios), self.assertRaisesRegex(ValueError, "ratios"):
                optimize_spacing(**{**self.options, "ratios": ratios})
        for changes in ({"current_A": 0}, {"current_A": -1}, {"radius_m": 0},
                        {"turns": True}, {"segments": 15}, {"exclusion_m": 0},
                        {"points": []}, {"points": [[0, 0, np.nan]]}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                optimize_spacing(**{**self.options, **changes})


class StudyTests(unittest.TestCase):
    def setUp(self):
        self.settings = StudySettings(grid_n=5, segments=90, ratio_min=0.8, ratio_max=1.2,
                                       coarse_step=0.1, fine_step=0.01, fine_half_width=0.1)

    def test_coarse_fine_and_baseline_share_one_fixed_ball(self):
        with patch("src.optimization.study.sample_sphere", wraps=sample_sphere) as sample:
            with patch("src.optimization.study.optimize_spacing", wraps=optimize_spacing) as scan:
                study = run_spacing_study(self.settings)
        self.assertEqual(sample.call_count, 1)
        self.assertTrue(all(call.kwargs["points"] is study["points"] for call in scan.call_args_list))
        ratios = [row["ratio"] for row in study["rows"]]
        self.assertIn(1.0, ratios)
        self.assertEqual(ratios, sorted(set(ratios)))
        self.assertLessEqual(study["best"]["u_rms"], study["helmholtz"]["u_rms"])
        self.assertTrue(study["baseline_in_range"])
        self.assertFalse(study["boundary_best"])

    def test_baseline_outside_range_is_computed_independently(self):
        settings = replace(self.settings, ratio_min=1.2, ratio_max=1.5)
        study = run_spacing_study(settings)
        self.assertFalse(study["baseline_in_range"])
        self.assertEqual(study["helmholtz"]["ratio"], 1)
        self.assertTrue(all(row["ratio"] >= 1.2 for row in study["rows"]))
        self.assertLess(study["improvement_percent"], 0)

    def test_boundary_and_zero_baseline_are_explicit(self):
        points = sample_sphere(0.02, 5)
        with patch("src.optimization.core.calculate_field",
                   return_value=np.tile([0., 0., 1e-3], (len(points), 1))):
            study = run_spacing_study(self.settings)
        self.assertTrue(study["boundary_best"])
        self.assertEqual(study["best"]["ratio"], self.settings.ratio_min)
        self.assertIsNone(study["improvement_percent"])

    def test_study_validation_bounds_workload(self):
        for changes in ({"ratio_min": 2}, {"fine_step": 0}, {"coarse_step": 1e-8},
                        {"grid_n": 32}, {"segments": 2000}, {"current_A": 0},
                        {"sphere_radius_ratio": np.nan}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                replace(self.settings, **changes)

    def test_single_interval_scan_accepts_decimal_roundoff(self):
        settings = replace(self.settings, ratio_min=0.5, ratio_max=0.6, coarse_step=0.1)
        study = run_spacing_study(settings)
        self.assertEqual([row["ratio"] for row in study["coarse"]["rows"]], [0.5, 0.6])
        self.assertTrue(study["boundary_best"])

    def test_csv_zip_exports_are_reproducible_and_have_only_safe_metadata(self):
        study = run_spacing_study(self.settings)
        files = study_files(study, self.settings)
        self.assertEqual(set(files), {"spacing_coarse.csv", "spacing_fine.csv",
                                      "spacing_points.csv", "spacing_comparison.csv",
                                      "spacing_parameters.json"})
        rows = list(csv.DictReader(StringIO(files["spacing_points.csv"])))
        self.assertEqual(len(rows), len(study["points"]))
        parsed = np.array([[float(row[key]) for key in ("x_m", "y_m", "z_m")] for row in rows])
        assert_array_equal(parsed, study["points"])
        metadata = json.loads(files["spacing_parameters.json"])
        self.assertEqual(metadata["settings"], asdict(self.settings))
        self.assertFalse({"hostname", "username", "cwd", "environment", "home"} & set(metadata))
        with ZipFile(BytesIO(study_zip(study, self.settings))) as archive:
            self.assertEqual(set(archive.namelist()), set(files))
            self.assertEqual(archive.read("spacing_points.csv").decode(), files["spacing_points.csv"])

    def test_comparison_figures_use_same_grid_precision_and_color_scale(self):
        study = run_spacing_study(self.settings)
        with patch("src.optimization.plots.calculate_field", wraps=calculate_field) as solve:
            figures = comparison_slices(study, self.settings)
        self.assertEqual(solve.call_count, 2)
        assert_array_equal(solve.call_args_list[0].args[0], solve.call_args_list[1].args[0])
        a, b = figures.values()
        assert_array_equal(a.data[0].x, b.data[0].x)
        assert_array_equal(a.data[0].y, b.data[0].y)
        self.assertEqual(a.data[0].zmax, b.data[0].zmax)
        self.assertEqual(a.data[0].zmin, b.data[0].zmin)
        self.assertGreater(a.data[0].zmin, 0)
        self.assertEqual(a.layout.shapes[0].type, "circle")
        curve = plot_spacing_scan(study)
        self.assertEqual(len(curve.data), 4)
        self.assertEqual(curve.data[2].x[0], 1.0)


if __name__ == "__main__":
    unittest.main()
