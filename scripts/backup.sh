set -u
while true; do
  day=$(date +%F)
  if [ ! -d "/backups/$day" ]; then
    rm -rf /backups/.tmp
    mkdir -p /backups/.tmp
    if pg_dump -Fc -f /backups/.tmp/db.dump \
      && tar czf /backups/.tmp/photos.tgz -C /data photos \
      && mv /backups/.tmp "/backups/$day"; then
      echo "Đã sao lưu $day"
      find /backups -mindepth 1 -maxdepth 1 -type d -name '20*' -mtime +13 -exec rm -rf {} +
    else
      echo "Sao lưu $day bị lỗi, 10 phút nữa thử lại" >&2
    fi
  fi
  sleep 600
done
