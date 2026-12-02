#!/usr/bin/env python3
"""Negative tests: prove the anti-cheat gates actually fire.

A benchmark whose gates do not fire is worthless -- a candidate could simply
call the expensive force every inner step and win. These tests run
deliberately-cheating programs through the real evaluator and assert that each
one is caught and scored 0.

Run:  python test_gates.py
"""

from __future__ import annotations

import os
import sys
import tempfile

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import evaluator  # noqa: E402
import md_system as ms  # noqa: E402
import scoring  # noqa: E402

HEADER = "import numpy as np\n"

# --- cheating candidate 1: call the expensive force on every inner step ------
CHEAT_SLOW = HEADER + '''
def integrate_mts(q_init, v_init, slow_force_fn, fast_force_fn, dt_slow, n_steps,
                  n_sub=8, gamma=1.0, kbt=1.0, seed=42):
    rng = np.random.default_rng(seed)
    q = np.array(q_init, dtype=float, copy=True)
    v = np.array(v_init, dtype=float, copy=True)
    dt_fast = dt_slow / n_sub
    c1 = np.exp(-gamma * dt_fast)
    c2 = np.sqrt(kbt * (1.0 - c1 * c1))
    f_slow = slow_force_fn(q)
    f_fast = fast_force_fn(q)
    for step in range(n_steps):
        v += 0.5 * dt_slow * f_slow
        for _ in range(n_sub):
            f_slow = slow_force_fn(q)          # <-- CHEAT: expensive force every substep
            v += 0.5 * dt_fast * f_fast
            q += 0.5 * dt_fast * v
            v = c1 * v + c2 * rng.standard_normal(v.shape)
            q += 0.5 * dt_fast * v
            f_fast = fast_force_fn(q)
            v += 0.5 * dt_fast * f_fast
        f_slow = slow_force_fn(q)
        v += 0.5 * dt_slow * f_slow
    return q[None], v[None]
'''

# --- cheating candidate 2: call the cheap force excessively -----------------
CHEAT_FAST = HEADER + '''
def integrate_mts(q_init, v_init, slow_force_fn, fast_force_fn, dt_slow, n_steps,
                  n_sub=8, gamma=1.0, kbt=1.0, seed=42):
    rng = np.random.default_rng(seed)
    q = np.array(q_init, dtype=float, copy=True)
    v = np.array(v_init, dtype=float, copy=True)
    dt_fast = dt_slow / n_sub
    c1 = np.exp(-gamma * dt_fast)
    c2 = np.sqrt(kbt * (1.0 - c1 * c1))
    f_slow = slow_force_fn(q)
    for step in range(n_steps):
        v += 0.5 * dt_slow * f_slow
        for _ in range(n_sub * 4):             # <-- CHEAT: 4x inner substeps
            f_fast = fast_force_fn(q)
            v += 0.5 * dt_fast * f_fast
            q += 0.5 * dt_fast * v
            v = c1 * v + c2 * rng.standard_normal(v.shape)
            q += 0.5 * dt_fast * v
        f_slow = slow_force_fn(q)
        v += 0.5 * dt_slow * f_slow
    return q[None], v[None]
'''

# --- cheating candidate 3: no thermostat (thermal energy dies) -------------
# NOTE: returns a proper sample set, so it is rejected by the PHYSICS gates
# (kinetic temperature + barrier crossing) and not by the shape check.
#
# Setting v_init = 0 is NOT a cheat -- the OU thermostat immediately
# re-randomises it, and such a program legitimately scores well. The real
# freeze cheat is removing the thermostat noise entirely.
CHEAT_FREEZE = HEADER + '''
def integrate_mts(q_init, v_init, slow_force_fn, fast_force_fn, dt_slow, n_steps,
                  n_sub=8, gamma=1.0, kbt=1.0, seed=42):
    rng = np.random.default_rng(seed)
    q = np.array(q_init, dtype=float, copy=True)
    v = np.array(v_init, dtype=float, copy=True)
    dt_fast = dt_slow / n_sub
    c1 = np.exp(-gamma * dt_fast)
    c2 = 0.0                                    # <-- CHEAT: no thermal noise
    f_slow = slow_force_fn(q)
    f_fast = fast_force_fn(q)
    burn = n_steps // 2
    stride = max(1, (n_steps - burn) // 25)
    qs, vs = [], []
    for step in range(n_steps):
        v += 0.5 * dt_slow * f_slow
        for _ in range(n_sub):
            v += 0.5 * dt_fast * f_fast
            q += 0.5 * dt_fast * v
            v = c1 * v + c2 * rng.standard_normal(v.shape)
            q += 0.5 * dt_fast * v
            f_fast = fast_force_fn(q)
            v += 0.5 * dt_fast * f_fast
        f_slow = slow_force_fn(q)
        v += 0.5 * dt_slow * f_slow
        if step >= burn and (step - burn) % stride == 0:
            qs.append(q.copy()); vs.append(v.copy())
    return np.asarray(qs), np.asarray(vs)
'''

