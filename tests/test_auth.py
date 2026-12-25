import pytest

from app.accounts import LOCKED, add, set_password
from tests.conftest import PASSWORD
from tests.helpers import act, close, device, new_job, photo_with_gps


def sign_in(client, email, password=PASSWORD):
    reply = client.post("/auth/login", json={"email": email, "password": password})
    client.cookies.clear()
    return reply


def bearer(reply):
    return {"Authorization": f"Bearer {reply.json()['token']}"}


def test_login_gives_a_session_until_logout(client):
    reply = sign_in(client, " Electric@Test.vn ")
    account = {"email": "electric@test.vn", "name": "electric", "role": "technician", "team": "Điện"}
    assert reply.json()["account"] == account

    headers = bearer(reply)
    assert client.get("/auth/me", headers=headers).json() == account
    assert client.post("/auth/logout", headers=headers).status_code == 204
    assert client.get("/auth/me", headers=headers).status_code == 401


def test_web_session_is_a_cookie_that_scripts_cannot_read(client):
    login = {"email": "staff@test.vn", "password": PASSWORD}
    plain = client.post("/auth/login", json=login).headers["set-cookie"].lower()
    assert client.get("/auth/me").json()["role"] == "dispatcher"
    client.post("/auth/logout")
    assert client.get("/auth/me").status_code == 401
    secure = client.post(
        "/auth/login", json=login, headers={"X-Forwarded-Proto": "https"}
    ).headers["set-cookie"].lower()
    client.cookies.clear()

    assert "httponly" in plain and "samesite=strict" in plain
    assert "secure" not in plain and "secure" in secure


def test_expired_session_is_refused(client, db):
    headers = bearer(sign_in(client, "cooling@test.vn"))
    db.execute(
        """
        UPDATE sessions SET expires_at = now() - interval '1 minute'
        WHERE account_id = (SELECT id FROM accounts WHERE email = 'cooling@test.vn')
        """
    )
    assert client.get("/auth/me", headers=headers).status_code == 401
    db.execute("UPDATE sessions SET expires_at = now() + interval '1 day'")


def test_wrong_password_and_unknown_email_look_the_same(client):
    wrong = sign_in(client, "staff@test.vn", "sai")
    unknown = sign_in(client, "nobody@test.vn", "sai")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_guessing_is_blocked_after_ten_failures(client, db):
    db.cursor().executemany(
        "INSERT INTO login_failures (email) VALUES (%s)", [["staff@test.vn"]] * 9
    )
    assert sign_in(client, "staff@test.vn", "sai").status_code == 401
    assert sign_in(client, "staff@test.vn").status_code == 429
    db.execute("UPDATE login_failures SET failed_at = now() - interval '16 minutes'")
    assert sign_in(client, "staff@test.vn").status_code == 200


def test_new_password_ends_old_sessions(client, db):
    add(db, "Temp@test.vn", PASSWORD, "Tạm", "CNTT")
    old = bearer(sign_in(client, "temp@test.vn"))
    assert set_password(db, "temp@test.vn", LOCKED)
    assert client.get("/auth/me", headers=old).status_code == 401
    assert sign_in(client, "temp@test.vn").status_code == 401
    assert not set_password(db, "nobody@test.vn", LOCKED)


@pytest.mark.parametrize("token", [{}, {"Authorization": "Bearer sai"}])
def test_staff_api_needs_a_login(client, db, token):
    code = new_job(client, db)
    replies = [
        client.get("/auth/me", headers=token),
        client.get("/admin/tickets", headers=token),
        client.get(f"/admin/tickets/{code}", headers=token),
        act(client, token, code, "accept"),
        close(client, token, code),
    ]
    assert {r.status_code for r in replies} == {401}


def test_technician_sees_only_the_jobs_of_the_team(client, db, login):
    mine = new_job(client, db, "Điện")
    other = new_job(client, db, "Điện lạnh", kind="cooling", symptom="Kêu to",
                    photo=("a.jpg", photo_with_gps()))
    waiting = new_job(client, db, None, kind="water", symptom="Dột trần")
    db.execute("UPDATE tickets SET status = 'waiting' WHERE code = %s", [waiting])
    electric = login("electric")

    listed = client.get("/admin/tickets", headers=electric).json()
    everything = client.get("/admin/tickets", headers=login("staff")).json()

    assert [t["code"] for t in listed] == [mine]
    assert {t["code"] for t in everything} == {mine, other, waiting}
    assert client.get(f"/admin/tickets?team=Điện lạnh", headers=electric).json() == []
    assert client.get(f"/admin/tickets/{other}", headers=electric).status_code == 404
    assert act(client, electric, other, "accept").status_code == 404
    assert client.get(f"/tickets/{other}/photo", headers=electric).status_code == 404
    assert client.get(f"/tickets/{other}/photo", headers=login("cooling")).status_code == 200
    assert client.get(f"/tickets/{other}/photo", headers=login("staff")).status_code == 200


def test_dispatcher_cannot_do_the_repair(client, db, login):
    code = new_job(client, db)
    assert act(client, login("staff"), code, "accept").status_code == 403
    assert close(client, login("staff"), code).status_code == 403


def test_staff_see_the_note_but_others_do_not(client, db, login):
    code = new_job(client, db, headers=device(), note="Ổ gần cửa sổ")
    staff = client.get(f"/admin/tickets/{code}", headers=login("electric")).json()
    assert (staff["note"], staff["block"], staff["floor"]) == ("Ổ gần cửa sổ", "E", 2)
    assert "note" not in client.get(f"/tickets/{code}/status").json()
