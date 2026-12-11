#!/usr/bin/env bash
# Cloudflare 命名隧道，使用 dashboard 管理的远端配置
cd "$(dirname "$0")"
while true; do
  ./bin/cloudflared tunnel --no-autoupdate run --token "$(cat .tunnel_token)"
  echo "[$(date '+%F %T')] named tunnel exited, reconnecting in 15s ..."
  sleep 15
done
