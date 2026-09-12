import os
import re
from pathlib import Path

from core.ingest.chunker import split_text
from core.extraction.rules import (
    extract_by_rules,
    extract_from_chunk,
    has_target_fields,
)
from core.extraction.text import (
    normalize_medical_text,
)
from core.knowledge.facts import build_standardized_facts
from core.extraction.fusion import merge_results
from core.ingest.pdf_parser import pdf_to_text
from core.perf import timer
from core.knowledge.terminology import TerminologyService


FAST_CHUNK_SIZE = 1800
FAST_CHUNK_OVERLAP = 150
FAST_LLM_MAX_CHUNKS = 6

SEMANTIC_KEYWORDS = (
    "诊断", "入院诊断", "出院诊断", "初步诊断", "修正诊断",
    "考虑", "疑似", "可能", "不除外", "待排", "否认", "病史",
    "会诊", "会诊意见", "病情及诊疗情况", "印象",
    "璇婃柇", "鍏ラ櫌璇婃柇", "鍑洪櫌璇婃柇", "鑰冭檻",
    "鐤戜技", "鍚﹁", "鐥呭彶", "浼氳瘖",
)


def is_valid_text(text):
    text = normalize_medical_text(text)
    if not text or len(text) < 5:
        return False

    medical_keywords = [
        "血压", "心率", "主诉", "诊断", "患者", "姓名", "性别", "年龄",
        "检查", "mmHg", "收缩压", "舒张压", "入院情况", "入院诊断", "出院诊断",
        "琛€鍘", "蹇冪巼", "涓昏瘔", "璇婃柇", "鎮ｈ€", "濮撳悕",
        "鎬у埆", "骞撮緞", "妫€鏌", "鏀剁缉鍘", "鑸掑紶鍘",
    ]
    if any(keyword in text for keyword in medical_keywords):
        return True

    chinese = len([c for c in text if "\u4e00" <= c <= "\u9fff"])
    return bool(text) and chinese / len(text) > 0.05


def normalized_chunk_key(chunk):
    return re.sub(r"\s+", "", chunk or "")


def chunk_has_semantic_value(chunk):
    compact = normalized_chunk_key(chunk)
    return any(keyword in compact for keyword in SEMANTIC_KEYWORDS)


def select_llm_chunks(text, mode, rule_data):
    chunks = split_text(text, chunk_size=FAST_CHUNK_SIZE, overlap=FAST_CHUNK_OVERLAP)
    selected = []
    seen = set()
    for chunk in chunks:
        if not is_valid_text(chunk):
            continue
        if not chunk_has_semantic_value(chunk):
            continue
        key = normalized_chunk_key(chunk)
        if key in seen:
            continue
        seen.add(key)
        selected.append(chunk)

    if mode == "fast":
        if has_target_fields(rule_data):
            return []
        return selected[:FAST_LLM_MAX_CHUNKS]
    return selected


def merge_full_text_rules(chunk_results, full_text_rules):
    final = merge_results([full_text_rules] + chunk_results) if chunk_results else dict(full_text_rules)

    for key in ("name", "masked_name", "masked_identifier", "patient_internal_id"):
        if full_text_rules.get(key):
            final[key] = full_text_rules[key]
    for key in ("blood_pressure_records", "admission_conditions", "diagnoses"):
        if full_text_rules.get(key):
            final[key] = full_text_rules[key]
    if full_text_rules.get("blood_pressure"):
        final["blood_pressure"] = full_text_rules["blood_pressure"]
    return final


def normalize_mode(mode=None):
    value = (mode or os.getenv("MEDICAL_EXTRACT_MODE") or "fast").strip().lower()
    return value if value in {"fast", "accurate"} else "fast"


def run(pdf_path, mode=None):
    mode = normalize_mode(mode)
    pdf_path = str(pdf_path)

    print("\n====================")
    print("[PIPELINE] start:", pdf_path)
    print("[PIPELINE] mode:", mode)
    print("====================\n")

    with timer("PDF parse"):
        text = pdf_to_text(pdf_path)

    print("[PIPELINE] text length:", len(text))
    if not text or len(text) < 10:
        return {"error": "pdf_empty"}

    normalized_text = normalize_medical_text(text)
    with timer("Full-text rules"):
        full_text_rules = extract_by_rules(normalized_text)

    with timer("Chunk select"):
        llm_chunks = select_llm_chunks(normalized_text, mode, full_text_rules)
    print("[PIPELINE] LLM candidate chunks:", len(llm_chunks))

    chunk_results = []
    with timer("LLM/chunk extraction"):
        for index, chunk in enumerate(llm_chunks):
            print(f"\n[CHUNK {index}] processing...")
            print("[CHUNK TEXT LENGTH]", len(chunk))
            try:
                result = extract_from_chunk(chunk)
                print("[CHUNK RESULT]", "success" if isinstance(result, dict) else type(result).__name__)
                chunk_results.append(result)
            except Exception as exc:
                print("[CHUNK ERROR]", exc)

    if not full_text_rules and not chunk_results:
        return {
            "error": "no_valid_extraction",
            "message": "no valid medical information extracted",
        }

    with timer("Merge/facts/terminology"):
        final = merge_full_text_rules(chunk_results, full_text_rules)
        final["normalized_terms"] = TerminologyService().normalize_extraction(final)
        final.update(build_standardized_facts(normalized_text, final, pdf_path=pdf_path))

    print("\n====================")
    print("[PIPELINE DONE]")
    print("====================\n")

    return {
        "raw": final,
        "raw_text": text,
        "chunks": len(llm_chunks),
        "pdf_path": pdf_path,
        "mode": mode,
        "status": "success",
    }


def run_batch(pdf_dir="data/raw/pdf", mode=None):
    mode = normalize_mode(mode)
    pdf_dir = Path(pdf_dir)
    pdf_files = sorted(pdf_dir.glob("*.pdf"))

    if not pdf_files:
        return {
            "status": "error",
            "error": "no_pdf_files",
            "pdf_dir": str(pdf_dir),
            "results": [],
        }

    batch_results = []
    print("\n====================")
    print("[BATCH] pdf count:", len(pdf_files))
    print("[BATCH] mode:", mode)
    print("====================\n")

    for index, pdf_path in enumerate(pdf_files, start=1):
        print(f"\n[BATCH] ({index}/{len(pdf_files)}) {pdf_path}")
        try:
            result = run(pdf_path, mode=mode)
        except Exception as exc:
            result = {
                "status": "error",
                "error": str(exc),
                "pdf_path": str(pdf_path),
            }
        result["file_name"] = pdf_path.name
        batch_results.append(result)

    success_count = sum(1 for item in batch_results if item.get("status") == "success")
    return {
        "status": "success",
        "pdf_dir": str(pdf_dir),
        "mode": mode,
        "total": len(batch_results),
        "success": success_count,
        "failed": len(batch_results) - success_count,
        "results": batch_results,
    }
