#!/usr/bin/env python3
"""OpenMM CustomIntegrator verification of Round-2 Per-Walker Secant Zero-Sum MTS.

Compares:
  1. Reference: LangevinMiddleIntegrator at dt = 0.5 fs (converged ground truth)
  2. Classic r-RESPA / BAOAB MTS CustomIntegrator (group 0 = bonds/angles, group 1 = torsions/nonbonded/GB)
  3. Evolved Secant Zero-Sum MTS CustomIntegrator (1:1 per-DOF O(N) translation of
     results/run2_20261203_ckpt200/best_program.py)

System: Alanine dipeptide (ACE-ALA-NME, 22 atoms) in AMBER14 + GBn2 implicit solvent
with constraints=None (retaining full ~10 fs X-H bond vibrations so the classic
r-RESPA resonance wall sits cleanly around 4-6 fs).
"""

from __future__ import annotations

import argparse
import io
import json
import math
import os
import time
import numpy as np
from scipy.stats import wasserstein_distance

import openmm as mm
import openmm.app as app
import openmm.unit as unit

# Standard 22-atom Alanine Dipeptide (ACE-ALA-NME) PDB
ALA2_PDB = """\
ATOM      1  H1  ACE A   1       2.000   1.000   0.000  1.00  0.00           H
ATOM      2  CH3 ACE A   1       2.000   2.090   0.000  1.00  0.00           C
ATOM      3  H2  ACE A   1       1.486   2.454   0.890  1.00  0.00           H
ATOM      4  H3  ACE A   1       1.486   2.454  -0.890  1.00  0.00           H
ATOM      5  C   ACE A   1       3.427   2.641   0.000  1.00  0.00           C
ATOM      6  O   ACE A   1       4.391   1.877   0.000  1.00  0.00           O
ATOM      7  N   ALA A   2       3.555   3.970   0.000  1.00  0.00           N
ATOM      8  H   ALA A   2       2.733   4.556   0.000  1.00  0.00           H
ATOM      9  CA  ALA A   2       4.853   4.614   0.000  1.00  0.00           C
ATOM     10  HA  ALA A   2       5.408   4.316   0.890  1.00  0.00           H
ATOM     11  CB  ALA A   2       5.661   4.197  -1.232  1.00  0.00           C
ATOM     12  HB1 ALA A   2       5.123   4.496  -2.132  1.00  0.00           H
ATOM     13  HB2 ALA A   2       6.633   4.689  -1.232  1.00  0.00           H
ATOM     14  HB3 ALA A   2       5.805   3.116  -1.232  1.00  0.00           H
ATOM     15  C   ALA A   2       4.713   6.134   0.000  1.00  0.00           C
ATOM     16  O   ALA A   2       3.601   6.653   0.000  1.00  0.00           O
ATOM     17  N   NME A   3       5.846   6.835   0.000  1.00  0.00           N
ATOM     18  H   NME A   3       6.737   6.359   0.000  1.00  0.00           H
ATOM     19  C   NME A   3       5.846   8.289   0.000  1.00  0.00           C
ATOM     20  H1  NME A   3       4.826   8.673   0.000  1.00  0.00           H
ATOM     21  H2  NME A   3       6.356   8.653   0.890  1.00  0.00           H
ATOM     22  H3  NME A   3       6.356   8.653  -0.890  1.00  0.00           H
END
"""

# Phi: ACE-C (4), ALA-N (6), ALA-CA (8), ALA-C (14)
# Psi: ALA-N (6), ALA-CA (8), ALA-C (14), NME-N (16)
PHI_IDX = (4, 6, 8, 14)
PSI_IDX = (6, 8, 14, 16)

# Resume protocol tag: bump ONLY when integrator/protocol physics changes so
# stale cached rows are never mixed with new-protocol results.
PROTOCOL_VERSION = "2"


def _run_key(args, **ident):
    return {
        "proto": PROTOCOL_VERSION,
        "system": args.system,
        "total_ps": args.total_ps,
        "burn_ps": args.burn_ps,
        "sample_ps": args.sample_ps,
        "n_sub": args.n_sub,
        "platform": args.platform,
        **ident,
    }


def _resume_paths(out_json: str):
    base = out_json if out_json else "openmm_verify"
    return base + ".resume.jsonl", base + ".resume_ref.npz"


def _load_resume(jsonl_path: str) -> dict:
    done = {}
    if os.path.exists(jsonl_path):
        with open(jsonl_path) as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                    done[json.dumps(rec["key"], sort_keys=True)] = rec["result"]
                except Exception:
                    continue
    return done


