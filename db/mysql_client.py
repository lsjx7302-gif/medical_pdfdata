"""MySQL access facade.

The implementation is split into mixins so schema changes, terminology sync,
report writes, fact writes and archives stay separate. ``MySQLClient`` keeps
the public method names used by the rest of the project.
"""

import pymysql

from config.settings import get_env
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

        # 新环境首次运行：数据库不存在时先建库，再切换过去。
        # API 只读查询传 initialize=False，跳过建表和术语同步。
        if initialize:
            self.cursor.execute(
                "CREATE DATABASE IF NOT EXISTS medical CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
            self.conn.commit()
        self.conn.select_db("medical")

        if initialize:
            self.ensure_tables()
