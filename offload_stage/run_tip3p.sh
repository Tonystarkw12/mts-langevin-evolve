#!/bin/bash
# TIP3P verification suite runner for offload targets.
cd "$(dirname "$0")" || exit 1
exec python3 openmm_verify.py \
  --system ala2_tip3p \
  --platform OpenCL \
  --device 0 \
  --out-json results/openmm_ala2_tip3p.json
