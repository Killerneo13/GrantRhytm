"""PostgreSQL ENUM types from database/01_extensions_types.sql.

create_type=False: SQLAlchemy must never try to CREATE TYPE — the SQL files own the schema.
"""
from sqlalchemy.dialects.postgresql import ENUM


def pg_enum(name: str, *values: str) -> ENUM:
    return ENUM(*values, name=name, schema="sat", create_type=False)


USER_ROLE = pg_enum("user_role", "student", "admin")
DIFFICULTY = pg_enum("difficulty_level", "easy", "medium", "hard")
QUESTION_TYPE = pg_enum("question_type", "mcq", "spr")
QUESTION_SOURCE = pg_enum("question_source", "collegeboard", "original", "admin")
SESSION_MODE = pg_enum("session_mode", "practice", "timed", "mistakes_review")
SESSION_STATUS = pg_enum("session_status", "active", "finished", "abandoned")
MODULE_VARIANT = pg_enum("module_variant", "standard", "easier", "harder")
TEST_STATUS = pg_enum("test_status", "in_progress", "on_break", "finished", "abandoned")
WORD_STATUS = pg_enum("word_status", "new", "learning", "review", "mastered")
XP_REASON = pg_enum("xp_reason", "correct_answer", "session_completed", "test_completed",
                    "word_reviewed", "admin_adjustment")
IMPORT_KIND = pg_enum("import_kind", "questions", "vocab")
IMPORT_STATUS = pg_enum("import_status", "running", "completed", "failed")
