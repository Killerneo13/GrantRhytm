"""Concatenate database/00…08 into database/_all_in_one.sql.

The result can be opened in pgAdmin's Query Tool and run with a single F5.

Usage (from the backend/ folder):
    python -m scripts.build_all_sql
"""
from __future__ import annotations

from scripts.sqlfiles import DATABASE_DIR, sql_paths

HEADER = """-- =====================================================================
-- _all_in_one.sql — СГЕНЕРИРОВАН скриптом backend/scripts/build_all_sql.py.
-- Не редактируйте вручную: правьте файлы 00…08 и пересоберите.
-- Запуск: pgAdmin → база qadam → Query Tool → открыть файл → F5.
-- =====================================================================
"""


def build() -> str:
    parts = [HEADER]
    for path in sql_paths(include_demo=True):
        parts.append(f"\n\n-- >>>>>>>>>>>>>>>>>>>> {path.name} >>>>>>>>>>>>>>>>>>>>\n")
        parts.append(path.read_text(encoding="utf-8").rstrip() + "\n")
    return "".join(parts)


def main() -> None:
    target = DATABASE_DIR / "_all_in_one.sql"
    target.write_text(build(), encoding="utf-8")
    print(f"Wrote {target.relative_to(DATABASE_DIR.parent)} ({target.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
