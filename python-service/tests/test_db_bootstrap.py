import os
import unittest
from unittest.mock import MagicMock, patch

import pymysql

from db.mysql_client import MySQLClient


class DbBootstrapTests(unittest.TestCase):
    """Runtime DDL is dev-only; Alembic owns the production schema."""

    def _connect(self):
        conn = MagicMock()
        conn.cursor.return_value = MagicMock()
        return conn

    def test_runtime_ddl_is_off_by_default(self):
        conn = self._connect()
        with patch.dict(os.environ, {"MEDICAL_DB_AUTO_MIGRATE": "0"}, clear=False):
            with patch("db.mysql_client.pymysql.connect", return_value=conn):
                with patch.object(MySQLClient, "ensure_tables") as ensure:
                    MySQLClient()
        ensure.assert_not_called()
        conn.cursor.return_value.execute.assert_any_call("SELECT 1 FROM visit LIMIT 1")

    def test_runtime_ddl_runs_only_when_explicitly_enabled(self):
        conn = self._connect()
        with patch.dict(os.environ, {"MEDICAL_DB_AUTO_MIGRATE": "1"}, clear=False):
            with patch("db.mysql_client.pymysql.connect", return_value=conn):
                with patch.object(MySQLClient, "ensure_tables") as ensure:
                    MySQLClient()
        ensure.assert_called_once()

    def test_missing_clinical_tables_raise_actionable_error(self):
        conn = self._connect()
        cursor = conn.cursor.return_value

        def execute(sql, *args):
            if "FROM visit" in sql:
                raise pymysql.err.ProgrammingError(1146, "Table 'visit' doesn't exist")

        cursor.execute.side_effect = execute
        with patch.dict(os.environ, {"MEDICAL_DB_AUTO_MIGRATE": "0"}, clear=False):
            with patch("db.mysql_client.pymysql.connect", return_value=conn):
                with self.assertRaises(RuntimeError) as raised:
                    MySQLClient()
        self.assertIn("alembic upgrade head", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
