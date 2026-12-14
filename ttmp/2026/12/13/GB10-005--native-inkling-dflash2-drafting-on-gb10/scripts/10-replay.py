#!/usr/bin/env python3
"""On the Spark, independently check DFlash2 inputs, attention and corrected greedy picks.
Use the model files as data. No code from a model repository is imported.
"""
from pathlib import Path
import hashlib
import json
import sys
import numpy as np


def load_weights(path):
    with path.open("rb") as f:
        size = int.from_bytes(f.read(8), "little")
        assert size + 8 <= path.stat().st_size
        info = json.loads(f.read(size))
    def fetch(key, rows=None):
        w = info[key]
        lo, hi = w["data_offsets"]
        assert w["dtype"] == "BF16" and (hi-lo) == 2*np.prod(w["shape"])
        data = np.memmap(path, dtype="<u2", mode="r", offset=8+size+lo, shape=tuple(w["shape"]))
        return bf(data if rows is None else data[rows])
    return fetch


def bf(x):
    return (x.astype("<u4") << 16).view("<f4")


def norm(x, weight):
    return x / np.sqrt(np.mean(x*x, axis=-1, keepdims=True) + np.float32(1e-6)) * weight


def bfround(x):
    bits = x.astype("<f4").view("<u4")
    return ((bits + 32767 + ((bits >> 16) & 1)) & np.uint32(0xffff0000)).view("<f4")


def compare(name, observed, expected):
    o, e = observed.astype("float64").ravel(), expected.astype("float64").ravel()
    print(name, "cosine", np.dot(o, e) / (np.linalg.norm(o)*np.linalg.norm(e)),
          "rms_error", np.sqrt(np.mean((o-e)**2)), "max_error", np.max(abs(o-e)),
          "unequal", int((o != e).sum()), "of", o.size)
    assert np.isfinite(o).all() and np.isfinite(e).all()


def replay(base, normalized):
    def read(name, shape):
        return bf(np.fromfile(base / (name+".bin"), "<u2").reshape(shape))
    header = np.fromfile(base / "io.bin", "<i4")
    pos, mtp, anchor = header[:3]
    assert pos == mtp == 45 and anchor == 12
    tokens = np.array([anchor]+[200056]*7)
    x = target("model.llm.embed.weight", tokens)
    scaled = bfround(norm(x, target("model.llm.embed_norm.weight")))
    actual = read("0_embed_res", (8, 2304))
    print("VARIANT", base.name, "normalized", normalized, "input_rms", np.sqrt(np.mean(actual**2)))
    compare("raw", actual, x)
    compare("norm", actual, scaled)
    assert np.array_equal(actual, scaled if normalized else x)
    taps = read("taps", (pos, 4*2304))
    ctx = read("ctx", (pos, 2304))
    print("tap_rms", np.sqrt(np.mean(taps.reshape(pos,4,-1)**2, axis=(0,2))).tolist())
    # Full-precision reference applied to the captured features. The actual path has FP8 weights.
    ref = norm(taps @ draft("fc.weight").T, draft("hidden_norm.weight"))
    compare("fc", ctx, ref)
    cos, sin = np.cos, np.sin
    # Query vectors are captured before normalization and RoPE. K and V are captured after.
    for layer in range(5):
        q = read(f"{layer}_proj_q", (8,32,128))
        q = norm(q, draft(f"layers.{layer}.self_attn.q_norm.weight"))
        phase = (np.arange(pos, pos+8, dtype="f4")[:, None, None]
                 * (np.float32(10000.) ** (-np.arange(64,dtype="f4") / 64)))
        a, b = np.split(q,2,axis=-1)
        q = bfround(np.concatenate([a*cos(phase) - b*sin(phase), b*cos(phase)+a*sin(phase)], axis=2))
        q = q.reshape(8,8,4,128)
        k, v = (np.concatenate([read(f"{layer}_{key}ctx", (pos,8,128)),
                                 read(f"{layer}_att_{key}_noise", (8,8,128))]) for key in ("k","v"))
        dot = np.einsum("thgd,shd->thgs",q,k) / np.sqrt(np.float32(128))
        weights = np.exp(dot - dot.max(axis=-1,keepdims=True))
        weights /= weights.sum(axis=-1,keepdims=True)
        expected = bfround(np.einsum("thgs,shd->thgd",weights,v))
        compare(f"attention{layer}", read(f"{layer}_att_attn_out", (8,8,4,128)), expected)
    logits = np.fromfile(base / "logits.bin", "<f4").reshape(7,201024)[:,:200058]
    ids = np.fromfile(base / "top_ids.bin", "<i4").reshape(7,16)
    vals = np.fromfile(base / "top_vals.bin", "<f4").reshape(7,16)
    h = read("sel_h", (7,256))
    assert np.isfinite(logits).all()
    for step in range(7):
        row = logits[step]
        assert (np.argsort(-row, kind="stable")[:16] == ids[step]).all()
        assert (vals[step] == row[ids[step]]).all()
    print("TOP16", "all 112 IDs and values agree", ids[:,0].tolist())
    path, confidence = [int(anchor)], []
    for step in range(7):
        pred = draft("candidate_selector.predecessor_codebook", path[-1])
        succ = draft("candidate_selector.successor_codebook", ids[step])
        score = vals[step] + succ @ (pred*h[step])
        score = 30 * np.tanh(score / 30)
        path.append(int(ids[step, score.argmax()]))
        confidence.append(1/np.exp(score-score.max()).sum())
    print("predictions",path,"CPU probabilities",confidence)
    print("GPU probabilities",header.view("<f4")[34:41].tolist())
    assert (header[2:10] == path).all()
    compare("probabilities",header.view("<f4")[34:41],np.array(confidence))
    print("selected path agrees")
    return taps, ctx


target = load_weights(Path("/home/manuel/data/inkling/models/Inkling-2-Mini/model-00001-of-00001.safetensors"))
draft = load_weights(Path("df2/model.safetensors"))
print("NumPy",np.__version__)
raw = replay(Path("trace-fast"), False)
corrected = replay(Path("trace-norm"), True)
for name, a, b in zip(["taps", "context"], raw, corrected):
    assert np.array_equal(a,b)
    print(name,"exactly equal in raw and corrected trials",hashlib.sha256(a.tobytes()).hexdigest())
