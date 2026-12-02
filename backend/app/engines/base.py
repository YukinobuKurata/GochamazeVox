"""Abstract TTS engine adapter contract (isolates Irodori-TTS specifics from app logic)."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol


@dataclass
class EngineCapabilities:
    adapter_name: str
    is_mock: bool = False
    supports_model_switching: bool = True
    supports_dynamic_lora: bool = True
    supports_lora_scale: bool = False
    supports_speaker_inversion: bool = True
    supports_multi_ref: bool = True
    supports_caption: bool = True
    supports_duration_scale: bool = True
    supports_seconds: bool = True
    supports_multi_candidate: bool = True
    supports_length_check: bool = False
    supports_speaker_uncond_mode: bool = True
    notes: list[str] = field(default_factory=list)


@dataclass
class EngineSynthesisRequest:
    text: str
    base_model: str
    output_paths: list[Path]
    model_precision: str = "fp32"
    model_device: str = "cuda"
    codec_device: str = "cuda"
    codec_precision: str = "fp32"
    caption: str | None = None
    ref_wav: str | None = None
    ref_wavs: list[str] | None = None
    ref_latent: str | None = None
    ref_latents: list[str] | None = None
    ref_embed: str | None = None
    no_ref: bool = False
    lora_adapter: str | None = None
    duration_scale: float = 1.0
    seconds: float | None = None
    num_candidates: int = 1
    num_steps: int = 40
    cfg_scale_text: float = 3.0
    cfg_scale_caption: float = 3.0
    cfg_scale_speaker: float = 5.0
    cfg_guidance_mode: str = "independent"
    t_schedule_mode: str = "linear"
    sway_coeff: float = -1.0
    trim_tail: bool = True
    speaker_uncond_mode: str = "mask"
    seed: int | None = None


@dataclass
class GeneratedFileMeta:
    file_path: str
    file_size: int
    duration_ms: int
    sample_rate: int
    channels: int


@dataclass
class EngineSynthesisResult:
    files: list[GeneratedFileMeta]
    used_seed: int
    sample_rate: int
    elapsed_sec: float
    engine_name: str
    is_mock: bool = False
    messages: list[str] = field(default_factory=list)
    vram: dict[str, Any] = field(default_factory=dict)
    model_capabilities: dict[str, Any] = field(default_factory=dict)


class TTSEngineAdapter(Protocol):
    @property
    def is_mock(self) -> bool: ...

    def status(self) -> dict[str, Any]: ...

    def capabilities(self) -> EngineCapabilities: ...

    def synthesize(self, request: EngineSynthesisRequest) -> EngineSynthesisResult: ...

    def unload_model(self) -> dict[str, Any]: ...

    def shutdown(self) -> None: ...
