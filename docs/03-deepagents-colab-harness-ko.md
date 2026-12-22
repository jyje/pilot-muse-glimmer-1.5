# 03. Google Colab 내부 LangChain DeepAgents CLI (`dcode`) 하네스 가이드

[English](03-deepagents-colab-harness.md) / [한국어](03-deepagents-colab-harness-ko.md)

## 단일 Colab 런타임 내부 동작 흐름

```mermaid
sequenceDiagram
    participant NB as Colab 노트북 셀
    participant VLLM as vLLM 서버 (localhost:8000)
    participant DCODE as DeepAgents CLI (dcode -n)
    participant FS as /content/deepagents-sandbox

    NB->>VLLM: nohup vllm serve ... &
    NB->>VLLM: GET /health -> 200 OK 대기
    NB->>DCODE: ~/.deepagents/config.toml 생성 및 VLLM_API_KEY 설정
    NB->>DCODE: dcode -n "<태스크>" --json
    DCODE->>VLLM: POST /v1/chat/completions (tools + muse_glimmer reasoning)
    VLLM-->>DCODE: tool_calls + reasoning_content
    DCODE->>FS: 코드 생성 및 검증 명령 실행
    DCODE-->>NB: stdout으로 구조화 JSON 결과 반환
```

## 설정 파일 (`~/.deepagents/config.toml`)

`deepagents-code`(구 `deepagents-cli` 후속, `dcode` 커맨드 제공)는 `langchain_openai.chat_models:ChatOpenAI`를 통해 별도 프록시 없이 로컬 vLLM 엔드포인트에 바로 연결됩니다.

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

레포 CLI로 자동 생성 및 실행:

```bash
export VLLM_API_KEY="not-needed"
cd src
uv run python -m case02_deepagents_harness.main \
  --write-config \
  --run \
  --workdir /content/deepagents-sandbox \
  --prompt "Create fizzbuzz.py and run a self-test."
```

## Google Colab 운영 주의사항

- **로컬 루프백 전용**: 같은 Colab VM 안에서 `vllm serve`와 `dcode`를 함께 돌리면 모든 트래픽이 `127.0.0.1:8000` 내부에서만 처리되어 외부 터널링 보안 위험과 Colab 상시 호스팅 약관(ToS) 이슈를 피할 수 있습니다.
- **컴퓨팅 단위(CU) 관리**: GPU 런타임이 연결된 동안 시간당 유닛이 계속 차감됩니다. 테스트 종료 후 백그라운드 `vllm` 프로세스를 종료하고 **런타임 연결 해제 및 삭제**를 수행하세요.
- **휘발성 디스크**: 런타임이 종료되면 설치한 패키지와 모델 가중치가 초기화됩니다. Drive 마운트보다 Colab 데이터센터 고속 다운로드로 다시 받는 편이 보통 빠릅니다.
