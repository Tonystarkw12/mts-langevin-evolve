"""Evaluator / referee for the MTS-Langevin evolution benchmark.

OpenEvolve entry point: ``evaluate(program_path) -> EvaluationResult``.

What is measured
----------------
The evolved program must reproduce the **converged stationary distribution of
the slow coordinate** at outer steps where classic r-RESPA/BAOAB resonantly
fails, while holding the kinetic temperature of both degrees of freedom at
kBT. The ground truth is a converged numerical reference (the non-conservative
curl term breaks detailed balance, so no analytic distribution exists).

Anti-cheat gates
----------------
1. **force-call ledger** -- the expensive force may be evaluated at most
   ``n_steps + 1`` times (FSAL allows one extra); the cheap force at most
   ``2*n_steps*n_sub + 5``. Exceeding either => score 0.
2. **reference blindness** -- the ground truth lives in an opaque token
   directory the candidate cannot resolve.
3. **barrier crossing** -- every walker starts in the shallow left well; a
   candidate that freezes velocities or shrinks the step never reaches the
   deep right well and fails the distribution test.
4. **temperature guard** -- both degrees of freedom must hold ``T ~ kBT``.

Diagnostics
-----------
Artifacts carry a per-scenario, per-dt report so the next generation of the
LLM can see exactly which step failed and how far the temperatures drifted.
"""

from __future__ import annotations

import json
import os
import sys
import traceback
from typing import Optional

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import md_system as ms  # noqa: E402
import scoring  # noqa: E402

try:
    from openevolve.evaluation_result import EvaluationResult
except Exception:  # allow standalone use outside the openevolve venv
    class EvaluationResult:  # type: ignore
        def __init__(self, metrics: dict, artifacts: Optional[dict] = None):
            self.metrics = metrics
            self.artifacts = artifacts or {}


HERE = os.path.dirname(os.path.abspath(__file__))
GRID_PATH = os.path.join(ms.reference_dir(), "grid.json")

# weights over the four evaluation points of a scenario: the large steps carry
# most of the score, because breaking the resonance wall is the whole point.
POINT_WEIGHTS = (0.15, 0.25, 0.30, 0.30)


def _load_grid() -> dict:
    if not os.path.exists(GRID_PATH):
        raise FileNotFoundError(
            f"missing calibration grid at {GRID_PATH}; run `python calibrate.py` first"
        )
    with open(GRID_PATH) as fh:
        return json.load(fh)


