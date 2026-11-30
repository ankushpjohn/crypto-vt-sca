#!/usr/bin/env python3
"""Leakage of several Vt assignments in every clock cycle an attacker could stop in.

For each cycle c = 2..14 (netlist_eval.cycle_of: in cycle c the state register
holds the state after c - 2 rounds and the logic computes the next round):

  whole-trace variance  the variance of the total static power over random
                        nonces with the key fixed, mean over keys, exactly as
                        eval/wholevar.py defines it (WholeData + whole: 8 random
                        keys x 4096 nonces, seed 7, unbiased variance), but at
                        cycle c instead of cycle 2
  per-column scores     eval/scoring.py's SignalData + score at --point c
                        (8 balanced keys x 4096 nonces, held-out seed 7, split
                        estimator)
  trace spread          optional (--spread): eval/traces.py's generate at
                        --point c, standard deviation within a key

It answers: in which cycle does each design leak most, and is cycle 3 the worst
cycle for the security designs or only the first bad one?

    python3 eval/cycle_scan.py results/vt/leakage_300ps.json \\
        results/vt/security_var_300ps.json results/vt/security_var_300ps_lw1e-6.json \\
        results/vt/security_whole_300ps.json results/vt/security_whole_300ps_lw1e-6.json \\
        --out results/cycles/scan_300ps

Writes <out>.json (every number) and <out>.md (one table per cycle plus an
overview). The first design given is the reference for the ratios.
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

from netlist_eval import FIRST_CYCLE, LAST_CYCLE, Core, random_words   # noqa: E402
from scoring import SignalData, score                           # noqa: E402
from traces import generate, load_assignments                   # noqa: E402


def whole_variance(core, fidxs, keys, nonces, seed, point, chunk=4096):
    """Whole-trace variance of each design at one cycle: the same keys, nonces,
    simulation seeds and estimator as eval/wholevar.py's WholeData(...).whole(S),
    which is that function at cycle 2. Returns (designs,) in pW^2."""
    rng = np.random.default_rng(seed)
    k0s, k1s = random_words(rng, keys), random_words(rng, keys)
    cols = np.arange(len(core.instances))
    S = np.zeros((len(fidxs), keys, nonces))
    for k in range(keys):
        n0, n1 = random_words(rng, nonces), random_words(rng, nonces)
        for lo in range(0, nonces, chunk):
            hi = min(nonces, lo + chunk)
            m = hi - lo
            run = core.run(np.full(m, k0s[k]), np.full(m, k1s[k]), n0[lo:hi], n1[lo:hi],
                           point=point, seed=seed * 1000003 + k * 1009 + lo)
            for a, f in enumerate(fidxs):
                S[a, k, lo:hi] = core.lut[f, cols, run.states].sum(axis=1)
    if np.isnan(S).any():
        raise ValueError("NaN leakage: a cell is in a state the library does not list")
    return S.var(axis=2, ddof=1).mean(axis=1)


def table(rows, header):
    w = [max(len(str(x)) for x in col) for col in zip(header, *rows)]
    line = lambda r: "| " + " | ".join(str(x).ljust(n) for x, n in zip(r, w)) + " |"
    return "\n".join([line(header), "|" + "|".join("-" * (n + 2) for n in w) + "|"] + [line(r) for r in rows])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("assignments", nargs="+", help="Vt assignment files; the first is the reference")
    ap.add_argument("--out", required=True, help="output path without extension")
    ap.add_argument("--cycles", type=int, nargs="+", default=list(range(FIRST_CYCLE, LAST_CYCLE + 1)))
    ap.add_argument("--groups", type=int, default=2, help="key groups for the scores (4 keys each)")
    ap.add_argument("--nonces", type=int, default=4096, help="nonces per key for the scores")
    ap.add_argument("--score-seed", type=int, default=7)
    ap.add_argument("--whole-keys", type=int, default=8, help="keys for the whole-trace variance")
    ap.add_argument("--whole-nonces", type=int, default=4096)
    ap.add_argument("--whole-seed", type=int, default=7)
    ap.add_argument("--spread", action="store_true", help="also generate traces for the spread")
    ap.add_argument("--trace-keys", type=int, default=8)
    ap.add_argument("--traces", type=int, default=32768, help="traces per key for the spread")
    ap.add_argument("--trace-seed", type=int, default=2026)
    args = ap.parse_args()
    log = lambda s: print(s, flush=True)
    t0 = time.time()

    core = Core()
    names, fidxs = load_assignments(core, args.assignments)
    res = {"settings": vars(args), "designs": names, "cycles": {}}
    for c in args.cycles:
        t = time.time()
        data = SignalData(core, args.groups, args.nonces, args.score_seed, point=c, log=lambda s: None)
        sc = {n: score(data, f) for n, f in zip(names, fidxs)}
        del data
        wv = whole_variance(core, fidxs, args.whole_keys, args.whole_nonces, args.whole_seed, c)
        res["cycles"][str(c)] = {n: {**sc[n], "whole_pw2": float(wv[i])} for i, n in enumerate(names)}
        if args.spread:
            *_, tr = generate(core, fidxs, args.trace_keys, args.traces, args.trace_seed,
                              point=c, log=lambda s: None)
            for i, n in enumerate(names):
                res["cycles"][str(c)][n]["spread_pw"] = float(tr.std(axis=2).mean(axis=1)[i])
        log(f"cycle {c:2d}: whole " + "  ".join(f"{n} {wv[i]:.4g}" for i, n in enumerate(names))
            + f"   ({time.time() - t:.0f} s)")

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".json").write_text(json.dumps(res, indent=1) + "\n")

    ref = names[0]
    cyc = [str(c) for c in args.cycles]
    md = ["# Leakage in every cycle (generated by eval/cycle_scan.py; do not edit by hand)", "",
          f"Designs: {', '.join(names)}. Reference for the ratios: `{ref}`.", "",
          f"Whole-trace variance: variance of the total static power over random nonces, key fixed, "
          f"mean over {args.whole_keys} random keys x {args.whole_nonces} nonces, seed {args.whole_seed}, "
          f"unbiased (eval/wholevar.py's definition). Per-column scores: {4 * args.groups} keys x "
          f"{args.nonces} nonces, held-out seed {args.score_seed}, split estimator (pW²; can be slightly "
          f"negative where the true value is about zero). "
          "Cycle c: the state register holds the state after c − 2 rounds; cycle 14 is the final "
          "state (done high).", ""]

    # Overview: whole-trace variance relative to the reference, per cycle (as in the handoff).
    rows = []
    for c in cyc:
        b0 = res["cycles"][c][ref]["whole_pw2"]
        rows.append([c, f"{b0 / 1e6:.2f}M"] + [f"{res['cycles'][c][n]['whole_pw2'] / b0:.2f}" for n in names[1:]])
    md += [f"## Whole-trace variance: `{ref}` (pW²) and the others relative to it, same cycle", "",
           table(rows, ["Cycle", ref] + names[1:]), ""]

    rows = []
    for n in names:
        w = [res["cycles"][c][n]["whole_pw2"] for c in cyc]
        v = [res["cycles"][c][n]["var"] for c in cyc]
        rows.append([n, f"{w[0] / 1e6:.2f}M", f"{max(w) / 1e6:.2f}M (cycle {cyc[int(np.argmax(w))]})",
                     f"{v[0]:,.0f}", f"{max(v):,.0f} (cycle {cyc[int(np.argmax(v))]})"])
    md += ["## Worst cycle per design", "",
           table(rows, ["Design", f"Whole-trace var, cycle {cyc[0]}", "Largest (cycle)",
                        f"Per-column `var`, cycle {cyc[0]}", "Largest (cycle)"]), ""]

    for key, title in (("var", "Per-column `var` (pW²)"), ("key", "Per-column `key` (pW²)")):
        rows = [[c] + [f"{res['cycles'][c][n][key]:,.0f}" for n in names] for c in cyc]
        md += [f"## {title}", "", table(rows, ["Cycle"] + names), ""]
    if args.spread:
        rows = [[c] + [f"{res['cycles'][c][n]['spread_pw'] / 1000:.2f}" for n in names] for c in cyc]
        md += ["## Trace spread within a key (nW)", "", table(rows, ["Cycle"] + names), ""]

    for c in cyc:
        rows = [[n, f"{s['leak_nw']:.0f}", f"{s['whole_pw2']:,.0f}", f"{s['var']:,.0f}", f"{s['key']:,.0f}",
                 f"{s['nonce']:,.0f}"] for n, s in res["cycles"][c].items()]
        md += [f"## Cycle {c} (state after {int(c) - 2} rounds)", "",
               table(rows, ["Design", "Leakage (nW)", "Whole-trace var (pW²)", "`var` (pW²)", "`key` (pW²)",
                            "`nonce` (pW²)"]), ""]
    md.append(f"Run time {time.time() - t0:.0f} s.")
    out.with_suffix(".md").write_text("\n".join(md) + "\n", encoding="utf-8")
    log(f"wrote {out.with_suffix('.json')} and {out.with_suffix('.md')} ({time.time() - t0:.0f} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
