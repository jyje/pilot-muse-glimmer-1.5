"""Offline validation tests for the NVIDIA Run:ai Workspace appendix assets."""

from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
RUNAI_DIR = REPO_ROOT / "runai"


def test_runai_workspace_template_yaml_is_valid_for_dual_ada():
    manifest = yaml.safe_load((RUNAI_DIR / "workspace-template.yaml").read_text(encoding="utf-8"))
    assert manifest["kind"] == "Workspace"
    assert manifest["spec"]["compute"]["gpu"]["devices"] == 2
    assert manifest["spec"]["compute"]["largeShmRequest"] is True

    exposed = manifest["spec"]["exposedUrls"]
    assert any(entry["container"] == 8888 for entry in exposed)

    pod_spec = manifest["spec"]["template"]["spec"]
    container = pod_spec["containers"][0]
    env = {item["name"]: item["value"] for item in container["env"]}
    assert env["VLLM_MODEL"] == "meta-models/Muse-Glimmer-1.5-30B"
    assert env["VLLM_TP"] == "2"
    assert env["VLLM_KV_CACHE_DTYPE"] == "fp8"
    assert env["HF_HOME"] == "/cache/huggingface"

    volumes = {v["name"]: v for v in pod_spec["volumes"]}
    assert volumes["dshm"]["emptyDir"]["medium"] == "Memory"


def test_runai_nginx_config_supports_websockets_sse_and_unprivileged_port():
    nginx_conf = (RUNAI_DIR / "nginx.conf").read_text(encoding="utf-8")
    assert "listen 8888;" in nginx_conf
    assert "pid /tmp/nginx/nginx.pid;" in nginx_conf
    assert "proxy_set_header Upgrade $http_upgrade;" in nginx_conf
    assert "proxy_set_header Connection $connection_upgrade;" in nginx_conf
    assert "location /v1/" in nginx_conf
    assert "proxy_buffering off;" in nginx_conf
    assert "location = /health" in nginx_conf


def test_runai_dockerfile_and_entrypoint_wire_vllm_vscode_nginx_and_dcode():
    dockerfile = (RUNAI_DIR / "Dockerfile").read_text(encoding="utf-8")
    assert "vllm/vllm-openai:muse-glimmer-15" in dockerfile
    assert "code-server.dev/install.sh" in dockerfile
    assert "deepagents-code" in dockerfile
    assert "EXPOSE 8888" in dockerfile

    entrypoint = (RUNAI_DIR / "entrypoint.sh").read_text(encoding="utf-8")
    assert "--disable-custom-all-reduce" in entrypoint
    assert "config.toml" in entrypoint
    assert "code-server" in entrypoint
    assert "nginx -c /etc/nginx/runai/nginx.conf" in entrypoint
