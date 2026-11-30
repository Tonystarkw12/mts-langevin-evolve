#!/usr/bin/env python3
"""Build the converged reference data for every scenario.

Usage:
    python make_reference.py                # all scenarios
    python make_reference.py S1_primary     # one scenario

The reference lives in an opaque token directory (.refdata/<token>) so that an
evolved candidate program cannot simply read the ground truth off disk. Only
the evaluator knows the path, and the path is not derivable from the
candidate's own code.
"""

from __future__ import annotations

import json
import os
import secrets
import sys
import time

import numpy as np

import md_system as ms


def _token_dir() -> str:
    os.makedirs(ms.REFDATA_ROOT, exist_ok=True)
    pointer = ms.ACTIVE_POINTER
    if os.path.exists(pointer):
        try:
            with open(pointer) as fh:
                info = json.load(fh)
            d = info.get("dir", "")
            if d and os.path.isdir(d):
                return d
        except Exception:
            pass
    token = "ref_" + secrets.token_hex(8)
    d = os.path.join(ms.REFDATA_ROOT, token)
    os.makedirs(d, exist_ok=True)
    with open(pointer, "w") as fh:
        json.dump({"dir": d, "created": time.time()}, fh)
    return d


def main(argv: list[str]) -> int:
    names = argv[1:] or list(ms.SCENARIOS.keys())
    d = _token_dir()
    print(f"reference dir: {d}")
    for name in names:
        if name not in ms.SCENARIOS:
            print(f"unknown scenario {name!r}; known: {list(ms.SCENARIOS)}")
            return 2
        t0 = time.time()
        ref = ms.compute_reference(name)
        path = ms.save_reference(name, ref, directory=d)
        print(
            f"[{name}] {ms.SCENARIOS[name]['desc']}\n"
            f"    dt_ref={ref['dt_ref']:.5f}  steps={ref['n_steps']}  "
            f"walkers={ref['n_walkers']}  wall={time.time() - t0:.1f}s\n"
            f"    W1(ref|ref)={ref['ref_self_w1']:.4f} (sampling noise floor)   "
            f"W1(ref|analytic)={ref['ref_vs_analytic']:.4f} (curl bias)\n"
            f"    fast_dev_std={ref['fast_dev_std']:.4f}  "
            f"T_slow={ref['T_slow']:.4f}  T_fast={ref['T_fast']:.4f}  "
            f"tau_int={ref['tau']:.2f} samples\n"
            f"    -> {path}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
