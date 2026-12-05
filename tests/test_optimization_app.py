"""Real Streamlit interaction with the C-group study and preview handoff."""

import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest


class OptimizationAppTests(unittest.TestCase):
    def start(self):
        app = AppTest.from_file("../app.py", default_timeout=60).run()
        self.assertEqual(len(app.exception), 0)
        app.selectbox(key="opt_grid").set_value(5)
        app.selectbox(key="opt_segments").set_value(90)
        app.number_input(key="opt_lower").set_value(0.8)
        app.number_input(key="opt_upper").set_value(1.2)
        app.selectbox(key="opt_coarse").set_value(0.1)
        app.selectbox(key="opt_fine").set_value(0.01)
        return app

    def study(self, app):
        app.button(key="opt_submit").click().run()
        self.assertEqual(len(app.exception), 0)
        return app

    def test_study_works_without_first_running_preview(self):
        app = self.start()
        self.assertNotIn("spacing_study", app.session_state)
        app = self.study(app)
        self.assertNotIn("computed", app.session_state)
        self.assertEqual(len(app.get("plotly_chart")), 3)
        self.assertEqual(len(app.get("download_button")), 1)
        self.assertEqual(len(app.dataframe), 1)
        self.assertFalse(app.button(key="apply_optimization").disabled)

    def test_zip_name_uses_completed_study_after_unsubmitted_edits(self):
        from src.downloads import study_filename
        app = self.study(self.start())
        completed, result, _ = app.session_state["spacing_study"]
        app.number_input(key="opt_sphere").set_value(0.3)
        with patch("src.optimization.interface.study_filename", wraps=study_filename) as name:
            app.run()
        self.assertEqual(len(app.exception), 0)
        name.assert_called_once_with(completed, result["best"]["ratio"])

    def test_study_units_and_grid_changes_invalidate_cached_results(self):
        app = self.start()
        app.number_input(key="opt_radius").set_value(20.0)
        app = self.study(app)
        settings, result, _ = app.session_state["spacing_study"]
        self.assertEqual(settings.radius_m, 0.2)
        self.assertEqual(settings.exclusion_m, 0.0001)
        self.assertEqual(len(result["points"]), 33)
        app.selectbox(key="opt_grid").set_value(7)
        app = self.study(app)
        self.assertEqual(len(app.session_state["spacing_study"][1]["points"]), 123)

    def test_apply_best_updates_preview_physics_and_form(self):
        app = self.study(self.start())
        best = app.session_state["spacing_study"][1]["best"]
        app.button(key="apply_optimization").click().run()
        self.assertEqual(len(app.exception), 0)
        preview = app.session_state["computed"][0]
        self.assertEqual(preview.mode, "pair")
        self.assertEqual(preview.spacing_m, best["spacing_m"])
        self.assertEqual(preview.segments, 90)
        self.assertEqual(app.selectbox(key="mode").value, "同軸雙線圈")
        self.assertAlmostEqual(app.number_input(key="spacing").value/100, best["spacing_m"])
        self.assertEqual(len(app.get("plotly_chart")), 7)
        self.assertEqual(len(app.success), 1)
        self.assertIn("已套用最佳雙線圈配置", app.success[0].value)
        self.assertEqual(len(app.get("toast")), 1)

    def test_nondefault_best_survives_preview_recalculation(self):
        app = self.start()
        app.number_input(key="opt_sphere").set_value(0.3)
        app.number_input(key="opt_lower").set_value(0.96)
        app.number_input(key="opt_upper").set_value(1.04)
        app.selectbox(key="opt_grid").set_value(11)
        app.selectbox(key="opt_segments").set_value(360)
        app.selectbox(key="opt_coarse").set_value(0.02)
        app.selectbox(key="opt_fine").set_value(0.002)
        app = self.study(app)
        self.assertAlmostEqual(app.session_state["spacing_study"][1]["best"]["ratio"], 0.998)
        app.button(key="apply_optimization").click().run()
        self.assertEqual(len(app.exception), 0)
        self.assertIn("9.98 cm", app.success[0].value)
        self.assertAlmostEqual(app.number_input(key="spacing").value, 9.98)
        app.button(key="preview_submit").click().run()
        self.assertEqual(len(app.exception), 0)
        self.assertAlmostEqual(app.session_state["computed"][0].spacing_m, 0.0998)
        self.assertEqual(len(app.success), 0)
        self.assertEqual(len(app.get("toast")), 0)

    def test_new_study_clears_previous_apply_confirmation(self):
        app = self.study(self.start())
        app.button(key="apply_optimization").click().run()
        self.assertEqual(len(app.success), 1)
        app = self.study(app)
        self.assertEqual(len(app.success), 0)
        self.assertNotIn("applied_spacing", app.session_state)

    def test_failed_apply_clears_preview_but_keeps_valid_study(self):
        app = self.study(self.start())
        app.button(key="apply_optimization").click().run()
        with patch("src.optimization.interface.compute_simulation", side_effect=ValueError("test")):
            app.button(key="apply_optimization").click().run()
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(len(app.error), 1)
        self.assertNotIn("computed", app.session_state)
        self.assertNotIn("applied_spacing", app.session_state)
        self.assertIn("spacing_study", app.session_state)
        self.assertEqual(len(app.success), 0)
        self.assertEqual(len(app.get("plotly_chart")), 3)
        self.assertEqual(len(app.get("toast")), 0)

    def test_invalid_range_clears_previous_study_and_download(self):
        app = self.study(self.start())
        app.number_input(key="opt_lower").set_value(1.5)
        app.number_input(key="opt_upper").set_value(0.5)
        app = self.study(app)
        self.assertNotIn("spacing_study", app.session_state)
        self.assertEqual(len(app.error), 1)
        self.assertEqual(len(app.get("plotly_chart")), 0)
        self.assertEqual(len(app.get("download_button")), 0)

    def test_solver_failure_does_not_keep_old_study(self):
        app = self.study(self.start())
        app.number_input(key="opt_current").set_value(1.234567)
        with patch("src.optimization.core.calculate_field", side_effect=ValueError("test")):
            app = self.study(app)
        self.assertNotIn("spacing_study", app.session_state)
        self.assertEqual(len(app.error), 1)
        self.assertEqual(len(app.get("download_button")), 0)


if __name__ == "__main__":
    unittest.main()
