"""Stable source keys shared by report rows and the Java persistence layer."""

import hashlib
import json


def report_source_key(visit_id, fact_id):
    if not fact_id:
        return ""
    text = f"{visit_id or ''}:{fact_id}"
    return "REPORT-" + hashlib.sha1(text.encode("utf-8")).hexdigest()[:14].upper()


def dump_fact_ids(ids):
    values = []
    for item in ids or []:
        value = str(item or "").strip()
        if value and value not in values:
            values.append(value)
    return json.dumps(values, ensure_ascii=False)


def load_fact_ids(value):
    if not value:
        return []
    try:
        parsed = json.loads(value)
    except (TypeError, ValueError):
        return []
    return [str(item) for item in parsed if item] if isinstance(parsed, list) else []
