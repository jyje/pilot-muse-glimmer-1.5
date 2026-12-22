# 03. LangChain DeepAgents CLI (`dcode`) Harness inside Google Colab

[English](03-deepagents-colab-harness.md) / [한국어](03-deepagents-colab-harness-ko.md)

## Architecture inside a Single Colab Runtime

```mermaid
sequenceDiagram
    participant NB as Colab Notebook Cell
    participant VLLM as vLLM Server (localhost:8000)
    participant DCODE as DeepAgents CLI (dcode -n)
    participant FS as /content/deepagents-sandbox

    NB->>VLLM: nohup vllm serve ... &
    NB->>VLLM: Poll GET /health -> 200 OK
    NB->>DCODE: Write ~/.deepagents/config.toml & export VLLM_API_KEY
    NB->>DCODE: dcode -n "<task>" --json
    DCODE->>VLLM: POST /v1/chat/completions (tools + muse_glimmer reasoning)
    VLLM-->>DCODE: tool_calls + reasoning_content
    DCODE->>FS: Create files & execute verification commands
    DCODE-->>NB: Structured JSON envelope on stdout
```

## Configuration (`~/.deepagents/config.toml`)

`deepagents-code` (successor to `deepagents-cli`, providing the `dcode` binary) connects directly to any OpenAI-compatible vLLM endpoint through `langchain_openai.chat_models:ChatOpenAI`:

```toml
[models]
default = "vllm:meta-models/Muse-Glimmer-1.5-30B"

[models.providers.vllm]
class_path = "langchain_openai.chat_models:ChatOpenAI"
base_url = "http://127.0.0.1:8000/v1"
api_key_env = "VLLM_API_KEY"
models = ["meta-models/Muse-Glimmer-1.5-30B"]

[models.providers.vllm.params]
temperature = 0.0
```

Generate and run via this repo's CLI:

```bash
export VLLM_API_KEY="not-needed"
cd src
uv run python -m case02_deepagents_harness.main \
  --write-config \
  --run \
  --workdir /content/deepagents-sandbox \
  --prompt "Create fizzbuzz.py and run a self-test."
```

## Google Colab Operational Caveats

- **Localhost only**: Running both `vllm serve` and `dcode` inside the same Colab VM keeps all traffic on `127.0.0.1:8000`, avoiding public tunnel exposure and Colab ToS issues around persistent external API hosting.
- **Compute Unit burn**: Colab deducts Compute Units continuously while a GPU runtime stays connected. Always terminate the background `vllm` process and disconnect the runtime when done.
- **Ephemeral disk**: Weights and pip packages reset on runtime recycle. Mount Google Drive for `HF_HOME` only if you have 70 GB+ quota; otherwise fast Colab datacenter downloads are usually quicker than Drive I/O.
