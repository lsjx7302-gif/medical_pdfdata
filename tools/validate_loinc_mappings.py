"""Validate LOINC mappings in the local concept library.

The official LOINC 2.80 release is imported into MySQL by
``tools/import_loinc.py``. This tool reads the imported table by default and
falls back to the official CSV if the database is empty or unavailable:

    python tools/validate_loinc_mappings.py
    python tools/validate_loinc_mappings.py --source csv --csv PATH
"""

import argparse
import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOGS = [
    ROOT / "assets" / "terminology" / "concepts.json",
    ROOT / "assets" / "terminology" / "catalog_v1_priority.json",
]
DEFAULT_CSV = [
    ROOT / "data" / "raw" / "lonic2.80" / "LoincTable" / "Loinc.csv",
    ROOT / "data" / "raw" / "loinc" / "2.80" / "LoincTable" / "Loinc.csv",
    ROOT / "data" / "raw" / "loinc" / "2.80" / "Loinc.csv",
    ROOT / "data" / "raw" / "lonic2.80" / "Loinc.csv",
]
LOINC_VERSION = "2.80"
CODE_RE = re.compile(r"^\d{3,7}-\d$")
ALLOWED_EQUIVALENCE = {"equivalent", "related", "broader", "narrower"}


def find_csv(explicit):
    if explicit:
        path = Path(explicit)
        if path.is_file():
            return path
        raise SystemExit(f"LOINC CSV not found: {path}")
    for path in DEFAULT_CSV:
        if path.is_file():
            return path
    raise SystemExit(
        "LOINC CSV not found and MySQL has no imported LOINC 2.80 data. "
        "Run tools/import_loinc.py or pass --csv PATH."
    )


def load_mappings():
    concepts = {}
    for path in CATALOGS:
        data = json.loads(path.read_text(encoding="utf-8"))
        for concept in data.get("concepts", []):
            if concept.get("term_type") != "laboratory":
                continue
            concept_id = concept["local_concept_id"]
            mappings = concept.get("external_mappings", []) or []
            existing = concepts.get(concept_id)
            if existing is not None and existing != mappings:
                raise SystemExit(
                    f"{concept_id} has conflicting mappings across catalogs"
                )
            concepts[concept_id] = mappings
    return concepts


def needed_codes(concepts):
    codes = set()
    for mappings in concepts.values():
        for mapping in mappings:
            if mapping.get("system") == "LOINC" and mapping.get("code"):
                codes.add(mapping["code"])
    return sorted(codes)


def load_release_from_db(codes, version):
    from db.mysql_client import MySQLClient

    client = MySQLClient()
    try:
        cursor = client.cursor
        cursor.execute(
            "SELECT COUNT(*) FROM loinc_concept WHERE release_version=%s",
            (version,),
        )
        if not cursor.fetchone()[0]:
            return None
        placeholders = ", ".join(["%s"] * len(codes))
        cursor.execute(
            "SELECT loinc_num, status, long_common_name FROM loinc_concept "
            f"WHERE release_version=%s AND loinc_num IN ({placeholders})",
            (version, *codes),
        )
        return {
            code: {"STATUS": status, "LONG_COMMON_NAME": title}
            for code, status, title in cursor.fetchall()
        }
    finally:
        client.close()


def load_release_from_csv(path, codes):
    wanted = set(codes)
    release = {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            if row["LOINC_NUM"] in wanted:
                release[row["LOINC_NUM"]] = {
                    "STATUS": row.get("STATUS", ""),
                    "LONG_COMMON_NAME": row.get("LONG_COMMON_NAME", ""),
                }
    return release


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", choices=["auto", "db", "csv"], default="auto")
    parser.add_argument("--csv", help="path to the official Loinc.csv")
    parser.add_argument("--version", default=LOINC_VERSION)
    args = parser.parse_args()

    concepts = load_mappings()
    codes = needed_codes(concepts)
    release = None
    source = ""

    if args.source in ("auto", "db"):
        try:
            release = load_release_from_db(codes, args.version)
            if release:
                source = f"MySQL loinc_concept release {args.version}"
        except Exception as exc:
            if args.source == "db":
                raise SystemExit(f"cannot read LOINC from MySQL: {exc}")
            print(f"[WARN] MySQL LOINC read failed, falling back to CSV: {exc}")

    if release is None and args.source in ("auto", "csv"):
        csv_path = find_csv(args.csv)
        release = load_release_from_csv(csv_path, codes)
        source = str(csv_path)

    if release is None:
        raise SystemExit("no LOINC release source available")

    errors = []
    active_checked = 0
    for concept_id, mappings in concepts.items():
        loinc = [m for m in mappings if m.get("system") == "LOINC"]
        if not loinc:
            errors.append(f"{concept_id}: no LOINC mapping")
            continue
        preferred = [m for m in loinc if m.get("preferred")]
        if len(preferred) != 1:
            errors.append(f"{concept_id}: expected exactly one preferred mapping")
        for mapping in loinc:
            code = mapping.get("code", "")
            if not CODE_RE.match(code):
                errors.append(f"{concept_id}: invalid LOINC code {code!r}")
                continue
            row = release.get(code)
            if not row:
                errors.append(f"{concept_id}: {code} not found in {source}")
                continue
            if row.get("STATUS") != "ACTIVE":
                errors.append(f"{concept_id}: {code} status is {row.get('STATUS')}")
                continue
            active_checked += 1
            if mapping.get("version") != args.version:
                errors.append(f"{concept_id}: {code} version {mapping.get('version')}")
            expected_title = row.get("LONG_COMMON_NAME", "")
            if mapping.get("title") != expected_title:
                errors.append(
                    f"{concept_id}: {code} title mismatch\n"
                    f"  stored: {mapping.get('title')!r}\n"
                    f"  LOINC:  {expected_title!r}"
                )
            if mapping.get("equivalence") not in ALLOWED_EQUIVALENCE:
                errors.append(
                    f"{concept_id}: {code} equivalence {mapping.get('equivalence')!r}"
                )

    if errors:
        print(f"FAILED: {len(errors)} problem(s); checked {active_checked} ACTIVE codes")
        for error in errors:
            print(" -", error)
        return 1
    print(
        f"OK: {len(concepts)} lab concepts / {active_checked} ACTIVE LOINC "
        f"codes verified against {source}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
