#!/usr/bin/env bash
# Deploy Find My Force backend to Railway.
#
# Prerequisites:
#   npm install -g @railway/cli   (or: brew install railway)
#   railway login
#   railway init                  (first time only — creates a new project)
#
# Usage:
#   ./deploy.sh

set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
HDF5_SOURCE="$SCRIPT_DIR/../RadComDynamic_augmented.hdf5"
HDF5_GZ_DEST="$SCRIPT_DIR/RadComDynamic_augmented.hdf5.gz"

# --- Compress HDF5 into build context (192MB → ~130MB, stays under Railway's 500MB limit) ---
if [ ! -f "$HDF5_SOURCE" ]; then
    echo "ERROR: HDF5 file not found at $HDF5_SOURCE"
    exit 1
fi

echo "Compressing HDF5 into build context (~130MB)..."
gzip -c "$HDF5_SOURCE" > "$HDF5_GZ_DEST"

cleanup() {
    echo "Cleaning up compressed HDF5 from build context..."
    rm -f "$HDF5_GZ_DEST"
}
trap cleanup EXIT

# --- Deploy ---
echo "Deploying to Railway..."
cd "$SCRIPT_DIR"
railway up --detach

echo ""
echo "Deploy initiated! The Dockerfile will decompress the HDF5 during build."
echo "Generate a domain: Railway dashboard → Settings → Networking → Generate Domain"
