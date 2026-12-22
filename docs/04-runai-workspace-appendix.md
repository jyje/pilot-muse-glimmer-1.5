# Appendix — NVIDIA Run:ai Workspace Template (vLLM + VS Code Web + Nginx)

[English](04-runai-workspace-appendix.md) / [한국어](04-runai-workspace-appendix-ko.md)

For internal GPU clusters running **NVIDIA Run:ai** with **2x RTX 6000 Ada (96 GB total, PCIe No-NVLink)**,
the [`runai/`](../runai/) directory bundles a custom image, single-port Nginx reverse proxy, Workspace YAML
template, and CLI submission script so engineers can open **VS Code Web (`code-server`)** in the browser and
run **LangChain DeepAgents CLI (`dcode`)** against the local **vLLM** server inside the same pod.

## Architecture (Single External URL Port `:8888`)

```mermaid
flowchart LR
    Browser["Engineer Browser<br/>Run:ai External URL (HTTPS)"] --> Ingress["Run:ai Ingress<br/>(SSO / Host-based Routing)"]
    Ingress -->|:8888| Nginx["Nginx Reverse Proxy<br/>(unprivileged :8888, /tmp/nginx)"]
    Nginx -->|" / (WebSocket Upgrade)"| VSCode["code-server (VS Code Web)<br/>127.0.0.1:8443"]
    Nginx -->|" /v1/ (SSE streaming) & /health"| VLLM["vLLM Server (TP=2, FP8 KV)<br/>127.0.0.1:8000"]
    VSCode --> Term["Integrated Terminal<br/>dcode -n '...' --json"]
    Term -->|"localhost:8000/v1<br/>(~/.deepagents/config.toml)"| VLLM
    VLLM --- GPUs["2x RTX 6000 Ada (96 GB)<br/>/dev/shm 32Gi + HF Cache PVC"]
```

## Included Files (`runai/`)

| File | Purpose |
| --- | --- |
| [`runai/Dockerfile`](../runai/Dockerfile) | Extends `vllm/vllm-openai:muse-glimmer-15` with `code-server`, `nginx`, `uv`, `deepagents-code` (`dcode`), and `tini` |
| [`runai/nginx.conf`](../runai/nginx.conf) | Unprivileged port `8888` reverse proxy: `/` → VS Code Web (WebSockets), `/v1/` → vLLM (SSE streaming), `/health` → vLLM health |
| [`runai/entrypoint.sh`](../runai/entrypoint.sh) | Auto-generates `~/.deepagents/config.toml`, starts `vllm serve` (`/tmp/vllm.log`), launches `code-server`, and runs Nginx in foreground |
| [`runai/workspace-template.yaml`](../runai/workspace-template.yaml) | Run:ai `Workspace` YAML manifest (`gpu.devices: 2`, `largeShmRequest: true`, `/dev/shm` 32Gi `emptyDir`, HF cache & workspace PVCs) |
| [`runai/submit-workspace.sh`](../runai/submit-workspace.sh) | `runai workspace submit` CLI equivalent (`-g 2`, `--large-shm`, `--pvc`, `--external-url container=8888`) |

## Build, Push, and Submit

### 1. Build & Push to Internal Registry

```bash
docker build -f runai/Dockerfile -t registry.internal/ai/vllm-muse-glimmer-vscode:1.5 .
docker push registry.internal/ai/vllm-muse-glimmer-vscode:1.5
```

### 2. Submit via Run:ai UI, YAML, or CLI

- **Run:ai Web UI (Environment + Workspace)**:
  1. Create an **Environment** with image `registry.internal/ai/vllm-muse-glimmer-vscode:1.5`.
  2. Add a **Connection Tool**: Type `VS Code` (or Custom), Connection `External URL (Auto-generate)`, Container Port `8888`.
  3. Create a **Workspace**: Compute `2 GPUs` (RTX 6000 Ada node pool), enable **Large `/dev/shm`**, attach PVCs for `/cache/huggingface` and `/workspace`.
