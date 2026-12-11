#!/usr/bin/env bash
# 停止转发服务与隧道
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
pkill -f '[s]rc/server.py'      && echo "→ 转发服务已停止" || echo "→ 转发服务未运行"
pkill -f '[c]loudflared tunnel' && echo "→ Cloudflare 隧道已停止" || true
pkill -f '[n]okey@localhost.run' && echo "→ localhost.run 隧道已停止" || true
