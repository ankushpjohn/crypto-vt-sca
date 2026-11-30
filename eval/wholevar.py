"""Whole-trace variance: a security cost with no per-column blind spot.

The per-column signal in eval/scoring.py sees only leakage that can be
predicted from one S-box column's nonce bits. The linear layer combines three
columns, so a cost built on single columns can be lowered by moving leakage
into cells that depend on several columns at once. The security-driven
designs did exactly that: the per-column share of their trace variance is
3-4% (baseline 63-68%), and their total data-dependent variance is only about
1.2x below the baseline's (docs/HANDOFF2AYUSH.md, 11.3).

This cost is the variance of the total static power over random nonces, with
the key fixed, averaged over keys:

    whole = mean over keys k of  Var_n S_k(n),   S_k(n) = sum over cells of leakage

It counts every data-dependent part of the leakage, however many columns it
depends on. Leakage that depends on the key alone is constant for a fixed key
and drops out.

A swap of cell i from flavour f to f' adds D(n) = L_f'(i, n) - L_f(i, n) to
every trace, so the new variance is exact and cheap:

    Var(S + D) = Var(S) + 2 Cov(S, D) + Var(D)

Cell states are stored once (uint8, cells x executions); a cell's leakage in
any flavour is a table look-up on its row.

Optimising one cycle moves leakage into the next: cells that are constant at
cycle 2 for a fixed key cost nothing there, and both single-cycle costs made
many of them SLVT, so the designs leak 2.8-27x more at cycle 3
(docs/HANDOFF2AYUSH.md, 11.10). MultiCycleCost therefore adds the whole-trace
variance of several cycles (the same keys and nonces in each), in pW^2,
normalised by the all-RVT value at the first cycle. WholeData supports
cycles 2 and 3. That is enough: eval/netlist_eval.py now stops in any cycle
2-14, and every cycle from 3 to 14 has the same whole-trace variance
(handoff 11.17).
"""
from __future__ import annotations

import time

import numpy as np

from netlist_eval import Core, random_words


CYCLES = (2, 3)     # cycles WholeData can stop in: 2 = "primary", 3 = "secondary"


class WholeData:
    """Logic state of every cell for K keys x n random nonces, in one clock cycle."""

    def __init__(self, core: Core, keys: int = 8, nonces: int = 4096, seed: int = 1,
                 clk_level: int = 0, inputs: str = "hold", chunk: int = 4096, log=print,
                 cycle: int = 2):
        if cycle not in CYCLES:
            raise NotImplementedError(f"cycle {cycle}: WholeData supports only cycles {CYCLES} (cycles 3-14 look alike, handoff 11.17)")
        t0 = time.time()
        rng = np.random.default_rng(seed)
        self.core, self.K, self.n, self.seed, self.cycle = core, keys, nonces, seed, cycle
        self.key0, self.key1 = random_words(rng, keys), random_words(rng, keys)
        ncell = len(core.instances)
        self.statesT = np.zeros((ncell, keys * nonces), dtype=np.uint8)   # row = cell
        for k in range(keys):
            n0, n1 = random_words(rng, nonces), random_words(rng, nonces)
            for lo in range(0, nonces, chunk):
                hi = min(nonces, lo + chunk)
                m = hi - lo
                run = core.run(np.full(m, self.key0[k]), np.full(m, self.key1[k]), n0[lo:hi], n1[lo:hi],
                               clk_level=clk_level, inputs=inputs, secondary=(cycle == 3),
                               seed=seed * 1000003 + k * 1009 + lo)
                st = run.states if cycle == 2 else core.states_of(run.nets_next)
                self.statesT[:, k * nonces + lo:k * nonces + hi] = st.T
        self.lut = core.lut                                                 # (flavours, cells, states)
        self.cols = np.arange(ncell)
        log(f"whole-trace data: cycle {cycle}, {keys} keys x {nonces} nonces, seed {seed}, "
            f"{time.time() - t0:.1f} s")

    def cell_leak(self, f: int, i: int) -> np.ndarray:
        """Leakage of cell i in flavour f for every execution (pW)."""
        return self.lut[f, i, self.statesT[i]]

    def S(self, fidx: np.ndarray, block: int = 256) -> np.ndarray:
        """Total leakage per execution for a flavour index per cell."""
        out = np.zeros(self.statesT.shape[1])
        for lo in range(0, len(fidx), block):
            hi = min(len(fidx), lo + block)
            c = self.cols[lo:hi]
            out += self.lut[fidx[lo:hi, None], c[:, None], self.statesT[lo:hi]].sum(axis=0)
        if np.isnan(out).any():
            raise ValueError("NaN leakage: a cell is in a state the library does not list")
        return out

    def mean_leak(self, block: int = 256) -> np.ndarray:
        """Mean leakage of every cell in every flavour, (flavours, cells)."""
        nfl, ncell = self.lut.shape[0], self.statesT.shape[0]
        out = np.zeros((nfl, ncell))
        for f in range(nfl):
            for lo in range(0, ncell, block):
                hi = min(ncell, lo + block)
                out[f, lo:hi] = self.lut[f, self.cols[lo:hi, None], self.statesT[lo:hi]].mean(axis=1)
        return out

    def whole(self, S: np.ndarray) -> float:
        """Mean over keys of the (unbiased) variance over nonces, pW^2."""
        return float(S.reshape(self.K, self.n).var(axis=1, ddof=1).mean())


