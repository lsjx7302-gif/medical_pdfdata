"""Write or verify the internal API contract snapshot.

Java's contract test reads the committed snapshot. Regenerate it whenever an
``/internal/v1`` request/response model changes:

    PYTHONPATH=. python tools/export_internal_openapi.py
"""

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from api.contract_schema import build_internal_contract  # noqa: E402
from api.main import app  # noqa: E402

SNAPSHOT = PROJECT_ROOT.parent / "docs" / "contracts" / "internal-openapi.json"


def render():
    contract = build_internal_contract(app.openapi())
    return json.dumps(contract, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="fail when the committed snapshot is stale instead of rewriting it",
    )
    args = parser.parse_args()
    rendered = render()

    if args.check:
        if not SNAPSHOT.is_file():
            raise SystemExit(f"missing contract snapshot: {SNAPSHOT}")
        if SNAPSHOT.read_text(encoding="utf-8") != rendered:
            raise SystemExit(
                "contract snapshot is stale; run tools/export_internal_openapi.py"
            )
        print("contract snapshot is up to date")
        return

    SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
    SNAPSHOT.write_text(rendered, encoding="utf-8")
    print(f"wrote {SNAPSHOT}")


if __name__ == "__main__":
    main()
