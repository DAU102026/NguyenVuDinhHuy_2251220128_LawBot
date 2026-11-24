#!/bin/sh
# Triển khai bản mới trên máy chủ: kéo image mới nhất từ Docker Hub rồi khởi động lại.
# GitHub Actions gọi script này qua SSH sau khi build và test xong (.github/workflows/deploy.yml);
# cũng có thể chạy tay trên máy chủ: sh ~/lawbot/deploy/deploy.sh
set -eu
cd "$(dirname "$0")/.."

C="docker compose -f docker-compose.yml -f docker-compose.prod.yml"

echo "==> Kéo image mới"
$C pull web cleanup nginx

echo "==> Chạy migration bằng image mới trước khi đổi container"
$C run --rm --no-deps web python manage.py migrate --noinput

echo "==> Khởi động lại các container có image hoặc cấu hình thay đổi"
$C up -d --no-build

echo "==> Nạp lại cấu hình Caddy và nginx (file gắn vào container có thể vừa đổi)"
$C exec -T caddy caddy reload --config /etc/caddy/Caddyfile
$C exec -T nginx nginx -s reload

echo "==> Xóa image cũ không còn dùng (không đụng tới volume dữ liệu)"
docker image prune -f

$C ps --format '{{.Name}} {{.Status}}'