def _append_resume(jsonl_path: str, key: dict, result: dict):
    with open(jsonl_path, "a") as fh:
        fh.write(json.dumps({"key": key, "result": result}) + "\n")


def _load_ref_cache(npz_path: str, key_json: str):
    if os.path.exists(npz_path):
        try:
            z = np.load(npz_path, allow_pickle=False)
            if str(z["key_json"]) == key_json:
                return {k: z[k].item() if z[k].ndim == 0 else z[k] for k in z.files if k != "key_json"}
        except Exception:
            pass
    return None


def _save_ref_cache(npz_path: str, key_json: str, arrays: dict):
    tmp = npz_path + ".tmp.npz"
    np.savez_compressed(tmp, key_json=np.array(key_json), **arrays)
    os.replace(tmp, npz_path)


def pick_free_gpu() -> str:
    """Pick the freest NVIDIA GPU index (least memory used, then least busy).

    Falls back to "0" when nvidia-smi is unavailable or returns nothing.
    """
    import subprocess

    try:
        out = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=index,memory.used,utilization.gpu",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=10,
        ).stdout
        gpus = []
        for line in out.strip().splitlines():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) == 3:
                gpus.append((int(parts[0]), int(parts[1]), int(parts[2])))
        if not gpus:
            return "0"
        gpus.sort(key=lambda g: (g[1], g[2]))
        return str(gpus[0][0])
    except Exception:
        return "0"


def build_system(mode: str = "ala2_gb"):
    pdb = app.PDBFile(io.StringIO(ALA2_PDB))
    if mode == "ala2_tip3p":
        ff = app.ForceField("amber14-all.xml", "amber14/tip3pfb.xml")
        modeller = app.Modeller(pdb.topology, pdb.positions)
        modeller.addSolvent(ff, model="tip3p", padding=1.0 * unit.nanometer)
        system = ff.createSystem(
            modeller.topology,
            nonbondedMethod=app.PME,
            nonbondedCutoff=0.9 * unit.nanometer,
            constraints=app.HBonds,
            rigidWater=True,
        )
        top, pos = modeller.topology, modeller.positions
    else:
        ff = app.ForceField("amber14-all.xml", "implicit/gbn2.xml")
        system = ff.createSystem(
            pdb.topology,
            nonbondedMethod=app.NoCutoff,
            constraints=None,  # keep all X-H vibrations to expose real MTS resonance
        )
        top, pos = pdb.topology, pdb.positions

    # Assign force groups: 0 = fast (bonds + angles), 1 = slow (torsions + nonbonded + GB/PME)
    for f in system.getForces():
        if isinstance(f, (mm.HarmonicBondForce, mm.HarmonicAngleForce)):
            f.setForceGroup(0)
        else:
            f.setForceGroup(1)
    return top, pos, system


def make_respa_baoab(dt_slow_fs: float, n_sub: int, temp_k: float, gamma_ps: float) -> mm.CustomIntegrator:
    """Classic r-RESPA / BAOAB MTS integrator (force group 0 fast, group 1 slow)."""
    dt_slow = dt_slow_fs * 1e-3  # ps
    dt_fast = dt_slow / n_sub
    kbt = (unit.MOLAR_GAS_CONSTANT_R * temp_k * unit.kelvin).value_in_unit(unit.kilojoule_per_mole)
    c1 = math.exp(-gamma_ps * dt_fast)
    c2 = math.sqrt(kbt * (1.0 - c1 * c1))

    integ = mm.CustomIntegrator(dt_slow * unit.picosecond)
    integ.addGlobalVariable("c1", c1)
    integ.addGlobalVariable("c2", c2)
    integ.addGlobalVariable("dt_slow", dt_slow)
    integ.addGlobalVariable("dt_fast", dt_fast)

    integ.addUpdateContextState()
    integ.addComputePerDof("v", "v + 0.5*dt_slow*f1/m")
    for _ in range(n_sub):
        integ.addComputePerDof("v", "v + 0.5*dt_fast*f0/m")
        integ.addComputePerDof("x", "x + 0.5*dt_fast*v")
        integ.addConstrainPositions()
        integ.addComputePerDof("v", "c1*v + c2*gaussian/sqrt(m)")
        integ.addConstrainVelocities()
        integ.addComputePerDof("x", "x + 0.5*dt_fast*v")
        integ.addConstrainPositions()
        integ.addComputePerDof("v", "v + 0.5*dt_fast*f0/m")
    integ.addComputePerDof("v", "v + 0.5*dt_slow*f1/m")
    integ.addConstrainVelocities()
    return integ


