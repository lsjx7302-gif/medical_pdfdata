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
