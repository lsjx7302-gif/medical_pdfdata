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

    def test_runtime_schema_matches_alembic_baseline(self):
        """db/schema.py must not drift from the Alembic-owned clinical schema."""
        import inspect
        import re

        from db.schema import SchemaMixin

        path = ROOT / "migrations" / "versions" / "0001_baseline.py"
        spec = importlib.util.spec_from_file_location("alembic_baseline_parity", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        source = inspect.getsource(SchemaMixin.ensure_tables)
        ddl_tables = set(
            re.findall(
                r"CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS\s+`?(\w+)`?",
                source,
                re.IGNORECASE,
            )
        )
        self.assertEqual(ddl_tables, set(module.TABLES))

    def test_review_support_migration_shape(self):
        path = ROOT / "migrations" / "versions" / "0002_review_support.py"
        spec = importlib.util.spec_from_file_location("alembic_review_support", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertEqual(module.revision, "0002_review_support")
        self.assertEqual(module.down_revision, "0001_baseline")
        alters = "\n".join(module.ALTERS)
        for fragment in (
            "clinical_indicator ADD COLUMN source_fact_id",
            "clinical_indicator ADD COLUMN source_key",
            "diagnosis_info ADD COLUMN source_fact_ids_json",
            "diagnosis_info ADD COLUMN is_noise",
            "lab_info ADD COLUMN source_fact_id",
            "lab_info ADD COLUMN review_status",
            "blood_pressure ADD COLUMN is_suppressed",
            "diagnosis ADD COLUMN manual_change_id",
            "medical_event ADD COLUMN review_status",
            "medical_record ADD COLUMN structured_json_version",
        ):
            self.assertIn(fragment, alters)
        self.assertGreaterEqual(len(module.ALTERS), 35)
        self.assertGreaterEqual(len(module.DOWNGRADES), 35)

    def test_alembic_and_pyproject_files_exist(self):
        self.assertTrue((ROOT / "alembic.ini").is_file())
        self.assertTrue((ROOT / "pyproject.toml").is_file())
        self.assertTrue((ROOT / "migrations" / "env.py").is_file())


if __name__ == "__main__":
    unittest.main()
