import json

import pytest

from tests.helpers import act, assign, close, device, new_job, send


def status(client, code, headers=None):
    return client.get(f"/tickets/{code}/status", headers=headers).json()


def events(db, code):
    return db.execute(
        """
        SELECT e.action, a.name FROM ticket_events e
        LEFT JOIN accounts a ON a.id = e.account_id
        WHERE e.ticket_code = %s ORDER BY e.id
        """,
        [code],
    ).fetchall()


def test_full_repair_is_recorded(client, db, login):
    me, tech = device(), login("electric")
    code = new_job(client, db, headers=me)

    started = act(client, tech, code, "accept").json()
    paused = act(client, tech, code, "pause", reason="thiếu vật tư").json()
    resumed = act(client, login("electric2"), code, "accept").json()
    parts = json.dumps({"Bóng tuýp 1,2 m": 2, "Chấn lưu": 0})
    done = close(client, tech, code, usedParts=parts, note=" xong ").json()

    assert (started["status"], paused["status"]) == ("doing", "paused")
    assert paused["pauseReason"] == "thiếu vật tư"
    assert resumed["pauseReason"] is None
    assert resumed["startedAt"] == started["startedAt"]
    assert (done["status"], done["closeNote"]) == ("done", "xong")
    assert done["usedParts"] == {"Bóng tuýp 1,2 m": 2}
    assert done["closedAt"] and done["hasAfterPhoto"]
    assert events(db, code) == [
        ("accept", "electric"),
        ("pause", "electric"),
        ("accept", "electric2"),
        ("close", "electric"),
    ]
    assert status(client, code, me)["hasAfterPhoto"] is True
    assert status(client, code)["hasAfterPhoto"] is False


def test_steps_cannot_be_skipped(client, db, login):
    tech = login("electric")
    code = new_job(client, db)
    assert close(client, tech, code).status_code == 409
    assert act(client, tech, code, "pause", reason="x").status_code == 409

    act(client, tech, code, "accept")
    assert act(client, login("electric2"), code, "accept").status_code == 409
    assert act(client, tech, code, "pause").status_code == 422
    act(client, tech, code, "pause", reason="thiếu vật tư")
    assert close(client, tech, code).status_code == 409

    act(client, tech, code, "accept")
    close(client, tech, code)
    for action in ("accept", "pause", "giveBack"):
        assert act(client, tech, code, action, reason="x").status_code == 409
    assert close(client, tech, code).status_code == 409


def test_closing_needs_an_after_photo_and_sane_parts(client, db, login, tmp_path):
    tech = login("electric")
    code = new_job(client, db)
    act(client, tech, code, "accept")

    assert close(client, tech, code, photo=False).status_code == 422
    for parts in ('{"a": -1}', '{"a": 100}', '{"": 1}', "[1]", "sai"):
        assert close(client, tech, code, usedParts=parts).status_code == 422
    assert close(client, tech, code, note="x" * 201).status_code == 422
    assert status(client, code)["status"] == "doing"
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("path", ["photo", "after-photo"])
def test_after_photo_is_for_the_reporter_and_the_team(client, db, login, path):
    me = device()
    code = new_job(client, db, headers=me)
    act(client, login("electric"), code, "accept")
    close(client, login("electric"), code)
    allowed = 200 if path == "after-photo" else 404

    url = f"/tickets/{code}/{path}"
    assert client.get(url, headers=me).status_code == allowed
    assert client.get(url, headers=login("electric2")).status_code == allowed
    for stranger in (device(), {}, login("cooling")):
        assert client.get(url, headers=stranger).status_code == 404


def test_given_back_job_returns_to_the_queue(client, db, login):
    tech = login("electric")
    code = new_job(client, db)
    act(client, tech, code, "accept")
    returned = act(client, tech, code, "giveBack").json()
    assert (returned["status"], returned["team"], returned["startedAt"]) == ("waiting", None, None)
    assert client.get("/admin/tickets", headers=tech).json() == []


def test_only_the_reporter_reopens_and_can_undo(client, db, login):
    me, tech = device(), login("electric")
    code = new_job(client, db, headers=me)
    assert client.post(f"/tickets/{code}/reopen", headers=me).status_code == 409
    act(client, tech, code, "accept")
    before = close(client, tech, code, usedParts='{"Ổ cắm": 1}').json()

    assert client.post(f"/tickets/{code}/reopen", headers=device()).status_code == 403
    reopened = client.post(f"/tickets/{code}/reopen", headers=me).json()
    assert (reopened["status"], reopened["reopened"], reopened["team"]) == ("waiting", True, None)

    undone = client.delete(f"/tickets/{code}/reopen", headers=me).json()
    assert (undone["status"], undone["reopened"], undone["team"]) == ("done", False, "Điện")
    assert undone["closedAt"] == before["closedAt"]
    assert client.delete(f"/tickets/{code}/reopen", headers=me).status_code == 409


def test_reopened_ticket_is_first_and_keeps_all_used_parts(client, db, login):
    me, tech = device(), login("electric")
    code = new_job(client, db, headers=me)
    urgent = send(client, device(), kind="electric", symptom="Hở dây điện").json()["ticket"]["code"]
    act(client, tech, code, "accept")
    close(client, tech, code, usedParts='{"Ổ cắm": 1}')
    client.post(f"/tickets/{code}/reopen", headers=me)

    queue = client.get("/admin/tickets?status=waiting", headers=login("staff")).json()
    assert [t["code"] for t in queue] == [code, urgent]

    assign(db, code)
    act(client, tech, code, "accept")
    assert client.delete(f"/tickets/{code}/reopen", headers=me).status_code == 409
    done = close(client, tech, code, usedParts='{"Ổ cắm": 2}').json()
    assert (done["usedParts"], done["reopened"]) == ({"Ổ cắm": 3}, False)


def test_cannot_reopen_when_the_fault_was_reported_again(client, db, login):
    me, tech = device(), login("electric")
    code = new_job(client, db, headers=me)
    act(client, tech, code, "accept")
    close(client, tech, code)
    assert send(client, device()).status_code == 201
    reply = client.post(f"/tickets/{code}/reopen", headers=me)
    assert reply.status_code == 409
    assert "phiếu khác" in reply.json()["detail"]


def test_queue_filters(client, db, login):
    doing = new_job(client, db)
    act(client, login("electric"), doing, "accept")
    waiting = send(client, device(), kind="water", symptom="Rò gần ổ điện").json()["ticket"]["code"]

    def codes(query):
        reply = client.get(f"/admin/tickets?{query}", headers=login("staff"))
        return [t["code"] for t in reply.json()]

    assert codes("status=waiting") == [waiting]
    assert codes("status=waiting&status=doing") == [waiting, doing]
    assert codes("team=Điện") == [doing]
    assert codes("priority=urgent") == [waiting]
    assert client.get("/admin/tickets?status=sai", headers=login("staff")).status_code == 422
