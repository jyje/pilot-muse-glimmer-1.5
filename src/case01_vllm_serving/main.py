"""CLI for generating Muse Glimmer 1.5 vLLM commands and verifying a live server.

Usage:
    uv run python -m case01_vllm_serving.main --list-profiles
    uv run python -m case01_vllm_serving.main --profile ada-2x-tp2 --mode docker --dflash
    uv run python -m case01_vllm_serving.main --profile colab-g4-nvfp4 --mode native --dflash
    uv run python -m case01_vllm_serving.main --smoke
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys

from pilot_kit.env import load_env
from pilot_kit.retry import with_retries
from pilot_kit.vllm_gateway import HttpVLLMGateway, VLLMGateway, vllm_base_url, vllm_model_name
from pilot_kit.vllm_profiles import (
    PROFILES,
    build_docker_command,
    build_env_vars,
    build_serve_command,
    format_shell_command,
    get_profile,
)

SMOKE_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "read_gpu_status",
            "description": "Return current GPU memory usage in GB.",
            "parameters": {
                "type": "object",
                "properties": {"gpu_index": {"type": "integer"}},
                "required": ["gpu_index"],
            },
        },
    }
]


def print_profiles() -> None:
    print("Available serving profiles:\n")
    for profile in PROFILES.values():
        print(f"- {profile.name} ({profile.engine})")
        print(f"  Hardware : {profile.hardware_label}")
        print(f"  Model    : {profile.model_id}")
        print(
            f"  Parallel : TP={profile.tensor_parallel_size}, "
            f"PP={profile.pipeline_parallel_size}, KV={profile.kv_cache_dtype or 'auto'}, "
            f"max_len={profile.max_model_len}"
        )
        print(f"  Notes    : {profile.notes}\n")


async def run_smoke(
    gateway: VLLMGateway,
    *,
    prompt: str,
    model: str | None = None,
    test_tools: bool = False,
) -> int:
    healthy = await gateway.ahealth()
    if not healthy:
        print("[FAIL] vLLM /health is unreachable.")
        return 1

    models = await gateway.alist_models()
    print(f"[PASS] /health ok | served models: {', '.join(models) or '(none)'}")

    response = await with_retries(
        lambda: gateway.aask(
            prompt,
            model=model,
            tools=SMOKE_TOOLS if test_tools else None,
            temperature=0.0,
            max_tokens=512,
        )
    )
    print(f"[PASS] completion model={response.model!r} finish_reason={response.finish_reason!r}")
    if response.reasoning_content:
        print(f"[Reasoning] {response.reasoning_content[:300]}")
    if response.tool_calls:
        print(f"[Tool calls] {response.tool_calls}")
    if response.content:
        print(f"[Content] {response.content[:400]}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Muse Glimmer 1.5 vLLM serving recipes & smoke test"
    )
    parser.add_argument("--list-profiles", action="store_true", help="list all hardware profiles")
    parser.add_argument(
        "--profile",
        default=None,
        help="profile name (default: SERVING_PROFILE env or ada-2x-tp2)",
    )
    parser.add_argument("--mode", choices=("native", "docker"), default="native")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--disable-p2p", action="store_true", help="set NCCL_P2P_DISABLE=1")
    parser.add_argument("--dflash", action="store_true", help="enable DFlash-2 speculative drafter")
    parser.add_argument("--text-only", action="store_true", help="disable image/video mm slots")
    parser.add_argument("--parser", default="muse_glimmer", help="reasoning/tool parser name")
    parser.add_argument("--max-model-len", type=int, default=None)
    parser.add_argument("--smoke", action="store_true", help="run live /health + completion test")
    parser.add_argument("--smoke-tools", action="store_true", help="include a tool schema in smoke")
    parser.add_argument(
        "--prompt",
        default="Write a Python function for binary search and state its time complexity.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    load_env()
    args = build_parser().parse_args(argv)

    if args.list_profiles:
        print_profiles()
        return 0

    if args.smoke:
        gateway = HttpVLLMGateway(base_url=vllm_base_url(), default_model=vllm_model_name())
        return asyncio.run(run_smoke(gateway, prompt=args.prompt, test_tools=args.smoke_tools))

    profile_name = args.profile or os.getenv("SERVING_PROFILE") or "ada-2x-tp2"
    profile = get_profile(profile_name)
    print(f"# Profile: {profile.name} — {profile.hardware_label}")
    print(f"# Notes: {profile.notes}\n")

    if args.mode == "docker":
        cmd = build_docker_command(
            profile,
            port=args.port,
            disable_p2p=args.disable_p2p,
            enable_dflash=args.dflash,
            text_only=args.text_only,
            parser_name=args.parser,
            max_model_len=args.max_model_len,
        )
        print(format_shell_command(cmd))
    else:
        env = build_env_vars(profile, disable_p2p=args.disable_p2p)
        cmd = build_serve_command(
            profile,
            host=args.host,
            port=args.port,
            enable_dflash=args.dflash,
            text_only=args.text_only,
            parser_name=args.parser,
            max_model_len=args.max_model_len,
        )
        print(format_shell_command(cmd, env))
    return 0


if __name__ == "__main__":
    sys.exit(main())
