#!/usr/bin/env bash
# 手动启动：转发服务 + 隧道（supervisor 未生效时兜底）
set -e
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
PORT="${PORT:-8080}"

if ! pgrep -f '[s]rc/server.py' > /dev/null; then
  echo "→ 启动转发服务 :$PORT"
  setsid nohup python3 -I src/server.py > server.log 2>&1 < /dev/null &
  sleep 2
else
  echo "→ 转发服务已在运行"
fi

if [ -x ./bin/cloudflared ] && [ -f .tunnel_token ]; then
  if ! pgrep -f '[c]loudflared tunnel' > /dev/null; then
    echo "→ 启动命名隧道"
    setsid nohup ./bin/cloudflared tunnel --no-autoupdate run --token "$(cat .tunnel_token)" > tunnel.log 2>&1 < /dev/null &
    sleep 5
  fi
fi

echo
echo "固定地址: $(cat fixed_domain.txt 2>/dev/null || echo '未配置')"
echo "访问令牌: $(cat token.txt)"
