"""Replay C export through A physics and B preview without hidden session data."""

from io import BytesIO, StringIO
import csv
import json
import unittest
from zipfile import ZipFile

import numpy as np
from numpy.testing import assert_allclose

from src.optimization import StudySettings, evaluate_uniformity, run_spacing_study, study_zip
from src.physics import calculate_field
from src.visualization import SimulationSettings, compute_simulation, export_html
from app import build_figures


class SystemIntegrationTests(unittest.TestCase):
    def test_exported_study_replays_through_physics_and_preview(self):
        settings = StudySettings(grid_n=5, segments=90, ratio_min=0.8, ratio_max=1.2,
                                  coarse_step=0.1, fine_step=0.01, fine_half_width=0.1)
        study = run_spacing_study(settings)
        with ZipFile(BytesIO(study_zip(study, settings))) as archive:
            self.assertIsNone(archive.testzip())
            metadata = json.loads(archive.read("spacing_parameters.json"))
            records = list(csv.DictReader(StringIO(archive.read("spacing_points.csv").decode())))
        points = np.array([[float(row[k]) for k in ("x_m", "y_m", "z_m")] for row in records])
        physical = metadata["settings"]
        preview = SimulationSettings(radius_m=physical["radius_m"], current_A=physical["current_A"],
                                     turns=physical["turns"], mode="pair",
                                     spacing_m=metadata["best"]["spacing_m"],
                                     segments=physical["segments"], exclusion_m=physical["exclusion_m"],
                                     vector_n=3, slice_n=5)
        replay = calculate_field(points, preview.coils(), segments=preview.segments,
                                 exclusion_m=preview.exclusion_m)
        metrics = evaluate_uniformity(replay)
        self.assertAlmostEqual(metrics["u_rms"], metadata["best"]["u_rms"], places=14)
        result = compute_simulation(preview)
        # The center is part of both the fixed ball and the independent preview.
        center_row = np.flatnonzero(np.all(result["volume"][0] == 0, axis=1))[0]
        ball_center = np.flatnonzero(np.all(points == 0, axis=1))[0]
        assert_allclose(result["volume"][1][center_row], replay[ball_center], atol=1e-17)
        figures = build_figures(result, preview)
        self.assertEqual(len(figures), 4)
        report = export_html(figures, preview)
        for index in range(4):
            self.assertIn(f'id="field-{index}"', report)


if __name__ == "__main__":
    unittest.main()
