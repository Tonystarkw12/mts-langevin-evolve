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
    """Multi-time-step (MTS) Langevin integrator -- MOLLIFIED IMPULSE + SLOW MIDPOINT (IMID-BAOAB).

    This version replaces the classic r-RESPA/BAOAB with a symmetric
    mollified impulse (slow force at midpoint under fast evolution)
    and projects the residual slow force on the fast coordinate, as per
    Garcia-Archilla et al. '99, to prevent resonance even for dt_outer > pi/w_f.

    The slow force is used only at mollified midpoints, and the fast channel
    is resolved with BAOAB (with the full fast force plus the slow residual).
    """
    rng = np.random.default_rng(seed)
    q = np.array(q_init, dtype=float, copy=True)
    v = np.array(v_init, dtype=float, copy=True)
    dt_fast = dt_slow / n_sub

    # OU (Ornstein-Uhlenbeck) thermostat coefficients for the fast substep
    c1 = np.exp(-gamma * dt_fast)
    c2 = np.sqrt(kbt * (1.0 - c1 * c1))
    # Symmetric outer split for the slow coordinate thermostat (as in BAOAB)
    c1s = np.exp(-0.5 * gamma * dt_slow)
    c2s = np.sqrt(kbt * (1.0 - c1s * c1s))

    burn_in = n_steps // 2
    # Retain every post-burn-in outer step.  This does not alter the
    # trajectory or use extra force evaluations, but maximizes sampling for
    # estimators, especially at large n_steps.
    stride = 1
    q_samples = []
    v_samples = []

    # One initial expensive evaluation, then exactly one per outer step.
    f_slow = slow_force_fn(q)
    f_fast = fast_force_fn(q)
    q_ref = q.copy()

    # Pooled local model of the expensive fast-channel residual force:
    # r(q) = f_slow_fast + J . (q - q_ref).  This moves residual stiffness
    # and coupling into the inner BAOAB steps instead of outer impulses.
    eye = np.eye(2)
    A = 1e-6 * eye
    b = np.zeros(2)
    J = np.zeros(2)
    half = n_sub // 2

    for step in range(n_steps):
        # Outer-split OU for the slow coordinate (correct stationary temperature)
        v[:, 0] = c1s * v[:, 0] + c2s * rng.standard_normal(v[:, 0].shape)

        # Propagate the actual trajectory to the stochastic outer midpoint.
        for _ in range(half):
            r = f_slow[:, 1] + (q - q_ref) @ J
            v[:, 1] += 0.5 * dt_fast * (f_fast[:, 1] + r)

            q += 0.5 * dt_fast * v
            v[:, 1] = c1 * v[:, 1] + c2 * rng.standard_normal(v[:, 1].shape)
            q += 0.5 * dt_fast * v

            f_fast = fast_force_fn(q)
            r = f_slow[:, 1] + (q - q_ref) @ J
            v[:, 1] += 0.5 * dt_fast * (f_fast[:, 1] + r)

        if (not np.all(np.isfinite(q)) or
                not np.all(np.isfinite(v)) or
                np.max(np.abs(q)) > 1e3):
            break

        # Single mollified midpoint evaluation and slow-channel impulse.
        q_mid = q.copy()
        f_slow_mid = slow_force_fn(q_mid)
        v[:, 0] += dt_slow * f_slow_mid[:, 0]

        # Complete the outer step using the measured midpoint residual.
        for _ in range(n_sub - half):
            r = f_slow_mid[:, 1] + (q - q_mid) @ J
            v[:, 1] += 0.5 * dt_fast * (f_fast[:, 1] + r)

            q += 0.5 * dt_fast * v
            v[:, 1] = c1 * v[:, 1] + c2 * rng.standard_normal(v[:, 1].shape)
            q += 0.5 * dt_fast * v

            f_fast = fast_force_fn(q)
            r = f_slow_mid[:, 1] + (q - q_mid) @ J
            v[:, 1] += 0.5 * dt_fast * (f_fast[:, 1] + r)

        if (not np.all(np.isfinite(q)) or
                not np.all(np.isfinite(v)) or
                np.max(np.abs(q)) > 1e3):
            break

        # Outer-split OU for the slow coordinate after the kick (BAOAB symmetrization)
        v[:, 0] = c1s * v[:, 0] + c2s * rng.standard_normal(v[:, 0].shape)

        # Update the shared residual Jacobian from midpoint secants.
        dq = q_mid - q_ref
        df = f_slow_mid[:, 1] - f_slow[:, 1]
        A = 0.95 * A + dq.T @ dq
        b = 0.95 * b + dq.T @ df
        J = np.linalg.solve(A + 1e-6 * eye, b)

        f_slow = f_slow_mid
        q_ref = q_mid

        if step >= burn_in and (step - burn_in) % stride == 0:
            q_samples.append(q.copy())
            v_samples.append(v.copy())

    if len(q_samples) == 0:
        return np.empty((0,) + q.shape), np.empty((0,) + v.shape)
    return np.asarray(q_samples), np.asarray(v_samples)
# EVOLVE-BLOCK-END
