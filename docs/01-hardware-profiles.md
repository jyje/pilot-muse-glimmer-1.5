# 01. Hardware Profiles: 2x RTX 6000 Ada vs. Google Colab Parity

[English](01-hardware-profiles.md) / [한국어](01-hardware-profiles-ko.md)

## Why 2x RTX 6000 Ada Needs a Specific Strategy

- **VRAM budget**: 48 GB x 2 = **96 GB total** (`SM 8.9`, Ada Lovelace).
- **Model footprint**: `meta-models/Muse-Glimmer-1.5-30B` in BF16 uses **~60 GB** for weights alone, plus **~5.6 GB** if the DFlash-2 drafter (`meta-models/Muse-Glimmer-1.5-30B-assistant`) is loaded. A single 48 GB card cannot hold BF16, so 2-GPU parallelism is required.
- **Precision fit**: Ada lacks Blackwell's native FP4 (`NVFP4`) tensor cores, but **natively supports BF16 and FP8**. Splitting BF16 weights across `TP=2` (~30 GB/GPU) and enabling `--kv-cache-dtype fp8` leaves ~10–15 GB/GPU (~20–30 GB total) for long-context KV cache.
- **No NVLink**: Inter-GPU traffic rides over PCIe Gen4. Always check `nvidia-smi topo -m` before deciding on `NCCL_P2P_DISABLE=1` and keep `--disable-custom-all-reduce` enabled by default.

## TP=2 vs. PP=2 on PCIe-Only Dual Ada

```mermaid
flowchart TD
    TOPO["nvidia-smi topo -m"] -->|PIX or PHB| TP2["ada-2x-tp2<br/>TP=2, --disable-custom-all-reduce<br/>DFlash-2 supported"]
    TOPO -->|SYS or NODE| P2P["ada-2x-tp2 + NCCL_P2P_DISABLE=1<br/>--ipc=host --shm-size=16g"]
    P2P -->|Still bottlenecked under high batch| PP2["ada-2x-pp2<br/>PP=2 (26/26 layers), minimal PCIe traffic"]
```

## Google Colab Parity Matrix

| Target | VRAM | Architecture | Closest Profile | Notes |
| --- | :---: | --- | --- | --- |
| **2x RTX 6000 Ada** *(baseline)* | 96 GB | Ada (SM 8.9) | `ada-2x-tp2` | BF16 + FP8 KV + DFlash-2 |
| **Colab G4 (RTX PRO 6000)** | 96 GB | Blackwell (SM 12.0) | `colab-g4-nvfp4` | Same 96 GB ceiling; native NVFP4 + DFlash-2 |
| **Colab H100** | 80 GB | Hopper (SM 9.0) | `colab-h100-80gb` | BF16 + FP8 KV, 64K default context |
| **Colab A100 80 GB** | 80 GB | Ampere (SM 8.0) | `colab-a100-80gb` | BF16, 32K default context (no native FP8 KV) |
| **Colab L4 / A100 40 GB** | 24–40 GB | Ada / Ampere | `colab-l4-gguf` | BF16 OOMs; use `llama-server` + Unsloth `UD-Q4_K_XL` |
