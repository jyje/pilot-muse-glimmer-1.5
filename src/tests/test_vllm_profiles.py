"""Offline unit tests for Muse Glimmer 1.5 hardware serving profiles and command builders."""

import json

import pytest

from pilot_kit.vllm_profiles import (
    DEFAULT_BF16_DRAFTER,
    DEFAULT_BF16_MODEL,
    DEFAULT_NVFP4_DRAFTER,
    DEFAULT_NVFP4_MODEL,
    PROFILES,
    build_docker_command,
    build_env_vars,
    build_serve_command,
    format_shell_command,
    get_profile,
    select_profile,
)


def test_get_profile_returns_known_profiles_and_rejects_unknown():
    assert get_profile("ada-2x-tp2").tensor_parallel_size == 2
    assert get_profile("ADA-2X-PP2").pipeline_parallel_size == 2
    assert get_profile("colab-g4-nvfp4").model_id == DEFAULT_NVFP4_MODEL
    with pytest.raises(ValueError, match="Unknown serving profile"):
        get_profile("nonexistent")


@pytest.mark.parametrize(
    ("gpu_name", "count", "vram_gb", "expected"),
    [
        ("NVIDIA RTX 6000 Ada Generation", 2, 48.0, "ada-2x-tp2"),
        ("NVIDIA RTX PRO 6000 Blackwell", 1, 96.0, "colab-g4-nvfp4"),
        ("NVIDIA H100 80GB HBM3", 1, 80.0, "colab-h100-80gb"),
        ("NVIDIA A100-SXM4-80GB", 1, 80.0, "colab-a100-80gb"),
        ("NVIDIA A100-SXM4-40GB", 1, 40.0, "colab-l4-gguf"),
        ("NVIDIA L4", 1, 24.0, "colab-l4-gguf"),
        ("Tesla T4", 1, 16.0, "colab-l4-gguf"),
    ],
)
def test_select_profile_matches_hardware(gpu_name, count, vram_gb, expected):
    assert select_profile(gpu_name, count, vram_gb).name == expected


def test_ada_2x_tp2_native_command_includes_pcie_and_fp8_kv_flags():
    profile = PROFILES["ada-2x-tp2"]
    cmd = build_serve_command(profile, enable_dflash=True, text_only=True)
    assert cmd[:3] == ["vllm", "serve", DEFAULT_BF16_MODEL]
    assert "--tensor-parallel-size" in cmd
    assert cmd[cmd.index("--tensor-parallel-size") + 1] == "2"
    assert "--disable-custom-all-reduce" in cmd
    assert cmd[cmd.index("--kv-cache-dtype") + 1] == "fp8"
    assert cmd[cmd.index("--tool-call-parser") + 1] == "muse_glimmer"
    assert cmd[cmd.index("--reasoning-parser") + 1] == "muse_glimmer"

    mm_limit = json.loads(cmd[cmd.index("--limit-mm-per-prompt") + 1])
    assert mm_limit == {"image": 0, "video": 0}

    spec = json.loads(cmd[cmd.index("--speculative-config") + 1])
    assert spec == {
        "method": "dflash",
        "model": DEFAULT_BF16_DRAFTER,
        "num_speculative_tokens": 15,
    }


def test_ada_2x_docker_command_and_p2p_env():
    profile = PROFILES["ada-2x-tp2"]
    cmd = build_docker_command(profile, port=8000, disable_p2p=True, enable_dflash=False)
    assert cmd[:4] == ["docker", "run", "--gpus", "all"]
    assert "--ipc=host" in cmd
    assert "--shm-size=16g" in cmd
    assert "CUDA_VISIBLE_DEVICES=0,1" in cmd
    assert "NCCL_P2P_DISABLE=1" in cmd
    assert "--speculative-config" not in cmd

    env = build_env_vars(profile, disable_p2p=True)
    assert env == {"CUDA_VISIBLE_DEVICES": "0,1", "NCCL_P2P_DISABLE": "1"}
    rendered = format_shell_command(["vllm", "serve", DEFAULT_BF16_MODEL], env)
    assert rendered.startswith("CUDA_VISIBLE_DEVICES=0,1 NCCL_P2P_DISABLE=1 vllm serve ")


def test_colab_g4_nvfp4_and_l4_gguf_commands():
    g4 = PROFILES["colab-g4-nvfp4"]
    g4_cmd = build_serve_command(g4, enable_dflash=True)
    spec = json.loads(g4_cmd[g4_cmd.index("--speculative-config") + 1])
    assert spec["model"] == DEFAULT_NVFP4_DRAFTER
    assert spec["num_speculative_tokens"] == 6

    l4 = PROFILES["colab-l4-gguf"]
    l4_cmd = build_serve_command(l4, port=8001)
    assert l4_cmd[0] == "llama-server"
    assert "--port" in l4_cmd and "8001" in l4_cmd
    with pytest.raises(ValueError, match="not vLLM Docker"):
        build_docker_command(l4)
