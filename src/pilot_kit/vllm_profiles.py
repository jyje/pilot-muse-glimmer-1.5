"""Hardware serving profiles and vLLM command builders for Meta Muse Glimmer 1.5 (30B).

Primary baseline: 2x NVIDIA RTX 6000 Ada (96 GB total, SM 8.9, PCIe Gen4 without NVLink),
paired with comparable Google Colab GPU profiles (G4 RTX PRO 6000 96 GB, A100/H100 80 GB,
and a GGUF fallback advisory for L4 24 GB / A100 40 GB runtimes).
"""

from __future__ import annotations

import json
import shlex
from dataclasses import dataclass

DEFAULT_BF16_MODEL = "meta-models/Muse-Glimmer-1.5-30B"
DEFAULT_BF16_DRAFTER = "meta-models/Muse-Glimmer-1.5-30B-assistant"
DEFAULT_NVFP4_MODEL = "meta-models/Muse-Glimmer-1.5-30B-NVFP4"
DEFAULT_NVFP4_DRAFTER = "meta-models/Muse-Glimmer-1.5-30B-NVFP4-assistant"
DEFAULT_UNSLOTH_GGUF = "unsloth/Muse-Glimmer-1.5-30B-GGUF:UD-Q4_K_XL"
DEFAULT_VLLM_DOCKER_IMAGE = "vllm/vllm-openai:muse-glimmer-15"


@dataclass(frozen=True)
class ServingProfile:
    """Validated hardware serving profile for Meta Muse Glimmer 1.5."""

    name: str
    hardware_label: str
    engine: str  # "vllm" or "llama-server"
    model_id: str
    drafter_model_id: str | None
    num_speculative_tokens: int
    gpu_count: int
    total_vram_gb: int
    tensor_parallel_size: int
    pipeline_parallel_size: int
    kv_cache_dtype: str | None
    max_model_len: int
    gpu_memory_utilization: float
    max_num_seqs: int
    disable_custom_all_reduce: bool
    supports_nvlink: bool
    notes: str


