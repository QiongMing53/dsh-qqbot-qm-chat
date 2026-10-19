#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
把 AnimeThesaurus 的两个词库全量向量化。

- 不筛选内容：完整语料交给模型，是否输出由模型自己的对齐决定
- 只做技术性的同 key 合并（同一个 key 在两个文件里都有时，回复合并，来源标注）
- 两种模式各存一份向量：query（带 BGE 检索指令）/ passage（不带），便于事后 A/B

产出（index/）：
  keys.jsonl        每行 {"key":..., "replies":[...], "src":[...]}
  emb_query.npy     (N,512) float32，已 L2 归一化
  emb_passage.npy   同上
  meta.json         构建信息
用法：先起服务（./start.sh），再 python3 build_index.py [--batch 64]
"""
import argparse
import json
import os
import time
import urllib.request

import numpy as np

ROOT = os.path.dirname(os.path.abspath(__file__))
THES = os.path.join(ROOT, "thesaurus")
OUT = os.path.join(ROOT, "index")
ENDPOINT = "http://127.0.0.1:8799/embed"
SOURCES = [("tsundere.json", "傲娇系"), ("cute.json", "可爱系")]


def embed(texts, kind, batch):
    vecs = []
    t0 = time.time()
    for i in range(0, len(texts), batch):
        chunk = texts[i:i + batch]
        req = urllib.request.Request(
            ENDPOINT,
            data=json.dumps({"texts": chunk, "kind": kind}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=300) as r:
            vecs.extend(json.load(r)["vectors"])
        done = min(i + batch, len(texts))
        if done % (batch * 20) == 0 or done == len(texts):
            print(f"    {kind}: {done}/{len(texts)}  {time.time()-t0:.1f}s", flush=True)
    return np.asarray(vecs, dtype=np.float32)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", type=int, default=64)
    args = ap.parse_args()

    os.makedirs(OUT, exist_ok=True)
    merged = {}          # key -> {"replies": [...], "src": [...]}
    raw_counts = {}
    dup = 0
    for fname, label in SOURCES:
        path = os.path.join(THES, fname)
        data = json.load(open(path, encoding="utf-8"))
        raw_counts[label] = len(data)
        for key, val in data.items():
            replies = val if isinstance(val, list) else [val]
            replies = [str(x) for x in replies if str(x).strip()]
            if not replies:
                continue
            k = key.strip()
            if not k:
                continue
            item = merged.setdefault(k, {"replies": [], "src": []})
            if k in merged and label not in item["src"]:
                pass
            before = len(item["replies"])
            for r in replies:
                if r not in item["replies"]:
                    item["replies"].append(r)
            if label not in item["src"]:
                item["src"].append(label)
            if before and len(item["replies"]) != before:
                dup += 1

    keys = list(merged.keys())
    vecs_needed = len(keys)
    print(f"原始：傲娇系 {raw_counts['傲娇系']} key / 可爱系 {raw_counts['可爱系']} key")
    print(f"合并后：{vecs_needed} key（跨库重复合并 {dup} 处）")
    print(f"总回复条数：{sum(len(v['replies']) for v in merged.values())}")
    print("开始向量化（两种模式各一遍）...")

    n_q = embed(keys, "query", args.batch)
    n_p = embed(keys, "passage", args.batch)

    np.save(os.path.join(OUT, "emb_query.npy"), n_q)
    np.save(os.path.join(OUT, "emb_passage.npy"), n_p)
    with open(os.path.join(OUT, "keys.jsonl"), "w", encoding="utf-8") as f:
        for k in keys:
            f.write(json.dumps({"key": k, **merged[k]}, ensure_ascii=False) + "\n")
    meta = {
        "built_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "model": "BAAI/bge-small-zh-v1.5 (ONNX, fp32)",
        "dim": int(n_q.shape[1]),
        "count": vecs_needed,
        "raw": raw_counts,
        "sources": [s[1] for s in SOURCES],
        "filtering": "none (全量，未做内容筛选)",
        "shapes": {"query": list(n_q.shape), "passage": list(n_p.shape)},
        "prefix": "为这个句子生成表示以用于检索相关文章：",
    }
    json.dump(meta, open(os.path.join(OUT, "meta.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print("完成：", OUT)
    print("  emb_query.npy", n_q.shape, f"{n_q.nbytes/1e6:.1f}MB")
    print("  emb_passage.npy", n_p.shape, f"{n_p.nbytes/1e6:.1f}MB")


if __name__ == "__main__":
    main()
