from __future__ import annotations

from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict

T = TypeVar("T")


class ApiModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page(ApiModel, Generic[T]):
    """Single pagination format: {items, total, page, page_size}."""

    items: list[T]
    total: int
    page: int
    page_size: int


class Message(ApiModel):
    message: str
