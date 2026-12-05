"""Result names distinguish physical and numerical settings without personal data."""

from dataclasses import replace
import re
import unittest

from src.downloads import preview_filename, study_filename
from src.visualization import SimulationSettings
from src.optimization.study import StudySettings


class DownloadNamesTests(unittest.TestCase):
    def test_preview_distinguishes_every_setting(self):
        settings = SimulationSettings(mode="pair")
        base = preview_filename(settings, "html")
        variants = dict(radius_m=0.2, current_A=-1.0, turns=200, mode="single",
                        spacing_m=0.0998, extent_m=0.2, vector_n=5, slice_n=21,
                        segments=180, exclusion_m=0.0002,
                        slice_coordinates_m=(0.01, 0, 0))
        for key, value in variants.items():
            with self.subTest(parameter=key):
                self.assertNotEqual(base, preview_filename(replace(settings, **{key: value}), "html"))
        self.assertIn("coil_pair_R10cm_I1A_N100_d10cm_seg360_", base)
        self.assertEqual(base[:-5], preview_filename(settings, "json")[:-5])
        self.assertEqual(base, preview_filename(settings, "html"))

    def test_study_distinguishes_every_setting_and_best_candidate(self):
        settings = StudySettings()
        base = study_filename(settings, 1)
        variants = dict(radius_m=0.2, current_A=2, turns=200,
                        sphere_radius_ratio=0.3, grid_n=7, ratio_min=0.6,
                        ratio_max=1.4, coarse_step=0.05, fine_step=0.005,
                        fine_half_width=0.04, segments=180, exclusion_m=0.0002)
        for key, value in variants.items():
            with self.subTest(parameter=key):
                self.assertNotEqual(base, study_filename(replace(settings, **{key: value}), 1))
        self.assertNotEqual(base, study_filename(settings, 0.998))
        self.assertIn("aR0.2_dR0.5-1.5_best1_g11_seg360_", base)

    def test_names_are_portable_and_signed_current_remains_visible(self):
        names = [preview_filename(SimulationSettings(current_A=i), "html") for i in (-1, 0, 1)]
        names.append(study_filename(StudySettings(), 0.998))
        self.assertEqual(len(set(names)), 4)
        self.assertIn("I-1A", names[0])
        for name in names:
            self.assertRegex(name, r"^[A-Za-z0-9_.-]+$")
            self.assertLess(len(name), 180)
        with self.assertRaises(ValueError):
            preview_filename(SimulationSettings(), "exe")
