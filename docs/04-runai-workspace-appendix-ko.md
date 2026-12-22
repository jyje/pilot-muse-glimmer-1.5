# 부록 — NVIDIA Run:ai Workspace 템플릿 (vLLM + VS Code Web + Nginx)

[English](04-runai-workspace-appendix.md) / [한국어](04-runai-workspace-appendix-ko.md)

사내 **NVIDIA Run:ai** 클러스터의 **RTX 6000 Ada 2장 (총 96 GB, PCIe No-NVLink)** 환경에서 바로 쓸 수 있도록
[`runai/`](../runai/) 디렉터리에 커스텀 이미지(`Dockerfile`), 단일 포트 Nginx 리버스 프록시(`nginx.conf`),
Run:ai Workspace YAML 템플릿, CLI 제출 스크립트를 함께 제공합니다.

브라우저에서 Run:ai External URL 하나로 **VS Code Web(`code-server`)**을 열고, 내장 터미널에서
**LangChain DeepAgents CLI(`dcode`)**를 같은 파드 안의 **vLLM**(`127.0.0.1:8000/v1`)에 바로 연결해 사용할 수 있습니다.

## 아키텍처 (단일 External URL 포트 `:8888`)

```mermaid
flowchart LR
    Browser["개발자 브라우저<br/>Run:ai External URL (HTTPS)"] --> Ingress["Run:ai Ingress<br/>(SSO / Host-based 라우팅)"]
    Ingress -->|:8888| Nginx["Nginx 리버스 프록시<br/>(비특권 포트 :8888, /tmp/nginx)"]
    Nginx -->|" / (WebSocket Upgrade)"| VSCode["code-server (VS Code Web)<br/>127.0.0.1:8443"]
    Nginx -->|" /v1/ (SSE 스트리밍) & /health"| VLLM["vLLM 서버 (TP=2, FP8 KV)<br/>127.0.0.1:8000"]
    VSCode --> Term["VS Code 내장 터미널<br/>dcode -n '...' --json"]
    Term -->|"localhost:8000/v1<br/>(~/.deepagents/config.toml)"| VLLM
    VLLM --- GPUs["RTX 6000 Ada 2장 (96 GB)<br/>/dev/shm 32Gi + HF 캐시 PVC"]
```

## 포함된 파일 (`runai/`)

| 파일 | 역할 |
| --- | --- |
| [`runai/Dockerfile`](../runai/Dockerfile) | `vllm/vllm-openai:muse-glimmer-15` 기반으로 `code-server`, `nginx`, `uv`, `deepagents-code`(`dcode`), `tini` 설치 |
| [`runai/nginx.conf`](../runai/nginx.conf) | 비특권 포트 `8888` 리버스 프록시: `/` → VS Code Web(WebSocket), `/v1/` → vLLM(SSE 스트리밍), `/health` → 헬스체크 |
| [`runai/entrypoint.sh`](../runai/entrypoint.sh) | `~/.deepagents/config.toml` 자동 생성, `vllm serve` 백그라운드 기동(`/tmp/vllm.log`), `code-server` 기동, Nginx 포그라운드 실행 |
| [`runai/workspace-template.yaml`](../runai/workspace-template.yaml) | Run:ai `Workspace` YAML 템플릿 (`gpu.devices: 2`, `largeShmRequest: true`, `/dev/shm` 32Gi `emptyDir`, HF 캐시·워크스페이스 PVC) |
| [`runai/submit-workspace.sh`](../runai/submit-workspace.sh) | `runai workspace submit` CLI 실행 스크립트 (`-g 2`, `--large-shm`, `--pvc`, `--external-url container=8888`) |

## 빌드 · 푸시 · 워크스페이스 실행

### 1. 사내 레지스트리용 이미지 빌드 및 푸시

```bash
docker build -f runai/Dockerfile -t registry.internal/ai/vllm-muse-glimmer-vscode:1.5 .
docker push registry.internal/ai/vllm-muse-glimmer-vscode:1.5
```

### 2. Run:ai UI / YAML / CLI로 제출

- **Run:ai 웹 UI 기준**:
  1. **Environments**에서 이미지를 `registry.internal/ai/vllm-muse-glimmer-vscode:1.5`로 등록합니다.
  2. **Connection Tool** 추가: 타입 `VS Code`(또는 Custom), 연결 방식 **External URL (Auto-generate)**, 컨테이너 포트 **`8888`**.
  3. **Workspaces** 생성: GPU **2장**(RTX 6000 Ada 노드풀), **Large `/dev/shm`** 활성화, `/cache/huggingface`와 `/workspace` PVC 마운트.
- **Run:ai CLI 기준**:
  ```bash
  PROJECT=my-project \
  IMAGE=registry.internal/ai/vllm-muse-glimmer-vscode:1.5 \
  HF_CACHE_PVC=hf-model-cache-pvc \
  WORKSPACE_PVC=dev-workspace-pvc \
  ./runai/submit-workspace.sh
  ```
