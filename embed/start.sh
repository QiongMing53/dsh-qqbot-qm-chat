#!/bin/bash
# 手动启动 embedding 服务（正常不需要：dsh profile 启动时会自动拉起，见 plugin-ext/embed-launcher.js）
cd "$(dirname "$0")"
PORT="${EMBED_PORT:-8799}"
if curl -sS -m 2 "http://127.0.0.1:${PORT}/health" >/dev/null 2>&1; then
  echo "embed 服务已在运行（重启：./stop.sh && ./start.sh）"; exit 0
fi
mkdir -p logs
nohup ./venv/bin/python embed_server.py >> logs/embed.log 2>&1 &
echo $! > embed.pid
echo "已启动 pid=$(cat embed.pid)，日志 logs/embed.log"
