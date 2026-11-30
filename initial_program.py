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

    # OU (Ornstein-Uhlenbeck) thermostat coefficients for the fast substep
    c1 = np.exp(-gamma * dt_fast)
    c2 = np.sqrt(kbt * (1.0 - c1 * c1))

    # FSAL-style reuse: one initial slow-force evaluation, then one per step.
    f_slow = slow_force_fn(q)
    f_fast = fast_force_fn(q)

    burn_in = n_steps // 2
    stride = max(1, (n_steps - burn_in) // 25)
    q_samples = []
    v_samples = []

    for step in range(n_steps):
        # outer: half kick with the (expensive) slow force
        v += 0.5 * dt_slow * f_slow

        # inner: BAOAB loop on the cheap fast force
        for _ in range(n_sub):
            v += 0.5 * dt_fast * f_fast
            q += 0.5 * dt_fast * v
            v = c1 * v + c2 * rng.standard_normal(v.shape)
            q += 0.5 * dt_fast * v
            f_fast = fast_force_fn(q)
            v += 0.5 * dt_fast * f_fast

        # outer: refresh the slow force and close the half kick
        f_slow = slow_force_fn(q)
        v += 0.5 * dt_slow * f_slow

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
