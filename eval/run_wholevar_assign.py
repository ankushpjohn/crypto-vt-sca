#!/usr/bin/env python3
"""Vt assignment with the whole-trace variance cost (eval/wholevar.py).

Same loop as the baseline and eval/run_security_assign.py (opt/vt_assign.py's
close_timing and recover, imported unchanged), same result-file format. The
optimiser's data uses --seed; the reported scores use held-out data
(--eval-seed): the whole-trace variance, and the per-column metrics of
eval/scoring.py so the design can be compared with the other assignments.

    python3 eval/run_wholevar_assign.py --period 300 --out results/vt/security_whole_300ps.json
"""
from __future__ import annotations

import argparse
import gc
import json
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "eval"))
sys.path.insert(0, str(ROOT / "opt"))

from netlist_eval import Core                                  # noqa: E402
from scoring import SignalData, score                          # noqa: E402
from sta import FLAVOURS, Sta                                  # noqa: E402
from vt_assign import close_timing, recover, sha256            # noqa: E402
from wholevar import WholeData, WholeVarCost                   # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--period", type=float, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--leak-weight", type=float, default=0.0)
    ap.add_argument("--keys", type=int, default=8)
    ap.add_argument("--nonces", type=int, default=4096)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--eval-seed", type=int, default=7)
    ap.add_argument("--compare", nargs="*", default=[],
                    help="other assignment files to score on the same held-out data")
    ap.add_argument("--netlist", default="build/ascon_core.v")
    ap.add_argument("--sdc", default="flow/ascon_core.sdc")
    ap.add_argument("--libdir", default="libs/asap7")
    ap.add_argument("--corner", default="TT")
    ap.add_argument("--batch-fraction", type=float, default=0.05)
    ap.add_argument("--recover-passes", type=int, default=4)
    args = ap.parse_args()
    log = lambda s: print(s, flush=True)
    t_start = time.time()

    core = Core(args.netlist, libdir=args.libdir, corner=args.corner)
    train = WholeData(core, args.keys, args.nonces, args.seed, log=log)

    with Sta(args.netlist, "ascon_core", args.sdc, args.period, args.libdir, args.corner) as sta:
        sta.set_all("SRAM")
        cost = WholeVarCost(train, sta.flavour, leak_weight=args.leak_weight)
        log(f"ascon_core: period {args.period} ps, cost '{cost.name}', "
            f"all-SRAM whole-trace variance {cost.whole_pw2():.0f} pW^2 (all-RVT {cost.scale:.0f})")
        c0 = cost.total()
        n_close = close_timing(sta, cost, args.batch_fraction, log)
        c1 = cost.total()
        log(f"  timing closed after {n_close} swaps: whole {cost.whole_pw2():.0f} pW^2")
        n_rec = recover(sta, cost, args.recover_passes, log)
        assignment = dict(sorted(sta.flavour.items()))
        whole_train, cost_name, c2 = cost.whole_pw2(), cost.name, cost.total()

    with Sta(args.netlist, "ascon_core", args.sdc, args.period, args.libdir, args.corner) as check:
        check.apply(assignment)
        verified = check.summary()
    ok = verified.wns >= 0.0 and verified.hold >= 0.0
    del cost, train
    gc.collect()

    # Held-out scores, for this design and any others given.
    rows = [(Path(args.out).stem, core.flavour_index(assignment))]
    for p in args.compare:
        rows.append((Path(p).stem, core.flavour_index(json.loads(Path(p).read_text())["assignment"])))
    held = WholeData(core, args.keys, args.nonces, args.eval_seed, log=log)
    wholes = {name: held.whole(held.S(fidx)) for name, fidx in rows}
    del held
    gc.collect()
    sig = SignalData(core, 2, 4096, args.eval_seed, log=log)
    percol = {name: score(sig, fidx) for name, fidx in rows}

    counts = Counter(assignment.values())
    result = {
        "design": "ascon_core",
        "netlist": args.netlist,
        "netlist_sha256": sha256(args.netlist),
        "sdc_sha256": sha256(args.sdc),
        "corner": args.corner,
        "clk_period_ps": args.period,
        "cost": cost_name,
        "batch_fraction": args.batch_fraction,
        "signal_settings": {"metric": "whole", "keys": args.keys, "nonces": args.nonces,
                            "seed": args.seed, "eval_seed": args.eval_seed, "clk": 0,
                            "inputs": "hold", "leak_weight": args.leak_weight},
        "stats": {
            "cells": len(assignment),
            "flavour_counts": {f: counts.get(f, 0) for f in FLAVOURS},
            "cost_all_slowest": c0, "cost_after_close": c1, "cost_final": c2,
            "swaps_close": n_close, "swaps_recovered": n_rec,
            "wns_ps": verified.wns, "tns_ps": verified.tns, "hold_slack_ps": verified.hold,
            "timing_met": ok, "runtime_s": round(time.time() - t_start, 1),
            "whole_train": whole_train,
            "score_heldout": {**percol[rows[0][0]], "whole": wholes[rows[0][0]]},
            "compare_heldout": {name: {**percol[name], "whole": wholes[name]} for name, _ in rows[1:]},
        },
        "assignment": assignment,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=1) + "\n", encoding="ascii", newline="\n")

    log(f"  flavours: " + "  ".join(f"{f} {counts.get(f, 0)}" for f in FLAVOURS))
    log(f"  verified: wns {verified.wns:.2f}  hold {verified.hold:.2f} -> "
        f"{'timing met' if ok else 'TIMING NOT MET'}")
    log(f"\n  held-out (seed {args.eval_seed}):  {'design':32s} {'leak nW':>8s} {'whole pW2':>11s} "
        f"{'var pW2':>10s} {'key pW2':>10s}")
    for name, _ in rows:
        s = percol[name]
        log(f"  {'':27s} {name:32s} {s['leak_nw']:8.1f} {wholes[name]:11.0f} {s['var']:10.0f} {s['key']:10.0f}")
    log(f"  wrote {out} ({result['stats']['runtime_s']} s)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
