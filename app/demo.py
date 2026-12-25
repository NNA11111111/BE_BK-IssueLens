import json
import os
import secrets
import sys
from datetime import datetime, timedelta, timezone

import psycopg
from psycopg.rows import dict_row

from .accounts import add
from .catalog import DEVICES
from .reset import count_tickets
from .tickets import save_reading

ACCOUNTS = [
    ("canbo@demo.bk-issuelens.vn", "Cán bộ mẫu", None),
    ("dien@demo.bk-issuelens.vn", "Kỹ thuật viên Điện mẫu", "Điện"),
    ("dienlanh@demo.bk-issuelens.vn", "Kỹ thuật viên Điện lạnh mẫu", "Điện lạnh"),
    ("cntt@demo.bk-issuelens.vn", "Kỹ thuật viên CNTT mẫu", "CNTT"),
    ("noithat@demo.bk-issuelens.vn", "Kỹ thuật viên Nội thất mẫu", "Nội thất"),
]
REPAIRS = {
    "electric": ("Điện", 5, "Ổ cắm 3 chấu"),
    "light": ("Điện", 5, "Bóng tuýp 1,2 m"),
    "cooling": ("Điện lạnh", 26, "Ống thoát nước điều hòa"),
    "projector": ("CNTT", 8, "Cáp HDMI"),
    "furniture": ("Nội thất", 58, "Ốc vít, bản lề"),
}
FIXED = {
    "E201": {"electric": 3, "cooling": 1, "projector": 2},
    "F108": {"cooling": 4, "light": 1},
    "F207": {"cooling": 3, "projector": 1, "furniture": 1},
    "B305": {"electric": 1, "light": 3, "furniture": 1},
    "C204": {"cooling": 1, "projector": 1, "furniture": 2},
    "E104": {"electric": 1, "light": 1},
}
OPEN = [
    ("E201", "electric", "Cháy sém, tóe lửa", 1, 0, None, {
        "summary": "Ổ cắm tường có vết cháy sém ở mặt nhựa và nứt vỏ bảo vệ.",
        "hazard": "fire",
        "priority": "low",
        "bring": ["Ổ cắm âm tường 3 chấu", "Băng keo cách điện", "Bút thử điện"],
    }),
    ("F108", "cooling", "Chảy nước", 2, 8, None, {
        "summary": "Nước chảy từ mép trái dàn lạnh, đọng thành vũng trên sàn.",
        "hazard": "none",
        "priority": "high",
        "bring": ["Dụng cụ thông ống thoát nước", "Thang chữ A", "Khăn, xô hứng"],
    }),
    ("C204", "furniture", "Gãy, lỏng", 30, 0, None, None),
    ("E201", "cooling", "Không lạnh", 5, 5, "Điện lạnh", None),
    ("B305", "light", "Nhấp nháy", 26, 2, "Điện", None),
]


def insert(conn: psycopg.Connection, room: str, device: str, symptom: str, **fields) -> str:
    fault = DEVICES[device][symptom]
    row = {
        "room_code": room,
        "device": device,
        "symptom": symptom,
        "name": fault.name,
        "priority": "urgent" if fault.danger else "normal",
        "priority_from": "rule" if fault.danger else "default",
        "reporter": secrets.token_hex(16),
        "note": "Phiếu mẫu.",
    } | fields
    columns = ", ".join(row)
    values = ", ".join(f"%({name})s" for name in row)
    code = conn.execute(
        f"""
        INSERT INTO tickets (code, {columns})
        VALUES (%(room_code)s || '-' || lpad(nextval('ticket_number')::text, 4, '0'), {values})
        RETURNING code
        """,
        row,
    ).fetchone()["code"]
    confirm(conn, code, row["reporter"])
    return code


def confirm(conn: psycopg.Connection, code: str, reporter: str) -> None:
    conn.execute(
        "INSERT INTO confirmations (ticket_code, reporter) VALUES (%s, %s)", [code, reporter]
    )


def fixed_tickets(conn: psycopg.Connection, now: datetime) -> None:
    number = 0
    for room, devices in FIXED.items():
        for device, count in devices.items():
            team, hours, part = REPAIRS[device]
            symptoms = [s for s, fault in DEVICES[device].items() if not fault.danger]
            for turn in range(count):
                reported = now - timedelta(days=4 + number * 7 % 25, hours=number % 6)
                number += 1
                insert(
                    conn,
                    room,
                    device,
                    symptoms[turn % len(symptoms)],
                    status="done",
                    team=team,
                    used_parts=json.dumps({part: 1} if turn % 2 == 0 else {}),
                    reported_at=reported,
                    assigned_at=reported + timedelta(minutes=20),
                    started_at=reported + timedelta(hours=1),
                    closed_at=reported + timedelta(hours=hours + number % 3 - 1),
                )


def open_tickets(conn: psycopg.Connection, now: datetime) -> None:
    for room, device, symptom, hours, confirms, team, reading in OPEN:
        reported = now - timedelta(hours=hours)
        assigned = {"status": "assigned", "team": team, "assigned_at": reported} if team else {}
        code = insert(conn, room, device, symptom, reported_at=reported, **assigned)
        if reading:
            save_reading(conn, code, reading)
        for _ in range(confirms):
            confirm(conn, code, secrets.token_hex(16))


def fill(conn: psycopg.Connection) -> dict[str, str]:
    now = datetime.now(timezone.utc)
    fixed_tickets(conn, now)
    open_tickets(conn, now)
    passwords = {}
    for email, name, team in ACCOUNTS:
        passwords[email] = secrets.token_urlsafe(9)
        add(conn, email, passwords[email], name, team)
    return passwords


if __name__ == "__main__":
    url = os.environ["DATABASE_URL"]
    if count_tickets(url):
        sys.exit("Đã có phiếu nên không thêm dữ liệu mẫu. Chạy python -m app.reset trước.")
    with psycopg.connect(url, row_factory=dict_row) as conn:
        accounts = fill(conn)
    print("Mật khẩu chỉ hiện một lần, hãy lưu lại:")
    for email, password in accounts.items():
        print(f"{email}  {password}")
