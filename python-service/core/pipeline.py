import re
from pathlib import Path

from config.settings import get_env
from core.ingest.chunker import split_text
from core.extraction.rules import (
    extract_by_rules,
    extract_from_chunk,
    has_target_fields,
)
from core.extraction.text import (
    normalize_medical_text,
)
from core.extraction.bp_llm import enrich_dynamic_bp_records
from core.extraction.diagnosis import clean_diagnosis_content
from core.extraction.lab_results import extract_lab_results
from core.knowledge.facts import build_standardized_facts
from core.extraction.fusion import merge_results
from core.ingest.pdf_parser import pdf_to_document
from core.perf import timer
from core.knowledge.terminology import TerminologyService
from core.domain_rules import CHUNK_MEDICAL_KEYWORDS, SEMANTIC_KEYWORDS


FAST_CHUNK_SIZE = 1800
FAST_CHUNK_OVERLAP = 150
FAST_LLM_MAX_CHUNKS = 6


def is_valid_text(text):
    text = normalize_medical_text(text)
    if not text or len(text) < 5:
        return False

    if any(keyword in text for keyword in CHUNK_MEDICAL_KEYWORDS):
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


def clean_merged_diagnoses(diagnoses):
    cleaned = []
    for item in diagnoses or []:
        if not isinstance(item, dict):
            continue
        content = clean_diagnosis_content(item.get("content", ""))
        if not content:
            continue
        item = dict(item)
        item["content"] = content
        cleaned.append(item)
    return cleaned


def normalize_mode(mode=None):
    # 医疗抽取默认走精确模式；fast 仅保留给内部兼容/排障，不再作为默认值。
    value = (mode or get_env("MEDICAL_EXTRACT_MODE") or "accurate").strip().lower()
    return value if value in {"fast", "accurate"} else "accurate"


def run(pdf_path, mode=None, learned_terms=None, bp_llm=None):
    mode = normalize_mode(mode)
    pdf_path = str(pdf_path)

    print("\n====================")
    print("[PIPELINE] start:", pdf_path)
    print("[PIPELINE] mode:", mode)
    print("====================\n")

    with timer("PDF parse"):
        document = pdf_to_document(pdf_path)
        text = document.get("full_text", "")

    print("[PIPELINE] text length:", len(text))
    if not text or len(text) < 10:
        return {"error": "pdf_empty"}

    normalized_text = normalize_medical_text(text)
    normalized_pages = [
        {
            "page": page.get("page"),
            "text": normalize_medical_text(page.get("text", "")),
        }
        for page in document.get("pages", [])
    ]
    with timer("Full-text rules"):
        full_text_rules = extract_by_rules(normalized_text, pages=normalized_pages)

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
        # LLM fallback results bypass the rule-level diagnosis cleaner; apply
        # the same prose filter to every source before facts/reports are built.
        final["diagnoses"] = clean_merged_diagnoses(final.get("diagnoses"))
        if final.get("diagnosis"):
            cleaned_diagnosis = clean_diagnosis_content(final["diagnosis"])
            final["diagnosis"] = cleaned_diagnosis or final["diagnosis"]
        # Lab results are extracted from the cleaned full text with rules; the
        # LLM's lab list is intentionally not trusted to invent values/units.
        final["lab_results"] = extract_lab_results(
            normalized_text, pages=normalized_pages
        )
        # Lab terminology is resolved directly in the report layer for the
        # first version; feeding every lab item through the review queue would
        # add dozens of pending rows without LOINC codes yet.
        final["normalized_terms"] = TerminologyService(
            learned_terms=learned_terms
        ).normalize_extraction(final, include_lab_results=False)
        final = enrich_dynamic_bp_records(
            document,
            normalized_text,
            final,
            enabled=bp_llm,
        )
        final.update(
            build_standardized_facts(
                normalized_text, final, pdf_path=pdf_path, document=document
            )
        )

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


def run_batch(pdf_dir="data/raw/pdf", mode=None, learned_terms=None, bp_llm=None):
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
            result = run(
                pdf_path,
                mode=mode,
                learned_terms=learned_terms,
                bp_llm=bp_llm,
            )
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
