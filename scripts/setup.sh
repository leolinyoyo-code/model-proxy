#!/usr/bin/env bash
# 注册/重新注册 supervisor 配置（幂等），确保所有进程处于 RUNNING
set -e
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
PROGS="model-proxy model-tunnel-named model-tunnel model-url-watcher model-heartbeat"

mkdir -p "$ROOT/logs"
sed "s|__ROOT__|$ROOT|g" deploy/model-proxy.supervisor.conf > /etc/supervisor/conf.d/model-proxy.conf
supervisorctl -c /etc/supervisor/supervisord.conf reread
supervisorctl -c /etc/supervisor/supervisord.conf update

# 逐个拉起；已运行的忽略错误
for p in $PROGS; do
  supervisorctl -c /etc/supervisor/supervisord.conf start "$p" >/dev/null 2>&1 || true
done

# 再检查一轮，补拉未 RUNNING 的
sleep 4
for p in $PROGS; do
  st=$(supervisorctl -c /etc/supervisor/supervisord.conf status "$p" 2>/dev/null | awk '{print $2}')
  if [ "$st" != "RUNNING" ]; then
    supervisorctl -c /etc/supervisor/supervisord.conf start "$p" >/dev/null 2>&1 || true
  fi
done

sleep 3
supervisorctl -c /etc/supervisor/supervisord.conf status | grep model- || true
echo
echo "固定地址: $(cat fixed_domain.txt 2>/dev/null || echo '未配置')"
