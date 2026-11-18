"""Seed terminology master data into a MySQL database.

This is the bootstrap step used before Java can write terminology_mapping rows
(FK to terminology_concept). It mirrors db/terminology_repository.sync_terminology
without requiring the caller to switch the hard-coded `medical` database.
"""

import argparse
import json
import re
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import pymysql  # noqa: E402

from config.settings import get_env  # noqa: E402
from core.knowledge.terminology import TerminologyService, normalize_term  # noqa: E402


def connect(database=None):
    return pymysql.connect(
        host=str(get_env("MEDICAL_DB_HOST", "localhost")),
        port=int(str(get_env("MEDICAL_DB_PORT", "3306"))),
        user=str(get_env("MEDICAL_DB_USER", "root")),
        password=str(get_env("MEDICAL_DB_PASSWORD", "root")),
        database=database,
        charset="utf8mb4",
        autocommit=False,
    )


def seed(database):
    if not re.fullmatch(r"[A-Za-z0-9_]+", database):
        raise SystemExit("database name must match [A-Za-z0-9_]+")

    service = TerminologyService()
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                f"CREATE DATABASE IF NOT EXISTS `{database}` "
                "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
        conn.select_db(database)
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO terminology_version (version_id, system_versions, status) "
                "VALUES (%s, %s, 'active') "
                "ON DUPLICATE KEY UPDATE system_versions=VALUES(system_versions), "
                "status='active'",
                (
                    service.version,
                    json.dumps(service.system_versions, ensure_ascii=False),
                ),
            )
            for concept in service.concepts:
                cur.execute(
                    "INSERT INTO terminology_concept "
                    "(concept_id, term_type, preferred_name, definition_text, "
                    "terminology_version) "
                    "VALUES (%s, %s, %s, %s, %s) "
                    "ON DUPLICATE KEY UPDATE term_type=VALUES(term_type), "
                    "preferred_name=VALUES(preferred_name), "
                    "definition_text=VALUES(definition_text), "
                    "terminology_version=VALUES(terminology_version), active=1",
                    (
                        concept["local_concept_id"],
                        concept["term_type"],
                        concept["preferred_name"],
                        concept.get("definition", ""),
                        service.version,
                    ),
                )
                for code in concept.get("external_mappings", []):
                    cur.execute(
                        "INSERT INTO terminology_concept_code "
                        "(concept_id, terminology_version, code_system, code_value, "
                        "code_version, equivalence, preferred) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s) "
                        "ON DUPLICATE KEY UPDATE equivalence=VALUES(equivalence), "
                        "preferred=VALUES(preferred)",
                        (
                            concept["local_concept_id"],
                            service.version,
                            code["system"],
                            code["code"],
                            code.get(
                                "version",
                                service.system_versions.get(code["system"], ""),
                            ),
                            code.get("equivalence", "related"),
                            int(bool(code.get("preferred"))),
                        ),
                    )
                for description in service.concept_descriptions(concept):
                    cur.execute(
                        "INSERT INTO terminology_description "
                        "(description_id, concept_id, terminology_version, term_text, "
                        "normalized_term, description_type, language_code, source_name, "
                        "status) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) "
                        "ON DUPLICATE KEY UPDATE concept_id=VALUES(concept_id), "
                        "term_text=VALUES(term_text), "
                        "normalized_term=VALUES(normalized_term), "
                        "description_type=VALUES(description_type), "
                        "language_code=VALUES(language_code), "
                        "source_name=VALUES(source_name), status=VALUES(status)",
                        (
                            description["description_id"],
                            concept["local_concept_id"],
                            service.version,
                            description["term"],
                            normalize_term(description["term"]),
                            description.get("description_type", "synonym"),
                            description.get("language", "zh-CN"),
                            description.get("source", "local"),
                            description.get("status", "active"),
                        ),
                    )
            for rule in service.rules:
                cur.execute(
                    "INSERT INTO terminology_rule "
                    "(rule_id, term_type, pattern_text, replacement_text, "
                    "terminology_version) "
                    "VALUES (%s, %s, %s, %s, %s) "
                    "ON DUPLICATE KEY UPDATE term_type=VALUES(term_type), "
                    "pattern_text=VALUES(pattern_text), "
                    "replacement_text=VALUES(replacement_text), "
                    "terminology_version=VALUES(terminology_version), active=1",
                    (
                        rule["id"],
                        rule.get("term_type"),
                        rule["pattern"],
                        rule.get("replacement", ""),
                        service.version,
                    ),
                )
        conn.commit()
        print(
            f"seeded {database}: {len(service.concepts)} concepts, "
            f"{len(service.rules)} rules, version {service.version}"
        )
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--database", required=True)
    args = parser.parse_args()
    seed(args.database)


if __name__ == "__main__":
    main()
