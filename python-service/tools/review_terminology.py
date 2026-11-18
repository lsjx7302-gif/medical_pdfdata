"""人工审核术语映射：列出待审项、提交结论、查看已沉淀成果。

审核结论会写入 terminology_learned；同一术语再次出现时，
抽取流程会直接复用结论，不再重新进入 pending 队列。
"""

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.knowledge.terminology_audit import (  # noqa: E402
    REASON_LABELS,
    audit_learned_conflicts,
    repeated_terms,
    summarize_pending,
)
from db.mysql_client import MySQLClient  # noqa: E402


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def candidate_lines(evidence, limit=5):
    try:
        payload = json.loads(evidence or "{}")
    except (TypeError, json.JSONDecodeError):
        return []
    lines = []
    for item in (payload.get("candidates") or [])[:limit]:
        lines.append(
            "    {concept_id}  {name}  confidence={confidence}  method={method}".format(
                concept_id=item.get("local_concept_id") or item.get("concept_id") or "",
                name=item.get("preferred_name", ""),
                confidence=item.get("confidence", ""),
                method=item.get("match_method", ""),
            )
        )
    icd11 = payload.get("icd11_selected") or {}
    if icd11.get("code"):
        lines.append(
            "    ICD-11: {code}  {title}".format(
                code=icd11.get("code", ""), title=icd11.get("title", "")
            )
        )
    return lines


def command_list(client, args):
    rows = client.list_pending_terminology_reviews(limit=args.limit)
    if not rows:
        print("没有待审核的术语映射。")
        return 0
    for (
        review_id, mapping_id, patient_id, raw_term,
        term_type, confidence, evidence, version
    ) in rows:
        print(
            f"review_id={review_id}  mapping_id={mapping_id}  patient={patient_id}  "
            f"type={term_type}  confidence={confidence}  version={version}"
        )
        print(f"  term={raw_term!r}")
        for line in candidate_lines(evidence):
            print(line)
    return 0


def command_stats(client, args):
    """Report auto-approval vs review, queue composition and reuse potential."""
    counts = client.count_terminology_mapping_decisions()
    total = sum(counts.values())
    all_mappings = client.count_terminology_mappings()
    print("== 术语映射总览 ==")
    print(f"当前有效 mapping: {total}")
    if all_mappings > total:
        print(f"历史/已失效 mapping: {all_mappings - total}（保留追溯，不计入比例）")
    for decision in ("auto_approved", "needs_review", "unmapped", "human_approved",
                     "human_corrected", "human_rejected"):
        count = counts.get(decision, 0)
        if not count and decision not in ("auto_approved", "needs_review", "unmapped"):
            continue
        share = (count / total * 100) if total else 0.0
        print(f"  {decision:<16}{count:>5}  ({share:5.1f}%)")
    for decision, count in sorted(counts.items()):
        if decision not in (
            "auto_approved", "needs_review", "unmapped",
            "human_approved", "human_corrected", "human_rejected",
        ):
            print(f"  {decision:<16}{count:>5}")

    pending = client.list_pending_terminology_rows()
    summary = summarize_pending(pending)
    print("\n== 人工审核队列 ==")
    print(
        f"pending: {summary['rows']} 行 / {summary['distinct_terms']} 个不同术语；"
        f"同一术语重复排队 {summary['duplicate_rows']} 行"
    )
    print("按原因：")
    for reason, count in summary["by_reason"].items():
        distinct = summary["distinct_by_reason"].get(reason, 0)
        print(
            f"  {count:>4} 行 / {distinct:>4} 个术语  "
            f"{REASON_LABELS.get(reason, reason)}"
        )

    strong = summary["strong_blocked"]
    print(f"\n强匹配但被自动通过门槛挡住：{len(strong)} 个术语")
    for item in strong[:args.limit]:
        print(
            f"  {item['term_type']}  {item['term']}  "
            f"conf={item['confidence']:.3f}  {item['patient_count']} 个患者  "
            f"{REASON_LABELS.get(item['reason'], item['reason'])}"
        )
    if len(strong) > args.limit:
        print(f"  ……另有 {len(strong) - args.limit} 个术语，见 list / audit")

    if summary["unexpected"]:
        print("\n警告：以下术语已满足自动通过条件却仍在队列中：")
        for item in summary["unexpected"]:
            print(f"  {item['term_type']}  {item['term']}  conf={item['confidence']:.3f}")

    print("\n== 重复最多的待审术语 ==")
    for item in repeated_terms(pending, limit=args.limit):
        print(
            f"  {item['term_type']}  {item['term']}  "
            f"{item['patient_count']} 个患者 / {item['rows']} 行  "
            f"({REASON_LABELS.get(item['reason'], item['reason'])})"
        )

    learned = client.list_learned_terminology()
    reused = client.count_learned_terminology_reuse()
    by_decision = {}
    for row in learned:
        by_decision[row.get("decision", "")] = by_decision.get(row.get("decision", ""), 0) + 1
    print("\n== 人工结论复用 ==")
    print(f"terminology_learned: {len(learned)} 条")
    for decision, count in sorted(by_decision.items()):
        print(f"  {decision:<16}{count:>5}")
    print(f"已按人工结论复用的 mapping: {reused} 条")
    if not learned:
        print(
            "说明：队列里还没有人工结论，复用率暂时为 0；"
            f"按术语去重后，处理 {summary['distinct_terms']} 个术语即可覆盖当前 "
            f"{summary['rows']} 行。"
        )
    return 0


