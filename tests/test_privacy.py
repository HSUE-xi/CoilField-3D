"""Keep public documentation URLs valid while detecting private path shapes."""

import unittest

from tools.check_privacy import PATTERNS


class PrivacyTests(unittest.TestCase):
    def test_public_urls_and_relative_paths_are_not_drive_paths(self):
        pattern = PATTERNS["absolute Windows path"]
        for text in ("https://docs.streamlit.io", "http://localhost:8501",
                     "src/visualization/plots.py", "docs/B_VALIDATION.md"):
            with self.subTest(text=text):
                self.assertIsNone(pattern.search(text))

    def test_absolute_path_shapes_are_still_rejected(self):
        # Assemble synthetic fixtures without storing any real workstation path.
        backslash = chr(92)
        windows = "X" + ":" + backslash + "sample" + backslash + "file.py"
        forward = "X" + ":" + "/" + "sample/file.py"
        for text in (windows, forward, "`" + windows + "`", '"' + forward + '"'):
            with self.subTest(style="drive"):
                self.assertIsNotNone(PATTERNS["absolute Windows path"].search(text))
        home = "/" + "home" + "/" + "sample/file.py"
        self.assertIsNotNone(PATTERNS["absolute home path"].search(home))
        unc = backslash*2 + "sample" + backslash + "share"
        self.assertIsNotNone(PATTERNS["UNC path"].search(unc))


if __name__ == "__main__":
    unittest.main()
