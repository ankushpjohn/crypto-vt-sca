#!/usr/bin/env python3
"""Fixed-vs-random TVLA on simulated static-power traces.

Test Vector Leakage Assessment asks whether the leakage depends on the data at
all. For each experiment the key is fixed and two groups of traces are taken
at the attack point: one with a single fixed nonce, one with random nonces.
Welch's t-statistic between the two groups,

    t = (mean_F - mean_R) / sqrt(var_F / n_F + var_R / n_R),

is computed after n traces per group, for n on a logarithmic grid. The design
fails the test once |t| > 4.5. A design that leaks less needs more traces to
fail; that number, compared between designs, is the result.

Each experiment draws its own key and its own fixed nonce, so the result is
not tied to one lucky or unlucky choice; we report the median over
experiments. Measurement noise (Gaussian, --noise pW) is added here, to both
groups alike. Without it the fixed group of a plain core is a single repeated
value; the test still works, because the random group varies by the leakage
of the other S-box columns.

Every trace is the total leakage (pW) of the whole core, as in eval/traces.py,
with the same attack-point conventions (clock low, inputs held). LiCSPA's
random control input is drawn per execution in both groups, as in a real run.

    python3 eval/tvla.py --assign results/vt/leakage_300ps.json \\
        results/vt/security_var_300ps.json --json results/tvla_300ps.json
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

from netlist_eval import random_words                        # noqa: E402
from traces import load_assignments, make_core               # noqa: E402

THRESHOLD = 4.5


def group_traces(core, fidx_list, key0, key1, nonce0, nonce1, seed, chunk=8192):
    """Total leakage (A, N) for N executions with the given words."""
    n_all = len(nonce0)
    out = np.zeros((len(fidx_list), n_all))
    cols = np.arange(len(core.instances))
    for s in range(0, n_all, chunk):
        sl = slice(s, min(n_all, s + chunk))
        n = sl.stop - sl.start
        run = core.run(np.full(n, key0), np.full(n, key1), nonce0[sl], nonce1[sl],
                       clk_level=0, inputs="hold", seed=seed + s)
        for a, fidx in enumerate(fidx_list):
            out[a, sl] = core.lut[fidx, cols, run.states].sum(axis=1)
    if np.isnan(out).any():
        raise ValueError("NaN leakage: a cell is in a state the library does not list")
    return out


def t_curve(fixed, rand, grid):
    """|t| after the first n traces of each group, for every n in grid."""
    out = np.zeros(len(grid))
    cf, cr = np.cumsum(fixed), np.cumsum(rand)
    cf2, cr2 = np.cumsum(fixed ** 2), np.cumsum(rand ** 2)
    for g, n in enumerate(grid):
        mf, mr = cf[n - 1] / n, cr[n - 1] / n
        vf = max(cf2[n - 1] / n - mf * mf, 0.0) * n / (n - 1)
        vr = max(cr2[n - 1] / n - mr * mr, 0.0) * n / (n - 1)
        den = np.sqrt(vf / n + vr / n)
        out[g] = abs(mf - mr) / den if den > 0 else (np.inf if mf != mr else 0.0)
    return out


def traces_to_fail(tc, grid):
    """Smallest n in grid with |t| above the threshold, or None."""
    hit = np.nonzero(tc > THRESHOLD)[0]
    return int(grid[hit[0]]) if len(hit) else None


def main() -> int:
    ap = argparse.ArgumentParser(description="Fixed-vs-random TVLA on static-power traces.")
    ap.add_argument("--assign", nargs="+", required=True)
    ap.add_argument("--netlist", default="build/ascon_core.v")
    ap.add_argument("--experiments", type=int, default=20, help="keys (each with its own fixed nonce)")
    ap.add_argument("--traces", type=int, default=200000, help="traces per group per key")
    ap.add_argument("--noise", type=float, nargs="+", default=[0.0, 500.0, 2000.0],
                    help="measurement noise std in pW")
    ap.add_argument("--points", type=int, default=40, help="grid points (log-spaced)")
    ap.add_argument("--seed", type=int, default=4242)
    ap.add_argument("--json", required=True)
    args = ap.parse_args()

    t0 = time.time()
    core = make_core(args.netlist)
    names, fidx = load_assignments(core, args.assign)
    A, E, N = len(names), args.experiments, args.traces
    grid = np.unique(np.round(np.logspace(1, np.log10(N), args.points)).astype(int))
    rng = np.random.default_rng(args.seed)
    # Noise has its own generator, so the keys and nonces of experiment e are the
    # same in every run with this seed, whatever designs (or how many) it includes.
    noise_rng = np.random.default_rng([args.seed, 1])
    print(f"{core.netlist}: {len(core.instances)} cells, random ports {list(core.random_ports)}; "
          f"{E} keys x {N} traces per group", flush=True)

    # curves[noise][a] -> (E, G) array of |t|
    curves = {s: np.zeros((A, E, len(grid))) for s in args.noise}
    for e in range(E):
        k0, k1 = random_words(rng, 1)[0], random_words(rng, 1)[0]
        fn0, fn1 = random_words(rng, 1)[0], random_words(rng, 1)[0]
        rn0, rn1 = random_words(rng, N), random_words(rng, N)
        base = args.seed * 7919 + e * 1_000_003
        rand = group_traces(core, fidx, k0, k1, rn0, rn1, base)
        if core.random_ports:
            fixed = group_traces(core, fidx, k0, k1, np.full(N, fn0), np.full(N, fn1), base + 500_000)
        else:
            # A plain core is deterministic: one fixed-nonce execution gives every
            # trace of the fixed group. Check that on a few, then repeat it.
            few = group_traces(core, fidx, k0, k1, np.full(64, fn0), np.full(64, fn1), base + 500_000)
            assert np.all(few.std(axis=1) < 1e-6), "fixed group of a plain core should not vary"
            fixed = np.repeat(few[:, :1], N, axis=1)
        for sigma in args.noise:
            for a in range(A):
                f = fixed[a] + (noise_rng.normal(0.0, sigma, N) if sigma > 0 else 0.0)
                r = rand[a] + (noise_rng.normal(0.0, sigma, N) if sigma > 0 else 0.0)
                curves[sigma][a, e] = t_curve(f, r, grid)
        print(f"  key {e + 1}/{E} done ({time.time() - t0:.0f} s)", flush=True)

    result = {"settings": {**vars(args), "threshold": THRESHOLD, "grid": grid.tolist()},
              "designs": {}}
    for a, name in enumerate(names):
        per_noise = {}
        for sigma in args.noise:
            c = curves[sigma][a]
            n_fail = [traces_to_fail(c[e], grid) for e in range(E)]
            reached = [n for n in n_fail if n is not None]
            # Median over keys, counting "not failed" as larger than any grid point.
            srt = sorted(n if n is not None else np.inf for n in n_fail)
            med = srt[(E - 1) // 2] if E % 2 else 0.5 * (srt[E // 2 - 1] + srt[E // 2])
            per_noise[str(sigma)] = {
                "traces_to_fail_per_key": n_fail,
                "median_traces_to_fail": None if not np.isfinite(med) else float(med),
                "keys_failed": len(reached),
                "median_max_t": float(np.median(c[:, -1])),
            }
        result["designs"][name] = per_noise

    out = Path(args.json)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=1) + "\n", encoding="ascii", newline="\n")

    for sigma in args.noise:
        print(f"\nnoise {sigma:g} pW: traces per group to |t| > {THRESHOLD} (median over {E} keys)")
        for name in names:
            d = result["designs"][name][str(sigma)]
            med = d["median_traces_to_fail"]
            print(f"  {name:34s} {('>' + str(N)) if med is None else f'{med:,.0f}':>10s}"
                  f"   failed {d['keys_failed']:2d}/{E}   |t| at {N:,}: {d['median_max_t']:8.1f}")
    print(f"\nwrote {out}  ({time.time() - t0:.0f} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
