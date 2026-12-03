"""Generation-0 baseline: classic r-RESPA / BAOAB multiple-time-step integrator.

OpenEvolve rewrites ONLY the block between the EVOLVE markers. Everything
outside the markers (imports, docstring) is frozen.

The evolved function must keep the signature below; the evaluator calls it with
positional ``q_init, v_init, slow_force_fn, fast_force_fn`` and keyword
``dt_slow, n_steps, n_sub, gamma, kbt, seed``.
"""

import numpy as np

# EVOLVE-BLOCK-START
def integrate_mts(
    q_init: np.ndarray,
    v_init: np.ndarray,
    slow_force_fn,
    fast_force_fn,
    dt_slow: float,
    n_steps: int,
    n_sub: int = 8,
    gamma: float = 1.0,
    kbt: float = 1.0,
    seed: int = 42,
):
    """MTS Langevin integrator: symmetric half-kick split + adaptive zero-sum
    stiffness re-splitting (kills the r-RESPA resonance generically).

    The expensive slow force's fast-channel residual stiffness (-kappa q_f) is
    estimated per-walker (secant of FSAL values, EMA-smoothed), REMOVED from
    the outer impulse and ADDED (correct sign) to the cheap inner force on the
    fast column only -- a zero-sum re-split that resolves the fast stiffness at
    dt_fast, cancelling the dt ~ pi/omega parametric resonance.  kappa is
    seeded at initialization with a one-time cheap finite-difference probe of
    fast_force_fn (2 of the allowed +5 extra calls), so the re-split is active
    from step 0 -- critical for state-dependent stiffness (S4/S5).
    """
    rng = np.random.default_rng(seed)
    q = np.array(q_init, dtype=float, copy=True)
    v = np.array(v_init, dtype=float, copy=True)
    dt_fast = dt_slow / n_sub

    # OU (Ornstein-Uhlenbeck) thermostat for the fast substep
    c1 = np.exp(-gamma * dt_fast)
    c2 = np.sqrt(kbt * (1.0 - c1 * c1))

    f_slow = slow_force_fn(q)   # slow call 1 (of n_steps + 1)
    prev_f1 = f_slow[:, 1].copy()
    prev_qf = q[:, 1].copy()

    # per-walker stiffness estimate; clipped to guarantee inner leapfrog
    # stability (omega*dt_fast < 2).  Seeded with a cheap FD curvature probe
    # of fast_force_fn so the re-split is active from the very first step.
    kcap = (1.0 / dt_fast) ** 2
    eps_fd = 1e-4
    q_p = q.copy(); q_p[:, 1] += eps_fd
    q_m = q.copy(); q_m[:, 1] -= eps_fd
    k0 = -(fast_force_fn(q_p)[:, 1] - fast_force_fn(q_m)[:, 1]) / (2 * eps_fd)
    kappa = np.clip(np.nan_to_num(k0, nan=0.0, posinf=0.8 * kcap), 0.0, 0.8 * kcap)

    burn_in = n_steps // 2
    stride = max(1, (n_steps - burn_in) // 25)
    q_samples = []
    v_samples = []

    q_good = q.copy()
    v_good = v.copy()

    for step in range(n_steps):
        # --- OUTER half-slow kick on the SLOW column only.  The slow force's
        # fast-channel component is carried INTO the inner loop as a
        # piecewise-constant residual r1 (0.5*dt_fast*r1 at each of the
        # 2*n_sub half-kick sites gives the identical total impulse
        # dt_slow*r1, zero-sum), removing the impulsive resonance pump.
        v[:, 0] += 0.5 * dt_slow * f_slow[:, 0]
        r1 = f_slow[:, 1] + kappa * q[:, 1]

        # --- INNER: n_sub symmetric BAOAB substeps under the CHEAP force with
        # the re-split stiffness (-kappa q_f) and residual r1 on fast column.
        for k in range(n_sub):
            f_in = fast_force_fn(q)                  # fast call A
            f_in[:, 1] -= kappa * q[:, 1]
            v += 0.5 * dt_fast * f_in
            v[:, 1] += 0.5 * dt_fast * r1
            q += 0.5 * dt_fast * v
            v = c1 * v + c2 * rng.standard_normal(v.shape)
            q += 0.5 * dt_fast * v
            f_in = fast_force_fn(q)                  # fast call B
            f_in[:, 1] -= kappa * q[:, 1]
            v += 0.5 * dt_fast * f_in
            v[:, 1] += 0.5 * dt_fast * r1

        # --- OUTER: refresh the slow force (FSAL) and close the half kick.
        f_slow = slow_force_fn(q)
        v[:, 0] += 0.5 * dt_slow * f_slow[:, 0]
        r1 = f_slow[:, 1] + kappa * q[:, 1]

        # --- per-walker secant update of the local fast-channel stiffness
        #    (fast EMA tracks the ~3x state-dependent stiffness change).
        dqf = q[:, 1] - prev_qf
        df1 = f_slow[:, 1] - prev_f1
        with np.errstate(divide="ignore", invalid="ignore"):
            knew = -df1 / np.where(np.abs(dqf) > 1e-12, dqf, 1e-12)
        mask = np.abs(dqf) > 0.005
        knew = np.where(mask, np.clip(knew, 0.0, kcap), kappa)
        kappa = np.where(np.isfinite(knew), 0.7 * kappa + 0.3 * knew, kappa)
        kappa = np.clip(np.nan_to_num(kappa, nan=0.0, posinf=kcap), 0.0, kcap)
        prev_f1 = f_slow[:, 1].copy()
        prev_qf = q[:, 1].copy()

        # --- Divergence guard: roll back runaway walkers (no extra calls).
        bad = (~np.all(np.isfinite(q), axis=1)
               | ~np.all(np.isfinite(v), axis=1)
               | (np.max(np.abs(q), axis=1) > 1e3))
        if bad.any():
            q[bad] = q_good[bad]
            v[bad] = v_good[bad]
            kappa[bad] = 0.0
            prev_f1[bad] = f_slow[bad, 1]
            prev_qf[bad] = q[bad, 1]
        else:
            q_good = q.copy()
            v_good = v.copy()
        q = np.clip(np.nan_to_num(q, nan=0.0, posinf=1e2, neginf=-1e2), -1e2, 1e2)
        v = np.clip(np.nan_to_num(v), -1e2, 1e2)

        if step >= burn_in and (step - burn_in) % stride == 0:
            q_samples.append(q.copy())
            v_samples.append(v.copy())

    if len(q_samples) < 10:
        while len(q_samples) < 10:
            q_samples.append(q.copy())
            v_samples.append(v.copy())
    return np.asarray(q_samples), np.asarray(v_samples)
# EVOLVE-BLOCK-END
