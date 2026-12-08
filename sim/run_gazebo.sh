#!/usr/bin/env bash
# Launch the AutoDNA-Nano Gazebo twin and run the extraction + sequencing protocol on it.
#
#   bash sim/run_gazebo.sh                         # defaults: example samples, motion x8
#   bash sim/run_gazebo.sh --speed 20 --kit SQK-RBK114.24 --samples my_samples.csv
#
# Any option is passed to software/run.py (see `python3 software/run.py -h`).
# Close the Gazebo window (or Ctrl+C) to exit.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

python3 sim/build_world.py > /dev/null

# WSL2/WSLg: render on the discrete GPU through Mesa's D3D12 driver (no effect on native Linux)
if grep -qi microsoft /proc/version 2>/dev/null; then
  export GALLIUM_DRIVER="${GALLIUM_DRIVER:-d3d12}"
  export MESA_D3D12_DEFAULT_ADAPTER_NAME="${MESA_D3D12_DEFAULT_ADAPTER_NAME:-NVIDIA}"
fi

GZ_PID=""
if ! gz service -l 2>/dev/null | grep -q "^/world/autodna_nano/set_pose_vector$"; then
  echo "Starting Gazebo (log: /tmp/autodna_gz.log) ..."
  gz sim -r sim/worlds/autodna_nano.sdf > /tmp/autodna_gz.log 2>&1 &
  GZ_PID=$!
  trap '[ -n "$GZ_PID" ] && kill "$GZ_PID" 2>/dev/null || true' INT TERM
fi

python3 software/run.py --gazebo --samples software/samples_example.csv --out sim_out_gazebo "$@"

if [ -n "$GZ_PID" ]; then
  echo
  echo "Run finished (outputs: --out folder, default sim_out_gazebo/). Close the Gazebo window to exit."
  wait "$GZ_PID" || true
fi
