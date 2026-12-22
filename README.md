<div align="center">

# jyje/pilot-muse-glimmer-1.5

<img width="120" src="https://raw.githubusercontent.com/marwin1991/profile-technology-icons/refs/heads/main/icons/python.png" alt="Python" title="Python"/>

<!-- pilot:tagline -->

🚀 Pilot project for serving Meta Muse Glimmer 1.5 (30B) with vLLM (2x RTX 6000 Ada / Colab) and running LangChain DeepAgents CLI inside Google Colab

<!-- /pilot:tagline -->

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.12-blue)](https://www.python.org)
[![vLLM](https://img.shields.io/badge/Serving-vLLM-00A8E8)](https://docs.vllm.ai)
[![DeepAgents](https://img.shields.io/badge/Harness-LangChain%20DeepAgents-1C3C3C)](https://docs.langchain.com)
[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/jyje/pilot-muse-glimmer-1.5/blob/main/src/notebooks/01-colab-vllm-deepagents.ipynb)

[English](README.md) / [한국어](README-ko.md) / [Docs](docs/README.md)

</div>

## Goal

Serve **Meta Muse Glimmer 1.5 (`meta-models/Muse-Glimmer-1.5-30B`)** with **vLLM** using a
**2x NVIDIA RTX 6000 Ada (96 GB total, PCIe Gen4 without NVLink)** hardware baseline alongside
comparable **Google Colab** GPU runtimes, and wire **LangChain DeepAgents CLI (`deepagents-code` /
`dcode`)** directly to `http://127.0.0.1:8000/v1` inside the same Colab session.

```mermaid
flowchart LR
    GPU["2x RTX 6000 Ada (96 GB, TP=2)<br/>or Colab G4 96 GB / A100-H100 80 GB"] --> VLLM["vLLM OpenAI Server<br/>:8000/v1 (muse_glimmer parser)"]
    CFG["~/.deepagents/config.toml<br/>ChatOpenAI -> localhost:8000/v1"] --> DCODE["LangChain DeepAgents CLI<br/>dcode -n '...' --json"]
    VLLM <--> DCODE
    DCODE --> WS["Colab / Local Workspace<br/>files, shell tests, JSON report"]
```

## Hardware Profiles (2x RTX 6000 Ada Baseline vs. Colab Parity)

| Profile | Target Hardware | Total VRAM | Engine & Weights | Key Flags |
| --- | --- | :---: | --- | --- |
| `ada-2x-tp2` *(default)* | **2x RTX 6000 Ada** (PCIe, No-NVLink) | 96 GB | vLLM · BF16 (~60 GB) + DFlash-2 | `--tensor-parallel-size 2 --kv-cache-dtype fp8 --disable-custom-all-reduce` |
| `ada-2x-pp2` | **2x RTX 6000 Ada** (cross-NUMA fallback) | 96 GB | vLLM · BF16 (~60 GB) | `--pipeline-parallel-size 2 --kv-cache-dtype fp8 --disable-custom-all-reduce` |
| `colab-g4-nvfp4` | **Colab G4** (RTX PRO 6000 Blackwell) | 96 GB | vLLM · NVFP4 (~21 GB) + DFlash-2 | Closest Colab VRAM parity (96 GB) + native Blackwell FP4 |
| `colab-h100-80gb` | **Colab H100** | 80 GB | vLLM · BF16 (~60 GB) | `--kv-cache-dtype fp8 --max-model-len 65536` |
| `colab-a100-80gb` | **Colab A100 80 GB** | 80 GB | vLLM · BF16 (~60 GB) | `--max-model-len 32768 --gpu-memory-utilization 0.90` |
| `colab-l4-gguf` | **Colab L4 (24 GB) / A100 (40 GB)** | 24–40 GB | `llama-server` · Unsloth `UD-Q4_K_XL` | BF16 OOMs; use GGUF fallback (`--temp 1.0 --top-p 0.95 --top-k 64`) |

## Quick Start

### 1. Local Dev & Profile Generator (no GPU required)

```bash
cp .env.sample .env
cd src && uv sync --python 3.12

uv run python -m case01_vllm_serving.main --list-profiles
uv run python -m case01_vllm_serving.main --profile ada-2x-tp2 --mode docker --dflash
uv run python -m case02_deepagents_harness.main --print-config
uv run pytest
```

### 2. Dual RTX 6000 Ada Host (PCIe, No-NVLink)

```bash
./scripts/check_pcie_topo.sh                 # check PIX/PHB vs SYS/NODE topology and disk >= 70 GB
./scripts/serve_ada_2x_docker.sh             # TP=2, FP8 KV cache, --disable-custom-all-reduce, DFlash-2
# If topo shows SYS/NODE or init hangs:
DISABLE_P2P=1 ./scripts/serve_ada_2x_docker.sh
```

Then configure and run LangChain DeepAgents CLI against the local vLLM endpoint:

```bash
pip install -U deepagents-code
cd src
uv run python -m case02_deepagents_harness.main --write-config --run \
  --prompt "Create fizzbuzz.py and verify it with Python assertions."
```

### 3. Google Colab (Optional — Runnable on Comparable High-VRAM Runtimes)

The same workflow can also run inside Google Colab using [`src/notebooks/01-colab-vllm-deepagents.ipynb`](src/notebooks/01-colab-vllm-deepagents.ipynb) (via the **Open In Colab** badge above) whenever a comparable GPU runtime (G4 96 GB / H100 80 GB / A100 80 GB) is available:

1. Auto-detects the Colab GPU (`nvidia-smi`) and selects `colab-g4-nvfp4`, `colab-h100-80gb`, `colab-a100-80gb`, or warns to use the `colab-l4-gguf` fallback.
2. Installs vLLM nightly (`https://wheels.vllm.ai/nightly`) and `deepagents-code` (`dcode`).
3. Starts `vllm serve` in the background on `127.0.0.1:8000` and waits for `/health`.
4. Writes `~/.deepagents/config.toml` and runs `dcode -n "..." --json` inside `/content/deepagents-sandbox`.

### 4. Appendix — NVIDIA Run:ai Workspace (vLLM + VS Code Web + Nginx)

For on-prem / enterprise **NVIDIA Run:ai** clusters with **2x RTX 6000 Ada**, [`runai/`](runai/) packages a single custom image (`vllm/vllm-openai:muse-glimmer-15` + `code-server` + `nginx` + `dcode`) behind a single unprivileged proxy port (`:8888` → `/` VS Code Web, `/v1/` vLLM SSE API, `/health`):

```bash
docker build -f runai/Dockerfile -t registry.internal/ai/vllm-muse-glimmer-vscode:1.5 .
docker push registry.internal/ai/vllm-muse-glimmer-vscode:1.5
PROJECT=my-project IMAGE=registry.internal/ai/vllm-muse-glimmer-vscode:1.5 ./runai/submit-workspace.sh
```

See [Appendix: NVIDIA Run:ai Workspace](docs/04-runai-workspace-appendix.md) for the Workspace YAML template, Host-based vs. Path-based routing notes, and team deployment use cases.

## Cases & Verification

| Component | What it covers | Verification status |
| --- | --- | --- |
| `case01_vllm_serving` | Hardware profiles, Docker/native commands, `/health` + reasoning/tool-call smoke check, LangGraph verification | Offline unit & FakeLLM DAG tests pass in CI; live GPU smoke pending |
| `case02_deepagents_harness` | `~/.deepagents/config.toml` generator and non-interactive `dcode -n --json` harness runner | Offline unit & subprocess tests pass in CI; live Colab run pending |
| `01-colab-vllm-deepagents.ipynb` | Full Colab bootstrap, vLLM background serve, and `dcode` execution | `kind: example` — offline contract cell passes in CI; live GPU execution pending |

## Docs

| Guide | What it covers |
| --- | --- |
| [Hardware profiles](docs/01-hardware-profiles.md) ([한국어](docs/01-hardware-profiles-ko.md)) | 2x RTX 6000 Ada PCIe No-NVLink analysis & Colab GPU parity |
| [vLLM serving recipes](docs/02-vllm-serving.md) ([한국어](docs/02-vllm-serving-ko.md)) | Docker/native flags, FP8 KV cache, DFlash-2, NCCL P2P troubleshooting |
| [DeepAgents CLI in Colab](docs/03-deepagents-colab-harness.md) ([한국어](docs/03-deepagents-colab-harness-ko.md)) | `~/.deepagents/config.toml`, `dcode -n --json`, and Colab runtime caveats |
| [Appendix: NVIDIA Run:ai Workspace](docs/04-runai-workspace-appendix.md) ([한국어](docs/04-runai-workspace-appendix-ko.md)) | `vllm` + VS Code Web (`code-server`) + Nginx `:8888` proxy, YAML/CLI templates, and enterprise use cases |

Agent context: [AGENTS.md](AGENTS.md) · Scope: [GOAL.md](GOAL.md) · Progress: [PLAN.md](PLAN.md)

## License

[MIT](LICENSE)
