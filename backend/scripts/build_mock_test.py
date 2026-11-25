"""Build a full-length adaptive practice test from the question bank.

Digital SAT structure:
  R&W  — 2 modules × 27 questions, 32 minutes each
  Math — 2 modules × 22 questions, 35 minutes each
Each section gets module 1 (standard) and two versions of module 2 (easier, harder).
Questions are split between domains by their exam weight (domains.exam_weight):
  R&W: Information and Ideas 26%, Craft and Structure 28%, Expression of Ideas 20%, Conventions 26%
  Math: Algebra 35%, Advanced Math 35%, Problem-Solving and Data Analysis 15%, Geometry 15%
Difficulty mix: standard ⅓/⅓/⅓, easier 50/35/15 % (easy/medium/hard), harder 15/35/50 %.

Rules: a question is never repeated inside one module, and module 2 never repeats module 1
(the student sees both). easier and harder are alternatives, so they may share questions only
if the bank is too small. With --allow-reuse a small bank (like the demo one) can also reuse
module-1 questions in module 2 — fine for a demo, not for real practice.

Usage (from backend/):
    python -m scripts.build_mock_test --title "Practice Test 1" --slug practice-test-1 --dry-run
    python -m scripts.build_mock_test --title "Practice Test 1" --slug practice-test-1 --allow-reuse --publish
"""
from __future__ import annotations

import argparse
import math
import random
import sys
from collections import Counter
from dataclasses import dataclass, field

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import SessionLocal

DIFFICULTIES = ("easy", "medium", "hard")
MIX = {
    "standard": {"easy": 1 / 3, "medium": 1 / 3, "hard": 1 / 3},
    "easier": {"easy": 0.50, "medium": 0.35, "hard": 0.15},
    "harder": {"easy": 0.15, "medium": 0.35, "hard": 0.50},
}
# Если вопросов нужной сложности не хватает — берём ближайшую.
FALLBACK = {"easy": ("easy", "medium", "hard"), "medium": ("medium", "easy", "hard"), "hard": ("hard", "medium", "easy")}


class BuildError(Exception):
    pass


@dataclass
class Q:
    id: int
    domain: str
    difficulty: str


@dataclass
class ModulePlan:
    section: str
    module_no: int
    variant: str
    minutes: int
    question_ids: list[int] = field(default_factory=list)


def largest_remainder(total: int, weights: dict[str, float]) -> dict[str, int]:
    """Split `total` into integers proportional to weights (Hamilton's method). Sum is exactly `total`."""
    s = sum(weights.values())
    exact = {k: total * w / s for k, w in weights.items()}
    result = {k: math.floor(v) for k, v in exact.items()}
    leftover = total - sum(result.values())
    for k in sorted(exact, key=lambda k: exact[k] - result[k], reverse=True)[:leftover]:
        result[k] += 1
    return result


def load_bank(db: Session) -> tuple[dict[str, dict[str, float]], dict[str, list[Q]]]:
    weights: dict[str, dict[str, float]] = {}
    for r in db.execute(text("SELECT s.code AS section, d.code AS domain, d.exam_weight FROM domains d "
                             "JOIN sections s ON s.id = d.section_id ORDER BY d.sort_order")).mappings():
        weights.setdefault(r["section"], {})[r["domain"]] = float(r["exam_weight"])
    bank: dict[str, list[Q]] = {}
    for r in db.execute(text("SELECT q.id, s.code AS section, d.code AS domain, q.difficulty::text AS difficulty "
                             "FROM questions q JOIN skills sk ON sk.id = q.skill_id JOIN domains d ON d.id = sk.domain_id "
                             "JOIN sections s ON s.id = d.section_id WHERE q.is_active")).mappings():
        bank.setdefault(r["section"], []).append(Q(r["id"], r["domain"], r["difficulty"]))
    return weights, bank


def pick(pool: list[Q], domain: str, difficulty: str, n: int, forbidden: set[int], avoid: set[int],
         rng: random.Random) -> list[Q]:
    """n questions of a domain: preferred difficulty first, then the nearest; questions in `avoid` last."""
    chosen: list[Q] = []
    for level in FALLBACK[difficulty]:
        for prefer_fresh in (True, False):
            candidates = [q for q in pool if q.domain == domain and q.difficulty == level
                          and q.id not in forbidden and (q.id in avoid) != prefer_fresh
                          and q not in chosen]
            rng.shuffle(candidates)
            chosen += candidates[: n - len(chosen)]
            if len(chosen) == n:
                return chosen
    return chosen


def build_module(section: str, variant: str, size: int, weights: dict[str, float], pool: list[Q],
                 forbidden: set[int], avoid: set[int], rng: random.Random) -> list[Q]:
    picked: list[Q] = []
    for domain, n_domain in largest_remainder(size, weights).items():
        for difficulty, n in largest_remainder(n_domain, MIX[variant]).items():
            got = pick(pool, domain, difficulty, n, forbidden | {q.id for q in picked}, avoid, rng)
            if len(got) < n:
                raise BuildError(f"{section} {variant}: domain {domain} needs {n_domain} questions, "
                                 f"the bank does not have enough (try --allow-reuse or import more questions)")
            picked += got
    order = {d: i for i, d in enumerate(weights)}
    level = {d: i for i, d in enumerate(DIFFICULTIES)}
    # R&W на экзамене сгруппирован по типам вопросов, Math идёт от лёгких к трудным.
    picked.sort(key=(lambda q: (order[q.domain], level[q.difficulty])) if section == "RW"
                else (lambda q: (level[q.difficulty], rng.random())))
    return picked


