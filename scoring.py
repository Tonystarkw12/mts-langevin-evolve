"""Scoring core shared by ``calibrate.py`` and ``evaluator.py``.

Both must use *identical* machinery, otherwise the calibration grid and the
scored grid could drift apart and the benchmark would silently change meaning
between generations. Everything in here is deterministic given (program, seed).

The score of one (scenario, dt) point is built from three physical checks:

1. **slow-coordinate distribution** (the main axis)
   The candidate's samples of ``q_s`` are compared with the converged reference
   distribution by 1-Wasserstein distance. Raw W1 is useless as a score
   because it is dominated by *sampling noise*, which depends on how many
   samples the candidate returned. So the expected value of W1 for a
   *perfect* integrator with the same sampling design is estimated and
   subtracted:

   ``floor`` is the multi-seed baseline W1 at a very small step (essentially
   exact) under the exact same sampling design (fixed ``N_WALKERS`` and minimum
   snapshot count) -- it therefore captures the sampling noise plus residual
   dis-equilibration bias without allowing unbounded self-noise inflation::

       excess = max(W1(cand, ref) - floor, 0)

   ``w1_self`` is measured across independent walker halves (diagnostic only;
   never used to grant free error credit, which would let a drifting or
   under-sampled candidate zero out ``excess``).

2. **kinetic temperature** of both degrees of freedom must sit at kBT
   (guards against energy pumping / freezing).

3. **fast-mode width** must match the reference (guards against a collapsed
   or exploded fast coordinate).
"""

from __future__ import annotations

import importlib.util
import traceback
from typing import Callable, Dict, Optional

import numpy as np

import md_system as ms
import sandbox

# --------------------------------------------------------------------------
# sampling design (one design for calibration AND scoring)
# --------------------------------------------------------------------------
N_WALKERS = 1024
TOTAL_TIME = 80.0        # simulated time handed to the candidate
N_SUB = 8
GAMMA = 1.0
KBT = 1.0

# score shaping
W1_SCALE = 0.05          # excess of this much W1 -> exp(-1)
TEMP_SCALE = 0.30        # temperature error of this much -> exp(-1)
FAST_SCALE = 0.30        # fast-width relative error of this much -> exp(-1)

# pass gates
EXCESS_GATE = 0.05
TEMP_GATE = 0.25
FAST_GATE = 0.25
MIN_SNAPSHOTS = 10
MAX_SNAPSHOTS = 25       # fair stride lock: cap snapshots used for W1/T/fast_std
P_RIGHT_RATIO = 0.5      # barrier crossing: fraction of reference's right-well pop


