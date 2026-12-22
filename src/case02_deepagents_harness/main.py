"""Configure and invoke LangChain DeepAgents CLI (`dcode`) against a vLLM endpoint.

Usage:
    uv run python -m case02_deepagents_harness.main --print-config
    uv run python -m case02_deepagents_harness.main --write-config
    uv run python -m case02_deepagents_harness.main --write-config --run --prompt "Create hello.py"
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

from pilot_kit.deepagents_config import (
    DEFAULT_CONFIG_PATH,
    DeepAgentsConfig,
    build_dcode_command,
    find_dcode_binary,
    parse_dcode_json_output,
    render_config_toml,
    write_config_toml,
)
from pilot_kit.env import load_env
from pilot_kit.vllm_gateway import vllm_api_key, vllm_base_url, vllm_model_name

DEFAULT_HARNESS_PROMPT = (
    "Create a Python module `fizzbuzz.py` with a function `fizzbuzz(n: int) -> list[str]` "
    "and verify it by running a quick Python assertion."
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Configure and run LangChain DeepAgents CLI (dcode) on Muse Glimmer 1.5"
    )
    parser.add_argument("--base-url", default=None, help="vLLM OpenAI-compatible base URL")
    parser.add_argument("--model", default=None, help="served model id")
    parser.add_argument("--temperature", type=float, default=0.0)
    parser.add_argument("--max-tokens", type=int, default=None)
    parser.add_argument(
        "--config-path",
        type=Path,
        default=DEFAULT_CONFIG_PATH,
        help="target path for DeepAgents config.toml",
    )
    parser.add_argument("--print-config", action="store_true", help="print generated config.toml")
    parser.add_argument("--write-config", action="store_true", help="write config.toml to disk")
    parser.add_argument("--run", action="store_true", help="run dcode non-interactively")
    parser.add_argument("--prompt", default=DEFAULT_HARNESS_PROMPT)
    parser.add_argument("--workdir", type=Path, default=None, help="working directory for dcode")
    parser.add_argument("--no-json", action="store_true", help="omit --json flag from dcode")
    parser.add_argument("--trust-project-mcp", action="store_true")
    return parser


def run_dcode_harness(
    prompt: str,
    *,
    workdir: Path | None = None,
    json_output: bool = True,
    trust_project_mcp: bool = False,
    api_key: str | None = None,
) -> int:
    binary = find_dcode_binary()
    if not binary:
        print(
            "[FAIL] `dcode` binary not found. Install it with: pip install deepagents-code",
            file=sys.stderr,
        )
        return 1

    cmd = build_dcode_command(
        prompt,
        binary=binary,
        json_output=json_output,
        trust_project_mcp=trust_project_mcp,
    )
    env = os.environ.copy()
    env.setdefault("VLLM_API_KEY", api_key or vllm_api_key())

    print(f"[RUN] {' '.join(cmd)}")
    completed = subprocess.run(
        cmd,
        cwd=str(workdir) if workdir else None,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode != 0:
        print(f"[FAIL] dcode exited with {completed.returncode}", file=sys.stderr)
        if completed.stderr:
            print(completed.stderr, file=sys.stderr)
        return completed.returncode

    if json_output:
        try:
            payload = parse_dcode_json_output(completed.stdout)
            print(f"[PASS] dcode JSON keys: {', '.join(sorted(payload))}")
        except (ValueError, TypeError) as exc:
            print(f"[WARN] Could not parse JSON envelope ({exc}); raw stdout follows:")
            print(completed.stdout)
    else:
        print(completed.stdout)
    return 0


def main(argv: list[str] | None = None) -> int:
    load_env()
    args = build_parser().parse_args(argv)

    config = DeepAgentsConfig(
        model_id=args.model or vllm_model_name(),
        base_url=args.base_url or vllm_base_url(),
        temperature=args.temperature,
        max_tokens=args.max_tokens,
    )

    if args.print_config or (not args.write_config and not args.run):
        print(render_config_toml(config), end="")

    if args.write_config:
        written = write_config_toml(config, path=args.config_path)
        print(f"[PASS] Wrote DeepAgents config to {written}")

    if args.run:
        return run_dcode_harness(
            args.prompt,
            workdir=args.workdir,
            json_output=not args.no_json,
            trust_project_mcp=args.trust_project_mcp,
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
