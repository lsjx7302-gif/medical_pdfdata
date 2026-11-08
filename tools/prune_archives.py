"""按保留期清理原始存档（默认只预览，不删除）。

清理对象：
- MySQL ``medical_record``：脱敏全文 + 完整 JSON 快照
- PDF 文本缓存：``data/interim/cache/pdf_text``（可再生）
- 可选：``data/raw/pdf`` 下的原始 PDF（输入箱，不是系统存档）
- 可选：``output/json`` 下的结果 JSON（接口数据，通常应保留）

保留期来自 ``MEDICAL_ARCHIVE_RETENTION_DAYS``，默认 7 天：
正数 N = 只保留最近 N 天；0 = 全部清理；负数 = 永久保留。

删除不可恢复。不加 ``--apply`` 时只打印将要删除的数量和体积。
"""

import argparse
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config.settings import archive_retention_days  # noqa: E402
from db.mysql_client import MySQLClient  # noqa: E402


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

DEFAULT_CACHE_DIR = PROJECT_ROOT / "data" / "interim" / "cache" / "pdf_text"
DEFAULT_PDF_DIR = PROJECT_ROOT / "data" / "raw" / "pdf"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "output" / "json"


def human_size(size):
    size = float(size or 0)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"


def files_older_than(directory, pattern, cutoff):
    directory = Path(directory)
    if not directory.is_dir():
        return []
    found = []
    for path in directory.glob(pattern):
        try:
            if path.is_file() and path.stat().st_mtime < cutoff:
                found.append(path)
        except OSError:
            continue
    return sorted(found)


def total_size(paths):
    total = 0
    for path in paths:
        try:
            total += path.stat().st_size
        except OSError:
            pass
    return total


def remove_files(paths):
    removed = 0
    for path in paths:
        try:
            path.unlink()
            removed += 1
        except OSError as exc:
            print(f"[WARN] 删除失败 {path}: {exc}")
    return removed


def print_file_plan(label, paths, apply):
    if not paths:
        print(f"{label}：没有超过保留期的文件")
        return 0
    print(f"{label}：{'删除' if apply else '将删除'} {len(paths)} 个文件，"
          f"约 {human_size(total_size(paths))}")
    for path in paths:
        print(f"  - {path}")
    return len(paths)


def db_where(days):
    if days == 0:
        return "1=1", ()
    return "created_at < NOW() - INTERVAL %s DAY", (days,)


def preview_database(client, days):
    where, params = db_where(days)
    client.cursor.execute(
        "SELECT COUNT(*), "
        "COALESCE(SUM(CHAR_LENGTH(raw_text) + CHAR_LENGTH(structured_json)), 0) "
        f"FROM medical_record WHERE {where}",
        params,
    )
    row = client.cursor.fetchone()
    return (row[0] or 0, row[1] or 0) if row else (0, 0)


def build_parser():
    parser = argparse.ArgumentParser(
        description="清理超过保留期的全文存档、PDF 文本缓存和可选的原始 PDF"
    )
    parser.add_argument(
        "--days", type=int, default=None,
        help="覆盖 MEDICAL_ARCHIVE_RETENTION_DAYS；0=全部清理，负数=永久保留",
    )
    parser.add_argument(
        "--apply", action="store_true",
        help="真正执行删除；不加时只预览",
    )
    parser.add_argument("--skip-db", action="store_true", help="不处理 medical_record")
    parser.add_argument("--skip-cache", action="store_true", help="不处理 PDF 文本缓存")
    parser.add_argument(
        "--cache-dir", type=Path, default=DEFAULT_CACHE_DIR,
        help="PDF 文本缓存目录",
    )
    parser.add_argument(
        "--include-pdfs", action="store_true",
        help="同时清理 data/raw/pdf 下的原始 PDF（输入箱，不是系统存档）",
    )
    parser.add_argument(
        "--pdf-dir", type=Path, default=DEFAULT_PDF_DIR,
        help="原始 PDF 目录，配合 --include-pdfs 使用",
    )
    parser.add_argument(
        "--include-samples", action="store_true",
        help="连 test*.pdf 样例一起清理；默认保留，避免测试失效",
    )
    parser.add_argument(
        "--include-output", action="store_true",
        help="同时清理 output/json（接口数据，通常应保留）",
    )
    parser.add_argument(
        "--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR,
        help="结果 JSON 目录，配合 --include-output 使用",
    )
    return parser


def main():
    args = build_parser().parse_args()

    days = args.days if args.days is not None else archive_retention_days()
    if days is None:
        print(
            "MEDICAL_ARCHIVE_RETENTION_DAYS 不是整数；拒绝猜测保留期。"
            "请用 --days 明确指定。",
            file=sys.stderr,
        )
        return 2

    mode = "执行删除" if args.apply else "预览（不删除，确认后加 --apply）"
    if days < 0:
        print(f"保留期：永久保留（{days} 天）。没有需要清理的内容。")
        return 0
    cutoff = time.time() - days * 86400
    print(f"保留期：{days} 天（0 表示全部清理）")
    print(f"模式：{mode}")

    had_error = False

    if not args.skip_db:
        client = None
        try:
            client = MySQLClient()
            count, size = preview_database(client, days)
            print(f"MySQL medical_record：{'删除' if args.apply else '将删除'} "
                  f"{count} 行，约 {human_size(size)}")
            if args.apply and count:
                deleted = client.prune_medical_records(days)
                print(f"MySQL medical_record：已删除 {deleted} 行")
        except Exception as exc:
            had_error = True
            print(f"[WARN] 数据库清理失败：{exc}", file=sys.stderr)
        finally:
            if client:
                client.close()

    if not args.skip_cache:
        cache_files = files_older_than(args.cache_dir, "*.json", cutoff)
        print_file_plan("PDF 文本缓存", cache_files, args.apply)
        if args.apply:
            remove_files(cache_files)

    if args.include_pdfs:
        pdf_files = files_older_than(args.pdf_dir, "*.pdf", cutoff)
        skipped = []
        if not args.include_samples:
            skipped = [p for p in pdf_files if p.name.lower().startswith("test")]
            pdf_files = [p for p in pdf_files if p not in skipped]
        if skipped:
            print(f"原始 PDF：跳过 {len(skipped)} 个 test*.pdf 样例"
                  "（需要清理时加 --include-samples）")
        print_file_plan("原始 PDF", pdf_files, args.apply)
        if args.apply:
            remove_files(pdf_files)
    else:
        print("原始 PDF：未纳入（需要 --include-pdfs；它是上游输入，不是系统存档）")

    if args.include_output:
        output_files = files_older_than(args.output_dir, "*.json", cutoff)
        print_file_plan("结果 JSON", output_files, args.apply)
        if args.apply:
            remove_files(output_files)
    else:
        print("结果 JSON：未纳入（需要 --include-output；接口数据通常应保留）")

    if not args.apply:
        print("[dry-run] 未删除任何内容。")
    return 1 if had_error else 0


if __name__ == "__main__":
    sys.exit(main())
