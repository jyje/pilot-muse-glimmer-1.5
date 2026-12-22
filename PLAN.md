# Plan

This file is the single source of truth for scope and progress. Each unchecked item is one meaningful piece of work and one proposed commit. No commit or push happens without explicit user approval.

## Goal

Build a reproducible pilot repository under `jyje/pilot-muse-glimmer-1.5` that serves **Meta Muse Glimmer 1.5 (30B)** via vLLM (targeting **2x RTX 6000 Ada 96 GB PCIe No-NVLink** and comparable **Google Colab** GPUs) and runs **LangChain DeepAgents CLI (`deepagents-code` / `dcode`)** as the coding agent harness inside Colab.

## Decisions

| Topic | Decision |
| --- | --- |
| Primary baseline | 2x NVIDIA RTX 6000 Ada (96 GB total, SM 8.9, PCIe Gen4 No-NVLink): BF16 weights (`~60 GB`) with `TP=2`, native Ada `--kv-cache-dtype fp8`, `--disable-custom-all-reduce`, and optional DFlash-2 (`meta-models/Muse-Glimmer-1.5-30B-assistant`) |
| Colab parity | Auto-select by detected GPU/VRAM: G4 RTX PRO 6000 96 GB (`NVFP4 + DFlash-2`), H100 80 GB (`BF16 + FP8 KV`), A100 80 GB (`BF16`, 32K ctx), and L4 24 GB / A100 40 GB fallback advisory (`llama-server` + Unsloth `UD-Q4_K_XL`) |
| DeepAgents CLI wiring | Generate `~/.deepagents/config.toml` mapping `vllm:<model>` to `langchain_openai.chat_models:ChatOpenAI` at `http://127.0.0.1:8000/v1` with `api_key_env = "VLLM_API_KEY"`, then invoke `dcode -n "<prompt>" --json` |
| Python and layout | Python 3.12, `uv` rooted at `src/`, `pilot_kit/` shared gateway & profiles, `case01_vllm_serving/`, `case02_deepagents_harness/`, `scripts/` for Ada 2x Docker/native launch, and Colab notebook `src/notebooks/01-colab-vllm-deepagents.ipynb` |
| Verification | Tier 1 offline unit/lint/type/notebook checks in CI; Tier 2/3 live GPU runs in Google Colab (G4/H100/A100 80 GB) and 2x RTX 6000 Ada workstation |

## Checklist

### Foundation & Init
- [x] Scaffold `jyje/pilot-muse-glimmer-1.5` from `jyje/template-pilot-ai-python`, run `init_pilot.py`, pin Python 3.12, and sync `uv` | `🎉 init: set up pilot-muse-glimmer-1.5`

### vLLM Serving Profiles & Gateway
- [x] Implement hardware profiles (`ada-2x-tp2`, `ada-2x-pp2`, `colab-g4-nvfp4`, `colab-h100-80gb`, `colab-a100-80gb`, `colab-l4-gguf`), command builders, and 2x Ada shell scripts (`scripts/*.sh`) | `✨ feat(serving): add 2x RTX 6000 Ada and Colab vLLM profiles`
- [x] Add protocol-typed `VLLMGateway`, wire `vllm` provider into `pilot_kit.llm`, update `doctor.py`, and implement `case01_vllm_serving` | `✨ feat(vllm): add vLLM gateway, provider, and serving CLI`

### DeepAgents CLI Harness & Colab Notebook
- [x] Add `pilot_kit.deepagents_config`, `case02_deepagents_harness`, and the Google Colab end-to-end notebook (`src/notebooks/01-colab-vllm-deepagents.ipynb`) | `✨ feat(harness): add DeepAgents CLI config and Colab notebook`

### Verification & Documentation
- [x] Write English and Korean READMEs (`README.md`, `README-ko.md`) and guides in `docs/` | `📄 docs(pilot): add serving and Colab DeepAgents guides`
- [x] Run `ruff check`, `ruff format --check`, `ty check`, and `pytest` (including offline notebook checks) | `✅ test(quality): verify lint, type checks, and offline tests`
- [x] Fix Colab notebook Cell 1 auto-clone before importing `pilot_kit` | `🐛 bug(notebook): auto-clone repo in first Colab cell before importing pilot_kit`
- [x] Add NVIDIA Run:ai Workspace appendix (`runai/Dockerfile` with vLLM + `code-server` + Nginx `:8888` + `dcode`, YAML/CLI templates, EN/KO guide, and offline validation tests) | `✨ feat(runai): add vLLM + VS Code + Nginx Run:ai workspace template`
- [ ] Build & submit `runai/workspace-template.yaml` on internal 2x RTX 6000 Ada Run:ai cluster and record TP=2 + DFlash-2 & `dcode` results | `✅ test(runai): record dual RTX 6000 Ada Run:ai workspace results`
