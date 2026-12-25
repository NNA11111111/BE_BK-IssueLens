from io import BytesIO
from uuid import uuid4

from PIL import Image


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


def assign(db, code, team="Điện"):
    db.execute(
        "UPDATE tickets SET status = 'assigned', team = %s, assigned_at = now() WHERE code = %s",
        [team, code],
    )


def new_job(client, db, team="Điện", headers=None, **fields):
    reply = send(client, headers or device(), **fields)
    code = reply.json()["ticket"]["code"]
    assign(db, code, team)
    return code


def act(client, headers, code, action, **fields):
    return client.patch(
        f"/admin/tickets/{code}", headers=headers, json={"action": action} | fields
    )


def close(client, headers, code, photo=True, **fields):
    return client.post(
        f"/admin/tickets/{code}/close",
        headers=headers,
        data=fields,
        files={"photo": ("sau.jpg", photo_with_gps((40, 30)))} if photo else None,
    )