- **VS Code Web 접속 후 바로 실행**:
  내장 터미널(`Ctrl+\``)을 열면 `~/.deepagents/config.toml`과 `VLLM_API_KEY`가 이미 세팅되어 있습니다:
  ```bash
  tail -f /tmp/vllm.log                               # 모델 로딩 진행 확인 (초기 ~60 GB)
  curl -s http://127.0.0.1:8000/health && echo "OK"   # 준비 완료 확인
  dcode                                               # 대화형 DeepAgents 코딩 하네스 실행
  dcode -n "Add unit tests for app.py" --json         # 비대화형 자동화 태스크 실행
  ```

## 사내 권장 유즈케이스 3가지

1. **올인원 에이전트 개발 파드 (1인 · 2× Ada Interactive Workspace)**
   - 프롬프트/파서(`muse_glimmer`) 튜닝, 코딩 하네스 프로토타이핑에 최적입니다. `dcode`와 `vllm`이 루프백(`127.0.0.1:8000`)으로 통신해 지연시간과 외부 노출 위험이 없습니다.
2. **공용 추론 서비스 + 경량 CPU 개발 워크스페이스 분리 (팀 단위 강력 권장)**
   - 3명 이상이 2× RTX 6000 Ada 노드를 함께 쓸 때는 개인별로 2-GPU 올인원 파드를 띄우지 않는 것이 좋습니다.
   - 대신 `vllm/vllm-openai:muse-glimmer-15`를 **Run:ai Inference Workload**(2 GPU + 공유 HF 캐시 PVC)로 1개만 띄우고, 각 개발자는 **CPU 전용** VS Code + `dcode` Workspace(`AUTO_START_VLLM=0`)에서 클러스터 내부 서비스 주소(`http://<inference-svc>.runai-<project>.svc.cluster.local:8000/v1`)로 붙는 구조가 GPU 활용률이 가장 높습니다.
3. **선점형(Over-Quota / Preemptible) 배치 에이전트 평가 (Run:ai Training / Batch)**
   - 야간 유휴 GPU로 `dcode -n "<태스크>" --json` 평가 스위트를 배치 실행하고 결과 JSON을 `/workspace` PVC에 저장하는 용도입니다.

## Run:ai 운영 권장사항 및 주의점

- **Host-based vs. Path-based 라우팅**:
  - **Host-based 라우팅(서브도메인, 강력 권장)**: `https://<workspace>.<cluster>/` 형태라면 `/` (`code-server`)와 `/v1/` (`vllm`)가 경로 재작성 없이 그대로 동작합니다.
  - **Path-based 라우팅(`https://<cluster>/<project>/<workspace>/`)**: `code-server` 정적 에셋 404를 피하려면 클러스터 관리자에게 Host-based 라우팅 활성화를 요청하는 것이 가장 깔끔합니다.
- **`TP=2` 필수 옵션 — Large `/dev/shm`**:
  - 반드시 `--large-shm` 또는 `/dev/shm` 32Gi `emptyDir (Memory)`를 마운트하세요. 기본 64 MB `/dev/shm`에서는 No-NVLink `TP=2` 로딩 시 PyTorch/NCCL `Bus error`가 발생합니다.
- **PCIe No-NVLink 행(hang) 대응**:
  - `entrypoint.sh`가 `--disable-custom-all-reduce`를 기본 적용합니다. 파드 내부에서 `nvidia-smi topo -m`이 `SYS`/`NODE`로 나오거나 초기화가 멈추면 `DISABLE_P2P=1` 환경변수만 켜고 재실행하면 됩니다.
- **공유 HF 캐시 PVC (`HF_HOME=/cache/huggingface`)**:
  - BF16 본체(~60 GB) + DFlash-2 드래프터(~5.6 GB)를 매번 다시 받지 않도록 프로젝트 공용 PVC 마운트를 강력 권장합니다.
- **보안 및 Non-Root 정책**:
  - `CODE_SERVER_AUTH=none`은 Run:ai External URL에 사내 SSO/RBAC 인증이 걸려 있을 때만 사용하고, 아니면 `CODE_SERVER_AUTH=password` + Run:ai Secret(`PASSWORD`)을 주입하세요.
  - Nginx가 비특권 포트(`8888`)와 `/tmp/nginx` 경로만 사용하므로 Non-Root 보안 정책이 걸린 Run:ai 클러스터에서도 그대로 기동됩니다.
- **유휴 자동 종료(Auto-stop)**:
  - Interactive Workspace에 유휴 자동 종료 정책을 걸어두어 야간에 RTX 6000 Ada 2장이 놀지 않도록 관리하세요.
