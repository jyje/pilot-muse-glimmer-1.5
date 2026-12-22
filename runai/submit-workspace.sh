#!/usr/bin/env bash
set -euo pipefail

# Submit the Muse Glimmer 1.5 (2x RTX 6000 Ada) + VS Code + Nginx workspace via Run:ai CLI v2.
#
# Usage:
#   PROJECT=my-project IMAGE=registry.internal/ai/vllm-muse-glimmer-vscode:1.5 \
#   HF_CACHE_PVC=hf-model-cache-pvc WORKSPACE_PVC=dev-workspace-pvc \
#   ./runai/submit-workspace.sh

WORKSPACE_NAME="${WORKSPACE_NAME:-muse-glimmer-15-dev}"
PROJECT="${PROJECT:-my-project}"
IMAGE="${IMAGE:-registry.internal/ai/vllm-muse-glimmer-vscode:1.5}"
HF_CACHE_PVC="${HF_CACHE_PVC:-hf-model-cache-pvc}"
WORKSPACE_PVC="${WORKSPACE_PVC:-dev-workspace-pvc}"
DISABLE_P2P="${DISABLE_P2P:-0}"
ENABLE_DFLASH="${ENABLE_DFLASH:-1}"
CODE_SERVER_AUTH="${CODE_SERVER_AUTH:-none}"

exec runai workspace submit "${WORKSPACE_NAME}" \
  -p "${PROJECT}" \
  -i "${IMAGE}" \
  -g 2 \
  --cpu-core-request 8 \
  --cpu-memory-request 48G \
  --large-shm \
  --pvc "path=/cache/huggingface,claimname=${HF_CACHE_PVC}" \
  --pvc "path=/workspace,claimname=${WORKSPACE_PVC}" \
  --external-url container=8888 \
  -e "VLLM_TP=2" \
  -e "VLLM_KV_CACHE_DTYPE=fp8" \
  -e "VLLM_MAX_MODEL_LEN=131072" \
  -e "ENABLE_DFLASH=${ENABLE_DFLASH}" \
  -e "DISABLE_P2P=${DISABLE_P2P}" \
  -e "CODE_SERVER_AUTH=${CODE_SERVER_AUTH}"