class WholeVarCost:
    """Cost for opt/vt_assign.py: whole-trace variance (+ optional leakage term)."""

    def __init__(self, data: WholeData, flavour: dict[str, str], leak_weight: float = 0.0,
                 scale: float | None = None):
        core = data.core
        self.d, self.leak_weight = data, leak_weight
        self.name = "security-whole" + (f"+{leak_weight:g}leak" if leak_weight else "")
        self._col = {inst: k for k, inst in enumerate(core.instances)}
        self._fl = {f: i for i, f in enumerate(core.flavours)}
        self._fidx = core.flavour_index(flavour)
        self._mean = data.mean_leak()
        self._set(data.S(self._fidx))
        if scale is None:
            ref = data.whole(data.S(np.full_like(self._fidx, self._fl["RVT"])))
            scale = ref if ref > 0 else 1.0
        self.scale = scale
        self._commits = 0

    def _set(self, S):
        K, n = self.d.K, self.d.n
        self._S = S
        Sk = S.reshape(K, n)
        self._Sc = Sk - Sk.mean(axis=1, keepdims=True)           # centred per key
        self._var = float((self._Sc ** 2).sum(axis=1).mean() / (n - 1))

    def _new_var(self, D):
        K, n = self.d.K, self.d.n
        Dk = D.reshape(K, n)
        Dc = Dk - Dk.mean(axis=1, keepdims=True)
        # sum((Sc + Dc)^2) = sum(Sc^2) + 2 sum(Sc Dc) + sum(Dc^2)
        add = 2.0 * (self._Sc * Dc).sum(axis=1) + (Dc * Dc).sum(axis=1)
        return self._var + float(add.mean() / (n - 1))

    def _D(self, i, f, nf):
        return self.d.cell_leak(nf, i) - self.d.cell_leak(f, i)

    def delta(self, inst: str, new_flavour: str) -> float:
        i = self._col[inst]
        f, nf = self._fidx[i], self._fl[new_flavour]
        if f == nf:
            return 0.0
        out = (self._new_var(self._D(i, f, nf)) - self._var) / self.scale
        if self.leak_weight:
            out += self.leak_weight * (self._mean[nf, i] - self._mean[f, i])
        return out

    def commit(self, inst: str, new_flavour: str) -> None:
        i = self._col[inst]
        f, nf = self._fidx[i], self._fl[new_flavour]
        if f == nf:
            return
        self._fidx[i] = nf
        self._commits += 1
        if self._commits % 500 == 0:                 # wipe accumulated rounding error
            self._set(self.d.S(self._fidx))
        else:
            self._set(self._S + self._D(i, f, nf))

    def total(self) -> float:
        t = self._var / self.scale
        if self.leak_weight:
            t += self.leak_weight * float(self._mean[self._fidx, np.arange(len(self._fidx))].sum())
        return t

    def whole_pw2(self) -> float:
        return self._var


class MultiCycleCost:
    """Cost for opt/vt_assign.py: whole-trace variance summed over several cycles.

    datas holds one WholeData per cycle, built with the same keys, nonces and
    seed. Each cycle's variance is in pW^2 and all share one scale (the
    all-RVT variance at the first cycle), so a pW^2 counts the same in every
    cycle. The optional leakage term uses each cell's mean leakage averaged
    over the cycles.
    """

    def __init__(self, datas: list[WholeData], flavour: dict[str, str], leak_weight: float = 0.0,
                 scale: float | None = None):
        if len({(d.K, d.n, d.seed) for d in datas}) != 1:
            raise ValueError("every cycle's data must use the same keys, nonces and seed")
        first = datas[0]
        core = first.core
        self.leak_weight = leak_weight
        self.cycles = [d.cycle for d in datas]
        self.name = ("security-whole-cycles-" + "+".join(map(str, self.cycles))
                     + (f"+{leak_weight:g}leak" if leak_weight else ""))
        self._col = {inst: k for k, inst in enumerate(core.instances)}
        self._fl = {f: i for i, f in enumerate(core.flavours)}
        self._fidx = core.flavour_index(flavour)
        if scale is None:
            ref = first.whole(first.S(np.full_like(self._fidx, self._fl["RVT"])))
            scale = ref if ref > 0 else 1.0
        self.scale = scale
        self.parts = [WholeVarCost(d, flavour, leak_weight=0.0, scale=scale) for d in datas]
        self._mean = np.mean([p._mean for p in self.parts], axis=0)     # (flavours, cells)

    def delta(self, inst: str, new_flavour: str) -> float:
        out = sum(p.delta(inst, new_flavour) for p in self.parts)
        if self.leak_weight:
            i = self._col[inst]
            out += self.leak_weight * (self._mean[self._fl[new_flavour], i] - self._mean[self._fidx[i], i])
        return out

    def commit(self, inst: str, new_flavour: str) -> None:
        for p in self.parts:
            p.commit(inst, new_flavour)
        self._fidx[self._col[inst]] = self._fl[new_flavour]

    def total(self) -> float:
        t = sum(p.total() for p in self.parts)
        if self.leak_weight:
            t += self.leak_weight * float(self._mean[self._fidx, np.arange(len(self._fidx))].sum())
        return t

    def whole_pw2(self) -> dict[int, float]:
        """Current whole-trace variance per cycle, pW^2."""
        return {c: p.whole_pw2() for c, p in zip(self.cycles, self.parts)}