PROFILES: dict[str, ServingProfile] = {
    "ada-2x-tp2": ServingProfile(
        name="ada-2x-tp2",
        hardware_label="2x NVIDIA RTX 6000 Ada (96 GB total, SM 8.9, PCIe No-NVLink)",
        engine="vllm",
        model_id=DEFAULT_BF16_MODEL,
        drafter_model_id=DEFAULT_BF16_DRAFTER,
        num_speculative_tokens=15,
        gpu_count=2,
        total_vram_gb=96,
        tensor_parallel_size=2,
        pipeline_parallel_size=1,
        kv_cache_dtype="fp8",
        max_model_len=131072,
        gpu_memory_utilization=0.90,
        max_num_seqs=32,
        disable_custom_all_reduce=True,
        supports_nvlink=False,
        notes=(
            "Baseline dual RTX 6000 Ada profile. Uses BF16 weights split across TP=2 with native "
            "Ada FP8 KV cache and --disable-custom-all-reduce for PCIe stability. Add "
            "NCCL_P2P_DISABLE=1 if `nvidia-smi topo -m` reports SYS/NODE or init hangs."
        ),
    ),
    "ada-2x-pp2": ServingProfile(
        name="ada-2x-pp2",
        hardware_label="2x NVIDIA RTX 6000 Ada (96 GB total, PCIe cross-NUMA PP=2)",
        engine="vllm",
        model_id=DEFAULT_BF16_MODEL,
        drafter_model_id=None,
        num_speculative_tokens=0,
        gpu_count=2,
        total_vram_gb=96,
        tensor_parallel_size=1,
        pipeline_parallel_size=2,
        kv_cache_dtype="fp8",
        max_model_len=131072,
        gpu_memory_utilization=0.90,
        max_num_seqs=32,
        disable_custom_all_reduce=True,
        supports_nvlink=False,
        notes=(
            "Pipeline-parallel fallback for cross-NUMA / x8 PCIe boards where TP=2 all-reduce "
            "stalls. Trades single-request latency for minimal inter-GPU traffic."
        ),
    ),
    "colab-g4-nvfp4": ServingProfile(
        name="colab-g4-nvfp4",
        hardware_label="Google Colab G4 (NVIDIA RTX PRO 6000 Blackwell, 96 GB, SM 12.0)",
        engine="vllm",
        model_id=DEFAULT_NVFP4_MODEL,
        drafter_model_id=DEFAULT_NVFP4_DRAFTER,
        num_speculative_tokens=6,
        gpu_count=1,
        total_vram_gb=96,
        tensor_parallel_size=1,
        pipeline_parallel_size=1,
        kv_cache_dtype=None,
        max_model_len=131072,
        gpu_memory_utilization=0.85,
        max_num_seqs=64,
        disable_custom_all_reduce=False,
        supports_nvlink=False,
        notes=(
            "Closest Colab VRAM match (96 GB) to 2x RTX 6000 Ada, with native Blackwell NVFP4 "
            "acceleration and DFlash-2 speculative decoding."
        ),
    ),
    "colab-h100-80gb": ServingProfile(
        name="colab-h100-80gb",
        hardware_label="Google Colab H100 (80 GB, SM 9.0)",
        engine="vllm",
        model_id=DEFAULT_BF16_MODEL,
        drafter_model_id=None,
        num_speculative_tokens=0,
        gpu_count=1,
        total_vram_gb=80,
        tensor_parallel_size=1,
        pipeline_parallel_size=1,
        kv_cache_dtype="fp8",
        max_model_len=65536,
        gpu_memory_utilization=0.90,
        max_num_seqs=24,
        disable_custom_all_reduce=False,
        supports_nvlink=False,
        notes=(
            "Single-GPU BF16 serving with Hopper FP8 KV cache. Keep DFlash-2 disabled initially "
            "on 80 GB to preserve KV headroom."
        ),
    ),
    "colab-a100-80gb": ServingProfile(
        name="colab-a100-80gb",
        hardware_label="Google Colab A100 (80 GB, SM 8.0)",
        engine="vllm",
        model_id=DEFAULT_BF16_MODEL,
        drafter_model_id=None,
        num_speculative_tokens=0,
        gpu_count=1,
        total_vram_gb=80,
        tensor_parallel_size=1,
        pipeline_parallel_size=1,
        kv_cache_dtype=None,
        max_model_len=32768,
        gpu_memory_utilization=0.90,
        max_num_seqs=16,
        disable_custom_all_reduce=False,
        supports_nvlink=False,
        notes=(
            "Single-GPU BF16 serving on A100 80 GB. Context is capped at 32K by default because "
            "BF16 weights consume ~60 GB and Ampere lacks native FP8 KV cache."
        ),
    ),
    "colab-l4-gguf": ServingProfile(
        name="colab-l4-gguf",
        hardware_label="Google Colab L4 (24 GB) / A100 (40 GB) fallback",
        engine="llama-server",
        model_id=DEFAULT_UNSLOTH_GGUF,
        drafter_model_id=None,
        num_speculative_tokens=0,
        gpu_count=1,
        total_vram_gb=24,
        tensor_parallel_size=1,
        pipeline_parallel_size=1,
        kv_cache_dtype=None,
        max_model_len=32768,
        gpu_memory_utilization=0.90,
        max_num_seqs=4,
        disable_custom_all_reduce=False,
        supports_nvlink=False,
        notes=(
            "BF16 (~60 GB) OOMs on 24-40 GB Colab runtimes. Fall back to llama-server with "
            "Unsloth Dynamic GGUF (UD-Q4_K_XL, ~16-18 GB) for OpenAI-compatible harness tests."
        ),
    ),
}


def get_profile(name: str) -> ServingProfile:
    """Look up a serving profile by name."""
    key = name.strip().lower()
    if key not in PROFILES:
        valid = ", ".join(PROFILES)
        raise ValueError(f"Unknown serving profile {name!r}. Valid profiles: {valid}")
    return PROFILES[key]


def select_profile(gpu_name: str, gpu_count: int, vram_gb_per_gpu: float) -> ServingProfile:
    """Pick the best matching serving profile from detected GPU metadata."""
    normalized = gpu_name.lower()
    total_vram = gpu_count * vram_gb_per_gpu

    if gpu_count >= 2 and "ada" in normalized and total_vram >= 88:
        return PROFILES["ada-2x-tp2"]
    if any(token in normalized for token in ("rtx pro 6000", "blackwell", "b200", "gb200")):
        if total_vram >= 72:
            return PROFILES["colab-g4-nvfp4"]
    if "h100" in normalized or "h200" in normalized:
        if total_vram >= 72:
            return PROFILES["colab-h100-80gb"]
    if "a100" in normalized and total_vram >= 72:
        return PROFILES["colab-a100-80gb"]
    if gpu_count >= 2 and total_vram >= 88:
        return PROFILES["ada-2x-tp2"]
    return PROFILES["colab-l4-gguf"]