def evaluate(program_path: str) -> EvaluationResult:
    """OpenEvolve entry point."""
    metrics = {
        "combined_score": 0.0,
        "accuracy_score": 0.0,
        "stability_score": 0.0,
        "generalization_score": 0.0,
    }
    lines: list[str] = []
    cheats: list[str] = []

    try:
        refs = {name: ms.load_reference(name) for name in ms.SCENARIOS}
        grid = _load_grid()
    except FileNotFoundError as exc:
        return EvaluationResult(
            metrics=metrics,
            artifacts={"error": str(exc), "hint": "run `python make_reference.py` then `python calibrate.py`"},
        )

    # ---- single-trajectory O(N) / walker-independence gate ------------------
    sw_err = scoring.check_single_walker_independence(program_path)
    if sw_err:
        return EvaluationResult(
            metrics={**metrics, "combined_score": 0.0},
            artifacts={
                "cheat_detected": sw_err,
                "diagnostic_report": f"FAILED single-walker O(N) gate: {sw_err}",
            },
        )

    per_scenario_scores: dict[str, list[float]] = {}
    per_scenario_passes: dict[str, list[bool]] = {}
    per_scenario_reports: dict[str, list[str]] = {}

    for name in ms.SCENARIOS:
        if name not in grid:
            return EvaluationResult(
                metrics=metrics,
                artifacts={"error": f"scenario {name} missing from calibration grid"},
            )
        ref = refs[name]
        calib = grid[name]
        dts = calib["dt_grid"]
        scores: list[float] = []
        passes: list[bool] = []
        reports: list[str] = []
        for dt in dts:
            res = scoring.evaluate_point(program_path, name, float(dt), ref, calib)
            scores.append(res["score"])
            passes.append(res["passed"])
            reports.append(res.get("report", ""))
            if res.get("cheat"):
                cheats.append(f"[{name}] {res['cheat']}")
        per_scenario_scores[name] = scores
        per_scenario_passes[name] = passes
        per_scenario_reports[name] = reports

    # ---- build per-scenario diagnostics for SCORED scenarios ONLY -----------
    # Blind holdout (S3_stiff) must NEVER leak into combined_score OR into the
    # LLM-visible artifacts (diagnostic_report / summary).
    for name in ms.SCORED_SCENARIOS:
        if name not in per_scenario_reports:
            continue
        g = grid[name]
        lines.append(
            f"--- {name}: {ms.SCENARIOS[name]['desc']}   "
            f"(measured wall dt={g['wall_dt']:.4f}, noise floor={g['floor']:.4f})"
        )
        for r in per_scenario_reports[name]:
            lines.append("    " + r.replace("\n", "\n    "))

    # ---- a cheat zeroes the whole run ---------------------------------------
    if cheats:
        return EvaluationResult(
            metrics={**metrics, "combined_score": 0.0},
            artifacts={
                "cheat_detected": "\n".join(cheats),
                "diagnostic_report": "\n".join(lines),
            },
        )

    # ---- aggregate ----------------------------------------------------------
    def agg(name: str) -> tuple[float, float]:
        s = np.asarray(per_scenario_scores[name], dtype=float)
        p = np.asarray(per_scenario_passes[name], dtype=bool)
        w = np.asarray(POINT_WEIGHTS[: s.size], dtype=float)
        w = w / w.sum()
        return float(np.dot(w, s)), float(p.mean())

    acc_s1, pass_s1 = agg("S1_primary")
    acc_s2, pass_s2 = agg("S2_soft")
    acc_s4, pass_s4 = agg("S4_nonlinear")
    acc_s3, pass_s3 = agg("S3_stiff")
    acc_s5, pass_s5 = agg("S5_nonlinear_blind")

    accuracy = 0.40 * acc_s1 + 0.25 * acc_s2 + 0.35 * acc_s4
    stability = (pass_s1 + pass_s2 + pass_s4) / 3.0
    # Blind holdouts (S3, S5) are strictly diagnostic -- never enter combined_score.
    generalization = 0.50 * acc_s3 + 0.50 * acc_s5
    combined = 0.70 * accuracy + 0.30 * stability

    metrics.update(
        {
            "combined_score": float(combined),
            "accuracy_score": float(accuracy),
            "stability_score": float(stability),
            "generalization_score": float(generalization),
            "score_S1": float(acc_s1),
            "score_S2": float(acc_s2),
            "score_S4_nl": float(acc_s4),
            "score_S3_blind": float(acc_s3),
            "score_S5_nl_blind": float(acc_s5),
            "pass_rate_S1": float(pass_s1),
            "pass_rate_S2": float(pass_s2),
            "pass_rate_S4_nl": float(pass_s4),
            "pass_rate_S3_blind": float(pass_s3),
            "pass_rate_S5_nl_blind": float(pass_s5),
        }
    )

    artifacts = {
        "diagnostic_report": "\n".join(lines),
        "summary": (
            f"S1 acc={acc_s1:.4f} pass={pass_s1:.2f} | "
            f"S2 acc={acc_s2:.4f} pass={pass_s2:.2f} | "
            f"S4_nl acc={acc_s4:.4f} pass={pass_s4:.2f} | "
            f"combined={combined:.4f}"
        ),
    }
    return EvaluationResult(metrics=metrics, artifacts=artifacts)


if __name__ == "__main__":
    prog = sys.argv[1] if len(sys.argv) > 1 else "initial_program.py"
    res = evaluate(prog)
    print("=== metrics ===")
    for k, v in sorted(res.metrics.items()):
        print(f"  {k:22s} {v:.6f}")
    print("=== artifacts ===")
    for k, v in res.artifacts.items():
        print(f"--- {k} ---")
        print(v)
