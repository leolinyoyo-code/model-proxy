#!/usr/bin/env bash
# 持续把隧道最新公网 URL 写入 current_url.txt（支持 cloudflare / localhost.run）
cd "$(dirname "$0")"
LOG="${1:-/app/logs/model-tunnel.out.log}"
while true; do
  u=$(grep -aoE "https://[a-zA-Z0-9.-]+\.(trycloudflare\.com|lhr\.life)" "$LOG" 2>/dev/null | tail -1)
  if [ -n "$u" ] && [ "$u" != "$(cat current_url.txt 2>/dev/null)" ]; then
    echo "$u" > current_url.txt
    echo "[$(date '+%F %T')] url updated: $u"
  fi
  sleep 5
done
