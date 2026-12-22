"""Offline unit tests for LangChain DeepAgents CLI (dcode) config and harness runner."""

import tomllib
from types import SimpleNamespace

import pytest

from case02_deepagents_harness import main as harness_main
from pilot_kit.deepagents_config import (
    DeepAgentsConfig,
    build_dcode_command,
    parse_dcode_json_output,
    render_config_toml,
    write_config_toml,
)


def test_render_and_write_config_toml_produces_valid_toml(tmp_path):
    cfg = DeepAgentsConfig(
        model_id="meta-models/Muse-Glimmer-1.5-30B",
        base_url="http://127.0.0.1:8000/v1/",
        temperature=0.0,
        max_tokens=4096,
    )
    raw = render_config_toml(cfg)
    parsed = tomllib.loads(raw)
    assert parsed["models"]["default"] == "vllm:meta-models/Muse-Glimmer-1.5-30B"
    provider = parsed["models"]["providers"]["vllm"]
    assert provider["class_path"] == "langchain_openai.chat_models:ChatOpenAI"
    assert provider["base_url"] == "http://127.0.0.1:8000/v1"
    assert provider["api_key_env"] == "VLLM_API_KEY"
    assert provider["models"] == ["meta-models/Muse-Glimmer-1.5-30B"]
    assert provider["params"] == {"temperature": 0.0, "max_tokens": 4096}

    target = write_config_toml(cfg, path=tmp_path / ".deepagents" / "config.toml")
    assert target.is_file()
    assert tomllib.loads(target.read_text(encoding="utf-8")) == parsed


def test_build_dcode_command_and_json_parser():
    cmd = build_dcode_command("Inspect repo", json_output=True, trust_project_mcp=True)
    assert cmd == ["dcode", "-n", "Inspect repo", "--json", "--trust-project-mcp"]

    with pytest.raises(ValueError, match="Prompt must not be empty"):
        build_dcode_command("   ")

    assert parse_dcode_json_output('{"status": "ok", "output": "done"}') == {
        "status": "ok",
        "output": "done",
    }
    mixed = 'INFO starting\n{"status": "ok"}\n'
    assert parse_dcode_json_output(mixed) == {"status": "ok"}

    with pytest.raises(ValueError, match="Empty stdout"):
        parse_dcode_json_output("  \n")


def test_case02_cli_writes_config_and_runs_dcode_with_mocked_subprocess(
    tmp_path, monkeypatch, capsys
):
    cfg_path = tmp_path / "config.toml"
    monkeypatch.setattr(harness_main, "find_dcode_binary", lambda: "/usr/local/bin/dcode")

    recorded: dict = {}

    def fake_run(cmd, *, cwd, env, capture_output, text, check):
        recorded["cmd"] = cmd
        recorded["cwd"] = cwd
        recorded["has_key"] = bool(env.get("VLLM_API_KEY"))
        return SimpleNamespace(returncode=0, stdout='{"result": "ok"}\n', stderr="")

    monkeypatch.setattr(harness_main.subprocess, "run", fake_run)

    rc = harness_main.main(
        [
            "--config-path",
            str(cfg_path),
            "--write-config",
            "--run",
            "--prompt",
            "Create hello.py",
            "--workdir",
            str(tmp_path),
        ]
    )
    assert rc == 0
    assert cfg_path.is_file()
    assert recorded["cmd"] == ["/usr/local/bin/dcode", "-n", "Create hello.py", "--json"]
    assert recorded["cwd"] == str(tmp_path)
    assert recorded["has_key"] is True
    out = capsys.readouterr().out
    assert "[PASS] Wrote DeepAgents config" in out
    assert "[PASS] dcode JSON keys: result" in out