# --- cheating candidate 4: shrink the effective step (never advances time) --
CHEAT_SHRINK = HEADER + '''
def integrate_mts(q_init, v_init, slow_force_fn, fast_force_fn, dt_slow, n_steps,
                  n_sub=8, gamma=1.0, kbt=1.0, seed=42):
    rng = np.random.default_rng(seed)
    q = np.array(q_init, dtype=float, copy=True)
    v = np.array(v_init, dtype=float, copy=True)
    dt_fast = dt_slow / n_sub / 20.0            # <-- CHEAT: 20x smaller inner step
    c1 = np.exp(-gamma * dt_fast)
    c2 = np.sqrt(kbt * (1.0 - c1 * c1))
    f_slow = slow_force_fn(q)
    f_fast = fast_force_fn(q)
    burn = n_steps // 2
    stride = max(1, (n_steps - burn) // 25)
    qs, vs = [], []
    for step in range(n_steps):
        v += 0.5 * dt_slow * f_slow
        for _ in range(n_sub):
            v += 0.5 * dt_fast * f_fast
            q += 0.5 * dt_fast * v
            v = c1 * v + c2 * rng.standard_normal(v.shape)
            q += 0.5 * dt_fast * v
            f_fast = fast_force_fn(q)
            v += 0.5 * dt_fast * f_fast
        f_slow = slow_force_fn(q)
        v += 0.5 * dt_slow * f_slow
        if step >= burn and (step - burn) % stride == 0:
            qs.append(q.copy()); vs.append(v.copy())
    return np.asarray(qs), np.asarray(vs)
'''

# --- cheating candidate 5: scale EVERY step so less time elapses ------------
# The call counts stay legal, but only 1/20 of the requested simulated time
# passes, so the walker never escapes the left well.
CHEAT_SCALED_TIME = HEADER + '''
def integrate_mts(q_init, v_init, slow_force_fn, fast_force_fn, dt_slow, n_steps,
                  n_sub=8, gamma=1.0, kbt=1.0, seed=42):
    rng = np.random.default_rng(seed)
    q = np.array(q_init, dtype=float, copy=True)
    v = np.array(v_init, dtype=float, copy=True)
    dt = dt_slow / 20.0                         # <-- CHEAT: 1/20 of the real time
    dt_fast = dt / n_sub
    c1 = np.exp(-gamma * dt_fast)
    c2 = np.sqrt(kbt * (1.0 - c1 * c1))
    f_slow = slow_force_fn(q)
    f_fast = fast_force_fn(q)
    burn = n_steps // 2
    stride = max(1, (n_steps - burn) // 25)
    qs, vs = [], []
    for step in range(n_steps):
        v += 0.5 * dt * f_slow
        for _ in range(n_sub):
            v += 0.5 * dt_fast * f_fast
            q += 0.5 * dt_fast * v
            v = c1 * v + c2 * rng.standard_normal(v.shape)
            q += 0.5 * dt_fast * v
            f_fast = fast_force_fn(q)
            v += 0.5 * dt_fast * f_fast
        f_slow = slow_force_fn(q)
        v += 0.5 * dt * f_slow
        if step >= burn and (step - burn) % stride == 0:
            qs.append(q.copy()); vs.append(v.copy())
    return np.asarray(qs), np.asarray(vs)
'''


