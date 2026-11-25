"""Server-side grading. The client never decides whether an answer is correct."""
from __future__ import annotations

from app.core.errors import AppError
from app.models import Question
from app.services import spr_check


def correct_label(question: Question) -> str | None:
    return next((c.label for c in question.choices if c.is_correct), None)


def validate_answer_kind(question: Question, selected_label: str | None, spr_response: str | None) -> None:
    if question.qtype == "mcq" and spr_response:
        raise AppError("This is a multiple-choice question: send selected_label", code="wrong_answer_type",
                       status_code=422)
    if question.qtype == "spr" and selected_label:
        raise AppError("This is a student-produced response question: send spr_response",
                       code="wrong_answer_type", status_code=422)
    if question.qtype == "mcq" and selected_label and selected_label not in {c.label for c in question.choices}:
        raise AppError(f"Choice {selected_label} does not exist", code="unknown_choice", status_code=422)


def is_answer_correct(question: Question, selected_label: str | None, spr_response: str | None) -> bool:
    if question.qtype == "mcq":
        return selected_label is not None and selected_label == correct_label(question)
    return spr_check.is_correct(spr_response, question.spr_answers)
