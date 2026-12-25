import os
import sys
from pathlib import Path

import psycopg

from .photos import PHOTO_DIR

DB_DIR = Path(__file__).parent.parent / "db"


def reset(url: str) -> None:
    with psycopg.connect(url) as conn:
        conn.execute("DROP SCHEMA public CASCADE")
        conn.execute("CREATE SCHEMA public")
        for name in ("schema.sql", "seed.sql"):
            conn.execute((DB_DIR / name).read_text(encoding="utf-8"))


def count_tickets(url: str) -> int:
    with psycopg.connect(url) as conn:
        if conn.execute("SELECT to_regclass('public.tickets')").fetchone()[0] is None:
            return 0
        return conn.execute("SELECT count(*) FROM tickets").fetchone()[0]


if __name__ == "__main__":
    url = os.environ["DATABASE_URL"]
    tickets = count_tickets(url)
    if tickets and "--force" not in sys.argv:
        sys.exit(
            f"Đang có {tickets} phiếu. Thêm --force nếu chắc chắn muốn xóa hết"
            " phiếu, ảnh và tài khoản."
        )
    reset(url)
    for photo in PHOTO_DIR.glob("*.jpg"):
        photo.unlink()
    print("Đã tạo lại cơ sở dữ liệu.")