def make_secant_zerosum_mts(dt_slow_fs: float, n_sub: int, temp_k: float, gamma_ps: float) -> mm.CustomIntegrator:
    """1:1 O(N) per-DOF OpenMM CustomIntegrator translation of Round-2 winner.

    Per DOF i:
      - Maintains EMA-smoothed local secant stiffness kappa_i >= 0 of slow force f1
        with respect to x_i: k_new = -(f1 - prev_f1) / (x - prev_x), clipped to
        [0, m / dt_fast^2] for inner leapfrog stability.
      - Zero-sum force re-splitting around anchor x_ref = x (at outer step start):
          f1_total(x) = -kappa * (x - x_ref) + r1,  where r1 = f1(x_ref).
        Instead of applying f1 impulsively at outer dt_slow (which triggers r-RESPA
        resonance), the linear stiffness -kappa*(x - x_ref) is integrated inside the
        inner BAOAB loop at dt_fast, and the constant residual r1 is distributed
        uniformly across all 2*n_sub inner half-kicks (exact zero-sum total impulse
        dt_slow * r1).
    """
    dt_slow = dt_slow_fs * 1e-3  # ps
    dt_fast = dt_slow / n_sub
    kbt = (unit.MOLAR_GAS_CONSTANT_R * temp_k * unit.kelvin).value_in_unit(unit.kilojoule_per_mole)
    c1 = math.exp(-gamma_ps * dt_fast)
    c2 = math.sqrt(kbt * (1.0 - c1 * c1))

    integ = mm.CustomIntegrator(dt_slow * unit.picosecond)
    integ.addGlobalVariable("c1", c1)
    integ.addGlobalVariable("c2", c2)
    integ.addGlobalVariable("dt_fast", dt_fast)
    integ.addGlobalVariable("inv_dtf2", 1.0 / (dt_fast * dt_fast))
    integ.addGlobalVariable("inited", 0.0)

    integ.addPerDofVariable("kappa", 0.0)
    integ.addPerDofVariable("x_ref", 0.0)
    integ.addPerDofVariable("r1", 0.0)
    integ.addPerDofVariable("prev_x", 0.0)
    integ.addPerDofVariable("prev_f1", 0.0)

    integ.addUpdateContextState()
    # Evaluate slow force ONCE per outer step and update per-DOF secant stiffness.
    # Robustness for all-atom slow forces (torsion + GB cross-DOF coupling):
    #   - secant gate |x - prev_x| > 2e-3 nm (skip noise-dominated updates, e.g.
    #     light H atoms whose per-step displacement is fast-vibration dominated)
    #   - clip secant to [0, 0.25*m/dt_fast^2] (inner leapfrog accuracy bound)
    #   - EMA 0.7/0.3 then geometric decay *0.99 so stale bad curvature washes out
    integ.addComputePerDof("r1", "f1")
    integ.addComputePerDof(
        "kappa",
        "select(inited, "
        "0.99*(0.7*kappa + 0.3*select(step(abs(x - prev_x) - 0.002), "
        "min(max(-(r1 - prev_f1)/(x - prev_x + 1e-12), 0.0), 0.25*m*inv_dtf2), kappa)), "
        "0.0)",
    )
    integ.addComputePerDof("prev_x", "x")
    integ.addComputePerDof("prev_f1", "r1")
    integ.addComputeGlobal("inited", "1.0")
    integ.addComputePerDof("x_ref", "x")

    # Inner BAOAB loop with re-split local stiffness -kappa*(x - x_ref) + residual r1
    for _ in range(n_sub):
        integ.addComputePerDof("v", "v + 0.5*dt_fast*(f0 + r1 - kappa*(x - x_ref))/m")
        integ.addComputePerDof("x", "x + 0.5*dt_fast*v")
        integ.addConstrainPositions()
        integ.addComputePerDof("v", "c1*v + c2*gaussian/sqrt(m)")
        integ.addConstrainVelocities()
        integ.addComputePerDof("x", "x + 0.5*dt_fast*v")
        integ.addConstrainPositions()
        integ.addComputePerDof("v", "v + 0.5*dt_fast*(f0 + r1 - kappa*(x - x_ref))/m")
    integ.addConstrainVelocities()
    return integ


