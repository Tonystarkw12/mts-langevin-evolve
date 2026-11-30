"""Shared physics + reference data for the MTS (multiple-time-step) Langevin benchmark.

Model system
------------
Two coordinates per walker, ``q = (q_s, q_f)``: a slow conformational coordinate
``q_s`` in a double well, and a fast vibrational coordinate ``q_f``.

Conservative potential::

    U(q_s, q_f) = k (q_s^2 - 1)^2 - tilt q_s + (w_f^2 / 2) q_f^2 + lam q_s q_f

The bilinear coupling ``lam q_s q_f`` is the classic MTS coupling: the *slow*
coordinate feels a force that oscillates at the fast frequency ``w_f`` but is
only sampled once per outer step. When ``w_f * dt`` approaches pi that
oscillation aliases onto DC, the sampled kicks accumulate coherently, and the
slow coordinate is pumped out of equilibrium. That is the resonance wall.

The coupling is deliberately weak (``lam << w_f^2``) so that the coupled fast
eigenfrequency stays within ~1% of ``w_f``; otherwise the *outer* step would
have to resolve the fast mode directly and no MTS scheme could ever work.

Force split (the MTS contract -- this is the whole point)
---------------------------------------------------------
``slow_force`` (expensive, once per outer step):
    conservative slow force  -4 k q_s (q_s^2 - 1) + tilt
    fast-mode coupling       -lam q_f            <- resonance driver
    curl part on q_s         +eps tanh(q_s) sech^2(q_f)
``fast_force`` (cheap, every inner step):
    conservative fast force  -w_f^2 q_f - lam q_s
    curl part on q_f         -eps sech^2(q_s) tanh(q_f)

Non-conservative (curl) perturbation
------------------------------------
The pair above is a single field ``F_nc`` built from the stream function
``P = eps tanh(q_s) tanh(q_f)`` via ``F_nc = (dP/dq_f, -dP/dq_s)``, so

    div F_nc = d/ds[eps tanh(q_s) sech^2(q_f)] + d/df[-eps sech^2(q_s) tanh(q_f)] = 0

exactly. It is a genuine circulation, not a disguised potential, and it breaks
detailed balance -- so the stationary density is **not** ``exp(-beta U)`` any
more. The benchmark therefore scores against a converged *numerical*
reference. The analytic marginal is kept only as a machinery self-check (it is
the exact answer for the conservative case, up to the coupling correction
factor ``exp(beta lam^2 q_s^2 / (2 w_f^2))``).

Equilibrium facts used by the evaluator
---------------------------------------
* slow mode: ``omega_s = sqrt(8 k) = 3.46`` at the well bottom -> outer Verlet
  stability limit ``dt < 2 / omega_s = 0.577``.
* fast mode: ``w_f``; inner stability needs ``dt_outer / n_sub * w_f < 2``,
  which is slack by a factor of n_sub.
* barrier from the shallow left well: ``U(0) - U(-1) = 1.2 kBT`` -> escape rate
  ~ sqrt(k / 2 pi) exp(-1.2) ~ 0.15 /time, so 60 time units equilibrates a
  left-well start to ~1%.
* the true resonance scale of the *outer* step is measured empirically by
  ``scan_dt.py`` rather than assumed.
"""

from __future__ import annotations

import json
import os
from typing import Callable, Dict, Tuple

import numpy as np

KBT = 1.0
HERE = os.path.dirname(os.path.abspath(__file__))
REFDATA_ROOT = os.path.join(HERE, ".refdata")
ACTIVE_POINTER = os.path.join(REFDATA_ROOT, "active.json")

# --------------------------------------------------------------------------
# scenarios: 2 scored (S1 training + S2 generalization) + 1 blind holdout (S3)
# --------------------------------------------------------------------------
SCENARIOS: Dict[str, dict] = {
    "S1_primary": {
        "desc": "w_f=12, lam=3.0, eps=0.25  (training scenario, scored)",
        "omega_f": 12.0,
        "lam": 3.0,
        "eps_nc": 0.25,
        "k_slow": 1.5,
        "tilt": 0.3,
    },
    "S2_soft": {
        "desc": "w_f=8, lam=2.0, eps=0.15  (different physics, scored -> anti-overfit)",
        "omega_f": 8.0,
        "lam": 2.0,
        "eps_nc": 0.15,
        "k_slow": 1.5,
        "tilt": 0.3,
    },
    "S3_stiff": {
        "desc": "w_f=20, lam=4.0, eps=0.20  (blind holdout, diagnostic only)",
        "omega_f": 20.0,
        "lam": 4.0,
        "eps_nc": 0.20,
        "k_slow": 1.5,
        "tilt": 0.3,
    },
}

