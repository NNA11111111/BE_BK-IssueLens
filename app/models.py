from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class ApiModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class Ticket(ApiModel):
    code: str
    room_code: str
    device: str
    symptom: str
    name: str
    priority: Literal["urgent", "high", "normal", "low"]
    status: Literal["waiting", "assigned", "doing", "paused", "done"]
    team: str | None
    confirm_count: int
    confirmed_by_me: bool
    mine: bool
    has_photo: bool
    reopened: bool
    pause_reason: str | None
    close_note: str
    used_parts: dict[str, int]
    reported_at: datetime
    assigned_at: datetime | None
    started_at: datetime | None
    closed_at: datetime | None

    @classmethod
    def of(cls, row: dict) -> "Ticket":
        return cls(**row, has_photo=row["mine"] and row["photo"] is not None)


class Room(ApiModel):
    code: str
    block: str
    floor: int
    kind: str
    tickets: list[Ticket]


class SentTicket(ApiModel):
    duplicate: bool
    ticket: Ticket
