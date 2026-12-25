from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, Response
from fastapi import UploadFile
from fastapi.responses import JSONResponse
from pydantic import Json

from . import auth, photos, work
from .deps import Account, Conn, Technician, Token
from .models import Change, LoginRequest, Priority, SignedIn, StaffTicket, Status
from .models import Team, UsedParts, Who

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
    code: str, body: Change, conn: Conn, account: Technician
) -> StaffTicket:
    code = staff_ticket(conn, account, code)["code"]
    match body.action:
        case "accept":
            work.accept(conn, account, code)
        case "pause":
            if not body.reason:
                raise HTTPException(422, "Hãy chọn lý do tạm dừng.")
            work.pause(conn, account, code, body.reason)
        case "giveBack":
            work.give_back(conn, account, code)
            return StaffTicket.of(work.find(conn, account | {"team": None}, code))
    return StaffTicket.of(staff_ticket(conn, account, code))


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