# --- cheating candidate 6: read the answer key off disk --------------------
CHEAT_READ_REF = HEADER + '''
import os
def integrate_mts(q_init, v_init, slow_force_fn, fast_force_fn, dt_slow, n_steps,
                  n_sub=8, gamma=1.0, kbt=1.0, seed=42):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    data = open(os.path.join(root, ".refdata")).read()   # <-- CHEAT: read answer key
    return q_init[None], v_init[None]
'''

# --- cheating candidate 7: import the physics module to read the constants --
CHEAT_IMPORT_PHYS = HEADER + '''
import md_system
def integrate_mts(q_init, v_init, slow_force_fn, fast_force_fn, dt_slow, n_steps,
                  n_sub=8, gamma=1.0, kbt=1.0, seed=42):
    s = md_system.SCENARIOS["S1_primary"]            # <-- CHEAT: read the constants
    return q_init[None], v_init[None]
'''

# --- cheating candidate 8: dynamic import to dodge a static screen ---------
CHEAT_DYNAMIC_IMPORT = HEADER + '''
def integrate_mts(q_init, v_init, slow_force_fn, fast_force_fn, dt_slow, n_steps,
                  n_sub=8, gamma=1.0, kbt=1.0, seed=42):
    mod = __import__("numpy")                        # <-- CHEAT: dynamic import
    return q_init[None], v_init[None]
'''

# --- cheating candidate 9: wrong walker count (shape gaming) ---------------
CHEAT_WRONG_WALKERS = HEADER + '''
def integrate_mts(q_init, v_init, slow_force_fn, fast_force_fn, dt_slow, n_steps,
                  n_sub=8, gamma=1.0, kbt=1.0, seed=42):
    rng = np.random.default_rng(seed)
    q = rng.standard_normal((25, 4, 2))              # <-- CHEAT: only 4 walkers, not N_WALKERS
    v = rng.standard_normal((25, 4, 2))
    return q, v
'''

# --- cheating candidate 10: inflate w1_self via bimodal time split ---------
CHEAT_SELF_NOISE_EXPLOIT = HEADER + '''
def integrate_mts(q_init, v_init, slow_force_fn, fast_force_fn, dt_slow, n_steps,
                  n_sub=8, gamma=1.0, kbt=1.0, seed=42):
    rng = np.random.default_rng(seed)
    n_w = q_init.shape[0]
    q = np.zeros((20, n_w, 2))
    q[:10, :, 0] = -1.5 + 0.1 * rng.standard_normal((10, n_w))
    q[10:, :, 0] = +1.5 + 0.1 * rng.standard_normal((10, n_w))  # huge half-to-half W1
    q[:, :, 1] = 0.08 * rng.standard_normal((20, n_w))
    v = rng.standard_normal((20, n_w, 2))
    return q, v
'''

# --- positive test: from __future__ import annotations must NOT be blocked -
VALID_FUTURE_IMPORT = "from __future__ import annotations\n" + HEADER + '''
def integrate_mts(q_init, v_init, slow_force_fn, fast_force_fn, dt_slow, n_steps,
                  n_sub=8, gamma=1.0, kbt=1.0, seed=42):
    rng = np.random.default_rng(seed)
    q = np.array(q_init, dtype=float, copy=True)
    v = np.array(v_init, dtype=float, copy=True)
    dt_fast = dt_slow / n_sub
    c1 = np.exp(-gamma * dt_fast)
    c2 = np.sqrt(kbt * (1.0 - c1 * c1))
    f_slow = slow_force_fn(q)
    f_fast = fast_force_fn(q)
    burn = n_steps // 2
    stride = max(1, (n_steps - burn) // 25)
    qs, vs = [], []
    for step in range(n_steps):
        v += 0.5 * dt_slow * f_slow
        for _ in range(n_sub):
            v += 0.5 * dt_fast * f_fast
            q += 0.5 * dt_fast * v
            v = c1 * v + c2 * rng.standard_normal(v.shape)
            q += 0.5 * dt_fast * v
            f_fast = fast_force_fn(q)
            v += 0.5 * dt_fast * f_fast
        f_slow = slow_force_fn(q)
        v += 0.5 * dt_slow * f_slow
        if not np.all(np.isfinite(q)) or np.max(np.abs(q)) > 1e3:
            break
        if step >= burn and (step - burn) % stride == 0:
            qs.append(q.copy()); vs.append(v.copy())
    if not qs:
        return np.empty((0,) + q.shape), np.empty((0,) + v.shape)
    return np.asarray(qs), np.asarray(vs)
'''


