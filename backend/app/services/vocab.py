"""Vocabulary: lists with progress, words, fuzzy search, SM-2 reviews and quizzes."""
from __future__ import annotations

import random
from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.errors import AppError, NotFound
from app.core.timeutils import utcnow
from app.models import User, UserWordProgress, VocabReview, VocabWord
from app.schemas.vocab import ListProgress, ListWordsOut, QuizOption, QuizOut, QuizQuestion, ReviewOut, VocabListOut, WordOut
from app.services import sm2

WORD_XP = 2

LISTS_SQL = """
SELECT l.id, l.slug, l.title, l.description, l.level,
       count(lw.word_id)                                                        AS word_count,
       count(lw.word_id) FILTER (WHERE p.status IS NULL OR p.status = 'new')    AS new,
       count(lw.word_id) FILTER (WHERE p.status = 'learning')                   AS learning,
       count(lw.word_id) FILTER (WHERE p.status = 'review')                     AS review,
       count(lw.word_id) FILTER (WHERE p.status = 'mastered')                   AS mastered,
       count(lw.word_id) FILTER (WHERE p.due_at <= now())                       AS due
  FROM vocab_lists l
  LEFT JOIN vocab_list_words lw  ON lw.list_id = l.id
  LEFT JOIN user_word_progress p ON p.word_id = lw.word_id AND p.user_id = :uid
 WHERE (CAST(:slug AS text) IS NULL OR l.slug = :slug)
 GROUP BY l.id
 ORDER BY l.sort_order
"""

WORD_COLUMNS = """
w.id, w.word, w.part_of_speech, w.definition_en, w.translation_ru, w.translation_kk, w.example_sentence,
w.synonyms, w.level, coalesce(p.status::text, 'new') AS status, p.due_at, p.interval_days,
coalesce(p.due_at <= now(), false) AS is_due
"""


def _list_out(r) -> VocabListOut:
    return VocabListOut(id=r["id"], slug=r["slug"], title=r["title"], description=r["description"], level=r["level"],
                        word_count=r["word_count"], due=r["due"],
                        progress=ListProgress(new=r["new"], learning=r["learning"], review=r["review"],
                                              mastered=r["mastered"]))


def lists(db: Session, user: User) -> list[VocabListOut]:
    return [_list_out(r) for r in db.execute(text(LISTS_SQL), {"uid": user.id, "slug": None}).mappings()]


def list_words(db: Session, user: User, slug: str, status: str | None) -> ListWordsOut:
    row = db.execute(text(LISTS_SQL), {"uid": user.id, "slug": slug}).mappings().first()
    if row is None:
        raise NotFound(f"Word list '{slug}' not found")
    words = db.execute(text(f"""
        SELECT {WORD_COLUMNS}
          FROM vocab_list_words lw
          JOIN vocab_words w ON w.id = lw.word_id
          LEFT JOIN user_word_progress p ON p.word_id = w.id AND p.user_id = :uid
         WHERE lw.list_id = :list_id
           AND (CAST(:status AS text) IS NULL OR coalesce(p.status::text, 'new') = :status)
         ORDER BY lw.position
    """), {"uid": user.id, "list_id": row["id"], "status": status}).mappings()
    return ListWordsOut(list=_list_out(row), words=[WordOut(**w) for w in words])


def search(db: Session, user: User, q: str, limit: int = 20) -> list[WordOut]:
    """Нечёткий поиск: оператор % (pg_trgm) использует GIN-индекс ix_vocab_words_word_trgm."""
    rows = db.execute(text(f"""
        SELECT {WORD_COLUMNS}, round(similarity(w.word, :q)::numeric, 2)::float AS similarity,
               (SELECT l.slug FROM vocab_list_words lw JOIN vocab_lists l ON l.id = lw.list_id
                 WHERE lw.word_id = w.id ORDER BY l.sort_order LIMIT 1) AS list_slug
          FROM vocab_words w
          LEFT JOIN user_word_progress p ON p.word_id = w.id AND p.user_id = :uid
         WHERE w.word % :q OR lower(w.word) LIKE lower(:prefix)
         ORDER BY (lower(w.word) = lower(:q)) DESC, similarity(w.word, :q) DESC, w.word
         LIMIT :limit
    """), {"uid": user.id, "q": q, "prefix": q.replace("%", "").replace("_", "") + "%", "limit": limit}).mappings()
    return [WordOut(**r) for r in rows]


