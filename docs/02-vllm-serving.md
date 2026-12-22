# 02. vLLM Serving Recipes & PCIe Tuning

[English](02-vllm-serving.md) / [한국어](02-vllm-serving-ko.md)

## 1. Pre-flight Check (2x RTX 6000 Ada)

```bash
./scripts/check_pcie_topo.sh
```

Verify:
1. Both GPUs appear at PCIe Gen4 x16 (or note x8 / cross-NUMA `SYS`).
2. Free disk space under `~/.cache/huggingface` is at least **70 GB** for BF16 weights.

## 2. Launching on 2x RTX 6000 Ada

### Docker (recommended — pinned `muse-glimmer-15` image)

```bash
./scripts/serve_ada_2x_docker.sh

# Cross-NUMA / P2P hang fallback:
DISABLE_P2P=1 ./scripts/serve_ada_2x_docker.sh

# Text-only mode (saves vision encoder profiling memory):
TEXT_ONLY=1 ./scripts/serve_ada_2x_docker.sh
```

### Native Python (vLLM nightly)

```bash
uv pip install -U vllm --torch-backend=auto --extra-index-url https://wheels.vllm.ai/nightly
./scripts/serve_ada_2x_native.sh
```

## 3. Generating Custom Commands from Python

```bash
cd src
uv run python -m case01_vllm_serving.main --profile ada-2x-tp2 --mode docker --dflash --disable-p2p
uv run python -m case01_vllm_serving.main --profile colab-g4-nvfp4 --mode native --dflash
uv run python -m case01_vllm_serving.main --profile colab-a100-80gb --mode native --text-only
```

## 4. Smoke Verification (Reasoning + Tool Calling)

```bash
cd src
uv run python -m case01_vllm_serving.main --smoke --smoke-tools
```

## Troubleshooting

- **Parser mismatch**: Some nightly builds register `--tool-call-parser muse` / `--reasoning-parser muse` instead of `muse_glimmer`. Override via `MUSE_PARSER=muse` or `--parser muse`.
- **Init hang on dual Ada**: Keep `--disable-custom-all-reduce`, ensure Docker uses `--ipc=host --shm-size=16g`, and enable `DISABLE_P2P=1` (`NCCL_P2P_DISABLE=1`).
- **DFlash-2 instability on `TP=2`**: Run first with `ENABLE_DFLASH=0` to establish a baseline tok/s, then re-enable `ENABLE_DFLASH=1` and compare.
