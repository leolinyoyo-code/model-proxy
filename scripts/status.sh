#!/usr/bin/env bash
# 查看进程、地址与健康状态
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
PORT="${PORT:-8080}"

echo "===== 进程状态 ====="
supervisorctl -c /etc/supervisor/supervisord.conf status 2>/dev/null | grep model- || echo "未在 supervisor 中注册"
echo
echo "===== 公网地址 ====="
[ -f fixed_domain.txt ] && echo "  固定: $(cat fixed_domain.txt)"
[ -f current_url.txt ] && echo "  临时: $(cat current_url.txt)"
echo
echo "===== 访问令牌 ====="
echo "  $(cat token.txt 2>/dev/null || echo '未生成')"
echo
echo "===== 健康检查 ====="
curl -sS -m 8 "http://127.0.0.1:$PORT/health" || echo "本地服务无响应"
echo
[ -f fixed_domain.txt ] && curl -sS -m 15 "$(cat fixed_domain.txt)/health"
echo