SCORED_SCENARIOS = ("S1_primary", "S2_soft")
BLIND_SCENARIOS = ("S3_stiff",)


def omega_slow(k_slow: float) -> float:
    """Angular frequency of the slow mode at the bottom of the double well."""
    return float(np.sqrt(8.0 * k_slow))


def dt_slow_verlet_cap(k_slow: float) -> float:
    """Largest outer step that keeps the slow mode inside the Verlet region."""
    return 0.9 * 2.0 / omega_slow(k_slow)


def resonance_scale(name: str) -> float:
    """pi / w_f -- the outer step at which the fast mode aliases onto DC."""
    return float(np.pi / SCENARIOS[name]["omega_f"])


def fast_eigenfrequency(name: str) -> float:
    """Largest eigenvalue of the coupled stiffness matrix (at the well bottom)."""
    s = SCENARIOS[name]
    w2 = s["omega_f"] ** 2
    k = s["k_slow"]
    lam = s["lam"]
    h = np.array([[8.0 * k - 4.0 * k, -lam], [-lam, w2]])
    return float(np.sqrt(np.max(np.linalg.eigvalsh(h))))


# --------------------------------------------------------------------------
# forces
# --------------------------------------------------------------------------
def make_forces(name: str) -> Tuple[Callable, Callable, dict]:
    """Return (slow_force, fast_force, counter) for a scenario.

    The counter is the anti-cheat ledger: the evaluator checks how many times
    each force was evaluated.
    """
    s = SCENARIOS[name]
    w2 = s["omega_f"] ** 2
    lam = s["lam"]
    eps = s["eps_nc"]
    k = s["k_slow"]
    tilt = s["tilt"]
    counter = {"slow_calls": 0, "fast_calls": 0}

    def slow_force(q: np.ndarray) -> np.ndarray:
        counter["slow_calls"] += 1
        qs = q[:, 0]
        qf = q[:, 1]
        # sech^2 computed as 1/cosh^2 via tanh: sech^2 = 1 - tanh^2 (overflow free)
        sech2_f = 1.0 - np.tanh(qf) ** 2
        fs = (
            -4.0 * k * qs * (qs * qs - 1.0)          # conservative slow force
            + tilt
            - lam * qf                                 # fast-mode coupling (aliased)
            + eps * np.tanh(qs) * sech2_f              # curl part, slow coordinate
        )
        ff = np.zeros_like(qs)                       # curl fast part lives in fast force
        return np.stack([fs, ff], axis=-1)

    def fast_force(q: np.ndarray) -> np.ndarray:
        counter["fast_calls"] += 1
        qs = q[:, 0]
        qf = q[:, 1]
        sech2_s = 1.0 - np.tanh(qs) ** 2
        ff = (
            -w2 * qf                                  # conservative fast force
            - lam * qs                                 # back-reaction on q_s
            - eps * sech2_s * np.tanh(qf)              # curl part, fast coordinate
        )
        fs = np.zeros_like(qs)
        return np.stack([fs, ff], axis=-1)

    return slow_force, fast_force, counter


def analytic_qs_samples(name: str, n: int = 200_000, seed: int = 0) -> np.ndarray:
    """Exact equilibrium marginal of the slow coordinate, conservative case.

    Includes the Gaussian-integration correction from the bilinear coupling:
    ``p(q_s) propto exp(-beta U_slow(q_s) + beta lam^2 q_s^2 / (2 w_f^2))``.
    """
    s = SCENARIOS[name]
    grid = np.linspace(-2.5, 2.5, 4001)
    u = s["k_slow"] * (grid ** 2 - 1.0) ** 2 - s["tilt"] * grid
    u = u - 0.5 * s["lam"] ** 2 * grid ** 2 / s["omega_f"] ** 2
    p = np.exp(-(u - u.min()) / KBT)
    p /= p.sum()
    rng = np.random.default_rng(seed)
    return rng.choice(grid, size=n, p=p)


