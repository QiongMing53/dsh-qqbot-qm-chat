#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
bge-small-zh-v1.5 本地 embedding 服务（ONNX Runtime，CPU）
只监听 127.0.0.1，供 bot 做「语义检索词库台词」用。

接口：
  GET  /health                  -> 状态 / 维度 / RSS / 模型信息
  POST /embed   {"texts":[...], "kind":"query"|"passage"}
                                -> {"vectors":[[...]], "dim":512, "ms":..}
  GET  /sim?a=..&b=..           -> {"cos":0.83}  （调试用）

环境变量（都有默认值）：
  EMBED_PORT=8799  EMBED_HOST=127.0.0.1
  EMBED_VARIANT=fp32|int8       默认 fp32（模型 95MB）；int8 是 24MB 量化版
  EMBED_MODEL_DIR=<脚本目录>/models/bge-small-zh-v1.5
  EMBED_MAXLEN=128              截断长度（群聊短句足够）
  EMBED_THREADS=1               onnxruntime 线程数
  EMBED_QUERY_PREFIX=为这个句子生成表示以用于检索相关文章：
"""
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

HOST = os.environ.get("EMBED_HOST", "127.0.0.1")
PORT = int(os.environ.get("EMBED_PORT", "8799"))
VARIANT = os.environ.get("EMBED_VARIANT", "fp32")
MODEL_DIR = os.environ.get("EMBED_MODEL_DIR",
                         os.path.join(os.path.dirname(os.path.abspath(__file__)), "models", "bge-small-zh-v1.5"))
MAXLEN = int(os.environ.get("EMBED_MAXLEN", "128"))
THREADS = int(os.environ.get("EMBED_THREADS", "1"))
QUERY_PREFIX = os.environ.get("EMBED_QUERY_PREFIX", "为这个句子生成表示以用于检索相关文章：")

MODEL_FILE = "onnx/model.onnx" if VARIANT == "fp32" else "onnx/model_quantized.onnx"

_lock = threading.Lock()
_stats = {"requests": 0, "texts": 0, "total_ms": 0.0, "max_ms": 0.0, "errors": 0}


def rss_mb():
    try:
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return round(int(line.split()[1]) / 1024, 1)
    except Exception:
        pass
    return None


class Embedder:
    def __init__(self):
        t0 = time.time()
        path = os.path.join(MODEL_DIR, MODEL_FILE)
        so = ort.SessionOptions()
        so.intra_op_num_threads = THREADS
        so.inter_op_num_threads = 1
        so.log_severity_level = 3
        self.sess = ort.InferenceSession(path, sess_options=so, providers=["CPUExecutionProvider"])
        self.inputs = {i.name for i in self.sess.get_inputs()}
        self.outputs = [o.name for o in self.sess.get_outputs()]
        self.tok = Tokenizer.from_file(os.path.join(MODEL_DIR, "tokenizer.json"))
        self.tok.enable_truncation(max_length=MAXLEN)
        self.tok.enable_padding()
        self.dim = None
        self.loaded_ms = round((time.time() - t0) * 1000, 1)
        # 预热：跑一次，把内存分配和 kernel 选择都做掉
        v = self.encode(["你好"], kind="passage")
        self.dim = int(v.shape[1])

    def encode(self, texts, kind="passage"):
        if kind == "query" and QUERY_PREFIX:
            texts = [QUERY_PREFIX + t for t in texts]
        encs = self.tok.encode_batch(texts)
        feed = {
            "input_ids": np.array([e.ids for e in encs], dtype=np.int64),
            "attention_mask": np.array([e.attention_mask for e in encs], dtype=np.int64),
        }
        if "token_type_ids" in self.inputs:
            feed["token_type_ids"] = np.array([e.type_ids for e in encs], dtype=np.int64)
        feed = {k: v for k, v in feed.items() if k in self.inputs}
        out = self.sess.run(None, feed)
        name = self.outputs[0]
        arr = out[0]
        if name == "last_hidden_state" or arr.ndim == 3:
            vecs = arr[:, 0]          # BGE 用 CLS pooling
        else:
            vecs = arr                 # 图里已带 pooling
        norm = np.linalg.norm(vecs, axis=1, keepdims=True)
        norm[norm == 0] = 1e-9
        return (vecs / norm).astype(np.float32)


EMB = Embedder()

# ── 词库索引（全量 key，不做内容筛选）──
IDX_DIR = os.environ.get("EMBED_INDEX_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "index"))
IDX_VECS = None
IDX_KEYS = None
IDX_META = {}


def load_index():
    global IDX_VECS, IDX_KEYS, IDX_META
    try:
        import numpy as _np
        vecs = _np.load(os.path.join(IDX_DIR, "emb_query.npy"))
        keys = [json.loads(l) for l in open(os.path.join(IDX_DIR, "keys.jsonl"), encoding="utf-8")]
        if vecs.shape[0] != len(keys):
            print(f"[index] 向量数 {vecs.shape[0]} 与 key 数 {len(keys)} 不一致，放弃加载")
            return
        IDX_VECS, IDX_KEYS = vecs, keys
        try:
            IDX_META = json.load(open(os.path.join(IDX_DIR, "meta.json"), encoding="utf-8"))
        except Exception:
            IDX_META = {}
        print(f"[index] 已加载词库 {vecs.shape[0]} 条 / {vecs.shape[1]} 维（{vecs.nbytes/1e6:.1f}MB，未筛选）")
    except Exception as e:
        print(f"[index] 未加载（{type(e).__name__}: {e}）—— /search 将不可用")


def search(text, k=3, min_score=0.65, per_key=5):
    """返回 [(score, key_entry, replies)]；replies ≤ per_key（多于 per_key 时随机取样）"""
    import random
    q = EMB.encode([text], kind="query")[0]
    sims = IDX_VECS @ q
    order = np.argsort(-sims)
    hits, pool = [], 0
    for i in order:
        s = float(sims[i])
        if s < min_score:
            break
        pool += 1
        if len(hits) >= k:
            continue
        item = IDX_KEYS[i]
        reps = item["replies"]
        if len(reps) > per_key:
            idx = sorted(random.sample(range(len(reps)), per_key))
            reps = [reps[j] for j in idx]
        hits.append({"score": round(s, 4), "key": item["key"], "src": item.get("src", []), "replies": reps})
    return hits, pool


load_index()



def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):        # 静音默认访问日志
        pass

    def _send(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/health":
            return self._send({
                "ok": True, "variant": VARIANT, "model": MODEL_FILE, "dim": EMB.dim,
                "maxlen": MAXLEN, "threads": THREADS, "query_prefix": bool(QUERY_PREFIX),
                "loaded_ms": EMB.loaded_ms, "rss_mb": rss_mb(),
                "inputs": sorted(EMB.inputs), "outputs": EMB.outputs, "stats": _stats,
                "index": {
                    "loaded": IDX_VECS is not None,
                    "count": 0 if IDX_VECS is None else int(IDX_VECS.shape[0]),
                    "built_at": IDX_META.get("built_at"),
                    "filtering": IDX_META.get("filtering"),
                },
            })
        if u.path == "/sim":
            q = parse_qs(u.query)
            a, b = q.get("a", [""])[0], q.get("b", [""])[0]
            if not a or not b:
                return self._send({"error": "need a & b"}, 400)
            v = EMB.encode([a, b], kind="passage")
            return self._send({"cos": float(np.dot(v[0], v[1]))})
        return self._send({"error": "not found"}, 404)

    def do_POST(self):
        u = urlparse(self.path)
        if u.path == "/search":
            try:
                n = int(self.headers.get("Content-Length", "0"))
                req = json.loads(self.rfile.read(n) or b"{}")
                text = str(req.get("text", "")).strip()
                if not text:
                    return self._send({"error": "text required"}, 400)
                if IDX_VECS is None:
                    return self._send({"error": "index not loaded"}, 503)
                k = int(req.get("k", 3))
                min_score = float(req.get("min", 0.65))
                per_key = int(req.get("per_key", 5))
                t0 = time.time()
                with _lock:
                    hits, pool = search(text, k=k, min_score=min_score, per_key=per_key)
                ms = (time.time() - t0) * 1000
                _stats["requests"] += 1
                _stats["total_ms"] += ms
                _stats["max_ms"] = max(_stats["max_ms"], ms)
                return self._send({
                    "hits": hits, "pool": pool, "k": k, "min": min_score,
                    "per_key": per_key, "lines": sum(len(h["replies"]) for h in hits),
                    "ms": round(ms, 1),
                })
            except Exception as e:
                _stats["errors"] += 1
                log(f"ERROR /search {type(e).__name__}: {e}")
                return self._send({"error": f"{type(e).__name__}: {e}"}, 500)
        if u.path != "/embed":
            return self._send({"error": "not found"}, 404)
        try:
            n = int(self.headers.get("Content-Length", "0"))
            req = json.loads(self.rfile.read(n) or b"{}")
            texts = req.get("texts") or []
            kind = req.get("kind", "passage")
            if not isinstance(texts, list) or not texts:
                return self._send({"error": "texts must be a non-empty list"}, 400)
            texts = [str(t) for t in texts]
            t0 = time.time()
            with _lock:
                vecs = EMB.encode(texts, kind=kind)
            ms = (time.time() - t0) * 1000
            _stats["requests"] += 1
            _stats["texts"] += len(texts)
            _stats["total_ms"] += ms
            _stats["max_ms"] = max(_stats["max_ms"], ms)
            return self._send({
                "vectors": vecs.tolist(), "dim": int(vecs.shape[1]),
                "count": len(texts), "kind": kind, "ms": round(ms, 1),
            })
        except Exception as e:
            _stats["errors"] += 1
            log(f"ERROR {type(e).__name__}: {e}")
            return self._send({"error": f"{type(e).__name__}: {e}"}, 500)


if __name__ == "__main__":
    log(f"模型 {MODEL_FILE} 加载完成 {EMB.loaded_ms}ms  dim={EMB.dim}  RSS={rss_mb()}MB")
    srv = ThreadingHTTPServer((HOST, PORT), Handler)
    log(f"监听 http://{HOST}:{PORT}/  （/health /embed /sim）")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        log("退出")
