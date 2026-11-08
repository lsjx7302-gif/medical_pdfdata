import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class MigrationTests(unittest.TestCase):
    def test_baseline_covers_current_schema(self):
        path = ROOT / "migrations" / "versions" / "0001_baseline.py"
        spec = importlib.util.spec_from_file_location("alembic_baseline", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertEqual(module.revision, "0001_baseline")
        self.assertIsNone(module.down_revision)
        self.assertEqual(len(module.TABLES), 24)
        for table in ("patient_info", "blood_pressure", "diagnosis_info", "lab_info"):
            self.assertIn(table, module.TABLES)
        self.assertGreaterEqual(len(module.ALTERS), 40)

    def test_alembic_and_pyproject_files_exist(self):
        self.assertTrue((ROOT / "alembic.ini").is_file())
        self.assertTrue((ROOT / "pyproject.toml").is_file())
        self.assertTrue((ROOT / "migrations" / "env.py").is_file())


if __name__ == "__main__":
    unittest.main()
