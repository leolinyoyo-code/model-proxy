#!/usr/bin/env bash
# 加载 .env 并启动转发服务（供 supervisor 调用）
set -e
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
set -a
. ./.env
set +a
exec python3 -I src/server.py
