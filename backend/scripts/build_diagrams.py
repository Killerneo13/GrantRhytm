"""Build the ER (conceptual) and logical schema diagrams as draw.io files.

    python -m scripts.build_diagrams

* The logical schema is read from the live database (tables, columns, types,
  PK, FK, UNIQUE), so it always matches database/02_tables.sql.
* The conceptual ER model is described below by hand: it is a design artefact
  (entities, attributes and relationships of the subject area), not a copy of
  the tables. Seven junction tables appear there as M:N relationships.
* Graphviz (`dot`) computes the layout and the edge routes; the result is
  written to docs/diagrams/*.drawio, which opens in diagrams.net (draw.io).

Graphviz is needed only to regenerate the diagrams, not to run the project.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from html import escape as h
from pathlib import Path
from xml.sax.saxutils import quoteattr

import psycopg

from app.core.config import get_settings
from scripts.sqlfiles import REPO_ROOT, to_psycopg_url

OUT_DIR = REPO_ROOT / "docs" / "diagrams"
GV_FONT = "Liberation Sans"  # metric-compatible with Arial
DIO_FONT = "Arial"
FONT_SIZE = 11
EDGE_COLOR = "#4B5563"


# --------------------------------------------------------------------------- modules
@dataclass(frozen=True)
class Module:
    key: str
    title: str
    fill: str  # cluster background
    stroke: str  # cluster border
    header: str  # table / entity header


MODULES = [
    Module("tax", "Таксономия және сұрақтар банкі", "#EEF3FF", "#B8C8F5", "#2456E5"),
    Module("users", "Пайдаланушылар", "#EDF8F1", "#B5DEC4", "#1F8A4C"),
    Module("practice", "Жаттығу және жауаптар", "#F4EFFE", "#D2C2F4", "#6D46C9"),
    Module("tests", "Сынақ тесттері", "#FFF4E8", "#F2CFA8", "#C2611A"),
    Module("vocab", "Сөздік", "#E9F7F7", "#AEDCDD", "#0F7C80"),
    Module("admin", "Сабақтар және әкімшілік", "#F2F3F5", "#CDD1D8", "#56606F"),
]
MOD = {m.key: m for m in MODULES}

TABLE_MODULE = {
    "sections": "tax", "domains": "tax", "skills": "tax", "questions": "tax",
    "answer_choices": "tax", "score_conversion": "tax",
    "users": "users", "refresh_tokens": "users", "xp_events": "users",
    "practice_sessions": "practice", "practice_session_items": "practice",
    "question_attempts": "practice", "bookmarks": "practice", "question_notes": "practice",
    "mock_tests": "tests", "mock_test_modules": "tests", "mock_test_module_questions": "tests",
    "test_attempts": "tests", "test_module_attempts": "tests",
    "vocab_lists": "vocab", "vocab_words": "vocab", "vocab_list_words": "vocab",
    "user_word_progress": "vocab", "vocab_reviews": "vocab",
    "lessons": "admin", "lesson_questions": "admin", "import_jobs": "admin", "question_audit": "admin",
}

# Junction tables: each resolves one M:N relationship of the conceptual model.
JUNCTIONS = {
    "bookmarks": ("users", "questions"),
    "question_notes": ("users", "questions"),
    "user_word_progress": ("users", "vocab_words"),
    "vocab_list_words": ("vocab_lists", "vocab_words"),
    "lesson_questions": ("lessons", "questions"),
    "mock_test_module_questions": ("mock_test_modules", "questions"),
    "practice_session_items": ("practice_sessions", "questions"),
}

# A deliberate reference without a FOREIGN KEY (the audit log outlives the question).
SOFT_REFS = [("question_audit", "question_id", "questions")]


# --------------------------------------------------------------------------- logical model (from the DB)
@dataclass
class Column:
    name: str
    type: str
    notnull: bool
    generated: bool


@dataclass
class ForeignKey:
    cols: list[str]
    ref: str
    refcols: list[str]
    on_delete: str
    nullable: bool = False


@dataclass
class Table:
    name: str
    columns: list[Column] = field(default_factory=list)
    pk: list[str] = field(default_factory=list)
    fks: list[ForeignKey] = field(default_factory=list)
    unique_cols: set[str] = field(default_factory=set)


_TYPE_SHORT = [
    (r"^character varying", "varchar"),
    (r"^character\b", "char"),
    (r"^timestamp with time zone", "timestamptz"),
]


def short_type(t: str) -> str:
    for pattern, repl in _TYPE_SHORT:
        t = re.sub(pattern, repl, t)
    return t


def read_schema(url: str) -> dict[str, Table]:
    tables: dict[str, Table] = {}
    with psycopg.connect(url) as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT c.relname, a.attname, format_type(a.atttypid, a.atttypmod), a.attnotnull, a.attgenerated <> ''
              FROM pg_attribute a
              JOIN pg_class c ON c.oid = a.attrelid
              JOIN pg_namespace n ON n.oid = c.relnamespace
             WHERE n.nspname = 'sat' AND c.relkind = 'r' AND a.attnum > 0 AND NOT a.attisdropped
             ORDER BY c.relname, a.attnum
            """
        )
        for tname, col, typ, notnull, generated in cur.fetchall():
            t = tables.setdefault(tname, Table(tname))
            t.columns.append(Column(col, short_type(typ.replace("sat.", "")), notnull, generated))

        cur.execute(
            """
            SELECT cl.relname, co.contype,
                   ARRAY(SELECT a.attname FROM unnest(co.conkey) WITH ORDINALITY k(n, o)
                         JOIN pg_attribute a ON a.attrelid = co.conrelid AND a.attnum = k.n ORDER BY k.o),
                   rf.relname,
                   ARRAY(SELECT a.attname FROM unnest(co.confkey) WITH ORDINALITY k(n, o)
                         JOIN pg_attribute a ON a.attrelid = co.confrelid AND a.attnum = k.n ORDER BY k.o),
                   co.confdeltype
              FROM pg_constraint co
              JOIN pg_class cl ON cl.oid = co.conrelid
              JOIN pg_namespace n ON n.oid = co.connamespace
              LEFT JOIN pg_class rf ON rf.oid = co.confrelid
             WHERE n.nspname = 'sat' AND co.contype IN ('p', 'f', 'u')
             ORDER BY cl.relname, co.conname
            """
        )
        actions = {"a": "NO ACTION", "r": "RESTRICT", "c": "CASCADE", "n": "SET NULL", "d": "SET DEFAULT"}
        for tname, ctype, cols, ref, refcols, deltype in cur.fetchall():
            t = tables[tname]
            if ctype == "p":
                t.pk = list(cols)
            elif ctype == "u":
                if len(cols) == 1:
                    t.unique_cols.add(cols[0])
            else:
                t.fks.append(ForeignKey(list(cols), ref, list(refcols), actions[deltype]))

        # Unique indexes on an expression, e.g. lower(email).
        cur.execute(
            """
            SELECT t.relname, pg_get_indexdef(ix.indexrelid)
              FROM pg_index ix
              JOIN pg_class t ON t.oid = ix.indrelid
              JOIN pg_namespace n ON n.oid = t.relnamespace
             WHERE n.nspname = 'sat' AND ix.indisunique AND ix.indpred IS NULL
               AND ix.indexprs IS NOT NULL
            """
        )
        for tname, indexdef in cur.fetchall():
            m = re.search(r"lower\(\(?(\w+)", indexdef)
            if m:
                tables[tname].unique_cols.add(m.group(1))

    for t in tables.values():
        notnull = {c.name: c.notnull for c in t.columns}
        for fk in t.fks:
            fk.nullable = not all(notnull[c] for c in fk.cols)
    missing = set(tables) - set(TABLE_MODULE)
    if missing:
        raise SystemExit(f"Add these tables to TABLE_MODULE: {sorted(missing)}")
    return tables