def due_words(db: Session, user: User, slug: str | None, limit: int) -> list[WordOut]:
    rows = db.execute(text(f"""
        SELECT {WORD_COLUMNS},
               (SELECT l.slug FROM vocab_list_words lw JOIN vocab_lists l ON l.id = lw.list_id
                 WHERE lw.word_id = w.id ORDER BY l.sort_order LIMIT 1) AS list_slug
          FROM user_word_progress p
          JOIN vocab_words w ON w.id = p.word_id
         WHERE p.user_id = :uid AND p.due_at <= now()
           AND (CAST(:slug AS text) IS NULL OR EXISTS (
                SELECT 1 FROM vocab_list_words lw JOIN vocab_lists l ON l.id = lw.list_id
                 WHERE lw.word_id = w.id AND l.slug = :slug))
         ORDER BY p.due_at
         LIMIT :limit
    """), {"uid": user.id, "slug": slug, "limit": limit}).mappings()
    return [WordOut(**r) for r in rows]


def review(db: Session, user: User, word_id: int, grade: int) -> ReviewOut:
    if db.get(VocabWord, word_id) is None:
        raise NotFound(f"Word {word_id} not found")
    now = utcnow()
    progress = db.get(UserWordProgress, (user.id, word_id))
    was_due = progress is None or progress.status == "new" or progress.due_at <= now
    state = sm2.Sm2State() if progress is None else sm2.Sm2State(
        float(progress.ease_factor), progress.interval_days, progress.repetitions)
    result = sm2.review(state, grade, now)

    values = dict(status=result.status, ease_factor=result.ease_factor, interval_days=result.interval_days,
                  repetitions=result.repetitions, due_at=result.due_at, last_grade=grade, last_reviewed_at=now)
    stmt = pg_insert(UserWordProgress).values(user_id=user.id, word_id=word_id, review_count=1, **values)
    stmt = stmt.on_conflict_do_update(
        index_elements=["user_id", "word_id"],
        set_={**values, "review_count": UserWordProgress.review_count + 1},
    )
    db.execute(stmt)
    db.add(VocabReview(user_id=user.id, word_id=word_id, grade=grade, reviewed_at=now))
    xp = 0
    if was_due:  # XP только за слово, которое действительно пора было повторить
        xp = db.execute(text("SELECT fn_award_xp(:uid, 'word_reviewed', :p)"), {"uid": user.id, "p": WORD_XP}).scalar_one()
    db.flush()
    return ReviewOut(word_id=word_id, status=result.status, ease_factor=result.ease_factor,
                     interval_days=result.interval_days, repetitions=result.repetitions, due_at=result.due_at,
                     xp_awarded=xp)


def quiz(db: Session, user: User, slug: str, n: int) -> QuizOut:
    """n вопросов «выберите определение»; три неверных варианта — определения других слов ЭТОГО ЖЕ списка."""
    rows = db.execute(text("""
        SELECT w.id, w.word, w.part_of_speech, w.definition_en, w.example_sentence,
               coalesce(p.due_at <= now() OR p.status IS NULL, true) AS priority
          FROM vocab_lists l
          JOIN vocab_list_words lw ON lw.list_id = l.id
          JOIN vocab_words w ON w.id = lw.word_id
          LEFT JOIN user_word_progress p ON p.word_id = w.id AND p.user_id = :uid
         WHERE l.slug = :slug
    """), {"uid": user.id, "slug": slug}).mappings().all()
    if not rows:
        raise NotFound(f"Word list '{slug}' not found")
    if len(rows) < 4:
        raise AppError("A quiz needs at least 4 words in the list", code="list_too_small", status_code=422)
    # Сначала слова, которые пора повторить или ещё не изучены, затем остальные.
    pool = sorted(rows, key=lambda r: (not r["priority"], random.random()))
    questions = []
    for word in pool[:n]:
        distractors = random.sample([r for r in rows if r["id"] != word["id"]], 3)
        options = [QuizOption(word_id=r["id"], definition=r["definition_en"]) for r in [word, *distractors]]
        random.shuffle(options)
        example = (word["example_sentence"] or "").replace(word["word"], "_____") or None
        questions.append(QuizQuestion(word_id=word["id"], word=word["word"], part_of_speech=word["part_of_speech"],
                                      example_sentence=example, options=options))
    return QuizOut(list_slug=slug, questions=questions)

