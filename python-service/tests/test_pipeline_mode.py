import unittest
from unittest.mock import patch

from core.pipeline import normalize_mode


class NormalizeModeTests(unittest.TestCase):
    def test_default_is_accurate_when_mode_and_env_absent(self):
        with patch("core.pipeline.get_env", return_value=None):
            self.assertEqual(normalize_mode(), "accurate")

    def test_blank_mode_falls_back_to_accurate(self):
        with patch("core.pipeline.get_env", return_value=None):
            self.assertEqual(normalize_mode("  "), "accurate")

    def test_invalid_mode_falls_back_to_accurate(self):
        with patch("core.pipeline.get_env", return_value=None):
            self.assertEqual(normalize_mode("turbo"), "accurate")

    def test_explicit_fast_remains_supported_for_internal_compat(self):
        with patch("core.pipeline.get_env", return_value=None):
            self.assertEqual(normalize_mode("fast"), "fast")

    def test_env_can_still_select_fast_for_internal_compat(self):
        with patch("core.pipeline.get_env", return_value="fast"):
            self.assertEqual(normalize_mode(), "fast")


if __name__ == "__main__":
    unittest.main()
