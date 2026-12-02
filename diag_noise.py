#!/usr/bin/env python3
"""Diagnostic: how big is the W1 *sampling-noise* floor for a given sampling
design, and how much of the W1 gap is leftover dis-equilibration?

This decides the evaluator's walker count / trajectory length / sample
interval. Without this, the benchmark would measure noise instead of physics.
"""

from __future__ import annotations

import time

import numpy as np
from scipy.stats import wasserstein_distance

import md_system as ms

SCEN = "S1_primary"
DT = 0.05          # a comfortably small step: integrator error ~ 0
T_EQ = 60.0        # candidate equilibration window
T_SAMP = 40.0      # candidate sampling window


def run(n_walkers: int, dt: float, t_total: float, start: str, seed: int, sample_interval: float):
    s = ms.SCENARIOS[SCEN]
    rng = np.random.default_rng(seed)
    if start == "left":
        q = np.zeros((n_walkers, 2))
        q[:, 0] = -0.94 + 0.1 * rng.standard_normal(n_walkers)
    else:  # equilibrium-ish start
        q = np.zeros((n_walkers, 2))
        q[:, 0] = ms.analytic_qs_samples(SCEN, n_walkers, seed=seed)
    w_tot = np.sqrt(s["omega_f"] ** 2 + s["kappa_c"])
    q[:, 1] = rng.standard_normal(n_walkers) / w_tot
    v = np.sqrt(ms.KBT) * rng.standard_normal((n_walkers, 2))

    slow_f, fast_f, _ = ms.make_forces(SCEN)
    n_sub = 8
    n_steps = int(round(t_total / dt))
    every = max(1, int(round(sample_interval / dt)))
    dt_fast = dt / n_sub
    c1 = np.exp(-ms.KBT * 0 + -1.0 * dt_fast)
    c2 = np.sqrt(ms.KBT * (1.0 - c1 * c1))
    f_slow = slow_f(q)
    f_fast = fast_f(q)
    out_q = []
    out_v = []
    for step in range(n_steps):
        v += 0.5 * dt * f_slow
        for _ in range(n_sub):
            v += 0.5 * dt_fast * f_fast
            q += 0.5 * dt_fast * v
            v = c1 * v + c2 * rng.standard_normal(v.shape)
            q += 0.5 * dt_fast * v
            f_fast = fast_f(q)
            v += 0.5 * dt_fast * f_fast
        f_slow = slow_f(q)
        v += 0.5 * dt * f_slow
        if (step + 1) % every == 0:
            out_q.append(q.copy())
            out_v.append(v.copy())
    return np.asarray(out_q), np.asarray(out_v)


def main() -> None:
    ref = ms.load_reference(SCEN)
    print(f"reference: {ref['qs'].size} samples, "
          f"self-W1 floor {ref['ref_self_w1']:.4f}\n")

    print("A) noise floor: two INDEPENDENT runs, same sampling design")
    print(f"{'walkers':>8} {'T_samp':>7} {'interval':>9} {'W1(A,B)':>9} {'W1(A,ref)':>10} {'time':>6}")
    for n_w in (256, 512, 1024, 2048):
        for interval in (1.0, 2.5, 5.0):
            t0 = time.time()
            qa, _ = run(n_w, DT, T_SAMP, "eq", 111, interval)
            qb, _ = run(n_w, DT, T_SAMP, "eq", 222, interval)
            sa = qa[:, :, 0].ravel()
            sb = qb[:, :, 0].ravel()
            w_ab = float(wasserstein_distance(sa, sb))
            w_ref = float(wasserstein_distance(sa, ref["qs"]))
            print(f"{n_w:>8} {T_SAMP:>7} {interval:>9} {w_ab:>9.4f} {w_ref:>10.4f} {time.time()-t0:>6.1f}")

    print("\nB) leftover dis-equilibration: start LEFT well, sample after T_eq")
    print(f"{'T_eq':>6} {'walkers':>8} {'interval':>9} {'W1(left,ref)':>13} {'p_right':>8}")
    for t_eq in (30.0, 60.0, 100.0, 150.0):
        n_w = 1024
        interval = 2.5
        t0 = time.time()
        qa, _ = run(n_w, DT, t_eq + T_SAMP, "left", 333, interval)
        tail = qa[qa.shape[0] // 2:, :, 0].ravel()
        w = float(wasserstein_distance(tail, ref["qs"]))
        print(f"{t_eq:>6} {n_w:>8} {interval:>9} {w:>13.4f} {np.mean(tail>0):>8.3f}  ({time.time()-t0:.0f}s)")

    print("\nC) cost model (walker-time units per evaluation point)")
    for n_w, t_tot in ((512, 60.0), (1024, 60.0), (1024, 100.0), (2048, 60.0)):
        print(f"  walkers={n_w:5d} T={t_tot:5.0f} -> {n_w*t_tot:9.0f} walker-time units")


if __name__ == "__main__":
    main()
