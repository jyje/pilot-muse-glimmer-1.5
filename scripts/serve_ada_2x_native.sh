#!/usr/bin/env bash
set -euo pipefail

# Native vLLM serving for Meta Muse Glimmer 1.5 (30B) on 2x NVIDIA RTX 6000 Ada (PCIe, No-NVLink).
# Install nightly first:
#   uv pip install -U vllm --torch-backend=auto --extra-index-url https://wheels.vllm.ai/nightly

MODEL="${VLLM_MODEL:-meta-models/Muse-Glimmer-1.5-30B}"
DRAFTER="${VLLM_DRAFTER_MODEL:-meta-models/Muse-Glimmer-1.5-30B-assistant}"
HOST="${HOST:-127.0.0.1}"
PORT="${PORT:-8000}"
MAX_MODEL_LEN="${MAX_MODEL_LEN:-131072}"
GPU_MEM_UTIL="${GPU_MEM_UTIL:-0.90}"
MAX_NUM_SEQS="${MAX_NUM_SEQS:-32}"
PARSER="${MUSE_PARSER:-muse_glimmer}"
ENABLE_DFLASH="${ENABLE_DFLASH:-1}"
DISABLE_P2P="${DISABLE_P2P:-0}"
TEXT_ONLY="${TEXT_ONLY:-0}"

export CUDA_VISIBLE_DEVICES="${CUDA_VISIBLE_DEVICES:-0,1}"
if [[ "${DISABLE_P2P}" == "1" ]]; then
  export NCCL_P2P_DISABLE=1
fi

VLLM_ARGS=(
  serve "${MODEL}"
  --host "${HOST}"
  --port "${PORT}"
  --tensor-parallel-size 2
  --disable-custom-all-reduce
  --kv-cache-dtype fp8
  --generation-config auto
  --max-model-len "${MAX_MODEL_LEN}"
  --gpu-memory-utilization "${GPU_MEM_UTIL}"
  --max-num-seqs "${MAX_NUM_SEQS}"
  --enable-auto-tool-choice
  --tool-call-parser "${PARSER}"
  --reasoning-parser "${PARSER}"
)

if [[ "${TEXT_ONLY}" == "1" ]]; then
  VLLM_ARGS+=(--limit-mm-per-prompt '{"image": 0, "video": 0}')
fi

if [[ "${ENABLE_DFLASH}" == "1" ]]; then
  VLLM_ARGS+=(--speculative-config "{\"method\":\"dflash\",\"model\":\"${DRAFTER}\",\"num_speculative_tokens\":15}")
fi

exec vllm "${VLLM_ARGS[@]}"
