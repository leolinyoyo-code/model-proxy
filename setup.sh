#!/usr/bin/env bash
# 容器重启后重新注册 supervisor 配置（幂等）
set -e
cd "$(dirname "$0")"
cp ./model-proxy.supervisor.conf /etc/supervisor/conf.d/model-proxy.conf
supervisorctl -c /etc/supervisor/supervisord.conf reread
supervisorctl -c /etc/supervisor/supervisord.conf update
sleep 5
supervisorctl -c /etc/supervisor/supervisord.conf status | grep model-
echo
echo "固定地址: $(cat fixed_domain.txt)"
