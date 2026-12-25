import json
from collections import defaultdict
from datetime import date, datetime, timedelta
from io import BytesIO

import pytest
from openpyxl import load_workbook

from app.stats import VIETNAM, first_day

NOW = datetime.now(VIETNAM)
SAMPLE = [
    ("E201-0001", "electric", "done", "Điện", 2, 4, {"Ổ cắm 3 chấu": 1}),
    ("E201-0002", "electric", "done", "Điện", 3, 6, {"Ổ cắm 3 chấu": 2, "Bút thử điện": 0}),
    ("E201-0003", "electric", "waiting", None, 1, None, {}),
    ("E201-0004", "projector", "doing", "CNTT", 0, None, {}),
    ("F108-0005", "cooling", "done", "Điện lạnh", 20, 26, {"Ống thoát nước điều hòa": 3}),
    ("F108-0006", "cooling", "waiting", None, 25, None, {"Ống thoát nước điều hòa": 1}),
    ("F108-0007", "cooling", "done", "Điện lạnh", 45, 100, {"Ống thoát nước điều hòa": 9}),
    ("B305-0008", "light", "dropped", None, 1, None, {}),
]


@pytest.fixture
def sample(db):
    for number, (code, device, status, team, days, hours, parts) in enumerate(SAMPLE):
        reported = NOW - timedelta(days=days)
        db.execute(
            """
            INSERT INTO tickets (code, room_code, device, symptom, name, priority, priority_from,
              status, team, reporter, used_parts, reported_at, closed_at)
            VALUES (%s, %s, %s, %s, 'Lỗi mẫu', 'normal', 'default', %s, %s, 'mẫu', %s, %s, %s)
            """,
            [
                code,
                code[:4],
                device,
                f"lỗi {number}",
                status,
                team,
                json.dumps(parts),
                reported,
                reported + timedelta(hours=hours) if hours else None,
            ],
        )


def read(client, login, period):
    return client.get(f"/admin/stats?period={period}", headers=login("staff")).json()


def test_month_matches_the_hand_count(client, login, sample):
    stats = read(client, login, "30d")
    assert stats["ticketCount"] == 6
    assert stats["rooms"] == ["B305", "C204", "E104", "E201", "F108", "F207"]
    assert stats["failures"] == [
        {"roomCode": "E201", "device": "electric", "count": 3},
        {"roomCode": "F108", "device": "cooling", "count": 2},
        {"roomCode": "E201", "device": "projector", "count": 1},
    ]
    assert {t["team"]: (t["ticketCount"], t["meanHours"]) for t in stats["repairTimes"]} == {
        "Điện": (2, 5),
        "Điện lạnh": (1, 26),
    }
    assert stats["usedParts"] == {"Ống thoát nước điều hòa": 4, "Ổ cắm 3 chấu": 3}


def test_week_is_seven_days_with_today(client, login, db, sample):
    stats = read(client, login, "7d")
    assert stats["ticketCount"] == 4
    assert stats["since"] == (NOW.date() - timedelta(days=6)).isoformat()

    midnight = NOW.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=6)
    db.execute("UPDATE tickets SET reported_at = %s WHERE code = 'F108-0005'", [midnight])
    assert read(client, login, "7d")["ticketCount"] == 5
    before = midnight - timedelta(seconds=1)
    db.execute("UPDATE tickets SET reported_at = %s WHERE code = 'F108-0005'", [before])
    assert read(client, login, "7d")["ticketCount"] == 4


@pytest.mark.parametrize(
    ("today", "start"),
    [
        (date(2026, 8, 1), date(2026, 8, 1)),
        (date(2026, 12, 31), date(2026, 8, 1)),
        (date(2027, 1, 31), date(2026, 8, 1)),
        (date(2027, 2, 1), date(2027, 2, 1)),
        (date(2027, 7, 31), date(2027, 2, 1)),
    ],
)
def test_semester_start(today, start):
    assert first_day("semester", today) == start


def test_excel_gives_the_same_numbers_as_the_page(client, login, sample):
    reply = client.get("/admin/export?period=30d", headers=login("staff"))
    assert "phieu-30d.xlsx" in reply.headers["content-disposition"]
    sheet = load_workbook(BytesIO(reply.content))["PhieuThiDiem"]
    header, *rows = sheet.iter_rows(values_only=True)
    assert header == (
        "Mã phiếu", "Phòng", "Thiết bị", "Ưu tiên", "Giờ gửi", "Giờ đóng", "Vật tư", "Lỗi", "Tổ"
    )
    rows = [dict(zip(header, row)) for row in rows]
    stats = read(client, login, "30d")
    assert len(rows) == stats["ticketCount"]

    hours, parts, failures = defaultdict(list), defaultdict(int), defaultdict(int)
    for row in rows:
        failures[row["Phòng"], row["Thiết bị"]] += 1
        if row["Giờ đóng"]:
            hours[row["Tổ"]].append((row["Giờ đóng"] - row["Giờ gửi"]) / timedelta(hours=1))
        for part in filter(None, (row["Vật tư"] or "").split("; ")):
            count, name = part.split(" x ")
            parts[name] += int(count)
    assert parts == stats["usedParts"]
    assert sorted(failures.values()) == sorted(f["count"] for f in stats["failures"])
    assert {team: sum(h) / len(h) for team, h in hours.items()} == {
        t["team"]: t["meanHours"] for t in stats["repairTimes"]
    }
    first = next(row for row in rows if row["Mã phiếu"] == "E201-0001")
    assert first["Thiết bị"] == "Điện, ổ cắm"
    assert first["Giờ gửi"] == (NOW - timedelta(days=2)).replace(tzinfo=None, microsecond=0)


def test_numbers_are_for_dispatchers_only(client, login):
    for path in ("/admin/stats", "/admin/export"):
        assert client.get(path).status_code == 401
        assert client.get(path, headers=login("electric")).status_code == 403
        assert client.get(f"{path}?period=1y", headers=login("staff")).status_code == 422
