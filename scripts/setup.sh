#!/usr/bin/env bash
# 注册/重新注册 supervisor 配置（幂等），路径自动展开
set -e
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

mkdir -p "$ROOT/logs"
sed "s|__ROOT__|$ROOT|g" deploy/model-proxy.supervisor.conf > /etc/supervisor/conf.d/model-proxy.conf
supervisorctl -c /etc/supervisor/supervisord.conf reread
supervisorctl -c /etc/supervisor/supervisord.conf update
sleep 5
supervisorctl -c /etc/supervisor/supervisord.conf status | grep model-
echo
echo "固定地址: $(cat fixed_domain.txt 2>/dev/null || echo '未配置')"
