import hashlib
import os
from contextlib import asynccontextmanager
from typing import Annotated
from uuid import UUID

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Request, Response
from fastapi import UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from psycopg import Connection

from . import photos, tickets
from .catalog import DEVICES
from .db import pool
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
    if int(request.headers.get("content-length", 0)) > MAX_REQUEST_BYTES:
        return JSONResponse({"detail": PHOTO_TOO_BIG}, 413)
    return await call_next(request)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[os.environ.get("WEB_ORIGIN", "http://localhost:3000")],
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["X-Device-Id"],
)


@app.exception_handler(RequestValidationError)
async def bad_request(_: Request, __: RequestValidationError):
    return JSONResponse({"detail": "Dữ liệu gửi lên thiếu hoặc chưa đúng."}, 422)


def connection():
    with pool.connection() as conn:
        yield conn


def hash_device(device_id: UUID) -> str:
    return hashlib.sha256(device_id.bytes).hexdigest()


def known_device(x_device_id: Annotated[UUID, Header()]) -> str:
    return hash_device(x_device_id)


def any_device(x_device_id: Annotated[UUID | None, Header()] = None) -> str:
    return hash_device(x_device_id) if x_device_id else ""


Conn = Annotated[Connection, Depends(connection, scope="function")]
KnownDevice = Annotated[str, Depends(known_device)]
AnyDevice = Annotated[str, Depends(any_device)]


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


def get_open_ticket(conn: Connection, code: str, me: str) -> dict:
    ticket = get_ticket(conn, code, me)
    if ticket["status"] == "done":
        raise HTTPException(409, "Phiếu này đã sửa xong.")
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
    image = None
    if photo:
        data = photo.file.read(photos.MAX_BYTES + 1)
        if len(data) > photos.MAX_BYTES:
            raise HTTPException(413, PHOTO_TOO_BIG)
        try:
            image = photos.clean(data)
        except photos.BadPhoto:
            raise HTTPException(415, "Chỉ nhận ảnh JPEG, PNG hoặc WebP.")
    try:
        row, created = tickets.create(
            conn, me, room["code"], device, symptom, known, note.strip(), image
        )
    except tickets.TooManyTickets:
        raise HTTPException(
            429, "Mỗi máy chỉ gửi được 5 phiếu trong một giờ. Bạn thử lại sau nhé."
        )
    if not created:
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


@app.get("/tickets/{code}/photo", response_class=FileResponse)
def read_photo(code: str, conn: Conn, me: KnownDevice) -> FileResponse:
    ticket = get_ticket(conn, code, me)
    if not ticket["mine"] or ticket["photo"] is None:
        raise HTTPException(404, "Không tìm thấy ảnh.")
    return FileResponse(photos.PHOTO_DIR / ticket["photo"], media_type="image/jpeg")
