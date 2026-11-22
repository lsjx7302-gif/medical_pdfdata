"""MySQL access facade.

The implementation is split into mixins so schema changes, terminology sync,
report writes, fact writes and archives stay separate. ``MySQLClient`` keeps
the public method names used by the rest of the project.
"""

import pymysql

from config.settings import db_auto_migrate_enabled, get_env
from db.archive_repository import ArchiveRepositoryMixin
from db.base_repository import BaseRepositoryMixin
from db.fact_repository import FactRepositoryMixin
from db.helpers import (
    bp_abnormal_level,
    ensure_icd11_normalized_terms,
    extract_first_datetime,
    format_bp_value,
    max_number,
    normalize_decimal,
    normalize_mysql_datetime,
    pick_related_diagnosis,
)
from db.report_repository import ReportRepositoryMixin
from db.schema import SchemaMixin
from db.terminology_repository import TerminologyRepositoryMixin


class MySQLClient(
    SchemaMixin,
    TerminologyRepositoryMixin,
    ReportRepositoryMixin,
    FactRepositoryMixin,
    ArchiveRepositoryMixin,
    BaseRepositoryMixin,
):
    def __init__(self, initialize=True):
        self.conn = pymysql.connect(
            host=get_env("MEDICAL_DB_HOST", "localhost"),
            port=int(get_env("MEDICAL_DB_PORT", "3306")),
            user=get_env("MEDICAL_DB_USER", "root"),
            password=get_env("MEDICAL_DB_PASSWORD", "root"),
            charset="utf8mb4"
        )
        self.cursor = self.conn.cursor()

        # 建库是幂等引导；表结构由 Alembic 管理。
        # API 只读查询传 initialize=False，跳过所有初始化。
        if initialize:
            self.cursor.execute(
                "CREATE DATABASE IF NOT EXISTS medical CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
            self.conn.commit()
        self.conn.select_db("medical")

        if initialize and db_auto_migrate_enabled():
            # 仅开发/一次性环境：运行期自动建表并补列，生产禁止。
            self.ensure_tables()
        elif initialize:
            self._assert_clinical_schema()

    def _assert_clinical_schema(self):
        """Fail fast with an actionable message when Alembic was not run."""
        try:
            self.cursor.execute("SELECT 1 FROM visit LIMIT 1")
        except pymysql.err.ProgrammingError as exc:
            raise RuntimeError(
                "临床表不存在或未迁移：请先在 python-service 执行 "
                "`alembic upgrade head`；仅开发环境可设置 "
                "MEDICAL_DB_AUTO_MIGRATE=1 允许运行期建表。"
            ) from exc
