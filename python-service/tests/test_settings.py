import os
import unittest
from unittest.mock import patch

from config.settings import (
    MANUAL_CONFIG_DIR,
    Settings,
    archive_retention_days,
    bp_llm_enabled,
    get_env,
    get_settings,
    load_api_config,
    reload_settings,
)


class SettingsTests(unittest.TestCase):
    def test_settings_object_and_reload(self):
        settings = get_settings()
        self.assertIsInstance(settings, Settings)
        self.assertTrue(settings.medical_db_host)
        self.assertIsInstance(reload_settings(), Settings)

    def test_direct_environment_wins(self):
        with patch.dict(os.environ, {"MEDICAL_DB_HOST": "db.example"}, clear=False):
            self.assertEqual(get_env("MEDICAL_DB_HOST"), "db.example")

    def test_api_config_from_env(self):
        with patch.dict(
            os.environ,
            {
                "MEDICAL_API_PORT": "9090",
                "MEDICAL_API_KEY": "secret",
                "MEDICAL_API_PUBLIC_BASE_URL": "https://api.example.com/",
            },
            clear=False,
        ):
            config = load_api_config()
        self.assertEqual(config.port, 9090)
        self.assertEqual(config.api_key, "secret")
        self.assertEqual(config.public_base_url, "https://api.example.com")
        self.assertGreater(config.max_upload_bytes, 0)

    def test_archive_retention_values(self):
        with patch.dict(
            os.environ, {"MEDICAL_ARCHIVE_RETENTION_DAYS": "0"}, clear=False
        ):
            self.assertEqual(archive_retention_days(), 0)
        with patch.dict(
            os.environ, {"MEDICAL_ARCHIVE_RETENTION_DAYS": "-1"}, clear=False
        ):
            self.assertEqual(archive_retention_days(), -1)
        with patch.dict(
            os.environ, {"MEDICAL_ARCHIVE_RETENTION_DAYS": "abc"}, clear=False
        ):
            self.assertIsNone(archive_retention_days())

    def test_bp_llm_flag(self):
        with patch.dict(os.environ, {"MEDICAL_BP_LLM": "0"}, clear=False):
            self.assertFalse(bp_llm_enabled(None))
        self.assertTrue(bp_llm_enabled(True))

    def test_manual_config_directory(self):
        self.assertTrue((MANUAL_CONFIG_DIR / "blood_pressure_corrections.json").is_file())
        self.assertTrue((MANUAL_CONFIG_DIR / "blood_pressure_additions.json").is_file())
        self.assertTrue((MANUAL_CONFIG_DIR / "duplicate_medical_records.json").is_file())

    def test_core_settings_shim(self):
        from core.settings import get_env as shim_get_env

        self.assertEqual(shim_get_env("MEDICAL_DB_HOST"), get_env("MEDICAL_DB_HOST"))


if __name__ == "__main__":
    unittest.main()