# --------------------------------------------------------------------------- conceptual model (hand-written)
@dataclass
class Entity:
    key: str
    name: str  # Kazakh
    en: str
    module: str
    attrs: list[str]  # "_x_" = identifier, "{x}" = multivalued, "/x/" = derived


@dataclass
class Rel:
    key: str
    verb: str
    a: str
    b: str
    card_a: str
    card_b: str
    attrs: list[str] = field(default_factory=list)
    table: str | None = None  # junction table that implements an M:N relationship


ENTITIES = [
    Entity("section", "БӨЛІМ", "Section", "tax", ["_коды_", "атауы", "реті"]),
    Entity("domain", "ДОМЕН", "Domain", "tax", ["_коды_", "атауы", "емтихандағы үлесі", "реті"]),
    Entity("skill", "ДАҒДЫ", "Skill", "tax", ["_коды_", "атауы", "сипаттамасы", "реті"]),
    Entity("question", "СҰРАҚ", "Question", "tax", [
        "_сыртқы ID_", "қиындығы", "түрі (MCQ / SPR)", "мәтіні мен контексті", "түсіндірмесі",
        "{SPR дұрыс жауаптары}", "дереккөзі", "белсенді ме", "құрылған / өзгертілген уақыты"]),
    Entity("choice", "ЖАУАП НҰСҚАСЫ", "Answer choice", "tax", ["_әрпі (A–D)_", "мәтіні", "дұрыс па"]),
    Entity("scale", "БАЛЛ ШКАЛАСЫ", "Score conversion", "tax",
           ["_2-модуль нұсқасы_", "_дұрыс жауап %_", "шкаладағы балл"]),
    Entity("user", "ПАЙДАЛАНУШЫ", "User", "users", [
        "_email_", "құпиясөз хеші", "аты-жөні", "рөлі (студент / әкімші)", "қазіргі балы",
        "мақсатты балы", "SAT күні", "мақсаты", "уақыт белдеуі", "XP", "белсенді ме",
        "тіркелген / соңғы кірген уақыты"]),
    Entity("token", "REFRESH-ТОКЕН", "Refresh token", "users",
           ["_токен хеші_", "жарамдылық мерзімі", "қайтарылған уақыты", "браузері", "берілген уақыты"]),
    Entity("xp", "XP ОҚИҒАСЫ", "XP event", "users", ["_нөмірі_", "себебі", "ұпайы", "уақыты"]),
    Entity("session", "ЖАТТЫҒУ СЕССИЯСЫ", "Practice session", "practice", [
        "_нөмірі_", "режимі", "сүзгілері", "сұрақ саны", "уақыт шегі", "күйі",
        "дұрыс жауап саны", "басталған / аяқталған уақыты"]),
    Entity("attempt", "ЖАУАП ӘРЕКЕТІ", "Question attempt", "practice", [
        "_нөмірі_", "таңдалған әріп", "SPR жауабы", "дұрыс па", "белгіленген бе",
        "жұмсалған уақыт", "уақыты"]),
    Entity("mock", "СЫНАҚ ТЕСТІ", "Mock test", "tests",
           ["_slug_", "атауы", "сипаттамасы", "үзіліс ұзақтығы", "жарияланған ба"]),
    Entity("module", "ТЕСТ МОДУЛІ", "Test module", "tests",
           ["_модуль нөмірі_", "_нұсқасы_", "уақыт шегі"]),
    Entity("test_attempt", "ТЕСТ ӘРЕКЕТІ", "Test attempt", "tests", [
        "_нөмірі_", "күйі", "үзіліс басталған уақыты", "R&W балы", "Math балы", "/жалпы балл/",
        "басталған / аяқталған уақыты"]),
    Entity("module_attempt", "МОДУЛЬ ӘРЕКЕТІ", "Module attempt", "tests",
           ["_нөмірі_", "басталған уақыты", "тапсырылған уақыты", "дұрыс жауап саны"]),
    Entity("list", "СӨЗДІК ТІЗІМІ", "Vocabulary list", "vocab",
           ["_slug_", "атауы", "сипаттамасы", "деңгейі", "реті"]),
    Entity("word", "СӨЗ", "Word", "vocab", [
        "_сөз_", "сөз табы", "анықтамасы (EN)", "аудармасы (RU, KK)", "мысал сөйлем",
        "{синонимдері}", "деңгейі"]),
    Entity("review", "СӨЗДІ ҚАЙТАЛАУ", "Word review", "vocab", ["_нөмірі_", "бағасы (1/3/4/5)", "уақыты"]),
    Entity("lesson", "САБАҚ", "Lesson", "admin", [
        "_slug_", "атауы", "белгішесі", "қысқаша мазмұны", "мазмұны", "неге маңызды",
        "реті", "жарияланған ба"]),
    Entity("import", "ИМПОРТ ЖҰМЫСЫ", "Import job", "admin", [
        "_нөмірі_", "түрі", "файл атауы", "dry-run ба", "күйі", "жолдар саны",
        "қателер", "басталған / аяқталған уақыты"]),
    Entity("audit", "СҰРАҚ АУДИТІ", "Question audit", "admin",
           ["_нөмірі_", "әрекет (I / U / D)", "ескі деректер", "жаңа деректер", "уақыты"]),
]

