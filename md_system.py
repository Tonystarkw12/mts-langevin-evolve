"""Shared physics + reference data for the MTS (multiple-time-step) Langevin benchmark.

Model system
------------
Two coordinates per walker, ``q = (q_s, q_f)``: a slow conformational coordinate
``q_s`` in an asymmetric bounded-curvature double well, and a fast vibrational
coordinate ``q_f``.

Conservative potential::

    U(q_s, q_f) = (a / 2) q_s^2 + h sech^2(b q_s) - tilt q_s
                  + ((w_f^2 + kappa_c) / 2) q_f^2 + lam q_s q_f

Why a bounded-curvature double well instead of quartic ``k(q_s^2 - 1)^2``?
A quartic well has unbounded outer curvature (``12 k q_s^2``), so explicit
Verlet blows up at thermal tail excursions around ``dt ~ 0.27`` even with zero
fast-slow coupling (``lam = kappa_c = 0``). With ``(a/2) q_s^2 + h sech^2(b q_s)``,
the global maximum curvature is strictly bounded by::

    max U_s''(q_s) = a + (2/3) h b^2

so the uncoupled slow mode stays Verlet-stable past ``1.5 * pi / w_f`` across
every scenario, guaranteeing that the baseline failure wall is genuine MTS
resonance rather than a quartic slow-mode Verlet artifact.

Force split (the MTS contract -- this is the whole point)
---------------------------------------------------------
``slow_force`` (expensive, once per outer step):
    slow coordinate q_s:  -a q_s + 2 h b sech^2(b q_s) tanh(b q_s) + tilt
                          - lam q_f
                          + eps tanh(q_s) sech^2(q_f)
    fast coordinate q_f:  -kappa_c q_f - lam q_s       <- slow-on-fast resonance driver
``fast_force`` (cheap, every inner step):
    slow coordinate q_s:  0
    fast coordinate q_f:  -w_f^2 q_f - eps sech^2(q_s) tanh(q_f)

Just as in real molecular dynamics / MLIP-force-field MTS splitting, the
expensive slow/non-bonded force acts on both coordinates (including a residual
stiffness ``kappa_c`` on the fast coordinate with ``kappa_c / w_f > gamma``).
Sampling ``-kappa_c q_f`` only once per outer step triggers classic r-RESPA
parametric resonance right around ``dt ~ pi / sqrt(w_f^2 + kappa_c) ~ 0.9 pi/w_f``
across all scenarios, while ``lam = kappa_c = 0`` remains completely stable.

Non-conservative (curl) perturbation
------------------------------------
``F_nc`` is built from the stream function ``P = eps tanh(q_s) tanh(q_f)`` via
``F_nc = (dP/dq_f, -dP/dq_s)``, so ``div F_nc = 0`` identically. It breaks
detailed balance: the stationary density is NOT ``exp(-beta U)`` and depends
on the true friction ``gamma``. Simply cranking up friction therefore distorts
the stationary distribution; a valid integrator must defeat the resonance while
preserving the Langevin dynamics at the specified ``gamma``.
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
# scenarios: 3 scored (S1, S2, S4_nonlinear) + 2 blind holdouts (S3, S5_nonlinear)
# --------------------------------------------------------------------------
SCENARIOS: Dict[str, dict] = {
    "S1_primary": {
        "desc": "w_f=12, kappa_c=28, lam=3.0, eps=0.25  (linear training, scored)",
        "omega_f": 12.0,
        "kappa_c": 28.0,
        "lam": 3.0,
        "eps_nc": 0.25,
        "nl_mod": 0.0,
        "nl_cubic": 0.0,
        "a_slow": 1.4,
        "h_slow": 2.6,
        "b_slow": 1.4,
        "tilt": 0.25,
    },
    "S2_soft": {
        "desc": "w_f=8, kappa_c=19, lam=2.0, eps=0.15  (different physics, scored -> anti-overfit)",
        "omega_f": 8.0,
        "kappa_c": 19.0,
        "lam": 2.0,
        "eps_nc": 0.15,
        "nl_mod": 0.0,
        "nl_cubic": 0.0,
        "a_slow": 1.4,
        "h_slow": 2.6,
        "b_slow": 1.4,
        "tilt": 0.25,
    },
    "S3_stiff": {
        "desc": "w_f=20, kappa_c=48, lam=4.0, eps=0.20  (linear blind holdout, diagnostic only)",
        "omega_f": 20.0,
        "kappa_c": 48.0,
        "lam": 4.0,
        "eps_nc": 0.20,
        "nl_mod": 0.0,
        "nl_cubic": 0.0,
        "a_slow": 1.4,
        "h_slow": 2.6,
        "b_slow": 1.4,
        "tilt": 0.25,
    },
    "S4_nonlinear": {
        "desc": "w_f=12, kappa_c=28*(1+0.6tanh(q_s))+60q_f^2, lam=3.0, eps=0.25  (state-dependent stiffness, scored)",
        "omega_f": 12.0,
        "kappa_c": 28.0,
        "lam": 3.0,
        "eps_nc": 0.25,
        "nl_mod": 0.6,
        "nl_cubic": 60.0,
        "a_slow": 1.4,
        "h_slow": 2.6,
        "b_slow": 1.4,
        "tilt": 0.25,
    },
    "S5_nonlinear_blind": {
        "desc": "w_f=18, kappa_c=42*(1+0.7tanh(q_s))+80q_f^2, lam=3.5, eps=0.20  (nonlinear blind holdout, diagnostic only)",
        "omega_f": 18.0,
        "kappa_c": 42.0,
        "lam": 3.5,
        "eps_nc": 0.20,
        "nl_mod": 0.7,
        "nl_cubic": 80.0,
        "a_slow": 1.4,
        "h_slow": 2.6,
        "b_slow": 1.4,
        "tilt": 0.25,
    },
}

SCORED_SCENARIOS = ("S1_primary", "S2_soft", "S4_nonlinear")
BLIND_SCENARIOS = ("S3_stiff", "S5_nonlinear_blind")


def slow_potential(qs: np.ndarray, s: dict) -> np.ndarray:
    """Bounded-curvature asymmetric double-well potential U_s(q_s)."""
    a = s["a_slow"]
    h = s["h_slow"]
    b = s["b_slow"]
    tilt = s["tilt"]
    sech2 = 1.0 - np.tanh(b * qs) ** 2
    return 0.5 * a * qs ** 2 + h * sech2 - tilt * qs


def omega_slow_max(s: dict) -> float:
    """Global upper bound on sqrt(U_s''(q_s)) over all q_s in R."""
    curv_max = s["a_slow"] + (2.0 / 3.0) * s["h_slow"] * (s["b_slow"] ** 2)
    return float(np.sqrt(curv_max))


def dt_slow_verlet_cap(name: str) -> float:
    """Largest outer step guaranteed inside the global slow-mode Verlet limit."""
    return 0.9 * 2.0 / omega_slow_max(SCENARIOS[name])


def resonance_scale(name: str) -> float:
    """pi / w_f -- characteristic outer step for fast-mode MTS resonance."""
    return float(np.pi / SCENARIOS[name]["omega_f"])


def fast_eigenfrequency(name: str) -> float:
    """Effective coupled fast eigenfrequency at the right-well bottom."""
    s = SCENARIOS[name]
    w_tot2 = s["omega_f"] ** 2 + s["kappa_c"]
    lam = s["lam"]
    # Evaluate slow curvature near well bottom (~1.0)
    b = s["b_slow"]
    th = np.tanh(b * 1.0)
    sech2 = 1.0 - th * th
    curv_s = s["a_slow"] - 2.0 * s["h_slow"] * (b ** 2) * sech2 * (1.0 - 3.0 * th * th)
    h_mat = np.array([[curv_s, lam], [lam, w_tot2]])
    return float(np.sqrt(np.max(np.linalg.eigvalsh(h_mat))))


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
    kc = s["kappa_c"]
    lam = s["lam"]
    eps = s["eps_nc"]
    nl_mod = float(s.get("nl_mod", 0.0))
    nl_cubic = float(s.get("nl_cubic", 0.0))
    a = s["a_slow"]
    h = s["h_slow"]
    b = s["b_slow"]
    tilt = s["tilt"]
    counter = {"slow_calls": 0, "fast_calls": 0}

    def slow_force(q: np.ndarray) -> np.ndarray:
        counter["slow_calls"] += 1
        qs = q[:, 0]
        qf = q[:, 1]
        th_b = np.tanh(b * qs)
        sech2_b = 1.0 - th_b * th_b
        th_s = np.tanh(qs)
        sech2_s = 1.0 - th_s * th_s
        sech2_f = 1.0 - np.tanh(qf) ** 2
        fs = (
            -a * qs + 2.0 * h * b * sech2_b * th_b + tilt  # bounded-curvature double well
            - lam * qf                                      # fast-to-slow coupling
            + eps * th_s * sech2_f                          # curl part, slow coordinate
        )
        if nl_mod != 0.0:
            # Conservative gradient of 0.5 * kc * nl_mod * tanh(qs) * qf^2
            fs = fs - 0.5 * kc * nl_mod * sech2_s * (qf ** 2)
        ff = (
            -kc * qf * (1.0 + nl_mod * th_s)                # state-dependent slow-on-fast stiffness
            - lam * qs                                      # slow-to-fast bilinear coupling
        )
        if nl_cubic != 0.0:
            ff = ff - nl_cubic * (qf ** 3)                  # anharmonic fast stiffness
        return np.stack([fs, ff], axis=-1)

    def fast_force(q: np.ndarray) -> np.ndarray:
        counter["fast_calls"] += 1
        qs = q[:, 0]
        qf = q[:, 1]
        sech2_s = 1.0 - np.tanh(qs) ** 2
        ff = (
            -w2 * qf                                        # dominant fast harmonic force
            - eps * sech2_s * np.tanh(qf)                   # curl part, fast coordinate
        )
        fs = np.zeros_like(qs)
        return np.stack([fs, ff], axis=-1)

    return slow_force, fast_force, counter


def analytic_qs_samples(name: str, n: int = 200_000, seed: int = 0) -> np.ndarray:
    """Exact equilibrium marginal of the slow coordinate, conservative case (eps=0).

    Includes Gaussian integration over ``q_f`` with total stiffness ``w_f^2 + kappa_c``:
    ``p(q_s) propto exp(-beta U_s(q_s) + beta lam^2 q_s^2 / (2 (w_f^2 + kappa_c)))``.
    """
    s = SCENARIOS[name]
    grid = np.linspace(-3.5, 3.5, 7001)
    u = slow_potential(grid, s)
    w_tot2 = s["omega_f"] ** 2 + s["kappa_c"]
    u = u - 0.5 * (s["lam"] ** 2) * (grid ** 2) / w_tot2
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

    Returns (q_final, v_final, samples).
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
    burn_in_time: float = 40.0,
    n_walkers: int = 4096,
    n_sub: int = 8,
    gamma: float = 1.0,
    seed: int = 12345,
    n_keep: int = 200_000,
    dt_ref: float | None = None,
) -> dict:
    """Converged stationary statistics of a scenario.

    Default reference dt is 1/40 of the resonance scale with 8 inner substeps
    and FSAL force reuse, discarding ``burn_in_time`` so initial relaxation
    from the conservative marginal into the curl steady state is excluded.
    """
    s = SCENARIOS[name]
    if dt_ref is None:
        dt_ref = resonance_scale(name) / 40.0
    n_steps = int(round((total_time + burn_in_time) / dt_ref))
    burn_steps = int(round(burn_in_time / dt_ref))
    rng = np.random.default_rng(seed)

    w_tot = np.sqrt(s["omega_f"] ** 2 + s["kappa_c"])
    qs0 = analytic_qs_samples(name, n_walkers, seed=seed + 1)
    q = np.stack(
        [qs0, rng.standard_normal(n_walkers) / w_tot],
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
    f_slow = slow_f(q)
    f_fast = fast_f(q)
    for step in range(n_steps):
        v += 0.5 * dt_ref * f_slow
        for _ in range(n_sub):
            v += 0.5 * dt_fast * f_fast
            q += 0.5 * dt_fast * v
            v = c1 * v + c2 * rng.standard_normal(v.shape)
            q += 0.5 * dt_fast * v
            f_fast = fast_f(q)
            v += 0.5 * dt_fast * f_fast
        f_slow = slow_f(q)
        v += 0.5 * dt_ref * f_slow

        if step >= burn_steps and (step - burn_steps + 1) % sample_every == 0:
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
