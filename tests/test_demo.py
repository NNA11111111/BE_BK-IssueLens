import psycopg
import pytest
from psycopg.rows import dict_row

from app import demo
from tests.conftest import TEST_URL


@pytest.fixture
def accounts(client):
    with psycopg.connect(TEST_URL, row_factory=dict_row) as conn:
        passwords = demo.fill(conn)
    yield passwords
    with psycopg.connect(TEST_URL) as conn:
        conn.execute("DELETE FROM accounts WHERE email = ANY(%s)", [list(passwords)])


def test_judges_can_sign_in_and_see_a_full_system(client, accounts):
    def sign_in(email):
        reply = client.post("/auth/login", json={"email": email, "password": accounts[email]})
        client.cookies.clear()
        assert reply.status_code == 200
        return {"Authorization": f"Bearer {reply.json()['token']}"}

    staff = sign_in("canbo@demo.bk-issuelens.vn")
    waiting = client.get("/admin/tickets?status=waiting", headers=staff).json()
    assert [t["roomCode"] for t in waiting] == ["E201", "F108", "C204"]
    assert (waiting[0]["priority"], waiting[0]["ai"]["priority"]) == ("urgent", "low")
    assert waiting[1]["confirmCount"] == 9

    stats = client.get("/admin/stats?period=30d", headers=staff).json()
    assert stats["ticketCount"] == sum(sum(d.values()) for d in demo.FIXED.values()) + 5 == 32
    assert {f["roomCode"] for f in stats["failures"] if f["count"] >= 3} == {
        "B305", "C204", "E201", "F108", "F207"
    }
    assert len(stats["repairTimes"]) == 4

    for email in list(accounts)[1:3]:
        jobs = client.get("/admin/tickets?status=assigned", headers=sign_in(email)).json()
        assert len(jobs) == 1


def test_every_demo_password_is_new(client, accounts):
    assert len(set(accounts.values())) == len(accounts)
    assert all(len(password) >= 10 for password in accounts.values())
