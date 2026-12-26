#!/usr/bin/env bash
# Deploy BharatLaw AI Website + Online Mode on an AWS Ubuntu EC2 instance (ap-south-1 Mumbai).
# Works with the AWS credit-based Free Plan (t3.small/t3.medium recommended; 2–4 GB RAM).
# Usage on your EC2 Ubuntu terminal:
#   chmod +x deploy_ec2_mumbai.sh
#   ./deploy_ec2_mumbai.sh
# Security: Never commit or paste your Neon DATABASE_URL / SECRET_KEY in chat or git.

set -euo pipefail

REPO_URL="${REPO_URL:-https://github.com/mukundkhandelwal463/Law_AI.git}"
APP_DIR="${APP_DIR:-$HOME/Law_AI}"
HOST_PORT="${HOST_PORT:-80}"

echo "=== BharatLaw AI — AWS EC2 (ap-south-1) Setup ==="

# 1. Install Docker Engine + Compose plugin if missing
if ! command -v docker >/dev/null 2>&1; then
  sudo apt-get update -y
  sudo apt-get install -y docker.io docker-compose-v2 git openssl curl
  sudo systemctl enable --now docker
fi

# 2. Clone or update repository
if [[ ! -d "$APP_DIR/.git" ]]; then
  git clone "$REPO_URL" "$APP_DIR"
fi
cd "$APP_DIR"
git pull --ff-only

# 3. Prompt cleanly for rotated Neon Postgres URL + public domain/IP
read -r -s -p "Paste your ROTATED Neon DATABASE_URL (hidden): " DB_URL
echo
if [[ ! "$DB_URL" =~ ^postgres(ql)?:// ]]; then
  echo "ERROR: DATABASE_URL must start with postgresql:// or postgres://"
  exit 1
fi
DB_URL="${DB_URL//&channel_binding=require/}"
DB_URL="${DB_URL//channel_binding=require&/}"

read -r -p "Public URL (e.g. https://yourdomain.com or http://<EC2-PUBLIC-IP>): " PUBLIC_URL
PUBLIC_URL="${PUBLIC_URL%/}"
COOKIE_SECURE="false"
if [[ "$PUBLIC_URL" == https://* ]]; then
  COOKIE_SECURE="true"
fi

SECRET_KEY="$(openssl rand -hex 32)"
ENV_FILE="$(mktemp)"
trap 'rm -f "$ENV_FILE"' EXIT

cat <<EOF > "$ENV_FILE"
APP_NAME=BharatLaw AI
APP_MODE=online
APP_ENV=production
COOKIE_SECURE=${COOKIE_SECURE}
OBJECT_STORAGE_BACKEND=local
LOCAL_STORAGE_PATH=/app/data/local_storage
OFFLINE_DATA_DIR=/app/data/offline
INGESTION_RUN_SYNC=true
SECRET_KEY=${SECRET_KEY}
DATABASE_URL=${DB_URL}
PUBLIC_APP_URL=${PUBLIC_URL}
ALLOWED_ORIGINS=${PUBLIC_URL}
PORT=8000
EOF

# 4. Build single-origin container (website + /offline + /api/v1/*)
sudo docker build -f infra/docker/Dockerfile.online -t bharatlaw-ai:latest .
sudo docker rm -f bharatlaw-ai >/dev/null 2>&1 || true
sudo docker run -d \
  --name bharatlaw-ai \
  --restart unless-stopped \
  --env-file "$ENV_FILE" \
  -p "${HOST_PORT}:8000" \
  -v bharatlaw_local_storage:/app/data/local_storage \
  bharatlaw-ai:latest

rm -f "$ENV_FILE"

echo "Waiting for health check..."
sleep 6
curl -fsS "http://127.0.0.1:${HOST_PORT}/api/v1/health" && echo ""
echo ""
echo "=== LIVE (make sure EC2 Security Group allows TCP ${HOST_PORT} / 443) ==="
echo "Website:     ${PUBLIC_URL}/website"
echo "Offline Hub: ${PUBLIC_URL}/offline"
echo "Online App:  ${PUBLIC_URL}/assistant"
