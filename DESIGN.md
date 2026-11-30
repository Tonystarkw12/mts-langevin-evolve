# MTS-Langevin Evolution Benchmark — design notes

## Goal

Evolve a **multiple-time-step (MTS) Langevin integrator** that stays physically
correct at outer steps where classic r-RESPA / BAOAB resonantly fails, and that
keeps the correct stationary distribution in the presence of a *non-conservative*
(curl) force — the regime where direct-prediction MLIPs live.

Scoring is purely physical: the evolved program must reproduce the *converged
stationary distribution* of the slow coordinate at large outer steps.

## Model system

Two coordinates per walker, `q = (q_s, q_f)`:

```
U(q_s, q_f) = k (q_s^2 - 1)^2 - tilt q_s + (w_f^2 / 2) q_f^2 + lam q_s q_f
```

* `q_s` — slow conformational coordinate in an asymmetric double well
  (barrier `1.2 kBT` above the shallow left well, so barrier crossing is
  required to reach equilibrium).
* `q_f` — fast vibrational coordinate.
* `lam q_s q_f` — bilinear coupling. The *slow* coordinate feels a force that
  oscillates at `w_f` but is only sampled **once per outer step**. When
  `w_f * dt -> pi` that oscillation aliases onto DC, the kicks accumulate
  coherently, and the slow coordinate is pumped out of equilibrium.

### Force split (the MTS contract)

| force | evaluated | carries |
|---|---|---|
| `slow_force` | once per outer step (expensive) | `-4k q_s(q_s^2-1) + tilt`, `-lam q_f` (**coupling — the resonance driver**), curl part on `q_s` |
| `fast_force` | every inner step (cheap) | `-w_f^2 q_f - lam q_s`, curl part on `q_f` |

Putting the fast-frequency coupling in the *expensive* force is the whole
point: that is exactly the pathology r-RESPA cannot fix.

### Non-conservative force

Built from a stream function `P = eps tanh(q_s) tanh(q_f)`:

```
F_nc = ( dP/dq_f , -dP/dq_s )
```

so `div F_nc = 0` **exactly** — a genuine circulation, not a disguised
potential. It breaks detailed balance, so:

> **The stationary density is NOT `exp(-beta U)`.** The benchmark therefore
> scores against a converged *numerical* reference, never an analytic formula.

Measured: `W1(ref | analytic) = 0.0185` vs a sampling-noise floor of `0.0050`
(S1). The curl term shifts the distribution by ~4x the noise floor — so using
the analytic form as truth would have been a real error, not a nicety.

## Measured resonance wall (S1, w_f = 12)

| dt | x(pi/w_f) | outcome |
|---|---|---|
| 0.1309 | 0.50 | stable, `T_slow` 0.99 |
| 0.2094 | 0.80 | stable, `T_slow` 0.94 |
| 0.2618 | 1.00 | stable, `T_slow` 0.95 |
| 0.3011 | 1.15 | **blows up** — `T_slow -> 6e13`, `T_fast` stays 10.7 |

The failure signature is diagnostic: **the slow kinetic temperature explodes
while the fast mode stays bounded**. That is the slow coordinate being pumped
by the aliased fast force — textbook MTS resonance, not a Verlet wall (the
slow-mode Verlet limit `2/omega_s = 0.577` is far away).

## Evaluation grid — derived from the *measured* wall

`calibrate.py` scans the outer step with the reference scheme, finds the largest
step that is still physically correct, and defines the grid as fractions of it:

```
fractions = (0.45, 0.75, 1.00, 1.25)  x wall_dt
```

so the hardest test point sits **beyond** the wall, exactly where classic
r-RESPA fails. The grid is frozen into `.refdata/<token>/grid.json` so the
benchmark definition cannot drift between generations.

## Anti-cheat gates

1. **Force-call ledger** — `slow_force` may be called at most `n_steps + 1`
   times (FSAL allows one extra); `fast_force` at most `2*n_steps*n_sub + 5`.
   Exceeding either => score 0, `cheat_detected` artifact.
2. **Reference blindness** — ground truth lives in an opaque token directory
   (`.refdata/ref_<random hex>`); the candidate program cannot resolve it.
3. **Barrier crossing** — every walker starts in the *shallow left* well; a
   candidate that freezes velocities or shrinks the step never reaches the deep
   right well and fails the distribution test.
4. **Temperature guard** — both degrees of freedom must hold `T ~ kBT`.

## Noise floor (why the numbers are meaningful)

Two independent runs of the same design (`diag_noise.py`):

| walkers | T_sample | interval | W1(run A, run B) | W1(run A, reference) |
|---|---|---|---|---|
| 512 | 40 | 2.5 | 0.022 | 0.027 |
| 1024 | 40 | 2.5 | 0.056 | 0.025 |
| 2048 | 40 | 2.5 | **0.008** | **0.004** |

Note the 1024-walker row: the *reference* W1 (0.025) is **smaller** than the
run-to-run W1 (0.056) — the reference has 200k samples, so it is far better
resolved than a candidate run. Comparing candidate-vs-reference therefore
penalizes the candidate for its own noise.

**Consequence:** the noise floor is *not* a constant — it scales with
`1/sqrt(N_eff)`, so the gate must be relative to the reference's own
resolution. The evaluator therefore uses the **symmetrised** distance

```
W1_sym = 0.5 * ( W1(candidate, reference) + W1(candidate, candidate_half_A) )
```

which cancels the candidate's own noise floor, plus a **relative** gate
`W1_sym / W1_ref < ratio` where `W1_ref` is the reference's self-distance at
the same sample count.

## Scenarios

| id | w_f | lam | eps | role |
|---|---|---|---|---|
| S1_primary | 12 | 3.0 | 0.25 | training, scored |
| S2_soft | 8 | 2.0 | 0.15 | different physics, scored (anti-overfit) |
| S3_stiff | 20 | 4.0 | 0.20 | **blind holdout**, diagnostic only |

S3 never enters `combined_score`. It is the OOD blind test: `w_f = 20` sits
*above* S1 and *below* the Verlet limit of the inner loop for `n_sub = 8`
(`2 n_sub / w_f = 0.8`), so a scheme tuned to `w_f = 12` will break on it.

## Files

| file | role |
|---|---|
| `md_system.py` | physics, scenarios, reference computation, dt calibration |
| `initial_program.py` | generation-0 baseline (RESPA-BAOAB) + EVOLVE-BLOCK markers |
| `evaluator.py` | referee: scoring + anti-cheat gates + diagnostics |
| `make_reference.py` | builds the converged reference data (opaque dir) |
| `calibrate.py` | measures the resonance wall, freezes the evaluation grid |
| `diag_noise.py` | W1 noise-floor study (sets the sampling design) |
| `diag_wall.py` | failure-mode characterisation (resonance vs Verlet wall) |
| `config.yaml` | OpenEvolve configuration (models filled in later) |
