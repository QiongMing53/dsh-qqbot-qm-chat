#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""embedding 服务自检：正确性 / 延迟 / 内存。用法：python3 test_embed.py [端口]"""
import json
import sys
import time
import urllib.request

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8799
BASE = f"http://127.0.0.1:{PORT}"


def get(path):
    with urllib.request.urlopen(BASE + path, timeout=60) as r:
        return json.load(r)


def post(path, obj):
    req = urllib.request.Request(BASE + path, data=json.dumps(obj).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)


def sim(a, b, kind="passage"):
    r = post("/embed", {"texts": [a, b], "kind": kind})
    va, vb = r["vectors"]
    return sum(x * y for x, y in zip(va, vb))


h = get("/health")
print(f"健康检查: variant={h['variant']} dim={h['dim']} maxlen={h['maxlen']} "
      f"线程={h['threads']} 加载={h['loaded_ms']}ms RSS={h['rss_mb']}MB")
print(f"ONNX inputs={h['inputs']} outputs={h['outputs']}")
print()

pairs_pos = [("今天好累", "好累啊"), ("在吗", "在的"), ("你是AI吗", "你猜"),
             ("晚安", "晚安啦"), ("陪我聊会儿", "陪我聊会儿嘛")]
pairs_neg = [("今天好累", "服务器机房温度监控"), ("在吗", "红烧肉的做法"),
             ("你是AI吗", "明天几点开会"), ("晚安", "硬盘读写速度")]
for kind in ("passage", "query"):
    print(f"--- kind={kind} ---")
    for a, b in pairs_pos:
        print(f"  正例 {sim(a,b,kind):+.3f}  「{a}」 vs 「{b}」")
    for a, b in pairs_neg:
        print(f"  负例 {sim(a,b,kind):+.3f}  「{a}」 vs 「{b}」")
    print()

print("--- 延迟 ---")
t0 = time.time()
for _ in range(10):
    post("/embed", {"texts": ["今天好累啊"]})
print(f"  单条 ×10: 平均 {(time.time()-t0)*100:.1f} ms/次")
batch = [f"群友说了一句测试话 {i}" for i in range(32)]
t0 = time.time()
r = post("/embed", {"texts": batch})
print(f"  批量 32 条: {r['ms']} ms（{r['ms']/32:.1f} ms/条）")
print()

h = get("/health")
print(f"结束状态: RSS={h['rss_mb']}MB stats={h['stats']}")
