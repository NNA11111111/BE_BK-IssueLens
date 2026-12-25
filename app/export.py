from datetime import datetime
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Font

from .stats import VIETNAM

COLUMNS = {
    "Mã phiếu": 14,
    "Phòng": 10,
    "Thiết bị": 20,
    "Ưu tiên": 10,
    "Giờ gửi": 18,
    "Giờ đóng": 18,
    "Vật tư": 40,
    "Lỗi": 30,
    "Tổ": 14,
}
DEVICES = {
    "electric": "Điện, ổ cắm",
    "cooling": "Điều hòa, quạt",
    "light": "Đèn",
    "projector": "Máy chiếu, mạng",
    "water": "Nước",
    "furniture": "Bàn ghế, cửa",
}
PRIORITIES = {"urgent": "Khẩn", "high": "Cao", "normal": "Vừa", "low": "Thấp"}


def local(at: datetime) -> datetime:
    return at.astimezone(VIETNAM).replace(tzinfo=None, microsecond=0)


def workbook(rows: list[dict]) -> bytes:
    book = Workbook()
    sheet = book.active
    sheet.title = "PhieuThiDiem"
    sheet.append(list(COLUMNS))
    for cell, width in zip(sheet[1], COLUMNS.values()):
        cell.font = Font(bold=True)
        sheet.column_dimensions[cell.column_letter].width = width
    sheet.freeze_panes = "A2"
    for row in rows:
        sheet.append(
            [
                row["code"],
                row["room_code"],
                DEVICES[row["device"]],
                PRIORITIES[row["priority"]],
                local(row["reported_at"]),
                local(row["closed_at"]) if row["status"] == "done" else None,
                "; ".join(f"{n} x {name}" for name, n in row["used_parts"].items() if n),
                row["name"],
                row["team"],
            ]
        )
        for column in "EF":
            sheet[f"{column}{sheet.max_row}"].number_format = "dd/mm/yyyy hh:mm"
    out = BytesIO()
    book.save(out)
    return out.getvalue()
