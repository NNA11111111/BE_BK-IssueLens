import os
from io import BytesIO
from pathlib import Path
from typing import BinaryIO
from uuid import uuid4

from PIL import Image, ImageOps

PHOTO_DIR = Path(os.environ.get("PHOTO_DIR", "photos"))
MAX_BYTES = 2 * 1024 * 1024
MAX_PIXELS = 50_000_000
MAX_SIDE = 1280


class BadPhoto(Exception):
    pass


class TooBig(Exception):
    pass


def read(file: BinaryIO) -> bytes:
    data = file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise TooBig
    return clean(data)


def clean(data: bytes) -> bytes:
    try:
        source = Image.open(BytesIO(data), formats=("JPEG", "PNG", "WEBP"))
        if source.width * source.height > MAX_PIXELS:
            raise BadPhoto
        source = ImageOps.exif_transpose(source).convert("RGB")
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as error:
        raise BadPhoto from error
    source.thumbnail((MAX_SIDE, MAX_SIDE))
    image = Image.new("RGB", source.size)
    image.paste(source)
    out = BytesIO()
    image.save(out, "JPEG", quality=85)
    return out.getvalue()


def save(data: bytes) -> str:
    PHOTO_DIR.mkdir(parents=True, exist_ok=True)
    name = f"{uuid4().hex}.jpg"
    (PHOTO_DIR / name).write_bytes(data)
    return name
