#!/usr/bin/env python3
"""Characterise the failure mode of the classic r-RESPA baseline.

Question: is the instability at large outer step a genuine MTS *resonance*
(the slow coordinate being pumped by the aliased fast force), or an artifact
of the force model / a plain Verlet wall?

Method: for a ladder of outer steps, run the baseline and record
  - the growth of <v_s^2> (slow kinetic temperature) over time
  - the growth of the slow coordinate |q_s|
  - the energy of the fast mode
A resonance wall shows the SLOW coordinate running away while the fast mode
stays sane; a Verlet wall shows the fast mode blowing up first.
"""

from __future__ import annotations

import numpy as np

import md_system as ms


def run_trace(name: str, dt: float, n_walkers: int = 256, t_total: float = 40.0,
              n_sub: int = 8, seed: int = 7, start: str = "eq"):
    s = ms.SCENARIOS[name]
    rng = np.random.default_rng(seed)
    q = np.zeros((n_walkers, 2))
    if start == "eq":
        q[:, 0] = ms.analytic_qs_samples(name, n_walkers, seed=seed)
    else:
        q[:, 0] = -0.94 + 0.1 * rng.standard_normal(n_walkers)
    w_tot = np.sqrt(s["omega_f"] ** 2 + s["kappa_c"])
    q[:, 1] = rng.standard_normal(n_walkers) / w_tot
    v = np.sqrt(ms.KBT) * rng.standard_normal((n_walkers, 2))

    slow_f, fast_f, _ = ms.make_forces(name)
    n_steps = int(round(t_total / dt))
    dt_fast = dt / n_sub
    c1 = np.exp(-ms.KBT * 0 + -1.0 * dt_fast)
    c2 = np.sqrt(ms.KBT * (1.0 - c1 * c1))
    f_slow = slow_f(q)
    f_fast = fast_f(q)

    trace = []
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
        if not np.all(np.isfinite(q)):
            trace.append((step * dt, np.nan, np.nan, np.nan, np.nan))
            break
        if (step + 1) % max(1, n_steps // 20) == 0:
            trace.append(
                (
                    (step + 1) * dt,
                    float(np.mean(v[:, 0] ** 2)),
                    float(np.mean(v[:, 1] ** 2)),
                    float(np.mean(np.abs(q[:, 0]))),
                    float(np.mean(q[:, 1] ** 2)),
                )
            )
    return np.asarray(trace)


def main() -> None:
    for name in ("S1_primary", "S2_soft", "S3_stiff"):
        s = ms.SCENARIOS[name]
        res = ms.resonance_scale(name)
        cap = ms.dt_slow_verlet_cap(name)
        print(f"\n########## {name}: {s['desc']}")
        print(f"  pi/w_f = {res:.4f}   slow Verlet cap = {cap:.4f}   kappa_c={s['kappa_c']} lam={s['lam']}")
        for frac in (0.5, 0.75, 0.90, 1.0, 1.15, 1.25):
            dt = min(frac * res, cap)
            tr = run_trace(name, dt)
            if tr.size == 0:
                print(f"  dt={dt:.4f} (x{frac}): no data")
                continue
            t, ts, tf, absq, qf2 = tr.T
            tail = slice(len(ts) // 2, None)
            blew = not np.all(np.isfinite(tr))
            print(
                f"  dt={dt:.4f} (x{frac:.2f}): "
                f"T_slow {ts[0]:8.3f} -> {np.nanmean(ts[tail]):10.3f} | "
                f"T_fast {tf[0]:7.3f} -> {np.nanmean(tf[tail]):9.3f} | "
                f"<|q_s|> {np.nanmean(absq[tail]):8.3f} | "
                f"<q_f^2> {np.nanmean(qf2[tail]):9.4f}"
                + ("   *** BLEW UP ***" if blew else "")
            )


if __name__ == "__main__":
    main()
