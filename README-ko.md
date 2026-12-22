<div align="center">

# jyje/pilot-muse-glimmer-1.5

<img width="120" src="https://raw.githubusercontent.com/marwin1991/profile-technology-icons/refs/heads/main/icons/python.png" alt="Python" title="Python"/>

<!-- pilot:tagline -->

🚀 Meta Muse Glimmer 1.5 (30B) vLLM 서빙 (RTX 6000 Ada 2장 / Colab) 및 Google Colab 내부 LangChain DeepAgents CLI 하네스 파일럿

<!-- /pilot:tagline -->

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.12-blue)](https://www.python.org)
[![vLLM](https://img.shields.io/badge/Serving-vLLM-00A8E8)](https://docs.vllm.ai)
[![DeepAgents](https://img.shields.io/badge/Harness-LangChain%20DeepAgents-1C3C3C)](https://docs.langchain.com)
[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/jyje/pilot-muse-glimmer-1.5/blob/main/src/notebooks/01-colab-vllm-deepagents.ipynb)

[English](README.md) / [한국어](README-ko.md) / [Docs](docs/README.md)

</div>

## 목표

**RTX 6000 Ada 2장 (총 96 GB, SM 8.9, PCIe Gen4 · NVLink 미지원)**을 기준 하드웨어로 삼아
**Meta Muse Glimmer 1.5 (`meta-models/Muse-Glimmer-1.5-30B`)**를 **vLLM**으로 서빙하고,
유사 스펙의 **Google Colab** 런타임 내부에서 **LangChain DeepAgents CLI (`deepagents-code` / `dcode`)**를
`http://127.0.0.1:8000/v1`에 연결해 코딩 에이전트 하네스까지 실행하는 파일럿입니다.

```mermaid
flowchart LR
    GPU["RTX 6000 Ada 2장 (96 GB, TP=2)<br/>또는 Colab G4 96 GB / A100·H100 80 GB"] --> VLLM["vLLM OpenAI 서버<br/>:8000/v1 (muse_glimmer 파서)"]
    CFG["~/.deepagents/config.toml<br/>ChatOpenAI -> localhost:8000/v1"] --> DCODE["LangChain DeepAgents CLI<br/>dcode -n '...' --json"]
    VLLM <--> DCODE
    DCODE --> WS["Colab / 로컬 워크스페이스<br/>파일 생성, 테스트 실행, JSON 리포트"]
```

## 하드웨어 프로파일 (RTX 6000 Ada 2장 기준 vs. Colab 유사 스펙)

| 프로파일 | 대상 하드웨어 | 총 VRAM | 엔진 · 가중치 | 핵심 옵션 |
| --- | --- | :---: | --- | --- |
| `ada-2x-tp2` *(기본)* | **RTX 6000 Ada 2장** (PCIe, No-NVLink) | 96 GB | vLLM · BF16 (~60 GB) + DFlash-2 | `--tensor-parallel-size 2 --kv-cache-dtype fp8 --disable-custom-all-reduce` |
| `ada-2x-pp2` | **RTX 6000 Ada 2장** (크로스-NUMA 대안) | 96 GB | vLLM · BF16 (~60 GB) | `--pipeline-parallel-size 2 --kv-cache-dtype fp8 --disable-custom-all-reduce` |
| `colab-g4-nvfp4` | **Colab G4** (RTX PRO 6000 Blackwell) | 96 GB | vLLM · NVFP4 (~21 GB) + DFlash-2 | Ada 2장과 동일한 96 GB VRAM + 네이티브 Blackwell FP4 |
| `colab-h100-80gb` | **Colab H100** | 80 GB | vLLM · BF16 (~60 GB) | `--kv-cache-dtype fp8 --max-model-len 65536` |
| `colab-a100-80gb` | **Colab A100 80 GB** | 80 GB | vLLM · BF16 (~60 GB) | `--max-model-len 32768 --gpu-memory-utilization 0.90` |
| `colab-l4-gguf` | **Colab L4 (24 GB) / A100 (40 GB)** | 24–40 GB | `llama-server` · Unsloth `UD-Q4_K_XL` | BF16 OOM으로 GGUF 우회 (`--temp 1.0 --top-p 0.95 --top-k 64`) |

## 빠른 시작

### 1. 로컬 개발 및 프로파일 생성 (GPU 불필요)

```bash
cp .env.sample .env
cd src && uv sync --python 3.12

uv run python -m case01_vllm_serving.main --list-profiles
uv run python -m case01_vllm_serving.main --profile ada-2x-tp2 --mode docker --dflash
uv run python -m case02_deepagents_harness.main --print-config
uv run pytest
```

### 2. RTX 6000 Ada 2장 서버 (PCIe · NVLink 없음)

```bash
./scripts/check_pcie_topo.sh                 # PIX/PHB vs SYS/NODE 토폴로지 및 디스크 70 GB+ 확인
./scripts/serve_ada_2x_docker.sh             # TP=2, FP8 KV 캐시, --disable-custom-all-reduce, DFlash-2
# SYS/NODE 보드이거나 초기화 행(hang) 발생 시:
DISABLE_P2P=1 ./scripts/serve_ada_2x_docker.sh
```

서버 기동 후 DeepAgents CLI(`dcode`)를 연결해 하네스 태스크를 실행합니다:

```bash
pip install -U deepagents-code
cd src
uv run python -m case02_deepagents_harness.main --write-config --run \
  --prompt "Create fizzbuzz.py and verify it with Python assertions."
```

### 3. Google Colab (선택 사항 — 유사 스펙 런타임 확보 시 진행 가능)

유사 스펙 GPU 런타임(G4 96 GB / H100 80 GB / A100 80 GB)을 사용할 수 있다면 상단 **Open In Colab** 배지 또는 [`src/notebooks/01-colab-vllm-deepagents.ipynb`](src/notebooks/01-colab-vllm-deepagents.ipynb)로도 동일하게 실행할 수 있습니다.

1. `nvidia-smi`로 Colab GPU를 자동 감지해 최적 프로파일을 선택합니다.
2. vLLM nightly(`https://wheels.vllm.ai/nightly`)와 `deepagents-code`(`dcode`)를 설치합니다.
3. 백그라운드로 `vllm serve`를 `127.0.0.1:8000`에 띄우고 `/health` 준비를 대기합니다.
4. `~/.deepagents/config.toml`을 생성한 뒤 `/content/deepagents-sandbox`에서 `dcode -n "..." --json`을 실행합니다.

### 4. 부록 — 사내 NVIDIA Run:ai Workspace (vLLM + VS Code Web + Nginx)

사내 **NVIDIA Run:ai** 클러스터의 **RTX 6000 Ada 2장** 환경에서는 [`runai/`](runai/) 템플릿으로 `vllm/vllm-openai:muse-glimmer-15` 이미지에 **VS Code Web(`code-server`)**, **Nginx 단일 포트 프록시(`:8888` → `/` VS Code, `/v1/` vLLM SSE API, `/health`)**, **`dcode`**를 한 번에 패키징해 웹에서 바로 실행할 수 있습니다.

```bash
docker build -f runai/Dockerfile -t registry.internal/ai/vllm-muse-glimmer-vscode:1.5 .
docker push registry.internal/ai/vllm-muse-glimmer-vscode:1.5
PROJECT=my-project IMAGE=registry.internal/ai/vllm-muse-glimmer-vscode:1.5 ./runai/submit-workspace.sh
```

Workspace YAML 템플릿, Host-based vs. Path-based 라우팅, 사내 권장 유즈케이스는 [부록: NVIDIA Run:ai Workspace 가이드](docs/04-runai-workspace-appendix-ko.md)를 참고하세요.

## 문서

| 문서 | 내용 |
| --- | --- |
| [하드웨어 프로파일](docs/01-hardware-profiles-ko.md) ([English](docs/01-hardware-profiles.md)) | RTX 6000 Ada 2장 PCIe No-NVLink 분석 및 Colab 유사 스펙 매핑 |
| [vLLM 서빙 레시피](docs/02-vllm-serving-ko.md) ([English](docs/02-vllm-serving.md)) | Docker/네이티브 플래그, FP8 KV 캐시, DFlash-2, NCCL P2P 트러블슈팅 |
| [Colab DeepAgents 하네스](docs/03-deepagents-colab-harness-ko.md) ([English](docs/03-deepagents-colab-harness.md)) | `~/.deepagents/config.toml`, `dcode -n --json`, Colab 운영 주의사항 |
| [부록: NVIDIA Run:ai Workspace](docs/04-runai-workspace-appendix-ko.md) ([English](docs/04-runai-workspace-appendix.md)) | `vllm` + VS Code Web(`code-server`) + Nginx `:8888` 프록시, YAML/CLI 템플릿 및 사내 유즈케이스 |

에이전트 컨텍스트: [AGENTS.md](AGENTS.md) · 목표: [GOAL.md](GOAL.md) · 진행 계획: [PLAN.md](PLAN.md)

## 라이선스

[MIT](LICENSE)
