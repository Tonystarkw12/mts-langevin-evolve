#!/usr/bin/env python3
"""Generate publication-quality figures from existing archived data (no re-runs)."""

from __future__ import annotations

import json
import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FIG_DIR = os.path.join(HERE, "figures")
os.makedirs(FIG_DIR, exist_ok=True)

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 10,
    "axes.titlesize": 11,
    "axes.titleweight": "bold",
    "axes.labelsize": 10,
    "xtick.labelsize": 9,
    "ytick.labelsize": 9,
    "legend.fontsize": 8.5,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.alpha": 0.25,
    "grid.linestyle": "--",
})

C_RESPA = "#6B7280"
C_MOLL = "#2563EB"
C_R1 = "#059669"
C_R2 = "#D97706"
C_FAIL = "#DC2626"


def make_fig1():
    """Fig 1: 2D Surrogate Triumph (Left) vs All-Atom OpenMM Transfer Failure (Right)."""
    gb = json.load(open(os.path.join(ROOT, "results/openmm_ala2_gb.json")))

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 4.1), dpi=300)

    # --- Left panel: 2D Surrogate 5-seed fair-stride scores ---
    labels = [
        "RESPA\n(R1 base)",
        "Mollified\n(R1 ref)",
        "IMID-RLS\n(R1 Isl3)",
        "CV-RESPA\n(R1 Isl1)",
        "RESPA\n(R2 base)",
        "Secant-ZS\n(R2 O(N))",
    ]
    scores = [0.3328, 0.5996, 0.8572, 0.8593, 0.2970, 0.8092]
    colors = [C_RESPA, C_MOLL, C_R1, C_R1, C_RESPA, C_R2]
    x = np.arange(len(labels))
    bars = ax1.bar(x, scores, color=colors, width=0.62, edgecolor="#1F2937", linewidth=0.6)
    ax1.axvline(3.5, color="#9CA3AF", linestyle=":", linewidth=1.2)
    ax1.text(1.5, 0.96, "Round 1 (Linear 2D)", ha="center", va="top", fontsize=8.5, color="#374151")
    ax1.text(4.5, 0.96, "Round 2 (Nonlinear\n+ Single-Walker O(N))", ha="center", va="top", fontsize=8.0, color="#374151")
    for b, s in zip(bars, scores):
        ax1.text(b.get_x() + b.get_width() / 2, s + 0.018, f"{s:.3f}", ha="center", va="bottom", fontsize=8.5, fontweight="bold")
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, fontsize=8)
    ax1.set_ylim(0, 1.05)
    ax1.set_ylabel("5-Seed Fair-Stride Combined Score")
    ax1.set_title("(a) 2D Surrogate Benchmark: Clear Algorithmic Gain")

    # --- Right panel: OpenMM GB Alanine Dipeptide temperature vs dt ---
    dts_respa, t_respa = [], []
    dts_sec, t_sec = [], []
    crash_dt = None
    for r in gb["rows"]:
        if r["method"] == "RESPA-BAOAB" and r["ok"]:
            dts_respa.append(r["dt_fs"])
            t_respa.append(r["T_mean"])
        elif r["method"] == "Secant-ZeroSum":
            if r["ok"]:
                dts_sec.append(r["dt_fs"])
                t_sec.append(r["T_mean"])
            else:
                crash_dt = r["dt_fs"]

    ax2.axhline(300.0, color="#111827", linestyle="--", linewidth=1.0, label="Target T = 300 K")
    ax2.plot(dts_respa, t_respa, "o-", color=C_RESPA, linewidth=2.0, markersize=6, label="RESPA-BAOAB (2-8 fs stable)")
    ax2.plot(dts_sec, t_sec, "s-", color=C_FAIL, linewidth=2.0, markersize=6, label="Secant-ZeroSum (R2 winner)")
    if crash_dt is not None:
        ax2.scatter([crash_dt], [740], marker="X", s=110, color=C_FAIL, zorder=5)
        ax2.annotate("CRASH\n(8 fs)", xy=(crash_dt, 740), xytext=(crash_dt - 1.1, 710),
                     fontsize=8.5, fontweight="bold", color=C_FAIL,
                     arrowprops=dict(arrowstyle="->", color=C_FAIL, lw=1.0))
    # Mark real wall at 10 fs
    ax2.axvline(10.0, color="#7C3AED", linestyle=":", linewidth=1.4)
    ax2.text(9.85, 420, "Real MTS Wall\n(~10 fs, both crash)", ha="right", va="center",
             fontsize=8, color="#6D28D9", fontweight="bold")
    ax2.set_xlim(1.5, 10.6)
    ax2.set_ylim(200, 790)
    ax2.set_xlabel("Outer Time Step $\\Delta t_{\\mathrm{slow}}$ (fs)")
    ax2.set_ylabel("Kinetic Temperature $T$ (K)")
    ax2.set_title("(b) All-Atom OpenMM Transfer (GBn2 Alanine): Overheating")
    ax2.legend(loc="upper left", frameon=True, framealpha=0.9)

    fig.tight_layout(pad=1.4)
    for ext in ("pdf", "png"):
        fig.savefig(os.path.join(FIG_DIR, f"fig1_surrogate_vs_transfer.{ext}"), bbox_inches="tight")
    plt.close(fig)