RELS = [
    # taxonomy
    Rel("r_sec_dom", "құрамында", "section", "domain", "1", "N"),
    Rel("r_dom_skill", "құрамында", "domain", "skill", "1", "N"),
    Rel("r_skill_q", "тексереді", "skill", "question", "1", "N"),
    Rel("r_q_choice", "нұсқалары", "question", "choice", "1", "N"),
    Rel("r_q_correct", "дұрыс жауабы", "question", "choice", "1", "1"),
    Rel("r_sec_scale", "шкаласы", "section", "scale", "1", "N"),
    Rel("r_skill_lesson", "түсіндіреді", "skill", "lesson", "1", "N"),
    # users
    Rel("r_user_token", "иеленеді", "user", "token", "1", "N"),
    Rel("r_user_xp", "жинайды", "user", "xp", "1", "N"),
    # practice
    Rel("r_user_session", "бастайды", "user", "session", "1", "N"),
    Rel("r_user_attempt", "орындайды", "user", "attempt", "1", "N"),
    Rel("r_q_attempt", "жауап алады", "question", "attempt", "1", "N"),
    Rel("r_session_attempt", "кезінде", "session", "attempt", "1", "N"),
    Rel("r_mattempt_attempt", "кезінде", "module_attempt", "attempt", "1", "N"),
    # tests
    Rel("r_mock_module", "құрамында", "mock", "module", "1", "N"),
    Rel("r_sec_module", "бөлімі", "section", "module", "1", "N"),
    Rel("r_user_tattempt", "тапсырады", "user", "test_attempt", "1", "N"),
    Rel("r_mock_tattempt", "тапсырылады", "mock", "test_attempt", "1", "N"),
    Rel("r_tattempt_mattempt", "құрамында", "test_attempt", "module_attempt", "1", "N"),
    Rel("r_module_mattempt", "орындалады", "module", "module_attempt", "1", "N"),
    # vocabulary
    Rel("r_user_review", "орындайды", "user", "review", "1", "N"),
    Rel("r_word_review", "қайталанады", "word", "review", "1", "N"),
    # admin
    Rel("r_user_import", "іске қосады", "user", "import", "1", "N"),
    Rel("r_user_audit", "өзгертеді", "user", "audit", "1", "N"),
    Rel("r_q_audit", "тарихы", "question", "audit", "1", "N"),
    # M:N — each is a junction table in the logical schema
    Rel("m_bookmark", "бетбелгі қояды", "user", "question", "M", "N", ["қойылған уақыты"], "bookmarks"),
    Rel("m_note", "жазба жазады", "user", "question", "M", "N", ["мәтіні", "өзгертілген уақыты"], "question_notes"),
    Rel("m_learn", "үйренеді", "user", "word", "M", "N",
        ["күйі", "EF коэффициенті", "интервал", "қайталау саны", "келесі қайталау", "соңғы бағасы"],
        "user_word_progress"),
    Rel("m_list_word", "құрамында", "list", "word", "M", "N", ["реті"], "vocab_list_words"),
    Rel("m_lesson_q", "қамтиды", "lesson", "question", "M", "N", ["реті"], "lesson_questions"),
    Rel("m_module_q", "қамтиды", "module", "question", "M", "N", ["реті"], "mock_test_module_questions"),
    Rel("m_session_q", "қамтиды", "session", "question", "M", "N", ["реті"], "practice_session_items"),
]


