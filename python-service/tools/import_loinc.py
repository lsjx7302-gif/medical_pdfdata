"""Import the official LOINC release files into MySQL.

Usage:
    python tools/import_loinc.py --dir data/raw/lonic2.80 --version 2.80

The official release directory is not committed. After a successful import the
directory may be deleted; the MySQL tables become the runtime copy.

Imported tables:
    loinc_concept                  full Loinc.csv (all columns/rows)
    loinc_map_to                   MapTo.csv (deprecated -> replacement)
    loinc_zh_cn                    zhCN5 linguistic variant (Chinese names)
    loinc_universal_lab_orders     Universal Lab Orders value set
    loinc_release                  release metadata
"""

import argparse
import csv
import glob
import sys
from pathlib import Path

from db.mysql_client import MySQLClient

# (CSV header, MySQL column)
MAIN_FIELDS = [
    ("LOINC_NUM", "loinc_num"),
    ("COMPONENT", "component"),
    ("PROPERTY", "property"),
    ("TIME_ASPCT", "time_aspct"),
    ("SYSTEM", "system_name"),
    ("SCALE_TYP", "scale_typ"),
    ("METHOD_TYP", "method_typ"),
    ("CLASS", "loinc_class"),
    ("VersionLastChanged", "version_last_changed"),
    ("CHNG_TYPE", "chng_type"),
    ("DefinitionDescription", "definition_description"),
    ("STATUS", "status"),
    ("CONSUMER_NAME", "consumer_name"),
    ("CLASSTYPE", "class_type"),
    ("FORMULA", "formula"),
    ("EXMPL_ANSWERS", "example_answers"),
    ("SURVEY_QUEST_TEXT", "survey_question_text"),
    ("SURVEY_QUEST_SRC", "survey_question_source"),
    ("UNITSREQUIRED", "units_required"),
    ("RELATEDNAMES2", "related_names"),
    ("SHORTNAME", "short_name"),
    ("ORDER_OBS", "order_obs"),
    ("HL7_FIELD_SUBFIELD_ID", "hl7_field_subfield_id"),
    ("EXTERNAL_COPYRIGHT_NOTICE", "external_copyright_notice"),
    ("EXAMPLE_UNITS", "example_units"),
    ("LONG_COMMON_NAME", "long_common_name"),
    ("EXAMPLE_UCUM_UNITS", "example_ucum_units"),
    ("STATUS_REASON", "status_reason"),
    ("STATUS_TEXT", "status_text"),
    ("CHANGE_REASON_PUBLIC", "change_reason_public"),
    ("COMMON_TEST_RANK", "common_test_rank"),
    ("COMMON_ORDER_RANK", "common_order_rank"),
    ("HL7_ATTACHMENT_STRUCTURE", "hl7_attachment_structure"),
    ("EXTERNAL_COPYRIGHT_LINK", "external_copyright_link"),
    ("PanelType", "panel_type"),
    ("AskAtOrderEntry", "ask_at_order_entry"),
    ("AssociatedObservations", "associated_observations"),
    ("VersionFirstReleased", "version_first_released"),
    ("ValidHL7AttachmentRequest", "valid_hl7_attachment_request"),
    ("DisplayName", "display_name"),
]
MAIN_RANK_COLUMNS = {"common_test_rank", "common_order_rank"}

ZH_FIELDS = [
    ("LOINC_NUM", "loinc_num"),
    ("COMPONENT", "component"),
    ("PROPERTY", "property"),
    ("TIME_ASPCT", "time_aspct"),
    ("SYSTEM", "system_name"),
    ("SCALE_TYP", "scale_typ"),
    ("METHOD_TYP", "method_typ"),
    ("CLASS", "loinc_class"),
    ("SHORTNAME", "short_name"),
    ("LONG_COMMON_NAME", "long_common_name"),
    ("RELATEDNAMES2", "related_names"),
    ("LinguisticVariantDisplayName", "display_name"),
]

UNIVERSAL_FIELDS = [
    ("LOINC_NUM", "loinc_num"),
    ("LONG_COMMON_NAME", "long_common_name"),
    ("ORDER_OBS", "order_obs"),
]