# --------------------------------------------------------------------------
# reference integrator (same structure as the baseline program)
# --------------------------------------------------------------------------
def reference_integrator(
    q: np.ndarray,
    v: np.ndarray,
    slow_force: Callable,
    fast_force: Callable,
    dt_slow: float,
    n_sub: int,
    n_steps: int,
    gamma: float,
    kbt: float,
    rng: np.random.Generator,
    sample_every: int = 0,
):
    """r-RESPA / BAOAB reference integrator.

    Returns (q_final, v_final, samples or None).
    """
    dt_fast = dt_slow / n_sub
    c1 = np.exp(-gamma * dt_fast)
    c2 = np.sqrt(kbt * (1.0 - c1 * c1))
    f_slow = slow_force(q)
    f_fast = fast_force(q)
    samples = []
    for step in range(n_steps):
        v += 0.5 * dt_slow * f_slow
        for _ in range(n_sub):
            v += 0.5 * dt_fast * f_fast
            q += 0.5 * dt_fast * v
            v = c1 * v + c2 * rng.standard_normal(v.shape)
            q += 0.5 * dt_fast * v
            f_fast = fast_force(q)
            v += 0.5 * dt_fast * f_fast
        f_slow = slow_force(q)
        v += 0.5 * dt_slow * f_slow
        if not np.all(np.isfinite(q)) or np.max(np.abs(q)) > 1e3:
            break
        if sample_every and (step + 1) % sample_every == 0:
            samples.append(q.copy())
    return q, v, samples


def _tau_int(series: np.ndarray, max_lag: int = 60) -> float:
    """Integrated autocorrelation time (in samples) of the slow coordinate,
    averaged over walkers. Diagnostic only -- never used for scoring."""
    x = series - series.mean(axis=0, keepdims=True)
    n = x.shape[0]
    var = np.maximum((x * x).mean(axis=0), 1e-12)
    tau = np.ones(x.shape[1])
    for lag in range(1, min(max_lag, n - 1) + 1):
        c = (x[:-lag] * x[lag:]).mean(axis=0) / var
        tau += 2.0 * c
    return float(np.mean(tau))