def command_audit(client, args):
    """Check human rejections for homograph / cross-context damage."""
    learned = client.list_learned_terminology()
    rejected = [row for row in learned if row.get("decision") == "human_rejected"]
    findings = audit_learned_conflicts(
        learned,
        client.list_terminology_concept_terms(),
        client.list_terminology_mapping_terms(),
    )
    print(f"人工结论 {len(learned)} 条，其中「不应映射」{len(rejected)} 条。")
    if not rejected:
        print("还没有「不应映射」结论，暂无同形异义冲突可查。")
        return 0
    if not findings:
        print("未发现同形异义或结论冲突。")
        return 0
    counts = {}
    for finding in findings:
        counts[finding["kind"]] = counts.get(finding["kind"], 0) + 1
    print("发现：")
    for kind, count in sorted(counts.items()):
        print(f"  {kind:<32}{count:>4}")
    print()
    for finding in findings:
        print(f"[{finding['kind']}] {finding['detail']}")
    return 0


def command_resolve(client, args):
    if args.status == "rejected" and args.concept_id:
        print("rejected 不接受 --concept-id；如确需映射请使用 correct。", file=sys.stderr)
        return 2
    client.review_terminology_mapping(
        args.review_id,
        args.reviewer,
        args.status,
        selected_concept_id=args.concept_id,
        comment=args.comment,
    )
    print(
        f"已记录：review_id={args.review_id}  status={args.status}  "
        f"reviewer={args.reviewer}  concept_id={args.concept_id or '-'}"
    )
    print("结论已写入 terminology_learned，后续同一术语将直接复用。")
    return 0


def command_learned(client, args):
    rows = client.list_learned_terminology()
    if not rows:
        print("terminology_learned 为空。")
        return 0
    visible = rows[-args.limit:] if args.limit > 0 else []
    for row in visible:
        print(
            "term={term!r}  type={term_type}  decision={decision}  "
            "concept={concept}  reviewer={reviewer}  version={version}".format(
                term=row.get("raw_term", ""),
                term_type=row.get("term_type", ""),
                decision=row.get("decision", ""),
                concept=row.get("concept_id") or "-",
                reviewer=row.get("reviewer") or "-",
                version=row.get("terminology_version", ""),
            )
        )
        if row.get("comment_text"):
            print(f"  comment={row['comment_text']}")
    return 0


def command_concepts(client, args):
    rows = client.search_terminology_concepts(args.keyword, limit=args.limit)
    if not rows:
        print("没有匹配的概念。")
        return 0
    for concept_id, term_type, preferred_name in rows:
        print(f"{concept_id}  {term_type}  {preferred_name}")
    return 0


def build_parser():
    parser = argparse.ArgumentParser(description="医学术语映射人工审核工具")
    subparsers = parser.add_subparsers(dest="command", required=True)

    list_parser = subparsers.add_parser("list", help="列出 pending 审核项及候选")
    list_parser.add_argument("--limit", type=int, default=50)
    list_parser.set_defaults(handler=command_list)

    stats_parser = subparsers.add_parser(
        "stats", help="统计自动通过/人工审核比例、队列构成与复用潜力"
    )
    stats_parser.add_argument("--limit", type=int, default=10)
    stats_parser.set_defaults(handler=command_stats)

    audit_parser = subparsers.add_parser(
        "audit", help="检查「不应映射」结论是否误伤同名概念或跨语境术语"
    )
    audit_parser.set_defaults(handler=command_audit)

    for name, status in (
        ("approve", "approved"),
        ("correct", "corrected"),
        ("reject", "rejected"),
    ):
        resolve_parser = subparsers.add_parser(name, help=f"提交 {status} 结论")
        resolve_parser.add_argument("review_id", type=int)
        resolve_parser.add_argument("--reviewer", required=True)
        resolve_parser.add_argument("--comment", default="")
        resolve_parser.add_argument(
            "--concept-id",
            required=(name == "correct"),
            help="目标本地概念 ID（approve 可省略，沿用映射已有概念）",
        )
        resolve_parser.set_defaults(handler=command_resolve, status=status)

    learned_parser = subparsers.add_parser("learned", help="查看已沉淀的审核成果")
    learned_parser.add_argument("--limit", type=int, default=50)
    learned_parser.set_defaults(handler=command_learned)

    concepts_parser = subparsers.add_parser("concepts", help="按关键词搜索本地概念 ID")
    concepts_parser.add_argument("keyword")
    concepts_parser.add_argument("--limit", type=int, default=20)
    concepts_parser.set_defaults(handler=command_concepts)
    return parser


def main():
    args = build_parser().parse_args()
    client = MySQLClient()
    try:
        return args.handler(client, args)
    finally:
        client.close()


if __name__ == "__main__":
    sys.exit(main())
