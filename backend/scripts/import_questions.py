"""Import questions from a CSV file (the same importer as the admin page).

    python -m scripts.import_questions ../data/sample_questions.csv --mapping ../data/import_mapping.yaml --dry-run
    python -m scripts.import_questions ../data/sample_questions.csv            # commit (upsert by external_id)
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.services import importer


def print_report(report: importer.ImportReport) -> None:
    mode = "DRY RUN (nothing saved)" if report.dry_run else "COMMIT"
    print(f"{report.kind} import of {report.filename}: {mode}, status={report.status}, job #{report.job_id}")
    print(f"  rows: {report.rows_total} total, {report.rows_valid} valid, {report.rows_failed} with errors")
    verb = "would insert/update" if report.dry_run else "inserted/updated"
    print(f"  {verb}: {report.inserted}/{report.updated}")
    print("  columns: " + ", ".join(f"{k}←{v}" for k, v in report.columns_mapped.items() if v))
    if report.missing_required:
        print("  MISSING REQUIRED COLUMNS: " + ", ".join(report.missing_required))
    for e in report.errors[:50]:
        print(f"  row {e.row}: {e.field or '-'}: {e.message}")
    for p in report.preview:
        print("  preview:", p)


def run(kind: str) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--mapping", type=Path, default=get_settings().import_mapping_path)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    try:
        mapping = importer.load_mapping(args.mapping)
        func = importer.import_questions if kind == "questions" else importer.import_vocab
        with SessionLocal() as db:
            report = func(db, args.csv.read_bytes(), args.csv.name, mapping, dry_run=args.dry_run)
    except (importer.ImportFormatError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print_report(report)
    return 0 if report.status == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(run("questions"))
