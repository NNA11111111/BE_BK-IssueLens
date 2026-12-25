import hashlib
from typing import Annotated
from uuid import UUID

from fastapi import Cookie, Depends, Header, HTTPException
from psycopg import Connection

from . import auth
from .db import pool


def connection():
    with pool.connection() as conn:
        yield conn


Conn = Annotated[Connection, Depends(connection, scope="function")]


def hash_device(device_id: UUID) -> str:
    return hashlib.sha256(device_id.bytes).hexdigest()


def known_device(x_device_id: Annotated[UUID, Header()]) -> str:
    return hash_device(x_device_id)


def any_device(x_device_id: Annotated[UUID | None, Header()] = None) -> str:
    return hash_device(x_device_id) if x_device_id else ""


KnownDevice = Annotated[str, Depends(known_device)]
AnyDevice = Annotated[str, Depends(any_device)]


def session_token(
    authorization: Annotated[str, Header()] = "",
    session: Annotated[str, Cookie()] = "",
) -> str:
    return authorization.removeprefix("Bearer ") or session


Token = Annotated[str, Depends(session_token)]


def any_account(conn: Conn, token: Token) -> dict | None:
    return auth.account_of(conn, token) if token else None


AnyAccount = Annotated[dict | None, Depends(any_account)]


def signed_in(account: AnyAccount) -> dict:
    if account is None:
        raise HTTPException(401, "Bạn cần đăng nhập.")
    return account


Account = Annotated[dict, Depends(signed_in)]


def technician(account: Account) -> dict:
    if account["role"] != "technician":
        raise HTTPException(403, "Việc này dành cho kỹ thuật viên.")
    return account


Technician = Annotated[dict, Depends(technician)]


def dispatcher(account: Account) -> dict:
    if account["role"] != "dispatcher":
        raise HTTPException(403, "Việc này dành cho cán bộ điều phối.")
    return account


Dispatcher = Annotated[dict, Depends(dispatcher)]
