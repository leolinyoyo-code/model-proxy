#!/usr/bin/env bash
# 幂等服务恢复：容器重建后自动注册 supervisor 并拉起进程
# 可安全重复调用；服务健康时直接退出
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT" || exit 0
PORT="${PORT:-8080}"
LOG="$ROOT/logs/restore.log"
mkdir -p "$ROOT/logs"

# 已在运行则退出
if curl -sf -m 3 "http://127.0.0.1:$PORT/health" >/dev/null 2>&1; then
  exit 0
fi

echo "[$(date '+%F %T')] restore triggered" >> "$LOG"

# 确保 supervisord 在运行
if ! pgrep -x supervisord >/dev/null 2>&1; then
  echo "[$(date '+%F %T')] supervisord not running, starting" >> "$LOG"
  (supervisord -c /etc/supervisor/supervisord.conf >/dev/null 2>&1 &) || true
  sleep 3
fi

# 后台注册并拉起，避免阻塞调用方
nohup "$ROOT/scripts/setup.sh" >> "$LOG" 2>&1 &
disown 2>/dev/null || true
exit 0
