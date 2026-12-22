"""Pydantic schema for validated structured spending queries."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

QueryIntent = Literal["total", "compare", "largest", "list", "over_budget"]


class StructuredQuery(BaseModel):
    """Structured query produced by rule-based or optional LLM parser."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    intent: QueryIntent
    category: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    comparison_start_date: str | None = None
    comparison_end_date: str | None = None
    period_label: str | None = None
    comparison_label: str | None = None

    @field_validator("start_date", "end_date", "comparison_start_date", "comparison_end_date")
    @classmethod
    def _validate_iso_date(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        try:
            datetime.strptime(value, "%Y-%m-%d")
        except ValueError as exc:
            raise ValueError(f"Date must be YYYY-MM-DD, got '{value}'.") from exc
        return value

    @model_validator(mode="after")
    def _validate_ranges(self) -> "StructuredQuery":
        if self.start_date and self.end_date and self.start_date > self.end_date:
            raise ValueError("start_date cannot be after end_date.")
        if (
            self.comparison_start_date
            and self.comparison_end_date
            and self.comparison_start_date > self.comparison_end_date
        ):
            raise ValueError("comparison_start_date cannot be after comparison_end_date.")
        return self