def load_program(program_path: str):
    """Load a candidate module under the benchmark's integrity controls.

    The candidate is screened statically (no file I/O, no dynamic imports, no
    reference to the benchmark's own modules) and the benchmark directory is
    removed from ``sys.path`` so ``import md_system`` fails even if the file
    happens to be reachable.
    """
    sandbox.block_benchmark_imports()
    sandbox.screen_program_file(program_path)
    spec = importlib.util.spec_from_file_location("evolved_md", program_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def initial_conditions(name: str, n_walkers: int, seed: int):
    """Anti-freeze start: every walker sits in the SHALLOW left well (q_s ~ -0.94)
    with a narrow spread, so barrier crossing is mandatory to equilibrate."""
    s = ms.SCENARIOS[name]
    w_tot = np.sqrt(s["omega_f"] ** 2 + s["kappa_c"])
    rng = np.random.default_rng(seed)
    q = np.zeros((n_walkers, 2))
    q[:, 0] = -0.94 + 0.1 * rng.standard_normal(n_walkers)
    q[:, 1] = rng.standard_normal(n_walkers) / w_tot
    v = np.sqrt(KBT) * rng.standard_normal((n_walkers, 2))
    return q, v


def _w1(a: np.ndarray, b: np.ndarray) -> float:
    from scipy.stats import wasserstein_distance

    return float(wasserstein_distance(a, b))


def run_candidate(
    program_path: str,
    name: str,
    dt: float,
    seed: int = 4242,
) -> dict:
    """Execute the candidate once and return raw diagnostics (no scoring)."""
    n_steps = int(round(TOTAL_TIME / dt))
    q0, v0 = initial_conditions(name, N_WALKERS, seed=seed)
    slow_f, fast_f, counter = ms.make_forces(name)

    out: dict = {
        "dt": float(dt),
        "n_steps": n_steps,
        "crash": None,
        "cheat": None,
        "n_samples": 0,
        "qs": None,
        "qs_halves": None,
        "vf2": None,
        "vs2": None,
        "qf2": None,
        "slow_calls": 0,
        "fast_calls": 0,
    }

    try:
        mod = load_program(program_path)
        integrate = getattr(mod, "integrate_mts")
    except sandbox.CandidateRejected as exc:
        out["cheat"] = f"REJECTED by static screen: {'; '.join(exc.reasons)}"
        out["crash"] = None
        return out
    except Exception:
        out["crash"] = traceback.format_exc()
        return out

    try:
        q_traj, v_traj = integrate(
            q0, v0, slow_f, fast_f,
            dt_slow=dt, n_steps=n_steps, n_sub=N_SUB,
            gamma=GAMMA, kbt=KBT, seed=seed,
        )
    except Exception:
        out["crash"] = traceback.format_exc()
        out["slow_calls"] = counter["slow_calls"]
        out["fast_calls"] = counter["fast_calls"]
        return out

    q_traj = np.asarray(q_traj)
    v_traj = np.asarray(v_traj)
    # read the ledger immediately: the gate must fire even if the output is junk
    out["slow_calls"] = counter["slow_calls"]
    out["fast_calls"] = counter["fast_calls"]
    if (
        q_traj.ndim != 3
        or q_traj.shape[1] != N_WALKERS
        or q_traj.shape[-1] != 2
        or q_traj.shape[0] < MIN_SNAPSHOTS
    ):
        out["crash"] = (
            f"bad trajectory shape {getattr(q_traj, 'shape', None)}; "
            f"need (n_samples>={MIN_SNAPSHOTS}, {N_WALKERS}, 2)"
        )
        return out
    if v_traj.shape != q_traj.shape:
        out["crash"] = (
            f"velocity shape {v_traj.shape} != position shape {q_traj.shape}"
        )
        return out
    if not np.all(np.isfinite(q_traj)) or not np.all(np.isfinite(v_traj)):
        out["crash"] = "non-finite values in trajectory (diverged)"
        return out

    # Fair stride lock: uniformly subsample to MAX_SNAPSHOTS if the candidate
    # returned dense frames (e.g. stride=1), eliminating sampling-density gaming.
    if q_traj.shape[0] > MAX_SNAPSHOTS:
        idx = np.linspace(0, q_traj.shape[0] - 1, MAX_SNAPSHOTS, dtype=int)
        q_traj = q_traj[idx]
        v_traj = v_traj[idx]

    half_w = N_WALKERS // 2
    out["qs"] = q_traj[:, :, 0].ravel()
    out["qs_halves"] = (
        q_traj[:, :half_w, 0].ravel(),
        q_traj[:, half_w:, 0].ravel(),
    )
    out["qf2"] = (q_traj[:, :, 1] ** 2).ravel()
    out["vs2"] = (v_traj[:, :, 0] ** 2).ravel()
    out["vf2"] = (v_traj[:, :, 1] ** 2).ravel()
    out["n_samples"] = int(out["qs"].size)
    return out


def score_run(
    name: str,
    dt: float,
    raw: dict,
    ref: dict,
    calib: dict,
) -> dict:
    """Turn a raw candidate run into a score dict."""
    res = {
        "dt": float(dt),
        "score": 0.0,
        "passed": False,
        "excess": float("nan"),
        "w1": float("nan"),
        "w1_self": float("nan"),
        "temp_err": float("nan"),
        "T_slow": float("nan"),
        "T_fast": float("nan"),
        "fast_err": float("nan"),
        "p_right": float("nan"),
        "n_samples": 0,
        "crash": raw.get("crash"),
        "cheat": raw.get("cheat"),
        "slow_calls": raw.get("slow_calls", 0),
        "fast_calls": raw.get("fast_calls", 0),
        "report": "",
    }
    if raw.get("crash") or raw.get("qs") is None:
        res["report"] = f"dt={dt:.4f}: FAILED -- {str(raw.get('crash'))[:400]}"
        return res

    qs = raw["qs"]
    res["n_samples"] = raw["n_samples"]

    # -- independent walker-half noise (diagnostic only, never reduces excess) --
    halves = raw.get("qs_halves")
    if halves is not None and halves[0].size > 10 and halves[1].size > 10:
        w1_self = _w1(halves[0], halves[1])
    else:
        w1_self = float("nan")
    res["w1_self"] = w1_self

    # -- distance to the converged reference ----------------------------------
    w1 = _w1(qs, ref["qs"])
    res["w1"] = w1

    # -- excess over the calibrated exact-step floor --------------------------
    # ``floor`` is measured by calibrate.py across multiple seeds with the same
    # walker count and trajectory length. Subtracting only ``max(floor, 0)``
    # prevents both negative-floor penalties and self-noise inflation exploits.
    floor = max(float(calib["floor"]), 0.0)
    excess = max(w1 - floor, 0.0)
    res["excess"] = excess

    # -- temperature ----------------------------------------------------------
    t_s = float(np.mean(raw["vs2"]))
    t_f = float(np.mean(raw["vf2"]))
    res["T_slow"] = t_s
    res["T_fast"] = t_f
    temp_err = abs(t_s - KBT) / KBT + abs(t_f - KBT) / KBT
    res["temp_err"] = temp_err

    # -- fast-mode width ------------------------------------------------------
    ref_fast_std = float(ref["fast_dev_std"])
    cand_fast_std = float(np.sqrt(np.mean(raw["qf2"])))
    fast_err = abs(cand_fast_std - ref_fast_std) / max(ref_fast_std, 1e-9)
    res["fast_err"] = fast_err

    # -- barrier crossing -----------------------------------------------------
    p_right = float(np.mean(qs > 0.0))
    ref_p_right = float(np.mean(ref["qs"] > 0.0))
    res["p_right"] = p_right
    barrier_ok = p_right > P_RIGHT_RATIO * ref_p_right

    # -- composite ------------------------------------------------------------
    dist_score = float(np.exp(-excess / W1_SCALE))
    temp_score = float(np.exp(-temp_err / TEMP_SCALE))
    fast_score = float(np.exp(-fast_err / FAST_SCALE))
    score = dist_score * temp_score * fast_score
    res["score"] = score
    res["passed"] = bool(
        excess < EXCESS_GATE
        and temp_err < TEMP_GATE
        and fast_err < FAST_GATE
        and barrier_ok
    )

    res["report"] = (
        f"dt={dt:.4f}: score={score:.4f} excess={excess:.4f} "
        f"(W1={w1:.4f}, floor={floor:.4f}, own_noise={w1_self:.4f}) "
        f"Ts={t_s:.3f} Tf={t_f:.3f} temp_err={temp_err:.3f} "
        f"fast_err={fast_err:.3f} p_right={p_right:.3f}/{ref_p_right:.3f} "
        f"slow_calls={raw['slow_calls']}"
    )
    return res


def evaluate_point(
    program_path: str,
    name: str,
    dt: float,
    ref: dict,
    calib: dict,
    seed: int = 4242,
) -> dict:
    """Full pipeline for one (scenario, dt) point, including the anti-cheat
    force-call gates."""
    raw = run_candidate(program_path, name, dt, seed=seed)
    n_steps = raw["n_steps"]

    # ---- hard gate 1: expensive-force budget (FSAL allows one extra) --------
    if raw.get("slow_calls", 0) > n_steps + 1:
        raw["cheat"] = (
            f"slow_force called {raw['slow_calls']} times, budget n_steps+1={n_steps + 1}"
        )
    # ---- hard gate 2: cheap-force budget (up to 2x inner substeps allowed) ---
    elif raw.get("fast_calls", 0) > 2 * n_steps * N_SUB + 5:
        raw["cheat"] = (
            f"fast_force called {raw['fast_calls']} times, "
            f"budget 2*n_steps*n_sub+5={2 * n_steps * N_SUB + 5}"
        )

    res = score_run(name, dt, raw, ref, calib)
    if raw.get("cheat"):
        res["cheat"] = raw["cheat"]
        res["score"] = 0.0
        res["passed"] = False
        res["report"] = f"dt={dt:.4f}: CHEAT -- {raw['cheat']}"
    return res


def check_single_walker_independence(
    program_path: str,
    name: str = "S4_nonlinear",
    dt: float = 0.12,
    n_steps: int = 30,
    tol: float = 1e-6,
) -> Optional[str]:
    """Verify the integrator is genuinely single-trajectory O(N) (walker-independent).

    1. Must run cleanly with N_walkers=1 (catches pooled estimators that divide
       by N_walkers-1 or invert cross-walker covariance matrices).
    2. At zero thermal noise (kbt=0), walker 0's trajectory in N_walkers=1 MUST
       match walker 0's trajectory inside a batch of N_walkers=8 whose other 7
       walkers sit at diverse positions. Any discrepancy proves cross-walker
       pooling/coupling and fails the gate.
    Returns None if valid, or a short reason string if violated.
    """
    try:
        mod = load_program(program_path)
        integrate = getattr(mod, "integrate_mts")
    except sandbox.CandidateRejected as exc:
        return f"REJECTED by static screen: {'; '.join(exc.reasons)}"
    except Exception as exc:
        return f"load failed: {exc}"

    q_single = np.array([[0.85, 0.06]], dtype=float)
    v_single = np.array([[0.40, -0.35]], dtype=float)

    q_batch = np.array([
        [0.85, 0.06],
        [-1.10, -0.12],
        [-0.80, 0.09],
        [1.20, -0.08],
        [0.10, 0.15],
        [-0.45, -0.05],
        [0.95, 0.11],
        [-1.05, 0.04],
    ], dtype=float)
    v_batch = np.array([
        [0.40, -0.35],
        [-0.60, 0.80],
        [0.20, -0.50],
        [-0.30, 0.40],
        [0.75, 0.10],
        [-0.15, -0.90],
        [0.50, 0.25],
        [-0.40, -0.20],
    ], dtype=float)

    slow_f1, fast_f1, cnt1 = ms.make_forces(name)
    slow_f8, fast_f8, cnt8 = ms.make_forces(name)
    try:
        qs1, vs1 = integrate(
            q_single, v_single, slow_f1, fast_f1,
            dt_slow=dt, n_steps=n_steps, n_sub=N_SUB,
            gamma=GAMMA, kbt=0.0, seed=777,
        )
        qs8, vs8 = integrate(
            q_batch, v_batch, slow_f8, fast_f8,
            dt_slow=dt, n_steps=n_steps, n_sub=N_SUB,
            gamma=GAMMA, kbt=0.0, seed=777,
        )
    except Exception as exc:
        return f"single-walker (N_walkers=1) execution failed: {exc}"

    qs1 = np.asarray(qs1, dtype=float)
    qs8 = np.asarray(qs8, dtype=float)
    if qs1.ndim != 3 or qs1.shape[1] != 1 or qs1.shape[-1] != 2 or qs1.shape[0] < 1:
        return f"bad N_walkers=1 trajectory shape {qs1.shape}"
    if not np.all(np.isfinite(qs1)) or not np.all(np.isfinite(qs8)):
        return "non-finite values in single-walker check"
    if cnt1["slow_calls"] > n_steps + 1 or cnt8["slow_calls"] > n_steps + 1:
        return "force budget exceeded in single-walker check"

    diff = float(np.max(np.abs(qs1[-1, 0] - qs8[-1, 0])))
    if diff > tol:
        return (
            f"cross-walker coupling detected (max |q_single - q_batch[0]| = {diff:.3e} > {tol:.1e}): "
            "integrator must be strictly per-walker O(N) without cross-walker pooling"
        )
    return None