def make_respa_outer_ou(dt_slow_fs: float, n_sub: int, temp_k: float, gamma_ps: float) -> mm.CustomIntegrator:
    """Impulse-style r-RESPA with thermostat ONLY on the outer step.

    Tests whether the classic MTS resonance wall exists in real MD when the
    inner loop is NOT re-randomised every substep (i.e. no per-substep OU
    masking): outer O-half + inner velocity-Verlet x n_sub + outer O-half.
    This is the structure where the literature reports 2-4 fs MTS blowups.
    """
    dt_slow = dt_slow_fs * 1e-3  # ps
    dt_fast = dt_slow / n_sub
    kbt = (unit.MOLAR_GAS_CONSTANT_R * temp_k * unit.kelvin).value_in_unit(unit.kilojoule_per_mole)
    c1 = math.exp(-gamma_ps * dt_slow)
    c2 = math.sqrt(kbt * (1.0 - c1 * c1))

    integ = mm.CustomIntegrator(dt_slow * unit.picosecond)
    integ.addGlobalVariable("c1", c1)
    integ.addGlobalVariable("c2", c2)
    integ.addGlobalVariable("dt_slow", dt_slow)
    integ.addGlobalVariable("dt_fast", dt_fast)

    integ.addUpdateContextState()
    integ.addComputePerDof("v", "c1*v + c2*gaussian/sqrt(m)")
    integ.addConstrainVelocities()
    integ.addComputePerDof("v", "v + 0.5*dt_slow*f1/m")
    for _ in range(n_sub):
        integ.addComputePerDof("v", "v + 0.5*dt_fast*f0/m")
        integ.addComputePerDof("x", "x + 0.5*dt_fast*v")
        integ.addConstrainPositions()
        integ.addComputePerDof("x", "x + 0.5*dt_fast*v")
        integ.addConstrainPositions()
        integ.addComputePerDof("v", "v + 0.5*dt_fast*f0/m")
    integ.addComputePerDof("v", "v + 0.5*dt_slow*f1/m")
    integ.addConstrainVelocities()
    return integ


def dihedral(pos_nm: np.ndarray, idx: tuple[int, int, int, int]) -> float:
    p0, p1, p2, p3 = pos_nm[idx[0]], pos_nm[idx[1]], pos_nm[idx[2]], pos_nm[idx[3]]
    b0 = -1.0 * (p1 - p0)
    b1 = p2 - p1
    b2 = p3 - p2
    b1 /= np.linalg.norm(b1)
    v = b0 - np.dot(b0, b1) * b1
    w = b2 - np.dot(b2, b1) * b1
    x = np.dot(v, w)
    y = np.dot(np.cross(b1, v), w)
    return float(math.atan2(y, x))


def run_sim(
    system,
    positions,
    integrator,
    total_ps: float,
    burn_ps: float,
    sample_ps: float,
    dt_fs: float,
    platform_name: str = "CUDA",
    device_index: str = "0",
    seed: int = 42,
):
    platform = mm.Platform.getPlatformByName(platform_name)
    props = {}
    if platform_name == "CUDA":
        props = {"DeviceIndex": device_index, "Precision": "mixed"}
    elif platform_name == "OpenCL":
        props = {"DeviceIndex": device_index, "Precision": "mixed"}
    ctx = mm.Context(system, integrator, platform, props) if props else mm.Context(system, integrator, platform)
    ctx.setPositions(positions)
    mm.LocalEnergyMinimizer.minimize(ctx, maxIterations=200)
    ctx.setVelocitiesToTemperature(300.0 * unit.kelvin, seed)

    dt_ps = dt_fs * 1e-3
    n_burn = int(round(burn_ps / dt_ps))
    n_prod = int(round(total_ps / dt_ps))
    stride = max(1, int(round(sample_ps / dt_ps)))
    kb = unit.MOLAR_GAS_CONSTANT_R.value_in_unit(unit.kilojoule_per_mole / unit.kelvin)

    try:
        integrator.step(n_burn)
        phis, psis, temps = [], [], []
        done = 0
        while done < n_prod:
            chunk = min(stride, n_prod - done)
            integrator.step(chunk)
            done += chunk
            st = ctx.getState(getPositions=True, getEnergy=True)
            pos = st.getPositions(asNumpy=True).value_in_unit(unit.nanometer)
            ke = st.getKineticEnergy().value_in_unit(unit.kilojoule_per_mole)
            n_dof = 3 * system.getNumParticles() - system.getNumConstraints()
            if not np.all(np.isfinite(pos)) or not math.isfinite(ke) or ke > 1e5:
                return {"ok": False, "err": f"diverged (KE={ke})"}
            t_inst = 2.0 * ke / (n_dof * kb)
            temps.append(t_inst)
            phis.append(dihedral(pos, PHI_IDX))
            psis.append(dihedral(pos, PSI_IDX))
        return {
            "ok": True,
            "T_mean": float(np.mean(temps)),
            "T_err_pct": float(abs(np.mean(temps) - 300.0) / 300.0 * 100.0),
            "phi": np.asarray(phis),
            "psi": np.asarray(psis),
        }
    except Exception as exc:
        return {"ok": False, "err": str(exc)[:120]}


