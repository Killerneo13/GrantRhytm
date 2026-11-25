"""Deploy the Qadam database from the SQL files in database/.

Runs 00_reset.sql … 08_seed_demo.sql in order as the PostgreSQL superuser
(the same thing you would do by hand in pgAdmin's Query Tool).

Usage (from the backend/ folder):
    python -m scripts.init_db                     # uses ADMIN_DATABASE_URL from .env
    python -m scripts.init_db --create-db         # also creates the database if missing
    python -m scripts.init_db --no-demo           # structure + reference data only
    python -m scripts.init_db --url postgresql://postgres:postgres@localhost:5432/qadam_test
"""
from __future__ import annotations

import argparse
import sys
import time
from urllib.parse import urlparse, urlunparse

import psycopg
from psycopg import sql

from app.core.config import get_settings
from scripts.sqlfiles import sql_paths, to_psycopg_url


def create_database_if_missing(url: str) -> None:
    """CREATE DATABASE cannot run inside a transaction, so we connect to 'postgres' with autocommit."""
    parsed = urlparse(url)
    db_name = parsed.path.lstrip("/")
    maintenance_url = urlunparse(parsed._replace(path="/postgres"))
    with psycopg.connect(maintenance_url, autocommit=True) as conn:
        exists = conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (db_name,)).fetchone()
        if exists:
            print(f"Database {db_name!r} already exists")
            return
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(db_name)))
        print(f"Created database {db_name!r}")


def run_sql_files(url: str, include_demo: bool = True, verbose: bool = True) -> None:
    with psycopg.connect(url, autocommit=True) as conn:
        # NOTICE-сообщения (например, «drop cascades to …») не нужны в выводе.
        conn.add_notice_handler(lambda _diag: None)
        for path in sql_paths(include_demo):
            started = time.perf_counter()
            # Без параметров psycopg отправляет весь файл одним simple-query —
            # как Query Tool в pgAdmin.
            conn.execute(path.read_text(encoding="utf-8"))
            if verbose:
                print(f"  ✓ {path.name:<28} {time.perf_counter() - started:6.2f}s")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", help="superuser connection URL (default: ADMIN_DATABASE_URL)")
    parser.add_argument("--create-db", action="store_true", help="create the database if it does not exist")
    parser.add_argument("--no-demo", action="store_true", help="skip 08_seed_demo.sql")
    args = parser.parse_args()

    url = to_psycopg_url(args.url or get_settings().admin_database_url)
    if args.create_db:
        create_database_if_missing(url)
    print(f"Deploying schema 'sat' into {urlparse(url).path.lstrip('/')!r}:")
    try:
        run_sql_files(url, include_demo=not args.no_demo)
    except psycopg.Error as exc:
        print(f"\nERROR: {exc}", file=sys.stderr)
        return 1
    print("Done.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
