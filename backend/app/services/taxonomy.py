from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.schemas.taxonomy import DomainOut, SectionOut, SkillOut

TAXONOMY_SQL = """
SELECT sec.id AS section_id, sec.code AS section_code, sec.name AS section_name,
       d.id AS domain_id, d.code AS domain_code, d.name AS domain_name, d.exam_weight,
       sk.id AS skill_id, sk.code AS skill_code, sk.name AS skill_name, sk.description,
       count(q.id) FILTER (WHERE q.is_active) AS question_count
  FROM sections sec
  JOIN domains d  ON d.section_id = sec.id
  JOIN skills sk  ON sk.domain_id = d.id
  LEFT JOIN questions q ON q.skill_id = sk.id
 GROUP BY sec.id, d.id, sk.id
 ORDER BY sec.sort_order, d.sort_order, sk.sort_order
"""


def get_taxonomy(db: Session) -> list[SectionOut]:
    sections: dict[int, SectionOut] = {}
    domains: dict[int, DomainOut] = {}
    for r in db.execute(text(TAXONOMY_SQL)).mappings():
        section = sections.setdefault(r["section_id"], SectionOut(
            id=r["section_id"], code=r["section_code"], name=r["section_name"], question_count=0, domains=[]))
        domain = domains.get(r["domain_id"])
        if domain is None:
            domain = DomainOut(id=r["domain_id"], code=r["domain_code"], name=r["domain_name"],
                               exam_weight=float(r["exam_weight"]), question_count=0, skills=[])
            domains[r["domain_id"]] = domain
            section.domains.append(domain)
        domain.skills.append(SkillOut(id=r["skill_id"], code=r["skill_code"], name=r["skill_name"],
                                      description=r["description"], question_count=r["question_count"]))
        domain.question_count += r["question_count"]
        section.question_count += r["question_count"]
    return list(sections.values())
