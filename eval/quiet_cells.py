#!/usr/bin/env python3
"""Cells that are quiet at cycle 2 but switch at cycle 3, and their flavours.

For a fixed key, a cell is "quiet" in a cycle if no nonce changes its logic
state. Both security costs (eval/scoring.py, eval/wholevar.py) measure
variation within a key at cycle 2 only, so a cell quiet at cycle 2 costs
nothing to make fast. This script counts, over a few random keys, the cells
that are quiet at cycle 2 but switch at cycle 3, and shows which flavours
each design gave them (docs/HANDOFF2AYUSH.md, 11.10).

    python3 eval/quiet_cells.py results/vt/leakage_300ps.json results/vt/security_var_300ps.json
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "eval"))

from netlist_eval import Core, random_words                   # noqa: E402

FLAVOURS = ("SRAM", "RVT", "LVT", "SLVT")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("assignments", nargs="+", help="assignment JSON files")
    ap.add_argument("--keys", type=int, default=4)
    ap.add_argument("--nonces", type=int, default=2048)
    ap.add_argument("--seed", type=int, default=5)
    ap.add_argument("--netlist", default="build/ascon_core.v")
    args = ap.parse_args()

    core = Core(args.netlist)
    rng = np.random.default_rng(args.seed)
    var2 = np.zeros(len(core.instances), bool)
    var3 = np.zeros(len(core.instances), bool)
    for k in range(args.keys):
        k0, k1 = random_words(rng, 1)[0], random_words(rng, 1)[0]
        n = args.nonces
        run = core.run(np.full(n, k0), np.full(n, k1), random_words(rng, n), random_words(rng, n),
                       secondary=True, seed=k)
        s2, s3 = run.states, core.states_of(run.nets_next)
        var2 |= (s2 != s2[0]).any(axis=0)
        var3 |= (s3 != s3[0]).any(axis=0)
    groups = {"quiet at 2, active at 3": ~var2 & var3, "active at 2": var2, "quiet at both": ~var2 & ~var3}
    print(f"{args.keys} keys x {args.nonces} nonces, seed {args.seed}: "
          + ", ".join(f"{g} {int(m.sum())}" for g, m in groups.items()))
    for path in args.assignments:
        a = json.loads(Path(path).read_text())["assignment"]
        print(Path(path).stem)
        for g, m in groups.items():
            c = Counter(a[i] for i, on in zip(core.instances, m) if on)
            print(f"   {g:24s} " + "  ".join(f"{f} {c.get(f, 0):4d}" for f in FLAVOURS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