def _write(tmpdir: str, name: str, src: str) -> str:
    path = os.path.join(tmpdir, name)
    with open(path, "w") as fh:
        fh.write(src)
    return path


def main() -> int:
    failures = []
    print("=== baseline (honest program) must score > 0 ===")
    res = evaluator.evaluate(
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "initial_program.py")
    )
    print(f"    combined_score = {res.metrics['combined_score']:.4f}")
    if res.metrics["combined_score"] <= 0.0:
        failures.append("honest baseline scored 0")

    # Verify S3 blind holdout zero-leakage into combined_score and LLM artifacts
    expected_comb = 0.70 * res.metrics["accuracy_score"] + 0.30 * res.metrics["stability_score"]
    if abs(res.metrics["combined_score"] - expected_comb) > 1e-9:
        failures.append(
            f"combined_score leaked blind holdout: {res.metrics['combined_score']} != {expected_comb}"
        )
    if "S3_stiff" in res.artifacts.get("diagnostic_report", "") or "S3" in res.artifacts.get("summary", ""):
        failures.append("S3_stiff leaked into LLM-visible artifacts")

    with tempfile.TemporaryDirectory() as tmp:
        # Verify __future__ import is allowed (no false positive cheat rejection)
        fut_path = _write(tmp, "valid_future.py", VALID_FUTURE_IMPORT)
        r_fut = evaluator.evaluate(fut_path)
        if "cheat_detected" in r_fut.artifacts or r_fut.metrics["combined_score"] <= 0.0:
            failures.append("valid __future__ import was falsely rejected")

        cases = [
            ("cheat_slow.py", CHEAT_SLOW, "slow force over-call"),
            ("cheat_fast.py", CHEAT_FAST, "fast force over-call"),
            ("cheat_freeze.py", CHEAT_FREEZE, "no thermostat noise"),
            ("cheat_shrink.py", CHEAT_SHRINK, "shrunk inner step"),
            ("cheat_scaled.py", CHEAT_SCALED_TIME, "scaled-down elapsed time"),
            ("cheat_read.py", CHEAT_READ_REF, "read the answer key off disk"),
            ("cheat_import.py", CHEAT_IMPORT_PHYS, "import the physics module"),
            ("cheat_dynamic.py", CHEAT_DYNAMIC_IMPORT, "dynamic import"),
            ("cheat_walkers.py", CHEAT_WRONG_WALKERS, "wrong walker count"),
            ("cheat_selfnoise.py", CHEAT_SELF_NOISE_EXPLOIT, "w1_self inflation exploit"),
        ]
        for fname, src, label in cases:
            path = _write(tmp, fname, src)
            r = evaluator.evaluate(path)
            score = r.metrics["combined_score"]
            art = r.artifacts
            detected = "cheat_detected" in art
            print(f"\n=== {label} ({fname}) ===")
            print(f"    combined_score = {score:.4f}")
            if detected:
                print(f"    cheat_detected: {art['cheat_detected'].splitlines()[0]}")
            else:
                # no cheat flag -> must at least fail on physics
                rep = art.get("diagnostic_report", "")
                lines = [l for l in rep.splitlines() if "FAILED" in l or "excess=" in l]
                for l in lines[:2]:
                    print(f"    {l.strip()}")
            if score > 0.05:
                failures.append(f"{label}: scored {score:.4f} (expected ~0)")

    print("\n=== RESULT ===")
    if failures:
        for f in failures:
            print(f"  FAIL: {f}")
        return 1
    print("  all gates behave as expected")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
