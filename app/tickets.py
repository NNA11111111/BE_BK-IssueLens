import re

from psycopg import Connection

from . import photos
from .catalog import Symptom

MAX_PER_HOUR = 5
IS_OPEN = "status NOT IN ('done', 'dropped')"

SELECT_TICKET = """
SELECT t.*, r.block, r.floor, r.kind AS room_kind,
  (SELECT count(*) FROM confirmations c WHERE c.ticket_code = t.code) AS confirm_count,
  EXISTS (
    SELECT FROM confirmations c WHERE c.ticket_code = t.code AND c.reporter = %(me)s
  ) AS confirmed_by_me,
  t.reporter = %(me)s AS mine
FROM tickets t JOIN rooms r ON r.code = t.room_code
"""


class TooManyTickets(Exception):
    pass


def normalize(code: str) -> str:
    return re.sub("[^A-Z0-9]", "", code.upper())


def find_room(conn: Connection, code: str) -> dict | None:
    return conn.execute(
        "SELECT * FROM rooms WHERE code = %s", [normalize(code)]
    ).fetchone()


def open_in_room(conn: Connection, room_code: str, me: str) -> list[dict]:
    return conn.execute(
        SELECT_TICKET
        + f"""
        WHERE t.room_code = %(room)s AND t.{IS_OPEN}
        ORDER BY array_position(ARRAY['urgent', 'high', 'normal', 'low'], t.priority),
          t.reported_at DESC
        """,
        {"me": me, "room": room_code},
    ).fetchall()


def find(conn: Connection, code: str, me: str) -> dict | None:
    return conn.execute(
        SELECT_TICKET + "WHERE replace(t.code, '-', '') = %(code)s",
        {"me": me, "code": normalize(code)},
    ).fetchone()


def create(
    conn: Connection,
    me: str,
    room_code: str,
    device: str,
    symptom_label: str,
    symptom: Symptom,
    note: str,
    photo: bytes | None,
) -> tuple[dict, bool]:
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", [me])
    same = {"room": room_code, "device": device, "symptom": symptom_label}
    while True:
        existing = conn.execute(
            f"""
            SELECT code FROM tickets
            WHERE room_code = %(room)s AND device = %(device)s
              AND symptom = %(symptom)s AND {IS_OPEN}
            """,
            same,
        ).fetchone()
        if existing:
            return find(conn, existing["code"], me), False

        sent = conn.execute(
            """
            SELECT count(*) AS total FROM tickets
            WHERE reporter = %s AND reported_at > now() - interval '1 hour'
            """,
            [me],
        ).fetchone()
        if sent["total"] >= MAX_PER_HOUR:
            raise TooManyTickets

        created = conn.execute(
            f"""
            WITH next AS (SELECT nextval('ticket_number')::text AS number)
            INSERT INTO tickets
              (code, room_code, device, symptom, name, priority, reporter, note)
            SELECT
              %(room)s || '-' || lpad(number, greatest(4, length(number)), '0'),
              %(room)s, %(device)s, %(symptom)s, %(name)s, %(priority)s, %(me)s, %(note)s
            FROM next
            ON CONFLICT (room_code, device, symptom) WHERE {IS_OPEN} DO NOTHING
            RETURNING code
            """,
            same
            | {
                "name": symptom.name,
                "priority": "urgent" if symptom.danger else "normal",
                "me": me,
                "note": note,
            },
        ).fetchone()
        if created:
            break

    code = created["code"]
    confirm(conn, code, me)
    if photo:
        conn.execute(
            "UPDATE tickets SET photo = %s WHERE code = %s", [photos.save(photo), code]
        )
    return find(conn, code, me), True


def confirm(conn: Connection, code: str, me: str) -> None:
    conn.execute(
        """
        INSERT INTO confirmations (ticket_code, reporter) VALUES (%s, %s)
        ON CONFLICT DO NOTHING
        """,
        [code, me],
    )


def unconfirm(conn: Connection, code: str, me: str) -> None:
    conn.execute(
        "DELETE FROM confirmations WHERE ticket_code = %s AND reporter = %s", [code, me]
    )
