# GOAL

## Initial prompt

> "Github jyje로 모델 서빙하고 google colab 내부에서 langchain deepagent cli로 하네스 사용까지 하는 프로젝트 만들어주세요. 초기화는 제 스타일로. Ada 2장을 가정으로 비슷한 스펙을 고려해주세요."

## Requirements

| # | Requirement | Answer |
| --- | --- | --- |
| 1 | Subject | Serving Meta Muse Glimmer 1.5 (30B) with vLLM and driving it with LangChain DeepAgents CLI (`deepagents-code` / `dcode`) inside Google Colab |
| 2 | Hardware baseline | **2x NVIDIA RTX 6000 Ada** (48 GB x 2 = 96 GB total, SM 8.9, PCIe Gen4 without NVLink), paired with comparable Google Colab runtimes (G4 RTX PRO 6000 96 GB, H100/A100 80 GB, and an L4/A100 40 GB GGUF fallback) |
| 3 | Official references | [Meta Muse Glimmer 1.5 30B](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B); [vLLM Muse Glimmer Recipe](https://docs.vllm.ai); [Unsloth Muse Glimmer Guide](https://unsloth.ai/docs/models/muse-glimmer); [LangChain DeepAgents CLI](https://docs.langchain.com) |
| 4 | Cases | `case01_vllm_serving`: hardware profile selection, Docker/native vLLM command builders, `/health` + reasoning/tool-call smoke check; `case02_deepagents_harness`: `~/.deepagents/config.toml` generator and non-interactive `dcode -n` harness runner inside Colab |
| 5 | Providers | `vllm` (primary OpenAI-compatible local/Colab endpoint), with template fallback providers (`openai`, `nim`) retained |
| 6 | Python | 3.12 (aligned across `src/.python-version`, `src/pyproject.toml`, and Colab runtime compatibility) |
| 7 | Languages | English (`README.md`, `docs/*.md`) and Korean (`README-ko.md`, `docs/*-ko.md`) |
| 8 | Verification | Offline unit tests (`pytest` with fakes, `ruff`, `ty`, notebook offline cell check) run in CI; live GPU serving and `dcode` runs executed manually in Google Colab / 2x RTX 6000 Ada |
| 9 | Secrets | `.env` is gitignored; `VLLM_API_KEY` uses a non-secret placeholder locally (`not-needed`), and optional `HF_TOKEN` is never printed or committed |

## What it is not

- Not a production multi-tenant inference cluster or public API proxy on Google Colab (respects Colab ToS and session limits).
- Not a benchmark claiming universal throughput across every motherboard PCIe/NUMA topology without measuring `nvidia-smi topo -m`.
