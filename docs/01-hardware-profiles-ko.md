# 01. 하드웨어 프로파일: RTX 6000 Ada 2장 vs. Google Colab 유사 스펙

[English](01-hardware-profiles.md) / [한국어](01-hardware-profiles-ko.md)

## RTX 6000 Ada 2장(No-NVLink)의 핵심 제약과 전략

- **VRAM 예산**: 48 GB × 2 = **총 96 GB** (`SM 8.9`, Ada Lovelace).
- **모델 크기**: `meta-models/Muse-Glimmer-1.5-30B` BF16 가중치만 **약 60 GB**, DFlash-2 드래프터(`meta-models/Muse-Glimmer-1.5-30B-assistant`) 추가 시 **약 5.6 GB**가 더해집니다. 48 GB 1장에는 올릴 수 없어 2장 병렬 구성이 필수입니다.
- **정밀도 전략**: Ada는 Blackwell 전용 `NVFP4` Tensor Core는 없지만 **BF16과 FP8을 네이티브 지원**합니다. 따라서 **BF16 가중치(`TP=2`, 카드당 ~30 GB) + FP8 KV 캐시(`--kv-cache-dtype fp8`)** 조합이 정석이며, 카드당 ~10~15 GB(총 ~20~30 GB)의 KV 캐시 여유가 확보됩니다.
- **NVLink 미지원**: GPU 간 통신이 PCIe Gen4를 탑니다. `nvidia-smi topo -m`으로 토폴로지를 확인한 뒤 `NCCL_P2P_DISABLE=1` 여부를 결정하고, `--disable-custom-all-reduce`는 기본으로 켜둡니다.

## PCIe-Only 환경에서의 `TP=2` vs. `PP=2`

```mermaid
flowchart TD
    TOPO["nvidia-smi topo -m"] -->|PIX 또는 PHB| TP2["ada-2x-tp2<br/>TP=2, --disable-custom-all-reduce<br/>DFlash-2 지원"]
    TOPO -->|SYS 또는 NODE| P2P["ada-2x-tp2 + NCCL_P2P_DISABLE=1<br/>--ipc=host --shm-size=16g"]
    P2P -->|고동시성 배치에서 PCIe 병목 지속 시| PP2["ada-2x-pp2<br/>PP=2 (26/26 레이어), 최소 PCIe 통신"]
```

## Google Colab 유사 스펙 매핑

| 대상 하드웨어 | 총 VRAM | 아키텍처 | 매핑 프로파일 | 비고 |
| --- | :---: | --- | --- | --- |
| **RTX 6000 Ada 2장** *(기준)* | 96 GB | Ada (SM 8.9) | `ada-2x-tp2` | BF16 + FP8 KV + DFlash-2 |
| **Colab G4 (RTX PRO 6000)** | 96 GB | Blackwell (SM 12.0) | `colab-g4-nvfp4` | 동일한 96 GB VRAM + 네이티브 NVFP4 + DFlash-2 |
| **Colab H100** | 80 GB | Hopper (SM 9.0) | `colab-h100-80gb` | BF16 + FP8 KV, 기본 64K 컨텍스트 |
| **Colab A100 80 GB** | 80 GB | Ampere (SM 8.0) | `colab-a100-80gb` | BF16, 기본 32K 컨텍스트 (FP8 KV 미지원) |
| **Colab L4 / A100 40 GB** | 24–40 GB | Ada / Ampere | `colab-l4-gguf` | BF16 OOM → `llama-server` + Unsloth `UD-Q4_K_XL` 우회 |
