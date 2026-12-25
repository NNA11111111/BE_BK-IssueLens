import json
import threading
from base64 import b64decode
from http.server import BaseHTTPRequestHandler, HTTPServer
from io import BytesIO

import pytest
from PIL import Image

from app import ai
from app.catalog import DEVICES
from app.models import AiReading
from tests.helpers import act, device, photo_with_gps, send

SCORCH = {
    "summary": "Ổ cắm có vết cháy sém.",
    "hazard": "none",
    "priority": "low",
    "bring": ["Bút thử điện"],
}


@pytest.fixture
def answers(monkeypatch):
    calls = []

    def start(**changes):
        def read(photo, fault):
            calls.append(fault)
            return AiReading(**SCORCH | changes)

        monkeypatch.setenv("ANTHROPIC_API_KEY", "test-only")
        monkeypatch.setattr(ai, "read", read)
        return calls

    return start


@pytest.fixture
def service(monkeypatch):
    class Handler(BaseHTTPRequestHandler):
        reply = (200, {})
        requests = []

        def do_POST(self):
            size = int(self.headers["Content-Length"])
            self.requests.append(json.loads(self.rfile.read(size)))
            status, body = self.reply
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-only")
    yield Handler
    server.shutdown()
    server.server_close()


def message(text, stop_reason="end_turn"):
    return {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": ai.MODEL,
        "content": [{"type": "text", "text": text}],
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 1},
    }


def report(client, login, photo=True, **fields):
    reply = send(
        client,
        device(),
        photo=("a.jpg", photo_with_gps((400, 300))) if photo else None,
        **fields,
    )
    assert reply.status_code == 201
    code = reply.json()["ticket"]["code"]
    return client.get(f"/admin/tickets/{code}", headers=login("staff")).json()


def test_reports_work_without_a_key(client, login, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(ai, "read", lambda *_: pytest.fail("không được gọi AI"))
    ticket = report(client, login)
    assert (ticket["ai"], ticket["priority"], ticket["priorityFrom"]) == (None, "normal", "default")


def test_suggestion_is_saved_in_the_agreed_shape(client, login, service):
    service.reply = (200, message(json.dumps(SCORCH | {"priority": "high", "bring": list("abcd")})))
    ticket = report(client, login, note="Gọi Lan 0905")

    assert ticket["ai"] == SCORCH | {"priority": "high", "bring": ["a", "b", "c"]}
    assert (ticket["priority"], ticket["priorityFrom"]) == ("high", "ai")

    [request] = service.requests
    image, text = request["messages"][0]["content"]
    assert Image.open(BytesIO(b64decode(image["source"]["data"]))).size == (400, 300)
    assert "Đèn nhấp nháy" in text["text"]
    assert "0905" not in json.dumps(request, ensure_ascii=False)
    schema = request["output_config"]["format"]["schema"]
    assert set(schema["required"]) == set(SCORCH)


@pytest.mark.parametrize(
    "reply",
    [
        (401, {"type": "error", "error": {"type": "authentication_error", "message": "x"}}),
        (400, {"type": "error", "error": {"type": "invalid_request_error", "message": "x"}}),
        (200, message("{", "max_tokens")),
        (200, message("", "refusal")),
        (200, message('{"summary": 1}')),
    ],
)
def test_ai_trouble_never_reaches_the_reporter(client, login, service, reply):
    service.reply = reply
    ticket = report(client, login)
    assert (ticket["ai"], ticket["priority"]) == (None, "normal")


def test_danger_stays_urgent_whatever_ai_says(client, login, answers):
    answers(priority="low")
    for kind, labels in DEVICES.items():
        for label, symptom in labels.items():
            if symptom.danger:
                ticket = report(client, login, kind=kind, symptom=label)
                assert (ticket["priority"], ticket["priorityFrom"]) == ("urgent", "rule")
                assert ticket["ai"]["priority"] == "low"


@pytest.mark.parametrize("hazard", ["fire", "exposed_wire", "water_near_electricity"])
def test_danger_seen_in_the_photo_is_urgent(client, login, answers, hazard):
    answers(hazard=hazard, priority="low")
    ticket = report(client, login, kind="electric", symptom="Mất điện")
    assert (ticket["priority"], ticket["priorityFrom"]) == ("urgent", "rule")


def test_staff_decision_is_never_replaced_by_ai(client, login, answers, monkeypatch):
    staff = login("staff")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    code = report(client, login)["code"]
    act(client, staff, code, "setPriority", priority="low")
    answers(hazard="fire", priority="high")
    ai.suggest(code)

    ticket = client.get(f"/admin/tickets/{code}", headers=staff).json()
    assert (ticket["priority"], ticket["priorityFrom"]) == ("low", "staff")
    assert ticket["ai"]["hazard"] == "fire"

    undone = act(client, staff, code, "undo").json()
    assert (undone["priority"], undone["priorityFrom"]) == ("urgent", "rule")


def test_photos_of_a_switched_off_room_stay_here(client, login, answers):
    calls = answers()
    staff = login("staff")
    changed = client.patch("/admin/rooms/e201", headers=staff, json={"sendPhotosToAi": False})
    assert changed.json()["sendPhotosToAi"] is False
    assert report(client, login)["ai"] is None
    assert calls == []

    client.patch("/admin/rooms/E201", headers=staff, json={"sendPhotosToAi": True})
    assert report(client, login, kind="cooling", symptom="Kêu to")["ai"]
    assert report(client, login, photo=False, kind="cooling", symptom="Chảy nước")["ai"] is None
    assert calls == ["Điều hòa, quạt kêu to"]


def test_rooms_show_open_tickets_to_dispatchers_only(client, login):
    send(client, device())
    rooms = client.get("/admin/rooms", headers=login("staff")).json()
    assert [r["code"] for r in rooms] == ["B305", "C204", "E104", "E201", "F108", "F207"]
    assert [r["openTickets"] for r in rooms] == [0, 0, 0, 1, 0, 0]
    assert client.get("/admin/rooms", headers=login("electric")).status_code == 403
    assert client.get("/admin/rooms").status_code == 401
    unknown = client.patch("/admin/rooms/Z1", headers=login("staff"), json={"sendPhotosToAi": True})
    assert unknown.status_code == 404
