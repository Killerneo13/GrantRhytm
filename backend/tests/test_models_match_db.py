"""The ORM models must be an exact mirror of the tables created by database/02_tables.sql."""
from __future__ import annotations

from sqlalchemy import inspect

import app.models  # noqa: F401  (registers all models)
from app.core.database import Base, engine


def test_every_table_and_column_matches():
    inspector = inspect(engine)
    db_tables = set(inspector.get_table_names(schema="sat"))
    model_tables = {t.name for t in Base.metadata.sorted_tables}
    assert model_tables == db_tables
    for table in Base.metadata.sorted_tables:
        db_columns = {c["name"] for c in inspector.get_columns(table.name, schema="sat")}
        assert {c.name for c in table.columns} == db_columns, table.name
