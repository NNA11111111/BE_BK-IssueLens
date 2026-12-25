set -eu
from="/backups/${1:?Thiếu ngày, ví dụ 2026-12-25}"
pg_restore --clean --if-exists --no-owner --single-transaction -d "$PGDATABASE" "$from/db.dump"
tar xzf "$from/photos.tgz" -C /data
echo "Đã khôi phục $1 vào $PGDATABASE"
