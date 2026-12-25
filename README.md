# Backend BK-IssueLens

API báo hỏng thiết bị phòng học, viết bằng FastAPI và PostgreSQL. App Flutter và web Next.js nằm ở repo `BK-IssueLens`.

## Chạy

Cần Docker Desktop.

```bash
docker compose up -d --build
```

- API: http://localhost:8000
- Trang thử API: http://localhost:8000/docs
- Mẫu dữ liệu gửi và nhận: [docs/api.md](docs/api.md)

Mặc định chỉ web ở `http://localhost:3000` gọi được API từ trình duyệt. Muốn đổi địa chỉ này hoặc mật khẩu cơ sở dữ liệu thì chép `.env.example` thành `.env` rồi sửa. Mật khẩu chỉ có tác dụng khi cơ sở dữ liệu được tạo lần đầu.

## Xóa và tạo lại dữ liệu

```bash
docker compose exec api python -m app.reset
```

Lệnh này tạo lại các bảng và 6 phòng thí điểm. Nếu đang có phiếu, lệnh sẽ dừng; thêm `--force` để xóa hết.

## Chạy test

Test dùng cơ sở dữ liệu riêng `issuelens_test`, không đụng tới dữ liệu đang có. Cần Python 3.14 và `db` đang chạy.

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt
.venv/Scripts/python -m pytest
```

Trên macOS và Linux, thay `.venv/Scripts/python` bằng `.venv/bin/python`.

Nếu đã đổi `DB_PASSWORD`, đặt biến `TEST_ADMIN_URL` theo mật khẩu mới, ví dụ `postgresql://issuelens:<mật khẩu>@127.0.0.1:5432/postgres`.
