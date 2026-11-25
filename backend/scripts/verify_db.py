"""Phase-1 checks: prove that the database objects really work.

    python -m scripts.verify_db

1. row counts in every table of schema sat;
2. as sat_app: insert a correct practice attempt → a new xp_events row appears
   and users.xp grows (trigger trg_question_attempts_xp);
3. as sat_app: change a question with SET LOCAL app.user_id → question_audit row;
4. fn_user_streak() and refresh_leaderboard();
5. sat_app cannot DROP TABLE.
Changes from steps 2–3 are rolled back, so the demo data stays untouched.
"""
from __future__ import annotations

import psycopg
from psycopg import errors

from app.core.config import get_settings
from scripts.sqlfiles import to_psycopg_url


def title(text: str) -> None:
    print(f"\n=== {text} ===")


def row_counts(admin: psycopg.Connection) -> None:
    title("1. Row counts")
    tables = admin.execute(
        "SELECT table_name FROM information_schema.tables "
        "WHERE table_schema = 'sat' AND table_type = 'BASE TABLE' ORDER BY table_name"
    ).fetchall()
    for (name,) in tables:
        count = admin.execute(f'SELECT count(*) FROM sat."{name}"').fetchone()[0]
        print(f"  {name:<28}{count:>7}")


def xp_trigger(app: psycopg.Connection) -> None:
    title("2. XP trigger (as sat_app)")
    user_id, xp_before = app.execute(
        "SELECT id, xp FROM sat.users WHERE email = 'student@example.com'"
    ).fetchone()
    question = app.execute(
        """SELECT q.id, q.external_id, q.difficulty, c.label
             FROM sat.questions q
             JOIN sat.answer_choices c ON c.question_id = q.id AND c.is_correct
            WHERE NOT EXISTS (SELECT 1 FROM sat.question_attempts a
                               WHERE a.user_id = %s AND a.question_id = q.id AND a.is_correct)
            LIMIT 1""",
        (user_id,),
    ).fetchone()
    if question is None:
        print("  student has already solved every MCQ question — nothing to test")
        return
    qid, external_id, difficulty, label = question
    app.execute(
        "INSERT INTO sat.question_attempts (user_id, question_id, selected_label, is_correct, time_spent_ms) "
        "VALUES (%s, %s, %s, true, 42000)",
        (user_id, qid, label),
    )
    event = app.execute(
        "SELECT reason, points FROM sat.xp_events WHERE user_id = %s ORDER BY id DESC LIMIT 1", (user_id,)
    ).fetchone()
    xp_after = app.execute("SELECT xp FROM sat.users WHERE id = %s", (user_id,)).fetchone()[0]
    print(f"  answered {external_id} ({difficulty}) correctly")
    print(f"  new xp_event: reason={event[0]}, points={event[1]}")
    print(f"  users.xp: {xp_before} → {xp_after}  (+{xp_after - xp_before})")


def audit_trigger(app: psycopg.Connection) -> None:
    title("3. Audit trigger (as sat_app, SET LOCAL app.user_id)")
    admin_id = app.execute("SELECT id FROM sat.users WHERE email = 'admin@example.com'").fetchone()[0]
    app.execute("SELECT set_config('app.user_id', %s, true)", (str(admin_id),))  # = SET LOCAL
    app.execute("UPDATE sat.questions SET difficulty = 'hard' WHERE external_id = 'QD-BOU-01'")
    row = app.execute(
        "SELECT action, changed_by, old_data->>'difficulty', new_data->>'difficulty' "
        "FROM sat.question_audit ORDER BY id DESC LIMIT 1"
    ).fetchone()
    print(f"  question_audit: action={row[0]}, changed_by={row[1]}, difficulty {row[2]} → {row[3]}")


def functions(app: psycopg.Connection) -> None:
    title("4. fn_user_streak() and refresh_leaderboard() (as sat_app)")
    for name, streak in app.execute(
        "SELECT full_name, sat.fn_user_streak(id) FROM sat.users WHERE role = 'student' ORDER BY id"
    ):
        print(f"  streak {name:<20}{streak:>3} days")
    app.execute("SELECT sat.refresh_leaderboard()")
    print("  refresh_leaderboard(): OK")
    for rank, name, weekly in app.execute(
        "SELECT rank, full_name, weekly_xp FROM sat.mv_leaderboard_weekly ORDER BY rank LIMIT 3"
    ):
        print(f"  #{rank} {name:<20}{weekly:>5} XP this week")


def ddl_is_forbidden(app_url: str) -> None:
    title("5. sat_app cannot DROP TABLE")
    with psycopg.connect(app_url) as conn:
        try:
            conn.execute("DROP TABLE sat.users")
            print("  !!! DROP TABLE succeeded — privileges are wrong")
        except errors.InsufficientPrivilege as exc:
            print(f"  refused as expected: {exc.diag.message_primary}")


def main() -> None:
    settings = get_settings()
    admin_url = to_psycopg_url(settings.admin_database_url)
    app_url = to_psycopg_url(settings.database_url)

    with psycopg.connect(admin_url) as admin:
        row_counts(admin)

    with psycopg.connect(app_url) as app:
        xp_trigger(app)
        audit_trigger(app)
        functions(app)
        app.rollback()
        print("\n  (changes from steps 2–3 rolled back)")

    ddl_is_forbidden(app_url)


if __name__ == "__main__":
    main()
