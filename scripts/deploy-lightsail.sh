#!/usr/bin/env bash
# Usage: DEPLOY_HOST=... DEPLOY_USER=... scripts/deploy-lightsail.sh <api|web>
# The server needs Docker and $DEPLOY_PATH/<service>.env (created by hand, never committed).
# Containers listen on 127.0.0.1 only; put a TLS reverse proxy in front.
set -euo pipefail

SERVICE="${1:-}"
[[ "$SERVICE" == "api" || "$SERVICE" == "web" ]] || { echo "usage: $0 <api|web>" >&2; exit 2; }
: "${DEPLOY_HOST:?set DEPLOY_HOST}" "${DEPLOY_USER:?set DEPLOY_USER}"
DEPLOY_PATH="${DEPLOY_PATH:-/opt/vyaparsarthii-enterprise}"
[[ "$DEPLOY_PATH" =~ ^/[A-Za-z0-9._/-]+$ ]] || { echo "invalid DEPLOY_PATH" >&2; exit 2; }

# Hard block: the landing page and the mill product must never be deployed over.
# This only checks names. If you pass an IP address, confirm it is not one of those servers.
case "${DEPLOY_HOST,,}" in
  vyaparsarthii.com|www.vyaparsarthii.com|mill.vyaparsarthii.com|*.mill.vyaparsarthii.com)
    echo "refusing to deploy to protected host $DEPLOY_HOST" >&2; exit 1 ;;
esac

if [[ "$SERVICE" == "web" ]]; then : "${NEXT_PUBLIC_API_URL:?set NEXT_PUBLIC_API_URL (baked in at build time)}"; fi

cd "$(dirname "$0")/.."
[[ -z "$(git status --porcelain)" ]] || { echo "commit your changes first; only HEAD is deployed" >&2; exit 1; }
REV="$(git rev-parse --short HEAD)"
TARGET="$DEPLOY_USER@$DEPLOY_HOST"
RELEASE="$DEPLOY_PATH/releases/$REV"

ssh "$TARGET" "test -f '$DEPLOY_PATH/$SERVICE.env' && mkdir -p '$RELEASE'"
git archive --format=tar HEAD | ssh "$TARGET" "tar -xf - -C '$RELEASE'"

IMAGE="vs-enterprise-$SERVICE"
if [[ "$SERVICE" == "api" ]]; then
  ssh "$TARGET" "docker build -t $IMAGE:$REV '$RELEASE/apps/api' &&
    docker run --rm --env-file '$DEPLOY_PATH/api.env' $IMAGE:$REV alembic upgrade head"
  PORT=8000
else
  ssh "$TARGET" "docker build -t $IMAGE:$REV --build-arg NEXT_PUBLIC_API_URL='$NEXT_PUBLIC_API_URL' -f '$RELEASE/apps/web/Dockerfile' '$RELEASE'"
  PORT=3000
fi
ssh "$TARGET" "docker rm -f $IMAGE >/dev/null 2>&1 || true;
  docker run -d --name $IMAGE --restart unless-stopped --env-file '$DEPLOY_PATH/$SERVICE.env' -p 127.0.0.1:$PORT:$PORT $IMAGE:$REV"
echo "deployed $SERVICE $REV to $DEPLOY_HOST"
