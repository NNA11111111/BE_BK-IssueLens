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
| `POST /tickets` | Bắt buộc | 404, 411, 413, 415, 422, 429 |
| `POST /tickets/{mã phiếu}/confirm` | Bắt buộc | 404, 409, 422 |
| `DELETE /tickets/{mã phiếu}/confirm` | Bắt buộc | 404, 409, 422 |
| `GET /tickets/{mã phiếu}/status` | Không bắt buộc | 404 |
| `POST /tickets/{mã phiếu}/reopen` | Bắt buộc | 403, 404, 409, 422 |
| `DELETE /tickets/{mã phiếu}/reopen` | Bắt buộc | 403, 404, 409, 422 |
| `GET /tickets/{mã phiếu}/photo` | Bắt buộc, trừ khi đã đăng nhập | 404, 422 |
| `GET /tickets/{mã phiếu}/after-photo` | Bắt buộc, trừ khi đã đăng nhập | 404, 422 |

Các địa chỉ `/auth` và `/admin` nằm ở mục [Phần của nhân viên](#phần-của-nhân-viên).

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
  "hasAfterPhoto": false,
  "reopened": false,
  "pauseReason": null,
  "dropReason": null,
  "closeNote": "",
  "usedParts": {},
  "reportedAt": "2026-12-25T08:09:47.533098Z",
  "assignedAt": null,
  "startedAt": null,
  "closedAt": null
}
```

- `priority`: `urgent`, `high`, `normal`, `low`. Triệu chứng nguy hiểm tự thành `urgent`, còn lại là `normal`.
- `status`: `waiting`, `assigned`, `doing`, `paused`, `done`, `dropped`. Phiếu `dropped` có lý do trong `dropReason`.
- `confirmCount` tính cả người báo đầu tiên.
- `mine` và `confirmedByMe` tính theo `X-Device-Id`. Không gửi header thì cả hai là `false`.
- `hasPhoto` và `hasAfterPhoto` chỉ là `true` với máy đã gửi phiếu.
- `reopened` là `true` khi người báo cho biết sửa rồi vẫn còn lỗi, đến khi phiếu được đóng lại.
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

## Báo vẫn còn lỗi

`POST /tickets/E201-0147/reopen` đưa phiếu đã đóng về đầu hàng đợi. Chỉ máy đã gửi phiếu gọi được, máy khác nhận `403`. Nếu lỗi đó đã được báo lại bằng một phiếu khác thì nhận `409`.

`DELETE /tickets/E201-0147/reopen` hoàn tác, chỉ được khi chưa ai xử lý phiếu.

## Xem ảnh

`GET /tickets/E201-0147/photo` là ảnh lúc báo, `GET /tickets/E201-0147/after-photo` là ảnh sau khi sửa. Xem được: máy đã gửi phiếu, tổ đang giữ phiếu và cán bộ điều phối. Người khác nhận `404`.

## Phần của nhân viên

`POST /auth/login`:

```json
{ "email": "dien@truong.vn", "password": "..." }
```

```json
{
  "token": "...",
  "account": { "email": "dien@truong.vn", "name": "Tổ Điện", "role": "technician", "team": "Điện" }
}
```

- App gửi `Authorization: Bearer <token>` ở mỗi lần gọi. Web không cần giữ `token`: máy chủ đặt cookie `session` mà JavaScript không đọc được.
- Phiên kéo dài 30 ngày. `POST /auth/logout` xóa phiên, `GET /auth/me` trả về `account`.
- Sai mật khẩu 10 lần trong 15 phút thì tài khoản đó tạm bị chặn, nhận `429`.
- Chưa đăng nhập hoặc hết phiên nhận `401`. Đăng nhập rồi nhưng không đúng vai trò nhận `403`.

| Địa chỉ | Ai gọi được |
| --- | --- |
| `GET /admin/tickets` | Kỹ thuật viên chỉ thấy phiếu của tổ mình, cán bộ thấy tất cả |
| `GET /admin/tickets/{mã phiếu}` | Như trên |
| `PATCH /admin/tickets/{mã phiếu}` | Tùy `action`, xem bảng dưới |
| `POST /admin/tickets/{mã phiếu}/close` | Kỹ thuật viên |
| `GET /admin/rooms` | Cán bộ |
| `PATCH /admin/rooms/{mã phòng}` | Cán bộ |
| `GET /admin/stats?period=30d` | Cán bộ |
| `GET /admin/export?period=30d` | Cán bộ |

`GET /admin/tickets` lọc bằng `status` (lặp lại được), `team`, `priority`. Phiếu mở lại đứng đầu, rồi tới mức ưu tiên, rồi tới phiếu báo trước. Phiếu đã xong và đã bỏ chỉ có trong 30 ngày gần nhất.

Phiếu ở đây có thêm `note`, `block`, `floor`, `roomKind`, `priorityFrom`, `ai`; `hasPhoto` và `hasAfterPhoto` cho biết có ảnh hay không.

`priorityFrom` cho biết mức ưu tiên từ đâu ra: `default` (chưa ai xếp), `rule` (luật an toàn), `ai` (AI gợi ý), `staff` (cán bộ quyết định).

`ai` là `null` khi chưa có gợi ý, còn lại có dạng:

```json
{
  "summary": "Ổ cắm có vết cháy sém ở mặt nhựa.",
  "hazard": "fire",
  "priority": "urgent",
  "bring": ["Ổ cắm âm tường 3 chấu", "Bút thử điện"]
}
```

`hazard`: `none`, `fire`, `exposed_wire`, `water_near_electricity`.

`PATCH /admin/tickets/E201-0147` nhận `{"action": "..."}`:

| Người làm | `action` | Được khi phiếu đang | Kết quả |
| --- | --- | --- | --- |
| Kỹ thuật viên | `accept` | `assigned`, `paused` | `doing` |
| Kỹ thuật viên | `pause`, kèm `reason` | `doing` | `paused` |
| Kỹ thuật viên | `giveBack` | `assigned`, `doing`, `paused` | `waiting`, không còn tổ nào giữ |
| Cán bộ | `assign`, kèm `team` | Chưa xong và không ở tổ đó | `assigned`, tổ mới nhận từ đầu |
| Cán bộ | `setPriority`, kèm `priority` | Chưa xong | Đổi mức ưu tiên |
| Cán bộ | `drop`, kèm `reason` | `waiting` | `dropped` |
| Cán bộ | `restore` | `dropped` | `waiting` |
| Cán bộ | `reopen` | `done` | `waiting`, đứng đầu hàng đợi |
| Cán bộ | `undo` | Thao tác gần nhất là của chính mình | Trở lại như trước thao tác đó |

`team`: `Điện`, `Điện lạnh`, `CNTT`, `Nội thất`. Lý do bỏ phiếu: `Ảnh không liên quan`, `Báo sai phòng`, `Không thuộc CSVC`.

`POST /admin/tickets/E201-0147/close` chỉ được khi phiếu đang `doing`. Gửi dạng `multipart/form-data`:

| Trường | Bắt buộc | Nội dung |
| --- | --- | --- |
| `photo` | Có | Ảnh sau khi sửa |
| `usedParts` | Không | JSON, ví dụ `{"Bóng tuýp 1,2 m": 2}` |
| `note` | Không | Tối đa 200 ký tự |

## Thống kê và file Excel

`period`: `7d`, `30d` (tính cả hôm nay, theo giờ Việt Nam) hoặc `semester` (từ 1/8 đến hết tháng 1, từ 1/2 đến hết tháng 7). Cả hai đường dẫn dùng cùng một tập phiếu: phiếu **gửi** trong khoảng đó, trừ phiếu đã bỏ. Vì vậy số trên trang tính lại được từ file.

- `failures`: số phiếu theo phòng và loại thiết bị.
- `repairTimes`: số giờ trung bình từ lúc báo đến lúc xong của từng tổ, chỉ tính phiếu đang ở trạng thái `done`.
- `usedParts`: tổng vật tư đã thay.

File Excel có sheet `PhieuThiDiem` với các cột: Mã phiếu, Phòng, Thiết bị, Ưu tiên, Giờ gửi, Giờ đóng, Vật tư, Lỗi, Tổ. `Giờ đóng` để trống khi phiếu chưa xong.

## AI đọc ảnh

Sau khi phiếu được lưu và trả lời cho người gửi, máy chủ gửi ảnh cùng tên lỗi tới AI ở chế độ nền. Không gửi ghi chú và thông tin người báo. AI chậm, lỗi hoặc không có khóa thì phiếu vẫn như thường, chỉ thiếu phần `ai`.

Mức AI gợi ý chỉ được dùng khi chưa có luật hay cán bộ nào xếp mức. Cháy sém, hở dây điện, nước gần điện luôn là `urgent`, dù do người báo chọn hay do AI thấy trong ảnh.

`PATCH /admin/rooms/E201` với `{"sendPhotosToAi": false}` tắt AI cho một phòng: ảnh của phòng đó không rời khỏi máy chủ.

## Thứ tự và nhật ký

Làm sai thứ tự thì nhận `409`. Mỗi thao tác được ghi vào bảng `ticket_events` kèm người làm và thời điểm.
