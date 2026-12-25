from collections import Counter
from datetime import date, datetime, timedelta, timezone
from typing import Literal

from psycopg import Connection

VIETNAM = timezone(timedelta(hours=7))

Period = Literal["7d", "30d", "semester"]


def first_day(period: Period, today: date) -> date:
    if period == "7d":
        return today - timedelta(days=6)
    if period == "30d":
        return today - timedelta(days=29)
    if today.month >= 8:
        return date(today.year, 8, 1)
    if today.month == 1:
        return date(today.year - 1, 8, 1)
    return date(today.year, 2, 1)


def tickets_since(conn: Connection, day: date) -> list[dict]:
    return conn.execute(
        """
        SELECT * FROM tickets WHERE status <> 'dropped' AND reported_at >= %s
        ORDER BY reported_at
        """,
        [datetime(day.year, day.month, day.day, tzinfo=VIETNAM)],
    ).fetchall()


def summary(rows: list[dict]) -> dict:
    failures = Counter((row["room_code"], row["device"]) for row in rows)
    hours: dict[str, list[float]] = {}
    parts: Counter[str] = Counter()
    for row in rows:
        parts.update(row["used_parts"])
        if row["status"] == "done":
            spent = row["closed_at"] - row["reported_at"]
            hours.setdefault(row["team"], []).append(spent / timedelta(hours=1))
    return {
        "ticket_count": len(rows),
        "failures": [
            {"room_code": room, "device": device, "count": count}
            for (room, device), count in failures.most_common()
        ],
        "repair_times": [
            {"team": team, "ticket_count": len(spent), "mean_hours": sum(spent) / len(spent)}
            for team, spent in hours.items()
        ],
        "used_parts": {name: count for name, count in parts.most_common() if count},
    }