# --------------------------------------------------------------------------- HTML labels
def _font(text: str, color: str | None = None, bold: bool = False, size: int | None = None, under: bool = False) -> str:
    out = h(text)
    if under:
        out = f"<u>{out}</u>"
    if bold:
        out = f"<b>{out}</b>"
    attrs = []
    if color:
        attrs.append(f'color="{color}"')
    if size:
        attrs.append(f'point-size="{size}"')
    return f"<font {' '.join(attrs)}>{out}</font>" if attrs else out


def _fmt_attr(attr: str) -> tuple[str, bool]:
    """'_x_' -> identifier (underlined); '{x}' and '/x/' are kept as notation."""
    if attr.startswith("_") and attr.endswith("_"):
        return attr[1:-1], True
    return attr, False


def table_rows(t: Table) -> list[tuple[str, str, str]]:
    fk_cols = {c: fk for fk in t.fks for c in fk.cols}
    soft = {col: ref for tbl, col, ref in SOFT_REFS if tbl == t.name}
    rows = []
    for c in t.columns:
        keys = []
        if c.name in t.pk:
            keys.append("PK")
        if c.name in fk_cols:
            keys.append("FK")
        if not keys and c.name in t.unique_cols:
            keys.append("UQ")
        typ = c.type + (" (gen)" if c.generated else "") + ("" if c.notnull else " NULL")
        if c.name in fk_cols:
            typ += f"  → {fk_cols[c.name].ref}"
        elif c.name in soft:
            typ += f"  ⇢ {soft[c.name]} (FK жоқ)"
        rows.append((", ".join(keys), c.name, typ))
    return rows


KEY_COLORS = {"PK": "#B45309", "FK": "#1D4ED8", "PK, FK": "#7C3AED", "UQ": "#047857"}


def gv_table_label(t: Table) -> str:
    m = MOD[TABLE_MODULE[t.name]]
    title = t.name + ("   · M:N" if t.name in JUNCTIONS else "")
    parts = [
        f'<table border="1" color="{m.header}" cellborder="0" cellspacing="0" cellpadding="4" bgcolor="white"'
        f'{" style=\"dashed\"" if t.name in JUNCTIONS else ""}>',
        f'<tr><td colspan="3" bgcolor="{m.header}" align="left">{_font(title, "white", True, 12)}</td></tr>',
    ]
    for key, name, typ in table_rows(t):
        parts.append(
            "<tr>"
            f'<td align="left">{_font(key or " ", KEY_COLORS.get(key), True)}</td>'
            f'<td align="left">{_font(name, None, bool(key and "PK" in key))}</td>'
            f'<td align="left">{_font(typ, "#6B7280")}</td>'
            "</tr>"
        )
    parts.append("</table>")
    return "<" + "".join(parts) + ">"


def dio_table_label(t: Table) -> str:
    m = MOD[TABLE_MODULE[t.name]]
    title = t.name + ("&nbsp;&nbsp;· M:N" if t.name in JUNCTIONS else "")
    td = "padding:1px 4px;white-space:nowrap;line-height:13px;"
    out = [
        f'<table style="width:100%;height:100%;border-collapse:collapse;font-family:{DIO_FONT};font-size:{FONT_SIZE}px;color:#111827;">',
        f'<tr><td colspan="3" style="{td}background:{m.header};color:#fff;font-weight:bold;font-size:12px;">{title}</td></tr>',
    ]
    for key, name, typ in table_rows(t):
        key_html = f'<b style="color:{KEY_COLORS[key]}">{key}</b>' if key else ""
        name_html = f"<b>{h(name)}</b>" if key and "PK" in key else h(name)
        out.append(
            f'<tr><td style="{td}">{key_html}</td><td style="{td}">{name_html}</td>'
            f'<td style="{td}color:#6B7280;">{h(typ)}</td></tr>'
        )
    out.append("</table>")
    return "".join(out)


def gv_entity_label(e: Entity, with_attrs: bool) -> str:
    m = MOD[e.module]
    parts = [
        f'<table border="1" color="{m.header}" cellborder="0" cellspacing="0" cellpadding="4" bgcolor="white">',
        f'<tr><td bgcolor="{m.header}">{_font(e.name, "white", True, 12)}<br/>{_font(e.en, "#E5E7EB", size=9)}</td></tr>',
    ]
    if with_attrs:
        for a in e.attrs:
            text, ident = _fmt_attr(a)
            parts.append(f'<tr><td align="left">{_font(text, None, ident, under=ident)}</td></tr>')
    parts.append("</table>")
    return "<" + "".join(parts) + ">"


def dio_entity_label(e: Entity, with_attrs: bool) -> str:
    m = MOD[e.module]
    td = "padding:1px 6px;white-space:nowrap;line-height:13px;"
    out = [
        f'<table style="width:100%;height:100%;border-collapse:collapse;font-family:{DIO_FONT};font-size:{FONT_SIZE}px;color:#111827;">',
        f'<tr><td style="{td}background:{m.header};color:#fff;text-align:center;">'
        f'<b style="font-size:12px;">{h(e.name)}</b><br><span style="font-size:9px;color:#E5E7EB;">{h(e.en)}</span></td></tr>',
    ]
    if with_attrs:
        for a in e.attrs:
            text, ident = _fmt_attr(a)
            cell = f"<b><u>{h(text)}</u></b>" if ident else h(text)
            out.append(f'<tr><td style="{td}">{cell}</td></tr>')
    out.append("</table>")
    return "".join(out)


# --------------------------------------------------------------------------- graphviz
def run_dot(dot_src: str) -> dict:
    if not shutil.which("dot"):
        raise SystemExit("Graphviz is not installed: brew install graphviz / apt-get install graphviz")
    res = subprocess.run(["dot", "-Tjson"], input=dot_src.encode(), capture_output=True, check=True)
    # Graphviz 2.4x can emit broken UTF-8 inside HTML labels in JSON; labels are not used here.
    return json.loads(res.stdout.decode("utf-8", errors="replace"), strict=False)


