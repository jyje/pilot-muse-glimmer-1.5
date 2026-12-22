# Custom NVIDIA Run:ai Workspace image:
# vLLM (Meta Muse Glimmer 1.5) + VS Code Web (code-server) + Nginx reverse proxy + LangChain DeepAgents CLI (dcode)
#
# Build example (push to your internal registry):
#   docker build -f runai/Dockerfile -t registry.internal/ai/vllm-muse-glimmer-vscode:1.5 .
#   docker push registry.internal/ai/vllm-muse-glimmer-vscode:1.5

ARG VLLM_IMAGE=vllm/vllm-openai:muse-glimmer-15
FROM ${VLLM_IMAGE}

ARG CODE_SERVER_VERSION=4.99.4
ENV DEBIAN_FRONTEND=noninteractive \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/cache/huggingface \
    WORKSPACE_DIR=/workspace \
    VLLM_BASE_URL=http://127.0.0.1:8000/v1 \
    VLLM_API_KEY=not-needed

USER root

# Install Nginx, basic dev utilities, and code-server (VS Code Web)
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    curl \
    git \
    jq \
    nginx \
    procps \
    ripgrep \
    tini \
    && rm -rf /var/lib/apt/lists/* \
    && curl -fsSL https://code-server.dev/install.sh | sh -s -- --version="${CODE_SERVER_VERSION}"

# Install uv and LangChain DeepAgents CLI (dcode) alongside vLLM
RUN curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR=/usr/local/bin sh \
    && uv pip install --system --no-cache deepagents-code langchain-openai openai httpx

# Prepare directories writable even under non-root Run:ai security contexts
RUN mkdir -p /workspace /cache/huggingface /tmp/nginx /etc/nginx/runai /opt/runai \
    && chmod -R 0777 /workspace /cache/huggingface /tmp/nginx

COPY runai/nginx.conf /etc/nginx/runai/nginx.conf
COPY runai/entrypoint.sh /opt/runai/entrypoint.sh
RUN chmod +x /opt/runai/entrypoint.sh

WORKDIR /workspace

# Single HTTP port exposed to Run:ai External URL:
#   /       -> code-server (VS Code Web, 127.0.0.1:8443)
#   /v1/    -> vLLM OpenAI-compatible API (127.0.0.1:8000/v1/)
#   /health -> vLLM health probe (127.0.0.1:8000/health)
EXPOSE 8888

ENTRYPOINT ["/usr/bin/tini", "--", "/opt/runai/entrypoint.sh"]
