import argparse
import os
import sys
from getpass import getpass
from typing import get_args

import psycopg

from .auth import hash_password
from .models import Team

MIN_PASSWORD = 10
LOCKED = "$"


def add(
    conn: psycopg.Connection,
    email: str,
    password: str,
    name: str,
    team: str | None = None,
) -> None:
    conn.execute(
        """
        INSERT INTO accounts (email, password_hash, name, role, team)
        VALUES (%s, %s, %s, %s, %s)
        """,
        [
            email.strip().lower(),
            hash_password(password),
            name,
            "technician" if team else "dispatcher",
            team,
        ],
    )


def set_password(conn: psycopg.Connection, email: str, password_hash: str) -> bool:
    account = conn.execute(
        "UPDATE accounts SET password_hash = %s WHERE email = %s RETURNING id",
        [password_hash, email.strip().lower()],
    ).fetchone()
    if account is None:
        return False
    conn.execute("DELETE FROM sessions WHERE account_id = %s", [account[0]])
    return True


def ask_password() -> str:
    password = getpass("Mật khẩu mới: ")
    if len(password) < MIN_PASSWORD:
        sys.exit(f"Mật khẩu cần ít nhất {MIN_PASSWORD} ký tự.")
    if password != getpass("Nhập lại: "):
        sys.exit("Hai lần nhập không giống nhau.")
    return password


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.accounts")
    commands = parser.add_subparsers(dest="command", required=True)
    new = commands.add_parser("add", help="tạo tài khoản")
    new.add_argument("email")
    new.add_argument("name")
    new.add_argument("--team", choices=get_args(Team), help="bỏ trống nếu là cán bộ điều phối")
    commands.add_parser("password", help="đổi mật khẩu").add_argument("email")
    commands.add_parser("lock", help="khóa tài khoản").add_argument("email")
    args = parser.parse_args()

    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        if args.command == "add":
            try:
                add(conn, args.email, ask_password(), args.name, args.team)
            except psycopg.errors.UniqueViolation:
                sys.exit("Email này đã có tài khoản.")
        else:
            value = LOCKED if args.command == "lock" else hash_password(ask_password())
            if not set_password(conn, args.email, value):
                sys.exit("Không có tài khoản này.")
    print("Xong.")


if __name__ == "__main__":
    main()
