#!/usr/bin/env python3
"""Three-column template attack on simulated static-power traces.

At the attack point the round-1 logic has settled. Its linear layer computes
output bit j of word w as  y[j] ^ y[j+a_w] ^ y[j+b_w]  (rotation pairs
(19,28), (61,39), (1,6), (10,17), (7,41)), so cells there leak according to
three S-box columns at once. The per-column attack of eval/cpa.py averages
that away. This attack targets each of the 320 triples
{j, j+a_w, j+b_w} directly:

  hypothesis h = the 6 key bits of the triple (64 values)
  class c      = the 6 nonce bits of the triple (64 values)

Profiling, on a device with known random keys: for every triple, the mean
trace for each (h, c), after removing each profiling key's own mean (the
key-only leakage of the other columns would otherwise swamp a template
averaged over only a few keys per h). Attack: as in eval/cpa.py's distance
model, the observed class means are compared with each hypothesis's
template row, both centred; the smallest weighted squared distance wins.

Each column lies in 15 triples. A column's two key bits are chosen by adding,
over its triples, the best score of the hypotheses consistent with each of
its four key classes. Success is reported per column, exactly as in
eval/cpa.py, so the two attacks can be compared directly; per-triple and
full-key success are reported too.

    python3 eval/mc_attack.py results/raw/traces_whole_300ps.npz --noise 0 2000 \\
        --json results/mc/mc_300ps.json

The attack point (cycle 2 or 3) is taken from the trace file's settings. Only
cycle 2 has been run so far. Results and the exact commands: results/mc/.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "eval"))

from cpa import bootstrap_n, traces_for                      # noqa: E402
from netlist_eval import random_words, words_to_bits         # noqa: E402
from traces import load_assignments, make_core               # noqa: E402

ROT = ((19, 28), (61, 39), (1, 6), (10, 17), (7, 41))
TRIPLES = np.array([(j, (j + a) % 64, (j + b) % 64) for a, b in ROT for j in range(64)])   # (320, 3)
NT = len(TRIPLES)


def column_classes(w0, w1) -> np.ndarray:
    """Two words per execution -> per-column class 2*bit(w0) + bit(w1), (n, 64) int."""
    return 2 * words_to_bits(np.asarray(w0, np.uint64)).astype(np.int64) + words_to_bits(np.asarray(w1, np.uint64))


def triple_classes(col_cls: np.ndarray) -> np.ndarray:
    """(n, 64) column classes -> (n, 320) triple classes in 0..63."""
    c = col_cls[:, TRIPLES]                                    # (n, 320, 3)
    return c[..., 0] * 16 + c[..., 1] * 4 + c[..., 2]


def learn_templates(core, fidxs, keys, nonces, seed, chunk=8192, log=print, point="primary"):
    """Templates (A, 320, 64 h, 64 c) from a profiling device with random keys."""
    A = len(fidxs)
    rng = np.random.default_rng(seed)
    k0s, k1s = random_words(rng, keys), random_words(rng, keys)
    sums = np.zeros((A, NT * 4096))
    counts = np.zeros(NT * 4096)
    cols = np.arange(len(core.instances))
    base = (np.arange(NT) * 4096)[None, :]
    t0 = time.time()
    for k in range(keys):
        n0, n1 = random_words(rng, nonces), random_words(rng, nonces)
        L = np.zeros((A, nonces))
        for lo in range(0, nonces, chunk):
            hi = min(nonces, lo + chunk)
            m = hi - lo
            run = core.run(np.full(m, k0s[k]), np.full(m, k1s[k]), n0[lo:hi], n1[lo:hi],
                           clk_level=0, inputs="hold", secondary=(point == "secondary"),
                           seed=seed * 1000003 + k * 1009 + lo)
            st = run.states if point == "primary" else core.states_of(run.nets_next)
            for a, fidx in enumerate(fidxs):
                L[a, lo:hi] = core.lut[fidx, cols, st].sum(axis=1)
        L -= L.mean(axis=1, keepdims=True)                     # remove this key's own offset
        h = triple_classes(column_classes(np.full(1, k0s[k]), np.full(1, k1s[k])))[0]   # (320,)
        for lo in range(0, nonces, chunk):
            hi = min(nonces, lo + chunk)
            c = triple_classes(column_classes(n0[lo:hi], n1[lo:hi]))                  # (m, 320)
            idx = (base + h[None, :] * 64 + c).ravel()
            counts += np.bincount(idx, minlength=NT * 4096)
            for a in range(A):
                sums[a] += np.bincount(idx, weights=np.repeat(L[a, lo:hi], NT), minlength=NT * 4096)
        if (k + 1) % 32 == 0 or k + 1 == keys:
            log(f"  profiling key {k + 1}/{keys} ({time.time() - t0:.0f} s)")
    empty = int((counts == 0).sum())
    if empty:
        log(f"  warning: {empty} of {NT * 4096} template entries have no data; hypotheses that need them are never chosen")
    log(f"  template entries: min {int(counts.min())}, median {int(np.median(counts))} executions")
    M = sums / np.maximum(counts, 1)[None, :]
    return M.reshape(A, NT, 64, 64), counts.reshape(NT, 64, 64)


# For combining triples into columns: column position p of a triple and key class kc
# select 16 of the 64 hypotheses.
_H = np.arange(64)
_POS_KC = [[np.nonzero(((_H >> (2 * (2 - p))) & 3) == kc)[0] for kc in range(4)] for p in range(3)]


def column_scores(score: np.ndarray) -> np.ndarray:
    """Per-triple scores (320, 64) -> per-column scores (64, 4)."""
    out = np.zeros((64, 4))
    for p in range(3):
        best = np.stack([score[:, _POS_KC[p][kc]].max(axis=1) for kc in range(4)], axis=1)   # (320, 4)
        np.add.at(out, TRIPLES[:, p], best)
    return out


def attack_key(t, n0, n1, pred, grid, missing, chunk=20000):
    """One key's traces: (per-triple best h, per-column best kc) at each grid point."""
    G = len(grid)
    best_h = np.zeros((G, NT), np.int64)
    best_kc = np.zeros((G, 64), np.int64)
    sm = np.zeros(NT * 64)
    cnt = np.zeros(NT * 64)
    base = (np.arange(NT) * 64)[None, :]
    g, lo, N = 0, 0, len(t)
    while g < G:
        hi = min(N, lo + chunk, grid[g])
        c = triple_classes(column_classes(n0[lo:hi], n1[lo:hi]))                     # (m, 320)
        idx = (base + c).ravel()
        cnt += np.bincount(idx, minlength=NT * 64)
        sm += np.bincount(idx, weights=np.repeat(t[lo:hi], NT), minlength=NT * 64)
        lo = hi
        while g < G and grid[g] == lo:
            C = cnt.reshape(NT, 64)
            mean_c = sm.reshape(NT, 64) / np.maximum(C, 1)
            w = C / C.sum(axis=1, keepdims=True)
            obs = mean_c - (w * mean_c).sum(axis=1, keepdims=True)                    # (320, 64 c)
            d = ((obs[:, None, :] - pred) ** 2 * w[:, None, :]).sum(axis=2)          # (320, 64 h)
            score = np.where(missing, -np.inf, -d)       # no profiling data: never chosen
            best_h[g] = score.argmax(axis=1)
            best_kc[g] = column_scores(score).argmax(axis=1)
            g += 1
    return best_h, best_kc


