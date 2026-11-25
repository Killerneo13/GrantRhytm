"""Shared helpers for running the SQL files in database/ in the right order."""
from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DATABASE_DIR = REPO_ROOT / "database"

# Порядок важен: каждый следующий файл опирается на объекты предыдущего.
SQL_FILES = [
    "00_reset.sql",
    "01_extensions_types.sql",
    "02_tables.sql",
    "03_indexes.sql",
    "04_functions_triggers.sql",
    "05_views.sql",
    "06_roles.sql",
    "07_seed_reference.sql",
    "08_seed_demo.sql",
]
DEMO_SEED = "08_seed_demo.sql"


def sql_paths(include_demo: bool = True) -> list[Path]:
    names = [n for n in SQL_FILES if include_demo or n != DEMO_SEED]
    return [DATABASE_DIR / name for name in names]


def to_psycopg_url(url: str) -> str:
    """psycopg.connect() understands postgresql://, not SQLAlchemy's postgresql+psycopg://."""
    return url.replace("postgresql+psycopg://", "postgresql://", 1)
