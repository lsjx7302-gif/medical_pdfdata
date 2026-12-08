import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from core.pipeline import run, run_batch
from core.reporting.csv_io import update_overall_blood_pressure_report
from core.reporting.report import save_readable_reports
from core.knowledge.icd_api import ICDAPIClient
from core.orchestration import (  # re-exported for existing callers
    attach_record_identifiers,
    attach_report_rows,
    json_safe_result,
    prepare_result_for_outputs,
)
from db.legacy_writer import load_learned_terminology, save_to_mysql


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def console_result_summary(result):
    if not isinstance(result, dict):
        return result
    if "results" in result:
        return {
            "status": result.get("status"),
            "mode": result.get("mode"),
            "total": result.get("total"),
            "success": result.get("success"),
            "failed": result.get("failed"),
            "summary_path": result.get("summary_path"),
            "table_paths": result.get("table_paths"),
        }
    raw = result.get("raw", {}) or {}
    report_rows = result.get("report_rows", {}) or {}
    return {
        "status": result.get("status"),
        "mode": result.get("mode"),
        "pdf_path": result.get("pdf_path"),
        "patient_internal_id": result.get("patient_internal_id"),
        "visit_id": result.get("visit_id"),
        "llm_candidate_chunks": result.get("chunks"),
        "blood_pressure_facts": len(raw.get("blood_pressures", []) or []),
        "diagnosis_facts": len(raw.get("diagnosis_facts", []) or []),
        "bp_report_rows": len(report_rows.get("blood_pressure", []) or []),
        "diagnosis_report_rows": len(report_rows.get("diagnosis", []) or []),
        "lab_report_rows": len(report_rows.get("lab_result", []) or []),
        "db_status": result.get("db_status", ""),
        "table_paths": result.get("table_paths"),
        "error": result.get("error") or result.get("db_error", ""),
    }


def normalize_output_dir(output_dir):
    output_dir = Path(output_dir)
    if output_dir.exists() and output_dir.is_file():
        fallback = output_dir.with_name(f"{output_dir.name}_results")
        print(f"[WARN] 输出路径 {output_dir} 是文件，结果将保存到 {fallback}")
        return fallback
    return output_dir


def output_path_for_pdf(output_dir, pdf_path):
    pdf_path = Path(pdf_path)
    return Path(output_dir) / "json" / f"{pdf_path.stem}.json"


def run_single(pdf_path, output_dir, save_db=True, mode=None, bp_llm=None):
    learned_terms = load_learned_terminology() if save_db else []
    icd_client = ICDAPIClient()
    result = run(
        pdf_path,
        mode=mode,
        learned_terms=learned_terms,
        bp_llm=bp_llm,
    )
    prepare_result_for_outputs(result, pdf_path, icd_client=icd_client)
    if save_db:
        result = save_to_mysql(result, pdf_path, icd_client=icd_client)
        attach_report_rows(result, icd_client=icd_client)
    save_json(output_path_for_pdf(output_dir, pdf_path), json_safe_result(result))
    result["table_paths"] = update_overall_blood_pressure_report(output_dir, result)
    return result


BATCH_SUMMARY_KEEP = 5


def prune_batch_summaries(output_dir, keep=BATCH_SUMMARY_KEEP):
    """Keep only the newest batch summaries so repeated runs cannot grow forever."""
    summaries = sorted(Path(output_dir).glob("batch_summary_*.json"))
    for stale in summaries[:-keep] if keep > 0 else summaries:
        try:
            stale.unlink()
        except OSError:
            pass


def run_many(pdf_dir, output_dir, save_db=True, mode=None, bp_llm=None):
    learned_terms = load_learned_terminology() if save_db else []
    icd_client = ICDAPIClient()
    result = run_batch(
        pdf_dir,
        mode=mode,
        learned_terms=learned_terms,
        bp_llm=bp_llm,
    )

    for item in result.get("results", []):
        pdf_path = item.get("pdf_path")
        if pdf_path:
            prepare_result_for_outputs(item, pdf_path, icd_client=icd_client)
        if save_db and pdf_path:
            save_to_mysql(item, pdf_path, icd_client=icd_client)
            attach_report_rows(item, icd_client=icd_client)
        if pdf_path:
            save_json(output_path_for_pdf(output_dir, pdf_path), json_safe_result(item))

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    summary_path = Path(output_dir) / f"batch_summary_{timestamp}.json"
    summary = dict(result)
    summary["results"] = [json_safe_result(item) for item in result.get("results", [])]
    save_json(summary_path, summary)
    prune_batch_summaries(output_dir)

    result["summary_path"] = str(summary_path)
    result["table_paths"] = save_readable_reports(
        output_dir, result.get("results", []), prefix="当前结果"
    )
    return result


def parse_args():
    parser = argparse.ArgumentParser(description="批量抽取 PDF 病历结构化信息")
    parser.add_argument(
        "input",
        nargs="?",
        default="data/raw/pdf",
        help="PDF 文件路径或 PDF 文件夹路径，默认 data/raw/pdf"
    )
    parser.add_argument(
        "--output-dir",
        default="output",
        help="结果输出目录，默认 output"
    )
    parser.add_argument(
        "--no-db",
        action="store_true",
        help="只保存 JSON，不写入 MySQL"
    )
    parser.add_argument(
        "--mode",
        choices=["fast", "accurate"],
        default=None,
        help="accurate=默认，逐段规则校验并补全；fast=规则优先少调用LLM（仅内部兼容）"
    )
    bp_group = parser.add_mutually_exclusive_group()
    bp_group.add_argument(
        "--bp-llm",
        dest="bp_llm",
        action="store_true",
        default=None,
        help="强制开启动态血压页级大模型兜底（默认已开启）"
    )
    bp_group.add_argument(
        "--no-bp-llm",
        dest="bp_llm",
        action="store_false",
        default=None,
        help="关闭动态血压页级大模型兜底（默认开启；也可用 MEDICAL_BP_LLM=0）"
    )
    parser.add_argument(
        "--print-full-json",
        action="store_true",
        help="在控制台打印完整JSON；默认只打印精简摘要以减少运行时间"
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    input_path = Path(args.input)
    output_dir = normalize_output_dir(args.output_dir)

    if input_path.is_file():
        result = run_single(
            input_path,
            output_dir,
            save_db=not args.no_db,
            mode=args.mode,
            bp_llm=args.bp_llm,
        )
    else:
        result = run_many(
            input_path,
            output_dir,
            save_db=not args.no_db,
            mode=args.mode,
            bp_llm=args.bp_llm,
        )

    print("\n====================")
    print("FINAL RESULT:")
    print("====================")
    printable = json_safe_result(result) if args.print_full_json else console_result_summary(result)
    if isinstance(printable, dict) and "results" in printable:
        printable["results"] = [json_safe_result(item) for item in printable["results"]]
    print(json.dumps(printable, ensure_ascii=False, indent=2))
    print("\nTYPE:", type(result))
