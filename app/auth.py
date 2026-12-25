import hashlib
import hmac
import secrets

from psycopg import Connection

SESSION_DAYS = 30
MAX_FAILURES = 10


class TooManyFailures(Exception):
    pass


def _scrypt(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=5)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"{salt.hex()}${_scrypt(password, salt).hex()}"


UNKNOWN = hash_password(secrets.token_hex())


def matches(password: str, password_hash: str) -> bool:
    salt, _, expected = password_hash.partition("$")
    return hmac.compare_digest(_scrypt(password, bytes.fromhex(salt)).hex(), expected)


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def login(conn: Connection, email: str, password: str) -> tuple[str, dict] | None:
    email = email.strip().lower()
    failures = conn.execute(
        """
        SELECT count(*) AS total FROM login_failures
        WHERE email = %s AND failed_at > now() - interval '15 minutes'
        """,
        [email],
    ).fetchone()
    if failures["total"] >= MAX_FAILURES:
        raise TooManyFailures

    account = conn.execute("SELECT * FROM accounts WHERE email = %s", [email]).fetchone()
    known = matches(password, account["password_hash"] if account else UNKNOWN)
    if not account or not known:
        conn.execute("INSERT INTO login_failures (email) VALUES (%s)", [email])
        return None

    token = secrets.token_urlsafe(32)
    conn.execute("DELETE FROM login_failures WHERE email = %s", [email])
    conn.execute("DELETE FROM sessions WHERE expires_at < now()")
    conn.execute(
        """
        INSERT INTO sessions (token_hash, account_id, expires_at)
        VALUES (%s, %s, now() + make_interval(days => %s))
        """,
        [_hash_token(token), account["id"], SESSION_DAYS],
    )
    return token, account


def account_of(conn: Connection, token: str) -> dict | None:
    return conn.execute(
        """
        SELECT a.* FROM sessions s JOIN accounts a ON a.id = s.account_id
        WHERE s.token_hash = %s AND s.expires_at > now()
        """,
        [_hash_token(token)],
    ).fetchone()


def logout(conn: Connection, token: str) -> None:
    conn.execute("DELETE FROM sessions WHERE token_hash = %s", [_hash_token(token)])
