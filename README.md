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

Web gọi API qua máy chủ Next.js nên trình duyệt không cần gọi thẳng tới cổng 8000.

Muốn đổi mật khẩu cơ sở dữ liệu thì chép `.env.example` thành `.env` rồi sửa. Mật khẩu chỉ có tác dụng khi cơ sở dữ liệu được tạo lần đầu.

## Tài khoản

Hệ thống không có sẵn tài khoản hay mật khẩu nào. Lệnh sau sẽ hỏi mật khẩu, tối thiểu 10 ký tự:

```bash
docker compose exec api python -m app.accounts add dien@truong.vn "Tổ Điện" --team "Điện"
docker compose exec api python -m app.accounts add dieuphoi@truong.vn "Phòng Cơ sở vật chất"
```

Có `--team` là kỹ thuật viên của tổ đó, không có là cán bộ điều phối. Đổi mật khẩu dùng `password <email>`, khóa tài khoản dùng `lock <email>`; cả hai đều đăng xuất tài khoản đó khỏi mọi máy.

## AI đọc ảnh

Phần này không bắt buộc. Điền `ANTHROPIC_API_KEY` vào `.env` rồi chạy lại `docker compose up -d` để bật; để trống thì phiếu vẫn gửi và xử lý bình thường, chỉ không có gợi ý. Mô hình đang dùng ghi ở `MODEL` trong [app/ai.py](app/ai.py).

Khi bật, ảnh của người báo được gửi tới Anthropic. Hãy tắt công tắc "Gửi ảnh cho AI" ở những phòng mà Nhà trường không cho phép.

## Sao lưu và khôi phục

Dịch vụ `backup` tự chạy cùng `docker compose up`, mỗi ngày lưu cơ sở dữ liệu và ảnh vào `backups/<ngày>`, giữ 14 ngày gần nhất. Thư mục này nằm cùng máy, nên cần chép thêm sang nơi khác để phòng hỏng ổ đĩa. Bản sao lưu có ảnh và ghi chú của người báo, đừng gửi công khai.

Thử khôi phục vào một cơ sở dữ liệu riêng, không đụng dữ liệu đang dùng:

```bash
docker compose exec db createdb -U issuelens thu_khoi_phuc
docker compose run --rm -e PGDATABASE=thu_khoi_phuc restore 2026-12-25
```

Khôi phục thật, thay toàn bộ dữ liệu đang có:

```bash
docker compose stop api
docker compose run --rm restore 2026-12-25
docker compose start api
```

## Xóa và tạo lại dữ liệu

```bash
docker compose exec api python -m app.reset
```

Lệnh này tạo lại các bảng và 6 phòng thí điểm. Mọi tài khoản cũng bị xóa. Nếu đang có phiếu, lệnh sẽ dừng; thêm `--force` để xóa hết.

## Chạy test

Mỗi lượt test tạo một cơ sở dữ liệu riêng rồi xóa đi, không đụng tới dữ liệu đang có. Cần Python 3.14 và `db` đang chạy.

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt
.venv/Scripts/python -m pytest
```

Trên macOS và Linux, thay `.venv/Scripts/python` bằng `.venv/bin/python`.

Nếu đã đổi `DB_PASSWORD`, đặt biến `TEST_ADMIN_URL` theo mật khẩu mới, ví dụ `postgresql://issuelens:<mật khẩu>@127.0.0.1:5432/postgres`.
