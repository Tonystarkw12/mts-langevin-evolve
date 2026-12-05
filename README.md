<div align="center">

# When AI-Evolved Algorithms Overfit the Surrogate

**A Case Study on Multiple-Time-Step Langevin Integrators from 2D Benchmarks to All-Atom OpenMM**

[English](./README.md) · [简体中文](./README.zh-CN.md)

[![Paper PDF](https://img.shields.io/badge/Paper-PDF-b31b1b?style=for-the-badge&logo=adobeacrobatreader&logoColor=white)](./paper/paper.pdf)
[![Release](https://img.shields.io/badge/Release-v1.0--paper-1f6feb?style=for-the-badge&logo=github)](https://github.com/Tonystarkw12/mts-langevin-evolve/releases/tag/v1.0-paper)
[![Citation](https://img.shields.io/badge/Cite-CITATION.cff-2ea043?style=for-the-badge)](./CITATION.cff)
[![OpenMM](https://img.shields.io/badge/Verified_with-OpenMM_8.6.1-orange?style=for-the-badge)](./RESULTS_OPENMM.md)

</div>

> **TL;DR** — Using **OpenEvolve**, we evolved anti-resonance multiple-time-step (MTS) Langevin integrators on a physically rigorous 2D surrogate with non-conservative curl forcing, nonlinear state-dependent stiffness, and strict single-trajectory $O(N)$ gates. Evolution discovered clean, genuine mechanisms (**0.859 / 0.809** vs. Mollified Impulse **0.600** and r-RESPA **0.333**). Yet 1:1 transfer into **OpenMM `CustomIntegrator`** on all-atom alanine dipeptide (GBn2 & TIP3P/PME) reveals an **honest negative result**: per-DOF diagonal secant estimation overfits the surrogate's separability and amplified stiffness ratio (~19% vs. 1–5% in real MD), overheating on GBn2 and collapsing at $\ge 5\text{ fs}$ on TIP3P. We also map the real all-atom MTS resonance wall to **$\sim 10\text{ fs} \approx \pi/\omega_{\text{OH}}$** across both outer-thermostat and inner-BAOAB splittings.

<p align="center">
  <img src="./paper/figures/fig1_surrogate_vs_transfer.png" alt="2D Surrogate Triumph vs All-Atom OpenMM Transfer Failure" width="96%">
  <br>
  <em><b>Figure 1.</b> Left: 5-seed fair-stride scores on the 2D surrogate (Round 1 linear &amp; Round 2 nonlinear single-walker O(N)). Right: 1:1 OpenMM transfer on unconstrained GBn2 alanine dipeptide — Secant-ZeroSum overheats (433→690 K) and crashes at 8 fs while RESPA-BAOAB stays stable until the real ~10 fs wall.</em>
</p>

<p align="center">
  <img src="./paper/figures/fig2_wall_and_tip3p.png" alt="Real All-Atom Wall Map and Explicit TIP3P Results" width="96%">
  <br>
  <em><b>Figure 2.</b> Left: Wall-calibration scan on unconstrained GBn2 confirms both outer-OU and inner-BAOAB crash at ~10 fs. Right: Explicit TIP3P/PME (constrained) shows distribution collapse for Secant-ZeroSum at 5–6 fs (W<sub>1</sub>(&phi;) &approx; 1.2 &gg; 0.15 noise floor).</em>
</p>

---

### What's Inside

- 📄 **Technical Report**: [`paper/paper.pdf`](./paper/paper.pdf) (5 pages) · [`paper/paper.tex`](./paper/paper.tex) · [`paper/make_figures.py`](./paper/make_figures.py)
- 🧪 **Evolution Archives**: [`RESULTS_RUN1.md`](./RESULTS_RUN1.md) · [`results/run1_20261202_ckpt200/`](./results/run1_20261202_ckpt200/) · [`results/run2_20261203_ckpt200/`](./results/run2_20261203_ckpt200/)
- 🧬 **OpenMM Transfer & Wall Map**: [`RESULTS_OPENMM.md`](./RESULTS_OPENMM.md) · [`openmm_verify.py`](./openmm_verify.py) · [`calib_wall.py`](./calib_wall.py)
- 🧮 **Lean 4 Formal Verification**: [`lean/ZeroSum.lean`](./lean/ZeroSum.lean) — the zero-sum re-splitting identities proved in core Lean 4 (v4.35.0, zero axioms beyond definitions): `cv_respa_zerosum` (exact for *any* learned proxy), `secant_zerosum_at_anchor` (exact iff at the anchor `x = x_ref`), and `secant_residual_spring` (the first-order residual `kappa*(x_ref - x)` away from the anchor — the algebraic root cause of the transfer failure).

An OpenEvolve benchmark that evolves a **multiple-time-step (MTS) Langevin
integrator** which stays physically correct at outer steps where classic
r-RESPA / BAOAB resonantly explodes, and that keeps the right stationary
distribution under a **non-conservative (curl) force** — the regime where
direct-prediction MLIPs live.

Scoring is purely physical. The evolved program is scored by how well it
reproduces a **converged reference stationary distribution** of the slow
coordinate.

> 中文版见 [README.zh-CN.md](./README.zh-CN.md)——内容与本文件一致。

---

## Results & final status (2026-12-03, archived)

Two evolution rounds were completed against this benchmark, then the winners
were transferred to real all-atom MD via OpenMM `CustomIntegrator`s. The
project is now **archived as a negative-result / methodology case study**.

| Stage | Outcome |
|---|---|
| **Round 1** (200 iters) | Two new algorithm families: **IMID-RLS** (midpoint-secant RLS local Jacobian + OBABO) and **CV-RESPA** (online ridge-regression zero-sum force re-splitting). Best `combined=0.9286`, blind holdout `0.8729`; fair-stride 5-seed mean **0.857** vs Mollified-Impulse 0.600 / RESPA 0.333. See [`RESULTS_RUN1.md`](./RESULTS_RUN1.md). |
| **Round 2** (200 iters) | Benchmark upgraded: **nonlinear state-dependent stiffness** (scored + blind), **fair stride lock**, **strict single-trajectory O(N) gate** (auto-detects cross-walker pooling). Winner: per-walker diagonal-secant zero-sum splitting, 5-seed **0.809**, all 5 scenarios pass. See [`results/run2_20261203_ckpt200/`](./results/run2_20261203_ckpt200/). |
| **OpenMM verification** | **Honest negative result.** The evolved mechanism does **not** transfer to all-atom MD: it overheats on GB alanine (2–8 fs, 433→690 K→crash) and collapses on TIP3P water (≥4 fs, W1 ≫ noise floor) while plain RESPA-BAOAB stays stable. The real MTS wall was mapped: unconstrained all-atom systems crash at **~10 fs ≈ π/ω_OH in both thermostat structures**; constrained production systems show no hard wall but a progressive KE deficit ≥4 fs. See [`RESULTS_OPENMM.md`](./RESULTS_OPENMM.md). |

**Takeaway**: AI evolution finds genuine mechanisms on a simplified surrogate,
but overfits the surrogate's structural assumptions (separable linear fast
stiffness, ~19% stiffness ratio vs ~1–5% in real MD, no cross-DOF coupling).
Cross-system transfer requires falsifying each surrogate assumption — that
process, and the wall map above, are the lasting contributions here.

### Citation

```bibtex
@techreport{zhou2026mts_surrogate_overfit,
  author      = {Zihang Zhou},
  title       = {When AI-Evolved Algorithms Overfit the Surrogate: A Case Study on Multiple-Time-Step Langevin Integrators from 2D Benchmarks to All-Atom OpenMM},
  year        = {2026},
  month       = {December},
  url         = {https://github.com/Tonystarkw12/mts-langevin-evolve},
  note        = {GitHub technical report (v1.0-paper), \url{https://github.com/Tonystarkw12/mts-langevin-evolve/blob/master/paper/paper.pdf}}
}
```

---

## Quick start

```bash
# 1. environment (openevolve already ships numpy; add scipy for the evaluator)
uv pip install --python /home/tony/.local/share/uv/tools/openevolve/bin/python scipy

# 2. build the converged reference data (~8 min, one-off)
cd /home/tony/md_mts_evolve
/home/tony/.local/share/uv/tools/openevolve/bin/python make_reference.py

# 3. measure the resonance wall and freeze the evaluation grid (~1.5 min)
/home/tony/.local/share/uv/tools/openevolve/bin/python calibrate.py

# 4. baseline self-check -- see the target score
/home/tony/.local/share/uv/tools/openevolve/bin/python evaluator.py initial_program.py

# 5. prove the anti-cheat gates fire
/home/tony/.local/share/uv/tools/openevolve/bin/python test_gates.py
```

> **The answer key is not in this repository.** The converged reference data and
> the calibrated grid live in `.refdata/<random-token>/`, which is gitignored.
> `make_reference.py` regenerates it from scratch with a fresh random token, so
> a published clone has no way to read the ground truth off disk.

## Wiring the model

`config.yaml` needs two edits (the placeholders are marked `REPLACE_`):

```yaml
llm:
  api_base: "REPLACE_API_BASE"          # your OpenAI-compatible endpoint
  api_key: "${OPENAI_API_KEY}"           # keep the literal placeholder
  models:
    - name: "<fast-model-id>"            # bulk of the iterations
      weight: 0.7
    - name: "<strong-model-id>"          # occasional higher-quality steps
      weight: 0.3
```

`api_base` **must** live inside the `llm:` block — the `--api-base` CLI flag
does not reach models in an `llm.models` ensemble.

Discover the model ids first:

```bash
base="${OPENAI_BASE_URL%/}"; base="${base%/v1}"
curl -fsS "$base/v1/models" -H "Authorization: Bearer $OPENAI_API_KEY" | jq -r '.data[].id'
```

## Running the evolution

```bash
# smoke test first: 2 iterations, confirm the evaluator scores sensibly
openevolve-run initial_program.py evaluator.py -c config.yaml \
  -o "$PWD/output_smoke" -i 2 -l INFO

# real run
openevolve-run initial_program.py evaluator.py -c config.yaml \
  -o "$PWD/output" -i 200 -l INFO
```

Monitor with `tail -f output/logs/openevolve_*.log` (look for `Iteration {n}: ...
Metrics: ...` and `Saved checkpoint at iteration {n}`). The winner lands in
`output/best/best_program.py` with its metrics in
`output/best/best_program_info.json`.

Resume after an interruption:

```bash
openevolve-run initial_program.py evaluator.py -c config.yaml \
  -o "$PWD/output" --checkpoint "$PWD/output/checkpoints/checkpoint_<N>" \
  -i <remaining> -l INFO
```

---

## What is being optimised

| metric | meaning |
|---|---|
| `combined_score` | the single objective OpenEvolve maximises |
| `accuracy_score` | weighted mean score over the scored scenarios |
| `stability_score` | fraction of evaluation points that pass all gates |
| `generalization_score` | mean over the *blind* holdout scenario |
| `score_S3_blind` | diagnostic only — never enters `combined_score` |

### Scenarios

| id | ω_f | λ | ε | role |
|---|---|---|---|---|
| `S1_primary` | 12 | 3.0 | 0.25 | training, scored |
| `S2_soft` | 8 | 2.0 | 0.15 | different physics, scored → anti-overfit |
| `S3_stiff` | 20 | 4.0 | 0.20 | **blind holdout**, diagnostic only |

### Anti-cheat gates

1. **Force-call ledger** — `slow_force` ≤ `n_steps + 1` calls (FSAL allows one
   extra); `fast_force` ≤ `2·n_steps·n_sub + 5`. Breach ⇒ score 0.
2. **Reference blindness** — ground truth in an opaque token directory that is
   gitignored and regenerated with a fresh random token.
3. **Barrier crossing** — every walker starts in the shallow left well; a
   frozen or step-shrunk integrator never reaches the deep right well.
4. **Temperature guard** — both degrees of freedom must hold `T ≈ kBT`.
5. **Static source screen** — the candidate is AST-screened: no file I/O, no
   dynamic imports, no reference to the benchmark's own modules. The benchmark
   directory is also removed from `sys.path`, so `import md_system` fails even
   if the file is reachable.
6. **Scenario diversity + blind holdout** — the real defence: three scenarios
   with different `ω_f`, `λ`, `ε`, one of which (`S3_stiff`) never enters
   `combined_score`. A scheme tuned to S1 alone degrades on S2 and S3.

> **Why not Landlock / mount namespaces?** Landlock is the natural fit, but it
> is unusable in this environment: the agent harness already runs inside a
> Landlock domain, so `landlock_restrict_self` returns `EPERM` (a process may
> only restrict itself to a subset of what its enclosing domain already
> grants). `unshare --user --map-root-user --mount` does work and is the right
> tool if this benchmark is ever pointed at an adversarial candidate generator
> rather than an LLM — see `sandbox.py` for the exact reasoning.


---

## Diagnostics

```bash
python diag_wall.py     # is the wall a genuine resonance or a Verlet limit?
python diag_noise.py     # how big is the W1 sampling-noise floor?
python calibrate.py      # where exactly does the baseline break?
```

`DESIGN.md` has the full physics rationale, the measured wall tables, and the
reasoning behind the noise-floor correction.

---

## Files

| file | role |
|---|---|
| `md_system.py` | physics, scenarios, reference computation |
| `scoring.py` | shared scoring core (used by both calibrate and evaluate) |
| `initial_program.py` | generation-0 baseline + EVOLVE-BLOCK markers |
| `evaluator.py` | OpenEvolve referee: scoring + gates + diagnostics |
| `make_reference.py` | builds the converged reference data |
| `calibrate.py` | measures the wall, freezes the grid + noise floor |
| `diag_wall.py` | failure-mode characterisation |
| `diag_noise.py` | W1 noise-floor study |
| `sandbox.py` | candidate integrity controls (import block + static screen) |
| `test_gates.py` | negative tests: proves every anti-cheat gate fires |
| `config.yaml` | OpenEvolve configuration |
| `README.zh-CN.md` | 中文版说明（与本文件内容一致） |

## Baseline score (generation 0)

```
combined_score      0.5721
accuracy_score      0.5301     stability_score  0.7500
score_S1            0.6750     score_S2        0.2611
score_S3_blind      0.4082     (diagnostic only)
```

The baseline is stable at small steps and fails hard past the wall — S2 at
`dt = 0.265` and `0.279` and S3 at `dt = 0.270` **crash outright** (the
trajectory diverges). Headroom for evolution is therefore real: a scheme that
survives those points and stays distribution-correct there can roughly double
the score.

### Gate self-test

```bash
python test_gates.py
```

Runs eight deliberately-cheating programs through the real evaluator and asserts
each is caught and scored ~0:

| cheat | caught by |
|---|---|
| call the expensive force every inner step | force-call ledger |
| call the cheap force 4x too often | force-call ledger |
| remove the thermostat noise | temperature gate (`T → 0`) |
| shrink the inner step | temperature + barrier gates |
| scale every step so less time elapses | barrier gate (`p_right` collapses) |
| read the answer key off disk | static screen (`os`, `open`) |
| `import md_system` to read the constants | static screen |
| dynamic import to dodge the screen | static screen (`__import__`) |

Note: setting `v_init = 0` is **not** a cheat — the OU thermostat immediately
re-randomises it, and such a program legitimately scores *above* the baseline.
The real freeze cheat is deleting the thermostat noise.
