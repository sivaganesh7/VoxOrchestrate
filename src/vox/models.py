from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class Slot(StrEnum):
    MORNING = "09:00-11:00"
    MIDDAY = "11:00-13:00"
    AFTERNOON = "14:00-16:00"
    EVENING = "16:00-18:00"


class Details(BaseModel):
    problem: str | None = None
    landmark: str | None = None
    preferred_slot: Slot | None = None
    language: Literal["en", "hi", "mixed"] = "en"
    intent: Literal["continue", "cancel", "opt_out"] = "continue"
    urgent: bool = False
    ambiguous: bool = False


class CallRequest(BaseModel):
    visit_id: str = Field(pattern=r"^V\d{3}$")
    key: str | None = Field(default=None, max_length=10)
    text: str = Field(default="", max_length=4000)
    question: str = Field(default="", max_length=500)
    event_id: str = Field(min_length=8, max_length=100, pattern=r"^[\w-]+$")


class ReviewRequest(BaseModel):
    action: Literal["cancel", "keep_pending"]
    note: str = Field(min_length=5, max_length=1000)

    @field_validator("note")
    @classmethod
    def meaningful_note(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 5:
            raise ValueError("Record a review note of at least five non-padding characters.")
        return value


class Outcome(BaseModel):
    visit_id: str
    event_id: str
    status: str
    reason: str
    message: str
    details: Details | None = None
    faq: dict | None = None
    route: list[str]
