#!/usr/bin/env bash
set -euo pipefail

# Serve Meta Muse Glimmer 1.5 (30B) on 2x NVIDIA RTX 6000 Ada (96 GB total, PCIe, No-NVLink).
# Override defaults with env vars:
#   PORT=8000 MAX_MODEL_LEN=131072 ENABLE_DFLASH=1 DISABLE_P2P=1 TEXT_ONLY=0 ./scripts/serve_ada_2x_docker.sh

IMAGE="${VLLM_DOCKER_IMAGE:-vllm/vllm-openai:muse-glimmer-15}"
MODEL="${VLLM_MODEL:-meta-models/Muse-Glimmer-1.5-30B}"
DRAFTER="${VLLM_DRAFTER_MODEL:-meta-models/Muse-Glimmer-1.5-30B-assistant}"
PORT="${PORT:-8000}"
MAX_MODEL_LEN="${MAX_MODEL_LEN:-131072}"
GPU_MEM_UTIL="${GPU_MEM_UTIL:-0.90}"
MAX_NUM_SEQS="${MAX_NUM_SEQS:-32}"
PARSER="${MUSE_PARSER:-muse_glimmer}"
HF_CACHE="${HF_CACHE_DIR:-${HOME}/.cache/huggingface}"
SHM_SIZE="${SHM_SIZE:-16g}"
ENABLE_DFLASH="${ENABLE_DFLASH:-1}"
DISABLE_P2P="${DISABLE_P2P:-0}"
TEXT_ONLY="${TEXT_ONLY:-0}"

DOCKER_ENV=(-e "CUDA_VISIBLE_DEVICES=${CUDA_VISIBLE_DEVICES:-0,1}")
if [[ "${DISABLE_P2P}" == "1" ]]; then
  DOCKER_ENV+=(-e "NCCL_P2P_DISABLE=1")
fi
if [[ -n "${HF_TOKEN:-}" ]]; then
  DOCKER_ENV+=(-e "HF_TOKEN=${HF_TOKEN}")
fi

VLLM_ARGS=(
  "${MODEL}"
  --host 0.0.0.0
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

exec docker run --gpus all \
  --ipc=host \
  --shm-size="${SHM_SIZE}" \
  -p "${PORT}:${PORT}" \
  -v "${HF_CACHE}:/root/.cache/huggingface" \
  "${DOCKER_ENV[@]}" \
  "${IMAGE}" \
  "${VLLM_ARGS[@]}"