def build_plan(db: Session, rw_size: int, math_size: int, rw_minutes: int, math_minutes: int,
               allow_reuse: bool, seed: int | None) -> list[ModulePlan]:
    rng = random.Random(seed)
    weights, bank = load_bank(db)
    plans: list[ModulePlan] = []
    for section, size, minutes in (("RW", rw_size, rw_minutes), ("MATH", math_size, math_minutes)):
        pool = bank.get(section, [])
        m1 = build_module(section, "standard", size, weights[section], pool, set(), set(), rng)
        m1_ids = {q.id for q in m1}
        plans.append(ModulePlan(section, 1, "standard", minutes, [q.id for q in m1]))
        used_in_m2: set[int] = set()
        for variant in ("easier", "harder"):
            # Модуль 2 не повторяет модуль 1; с --allow-reuse повтор разрешён, но в последнюю очередь.
            forbidden = set() if allow_reuse else m1_ids
            avoid = used_in_m2 | (m1_ids if allow_reuse else set())
            m2 = build_module(section, variant, size, weights[section], pool, forbidden, avoid, rng)
            used_in_m2 |= {q.id for q in m2}
            plans.append(ModulePlan(section, 2, variant, minutes, [q.id for q in m2]))
    return plans


def save(db: Session, plans: list[ModulePlan], title: str, slug: str, description: str, break_minutes: int,
         publish: bool) -> int:
    if db.execute(text("SELECT 1 FROM mock_tests WHERE slug = :s"), {"s": slug}).first():
        raise BuildError(f"A test with slug '{slug}' already exists")
    test_id = db.execute(text(
        "INSERT INTO mock_tests (title, slug, description, break_sec, is_published) "
        "VALUES (:t, :s, :d, :b, :p) RETURNING id"),
        {"t": title, "s": slug, "d": description, "b": break_minutes * 60, "p": publish}).scalar_one()
    for plan in plans:
        module_id = db.execute(text(
            "INSERT INTO mock_test_modules (mock_test_id, section_id, module_no, variant, time_limit_sec) "
            "VALUES (:t, (SELECT id FROM sections WHERE code = :sec), :no, CAST(:v AS sat.module_variant), :sec_limit) "
            "RETURNING id"),
            {"t": test_id, "sec": plan.section, "no": plan.module_no, "v": plan.variant,
             "sec_limit": plan.minutes * 60}).scalar_one()
        db.execute(text("INSERT INTO mock_test_module_questions (module_id, position, question_id) "
                        "SELECT :m, ord, qid FROM unnest(CAST(:ids AS bigint[])) WITH ORDINALITY AS u(qid, ord)"),
                   {"m": module_id, "ids": plan.question_ids})
    return test_id


def describe(db: Session, plans: list[ModulePlan]) -> str:
    info = {r["id"]: r for r in db.execute(text(
        "SELECT q.id, d.code AS domain, q.difficulty::text AS difficulty FROM questions q "
        "JOIN skills sk ON sk.id = q.skill_id JOIN domains d ON d.id = sk.domain_id")).mappings()}
    lines = []
    for p in plans:
        domains = Counter(info[i]["domain"] for i in p.question_ids)
        levels = Counter(info[i]["difficulty"] for i in p.question_ids)
        lines.append(f"  {p.section:<5} module {p.module_no} {p.variant:<8} {len(p.question_ids):>2} q, {p.minutes} min | "
                     + " ".join(f"{d}:{n}" for d, n in domains.items()) + " | "
                     + " ".join(f"{lv}:{levels.get(lv, 0)}" for lv in DIFFICULTIES))
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--title", required=True)
    parser.add_argument("--slug", required=True)
    parser.add_argument("--description", default="Full-length adaptive practice test built from the Qadam question bank. "
                                                  "Scores are approximate.")
    parser.add_argument("--rw-per-module", type=int, default=27)
    parser.add_argument("--math-per-module", type=int, default=22)
    parser.add_argument("--rw-minutes", type=int, default=32)
    parser.add_argument("--math-minutes", type=int, default=35)
    parser.add_argument("--break-minutes", type=int, default=10)
    parser.add_argument("--allow-reuse", action="store_true", help="small bank: module 2 may reuse module-1 questions")
    parser.add_argument("--publish", action="store_true", help="make the test visible to students")
    parser.add_argument("--seed", type=int, default=None, help="random seed for a reproducible test")
    parser.add_argument("--dry-run", action="store_true", help="only print the plan")
    args = parser.parse_args()

    with SessionLocal() as db:
        try:
            plans = build_plan(db, args.rw_per_module, args.math_per_module, args.rw_minutes, args.math_minutes,
                               args.allow_reuse, args.seed)
        except BuildError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1
        print(f"Plan for '{args.title}':")
        print(describe(db, plans))
        if args.dry_run:
            print("Dry run — nothing saved.")
            return 0
        try:
            test_id = save(db, plans, args.title, args.slug, args.description, args.break_minutes, args.publish)
        except BuildError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1
        db.commit()
        print(f"Saved mock test id={test_id} ({'published' if args.publish else 'draft'}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