def compute_reference(
    name: str,
    total_time: float = 400.0,
    n_walkers: int = 4096,
    n_sub: int = 8,
    gamma: float = 1.0,
    seed: int = 12345,
    n_keep: int = 200_000,
    dt_ref: float | None = None,
) -> dict:
    """Converged stationary statistics of a scenario.

    Default reference dt is 1/40 of the resonance scale (~50 steps per fast
    half period) with 8 inner substeps, so both the MTS splitting error and
    the slow-mode Verlet bias sit far below the sampling noise floor.
    """
    s = SCENARIOS[name]
    if dt_ref is None:
        dt_ref = resonance_scale(name) / 40.0
    n_steps = int(round(total_time / dt_ref))
    rng = np.random.default_rng(seed)

    qs0 = analytic_qs_samples(name, n_walkers, seed=seed + 1)
    q = np.stack(
        [qs0, rng.standard_normal(n_walkers) / s["omega_f"]],
        axis=-1,
    )
    v = np.sqrt(KBT) * rng.standard_normal((n_walkers, 2))

    slow_f, fast_f, _ = make_forces(name)

    sample_every = max(1, int(round(0.5 / dt_ref)))
    qs_samples = []
    dev_sum = dev_sq_sum = ts_sum = tf_sum = 0.0
    n_obs = 0

    dt_fast = dt_ref / n_sub
    c1 = np.exp(-gamma * dt_fast)
    c2 = np.sqrt(KBT * (1.0 - c1 * c1))
    for step in range(n_steps):
        v += 0.5 * dt_ref * slow_f(q)
        for _ in range(n_sub):
            v += 0.5 * dt_fast * fast_f(q)
            q += 0.5 * dt_fast * v
            v = c1 * v + c2 * rng.standard_normal(v.shape)
            q += 0.5 * dt_fast * v
            v += 0.5 * dt_fast * fast_f(q)
        v += 0.5 * dt_ref * slow_f(q)

        if (step + 1) % sample_every == 0:
            dev = q[:, 1]
            qs_samples.append(q[:, 0].copy())
            dev_sum += float(dev.sum())
            dev_sq_sum += float((dev ** 2).sum())
            ts_sum += float((v[:, 0] ** 2).sum())
            tf_sum += float((v[:, 1] ** 2).sum())
            n_obs += n_walkers

    qs_all = np.concatenate(qs_samples)
    half = qs_all.size // 2
    rng2 = np.random.default_rng(seed + 7)
    idx = rng2.choice(qs_all.size, size=min(n_keep, qs_all.size), replace=False)
    qs_keep = qs_all[idx]

    from scipy.stats import wasserstein_distance

    ref_self_w1 = float(wasserstein_distance(qs_all[:half], qs_all[half:]))
    analytic = analytic_qs_samples(name, 200_000, seed=seed + 3)
    ref_vs_analytic = float(wasserstein_distance(qs_keep, analytic))

    return {
        "qs": qs_keep,
        "fast_dev_mean": dev_sum / n_obs,
        "fast_dev_std": float(np.sqrt(max(dev_sq_sum / n_obs, 1e-12))),
        "T_slow": ts_sum / n_obs,
        "T_fast": tf_sum / n_obs,
        "tau": _tau_int(np.asarray(qs_samples[:1500])),
        "ref_self_w1": ref_self_w1,
        "ref_vs_analytic": ref_vs_analytic,
        "dt_ref": dt_ref,
        "n_steps": n_steps,
        "total_time": total_time,
        "n_walkers": n_walkers,
    }


# --------------------------------------------------------------------------
# empirical dt calibration
# --------------------------------------------------------------------------
# Scan settings (calibration only, not part of scoring).
SCAN_N_WALKERS = 256
SCAN_TOTAL_TIME = 30.0
SCAN_N_SUB = 8
W1_GOOD = 0.08          # W1 below this counts as "physically correct"


