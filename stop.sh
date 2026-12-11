#!/usr/bin/env bash
# 停止转发服务与隧道
cd "$(dirname "$0")"
pkill -f '[p]ython3 -I server.py' && echo "→ 转发服务已停止" || echo "→ 转发服务未运行"
pkill -f '[c]loudflared tunnel' && echo "→ 隧道已停止" || echo "→ 隧道未运行"