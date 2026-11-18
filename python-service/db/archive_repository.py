import json


class ArchiveRepositoryMixin:
    def insert_record(self, visit_id, raw_text, structured_json, retention_days=None):
        """Archive the full text + JSON for one visit.

        ``retention_days`` semantics:
        - positive: keep one snapshot per visit and purge archives older than N days;
        - 0: do not archive at all (structured tables are still written);
        - negative/None: keep one snapshot per visit, never purge by age.
        """
        # 关键：防止外键错误；即使不存全文，后续事实表也要用到 visit。
        self.ensure_visit_exists(visit_id)

        if retention_days is not None:
            retention_days = int(retention_days)
        if retention_days == 0:
            return False

        # 同一个 visit 只保留最新一次运行的快照。
        self.cursor.execute(
            "DELETE FROM medical_record WHERE visit_id=%s", (visit_id,)
        )
        if retention_days is not None and retention_days > 0:
            self.cursor.execute(
                "DELETE FROM medical_record "
                "WHERE created_at < NOW() - INTERVAL %s DAY",
                (retention_days,),
            )

        sql = """
        INSERT INTO medical_record
        (visit_id, raw_text, structured_json)
        VALUES (%s, %s, %s)
        """

        self.cursor.execute(sql, (
            visit_id,
            raw_text,
            json.dumps(structured_json, ensure_ascii=False)
        ))

        self.conn.commit()
        return True

    def prune_medical_records(self, retention_days):
        """Delete full-text archives outside the retention window.

        Returns the number of deleted rows. Negative values keep everything;
        zero clears the table (use with an explicit confirmation in tools).
        """
        retention_days = int(retention_days)
        if retention_days < 0:
            return 0
        if retention_days == 0:
            self.cursor.execute("DELETE FROM medical_record")
        else:
            self.cursor.execute(
                "DELETE FROM medical_record "
                "WHERE created_at < NOW() - INTERVAL %s DAY",
                (retention_days,),
            )
        deleted = self.cursor.rowcount
        self.conn.commit()
        return deleted
