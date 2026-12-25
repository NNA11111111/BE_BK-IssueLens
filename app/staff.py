from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, Response
from fastapi import UploadFile
from fastapi.responses import JSONResponse
from pydantic import Json

from . import auth, export, photos, rooms, stats, work
from .deps import Account, Conn, Dispatcher, Technician, Token
from .models import (
    Accept,
    Assign,
    Change,
    Drop,
    GiveBack,
    LoginRequest,
    Pause,
    Priority,
    Reopen,
    Restore,
    RoomChange,
    SetPriority,
    SignedIn,
    StaffRoom,
    StaffTicket,
    Stats,
    Status,
    Team,
    TechnicianChange,
    Undo,
    UsedParts,
    Who,
)

router = APIRouter()


@router.post("/auth/login")
def login(body: LoginRequest, request: Request, response: Response, conn: Conn) -> SignedIn:
    try:
        found = auth.login(conn, body.email, body.password)
    except auth.TooManyFailures:
        raise HTTPException(429, "Sai mật khẩu quá nhiều lần. Hãy thử lại sau 15 phút.")
    if found is None:
        return JSONResponse({"detail": "Email hoặc mật khẩu không đúng."}, 401)
    token, account = found
    response.set_cookie(
        "session",
        token,
        max_age=auth.SESSION_DAYS * 86400,
        httponly=True,
        samesite="strict",
        secure=request.headers.get("x-forwarded-proto") == "https",
    )
    return SignedIn(token=token, account=Who(**account))


@router.post("/auth/logout", status_code=204)
def logout(response: Response, conn: Conn, token: Token) -> None:
    auth.logout(conn, token)
    response.delete_cookie("session")


@router.get("/auth/me")
def me(account: Account) -> Who:
    return Who(**account)


def staff_ticket(conn: Conn, account: Account, code: str) -> dict:
    ticket = work.find(conn, account, code)
    if ticket is None:
        raise HTTPException(404, "Không tìm thấy phiếu này.")
    return ticket


@router.get("/admin/tickets")
def list_tickets(
    conn: Conn,
    account: Account,
    status: Annotated[list[Status] | None, Query()] = None,
    team: Team | None = None,
    priority: Priority | None = None,
) -> list[StaffTicket]:
    return [
        StaffTicket.of(row)
        for row in work.listing(conn, account, status, team, priority)
    ]


@router.get("/admin/tickets/{code}")
def read_ticket(code: str, conn: Conn, account: Account) -> StaffTicket:
    return StaffTicket.of(staff_ticket(conn, account, code))


@router.patch("/admin/tickets/{code}")
def change_ticket(
    code: str, body: Change, conn: Conn, account: Account
) -> StaffTicket:
    needed = "technician" if isinstance(body, TechnicianChange) else "dispatcher"
    if account["role"] != needed:
        raise HTTPException(403, "Tài khoản này không có quyền làm việc đó.")
    code = staff_ticket(conn, account, code)["code"]
    match body:
        case Accept():
            work.accept(conn, account, code)
        case Pause(reason=reason):
            work.pause(conn, account, code, reason)
        case GiveBack():
            work.give_back(conn, account, code)
        case Assign(team=team):
            work.assign(conn, account, code, team)
        case SetPriority(priority=priority):
            work.set_priority(conn, account, code, priority)
        case Drop(reason=reason):
            work.drop(conn, account, code, reason)
        case Restore():
            work.restore(conn, account, code)
        case Reopen():
            work.reopen(conn, account["id"], code)
        case Undo():
            work.undo(conn, account["id"], code, work.DISPATCHER_ACTIONS)
    return StaffTicket.of(work.find(conn, account | {"team": None}, code))


@router.post("/admin/tickets/{code}/close")
def close_ticket(
    code: str,
    conn: Conn,
    account: Technician,
    photo: Annotated[UploadFile | None, File()] = None,
    used_parts: Annotated[Json[UsedParts], Form(alias="usedParts")] = {},
    note: Annotated[str, Form(max_length=200)] = "",
) -> StaffTicket:
    ticket = staff_ticket(conn, account, code)
    if photo is None:
        raise HTTPException(422, "Cần ảnh sau khi sửa mới đóng được phiếu.")
    work.close(
        conn, account, ticket["code"], photos.read(photo.file), used_parts, note.strip()
    )
    return StaffTicket.of(staff_ticket(conn, account, code))


@router.get("/admin/rooms")
def list_rooms(conn: Conn, _: Dispatcher) -> list[StaffRoom]:
    return [StaffRoom(**row) for row in rooms.listing(conn)]


@router.patch("/admin/rooms/{code}")
def change_room(code: str, body: RoomChange, conn: Conn, _: Dispatcher) -> StaffRoom:
    row = rooms.set_send_photos_to_ai(conn, code, body.send_photos_to_ai)
    if row is None:
        raise HTTPException(404, "Không tìm thấy phòng này.")
    return StaffRoom(**row)


def first_day(period: stats.Period) -> date:
    return stats.first_day(period, datetime.now(stats.VIETNAM).date())


@router.get("/admin/stats")
def read_stats(conn: Conn, _: Dispatcher, period: stats.Period = "30d") -> Stats:
    since = first_day(period)
    return Stats(
        since=since,
        rooms=[room["code"] for room in rooms.listing(conn)],
        **stats.summary(stats.tickets_since(conn, since)),
    )


@router.get("/admin/export")
def export_tickets(conn: Conn, _: Dispatcher, period: stats.Period = "30d") -> Response:
    return Response(
        export.workbook(stats.tickets_since(conn, first_day(period))),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="phieu-{period}.xlsx"',
            "Cache-Control": "no-store",
        },
    )