MAP_FIELDS = [
    ("LOINC", "old_code"),
    ("MAP_TO", "new_code"),
    ("COMMENT", "comment_text"),
]

BATCH_SIZE = 500


def _find(directory, relative, pattern=None):
    path = Path(directory) / relative
    if pattern:
        matches = sorted(path.parent.glob(pattern)) if path.parent.exists() else []
        return matches[0] if matches else None
    return path if path.is_file() else None


def _rows(path, fields, version, rank_columns=None):
    rank_columns = rank_columns or set()
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            values = []
            for source, _target in fields:
                value = row.get(source, "")
                if _target in rank_columns:
                    text = str(value).strip()
                    value = int(text) if text.isdigit() else None
                values.append(value)
            values.append(version)
            yield values


def _insert(cursor, table, fields, path, version, rank_columns=None):
    columns = [target for _source, target in fields] + ["release_version"]
    sql = (
        f"INSERT INTO {table} ({', '.join(columns)}) VALUES "
        f"({', '.join(['%s'] * len(columns))})"
    )
    batch = []
    count = 0
    for values in _rows(path, fields, version, rank_columns):
        batch.append(values)
        if len(batch) >= BATCH_SIZE:
            cursor.executemany(sql, batch)
            count += len(batch)
            batch.clear()
            if count % 10000 == 0:
                print(f"  {table}: {count} rows", flush=True)
    if batch:
        cursor.executemany(sql, batch)
        count += len(batch)
    return count


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dir", default="data/raw/lonic2.80")
    parser.add_argument("--version", default="2.80")
    parser.add_argument("--released-on", default="2025-02-26")
    args = parser.parse_args()

    main_csv = _find(args.dir, "LoincTable/Loinc.csv")
    if not main_csv:
        raise SystemExit(f"Loinc.csv not found under {args.dir}")

    map_csv = _find(args.dir, "LoincTable/MapTo.csv")
    zh_csv = _find(
        args.dir,
        "AccessoryFiles/LinguisticVariants/zhCN5LinguisticVariant.csv",
        "zhCN*LinguisticVariant.csv",
    )
    universal_csv = _find(
        args.dir,
        "AccessoryFiles/LoincUniversalLabOrdersValueSet/LoincUniversalLabOrdersValueSet.csv",
    )

    client = MySQLClient()
    cursor = client.cursor
    try:
        for table in (
            "loinc_concept", "loinc_map_to", "loinc_zh_cn",
            "loinc_universal_lab_orders", "loinc_release",
        ):
            cursor.execute(
                f"DELETE FROM {table} WHERE release_version=%s", (args.version,)
            )
        client.conn.commit()

        print(f"importing {main_csv} ...", flush=True)
        concept_count = _insert(
            cursor, "loinc_concept", MAIN_FIELDS, main_csv, args.version,
            MAIN_RANK_COLUMNS,
        )
        client.conn.commit()

        map_count = 0
        if map_csv:
            print(f"importing {map_csv} ...", flush=True)
            map_count = _insert(
                cursor, "loinc_map_to", MAP_FIELDS, map_csv, args.version
            )
            client.conn.commit()

        zh_count = 0
        if zh_csv:
            print(f"importing {zh_csv} ...", flush=True)
            zh_count = _insert(
                cursor, "loinc_zh_cn", ZH_FIELDS, zh_csv, args.version
            )
            client.conn.commit()

        universal_count = 0
        if universal_csv:
            print(f"importing {universal_csv} ...", flush=True)
            universal_count = _insert(
                cursor, "loinc_universal_lab_orders", UNIVERSAL_FIELDS,
                universal_csv, args.version,
            )
            client.conn.commit()

        cursor.execute(
            """
            INSERT INTO loinc_release
            (release_version, released_on, source_dir, concept_count,
             map_to_count, zh_cn_count, universal_count)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (
                args.version, args.released_on, str(Path(args.dir).resolve()),
                concept_count, map_count, zh_count, universal_count,
            ),
        )
        client.conn.commit()
    except Exception:
        client.conn.rollback()
        raise
    finally:
        client.close()

    print(
        f"done: loinc_concept={concept_count}, loinc_map_to={map_count}, "
        f"loinc_zh_cn={zh_count}, loinc_universal_lab_orders={universal_count}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
