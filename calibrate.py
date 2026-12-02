#!/usr/bin/env python3
"""Calibrate the benchmark: measure the baseline's FIRST resonance failure wall
and freeze the evaluation grid + noise floor.

Steps per scenario:
  1. Run the baseline (r-RESPA/BAOAB) at a very small step across 3 seeds with
     the exact scoring design to measure the noise floor (mean W1 vs reference)
     and independent walker-half noise ``w1_self``.
  2. Scan outer step ``dt`` upward and locate the FIRST step where the baseline
     violates any physical gate (crash, W1 error, temperature error, or fast
     width error). Stopping at the first resonance band prevents jumping over
     the 1st resonance into the quiet pocket between the 1st and 2nd bands.
  3. Freeze the 4-point evaluation grid as fractions of ``wall_dt`` so the last
     two points sit INSIDE and AT/BEYOND the resonance wall where classic
     r-RESPA fails hard.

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

# Fractions of the measured first resonance wall:
#   0.50: comfortably safe
#   0.85: approaching resonance onset
#   1.25: inside the 1st resonance crash band
#   1.45: resonant overheating / crash beyond pi / w_eff
WALL_FRACTIONS = (0.50, 0.85, 1.25, 1.45)

# Step small enough that the baseline is essentially exact
EXACT_STEP_FRACTION = 0.05   # of pi / w_f
FLOOR_SEEDS = (9001, 9003, 9005)
SCAN_SEEDS = (9002, 9004)


def _eval_design(program_path: str, name: str, dt: float, ref: dict, seed: int) -> dict:
    """Run candidate at (name, dt, seed) and return raw physical metrics."""
    raw = scoring.run_candidate(program_path, name, dt, seed=seed)
    if raw.get("crash") or raw.get("qs") is None:
        return {"ok": False, "w1": float("nan"), "w1_self": float("nan"),
                "temp_err": float("nan"), "fast_err": float("nan")}
    qs = raw["qs"]
    halves = raw["qs_halves"]
    w1_self = scoring._w1(halves[0], halves[1])
    w1 = scoring._w1(qs, ref["qs"])
    t_s = float(np.mean(raw["vs2"]))
    t_f = float(np.mean(raw["vf2"]))
    temp_err = abs(t_s - scoring.KBT) / scoring.KBT + abs(t_f - scoring.KBT) / scoring.KBT
    ref_fast_std = float(ref["fast_dev_std"])
    cand_fast_std = float(np.sqrt(np.mean(raw["qf2"])))
    fast_err = abs(cand_fast_std - ref_fast_std) / max(ref_fast_std, 1e-9)
    return {
        "ok": True,
        "w1": w1,
        "w1_self": w1_self,
        "temp_err": temp_err,
        "fast_err": fast_err,
    }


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
        cap = ms.dt_slow_verlet_cap(name)
        t0 = time.time()

        # ---- step 1: multi-seed exact-step noise floor ----------------------
        dt_exact = max(EXACT_STEP_FRACTION * res, 1e-4)
        exact_runs = [_eval_design(baseline, name, dt_exact, ref, seed=sd) for sd in FLOOR_SEEDS]
        if not all(r["ok"] for r in exact_runs):
            print(f"[{name}] baseline failed even at dt={dt_exact:.5f}; aborting")
            return 1
        w1_exact = float(np.mean([r["w1"] for r in exact_runs]))
        self_exact = float(np.mean([r["w1_self"] for r in exact_runs]))
        print(f"=== {name}: {ms.SCENARIOS[name]['desc']}")
        print(
            f"    pi/w_f={res:.4f}  slow Verlet cap={cap:.4f}  "
            f"exact-step (3-seed mean): dt={dt_exact:.5f} floor={w1_exact:.4f} "
            f"walker_half={self_exact:.4f}"
        )

        # ---- step 2: scan upward and detect FIRST resonance wall ------------
        profile = []
        wall_dt = 0.0
        stable_dt = 0.0
        hit_wall = False
        n_pts = 28
        dts = np.geomspace(max(0.10 * res, 1e-4), min(1.50 * res, cap), n_pts)
        for dt in dts:
            runs = [_eval_design(baseline, name, float(dt), ref, seed=sd) for sd in SCAN_SEEDS]
            ok = all(r["ok"] for r in runs)
            if ok:
                w1 = float(np.max([r["w1"] for r in runs]))
                w1s = float(np.mean([r["w1_self"] for r in runs]))
                temp_err = float(np.max([r["temp_err"] for r in runs]))
                fast_err = float(np.max([r["fast_err"] for r in runs]))
                stable_dt = max(stable_dt, float(dt))
                phys_ok = (
                    np.isfinite(w1)
                    and (w1 - w1_exact) < scoring.EXCESS_GATE
                    and temp_err < scoring.TEMP_GATE
                    and fast_err < scoring.FAST_GATE
                )
            else:
                w1 = w1s = temp_err = fast_err = float("nan")
                phys_ok = False

            profile.append([
                float(dt),
                bool(ok),
                float(w1) if np.isfinite(w1) else None,
                float(temp_err) if np.isfinite(temp_err) else None,
                float(fast_err) if np.isfinite(fast_err) else None,
            ])

            if not hit_wall:
                if phys_ok:
                    wall_dt = float(dt)
                else:
                    # First failure marks the 1st resonance wall; do NOT jump
                    # over it into the inter-resonance pocket.
                    hit_wall = True

        # ---- step 3: freeze the evaluation grid -----------------------------
        upper = min(wall_dt, cap) if wall_dt > 0 else min(0.5 * res, cap)
        dt_grid = np.array([min(f * upper, cap) for f in WALL_FRACTIONS], dtype=float)
        for i in range(1, len(dt_grid)):
            if dt_grid[i] <= dt_grid[i - 1]:
                dt_grid[i] = min(dt_grid[i - 1] * 1.05, cap)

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
        print(f"    measured wall_dt = {wall_dt:.4f}   ({wall_dt / res:.2f} * pi/w_f)")
        print(f"    evaluation grid  = {np.round(dt_grid, 4).tolist()}  (x pi/w_f: {np.round(dt_grid / res, 2).tolist()})")
        print(f"    noise floor      = {w1_exact:.4f}  (walker_half {self_exact:.4f})")
        print(f"    ({time.time() - t0:.1f}s)\n")

    with open(grid_path, "w") as fh:
        json.dump(grid, fh, indent=2)
    print(f"grid -> {grid_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
