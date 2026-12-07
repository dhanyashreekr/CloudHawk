#!/usr/bin/env bash
# Prepare a fresh Ubuntu 24.04 EC2 instance to run CloudHawk (Docker + Compose plugin + swap).
# NOT tested on a real instance from the development sandbox; read it before you run it.
#   scp CloudHawk.zip ubuntu@<ip>:~   (or use SSM Session Manager)
#   ssh ubuntu@<ip> 'bash -s' < deploy/ec2-setup.sh
set -euo pipefail

sudo apt-get update -y
sudo apt-get install -y ca-certificates curl unzip

# Docker Engine + Compose plugin from Docker's official convenience script.
if ! command -v docker >/dev/null; then
  curl -fsSL https://get.docker.com | sudo sh
fi
sudo usermod -aG docker "$USER"

# 2 GB swap: the backend image trains its ML models at build time and a small instance can run out of memory.
if ! swapon --show | grep -q /swapfile; then
  sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile
  sudo mkswap /swapfile && sudo swapon /swapfile
  echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
fi

echo
echo "Done. Log out and back in (so the docker group applies), then:"
echo "  unzip CloudHawk-*.zip && cd CloudHawk"
echo "  cp .env.example .env && nano .env     # set every password / token to your own long random value"
echo "  docker compose up --build -d"
echo "  python3 scripts/smoke_test.py --simulate"