def main():
    ap = argparse.ArgumentParser(description="OpenMM CustomIntegrator verification for Secant Zero-Sum MTS")
    ap.add_argument("--system", choices=["ala2_gb", "ala2_tip3p"], default="ala2_gb")
    ap.add_argument("--platform", choices=["CUDA", "CPU", "OpenCL"], default="CUDA")
    ap.add_argument("--device", default="auto", help="CUDA/OpenCL DeviceIndex, or 'auto' to pick the freest GPU")
    ap.add_argument("--total-ps", type=float, default=200.0)
    ap.add_argument("--burn-ps", type=float, default=20.0)
    ap.add_argument("--sample-ps", type=float, default=0.2)
    ap.add_argument("--n-sub", type=int, default=8)
    ap.add_argument("--out-json", default="", help="Optional path to save summary JSON")
    args = ap.parse_args()

    device = pick_free_gpu() if args.device == "auto" else args.device
    args.device = device

    top, positions, system = build_system(args.system)
    temp_k = 300.0
    gamma_ps = 2.0

    print(
        f"System={args.system} ({top.getNumAtoms()} atoms) | Platform={args.platform} "
        f"| device={args.device} | total={args.total_ps}ps burn={args.burn_ps}ps",
        flush=True,
    )
    jsonl_path, ref_npz = _resume_paths(args.out_json)
    done = _load_resume(jsonl_path)
    n_cached = 0

    def run_ref(dt_fs: float, seed: int):
        integ = mm.LangevinMiddleIntegrator(temp_k * unit.kelvin, gamma_ps / unit.picosecond, dt_fs * unit.femtosecond)
        integ.setRandomNumberSeed(seed)
        return run_sim(
            system, positions, integ,
            total_ps=args.total_ps, burn_ps=args.burn_ps, sample_ps=args.sample_ps,
            dt_fs=dt_fs, platform_name=args.platform, device_index=args.device, seed=seed,
        )

    ref_key = json.dumps(_run_key(args, role="ref", dt_fs=0.5, seed=123), sort_keys=True)
    mts_key = json.dumps(_run_key(args, role="ref_mts", dt_fs=1.0, seed=321), sort_keys=True)
    cache_key_json = json.dumps({"proto": PROTOCOL_VERSION, "refs": [ref_key, mts_key]}, sort_keys=True)

    cached_refs = _load_ref_cache(ref_npz, cache_key_json)
    if cached_refs is not None:
        ref = {
            "ok": True,
            "T_mean": float(cached_refs["ref_T"]),
            "T_err_pct": float(cached_refs["ref_T_err"]),
            "phi": cached_refs["ref_phi"],
            "psi": cached_refs["ref_psi"],
        }
        ref_mts = {
            "ok": True,
            "T_mean": float(cached_refs["mts_T"]),
            "T_err_pct": float(cached_refs["mts_T_err"]),
            "phi": cached_refs["mts_phi"],
            "psi": cached_refs["mts_psi"],
        }
        print("References restored from resume cache.", flush=True)
    else:
        print("Running 0.5 fs LangevinMiddle reference...", flush=True)
        t0 = time.time()
        ref = run_ref(0.5, 123)
        if not ref["ok"]:
            print(f"Reference FAILED: {ref['err']}", flush=True)
            return 1
        print(
            f"Reference done in {time.time()-t0:.1f}s: T={ref['T_mean']:.2f} K "
            f"(err {ref['T_err_pct']:.2f}%), N={len(ref['phi'])}",
            flush=True,
        )
        print("Running 1.0 fs converged-MTS control...", flush=True)
        t0 = time.time()
        ref_mts = run_ref(1.0, 321)
        if not ref_mts["ok"]:
            print(f"Control FAILED: {ref_mts['err']}", flush=True)
            return 1
        _save_ref_cache(
            ref_npz,
            cache_key_json,
            {
                "ref_phi": ref["phi"], "ref_psi": ref["psi"],
                "ref_T": float(ref["T_mean"]), "ref_T_err": float(ref["T_err_pct"]),
                "mts_phi": ref_mts["phi"], "mts_psi": ref_mts["psi"],
                "mts_T": float(ref_mts["T_mean"]), "mts_T_err": float(ref_mts["T_err_pct"]),
            },
        )
        print(
            f"Control done in {time.time()-t0:.1f}s: T={ref_mts['T_mean']:.2f} K "
            f"(resume cache saved)",
            flush=True,
        )
    noise_phi = float(wasserstein_distance(ref_mts["phi"], ref["phi"]))
    noise_psi = float(wasserstein_distance(ref_mts["psi"], ref["psi"]))
    print(
        f"W1 noise floor: phi={noise_phi:.4f} psi={noise_psi:.4f}\n",
        flush=True,
    )

    print(f"{'dt_slow':>8s} | {'Method':18s} | {'Status':6s} | {'T (K)':>8s} | {'T_err%':>7s} | {'W1(phi)':>8s} | {'W1(psi)':>8s}", flush=True)
    print("-" * 78, flush=True)
    rows = []
    for dt_fs in (2.0, 4.0, 5.0, 6.0, 8.0):
        for label, builder in (
            ("RESPA-BAOAB", make_respa_baoab),
            ("Secant-ZeroSum", make_secant_zerosum_mts),
        ):
            key = _run_key(args, role="row", method=label, dt_fs=dt_fs, seed=42)
            kj = json.dumps(key, sort_keys=True)
            if kj in done:
                row = done[kj]
                rows.append(row)
                n_cached += 1
                if row.get("ok"):
                    print(
                        f"{dt_fs:6.1f}fs | {label:18s} | OK     | {row['T_mean']:8.2f} | "
                        f"{row['T_err_pct']:6.2f}% | {row['W1_phi']:8.4f} | {row['W1_psi']:8.4f}  [cached]",
                        flush=True,
                    )
                else:
                    print(
                        f"{dt_fs:6.1f}fs | {label:18s} | CRASH  | {'-':>8s} | {'-':>7s} | "
                        f"{'-':>8s} | {'-':>8s}  [cached]  ({row.get('err', '')})",
                        flush=True,
                    )
                continue
            integ = builder(dt_fs, n_sub=args.n_sub, temp_k=temp_k, gamma_ps=gamma_ps)
            integ.setRandomNumberSeed(42)
            r = run_sim(
                system, positions, integ,
                total_ps=args.total_ps, burn_ps=args.burn_ps, sample_ps=args.sample_ps,
                dt_fs=dt_fs, platform_name=args.platform, device_index=args.device, seed=42,
            )
            if not r["ok"]:
                print(f"{dt_fs:6.1f}fs | {label:18s} | CRASH  | {'-':>8s} | {'-':>7s} | {'-':>8s} | {'-':>8s}  ({r['err']})", flush=True)
                row = {"dt_fs": dt_fs, "method": label, "ok": False, "err": r["err"]}
            else:
                w_phi = float(wasserstein_distance(r["phi"], ref["phi"]))
                w_psi = float(wasserstein_distance(r["psi"], ref["psi"]))
                print(f"{dt_fs:6.1f}fs | {label:18s} | OK     | {r['T_mean']:8.2f} | {r['T_err_pct']:6.2f}% | {w_phi:8.4f} | {w_psi:8.4f}", flush=True)
                row = {
                    "dt_fs": dt_fs, "method": label, "ok": True,
                    "T_mean": r["T_mean"], "T_err_pct": r["T_err_pct"],
                    "W1_phi": w_phi, "W1_psi": w_psi,
                }
            _append_resume(jsonl_path, key, row)
            rows.append(row)
    if n_cached:
        print(f"({n_cached} row(s) restored from resume cache)", flush=True)
    if args.out_json:
        with open(args.out_json, "w") as fh:
            json.dump(
                {
                    "args": vars(args),
                    "ref_T": ref["T_mean"],
                    "ref_mts_T": ref_mts["T_mean"],
                    "noise_W1_phi": noise_phi,
                    "noise_W1_psi": noise_psi,
                    "rows": rows,
                },
                fh,
                indent=2,
            )
        print(f"Saved summary -> {args.out_json}", flush=True)


if __name__ == "__main__":
    main()
