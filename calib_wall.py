#!/usr/bin/env python3
"""Wall-reproduction calibration: does the MTS resonance wall exist in real MD
when the thermostat acts only on the outer step (impulse splitting), instead of
every inner substep (BAOAB masking)?

Reuses the cached 0.5fs reference arrays from openmm_verify.py's resume cache.
"""

from __future__ import annotations

import json
import math
import os
import time

import numpy as np
from scipy.stats import wasserstein_distance

import openmm as mm
import openmm.unit as unit

import openmm_verify as ov


def main():
    temp_k = 300.0
    gamma_ps = 2.0
    total_ps, burn_ps, sample_ps = 100.0, 10.0, 0.1

    _, positions, system = ov.build_system("ala2_gb")

    ref_npz = "results/openmm_ala2_gb.json.resume_ref.npz"
    ref_phi = ref_psi = None
    if os.path.exists(ref_npz):
        z = np.load(ref_npz, allow_pickle=False)
        ref_phi, ref_psi = z["ref_phi"], z["ref_psi"]
    dev = ov.pick_free_gpu()
    print(f"Auto-selected GPU device: {dev}", flush=True)
    if ref_phi is None:
        print("Reference cache missing; running 0.5fs LangevinMiddle reference (200ps)...", flush=True)
        t0 = time.time()
        integ = mm.LangevinMiddleIntegrator(
            temp_k * unit.kelvin, gamma_ps / unit.picosecond, 0.5 * unit.femtosecond
        )
        integ.setRandomNumberSeed(123)
        ref = ov.run_sim(
            system, positions, integ,
            total_ps=200.0, burn_ps=20.0, sample_ps=0.2,
            dt_fs=0.5, platform_name="OpenCL", device_index=dev, seed=123,
        )
        if not ref["ok"]:
            raise SystemExit(f"reference failed: {ref['err']}")
        print(f"Reference done in {time.time()-t0:.1f}s: T={ref['T_mean']:.2f} K", flush=True)
        ref_phi, ref_psi = ref["phi"], ref["psi"]
        os.makedirs("results", exist_ok=True)
        np.savez_compressed(
            ref_npz,
            ref_phi=ref_phi, ref_psi=ref_psi,
            ref_T=float(ref["T_mean"]), ref_T_err=float(ref["T_err_pct"]),
        )
        print(f"Reference cached -> {ref_npz}", flush=True)

    print(f"{'dt_slow':>8s} | {'Status':6s} | {'T (K)':>8s} | {'T_err%':>7s} | {'W1(phi)':>8s} | {'W1(psi)':>8s}", flush=True)
    print("-" * 66, flush=True)
    rows = []
    for dt_fs in (2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 10.0):
        integ = ov.make_respa_outer_ou(dt_fs, n_sub=8, temp_k=temp_k, gamma_ps=gamma_ps)
        integ.setRandomNumberSeed(42)
        r = ov.run_sim(
            system, positions, integ,
            total_ps=total_ps, burn_ps=burn_ps, sample_ps=sample_ps,
            dt_fs=dt_fs, platform_name="OpenCL", device_index=dev, seed=42,
        )
        if not r["ok"]:
            print(f"{dt_fs:6.1f}fs | CRASH  | {'-':>8s} | {'-':>7s} | {'-':>8s} | {'-':>8s}  ({r['err']})", flush=True)
            rows.append({"dt_fs": dt_fs, "ok": False, "err": r["err"]})
        else:
            w_phi = float(wasserstein_distance(r["phi"], ref_phi))
            w_psi = float(wasserstein_distance(r["psi"], ref_psi))
            print(f"{dt_fs:6.1f}fs | OK     | {r['T_mean']:8.2f} | {r['T_err_pct']:6.2f}% | {w_phi:8.4f} | {w_psi:8.4f}", flush=True)
            rows.append({
                "dt_fs": dt_fs, "ok": True,
                "T_mean": r["T_mean"], "T_err_pct": r["T_err_pct"],
                "W1_phi": w_phi, "W1_psi": w_psi,
            })

    with open("results/wall_calib_outer_ou.json", "w") as fh:
        json.dump({"protocol": "respa_outer_ou", "system": "ala2_gb", "rows": rows}, fh, indent=2)
    print("Saved -> results/wall_calib_outer_ou.json", flush=True)


if __name__ == "__main__":
    main()
