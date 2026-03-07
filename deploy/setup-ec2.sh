#!/usr/bin/env bash
# Find My Force - EC2 Deployment Script
# Run this on a fresh Ubuntu 22.04+ EC2 instance
#
# Prerequisites:
#   - EC2 instance with at least 2GB RAM (t3.small or better)
#   - Security group allowing inbound port 8000 (or 80 if using nginx)
#   - SSH access to the instance
#
# Usage:
#   1. SCP the backend directory to the EC2 instance:
#      scp -r backend/ ubuntu@<EC2_IP>:~/fmf/
#      scp RadComDynamic.hdf5 ubuntu@<EC2_IP>:~/fmf/
#
#   2. SSH into the instance and run:
#      cd ~/fmf && chmod +x deploy/setup-ec2.sh && ./deploy/setup-ec2.sh
#
#   3. Edit the .env file with your production settings:
#      nano ~/fmf/.env
#
#   4. Start the server:
#      cd ~/fmf && docker compose up -d
#
#   5. Check it's running:
#      curl http://localhost:8000/health

set -euo pipefail

echo "=== Find My Force - EC2 Setup ==="

# Update system
echo "[1/4] Updating system packages..."
sudo apt-get update -qq
sudo apt-get upgrade -y -qq

# Install Docker
if ! command -v docker &> /dev/null; then
    echo "[2/4] Installing Docker..."
    sudo apt-get install -y -qq ca-certificates curl gnupg
    sudo install -m 0755 -d /etc/apt/keyrings
    curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
    sudo chmod a+r /etc/apt/keyrings/docker.gpg
    echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
    sudo apt-get update -qq
    sudo apt-get install -y -qq docker-ce docker-ce-cli containerd.io docker-compose-plugin
    sudo usermod -aG docker $USER
    echo "Docker installed. You may need to log out and back in for group changes."
else
    echo "[2/4] Docker already installed."
fi

# Set up firewall
echo "[3/4] Configuring firewall..."
sudo ufw allow 22/tcp   # SSH
sudo ufw allow 8000/tcp # API
sudo ufw --force enable

# Create production .env if it doesn't exist
if [ ! -f .env ]; then
    echo "[4/4] Creating production .env..."
    ADMIN_KEY=$(python3 -c "import secrets; print(secrets.token_urlsafe(48))" 2>/dev/null || openssl rand -base64 48 | tr -d '/+=' | head -c 64)
    cat > .env << EOF
FMF_ADMIN_API_KEY=${ADMIN_KEY}
FMF_HDF5_PATH=RadComDynamic.hdf5
FMF_SCENARIO_PATH=scenarios/default.json
FMF_TICK_INTERVAL_SECONDS=2.0
FMF_CORS_ORIGINS=["*"]
FMF_OBSERVATION_BUFFER_MAX=50000
FMF_MAX_REQUEST_SIZE_BYTES=1048576
FMF_MAX_BATCH_SIZE=100
FMF_RATE_LIMIT_PER_MINUTE=120
FMF_RATE_LIMIT_SUBMISSIONS_PER_MINUTE=60
EOF
    echo ""
    echo "========================================"
    echo "ADMIN API KEY (save this!):"
    echo "${ADMIN_KEY}"
    echo "========================================"
    echo ""
else
    echo "[4/4] .env already exists, skipping."
fi

echo ""
echo "=== Setup complete ==="
echo ""
echo "Next steps:"
echo "  1. Make sure RadComDynamic.hdf5 is in $(pwd)/"
echo "  2. Review .env settings: nano .env"
echo "  3. Build and start: docker compose up -d --build"
echo "  4. Check status: docker compose logs -f"
echo "  5. Test: curl http://localhost:8000/health"
echo ""
echo "To stop:  docker compose down"
echo "To view logs: docker compose logs -f"
