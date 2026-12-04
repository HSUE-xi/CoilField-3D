"""Independent physical and API checks using the standard-library runner."""

from dataclasses import FrozenInstanceError, replace
import unittest

import numpy as np
from numpy.testing import assert_allclose, assert_array_equal

from src.physics import Coil, calculate_field


class PhysicsTests(unittest.TestCase):
    def setUp(self):
        self.coil = Coil(0.1, 1.0, 100, (0.0, 0.0, 0.0))

    def test_center_absolute_value_and_positive_direction(self):
        field = calculate_field([[0, 0, 0]], [self.coil])
        self.assertEqual(field.shape, (1, 3))
        self.assertEqual(field.dtype, np.dtype("float64"))
        # Independent literal SI reference, not a value from the solver.
        assert_allclose(field[0], [0, 0, 6.283185307179586e-4],
                        rtol=0.005, atol=1e-15)

    def test_axis_analytic_solution_41_points(self):
        z = np.linspace(-0.2, 0.2, 41)
        points = np.column_stack((np.zeros_like(z), np.zeros_like(z), z))
        field = calculate_field(points, [self.coil])
        analytic = (4 * np.pi * 1e-7 * 100 * 0.1**2
                    / (2 * (0.1**2 + z**2)**1.5))
        self.assertLess(np.max(np.abs(field[:, 2] / analytic - 1)), 0.005)
        self.assertLess(np.max(np.linalg.norm(field[:, :2], axis=1))
                        / 6.283185307179586e-4, 1e-6)

    def test_current_and_turns_scaling_and_reversal(self):
        points = [[0, 0, 0], [0.02, -0.01, 0.03], [0.15, 0.01, -0.08]]
        baseline = calculate_field(points, [self.coil])
        for changes, scale in (({"current_A": 2.0}, 2),
                               ({"turns": 200}, 2),
                               ({"current_A": -1.0}, -1)):
            with self.subTest(changes=changes):
                assert_allclose(calculate_field(points, [replace(self.coil, **changes)]),
                                scale * baseline, rtol=1e-13, atol=1e-18)

    def test_translation_and_chunk_size_do_not_change_field(self):
        points = np.array([[0, 0, 0], [0.02, 0.03, 0.04], [0.14, -0.07, 0.02]])
        baseline = calculate_field(points, [self.coil], chunk_size=1)
        offset = np.array([0.3, -0.2, 0.5])
        translated = replace(self.coil, center_m=tuple(offset))
        assert_allclose(calculate_field(points + offset, [translated], chunk_size=2),
                        baseline, rtol=1e-12, atol=1e-17)
        assert_allclose(calculate_field(points, [self.coil], chunk_size=256),
                        baseline, rtol=1e-14, atol=1e-18)

    def test_off_axis_symmetries(self):
        # Reflection in the XY plane reverses the radial component only.
        points = [[0.04, 0, 0.06], [0.04, 0, -0.06], [0, 0.04, 0.06]]
        field = calculate_field(points, [self.coil])
        self.assertGreater(field[0, 0], 0)
        assert_allclose(field[1], [-field[0, 0], 0, field[0, 2]], atol=1e-17)
        assert_allclose(field[2], [0, field[0, 0], field[0, 2]], atol=1e-17)

    def test_superposition_and_helmholtz_center(self):
        lower = replace(self.coil, center_m=(0, 0, -0.05))
        upper = replace(self.coil, center_m=(0, 0, 0.05))
        points = [[0, 0, 0], [0.01, 0.02, 0.03]]
        combined = calculate_field(points, [lower, upper])
        assert_allclose(combined, calculate_field(points, [lower])
                        + calculate_field(points, [upper]), atol=1e-18)
        assert_allclose(combined[0], [0, 0, 8.99176285573213e-4],
                        rtol=0.005, atol=1e-17)

    def test_segment_refinement_converges_to_analytic_solution(self):
        z = np.linspace(-0.2, 0.2, 41)
        points = np.column_stack((0*z, 0*z, z))
        expected = 4*np.pi*1e-7*100*0.1**2 / (2*(0.1**2+z*z)**1.5)
        errors = []
        for count in (90, 180, 360, 720):
            field = calculate_field(points, [self.coil], segments=count)
            errors.append(np.max(np.abs(field[:, 2] / expected - 1)))
        for coarse, fine in zip(errors, errors[1:]):
            self.assertGreater(coarse / fine, 3.8)
            self.assertLess(coarse / fine, 4.2)

    def test_entire_chord_exclusion_including_closing_chord(self):
        count = 16
        for angle in (2*np.pi/count, -2*np.pi/count):
            end = 0.1*np.array([np.cos(angle), np.sin(angle), 0])
            start = np.array([0.1, 0, 0])
            point = start + 0.1*(end-start)  # Far from the midpoint.
            points = np.array([point, point+[0, 0, 5e-5],
                               point+[0, 0, 2e-4], [0, 0, 0]])
            field = calculate_field(points, [self.coil], segments=count)
            self.assertTrue(np.isnan(field[:2]).all())
            self.assertTrue(np.isfinite(field[2:]).all())

    def test_vertex_and_inclusive_exclusion_boundary(self):
        field = calculate_field([[0.1, 0, 0], [0.1, 0, 1e-4],
                                 [0.1, 0, 1.01e-4]], [self.coil])
        self.assertTrue(np.isnan(field[:2]).all())
        self.assertTrue(np.isfinite(field[2]).all())

    def test_zero_current_does_not_exclude_and_invalid_points_stay_invalid(self):
        zero = replace(self.coil, current_A=0)
        assert_array_equal(calculate_field([[0.1, 0, 0]], [zero]), [[0, 0, 0]])
        shifted = replace(self.coil, center_m=(0, 0, 0.1))
        for coils in ([self.coil, shifted], [shifted, self.coil]):
            field = calculate_field([[0.1, 0, 0], [0, 0, 0]], coils)
            self.assertTrue(np.isnan(field[0]).all())
            self.assertTrue(np.isfinite(field[1]).all())

    def test_empty_inputs_and_no_mutation(self):
        for points in ([], np.empty((0, 3))):
            self.assertEqual(calculate_field(points, [self.coil]).shape, (0, 3))
        points = np.array([[0., 0., 0.], [0.01, 0.02, 0.03]])
        original = points.copy()
        assert_array_equal(calculate_field(points, []), np.zeros((2, 3)))
        points.setflags(write=False)
        calculate_field(points, [self.coil])
        assert_array_equal(points, original)

    def test_coil_is_validated_and_immutable(self):
        center = [0.0, 0.0, 0.0]
        coil = Coil(np.float64(0.1), 0, np.int64(2), center)
        center[0] = 99
        self.assertEqual(coil.center_m, (0, 0, 0))
        with self.assertRaises(FrozenInstanceError):
            coil.radius_m = 2
        invalid = [({"radius_m": x}, "radius_m") for x in (0, -1, np.nan, np.inf, True, 1j)]
        invalid += [({"current_A": x}, "current_A") for x in (np.nan, np.inf, 1j)]
        invalid += [({"turns": x}, "turns") for x in (0, -1, 1.5, True, np.bool_(True))]
        invalid += [({"center_m": x}, "center_m") for x in
                    ((0, 0), (0, 0, 0, 0), (0, np.inf, 0), None, 1)]
        for changes, name in invalid:
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, name):
                replace(self.coil, **changes)

    def test_invalid_points_and_coils_report_value_error(self):
        for points in ([0, 0, 0], [[0, 0]], [[0, 0, np.nan]],
                       [[0, 0, np.inf]], [[1j, 0, 0]], [["bad", 0, 0]],
                       np.empty((0, 2)), None, [[0, 0, 0], [0, 0]]):
            with self.subTest(points=points), self.assertRaisesRegex(ValueError, "points"):
                calculate_field(points, [self.coil])
        for coils in (None, [None], [{}], "coil"):
            with self.subTest(coils=coils), self.assertRaisesRegex(ValueError, "coils"):
                calculate_field([[0, 0, 0]], coils)

    def test_invalid_solver_options_even_for_empty_points(self):
        invalid = [({"segments": x}, "segments") for x in (15, True, 360.0)]
        invalid += [({"chunk_size": x}, "chunk_size") for x in (0, -1, True, 1.5)]
        invalid += [({"exclusion_m": x}, "exclusion_m") for x in (0, -1, np.nan, np.inf, True)]
        for options, name in invalid:
            with self.subTest(options=options), self.assertRaisesRegex(ValueError, name):
                calculate_field([], [], **options)


if __name__ == "__main__":
    unittest.main()
