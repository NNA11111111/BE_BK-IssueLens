from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, Request
from fastapi import Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from psycopg import Connection
from psycopg.errors import UniqueViolation

from . import ai, photos, staff, tickets, work
from .catalog import DEVICES
from .db import pool
from .deps import AnyAccount, AnyDevice, Conn, KnownDevice
from .models import Room, SentTicket, Ticket

MAX_REQUEST_BYTES = photos.MAX_BYTES + 100_000
PHOTO_TOO_BIG = "Ảnh quá lớn, tối đa 2 MB."


@asynccontextmanager
async def lifespan(_: FastAPI):
    pool.open(wait=True)
    yield
    pool.close()


app = FastAPI(title="BK-IssueLens API", lifespan=lifespan)


@app.middleware("http")
async def limit_request_size(request: Request, call_next):
    if "transfer-encoding" in request.headers:
        return JSONResponse({"detail": "Thiếu độ dài của dữ liệu gửi lên."}, 411)
    if int(request.headers.get("content-length", 0)) > MAX_REQUEST_BYTES:
        return JSONResponse({"detail": PHOTO_TOO_BIG}, 413)
    return await call_next(request)


@app.exception_handler(RequestValidationError)
async def bad_request(_: Request, __: RequestValidationError):
    return JSONResponse({"detail": "Dữ liệu gửi lên thiếu hoặc chưa đúng."}, 422)


@app.exception_handler(photos.TooBig)
async def photo_too_big(_: Request, __: photos.TooBig):
    return JSONResponse({"detail": PHOTO_TOO_BIG}, 413)


@app.exception_handler(photos.BadPhoto)
async def bad_photo(_: Request, __: photos.BadPhoto):
    return JSONResponse({"detail": "Chỉ nhận ảnh JPEG, PNG hoặc WebP."}, 415)


@app.exception_handler(work.WrongStatus)
async def wrong_status(_: Request, __: work.WrongStatus):
    return JSONResponse(
        {"detail": "Phiếu vừa đổi trạng thái. Hãy tải lại rồi thử lại."}, 409
    )


@app.exception_handler(UniqueViolation)
async def already_open(_: Request, __: UniqueViolation):
    return JSONResponse({"detail": "Lỗi này đang có một phiếu khác chưa xong."}, 409)


app.include_router(staff.router)


def get_room(conn: Connection, code: str) -> dict:
    room = tickets.find_room(conn, code)
    if room is None:
        raise HTTPException(404, "Không tìm thấy phòng này.")
    return room


def get_ticket(conn: Connection, code: str, me: str) -> dict:
    ticket = tickets.find(conn, code, me)
    if ticket is None:
        raise HTTPException(404, "Không tìm thấy phiếu này.")
    return ticket


def get_my_ticket(conn: Connection, code: str, me: str) -> dict:
    ticket = get_ticket(conn, code, me)
    if not ticket["mine"]:
        raise HTTPException(403, "Chỉ máy đã gửi phiếu mới mở lại được.")
    return ticket


def get_open_ticket(conn: Connection, code: str, me: str) -> dict:
    ticket = get_ticket(conn, code, me)
    if ticket["status"] == "done":
        raise HTTPException(409, "Phiếu này đã sửa xong.")
    if ticket["status"] == "dropped":
        raise HTTPException(409, "Phiếu này đã bị bỏ.")
    return ticket


@app.get("/rooms/{code}")
def read_room(code: str, conn: Conn, me: AnyDevice) -> Room:
    room = get_room(conn, code)
    rows = tickets.open_in_room(conn, room["code"], me)
    return Room(**room, tickets=[Ticket.of(row) for row in rows])


@app.post("/tickets", status_code=201)
def send_ticket(
    conn: Conn,
    me: KnownDevice,
    response: Response,
    background: BackgroundTasks,
    room_code: Annotated[str, Form(alias="roomCode")],
    device: Annotated[str, Form()],
    symptom: Annotated[str, Form()],
    note: Annotated[str, Form(max_length=120)] = "",
    photo: Annotated[UploadFile | None, File()] = None,
) -> SentTicket:
    room = get_room(conn, room_code)
    known = DEVICES.get(device, {}).get(symptom)
    if known is None:
        raise HTTPException(422, "Thiết bị hoặc triệu chứng không có trong danh sách.")
    image = photos.read(photo.file) if photo else None
    try:
        row, created = tickets.create(
            conn, me, room["code"], device, symptom, known, note.strip(), image
        )
    except tickets.TooManyTickets:
        raise HTTPException(
            429, "Mỗi máy chỉ gửi được 5 phiếu trong một giờ. Bạn thử lại sau nhé."
        )
    if created:
        background.add_task(ai.suggest, row["code"])
    else:
        response.status_code = 200
    return SentTicket(duplicate=not created, ticket=Ticket.of(row))


@app.post("/tickets/{code}/confirm")
def confirm(code: str, conn: Conn, me: KnownDevice) -> Ticket:
    ticket = get_open_ticket(conn, code, me)
    tickets.confirm(conn, ticket["code"], me)
    return Ticket.of(get_ticket(conn, code, me))


@app.delete("/tickets/{code}/confirm")
def unconfirm(code: str, conn: Conn, me: KnownDevice) -> Ticket:
    ticket = get_open_ticket(conn, code, me)
    if ticket["mine"]:
        raise HTTPException(409, "Đây là phiếu bạn đã gửi.")
    tickets.unconfirm(conn, ticket["code"], me)
    return Ticket.of(get_ticket(conn, code, me))


@app.get("/tickets/{code}/status")
def read_status(code: str, conn: Conn, me: AnyDevice) -> Ticket:
    return Ticket.of(get_ticket(conn, code, me))


@app.post("/tickets/{code}/reopen")
def reopen(code: str, conn: Conn, me: KnownDevice) -> Ticket:
    ticket = get_my_ticket(conn, code, me)
    work.reopen(conn, None, ticket["code"])
    return Ticket.of(get_ticket(conn, code, me))


@app.delete("/tickets/{code}/reopen")
def undo_reopen(code: str, conn: Conn, me: KnownDevice) -> Ticket:
    ticket = get_my_ticket(conn, code, me)
    work.undo(conn, None, ticket["code"], ("reopen",))
    return Ticket.of(get_ticket(conn, code, me))


def send_photo(
    conn: Connection, code: str, me: str, account: dict | None, column: str
) -> FileResponse:
    ticket = get_ticket(conn, code, me)
    allowed = ticket["mine"] or (account and work.find(conn, account, code))
    if not allowed or ticket[column] is None:
        raise HTTPException(404, "Không tìm thấy ảnh.")
    return FileResponse(
        photos.PHOTO_DIR / ticket[column],
        media_type="image/jpeg",
        headers={"Cache-Control": "no-store"},
    )


@app.get("/tickets/{code}/photo", response_class=FileResponse)
def read_photo(
    code: str, conn: Conn, me: AnyDevice, account: AnyAccount
) -> FileResponse:
    return send_photo(conn, code, me, account, "photo")


@app.get("/tickets/{code}/after-photo", response_class=FileResponse)
def read_after_photo(
    code: str, conn: Conn, me: AnyDevice, account: AnyAccount
) -> FileResponse:
    return send_photo(conn, code, me, account, "after_photo")
