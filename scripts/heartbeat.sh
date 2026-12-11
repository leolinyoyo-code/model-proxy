#!/usr/bin/env bash
# 心跳：定期探活本地服务与公网域名，保持链路活跃
# 用法: ./scripts/heartbeat.sh [间隔秒数，默认600]
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
LOG="$ROOT/heartbeat.log"
INTERVAL="${1:-600}"
PORT="${PORT:-8080}"
DOMAIN_FILE="$ROOT/fixed_domain.txt"

while true; do
  ts=$(date '+%F %T')
  local_code=$(curl -s -o /dev/null -w "%{http_code}" -m 10 "http://127.0.0.1:$PORT/health" 2>/dev/null || echo 000)
  if [ -f "$DOMAIN_FILE" ]; then
    domain=$(cat "$DOMAIN_FILE")
    pub_code=$(curl -s -o /dev/null -w "%{http_code}" -m 20 "$domain/health" 2>/dev/null || echo 000)
  else
    pub_code="skip"
  fi
  echo "$ts local=$local_code public=$pub_code" >> "$LOG"
  tail -n 500 "$LOG" > "$LOG.tmp" 2>/dev/null && mv "$LOG.tmp" "$LOG"
  [ "$local_code" != "200" ] && echo "$ts WARN local service unhealthy" >&2
  sleep "$INTERVAL"
done