def gv_id(s: str) -> str:
    return '"' + s.replace('"', r"\"") + '"'


def logical_dot(tables: dict[str, Table]) -> str:
    lines = [
        "digraph logical {",
        f'graph [rankdir=LR, splines=ortho, nodesep=0.45, ranksep=1.1, pad=0.4, fontname="{GV_FONT}", newrank=true];',
        f'node [shape=plain, fontname="{GV_FONT}", fontsize={FONT_SIZE}];',
        f'edge [dir=both, arrowsize=0.8, penwidth=1.2, color="{EDGE_COLOR}"];',
    ]
    for m in MODULES:
        lines.append(f"subgraph cluster_{m.key} {{")
        lines.append(
            f'label=<<b>{h(m.title)}</b>>; labeljust=l; fontsize=15; style="rounded,filled"; '
            f'fillcolor="{m.fill}"; color="{m.stroke}"; margin=18;'
        )
        for name in sorted(t for t, mod in TABLE_MODULE.items() if mod == m.key and t in tables):
            lines.append(f"{gv_id(name)} [label={gv_table_label(tables[name])}];")
        lines.append("}")
    for t in tables.values():
        for fk in t.fks:
            tail = "teeodot" if fk.nullable else "teetee"
            lines.append(f'{gv_id(fk.ref)} -> {gv_id(t.name)} [arrowtail={tail}, arrowhead=crowodot];')
    for tbl, _col, ref in SOFT_REFS:
        lines.append(f'{gv_id(ref)} -> {gv_id(tbl)} [style=dashed, arrowtail=none, arrowhead=none, color="#9CA3AF"];')
    lines.append("}")
    return "\n".join(lines)


def conceptual_dot(with_attrs: bool) -> str:
    # neato (spring model) gives the classic Chen-style picture: relationship diamonds sit
    # between their entities. A fixed seed keeps the layout stable between runs.
    lines = [
        "graph conceptual {",
        f'graph [layout=neato, mode=major, start=7, overlap=false, sep="+14", splines=polyline, pad=0.4, '
        f'fontname="{GV_FONT}"];',
        f'node [fontname="{GV_FONT}", fontsize={FONT_SIZE}];',
        f'edge [penwidth=1.2, color="{EDGE_COLOR}", fontname="{GV_FONT}", fontsize=12, labeldistance=1.7, '
        f'labelangle=30, len={1.5 if with_attrs else 1.1}];',
    ]
    for e in ENTITIES:
        lines.append(f"{gv_id(e.key)} [shape=plain, label={gv_entity_label(e, with_attrs)}];")
    for r in RELS:
        kind = "mn" if r.table else ("one" if r.card_b == "1" else "1n")
        lines.append(f'{gv_id(r.key)} [shape=diamond, label={gv_id(r.verb)}, style=filled, '
                     f'fillcolor="{REL_FILL[kind]}", color="{REL_STROKE[kind]}", margin="0.02,0.02"];')
        lines.append(f'{gv_id(r.a)} -- {gv_id(r.key)} [taillabel={gv_id(r.card_a)}];')
        lines.append(f'{gv_id(r.key)} -- {gv_id(r.b)} [headlabel={gv_id(r.card_b)}];')
        if r.attrs and with_attrs:
            label = "<" + "<br/>".join(h(a) for a in r.attrs) + ">"
            lines.append(f'{gv_id(r.key + "_attrs")} [shape=box, style="rounded,dashed,filled", fillcolor="#FFFFFF", '
                         f'color="#C2611A", fontsize=10, label={label}];')
            lines.append(f'{gv_id(r.key)} -- {gv_id(r.key + "_attrs")} [style=dashed, color="#C2611A", len=0.6];')
    lines.append("}")
    return "\n".join(lines)


REL_FILL = {"1n": "#FFF9DB", "one": "#FDE8EF", "mn": "#FFE8CC"}
REL_STROKE = {"1n": "#C9A227", "one": "#C2416B", "mn": "#C2611A"}


# --------------------------------------------------------------------------- layout → draw.io
def parse_layout(js: dict) -> tuple[float, dict, list[dict], list[dict]]:
    """Return (height, nodes by name, clusters, edges) in Graphviz points, y flipped to top-down."""
    x0, y0, x1, y1 = map(float, js["bb"].split(","))
    H = y1

    def flip(x: float, y: float) -> tuple[float, float]:
        return x, H - y

    nodes, clusters = {}, []
    for obj in js.get("objects", []):
        if obj["name"].startswith("cluster_"):
            bx0, by0, bx1, by1 = map(float, obj["bb"].split(","))
            clusters.append({"key": obj["name"][8:], "x": bx0, "y": H - by1, "w": bx1 - bx0, "h": by1 - by0})
        elif "pos" in obj:
            cx, cy = flip(*map(float, obj["pos"].split(",")))
            w, hgt = float(obj["width"]) * 72, float(obj["height"]) * 72
            nodes[obj["name"]] = {"gvid": obj["_gvid"], "x": cx - w / 2, "y": cy - hgt / 2, "w": w, "h": hgt}
    by_gvid = {n["gvid"]: name for name, n in nodes.items()}
    edges = []
    for e in js.get("edges", []):
        pos = e["pos"].split()
        start = end = None
        pts = []
        for p in pos:
            if p.startswith("s,"):
                start = flip(*map(float, p[2:].split(",")))
            elif p.startswith("e,"):
                end = flip(*map(float, p[2:].split(",")))
            else:
                pts.append(flip(*map(float, p.split(","))))
        spline = pts[0::3]  # piecewise-linear routes: every third point is a segment end
        path = ([start] if start else []) + spline + ([end] if end else [])
        item = {"tail": by_gvid[e["tail"]], "head": by_gvid[e["head"]], "path": _clean(path)}
        for key in ("head_lp", "tail_lp"):
            if key in e:
                item[key] = flip(*map(float, e[key].split(",")))
        edges.append(item)
    return H, nodes, clusters, edges


