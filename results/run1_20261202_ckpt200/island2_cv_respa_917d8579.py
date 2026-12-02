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
    """Multi-time-step (MTS) Langevin integrator -- generation 0 baseline (RESPA-BAOAB).

    Parameters
    ----------
    q_init, v_init : ndarray, shape (N_walkers, 2)
        Initial positions and velocities; column 0 = slow coordinate q_s,
        column 1 = fast coordinate q_f.
    slow_force_fn : callable(q) -> ndarray
        EXPENSIVE force. Must be called at most once per outer step
        (total calls <= n_steps + 1). Carries the conservative slow force, the
        fast-mode coupling (the resonance source) and the non-conservative
        curl term.
    fast_force_fn : callable(q) -> ndarray
        CHEAP force, callable inside the inner loop. Carries the harmonic
        valley force on the fast coordinate.
    dt_slow : float
        Outer (slow) time step.
    n_steps : int
        Number of outer steps.
    n_sub : int
        Number of inner (fast) substeps per outer step.
    gamma : float
        Friction coefficient.
    kbt : float
        Thermal energy in units of k_B.
    seed : int
        RNG seed.

    Returns
    -------
    q_samples, v_samples : ndarray, shape (N_samples, N_walkers, 2)
        Sampled positions and velocities (second half of the trajectory).
    """
    rng = np.random.default_rng(seed)
    q = np.array(q_init, dtype=float, copy=True)
    v = np.array(v_init, dtype=float, copy=True)
    dt_fast = dt_slow / n_sub

    # Exact OU updates for the inner and slow-channel thermostat.
    c1 = np.exp(-gamma * dt_fast)
    c2 = np.sqrt(kbt * (1.0 - c1 * c1))
    c1s = np.exp(-0.5 * gamma * dt_slow)
    c2s = np.sqrt(kbt * (1.0 - c1s * c1s))

    # Fit the expensive fast-channel residual as an affine function of q.
    # Moving this model into the inner force resolves its hidden stiffness
    # without changing the total force or the physical friction.
    f_old = slow_force_fn(q)
    f_fast = fast_force_fn(q)
    eye3 = np.eye(3)

    def fit_affine(xx, xy):
        ridge = 1e-8 * max(1.0, float(np.trace(xx)))
        return np.linalg.solve(xx + ridge * eye3, xy)

    X = np.column_stack((np.ones(q.shape[0]), q[:, 1], q[:, 0]))
    Sxx = X.T @ X
    Sxy = X.T @ f_old[:, 1]
    coef = fit_affine(Sxx, Sxy)

    burn_in = n_steps // 2
    # Save every post-burn-in sample for denser statistics.
    stride = 1
    q_samples = []
    v_samples = []

    for step in range(n_steps):
        b0, J, L = coef

        # Slow-channel OU--kick--OU at the true physical friction.  Splitting
        # the OU update around the kick keeps the slow kinetic temperature
        # thermal without altering the fast-channel thermostat.
        v[:, 0] = c1s * v[:, 0] + c2s * rng.standard_normal(v[:, 0].shape)
        g = f_old.copy()
        g[:, 1] -= b0 + J * q[:, 1] + L * q[:, 0]
        v += 0.5 * dt_slow * g

        # Cheap inner BAOAB evolution with the residual restored.
        for _ in range(n_sub):
            ff = f_fast.copy()
            ff[:, 1] += b0 + J * q[:, 1] + L * q[:, 0]
            v += 0.5 * dt_fast * ff
            q += 0.5 * dt_fast * v
            noise = rng.standard_normal(v.shape)
            v[:, 1] = c1 * v[:, 1] + c2 * noise[:, 1]
            q += 0.5 * dt_fast * v
            f_fast = fast_force_fn(q)
            ff = f_fast.copy()
            ff[:, 1] += b0 + J * q[:, 1] + L * q[:, 0]
            v += 0.5 * dt_fast * ff

        # One expensive evaluation per outer step; close the outer kick.
        f_new = slow_force_fn(q)
        g = f_new.copy()
        g[:, 1] -= b0 + J * q[:, 1] + L * q[:, 0]
        v += 0.5 * dt_slow * g
        v[:, 0] = c1s * v[:, 0] + c2s * rng.standard_normal(v[:, 0].shape)

        # Leaky pooled refit tracks changes in the residual force.
        X = np.column_stack((np.ones(q.shape[0]), q[:, 1], q[:, 0]))
        Sxx = 0.98 * Sxx + X.T @ X
        Sxy = 0.98 * Sxy + X.T @ f_new[:, 1]
        coef = fit_affine(Sxx, Sxy)
        f_old = f_new

        # divergence guard
        if not np.all(np.isfinite(q)) or not np.all(np.isfinite(v)) or np.max(np.abs(q)) > 1e3:
            break

        if step >= burn_in and (step - burn_in) % stride == 0:
            q_samples.append(q.copy())
            v_samples.append(v.copy())

    if len(q_samples) == 0:
        return np.empty((0,) + q.shape), np.empty((0,) + v.shape)
    return np.asarray(q_samples), np.asarray(v_samples)
# EVOLVE-BLOCK-END
