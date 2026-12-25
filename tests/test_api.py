from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from uuid import uuid4

import pytest
from PIL import Image

from app.catalog import DEVICES
from app.reset import count_tickets, reset
from tests.conftest import TEST_URL

SYMPTOMS = [(device, label) for device, labels in DEVICES.items() for label in labels]


def device():
    return {"X-Device-Id": str(uuid4())}


def send(client, headers, room="E201", kind="light", symptom="Nhấp nháy", photo=None, **extra):
    return client.post(
        "/tickets",
        headers=headers,
        data={"roomCode": room, "device": kind, "symptom": symptom} | extra,
        files={"photo": photo} if photo else None,
    )


def photo_with_gps(size=(3000, 2000), orientation=1):
    exif = Image.Exif()
    exif[0x0112] = orientation
    exif.get_ifd(0x8825).update({1: "N", 2: (16.0, 4.0, 30.0), 3: "E", 4: (108.0, 9.0, 0.0)})
    out = BytesIO()
    Image.new("RGB", size, "gray").save(out, "JPEG", exif=exif, comment=b"16.075, 108.15")
    return out.getvalue()


def test_catalog_has_six_devices_and_24_symptoms():
    assert len(DEVICES) == 6
    assert len(SYMPTOMS) == 24


def test_reset_rebuilds_database_with_six_rooms(client, db):
    send(client, device())
    assert count_tickets(TEST_URL) == 1
    reset(TEST_URL)
    assert count_tickets(TEST_URL) == 0
    assert db.execute("SELECT count(*) FROM rooms").fetchone()[0] == 6


def test_room_lists_open_tickets_with_urgent_first(client, db):
    send(client, device())
    send(client, device(), kind="water", symptom="Rò gần ổ điện")
    closed = send(client, device(), kind="cooling", symptom="Kêu to").json()["ticket"]["code"]
    db.execute("UPDATE tickets SET status = 'done' WHERE code = %s", [closed])

    room = client.get("/rooms/e-201").json()

    assert (room["code"], room["block"], room["floor"]) == ("E201", "E", 2)
    assert [t["name"] for t in room["tickets"]] == ["Nước rò gần ổ điện", "Đèn nhấp nháy"]
    assert [t["priority"] for t in room["tickets"]] == ["urgent", "normal"]


def test_unknown_room_gives_clear_error_only(client):
    response = client.get("/rooms/Z999")
    assert response.status_code == 404
    assert response.json() == {"detail": "Không tìm thấy phòng này."}
    assert send(client, device(), room="Z999").status_code == 404


def test_ten_identical_reports_at_once_make_one_ticket(client, db):
    with ThreadPoolExecutor(10) as pool:
        replies = list(pool.map(lambda _: send(client, device()), range(10)))

    assert sorted(r.status_code for r in replies) == [200] * 9 + [201]
    assert len({r.json()["ticket"]["code"] for r in replies}) == 1
    assert db.execute("SELECT count(*) FROM tickets").fetchone()[0] == 1


def test_same_fault_can_be_reported_again_after_it_is_fixed(client, db):
    first = send(client, device()).json()["ticket"]["code"]
    db.execute("UPDATE tickets SET status = 'done' WHERE code = %s", [first])
    second = send(client, device())
    assert second.status_code == 201
    assert second.json()["ticket"]["code"] != first


@pytest.mark.parametrize(
    "fields",
    [
        {"kind": "rocket"},
        {"symptom": "Không có"},
        {"note": "x" * 121},
    ],
)
def test_bad_report_is_rejected(client, fields):
    assert send(client, device(), **fields).status_code == 422


def test_report_needs_a_device_id(client):
    assert send(client, {}).status_code == 422
    assert send(client, {"X-Device-Id": "abc"}).status_code == 422


def test_one_device_confirming_five_times_counts_once(client):
    code = send(client, device()).json()["ticket"]["code"]
    me = device()

    for _ in range(5):
        ticket = client.post(f"/tickets/{code}/confirm", headers=me).json()
    assert (ticket["confirmCount"], ticket["confirmedByMe"]) == (2, True)

    ticket = client.delete(f"/tickets/{code}/confirm", headers=me).json()
    assert (ticket["confirmCount"], ticket["confirmedByMe"]) == (1, False)