def main() -> int:
    ap = argparse.ArgumentParser(description="Three-column template attack on static-power traces.")
    ap.add_argument("tracefile")
    ap.add_argument("--noise", type=float, nargs="+", default=[0.0])
    ap.add_argument("--profile-keys", type=int, default=512)
    ap.add_argument("--profile-nonces", type=int, default=32768)
    ap.add_argument("--profile-seed", type=int, default=3131)
    ap.add_argument("--points", type=int, default=40)
    ap.add_argument("--seed", type=int, default=99)
    ap.add_argument("--levels", type=float, nargs="+", default=[0.5, 0.8, 0.9])
    ap.add_argument("--bootstrap", type=int, default=500)
    ap.add_argument("--json", required=True)
    args = ap.parse_args()
    log = lambda s: print(s, flush=True)
    t0 = time.time()

    d = np.load(args.tracefile)
    names = list(d["names"])
    tr = d["traces"]
    A, E, N = tr.shape
    grid = np.unique(np.geomspace(10, N, args.points).astype(int))
    st = json.loads(str(d["settings"]))
    core = make_core(st.get("netlist", "build/ascon_core.v"), st.get("random_ports"))
    _, fidxs = load_assignments(core, st["assign"])
    point = st.get("point", "primary")
    if st.get("clk", 0) != 0 or st.get("inputs", "hold") != "hold":
        raise ValueError("templates assume clk 0 and inputs held")
    log(f"attack point: {point}")
    log(f"{E} keys x {N} traces, {A} designs; profiling {args.profile_keys} keys x {args.profile_nonces} nonces")
    M, counts = learn_templates(core, fidxs, args.profile_keys, args.profile_nonces, args.profile_seed, log=log, point=point)
    pred = M - M.mean(axis=3, keepdims=True)                   # centred template rows, (A, 320, 64, 64)
    missing = (counts == 0).any(axis=2)                         # (320, 64 h): row incomplete
    log(f"  hypotheses without a complete template row: {int(missing.sum())} of {NT * 64}")

    true_kc = column_classes(d["key0"], d["key1"])               # (E, 64)
    true_h = triple_classes(true_kc)                              # (E, 320)
    report = {"settings": vars(args), "grid": grid.tolist(),
              "template_counts": {"min": int(counts.min()), "median": float(np.median(counts))},
              "results": {}}
    for noise in args.noise:
        log(f"\nnoise {noise:g} pW")
        log(f"  {'design':30s} {'col SR':>7s} {'triple SR':>9s} {'key SR':>7s}"
            + "".join(f"{'N@' + format(l, 'g'):>10s}" for l in args.levels))
        for a, name in enumerate(names):
            rng = np.random.default_rng(args.seed)
            ok_col = np.zeros((E, len(grid), 64), bool)
            ok_tri = np.zeros((E, len(grid), NT), bool)
            for e in range(E):
                t = tr[a, e] + (rng.normal(0.0, noise, N) if noise > 0 else 0.0)
                bh, bk = attack_key(t, d["nonce0"][e], d["nonce1"][e], pred[a], grid, missing)
                ok_tri[e] = bh == true_h[e][None, :]
                ok_col[e] = bk == true_kc[e][None, :]
            col_sr = ok_col.mean(axis=(0, 2))
            tri_sr = ok_tri.mean(axis=(0, 2))
            key_sr = ok_col.all(axis=2).mean(axis=0)
            n_lv = {l: traces_for(col_sr, grid, l) for l in args.levels}
            ci = {str(l): bootstrap_n(ok_col, grid, l, args.bootstrap) for l in args.levels} if args.bootstrap else {}
            fmt = lambda v: f">{N}" if v is None else str(v)
            log(f"  {name:30s} {col_sr[-1]:7.3f} {tri_sr[-1]:9.3f} {key_sr[-1]:7.3f}"
                + "".join(f"{fmt(n_lv[l]):>10s}" for l in args.levels))
            if ci:
                log(f"  {'':30s} 90% CI over keys: " + "  ".join(
                    f"N@{l:g} [{fmt(ci[str(l)][0])}, {fmt(ci[str(l)][1])}]" for l in args.levels))
            report["results"].setdefault(str(noise), {})[name] = {
                "col_sr": col_sr.tolist(), "triple_sr": tri_sr.tolist(), "key_sr": key_sr.tolist(),
                "n_at_col_sr": {str(l): v for l, v in n_lv.items()}, "n_ci90": ci}
    Path(args.json).parent.mkdir(parents=True, exist_ok=True)
    Path(args.json).write_text(json.dumps(report, indent=1) + "\n")
    log(f"\nwrote {args.json} ({time.time() - t0:.0f} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
