# AGENTS.md

Context for AI coding agents (Claude Code, Codex, Antigravity, Copilot). This repo came from
`jyje/template-pilot-ai-python`. Scope and progress live in [`PLAN.md`](PLAN.md); the intent lives
in [`GOAL.md`](GOAL.md). Read `.claude/skills/pilot-workflow/SKILL.md` before starting major changes.

## Purpose

Serve **Meta Muse Glimmer 1.5 (30B)** via vLLM with a hardware baseline of **2x NVIDIA RTX 6000 Ada
(96 GB total, SM 8.9, PCIe Gen4 without NVLink)** and comparable **Google Colab** GPU runtimes
(G4 96 GB, H100/A100 80 GB, L4 fallback), then run **LangChain DeepAgents CLI (`deepagents-code` /
`dcode`)** inside Colab as the coding agent harness against the local OpenAI-compatible server.

## Structure

```
.claude/skills/            skills (real files); .agents is a symlink to .claude
docs/                      EN + KO technical guides with Mermaid diagrams (incl. Run:ai appendix)
runai/                     NVIDIA Run:ai Dockerfile (vLLM + code-server + Nginx + dcode), nginx.conf, YAML & CLI templates
scripts/                   host scripts for 2x RTX 6000 Ada (PCIe topo check, Docker/native vLLM)
src/                       uv app, Python 3.12
  pilot_kit/               env, llm factory (vllm/openai/nim), retry, vllm_profiles, vllm_gateway, deepagents_config
  case01_vllm_serving/     profile CLI, FakeLLM-verifiable LangGraph, live vLLM /health + smoke runner
  case02_deepagents_harness/ ~/.deepagents/config.toml generator and non-interactive `dcode -n` runner
  notebooks/               Colab end-to-end notebook + offline retry verification notebook
  tests/                   offline pytest suite
  doctor.py                environment, vLLM endpoint, and DeepAgents CLI diagnostics
  langgraph.json           graphs for `langgraph dev`
```

## Commands (run in `src/`)

```bash
uv sync --python 3.12
uv run python doctor.py
uv run python -m case01_vllm_serving.main --list-profiles
uv run python -m case01_vllm_serving.main --profile ada-2x-tp2 --mode docker --dflash
uv run python -m case02_deepagents_harness.main --print-config
uv run pytest
uv run ruff check --fix . && uv run ruff format . && uv run ty check .
```

## Environment (`.env` at repo root, template in `.env.sample`)

| Variable | Required | Notes |
| --- | --- | --- |
| `LLM_PROVIDER` | no | `vllm` (default when `VLLM_BASE_URL` is set), `openai`, or `nim` |
| `VLLM_BASE_URL` | vllm | OpenAI-compatible vLLM base URL, e.g. `http://127.0.0.1:8000/v1` |
| `VLLM_MODEL` | no | default `meta-models/Muse-Glimmer-1.5-30B` |
| `VLLM_API_KEY` | vllm | non-empty placeholder for local vLLM & `dcode` (`not-needed`) |
| `SERVING_PROFILE` | no | `ada-2x-tp2`, `ada-2x-pp2`, `colab-g4-nvfp4`, `colab-h100-80gb`, `colab-a100-80gb`, `colab-l4-gguf` |
| `HF_TOKEN` | no | optional Hugging Face token; never print or commit |

## Conventions

- Code and tests must pass `ruff check`, `ruff format --check`, `ty check`, and `pytest`.
- Reach vLLM only through `VLLMGateway` (`Protocol`) so tests inject offline fakes.
- `pilot_kit.retry` is the sole retry owner: keep vendor SDK retries at `max_retries=0`.
- Keep starter/unexecuted GPU notebooks as `metadata.pilot.kind: "example"` with at least one
  `offline`-tagged cell so CI verifies them without a GPU.
- Never commit or push without explicit user approval, and follow `.claude/skills/git-commit-helper/SKILL.md`.
