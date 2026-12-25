import pytest

from tests.helpers import act, close, device, new_job, send


@pytest.fixture
def staff(login):
    return login("staff")


def report(client, **fields):
    return send(client, device(), **fields).json()["ticket"]["code"]


def test_assigned_ticket_reaches_only_that_team(client, login, staff):
    code = report(client, kind="cooling", symptom="Kêu to")
    assigned = act(client, staff, code, "assign", team="Điện lạnh").json()
    assert (assigned["status"], assigned["team"]) == ("assigned", "Điện lạnh")
    assert assigned["assignedAt"]

    def codes(name):
        return [t["code"] for t in client.get("/admin/tickets", headers=login(name)).json()]

    assert codes("cooling") == [code]
    assert codes("electric") == []
    act(client, login("cooling"), code, "accept")

    moved = act(client, staff, code, "assign", team="Điện").json()
    assert (moved["status"], moved["startedAt"]) == ("assigned", None)
    assert codes("cooling") == []
    assert codes("electric") == [code]
    assert act(client, staff, code, "assign", team="Điện").status_code == 409


def test_every_action_records_who_and_when(client, db, staff):
    code = report(client)
    act(client, staff, code, "assign", team="CNTT")
    act(client, staff, code, "setPriority", priority="high")
    other = report(client, kind="water", symptom="Dột trần")
    act(client, staff, other, "drop", reason="Báo sai phòng")
    act(client, staff, other, "restore")

    rows = db.execute(
        """
        SELECT e.action, a.name, e.detail, now() - e.created_at < interval '1 minute'
        FROM ticket_events e JOIN accounts a ON a.id = e.account_id ORDER BY e.id
        """
    ).fetchall()
    assert rows == [
        ("assign", "staff", {"team": "CNTT"}, True),
        ("setPriority", "staff", {"priority": "high"}, True),
        ("drop", "staff", {"reason": "Báo sai phòng"}, True),
        ("restore", "staff", {}, True),
    ]


def test_dropped_ticket_leaves_the_room_and_can_come_back(client, staff):
    code = report(client)
    dropped = act(client, staff, code, "drop", reason="Ảnh không liên quan").json()
    assert (dropped["status"], dropped["dropReason"]) == ("dropped", "Ảnh không liên quan")
    assert client.get("/rooms/E201").json()["tickets"] == []
    assert client.get(f"/tickets/{code}/status").json()["dropReason"] == "Ảnh không liên quan"
    assert client.post(f"/tickets/{code}/confirm", headers=device()).status_code == 409
    assert act(client, staff, code, "assign", team="Điện").status_code == 409

    restored = act(client, staff, code, "restore").json()
    assert (restored["status"], restored["dropReason"]) == ("waiting", None)
    assert len(client.get("/rooms/E201").json()["tickets"]) == 1


def test_dropped_ticket_cannot_come_back_beside_a_new_one(client, staff):
    code = report(client)
    act(client, staff, code, "drop", reason="Báo sai phòng")
    assert report(client) != code
    reply = act(client, staff, code, "restore")
    assert reply.status_code == 409
    assert "phiếu khác" in reply.json()["detail"]


def test_undo_puts_everything_back(client, db, login, staff):
    code = new_job(client, db, "Điện")
    act(client, login("electric"), code, "accept")
    act(client, login("electric"), code, "pause", reason="thiếu vật tư")
    before = client.get(f"/admin/tickets/{code}", headers=staff).json()

    for change in (
        {"action": "assign", "team": "CNTT"},
        {"action": "setPriority", "priority": "urgent"},
    ):
        after = act(client, staff, code, **change).json()
        assert after != before
        assert act(client, staff, code, "undo").json() == before
        assert act(client, staff, code, "undo").status_code == 409

    waiting = report(client, kind="water", symptom="Dột trần")
    act(client, staff, waiting, "drop", reason="Báo sai phòng")
    assert act(client, staff, waiting, "undo").json()["status"] == "waiting"


def test_undo_is_refused_once_the_team_has_started(client, login, staff):
    code = report(client)
    act(client, staff, code, "assign", team="Điện")
    act(client, login("electric"), code, "accept")
    assert act(client, staff, code, "undo").status_code == 409


def test_staff_can_reopen_a_finished_ticket(client, db, login, staff):
    code = new_job(client, db)
    act(client, login("electric"), code, "accept")
    close(client, login("electric"), code)
    reopened = act(client, staff, code, "reopen").json()
    assert (reopened["status"], reopened["reopened"]) == ("waiting", True)


@pytest.mark.parametrize(
    "change",
    [
        {"action": "assign"},
        {"action": "assign", "team": "Nước"},
        {"action": "setPriority", "priority": "sai"},
        {"action": "drop", "reason": "không thích"},
        {"action": "pause", "reason": " "},
        {"action": "xóa"},
        {},
    ],
)
def test_bad_change_is_rejected(client, staff, change):
    code = report(client)
    reply = client.patch(f"/admin/tickets/{code}", headers=staff, json=change)
    assert reply.status_code == 422


def test_each_role_has_its_own_actions(client, db, login, staff):
    code = new_job(client, db)
    for change in (
        {"action": "assign", "team": "CNTT"},
        {"action": "setPriority", "priority": "low"},
        {"action": "drop", "reason": "Báo sai phòng"},
        {"action": "undo"},
    ):
        assert act(client, login("electric"), code, **change).status_code == 403
    assert act(client, staff, code, "giveBack").status_code == 403
