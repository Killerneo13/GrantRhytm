from __future__ import annotations

from decimal import Decimal

from sqlalchemy import ForeignKey, Numeric, SmallInteger, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.enums import MODULE_VARIANT


class Section(Base):
    __tablename__ = "sections"

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    code: Mapped[str] = mapped_column(String(8))
    name: Mapped[str] = mapped_column(String(64))
    sort_order: Mapped[int] = mapped_column(SmallInteger)

    domains: Mapped[list[Domain]] = relationship(back_populates="section", order_by="Domain.sort_order")


class Domain(Base):
    __tablename__ = "domains"

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    section_id: Mapped[int] = mapped_column(ForeignKey("sections.id"))
    code: Mapped[str] = mapped_column(String(8))
    name: Mapped[str] = mapped_column(String(80))
    exam_weight: Mapped[Decimal] = mapped_column(Numeric(4, 3))
    sort_order: Mapped[int] = mapped_column(SmallInteger)

    section: Mapped[Section] = relationship(back_populates="domains")
    skills: Mapped[list[Skill]] = relationship(back_populates="domain", order_by="Skill.sort_order")


class Skill(Base):
    __tablename__ = "skills"

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    domain_id: Mapped[int] = mapped_column(ForeignKey("domains.id"))
    code: Mapped[str] = mapped_column(String(12))
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column(SmallInteger)

    domain: Mapped[Domain] = relationship(back_populates="skills")


class ScoreConversion(Base):
    __tablename__ = "score_conversion"

    section_id: Mapped[int] = mapped_column(ForeignKey("sections.id"), primary_key=True)
    module2_variant: Mapped[str] = mapped_column(MODULE_VARIANT, primary_key=True)
    percent_correct: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    scaled_score: Mapped[int] = mapped_column(SmallInteger)
