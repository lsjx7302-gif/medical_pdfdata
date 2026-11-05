"""Export/restore the LOINC 2.80 tables for migration.

Examples:
    python tools/loinc_dump.py export --output backups/loinc_2.80.sql.gz
    python tools/loinc_dump.py restore --input backups/loinc_2.80.sql.gz

The dump contains only the five LOINC tables; the rest of the medical database
is migrated separately. The file includes LOINC content, so ship the LOINC
License/NOTICE with it.
"""

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

TABLES = [
    "loinc_concept",
    "loinc_map_to",
    "loinc_zh_cn",
    "loinc_universal_lab_orders",
    "loinc_release",
]
DOCKER_CANDIDATES = [
    r"C:\Program Files\Docker\Docker\resources\bin\docker.exe",
    "/usr/local/bin/docker",
    "/usr/bin/docker",
]


def find_docker(explicit):
    if explicit:
        path = Path(explicit)
        if path.is_file():
            return str(path)
        raise SystemExit(f"docker executable not found: {path}")
    found = shutil.which("docker")
    if found:
        return found
    for candidate in DOCKER_CANDIDATES:
        if Path(candidate).is_file():
            return candidate
    raise SystemExit("docker executable not found; pass --docker PATH")


def run(command):
    print("+", " ".join(command[:4]), "...", flush=True)
    subprocess.run(command, check=True)


def export(args):
    docker = find_docker(args.docker)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    remote = "/tmp/loinc_migration_dump.sql.gz"
    inner = (
        f"mysqldump -u{args.user} --no-tablespaces --single-transaction "
        f"--set-gtid-purged=OFF {args.database} {' '.join(TABLES)} "
        f"| gzip -c > {remote}"
    )
    run([
        docker, "exec", "-e", f"MYSQL_PWD={args.password}",
        args.container, "sh", "-c", inner,
    ])
    run([docker, "cp", f"{args.container}:{remote}", str(output)])
    run([docker, "exec", args.container, "rm", "-f", remote])
    print(f"exported {len(TABLES)} tables to {output} ({output.stat().st_size} bytes)")


def restore(args):
    docker = find_docker(args.docker)
    source = Path(args.input)
    if not source.is_file():
        raise SystemExit(f"dump not found: {source}")
    remote = "/tmp/loinc_migration_dump.sql.gz"
    run([docker, "cp", str(source), f"{args.container}:{remote}"])
    inner = f"gunzip -c {remote} | mysql -u{args.user} {args.database}"
    run([
        docker, "exec", "-e", f"MYSQL_PWD={args.password}",
        args.container, "sh", "-c", inner,
    ])
    run([docker, "exec", args.container, "rm", "-f", remote])
    print(f"restored {source} into {args.database}")


def main():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--container", default="medical-mysql")
    common.add_argument("--database", default="medical")
    common.add_argument("--user", default="root")
    common.add_argument("--password", default="root")
    common.add_argument("--docker", help="path to docker executable")

    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)

    export_parser = sub.add_parser("export", parents=[common])
    export_parser.add_argument(
        "--output", default="backups/loinc_2.80.sql.gz"
    )
    export_parser.set_defaults(func=export)

    restore_parser = sub.add_parser("restore", parents=[common])
    restore_parser.add_argument("--input", required=True)
    restore_parser.set_defaults(func=restore)

    args = parser.parse_args()
    args.func(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
