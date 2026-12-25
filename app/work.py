from collections import Counter
from collections.abc import Callable

from psycopg import Connection, sql
from psycopg.types.json import Jsonb

from . import photos, tickets

LIVE = ("assigned", "doing", "paused")
DISPATCHER_ACTIONS = ("assign", "setPriority", "drop", "restore", "reopen")


class WrongStatus(Exception):
    pass


def scope(account: dict) -> dict:
    return {"me": "", "my_team": account["team"]}


def listing(
    conn: Connection,
    account: dict,
    statuses: list[str] | None,
    team: str | None,
    priority: str | None,
) -> list[dict]:
    return conn.execute(
        tickets.SELECT_TICKET
        + """
        WHERE (%(my_team)s::text IS NULL OR t.team = %(my_team)s)
          AND (%(statuses)s::text[] IS NULL OR t.status = ANY(%(statuses)s))
          AND (%(team)s::text IS NULL OR t.team = %(team)s)
          AND (%(priority)s::text IS NULL OR t.priority = %(priority)s)
          AND CASE t.status
            WHEN 'done' THEN t.closed_at > now() - interval '30 days'
            WHEN 'dropped' THEN t.dropped_at > now() - interval '30 days'
            ELSE true
          END
        ORDER BY CASE t.status
            WHEN 'done' THEN t.closed_at
            WHEN 'dropped' THEN t.dropped_at
          END DESC NULLS FIRST,
          t.reopened DESC,
          array_position(ARRAY['urgent', 'high', 'normal', 'low'], t.priority),
          t.reported_at
        """,
        scope(account) | {"statuses": statuses, "team": team, "priority": priority},
    ).fetchall()


def find(conn: Connection, account: dict, code: str) -> dict | None:
    return conn.execute(
        tickets.SELECT_TICKET
        + """
        WHERE replace(t.code, '-', '') = %(code)s
          AND (%(my_team)s::text IS NULL OR t.team = %(my_team)s)
        """,
        scope(account) | {"code": tickets.normalize(code)},
    ).fetchone()


def change(
    conn: Connection,
    code: str,
    account_id: int | None,
    action: str,
    allowed: tuple[str, ...],
    changes: dict | Callable[[dict], dict],
    detail: dict | None = None,
) -> None:
    ticket = conn.execute(
        "SELECT * FROM tickets WHERE code = %s FOR UPDATE", [code]
    ).fetchone()
    if ticket["status"] not in allowed:
        raise WrongStatus
    if callable(changes):
        changes = changes(ticket)
    before = {
        column: value.isoformat() if hasattr(value, "isoformat") else value
        for column, value in ticket.items()
        if column in changes
    }
    write(conn, code, changes)
    conn.execute(
        """
        INSERT INTO ticket_events (ticket_code, account_id, action, detail, before)
        VALUES (%s, %s, %s, %s, %s)
        """,
        [code, account_id, action, Jsonb(detail or {}), Jsonb(before)],
    )


def write(conn: Connection, code: str, changes: dict) -> None:
    columns = sql.SQL(", ").join(
        sql.SQL("{} = {}").format(
            sql.Identifier(column),
            sql.SQL("now()") if value is NOW else sql.Placeholder(column),
        )
        for column, value in changes.items()
    )
    values = {
        column: Jsonb(value) if isinstance(value, dict) else value
        for column, value in changes.items()
        if value is not NOW
    }
    conn.execute(
        sql.SQL("UPDATE tickets SET {} WHERE code = {}").format(
            columns, sql.Placeholder("_code")
        ),
        values | {"_code": code},
    )


NOW = object()
UNASSIGNED = {
    "status": "waiting",
    "team": None,
    "assigned_at": None,
    "started_at": None,
    "pause_reason": None,
}


def accept(conn: Connection, account: dict, code: str) -> None:
    def changes(ticket: dict) -> dict:
        started = {} if ticket["started_at"] else {"started_at": NOW}
        return {"status": "doing", "pause_reason": None} | started

    change(conn, code, account["id"], "accept", ("assigned", "paused"), changes)


def pause(conn: Connection, account: dict, code: str, reason: str) -> None:
    change(
        conn,
        code,
        account["id"],
        "pause",
        ("doing",),
        {"status": "paused", "pause_reason": reason},
        {"reason": reason},
    )


def give_back(conn: Connection, account: dict, code: str) -> None:
    detail = {"team": account["team"]}
    change(conn, code, account["id"], "giveBack", LIVE, UNASSIGNED, detail)


def close(
    conn: Connection,
    account: dict,
    code: str,
    photo: bytes,
    used_parts: dict[str, int],
    note: str,
) -> None:
    def changes(ticket: dict) -> dict:
        return {
            "status": "done",
            "closed_at": NOW,
            "after_photo": photos.save(photo),
            "used_parts": dict(Counter(ticket["used_parts"]) + Counter(used_parts)),
            "close_note": note,
            "reopened": False,
        }

    detail = {"usedParts": used_parts, "note": note}
    change(conn, code, account["id"], "close", ("doing",), changes, detail)


def assign(conn: Connection, account: dict, code: str, team: str) -> None:
    def changes(ticket: dict) -> dict:
        if ticket["team"] == team:
            raise WrongStatus
        return UNASSIGNED | {"status": "assigned", "team": team, "assigned_at": NOW}

    allowed = ("waiting", *LIVE)
    change(conn, code, account["id"], "assign", allowed, changes, {"team": team})


def set_priority(conn: Connection, account: dict, code: str, priority: str) -> None:
    changes = {"priority": priority, "priority_from": "staff"}
    detail = {"priority": priority}
    allowed = ("waiting", *LIVE)
    change(conn, code, account["id"], "setPriority", allowed, changes, detail)


def drop(conn: Connection, account: dict, code: str, reason: str) -> None:
    changes = {"status": "dropped", "drop_reason": reason, "dropped_at": NOW}
    detail = {"reason": reason}
    change(conn, code, account["id"], "drop", ("waiting",), changes, detail)


def restore(conn: Connection, account: dict, code: str) -> None:
    changes = {"status": "waiting", "drop_reason": None, "dropped_at": None}
    change(conn, code, account["id"], "restore", ("dropped",), changes)


def reopen(conn: Connection, account_id: int | None, code: str) -> None:
    changes = UNASSIGNED | {"reopened": True}
    change(conn, code, account_id, "reopen", ("done",), changes)


def undo(conn: Connection, account_id: int | None, code: str, actions: tuple[str, ...]) -> None:
    conn.execute("SELECT FROM tickets WHERE code = %s FOR UPDATE", [code])
    last = conn.execute(
        """
        SELECT * FROM ticket_events WHERE ticket_code = %s ORDER BY id DESC LIMIT 1
        """,
        [code],
    ).fetchone()
    if (
        last is None
        or last["account_id"] != account_id
        or last["action"] not in actions
    ):
        raise WrongStatus
    write(conn, code, last["before"])
    ticket = conn.execute("SELECT ai FROM tickets WHERE code = %s", [code]).fetchone()
    if ticket["ai"]:
        tickets.save_reading(conn, code, ticket["ai"])
    conn.execute(
        """
        INSERT INTO ticket_events (ticket_code, account_id, action, detail)
        VALUES (%s, %s, 'undo', %s)
        """,
        [code, account_id, Jsonb({"action": last["action"]})],
    )
