#!/bin/bash
# 一次性安装本地语义检索服务：建 venv → 装依赖 → 下模型 → 建索引 → 起服务
#
#   ./setup.sh
#
# 可选环境变量：
#   HF_MIRROR=https://hf-mirror.com     模型下载镜像（直连 huggingface.co 不通时用默认值即可）
#   MODEL_REPO=Xenova/bge-small-zh-v1.5 ONNX 模型来源仓库
#   PIP_INDEX=https://pypi.org/simple   pip 源（国内可换 https://mirrors.aliyun.com/pypi/simple）
set -e
cd "$(dirname "$0")"

PORT="${EMBED_PORT:-8799}"
MIRROR="${HF_MIRROR:-https://hf-mirror.com}"
MODEL_REPO="${MODEL_REPO:-Xenova/bge-small-zh-v1.5}"
MODEL_DIR="models/bge-small-zh-v1.5"
PIP_ARGS=(-q)
[ -n "$PIP_INDEX" ] && PIP_ARGS+=(-i "$PIP_INDEX")

echo "==> [1/5] 创建虚拟环境"
[ -d venv ] || python3 -m venv venv
./venv/bin/pip install "${PIP_ARGS[@]}" -U pip

echo "==> [2/5] 安装依赖"
./venv/bin/pip install "${PIP_ARGS[@]}" -r requirements.txt

echo "==> [3/5] 下载模型（$MODEL_REPO，约 120MB）"
mkdir -p "$MODEL_DIR/onnx"
get() {  # get <仓库内路径>
  local rel="$1"
  [ -s "$MODEL_DIR/$rel" ] && { echo "    已有 $rel"; return; }
  echo "    下载 $rel"
  curl -fL --retry 3 --retry-delay 2 -o "$MODEL_DIR/$rel" "$MIRROR/$MODEL_REPO/resolve/main/$rel"
}
get config.json
get tokenizer.json
get tokenizer_config.json
get special_tokens_map.json
get onnx/model.onnx              # fp32，95MB（默认）
get onnx/model_quantized.onnx    # int8，24MB（EMBED_VARIANT=int8 时用，内存紧张可只留这个）

echo "==> [4/5] 启动服务"
./start.sh
for i in $(seq 1 60); do
  curl -sS -m 2 "http://127.0.0.1:${PORT}/health" >/dev/null 2>&1 && break
  sleep 0.5
done
curl -sS "http://127.0.0.1:${PORT}/health" >/dev/null 2>&1 || { echo "服务没起来，看 logs/embed.log"; exit 1; }

echo "==> [5/5] 构建词库索引（15401 条 key，两种模式各一遍，约 2 分钟）"
./venv/bin/python build_index.py

echo "==> 重启服务让索引生效"
./stop.sh
./start.sh
sleep 2
./venv/bin/python test_embed.py "$PORT" | head -20

echo
echo "完成。自检一次检索："
curl -sS -X POST "http://127.0.0.1:${PORT}/search" \
  -H 'Content-Type: application/json' \
  -d '{"text":"今天好累啊","k":3,"min":0.65,"per_key":3}' | head -c 800
echo
