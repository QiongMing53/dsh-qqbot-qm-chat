#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
词库语义检索（离线评估用）。

用法：
  python3 retrieve.py --mode query --k 3 "今天好累啊" "在吗"
  python3 retrieve.py --bench            # 跑一批仿真群消息，输出最大相似度分布（定阈值用）

检索逻辑：把输入当真·query 编码（带/不带 BGE 指令，两种模式各存了一份），
与全部词库 key 的向量做点积（向量都已 L2 归一化 → 点积即余弦），取 top-k。
"""
import argparse
import json
import os
import sys
import time
import urllib.request

import numpy as np

ROOT = os.path.dirname(os.path.abspath(__file__))
IDX = os.path.join(ROOT, "index")
ENDPOINT = "http://127.0.0.1:8799/embed"


def load(mode):
    vecs = np.load(os.path.join(IDX, f"emb_{mode}.npy"))
    keys = [json.loads(l) for l in open(os.path.join(IDX, "keys.jsonl"), encoding="utf-8")]
    return vecs, keys


def encode(text, kind):
    req = urllib.request.Request(
        ENDPOINT, data=json.dumps({"texts": [text], "kind": kind}).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        v = np.asarray(json.load(r)["vectors"], dtype=np.float32)
    return v[0]


def search(text, vecs, keys, kind, k=3):
    q = encode(text, kind)
    sims = vecs @ q
    order = np.argpartition(-sims, k)[:k]
    order = order[np.argsort(-sims[order])]
    return [(float(sims[i]), keys[i]) for i in order]


BENCH = [
    "今天好累啊", "在吗", "你会写代码吗", "我好无聊", "晚安", "你是AI吗",
    "吃饭了吗", "我好难过", "这游戏好玩吗", "摸摸头", "你怎么这么可爱",
    "给我讲个笑话", "你多大了", "别理我", "睡了吗", "我喜欢你", "你叫什么名字",
    "我好饿", "上班摸鱼中", "谢谢", "哈哈哈", "草", "？", "帮我个忙", "夸夸我",
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("texts", nargs="*")
    ap.add_argument("--mode", default="query", choices=["query", "passage"])
    ap.add_argument("--k", type=int, default=3)
    ap.add_argument("--bench", action="store_true")
    ap.add_argument("--min", type=float, default=0.0)
    args = ap.parse_args()

    vecs, keys = load(args.mode)
    kind = args.mode

    if args.bench:
        print(f"模式={args.mode}  语料={len(keys)} 条\n")
        maxes = []
        t0 = time.time()
        for t in BENCH:
            hits = search(t, vecs, keys, kind, k=3)
            maxes.append(hits[0][0])
            print(f"「{t}」")
            for s, item in hits:
                if s < args.min:
                    continue
                rep = (item["replies"][0] if item["replies"] else "")[:32]
                print(f"   {s:.3f}  key={item['key'][:20]:22s} → {rep}")
        dt = (time.time() - t0) / len(BENCH) * 1000
        mx = np.array(maxes)
        print(f"\n最大相似度：min={mx.min():.3f} 中位={np.median(mx):.3f} 均值={mx.mean():.3f} max={mx.max():.3f}")
        for th in (0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8):
            print(f"   ≥{th:.2f}: {(mx >= th).sum()}/{len(mx)} 条会命中")
        print(f"平均单次检索耗时（含 HTTP 编码）：{dt:.1f} ms")
        return

    for t in args.texts:
        for s, item in search(t, vecs, keys, kind, k=args.k):
            reps = " | ".join(item["replies"][:3])
            print(f"{s:.3f}  {t!r} → key={item['key']!r} {item['src']} → {reps}")


if __name__ == "__main__":
    main()
