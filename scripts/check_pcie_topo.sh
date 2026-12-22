#!/usr/bin/env bash
set -euo pipefail

echo "=== GPU Inventory ==="
nvidia-smi --query-gpu=index,name,memory.total,compute_cap,pcie.link.gen.current,pcie.link.width.current --format=csv

echo
echo "=== PCIe / NUMA Topology (nvidia-smi topo -m) ==="
nvidia-smi topo -m

echo
echo "=== Disk Free Space (BF16 weights require >= 70 GB free) ==="
df -h . "${HOME}/.cache" 2>/dev/null || df -h .

echo
echo "Guidance:"
echo "  - PIX / PHB between GPU0 and GPU1: try TP=2 WITHOUT NCCL_P2P_DISABLE=1 first (keep --disable-custom-all-reduce)."
echo "  - SYS / NODE (cross-NUMA) or init hang: set DISABLE_P2P=1 (exports NCCL_P2P_DISABLE=1)."
