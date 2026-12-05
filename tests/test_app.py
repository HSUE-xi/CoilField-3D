"""Streamlit form, API integration, state invalidation and cache checks."""

import unittest
from unittest.mock import patch

import numpy as np
from numpy.testing import assert_allclose
from streamlit.testing.v1 import AppTest

from src.physics import calculate_field


class AppTests(unittest.TestCase):
    def start(self):
        app = AppTest.from_file("../app.py", default_timeout=45).run()
        self.assertEqual(len(app.exception), 0)
        return app

    def calculate(self, app):
        app.select_slider(key="vector_n").set_value(3)
        app.select_slider(key="slice_n").set_value(21)
        app.button(key="preview_submit").click().run()
        self.assertEqual(len(app.exception), 0)
        return app

    def test_initial_page_does_not_compute(self):
        app = self.start()
        self.assertNotIn("computed", app.session_state)
        self.assertEqual(len(app.get("plotly_chart")), 0)
        self.assertEqual(len(app.info), 1)

    def test_calculate_renders_four_charts_and_downloads(self):
        app = self.calculate(self.start())
        self.assertEqual(len(app.get("plotly_chart")), 4)
        self.assertEqual(len(app.get("download_button")), 2)
        self.assertEqual([tab.label for tab in app.tabs], ["三維向量圖", "XY 截面", "XZ 截面", "YZ 截面"])
        self.assertEqual(app.metric[0].value, "單線圈")

    def test_ui_units_and_double_coil_settings_reach_api(self):
        app = self.start()
        app.selectbox(key="mode").set_value("同軸雙線圈")
        for key, value in (("radius", 20.0), ("current", 2.0), ("turns", 200),
                           ("spacing", 20.0), ("extent", 30.0), ("xy_z", 5.0),
                           ("xz_y", -5.0), ("yz_x", 1.0), ("exclusion", 0.2)):
            app.number_input(key=key).set_value(value)
        app.selectbox(key="segments").set_value(180)
        app = self.calculate(app)
        settings, result, _ = app.session_state["computed"]
        self.assertEqual(settings.mode, "pair")
        self.assertEqual(settings.radius_m, 0.2)
        self.assertEqual(settings.spacing_m, 0.2)
        self.assertEqual(settings.exclusion_m, 0.0002)
        self.assertEqual(settings.slice_coordinates_m, (0.05, -0.05, 0.01))
        points, field = result["volume"]
        assert_allclose(field, calculate_field(points, settings.coils(), segments=180,
                                               exclusion_m=0.0002), equal_nan=True)

    def test_changed_current_invalidates_cache_and_zero_is_supported(self):
        app = self.calculate(self.start())
        first = app.session_state["computed"][1]["volume"][1].copy()
        app.number_input(key="current").set_value(-1.0)
        app.button(key="preview_submit").click().run()
        self.assertEqual(len(app.exception), 0)
        assert_allclose(app.session_state["computed"][1]["volume"][1], -first, equal_nan=True)
        app.number_input(key="current").set_value(0.0)
        app.button(key="preview_submit").click().run()
        self.assertEqual(len(app.exception), 0)
        self.assertTrue(np.all(app.session_state["computed"][1]["volume"][1] == 0))
        self.assertTrue(any("電流為零" in item.value for item in app.info))

    def test_download_names_use_completed_settings_after_unsubmitted_edits(self):
        from src.downloads import preview_filename
        app = self.calculate(self.start())
        completed = app.session_state["computed"][0]
        app.number_input(key="current").set_value(2.0)
        with patch("src.downloads.preview_filename", wraps=preview_filename) as names:
            app.run()
        self.assertEqual(len(app.exception), 0)
        self.assertEqual([call.args for call in names.call_args_list],
                         [(completed, "html"), (completed, "json")])

    def test_invalid_slice_clears_old_figures_and_downloads(self):
        app = self.calculate(self.start())
        app.number_input(key="xy_z").set_value(50.0)
        app.button(key="preview_submit").click().run()
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(len(app.error), 1)
        self.assertNotIn("computed", app.session_state)
        self.assertEqual(len(app.get("plotly_chart")), 0)
        self.assertEqual(len(app.get("download_button")), 0)

    def test_solver_failure_does_not_show_previous_results(self):
        app = self.calculate(self.start())
        app.number_input(key="current").set_value(1.234567)
        with patch("src.visualization.simulation.calculate_field", side_effect=ValueError("test")):
            app.button(key="preview_submit").click().run()
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(len(app.error), 1)
        self.assertNotIn("computed", app.session_state)
        self.assertEqual(len(app.get("plotly_chart")), 0)


if __name__ == "__main__":
    unittest.main()