def make_fig2():
    """Fig 2: Real All-Atom Wall Map (GB Outer-OU vs BAOAB) & TIP3P Constrained Results."""
    wall = json.load(open(os.path.join(ROOT, "results/wall_calib_outer_ou.json")))
    tip3p = json.load(open(os.path.join(ROOT, "results/openmm_ala2_tip3p.json")))

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 4.0), dpi=300)

    # --- Left panel: GB wall scan (Outer-OU) ---
    dts_ok, t_ok = [], []
    for r in wall["rows"]:
        if r["ok"]:
            dts_ok.append(r["dt_fs"])
            t_ok.append(r["T_mean"])
    ax1.axhline(300.0, color="#111827", linestyle="--", linewidth=1.0, label="Target T = 300 K")
    ax1.plot(dts_ok, t_ok, "o-", color=C_MOLL, linewidth=2.0, markersize=6, label="Outer-OU RESPA (no inner thermostat)")
    ax1.scatter([10.0], [345], marker="X", s=120, color=C_FAIL, zorder=5, label="Crash (Outer-OU & BAOAB @ 10 fs)")
    ax1.axvline(10.0, color=C_FAIL, linestyle=":", linewidth=1.3)
    ax1.annotate("$\\pi / \\omega_{\\mathrm{OH}} \\approx 10$ fs\nBoth Outer-OU &\nBAOAB crash",
                 xy=(10.0, 345), xytext=(6.2, 338), fontsize=8.2, color=C_FAIL, fontweight="bold",
                 arrowprops=dict(arrowstyle="->", color=C_FAIL, lw=1.0))
    ax1.set_xlim(1.5, 11.0)
    ax1.set_ylim(260, 370)
    ax1.set_xlabel("Outer Time Step $\\Delta t_{\\mathrm{slow}}$ (fs)")
    ax1.set_ylabel("Kinetic Temperature $T$ (K)")
    ax1.set_title("(a) Unconstrained GBn2: Real Wall at $\\sim 10$ fs")
    ax1.legend(loc="lower left", frameon=True, framealpha=0.9)

    # --- Right panel: TIP3P constrained W1(phi) & T ---
    dts_r, w_r, t_r = [], [], []
    dts_s, w_s, t_s = [], [], []
    for r in tip3p["rows"]:
        if r["method"] == "RESPA-BAOAB" and r["ok"]:
            dts_r.append(r["dt_fs"]); w_r.append(r["W1_phi"]); t_r.append(r["T_mean"])
        elif r["method"] == "Secant-ZeroSum" and r["ok"]:
            dts_s.append(r["dt_fs"]); w_s.append(r["W1_phi"]); t_s.append(r["T_mean"])

    ax2.axhline(tip3p["noise_W1_phi"], color="#111827", linestyle="--", linewidth=1.0,
                label=f"W1($\\phi$) noise floor ({tip3p['noise_W1_phi']:.2f})")
    ax2.plot(dts_r, w_r, "o-", color=C_RESPA, linewidth=2.0, markersize=6, label="RESPA-BAOAB (T: 259->193 K)")
    ax2.plot(dts_s, w_s, "s-", color=C_R2, linewidth=2.0, markersize=6, label="Secant-ZeroSum (T: 299->112 K)")
    ax2.set_xlim(1.5, 8.5)
    ax2.set_ylim(0, 1.38)
    ax2.set_xlabel("Outer Time Step $\\Delta t_{\\mathrm{slow}}$ (fs)")
    ax2.set_ylabel("Ramachandran $W_1(\\phi)$ (rad)")
    ax2.set_title("(b) Explicit TIP3P (Constrained): Distribution Collapse $\\geq 5$ fs")
    ax2.legend(loc="upper left", frameon=True, framealpha=0.9)

    fig.tight_layout(pad=1.4)
    for ext in ("pdf", "png"):
        fig.savefig(os.path.join(FIG_DIR, f"fig2_wall_and_tip3p.{ext}"), bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    make_fig1()
    make_fig2()
    print("Generated figures in", FIG_DIR)
