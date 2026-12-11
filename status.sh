#!/usr/bin/env bash
# 查看服务、隧道、公网地址与健康状态
cd "$(dirname "$0")"
echo "===== 进程状态 ====="
supervisorctl -c /etc/supervisor/supervisord.conf status 2>/dev/null | grep model- || echo "未在 supervisor 中注册"
echo
echo "===== 固定域名（推荐） ====="
echo "  $(cat fixed_domain.txt 2>/dev/null || echo '无')"
echo
echo "===== 备用临时地址 ====="
echo "  $(cat current_url.txt 2>/dev/null || echo '无')"
echo
echo "===== 访问令牌 ====="
echo "  $(cat token.txt)"
echo
echo "===== 固定域名健康检查 ====="
F=$(cat fixed_domain.txt 2>/dev/null)
[ -n "$F" ] && curl -sS -m 15 "$F/health" || echo "无固定域名"
echo
echo "===== 本地健康检查 ====="
curl -sS -m 8 http://127.0.0.1:8080/health || echo "本地服务无响应"
echo
