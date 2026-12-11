#!/usr/bin/env bash
# 把隧道最新公网地址写入 current_url.txt
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
LOG="${1:-/app/logs/model-tunnel.out.log}"
while true; do
  u=$(grep -aoE "https://[a-zA-Z0-9.-]+\.(trycloudflare\.com|lhr\.life)" "$LOG" 2>/dev/null | tail -1)
  if [ -n "$u" ] && [ "$u" != "$(cat current_url.txt 2>/dev/null)" ]; then
    echo "$u" > current_url.txt
    echo "[$(date '+%F %T')] url updated: $u"
  fi
  sleep 5
done
