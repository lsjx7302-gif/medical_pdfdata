class BaseRepositoryMixin:
    def ensure_visit_exists(self, visit_id):

        sql = "SELECT visit_id FROM visit WHERE visit_id=%s"
        self.cursor.execute(sql, (visit_id,))
        res = self.cursor.fetchone()

        if not res:
            insert_sql = """
            INSERT INTO visit (visit_id)
            VALUES (%s)
            """
            self.cursor.execute(insert_sql, (visit_id,))
            self.conn.commit()

    def upsert_patient(self, patient):
        sql = """
        INSERT INTO patient_info (patient_id, gender, age, masked_name, masked_identifier)
        VALUES (%s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            gender=VALUES(gender),
            age=VALUES(age),
            masked_name=VALUES(masked_name),
            masked_identifier=VALUES(masked_identifier)
        """
        self.cursor.execute(sql, (
            patient["patient_id"],
            patient["gender"],
            patient["age"],
            patient["masked_name"],
            patient["masked_identifier"]
        ))

    def close(self):
        self.cursor.close()
        self.conn.close()
