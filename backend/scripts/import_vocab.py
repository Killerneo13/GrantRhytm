"""Import vocabulary from a CSV file (upsert by word, case-insensitive; lists are created if needed).

    python -m scripts.import_vocab ../data/vocab.csv --dry-run
    python -m scripts.import_vocab ../data/vocab.csv
"""
from __future__ import annotations

from scripts.import_questions import run

if __name__ == "__main__":
    raise SystemExit(run("vocab"))