def test_reporter_counts_once_and_cannot_unconfirm(client):
    me = device()
    code = send(client, me).json()["ticket"]["code"]
    assert client.post(f"/tickets/{code}/confirm", headers=me).json()["confirmCount"] == 1
    assert client.delete(f"/tickets/{code}/confirm", headers=me).status_code == 409


def test_fixed_ticket_cannot_be_confirmed(client, db):
    code = send(client, device()).json()["ticket"]["code"]
    db.execute("UPDATE tickets SET status = 'done' WHERE code = %s", [code])
    assert client.post(f"/tickets/{code}/confirm", headers=device()).status_code == 409


def test_status_hides_reporter_details(client):
    me = device()
    code = send(client, me, note="Gọi Lan 0905").json()["ticket"]["code"]

    response = client.get(f"/tickets/{code.lower().replace('-', ' ')}/status")

    assert response.json()["status"] == "waiting"
    assert response.json()["reportedAt"]
    assert "reporter" not in response.json()
    assert "note" not in response.json()
    assert "0905" not in response.text
    assert me["X-Device-Id"] not in response.text
    assert client.get("/tickets/E201-9999/status").status_code == 404


def test_stored_photo_has_no_location_and_is_small(client):
    me = device()
    raw = photo_with_gps(orientation=6)
    assert Image.open(BytesIO(raw)).getexif().get_ifd(0x8825)

    ticket = send(client, me, photo=("a.jpg", raw)).json()["ticket"]
    response = client.get(f"/tickets/{ticket['code']}/photo", headers=me)
    stored = Image.open(BytesIO(response.content))

    assert ticket["hasPhoto"]
    assert response.headers["content-type"] == "image/jpeg"
    assert not stored.getexif()
    assert "comment" not in stored.info
    assert b"108.15" not in response.content
    assert stored.size == (853, 1280)


def test_only_the_reporter_can_open_the_photo(client):
    ticket = send(client, device(), photo=("a.jpg", photo_with_gps())).json()["ticket"]
    path = f"/tickets/{ticket['code']}/photo"
    assert client.get(path).status_code == 422
    assert client.get(path, headers=device()).status_code == 404
    assert client.get(f"/tickets/{ticket['code']}/status").json()["hasPhoto"] is False


def test_only_small_images_are_accepted(client, db, tmp_path):
    fake = send(client, device(), photo=("a.jpg", b"<script>alert(1)</script>"))
    cut = send(client, device(), photo=("a.jpg", photo_with_gps()[:2000]))
    big = send(client, device(), photo=("a.jpg", b"0" * (2 * 1024 * 1024 + 1)))
    huge = send(client, device(), photo=("a.jpg", b"0" * (5 * 1024 * 1024)))

    assert [r.status_code for r in (fake, cut, big, huge)] == [415, 415, 413, 413]
    assert db.execute("SELECT count(*) FROM tickets").fetchone()[0] == 0
    assert list(tmp_path.iterdir()) == []


def test_sixth_ticket_in_an_hour_is_refused(client, db):
    me = device()
    for kind, symptom in SYMPTOMS[:5]:
        assert send(client, me, kind=kind, symptom=symptom).status_code == 201

    sixth = send(client, me, kind=SYMPTOMS[5][0], symptom=SYMPTOMS[5][1])
    assert sixth.status_code == 429
    assert sixth.json()["detail"].startswith("Mỗi máy chỉ gửi được 5 phiếu")

    duplicate = send(client, me, kind=SYMPTOMS[0][0], symptom=SYMPTOMS[0][1])
    assert duplicate.json()["duplicate"] is True

    db.execute("UPDATE tickets SET reported_at = reported_at - interval '61 minutes'")
    assert send(client, me, kind=SYMPTOMS[5][0], symptom=SYMPTOMS[5][1]).status_code == 201


def test_limit_holds_when_tickets_are_sent_at_once(client):
    me = device()
    with ThreadPoolExecutor(8) as pool:
        replies = pool.map(lambda s: send(client, me, kind=s[0], symptom=s[1]), SYMPTOMS[:8])
    assert sorted(r.status_code for r in replies) == [201] * 5 + [429] * 3


def test_danger_is_urgent(client):
    for kind, labels in DEVICES.items():
        for label, symptom in labels.items():
            ticket = send(client, device(), kind=kind, symptom=label).json()["ticket"]
            assert ticket["priority"] == ("urgent" if symptom.danger else "normal")
