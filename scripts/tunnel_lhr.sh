#!/usr/bin/env bash
# localhost.run 临时隧道，断线自动重连
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
PORT="${PORT:-8080}"
while true; do
  ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
      -o ServerAliveInterval=30 -o ServerAliveCountMax=3 \
      -o ExitOnForwardFailure=yes -T \
      -R 80:localhost:"$PORT" nokey@localhost.run 2>&1
  echo "[$(date '+%F %T')] tunnel disconnected, reconnecting in 10s ..."
  sleep 10
done