- **Run:ai CLI**:
  ```bash
  PROJECT=my-project \
  IMAGE=registry.internal/ai/vllm-muse-glimmer-vscode:1.5 \
  HF_CACHE_PVC=hf-model-cache-pvc \
  WORKSPACE_PVC=dev-workspace-pvc \
  ./runai/submit-workspace.sh
  ```
- **Inside VS Code Web**:
  Open the integrated terminal (`Ctrl+\``) — `~/.deepagents/config.toml` and `VLLM_API_KEY` are pre-populated:
  ```bash
  tail -f /tmp/vllm.log                               # watch model load (first pull ~60 GB)
  curl -s http://127.0.0.1:8000/health && echo "OK"   # confirm ready
  dcode                                               # interactive DeepAgents coding harness
  dcode -n "Add unit tests for app.py" --json         # non-interactive automated run
  ```

## Recommended Enterprise Use Cases

1. **All-in-One Agentic Dev Pod (1 Engineer · 2× Ada Interactive Workspace)**
   - Best for solo prototyping, prompt/parser debugging, and testing `muse_glimmer` tool-calling loops with zero network hop between `dcode` and `vllm`.
   - Keep `AUTO_START_VLLM=1` so the model warms up automatically while you open VS Code Web.
2. **Shared Team Inference + Lightweight CPU Dev Workspaces (Recommended for Teams)**
   - When 3+ engineers share one 2× RTX 6000 Ada node, do **not** give each developer an all-in-one 2-GPU pod.
   - Instead, deploy `vllm/vllm-openai:muse-glimmer-15` once as a **Run:ai Inference Workload** (2 GPUs, ReadOnlyMany/RWX HF cache PVC), and run **CPU-only** VS Code + `dcode` Workspaces (`AUTO_START_VLLM=0`) pointed at the cluster-internal service URL (`http://<inference-svc>.runai-<project>.svc.cluster.local:8000/v1`).
3. **Preemptible / Over-Quota Batch Agent Evaluations (Run:ai Training / Batch Job)**
   - Run reproducible `dcode -n "<task>" --json` evaluation suites on over-quota/preemptible GPUs with outputs persisted to the `/workspace` PVC.

## Run:ai Operational Recommendations & Pitfalls

- **Host-based vs. Path-based Routing**:
  - **Host-based routing (strongly recommended)**: Run:ai assigns a dedicated subdomain (`https://<workspace>.<cluster>/`). Both `/` (`code-server`) and `/v1/` (`vllm`) work with zero path-rewriting bugs.
  - **Path-based routing (`https://<cluster>/<project>/<workspace>/`)**: Ask your Run:ai admin to enable host-based routing for VS Code, or pass `--abs-proxy-base-path` / configure Nginx `sub_filter` if your cluster only supports path prefixes.
- **Large `/dev/shm` is Mandatory for `TP=2`**:
  - Always set `--large-shm` (or mount `emptyDir: { medium: Memory, sizeLimit: 32Gi }` on `/dev/shm`). Default 64 MB `/dev/shm` causes PyTorch/NCCL `Bus error` crashes on No-NVLink `TP=2`.
- **PCIe No-NVLink Hang Mitigation**:
  - The entrypoint always enables `--disable-custom-all-reduce`. If `nvidia-smi topo -m` inside the pod shows `SYS`/`NODE` or initialization hangs, re-submit with `DISABLE_P2P=1`.
- **Shared Hugging Face Cache PVC (`HF_HOME=/cache/huggingface`)**:
  - BF16 weights + DFlash-2 drafter total ~66 GB. Mounting a shared PVC prevents multi-minute re-downloads on every restart or preemption.
- **Security & Auth**:
  - Use `CODE_SERVER_AUTH=none` **only** when Run:ai External URL enforces corporate SSO/RBAC. Otherwise set `CODE_SERVER_AUTH=password` and inject `PASSWORD` from a Run:ai/Kubernetes Secret.
  - Nginx runs on unprivileged port `8888` with `/tmp/nginx` temp/pid paths so it works under strict non-root Run:ai security policies.
- **Auto-Stop Idle Workspaces**:
  - Configure Run:ai workspace auto-stop/idle timeout so 2× RTX 6000 Ada GPUs are returned to the project pool when an interactive session goes idle.
