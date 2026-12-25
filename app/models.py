from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from pydantic.alias_generators import to_camel

Priority = Literal["urgent", "high", "normal", "low"]
Status = Literal["waiting", "assigned", "doing", "paused", "done", "dropped"]
Team = Literal["Điện", "Điện lạnh", "CNTT", "Nội thất"]
Hazard = Literal["none", "fire", "exposed_wire", "water_near_electricity"]
DropReason = Literal["Ảnh không liên quan", "Báo sai phòng", "Không thuộc CSVC"]
PartName = Annotated[str, StringConstraints(min_length=1, max_length=40)]
UsedParts = Annotated[
    dict[PartName, Annotated[int, Field(ge=0, le=99)]], Field(max_length=10)
]


class ApiModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class Ticket(ApiModel):
    code: str
    room_code: str
    device: str
    symptom: str
    name: str
    priority: Priority
    status: Status
    team: str | None
    confirm_count: int
    confirmed_by_me: bool
    mine: bool
    has_photo: bool
    has_after_photo: bool
    reopened: bool
    pause_reason: str | None
    drop_reason: str | None
    close_note: str
    used_parts: dict[str, int]
    reported_at: datetime
    assigned_at: datetime | None
    started_at: datetime | None
    closed_at: datetime | None

    @classmethod
    def of(cls, row: dict) -> "Ticket":
        return cls(
            **row,
            has_photo=row["mine"] and row["photo"] is not None,
            has_after_photo=row["mine"] and row["after_photo"] is not None,
        )


class AiReading(ApiModel):
    summary: str
    hazard: Hazard
    priority: Priority
    bring: list[str]


class StaffTicket(Ticket):
    note: str
    priority_from: Literal["default", "rule", "ai", "staff"]
    ai: AiReading | None
    block: str
    floor: int
    room_kind: str

    @classmethod
    def of(cls, row: dict) -> "StaffTicket":
        return cls(
            **row,
            has_photo=row["photo"] is not None,
            has_after_photo=row["after_photo"] is not None,
        )


class Room(ApiModel):
    code: str
    block: str
    floor: int
    kind: str
    tickets: list[Ticket]


class StaffRoom(ApiModel):
    code: str
    block: str
    floor: int
    kind: str
    open_tickets: int
    send_photos_to_ai: bool


class RoomChange(ApiModel):
    send_photos_to_ai: bool


class Failures(ApiModel):
    room_code: str
    device: str
    count: int


class RepairTime(ApiModel):
    team: Team
    ticket_count: int
    mean_hours: float


class Stats(ApiModel):
    since: date
    ticket_count: int
    rooms: list[str]
    failures: list[Failures]
    repair_times: list[RepairTime]
    used_parts: dict[str, int]


class SentTicket(ApiModel):
    duplicate: bool
    ticket: Ticket


class LoginRequest(ApiModel):
    email: Annotated[str, StringConstraints(max_length=200)]
    password: Annotated[str, StringConstraints(max_length=200)]


class Who(ApiModel):
    email: str
    name: str
    role: Literal["technician", "dispatcher"]
    team: Team | None


class SignedIn(ApiModel):
    token: str
    account: Who


class Accept(ApiModel):
    action: Literal["accept"]


class Pause(ApiModel):
    action: Literal["pause"]
    reason: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
    ]


class GiveBack(ApiModel):
    action: Literal["giveBack"]


class Assign(ApiModel):
    action: Literal["assign"]
    team: Team


class SetPriority(ApiModel):
    action: Literal["setPriority"]
    priority: Priority


class Drop(ApiModel):
    action: Literal["drop"]
    reason: DropReason


class Restore(ApiModel):
    action: Literal["restore"]


class Reopen(ApiModel):
    action: Literal["reopen"]


class Undo(ApiModel):
    action: Literal["undo"]


TechnicianChange = Accept | Pause | GiveBack
Change = Annotated[
    TechnicianChange | Assign | SetPriority | Drop | Restore | Reopen | Undo,
    Field(discriminator="action"),
]
