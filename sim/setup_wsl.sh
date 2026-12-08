#!/usr/bin/env bash
# Install Gazebo Harmonic (LTS) + Python bindings for the AutoDNA-Nano simulation.
# Target: Ubuntu 24.04 (noble) or 22.04 (jammy), native or WSL2.
#   sudo bash sim/setup_wsl.sh
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then echo "run with sudo"; exit 1; fi
export DEBIAN_FRONTEND=noninteractive

apt-get update
apt-get install -y curl lsb-release gnupg ca-certificates

KEY=/usr/share/keyrings/pkgs-osrf-archive-keyring.gpg
curl -fsSL https://packages.osrfoundation.org/gazebo.gpg -o "$KEY"
echo "deb [arch=$(dpkg --print-architecture) signed-by=$KEY] http://packages.osrfoundation.org/gazebo/ubuntu-stable $(lsb_release -cs) main" \
  > /etc/apt/sources.list.d/gazebo-stable.list

apt-get update
apt-get install -y gz-harmonic \
  python3-gz-transport13 python3-gz-msgs10 \
  python3-numpy python3-yaml python3-pil \
  mesa-utils

echo
echo "Installed:"; gz sim --versions
python3 -c "from gz.transport13 import Node; from gz.msgs10.pose_v_pb2 import Pose_V; print('python bindings OK')"