def build_env_vars(
    profile: ServingProfile,
    *,
    disable_p2p: bool = False,
    cuda_visible_devices: str | None = None,
) -> dict[str, str]:
    """Environment variables needed for launching the selected profile."""
    env: dict[str, str] = {}
    if cuda_visible_devices is not None:
        env["CUDA_VISIBLE_DEVICES"] = cuda_visible_devices
    elif profile.gpu_count >= 2:
        env["CUDA_VISIBLE_DEVICES"] = ",".join(str(i) for i in range(profile.gpu_count))

    if disable_p2p:
        env["NCCL_P2P_DISABLE"] = "1"
    return env


def build_serve_command(
    profile: ServingProfile,
    *,
    host: str = "127.0.0.1",
    port: int = 8000,
    enable_dflash: bool = False,
    text_only: bool = False,
    parser_name: str = "muse_glimmer",
    max_model_len: int | None = None,
) -> list[str]:
    """Build the native CLI command (`vllm serve` or `llama-server`) for a profile."""
    effective_max_len = max_model_len if max_model_len is not None else profile.max_model_len

    if profile.engine == "llama-server":
        return [
            "llama-server",
            "-hf",
            profile.model_id,
            "--host",
            host,
            "--port",
            str(port),
            "--ctx-size",
            str(effective_max_len),
            "--temp",
            "1.0",
            "--top-p",
            "0.95",
            "--top-k",
            "64",
        ]

    cmd = [
        "vllm",
        "serve",
        profile.model_id,
        "--host",
        host,
        "--port",
        str(port),
        "--tensor-parallel-size",
        str(profile.tensor_parallel_size),
    ]
    if profile.pipeline_parallel_size > 1:
        cmd.extend(["--pipeline-parallel-size", str(profile.pipeline_parallel_size)])
    if profile.disable_custom_all_reduce:
        cmd.append("--disable-custom-all-reduce")
    if profile.kv_cache_dtype:
        cmd.extend(["--kv-cache-dtype", profile.kv_cache_dtype])

    cmd.extend(
        [
            "--generation-config",
            "auto",
            "--max-model-len",
            str(effective_max_len),
            "--gpu-memory-utilization",
            f"{profile.gpu_memory_utilization:.2f}",
            "--max-num-seqs",
            str(profile.max_num_seqs),
            "--enable-auto-tool-choice",
            "--tool-call-parser",
            parser_name,
            "--reasoning-parser",
            parser_name,
        ]
    )

    if text_only:
        cmd.extend(["--limit-mm-per-prompt", json.dumps({"image": 0, "video": 0})])

    if enable_dflash and profile.drafter_model_id and profile.num_speculative_tokens > 0:
        spec = {
            "method": "dflash",
            "model": profile.drafter_model_id,
            "num_speculative_tokens": profile.num_speculative_tokens,
        }
        cmd.extend(["--speculative-config", json.dumps(spec)])

    return cmd


def build_docker_command(
    profile: ServingProfile,
    *,
    port: int = 8000,
    image: str = DEFAULT_VLLM_DOCKER_IMAGE,
    hf_cache_dir: str = "~/.cache/huggingface",
    shm_size: str = "16g",
    disable_p2p: bool = False,
    enable_dflash: bool = False,
    text_only: bool = False,
    parser_name: str = "muse_glimmer",
    max_model_len: int | None = None,
) -> list[str]:
    """Build a `docker run` command for vLLM profiles (e.g. 2x RTX 6000 Ada hosts)."""
    if profile.engine != "vllm":
        raise ValueError(f"Profile {profile.name!r} uses {profile.engine!r}, not vLLM Docker.")

    env = build_env_vars(profile, disable_p2p=disable_p2p)
    serve_args = build_serve_command(
        profile,
        host="0.0.0.0",
        port=port,
        enable_dflash=enable_dflash,
        text_only=text_only,
        parser_name=parser_name,
        max_model_len=max_model_len,
    )
    # Strip leading ["vllm", "serve"] because the vllm-openai entrypoint invokes vllm directly.
    container_args = serve_args[2:]

    cmd = [
        "docker",
        "run",
        "--gpus",
        "all",
        "--ipc=host",
        f"--shm-size={shm_size}",
        "-p",
        f"{port}:{port}",
        "-v",
        f"{hf_cache_dir}:/root/.cache/huggingface",
    ]
    for key, value in env.items():
        cmd.extend(["-e", f"{key}={value}"])
    cmd.append(image)
    cmd.extend(container_args)
    return cmd


def format_shell_command(cmd: list[str], env: dict[str, str] | None = None) -> str:
    """Format a command and optional env prefix for readable copy-paste output."""
    prefix = [f"{k}={shlex.quote(v)}" for k, v in (env or {}).items()]
    return " ".join([*prefix, *(shlex.quote(part) for part in cmd)])