def scan_dt_grid(
    name: str,
    ref: dict,
    n_points: int = 26,
    dt_min_factor: float = 0.25,
    dt_max_factor: float = 2.6,
    w1_good: float = W1_GOOD,
) -> dict:
    """Measure, empirically, where the baseline integrator breaks.

    Returns a dict with:

    ``profile``   list of (dt, stable, w1, temp_err) for the scanned grid
    ``wall_dt``   largest dt whose W1 is still below ``w1_good``
                  (the resonance wall of the reference scheme)
    ``stable_dt`` largest dt that did not blow up
    ``dt_grid``   the evaluation grid: fractions of ``wall_dt``, clipped below
                  ``stable_dt`` and below the slow-mode Verlet cap

    The grid is defined *relative to the baseline's own failure point*, so the
    hardest evaluation point is exactly where classic r-RESPA stops being
    correct -- which is where a better integrator has something to win.
    """
    from scipy.stats import wasserstein_distance

    s = SCENARIOS[name]
    res = resonance_scale(name)
    cap = dt_slow_verlet_cap(s["k_slow"])
    dts = np.geomspace(
        max(dt_min_factor * res, 1e-4),
        min(dt_max_factor * res, cap),
        n_points,
    )

    profile = []
    stable_dt = 0.0
    wall_dt = 0.0
    for dt in dts:
        n_steps = int(round(SCAN_TOTAL_TIME / dt))
        rng = np.random.default_rng(7000 + int(dt * 1e4))
        q = np.zeros((SCAN_N_WALKERS, 2))
        q[:, 0] = -1.0 + 0.1 * rng.standard_normal(SCAN_N_WALKERS)
        q[:, 1] = rng.standard_normal(SCAN_N_WALKERS) / s["omega_f"]
        v = np.sqrt(KBT) * rng.standard_normal((SCAN_N_WALKERS, 2))
        slow_f, fast_f, _ = make_forces(name)
        try:
            q_t, v_t, samples = reference_integrator(
                q, v, slow_f, fast_f, dt, SCAN_N_SUB, n_steps,
                GAMMA_SCAN, KBT, rng, sample_every=max(1, n_steps // 20),
            )
        except Exception:
            profile.append((float(dt), False, float("nan"), float("nan")))
            continue
        if len(samples) < 5:
            profile.append((float(dt), False, float("nan"), float("nan")))
            continue
        qs = np.concatenate([x[:, 0] for x in samples])
        vv = np.concatenate([x for x in samples])
        if not np.all(np.isfinite(qs)):
            profile.append((float(dt), False, float("nan"), float("nan")))
            continue
        w1 = float(wasserstein_distance(qs, ref["qs"]))
        t_err = abs(float(np.mean(vv[:, 0] ** 2)) - KBT) / KBT + abs(
            float(np.mean(vv[:, 1] ** 2)) - KBT
        ) / KBT
        ok = bool(np.max(np.abs(qs)) < 1e3)
        profile.append((float(dt), ok, w1, float(t_err)))
        if ok:
            stable_dt = max(stable_dt, float(dt))
            if w1 < w1_good:
                wall_dt = max(wall_dt, float(dt))

    if wall_dt <= 0.0:
        wall_dt = stable_dt if stable_dt > 0 else res
    if stable_dt <= 0.0:
        stable_dt = wall_dt

    upper = min(wall_dt, stable_dt, cap)
    # fractions of the wall: the last two points sit AT and BEYOND it, where
    # classic r-RESPA fails -- that is the discriminating regime.
    fractions = (0.45, 0.75, 1.0, 1.25)
    grid = np.array([min(f * upper, upper) for f in fractions], dtype=float)
    # enforce a strict monotonic ladder even when the cap clips everything
    for i in range(1, len(grid)):
        if grid[i] <= grid[i - 1]:
            grid[i] = grid[i - 1] * 1.05
    grid = np.minimum(grid, cap)

    return {
        "profile": profile,
        "wall_dt": float(wall_dt),
        "stable_dt": float(stable_dt),
        "dt_grid": grid,
        "dt_cap": float(cap),
        "resonance_scale": float(res),
    }


GAMMA_SCAN = 1.0


# --------------------------------------------------------------------------
# reference cache (opaque token dir so a candidate cannot read the ground truth)
# --------------------------------------------------------------------------
_SCALAR_KEYS = (
    "fast_dev_mean",
    "fast_dev_std",
    "T_slow",
    "T_fast",
    "tau",
    "ref_self_w1",
    "ref_vs_analytic",
    "dt_ref",
    "n_steps",
    "total_time",
    "n_walkers",
)


def reference_dir() -> str:
    """Directory holding the cached references (opaque token path)."""
    if os.path.exists(ACTIVE_POINTER):
        try:
            with open(ACTIVE_POINTER) as fh:
                info = json.load(fh)
            d = info.get("dir", "")
            if d and os.path.isdir(d):
                return d
        except Exception:
            pass
    return os.path.join(REFDATA_ROOT, "default")


def reference_path(name: str) -> str:
    return os.path.join(reference_dir(), f"{name}.npz")


def save_reference(name: str, ref: dict, directory: str | None = None) -> str:
    d = directory or reference_dir()
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, f"{name}.npz")
    tmp = path + ".tmp.npz"
    np.savez_compressed(
        tmp,
        qs=ref["qs"],
        scalars=np.array([float(ref[k]) for k in _SCALAR_KEYS]),
        meta=json.dumps({"scenario": name, "desc": SCENARIOS[name]["desc"]}),
    )
    os.replace(tmp, path)
    return path


def load_reference(name: str) -> dict:
    path = reference_path(name)
    if not os.path.exists(path):
        raise FileNotFoundError(
            f"missing reference for {name} at {path}; run `python make_reference.py` first"
        )
    z = np.load(path, allow_pickle=False)
    sc = z["scalars"]
    out = {"qs": z["qs"]}
    out.update({k: float(sc[i]) for i, k in enumerate(_SCALAR_KEYS)})
    return out


def reference_exists(name: str) -> bool:
    return os.path.exists(reference_path(name))
