# Mẫu dữ liệu API

Địa chỉ khi chạy trên máy: `http://localhost:8000`. Điện thoại thật dùng địa chỉ IP của máy tính trong cùng mạng Wi-Fi.

## Quy ước

- App và web tự tạo một UUID ngẫu nhiên cho mỗi máy, lưu lại và gửi trong header `X-Device-Id`. Máy chủ chỉ lưu bản băm của mã này.
- Mã phòng và mã phiếu không phân biệt chữ hoa, chữ thường, dấu cách, dấu gạch: `e-201` cũng là `E201`.
- Thời gian theo giờ UTC, dạng ISO 8601.
- Mọi lỗi đều có dạng `{"detail": "câu thông báo tiếng Việt"}`, có thể hiện thẳng cho người dùng.

| Địa chỉ | `X-Device-Id` | Mã lỗi có thể gặp |
| --- | --- | --- |
| `GET /rooms/{mã phòng}` | Không bắt buộc | 404 |
| `POST /tickets` | Bắt buộc | 404, 413, 415, 422, 429 |
| `POST /tickets/{mã phiếu}/confirm` | Bắt buộc | 404, 409, 422 |
| `DELETE /tickets/{mã phiếu}/confirm` | Bắt buộc | 404, 409, 422 |
| `GET /tickets/{mã phiếu}/status` | Không bắt buộc | 404 |
| `GET /tickets/{mã phiếu}/photo` | Bắt buộc | 404, 422 |

## Phiếu

```json
{
  "code": "E201-0147",
  "roomCode": "E201",
  "device": "electric",
  "symptom": "Hở dây điện",
  "name": "Hở dây điện",
  "priority": "urgent",
  "status": "waiting",
  "team": null,
  "confirmCount": 1,
  "confirmedByMe": true,
  "mine": true,
  "hasPhoto": true,
  "reopened": false,
  "pauseReason": null,
  "closeNote": "",
  "usedParts": {},
  "reportedAt": "2026-12-25T08:09:47.533098Z",
  "assignedAt": null,
  "startedAt": null,
  "closedAt": null
}
```

- `priority`: `urgent`, `high`, `normal`, `low`. Triệu chứng nguy hiểm tự thành `urgent`, còn lại là `normal`.
- `status`: `waiting`, `assigned`, `doing`, `paused`, `done`.
- `confirmCount` tính cả người báo đầu tiên.
- `mine` và `confirmedByMe` tính theo `X-Device-Id`. Không gửi header thì cả hai là `false`.
- `hasPhoto` chỉ là `true` với máy đã gửi phiếu.
- Phiếu không trả về ghi chú và thông tin của người báo.

## Xem phòng

`GET /rooms/E201`

```json
{
  "code": "E201",
  "block": "E",
  "floor": 2,
  "kind": "phòng lý thuyết",
  "tickets": []
}
```

`tickets` là các phiếu chưa sửa xong, phiếu khẩn cấp đứng đầu.

## Gửi phiếu

`POST /tickets`, gửi dạng `multipart/form-data`:

| Trường | Bắt buộc | Nội dung |
| --- | --- | --- |
| `roomCode` | Có | Mã phòng |
| `device` | Có | Mã thiết bị trong bảng dưới |
| `symptom` | Có | Chép đúng chữ trong bảng dưới |
| `note` | Không | Tối đa 120 ký tự |
| `photo` | Không | JPEG, PNG hoặc WebP, tối đa 2 MB |

| `device` | `symptom` |
| --- | --- |
| `electric` | `Cháy sém, tóe lửa` (nguy hiểm), `Hở dây điện` (nguy hiểm), `Mất điện`, `Lỏng, nứt vỏ` |
| `cooling` | `Không lạnh`, `Chảy nước`, `Kêu to`, `Không bật được` |
| `light` | `Không sáng`, `Nhấp nháy`, `Rơi, lỏng`, `Hỏng công tắc` |
| `projector` | `Không lên hình`, `Hình nhòe`, `Mất mạng`, `Hỏng dây nối` |
| `water` | `Rò gần ổ điện` (nguy hiểm), `Dột trần`, `Hỏng vòi`, `Tắc, đọng nước` |
| `furniture` | `Gãy, lỏng`, `Nứt kính`, `Kẹt cửa`, `Hỏng khóa` |

Trả về `201` khi tạo phiếu mới:

```json
{ "duplicate": false, "ticket": { "code": "E201-0147" } }
```

Nếu phòng đã có phiếu chưa xong cùng thiết bị và triệu chứng, trả về `200` với `"duplicate": true` và phiếu đang có. Máy chủ không tự cộng xác nhận; người dùng bấm "Tôi cũng gặp" thì gọi `confirm`.

`ticket` ở đây có đủ các trường như mục Phiếu.

Mỗi máy gửi được tối đa 5 phiếu mới trong một giờ, phiếu tiếp theo nhận `429`.

Ảnh được thu về tối đa 1280 px mỗi cạnh, lưu dạng JPEG, xóa vị trí và mọi thông tin kèm theo.

## Xác nhận gặp cùng lỗi

`POST /tickets/E201-0147/confirm` trả về phiếu với số xác nhận mới. Một máy bấm nhiều lần vẫn tính một.

`DELETE /tickets/E201-0147/confirm` bỏ xác nhận. Người gửi phiếu không bỏ được, nhận `409`. Phiếu đã sửa xong cũng trả `409`.

## Xem trạng thái

`GET /tickets/E201-0147/status` trả về phiếu.

## Xem ảnh

`GET /tickets/E201-0147/photo` trả về ảnh JPEG, chỉ cho máy đã gửi phiếu. Máy khác nhận `404`.
