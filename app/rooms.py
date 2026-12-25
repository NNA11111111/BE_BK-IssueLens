from psycopg import Connection

from .tickets import IS_OPEN, normalize

SELECT_ROOM = f"""
SELECT r.*,
  (SELECT count(*) FROM tickets t WHERE t.room_code = r.code AND t.{IS_OPEN}) AS open_tickets
FROM rooms r
"""


def listing(conn: Connection) -> list[dict]:
    return conn.execute(SELECT_ROOM + "ORDER BY r.code").fetchall()


def set_send_photos_to_ai(conn: Connection, code: str, allowed: bool) -> dict | None:
    code = normalize(code)
    conn.execute("UPDATE rooms SET send_photos_to_ai = %s WHERE code = %s", [allowed, code])
    return conn.execute(SELECT_ROOM + "WHERE r.code = %s", [code]).fetchone()
