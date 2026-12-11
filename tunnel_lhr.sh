#!/usr/bin/env bash
# localhost.run 隧道，断线自动重连
cd "$(dirname "$0")"
while true; do
  ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
      -o ServerAliveInterval=30 -o ServerAliveCountMax=3 \
      -o ExitOnForwardFailure=yes -T \
      -R 80:localhost:8080 nokey@localhost.run 2>&1
  echo "[$(date '+%F %T')] tunnel disconnected, reconnecting in 10s ..."
  sleep 10
done
