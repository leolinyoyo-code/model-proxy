#!/usr/bin/env bash
# Cloudflare 命名隧道（固定域名），断线自动重连
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
while true; do
  ./bin/cloudflared tunnel --no-autoupdate run --token "$(cat .tunnel_token)"
  echo "[$(date '+%F %T')] named tunnel exited, reconnecting in 15s ..."
  sleep 15
done
