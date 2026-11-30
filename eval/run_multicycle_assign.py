#!/usr/bin/env python3
"""Vt assignment with the whole-trace variance summed over several cycles.

Same loop as the other designs (opt/vt_assign.py's close_timing and recover,
imported unchanged) and the same result-file format; the cost is
eval/wholevar.py's MultiCycleCost. The optimiser's data uses --seed; the
reported scores use held-out data (--eval-seed), at every cycle in --cycles:
the whole-trace variance and the per-column metrics of eval/scoring.py, for
this design and any --compare designs. The training-to-held-out ratio of the
whole-trace variance is reported per cycle, so overfitting shows up at once
(the 4096-nonce `var` designs were 3.5x worse held-out than in training;
handoff 11.12).

    python3 eval/run_multicycle_assign.py --period 300 --cycles 2 3 \\
        --out results/vt/security_whole_c23_300ps.json
"""
from __future__ import annotations

import argparse
import gc
import json
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "eval"))
sys.path.insert(0, str(ROOT / "opt"))

from netlist_eval import Core                                  # noqa: E402
from scoring import SignalData, score                          # noqa: E402
from sta import FLAVOURS, Sta                                  # noqa: E402
from vt_assign import close_timing, recover, sha256            # noqa: E402
from wholevar import MultiCycleCost, WholeData                 # noqa: E402

POINT = {2: "primary", 3: "secondary"}          # eval/scoring.py's names for the cycles


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--period", type=float, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--cycles", type=int, nargs="+", default=[2, 3])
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
    train = [WholeData(core, args.keys, args.nonces, args.seed, log=log, cycle=c) for c in args.cycles]

    with Sta(args.netlist, "ascon_core", args.sdc, args.period, args.libdir, args.corner) as sta:
        sta.set_all("SRAM")
        cost = MultiCycleCost(train, sta.flavour, leak_weight=args.leak_weight)
        fmt = lambda w: "  ".join(f"cycle {c}: {v:.0f}" for c, v in w.items())
        log(f"ascon_core: period {args.period} ps, cost '{cost.name}', all-SRAM whole-trace variance "
            f"{fmt(cost.whole_pw2())} pW^2 (scale {cost.scale:.0f})")
        c0 = cost.total()
        n_close = close_timing(sta, cost, args.batch_fraction, log)
        c1 = cost.total()
        log(f"  timing closed after {n_close} swaps: {fmt(cost.whole_pw2())} pW^2")
        n_rec = recover(sta, cost, args.recover_passes, log)
        assignment = dict(sorted(sta.flavour.items()))
        whole_train, cost_name, c2 = cost.whole_pw2(), cost.name, cost.total()

    with Sta(args.netlist, "ascon_core", args.sdc, args.period, args.libdir, args.corner) as check:
        check.apply(assignment)
        verified = check.summary()
    ok = verified.wns >= 0.0 and verified.hold >= 0.0
    del cost, train
    gc.collect()

    # Held-out scores at every cycle, for this design and any others given.
    rows = [(Path(args.out).stem, core.flavour_index(assignment))]
    for p in args.compare:
        rows.append((Path(p).stem, core.flavour_index(json.loads(Path(p).read_text())["assignment"])))
    held = {name: {} for name, _ in rows}
    for c in args.cycles:
        data = WholeData(core, args.keys, args.nonces, args.eval_seed, log=log, cycle=c)
        for name, fidx in rows:
            held[name][str(c)] = {"whole": data.whole(data.S(fidx))}
        del data
        gc.collect()
        sig = SignalData(core, 2, 4096, args.eval_seed, point=POINT[c], log=log)
        for name, fidx in rows:
            held[name][str(c)].update(score(sig, fidx))
        del sig
        gc.collect()
    gap = {str(c): held[rows[0][0]][str(c)]["whole"] / whole_train[c] for c in args.cycles}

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
        "signal_settings": {"metric": "whole", "cycles": args.cycles, "keys": args.keys,
                            "nonces": args.nonces, "seed": args.seed, "eval_seed": args.eval_seed,
                            "clk": 0, "inputs": "hold", "leak_weight": args.leak_weight},
        "stats": {
            "cells": len(assignment),
            "flavour_counts": {f: counts.get(f, 0) for f in FLAVOURS},
            "cost_all_slowest": c0, "cost_after_close": c1, "cost_final": c2,
            "swaps_close": n_close, "swaps_recovered": n_rec,
            "wns_ps": verified.wns, "tns_ps": verified.tns, "hold_slack_ps": verified.hold,
            "timing_met": ok, "runtime_s": round(time.time() - t_start, 1),
            "whole_train": {str(c): v for c, v in whole_train.items()},
            "heldout_over_train": gap,
            "score_heldout": held[rows[0][0]],
            "compare_heldout": {name: held[name] for name, _ in rows[1:]},
        },
        "assignment": assignment,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=1) + "\n", encoding="ascii", newline="\n")

    log(f"  flavours: " + "  ".join(f"{f} {counts.get(f, 0)}" for f in FLAVOURS))
    log(f"  verified: wns {verified.wns:.2f}  hold {verified.hold:.2f} -> "
        f"{'timing met' if ok else 'TIMING NOT MET'}")
    log("  held-out / training whole-trace variance: "
        + "  ".join(f"cycle {c}: {g:.2f}" for c, g in gap.items()))
    log(f"\n  held-out (seed {args.eval_seed}):")
    log(f"  {'design':32s} {'cycle':>5s} {'leak nW':>8s} {'whole pW2':>11s} {'var pW2':>10s} {'key pW2':>10s}")
    for name, _ in rows:
        for c in args.cycles:
            s = held[name][str(c)]
            log(f"  {name:32s} {c:5d} {s['leak_nw']:8.1f} {s['whole']:11.0f} {s['var']:10.0f} {s['key']:10.0f}")
    log(f"  wrote {out} ({result['stats']['runtime_s']} s)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
