#!/usr/bin/env bash
# 启动模型 API 转发服务 + 公网隧道
set -e
cd "$(dirname "$0")"

# 1. 转发服务
if ! pgrep -f '[p]ython3 -I server.py' > /dev/null; then
  echo "→ 启动转发服务 :8080"
  setsid nohup python3 -I server.py > server.log 2>&1 < /dev/null &
  sleep 2
else
  echo "→ 转发服务已在运行"
fi

# 2. 公网隧道
if ! pgrep -f '[c]loudflared tunnel' > /dev/null; then
  echo "→ 启动 Cloudflare 隧道"
  setsid nohup ./bin/cloudflared tunnel --url http://127.0.0.1:8080 \
    --no-autoupdate --protocol quic > tunnel.log 2>&1 < /dev/null &
  for i in $(seq 1 20); do
    sleep 3
    URL=$(grep -oE "https://[a-z0-9-]+\.trycloudflare\.com" tunnel.log | head -1 || true)
    [ -n "$URL" ] && break
  done
else
  echo "→ 隧道已在运行"
  URL=$(grep -oE "https://[a-z0-9-]+\.trycloudflare\.com" tunnel.log | head -1 || true)
fi

echo
echo "============================================"
echo " 公网地址: ${URL:-未获取到，查看 tunnel.log}"
echo " 访问令牌: $(cat token.txt)"
echo " 模型    : $(grep -oE '"model": "[^"]*"' server.log | head -1 | cut -d'"' -f4)"
echo "============================================"
echo
echo "OpenAI 兼容配置:"
echo "  base_url = ${URL:-<URL>}/v1"
echo "  api_key  = $(cat token.txt)"
echo "  model    = deepseek-v4.1-flash-1017"