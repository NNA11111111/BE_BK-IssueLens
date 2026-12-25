from typing import NamedTuple


class Symptom(NamedTuple):
    name: str
    danger: bool = False


DEVICES: dict[str, dict[str, Symptom]] = {
    "electric": {
        "Cháy sém, tóe lửa": Symptom("Ổ cắm cháy sém", danger=True),
        "Hở dây điện": Symptom("Hở dây điện", danger=True),
        "Mất điện": Symptom("Mất điện"),
        "Lỏng, nứt vỏ": Symptom("Ổ cắm lỏng"),
    },
    "cooling": {
        "Không lạnh": Symptom("Điều hòa không lạnh"),
        "Chảy nước": Symptom("Điều hòa chảy nước"),
        "Kêu to": Symptom("Điều hòa, quạt kêu to"),
        "Không bật được": Symptom("Điều hòa, quạt không bật được"),
    },
    "light": {
        "Không sáng": Symptom("Đèn không sáng"),
        "Nhấp nháy": Symptom("Đèn nhấp nháy"),
        "Rơi, lỏng": Symptom("Đèn rơi, lỏng"),
        "Hỏng công tắc": Symptom("Hỏng công tắc đèn"),
    },
    "projector": {
        "Không lên hình": Symptom("Máy chiếu không lên hình"),
        "Hình nhòe": Symptom("Máy chiếu bị nhòe"),
        "Mất mạng": Symptom("Mất mạng"),
        "Hỏng dây nối": Symptom("Hỏng dây nối máy chiếu"),
    },
    "water": {
        "Rò gần ổ điện": Symptom("Nước rò gần ổ điện", danger=True),
        "Dột trần": Symptom("Trần bị dột"),
        "Hỏng vòi": Symptom("Hỏng vòi nước"),
        "Tắc, đọng nước": Symptom("Tắc, đọng nước"),
    },
    "furniture": {
        "Gãy, lỏng": Symptom("Bàn ghế gãy, lỏng"),
        "Nứt kính": Symptom("Nứt kính"),
        "Kẹt cửa": Symptom("Kẹt cửa"),
        "Hỏng khóa": Symptom("Hỏng khóa cửa"),
    },
}
