# 02. vLLM 서빙 레시피 및 PCIe 튜닝

[English](02-vllm-serving.md) / [한국어](02-vllm-serving-ko.md)

## 1. 사전 점검 (RTX 6000 Ada 2장)

```bash
./scripts/check_pcie_topo.sh
```

확인 항목:
1. 두 GPU가 PCIe Gen4 x16으로 잡히는지, 토폴로지가 `PIX`/`PHB`인지 `SYS`/`NODE`인지 확인합니다.
2. `~/.cache/huggingface` 디스크 여유 공간이 **최소 70 GB 이상**(BF16 기준)인지 확인합니다.

## 2. RTX 6000 Ada 2장 기동

### Docker (권장 — 공식 `muse-glimmer-15` 이미지)

```bash
./scripts/serve_ada_2x_docker.sh

# 크로스-NUMA 보드이거나 P2P 초기화 행(hang) 발생 시:
DISABLE_P2P=1 ./scripts/serve_ada_2x_docker.sh

# 텍스트 전용 모드 (비전 프로파일링 메모리 절약):
TEXT_ONLY=1 ./scripts/serve_ada_2x_docker.sh
```

### 네이티브 Python (vLLM nightly)

```bash
uv pip install -U vllm --torch-backend=auto --extra-index-url https://wheels.vllm.ai/nightly
./scripts/serve_ada_2x_native.sh
```

## 3. CLI로 프로파일별 커맨드 생성

```bash
cd src
uv run python -m case01_vllm_serving.main --profile ada-2x-tp2 --mode docker --dflash --disable-p2p
uv run python -m case01_vllm_serving.main --profile colab-g4-nvfp4 --mode native --dflash
uv run python -m case01_vllm_serving.main --profile colab-a100-80gb --mode native --text-only
```

## 4. 라이브 스모크 검증 (추론 + 툴 콜링)

```bash
cd src
uv run python -m case01_vllm_serving.main --smoke --smoke-tools
```

## 트러블슈팅

- **파서 이름 불일치**: vLLM 빌드에 따라 파서 이름이 `muse_glimmer` 대신 `muse`로 등록된 경우가 있습니다. `MUSE_PARSER=muse` 또는 `--parser muse`로 전환하세요.
- **2장 기동 중 멈춤(hang)**: `--disable-custom-all-reduce`를 유지하고 Docker의 `--ipc=host --shm-size=16g`를 확인한 뒤 `DISABLE_P2P=1` (`NCCL_P2P_DISABLE=1`)을 켜세요.
- **DFlash-2 비교 측정**: 먼저 `ENABLE_DFLASH=0`으로 `TP=2` 기준 속도를 측정한 뒤 `ENABLE_DFLASH=1`을 켜서 속도 향상폭을 비교하세요.
