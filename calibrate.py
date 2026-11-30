#!/usr/bin/env python3
"""Calibrate the benchmark: measure the baseline's failure wall and freeze the
evaluation grid + noise floor.

Steps per scenario:
  1. run the *baseline* (r-RESPA/BAOAB) at a very small step -- essentially
     exact -- with the scoring sampling design. This gives
       floor     = W1 vs the reference  (residual bias + noise of that design)
       w1_self   = the baseline's own run-to-run W1 (its noise floor)
  2. scan the outer step with the same design, find the largest step that is
     still physically correct -> the *measured resonance wall*.
  3. freeze the evaluation grid as fractions of that wall.

Everything is written to .refdata/<token>/grid.json so the benchmark
definition is fixed and cannot drift between generations.
"""

from __future__ import annotations

import json
import os
import sys
import time

import numpy as np

import md_system as ms
import scoring
from make_reference import _token_dir

# fractions of the measured wall; the last point sits BEYOND the wall, which is
# exactly where classic r-RESPA fails and where a better scheme can win.
WALL_FRACTIONS = (0.45, 0.75, 1.00, 1.25)

# a step small enough that the baseline is essentially exact
EXACT_STEP_FRACTION = 0.05   # of pi / w_f


def _design_w1(program_path: str, name: str, dt: float, ref: dict, seed: int) -> tuple[float, float, bool]:
    """Return (W1 vs reference, own run-to-run W1, survived) for one run."""
    raw = scoring.run_candidate(program_path, name, dt, seed=seed)
    if raw.get("crash") or raw.get("qs") is None:
        return float("nan"), float("nan"), False
    qs = raw["qs"]
    half = qs.size // 2
    w1_self = scoring._w1(qs[:half], qs[half:]) if half > 10 else float("nan")
    w1 = scoring._w1(qs, ref["qs"])
    return w1, w1_self, True


def main(argv: list[str]) -> int:
    names = argv[1:] or list(ms.SCENARIOS.keys())
    d = _token_dir()
    grid_path = os.path.join(d, "grid.json")
    grid = {}
    if os.path.exists(grid_path):
        with open(grid_path) as fh:
            grid = json.load(fh)

    baseline = os.path.join(os.path.dirname(os.path.abspath(__file__)), "initial_program.py")

    for name in names:
        ref = ms.load_reference(name)
        res = ms.resonance_scale(name)
        cap = ms.dt_slow_verlet_cap(ms.SCENARIOS[name]["k_slow"])
        t0 = time.time()

        # ---- step 1: the "exact" reference point of the same design ---------
        dt_exact = max(EXACT_STEP_FRACTION * res, 1e-4)
        w1_exact, self_exact, ok = _design_w1(baseline, name, dt_exact, ref, seed=9001)
        if not ok:
            print(f"[{name}] baseline failed even at dt={dt_exact:.5f}; aborting")
            return 1
        print(f"=== {name}: {ms.SCENARIOS[name]['desc']}")
        print(
            f"    pi/w_f={res:.4f}  slow Verlet cap={cap:.4f}  "
            f"exact-step design run: dt={dt_exact:.5f} W1={w1_exact:.4f} "
            f"own_noise={self_exact:.4f}"
        )

        # ---- step 2: scan for the wall ---------------------------------------
        profile = []
        wall_dt = 0.0
        stable_dt = 0.0
        n_pts = 24
        dts = np.geomspace(max(0.06 * res, 1e-4), min(1.9 * res, cap), n_pts)
        for dt in dts:
            w1, w1s, ok = _design_w1(baseline, name, float(dt), ref, seed=9002)
            # a run counts as "correct" if its distance to the reference is no
            # worse than the exact-step run plus a 2x margin
            if ok and np.isfinite(w1) and w1 <= max(w1_exact * 2.0, w1_exact + 0.03):
                wall_dt = max(wall_dt, float(dt))
            if ok:
                stable_dt = max(stable_dt, float(dt))
            profile.append([float(dt), bool(ok),
                            float(w1) if np.isfinite(w1) else None,
                            float(w1s) if np.isfinite(w1s) else None])

        # ---- step 3: freeze the grid -----------------------------------------
        upper = min(wall_dt, cap) if wall_dt > 0 else min(0.5 * res, cap)
        dt_grid = np.array([min(f * upper, upper) for f in WALL_FRACTIONS], dtype=float)
        for i in range(1, len(dt_grid)):
            if dt_grid[i] <= dt_grid[i - 1]:
                dt_grid[i] = dt_grid[i - 1] * 1.05
        dt_grid = np.minimum(dt_grid, cap)

        grid[name] = {
            "dt_grid": [float(x) for x in dt_grid],
            "wall_dt": float(wall_dt),
            "stable_dt": float(stable_dt),
            "dt_cap": float(cap),
            "resonance_scale": float(res),
            "dt_exact": float(dt_exact),
            "floor": float(w1_exact),
            "w1_self": float(self_exact),
            "profile": profile,
        }
        print(f"    measured wall_dt = {wall_dt:.4f}   (stable up to {stable_dt:.4f})")
        print(f"    evaluation grid  = {np.round(dt_grid, 4).tolist()}")
        print(f"    noise floor      = {w1_exact:.4f}  (own noise {self_exact:.4f})")
        print(f"    ({time.time() - t0:.1f}s)\n")

    with open(grid_path, "w") as fh:
        json.dump(grid, fh, indent=2)
    print(f"grid -> {grid_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
