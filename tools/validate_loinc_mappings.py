"""Validate LOINC mappings in the local concept library against an official release.

The official LOINC table is not committed (license + size). Put Loinc.csv under
data/raw/lonic2.80/LoincTable/Loinc.csv (or pass --csv) and run:

    python tools/validate_loinc_mappings.py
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
        "LOINC CSV not found. Put Loinc.csv under data/raw/lonic2.80/LoincTable/ "
        "or pass --csv PATH."
    )


def load_release(path):
    release = {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            release[row["LOINC_NUM"]] = row
    return release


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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", help="path to the official Loinc.csv")
    args = parser.parse_args()

    csv_path = find_csv(args.csv)
    release = load_release(csv_path)
    concepts = load_mappings()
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
                errors.append(f"{concept_id}: {code} not found in {csv_path.name}")
                continue
            if row.get("STATUS") != "ACTIVE":
                errors.append(f"{concept_id}: {code} status is {row.get('STATUS')}")
                continue
            active_checked += 1
            if mapping.get("version") != LOINC_VERSION:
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
        f"codes verified against {csv_path}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