def _clean(path: list[tuple[float, float]]) -> list[tuple[float, float]]:
    out: list[tuple[float, float]] = []
    for p in path:
        p = (round(p[0], 1), round(p[1], 1))
        if out and abs(out[-1][0] - p[0]) < 0.5 and abs(out[-1][1] - p[1]) < 0.5:
            continue
        out.append(p)
    # drop collinear middle points
    res = out[:2]
    for p in out[2:]:
        a, b = res[-2], res[-1]
        if (abs(a[0] - b[0]) < 0.5 and abs(b[0] - p[0]) < 0.5) or (abs(a[1] - b[1]) < 0.5 and abs(b[1] - p[1]) < 0.5):
            res[-1] = p
        else:
            res.append(p)
    return res


class DrawioPage:
    def __init__(self, name: str, page_id: str, offset: tuple[float, float] = (40, 120)):
        self.name = name
        self.page_id = page_id
        self.ox, self.oy = offset
        self.cells: list[str] = []
        self.n = 0

    def _id(self) -> str:
        self.n += 1
        return f"c{self.n}"

    def vertex(self, value: str, style: str, x: float, y: float, w: float, hgt: float, absolute: bool = False) -> str:
        cid = self._id()
        if not absolute:
            x, y = x + self.ox, y + self.oy
        self.cells.append(
            f'<mxCell id="{cid}" value={quoteattr(value)} style={quoteattr(style)} vertex="1" parent="1">'
            f'<mxGeometry x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{hgt:.1f}" as="geometry"/></mxCell>'
        )
        return cid

    def edge(self, src: str, dst: str, src_box: dict, dst_box: dict, path: list, style: str,
             labels: list[tuple[str, tuple[float, float]]] = ()) -> str:
        cid = self._id()
        p = [(x + self.ox, y + self.oy) for x, y in path]
        sx, sy = p[0]
        tx, ty = p[-1]
        sb = {k: src_box[k] + (self.ox if k == "x" else self.oy if k == "y" else 0) for k in ("x", "y", "w", "h")}
        tb = {k: dst_box[k] + (self.ox if k == "x" else self.oy if k == "y" else 0) for k in ("x", "y", "w", "h")}
        cons = (
            f"exitX={_clamp((sx - sb['x']) / sb['w']):.4f};exitY={_clamp((sy - sb['y']) / sb['h']):.4f};"
            "exitDx=0;exitDy=0;exitPerimeter=0;"
            f"entryX={_clamp((tx - tb['x']) / tb['w']):.4f};entryY={_clamp((ty - tb['y']) / tb['h']):.4f};"
            "entryDx=0;entryDy=0;entryPerimeter=0;"
        )
        waypoints = "".join(f'<mxPoint x="{x:.1f}" y="{y:.1f}"/>' for x, y in p[1:-1])
        self.cells.append(
            f'<mxCell id="{cid}" style={quoteattr(style + cons)} edge="1" parent="1" source="{src}" target="{dst}">'
            f'<mxGeometry relative="1" as="geometry"><Array as="points">{waypoints}</Array></mxGeometry></mxCell>'
        )
        for text, (lx, ly) in labels:
            frac, (px, py) = _nearest_on_path(p, (lx + self.ox, ly + self.oy))
            lid = self._id()
            self.cells.append(
                f'<mxCell id="{lid}" value={quoteattr(text)} style={quoteattr(EDGE_LABEL_STYLE)} vertex="1" '
                f'connectable="0" parent="{cid}"><mxGeometry x="{2 * frac - 1:.4f}" relative="1" as="geometry">'
                f'<mxPoint x="{lx + self.ox - px:.1f}" y="{ly + self.oy - py:.1f}" as="offset"/></mxGeometry></mxCell>'
            )
        return cid

    def xml(self) -> str:
        return (
            f'<diagram id="{self.page_id}" name={quoteattr(self.name)}>'
            '<mxGraphModel dx="1200" dy="800" grid="1" gridSize="10" guides="1" tooltips="1" connect="1" arrows="1" '
            'fold="1" page="0" pageScale="1" pageWidth="1600" pageHeight="1200" math="0" shadow="0"><root>'
            '<mxCell id="0"/><mxCell id="1" parent="0"/>' + "".join(self.cells) + "</root></mxGraphModel></diagram>"
        )


EDGE_LABEL_STYLE = (
    f"edgeLabel;html=1;align=center;verticalAlign=middle;resizable=0;points=[];fontFamily={DIO_FONT};"
    "fontSize=12;fontStyle=1;fontColor=#111827;labelBackgroundColor=none;"
)


def _clamp(v: float) -> float:
    return min(1.0, max(0.0, v))


