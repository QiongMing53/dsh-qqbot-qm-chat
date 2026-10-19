#!/bin/bash
cd "$(dirname "$0")"
if [ -f embed.pid ]; then kill "$(cat embed.pid)" 2>/dev/null && echo "已停止 pid=$(cat embed.pid)"; rm -f embed.pid; fi
pkill -f "[e]mbed_server.py" 2>/dev/null && echo "（已清理残留进程）"
exit 0