def _nearest_on_path(path: list, pt: tuple[float, float]) -> tuple[float, tuple[float, float]]:
    """Fraction along the polyline (0..1) of the point nearest to pt, and that point."""
    lengths = [((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5 for a, b in zip(path, path[1:])]
    total = sum(lengths) or 1.0
    best = (float("inf"), 0.0, path[0])
    acc = 0.0
    for (a, b), ln in zip(zip(path, path[1:]), lengths):
        if ln == 0:
            continue
        t = max(0.0, min(1.0, ((pt[0] - a[0]) * (b[0] - a[0]) + (pt[1] - a[1]) * (b[1] - a[1])) / ln**2))
        q = (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
        d = (q[0] - pt[0]) ** 2 + (q[1] - pt[1]) ** 2
        if d < best[0]:
            best = (d, (acc + t * ln) / total, q)
        acc += ln
    return best[1], best[2]


def cluster_style(m: Module) -> str:
    return (
        f"rounded=1;arcSize=1;whiteSpace=wrap;html=1;fillColor={m.fill};strokeColor={m.stroke};"
        f"verticalAlign=top;align=left;spacingLeft=10;spacingTop=4;fontFamily={DIO_FONT};fontSize=15;"
        f"fontStyle=1;fontColor=#374151;"
    )


def box_style(stroke: str, dashed: bool = False) -> str:
    return (
        f"shape=rect;html=1;whiteSpace=wrap;overflow=fill;fillColor=#FFFFFF;strokeColor={stroke};"
        f"fontFamily={DIO_FONT};fontSize={FONT_SIZE};fontColor=#111827;align=left;verticalAlign=top;spacing=0;"
        + ("dashed=1;dashPattern=6 3;" if dashed else "")
    )


def title_block(page: DrawioPage, title: str, subtitle: str) -> None:
    page.vertex(
        f'<b style="font-size:22px;">{h(title)}</b><br><span style="font-size:13px;color:#4B5563;">{h(subtitle)}</span>',
        f"text;html=1;align=left;verticalAlign=top;whiteSpace=wrap;fillColor=none;strokeColor=none;fontColor=#111827;fontFamily={DIO_FONT};",
        40, 20, 1400, 70, absolute=True,
    )


def legend_block(page: DrawioPage, x: float, y: float, rows: list[str], width: float = 330) -> None:
    body = "".join(f"<div style='margin:3px 0;'>{r}</div>" for r in rows)
    page.vertex(
        f"<b style='font-size:13px;'>Шартты белгілер</b>{body}",
        f"rounded=1;arcSize=4;whiteSpace=wrap;html=1;fillColor=#FFFFFF;strokeColor=#9CA3AF;align=left;"
        f"verticalAlign=top;spacing=10;fontColor=#111827;fontFamily={DIO_FONT};fontSize=11;",
        x, y, width, 34 + 20 * len(rows), absolute=True,
    )


def build_logical(tables: dict[str, Table]) -> tuple[str, int]:
    H, nodes, clusters, edges = parse_layout(run_dot(logical_dot(tables)))
    page = DrawioPage("Логикалық схема", "logical")
    title_block(page, "Qadam — логикалық схема",
                f"PostgreSQL 16, sat схемасы: {len(tables)} кесте. Әр кестеде өрістер, деректер типтері, PK және FK. "
                "Сызықтар — сыртқы кілттер (FK).")
    for c in clusters:
        page.vertex(h(MOD[c["key"]].title), cluster_style(MOD[c["key"]]), c["x"], c["y"], c["w"], c["h"])
    ids = {}
    for name, n in nodes.items():
        m = MOD[TABLE_MODULE[name]]
        ids[name] = page.vertex(dio_table_label(tables[name]), box_style(m.header, name in JUNCTIONS),
                                n["x"], n["y"], n["w"], n["h"])
    fk_count = 0
    for e in edges:
        parent, child = e["tail"], e["head"]
        fk = next((f for f in tables[child].fks if f.ref == parent), None)
        if fk is None:  # soft reference
            style = f"edgeStyle=orthogonalEdgeStyle;rounded=0;html=1;dashed=1;endArrow=none;startArrow=none;strokeColor=#9CA3AF;"
        else:
            fk_count += 1
            start = "ERzeroToOne" if fk.nullable else "ERmandOne"
            style = (f"edgeStyle=orthogonalEdgeStyle;rounded=0;html=1;startArrow={start};endArrow=ERzeroToMany;"
                     f"startFill=0;endFill=0;strokeColor={EDGE_COLOR};strokeWidth=1.2;")
        page.edge(ids[parent], ids[child], nodes[parent], nodes[child], e["path"], style)
    width = max(n["x"] + n["w"] for n in nodes.values()) + 40
    legend_block(page, width + 60, 120, [
        "<b style='color:#B45309'>PK</b> — бастапқы кілт (primary key)",
        "<b style='color:#1D4ED8'>FK</b> — сыртқы кілт (foreign key), → сілтейтін кесте",
        "<b style='color:#7C3AED'>PK, FK</b> — құрама бастапқы кілттің бөлігі әрі сыртқы кілт",
        "<b style='color:#047857'>UQ</b> — бірегей мән (UNIQUE)",
        "NULL — бос болуы мүмкін өріс; (gen) — генерацияланатын баған",
        "┼┼ ата-кесте жағы: міндетті түрде бір жол",
        "┼○ ата-кесте жағы: нөл немесе бір (FK бос болуы мүмкін)",
        "○< бала-кесте жағы: нөл немесе көп жол (1:N)",
        "Үзік шекара, «· M:N» — M:N байланысын шешетін аралық кесте",
        "Сұр үзік сызық — FK-сыз логикалық сілтеме (аудит журналы)",
    ], width=400)
    return "<mxfile host=\"Qadam scripts/build_diagrams.py\" type=\"device\">" + page.xml() + "</mxfile>", fk_count


def build_conceptual_page(with_attrs: bool) -> DrawioPage:
    H, nodes, clusters, edges = parse_layout(run_dot(conceptual_dot(with_attrs)))
    name = "ER-диаграмма (толық)" if with_attrs else "ER-диаграмма (жалпы көрініс)"
    page = DrawioPage(name, "er-full" if with_attrs else "er-overview")
    title_block(
        page,
        "Qadam — концептуалдық ER-диаграмма" + ("" if with_attrs else " (жалпы көрініс)"),
        f"{len(ENTITIES)} мән (entity), {len(RELS)} байланыс: "
        f"{sum(1 for r in RELS if not r.table and r.card_b == 'N')} — 1:N, "
        f"{sum(1 for r in RELS if r.card_a == r.card_b == '1')} — 1:1, {sum(1 for r in RELS if r.table)} — M:N. "
        + ("Мәндер атрибуттарымен." if with_attrs else "Атрибуттар толық бетте."),
    )
    for c in clusters:
        page.vertex(h(MOD[c["key"]].title), cluster_style(MOD[c["key"]]), c["x"], c["y"], c["w"], c["h"])
    ents = {e.key: e for e in ENTITIES}
    rels = {r.key: r for r in RELS}
    ids = {}
    for key, n in nodes.items():
        if key in ents:
            e = ents[key]
            ids[key] = page.vertex(dio_entity_label(e, with_attrs), box_style(MOD[e.module].header),
                                   n["x"], n["y"], n["w"], n["h"])
        elif key in rels:
            r = rels[key]
            kind = "mn" if r.table else ("one" if r.card_b == "1" else "1n")
            ids[key] = page.vertex(
                h(r.verb),
                f"shape=rhombus;perimeter=rhombusPerimeter;whiteSpace=wrap;html=1;fillColor={REL_FILL[kind]};strokeColor={REL_STROKE[kind]};fontColor=#111827;"
                f"fontFamily={DIO_FONT};fontSize={FONT_SIZE};",
                n["x"], n["y"], n["w"], n["h"])
        else:  # attribute box of an M:N relationship
            r = rels[key.removesuffix("_attrs")]
            ids[key] = page.vertex(
                "<br>".join(h(a) for a in r.attrs),
                f"rounded=1;whiteSpace=wrap;html=1;dashed=1;fillColor=#FFFFFF;strokeColor=#C2611A;fontColor=#111827;"
                f"fontFamily={DIO_FONT};fontSize=10;",
                n["x"], n["y"], n["w"], n["h"])
    for e in edges:
        a, b = e["tail"], e["head"]
        dashed = b.endswith("_attrs")
        style = (f"edgeStyle=none;rounded=0;html=1;endArrow=none;startArrow=none;strokeWidth=1.2;"
                 + ("dashed=1;strokeColor=#C2611A;" if dashed else f"strokeColor={EDGE_COLOR};"))
        rel = rels.get(b) or rels.get(a)
        labels = []
        if not dashed and rel:
            if a in ents and "tail_lp" in e:
                labels.append((rel.card_a if a == rel.a else rel.card_b, e["tail_lp"]))
            if b in ents and "head_lp" in e:
                labels.append((rel.card_b if b == rel.b else rel.card_a, e["head_lp"]))
        page.edge(ids[a], ids[b], nodes[a], nodes[b], e["path"], style, labels)
    width = max(n["x"] + n["w"] for n in nodes.values()) + 40
    legend_block(page, width + 60, 120, [
        "Тіктөртбұрыш — мән (entity); ішінде атрибуттары",
        "<b><u>асты сызылған</u></b> — идентификатор (кілттік атрибут)",
        "{ … } — көп мәнді атрибут; / … / — туынды атрибут",
        "<span style='background:#FFF9DB;border:1px solid #C9A227;padding:0 4px;'>ромб</span> — 1:N байланыс",
        "<span style='background:#FDE8EF;border:1px solid #C2416B;padding:0 4px;'>ромб</span> — 1:1 байланыс",
        "<span style='background:#FFE8CC;border:1px solid #C2611A;padding:0 4px;'>ромб</span> — M:N байланыс, "
        "үзік жақтауда — байланыс атрибуттары",
        "Сызық ұштарындағы 1, N, M — байланыстың кардиналдығы",
    ], width=380)
    return page


def build_conceptual() -> str:
    pages = [build_conceptual_page(True), build_conceptual_page(False)]
    return "<mxfile host=\"Qadam scripts/build_diagrams.py\" type=\"device\">" + "".join(p.xml() for p in pages) + "</mxfile>"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", help="database URL (default: ADMIN_DATABASE_URL from .env)")
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    args = parser.parse_args()

    url = to_psycopg_url(args.url or get_settings().admin_database_url)
    tables = read_schema(url)
    args.out.mkdir(parents=True, exist_ok=True)

    logical, fk_count = build_logical(tables)
    (args.out / "qadam_logical_schema.drawio").write_text(logical, encoding="utf-8")
    (args.out / "qadam_er_conceptual.drawio").write_text(build_conceptual(), encoding="utf-8")

    junction_in_db = {t for t in JUNCTIONS if t in tables}
    print(f"logical:    {len(tables)} tables, {fk_count} foreign keys, {len(junction_in_db)} junction tables")
    print(f"conceptual: {len(ENTITIES)} entities, {len(RELS)} relationships "
          f"({sum(1 for r in RELS if r.table)} M:N, {sum(1 for r in RELS if r.card_a == r.card_b == '1')} 1:1)")
    print(f"written to {args.out}")


if __name__ == "__main__":
    main()
