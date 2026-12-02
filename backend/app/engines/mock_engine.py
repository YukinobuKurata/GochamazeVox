"""Deterministic GPU-free mock TTS adapter strictly for automated testing.

NEVER presented as real Irodori-TTS output in production UI.
"""
from __future__ import annotations

import hashlib
import math
import os
import struct
import time
import wave
from pathlib import Path
from typing import Any

from app.engines.base import (
    EngineCapabilities,
    EngineSynthesisRequest,
    EngineSynthesisResult,
    GeneratedFileMeta,
)


class MockTTSEngineAdapter:
    def __init__(self, *, fail_on_substring: str | None = None, delay_sec: float = 0.0) -> None:
        self.fail_on_substring = fail_on_substring
        self.delay_sec = delay_sec
        self.calls: list[EngineSynthesisRequest] = []
        self._loaded_model: str | None = None

    @property
    def is_mock(self) -> bool:
        return True

    def status(self) -> dict[str, Any]:
        return {
            "adapter": "mock_test_engine",
            "is_mock": True,
            "configured": True,
            "worker_running": True,
            "loaded_model": self._loaded_model,
            "vram": {"cuda_available": False, "note": "Mock engine (GPU未使用・テスト専用)"},
        }

    def capabilities(self) -> EngineCapabilities:
        return EngineCapabilities(
            adapter_name="mock_test_engine",
            is_mock=True,
            notes=["自動テスト専用モックエンジンです。実際の Irodori-TTS による生成ではありません。"],
        )

    def synthesize(self, request: EngineSynthesisRequest) -> EngineSynthesisResult:
        t0 = time.perf_counter()
        self.calls.append(request)
        if self.delay_sec > 0:
            time.sleep(self.delay_sec)
        if self.fail_on_substring and self.fail_on_substring in request.text:
            raise RuntimeError(f"Mock forced failure on text containing {self.fail_on_substring!r}")

        self._loaded_model = request.base_model
        used_seed = (
            int(request.seed)
            if request.seed is not None
            else int(hashlib.sha256(request.text.encode("utf-8")).hexdigest()[:8], 16)
        )
        sample_rate = 48000
        if request.seconds is not None:
            dur_sec = max(0.2, min(float(request.seconds), 10.0))
        else:
            base_dur = max(0.4, min(0.12 * len(request.text), 6.0))
            dur_sec = max(0.2, base_dur * float(request.duration_scale))

        num_samples = int(sample_rate * dur_sec)
        files: list[GeneratedFileMeta] = []
        count = max(1, request.num_candidates)

        for idx in range(count):
            target = Path(request.output_paths[idx]).resolve()
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = target.with_name(f".{target.name}.tmp.{os.getpid()}.wav")
            freq = 320.0 + ((used_seed + idx * 73) % 300)
            frames = bytearray()
            for i in range(num_samples):
                sample = int(0.18 * 32767 * math.sin(2.0 * math.pi * freq * (i / sample_rate)))
                frames.extend(struct.pack("<h", sample))
            with wave.open(str(tmp_path), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(sample_rate)
                wf.writeframes(bytes(frames))
            os.replace(tmp_path, target)
            files.append(
                GeneratedFileMeta(
                    file_path=str(target),
                    file_size=target.stat().st_size,
                    duration_ms=int(round((num_samples / float(sample_rate)) * 1000.0)),
                    sample_rate=sample_rate,
                    channels=1,
                )
            )

        return EngineSynthesisResult(
            files=files,
            used_seed=used_seed,
            sample_rate=sample_rate,
            elapsed_sec=round(time.perf_counter() - t0, 4),
            engine_name="mock_test_engine",
            is_mock=True,
            messages=["[MOCK] テスト専用モック音声を生成しました（実 Irodori-TTS ではありません）。"],
        )

    def unload_model(self) -> dict[str, Any]:
        self._loaded_model = None
        return {"unloaded": True, "is_mock": True}

    def shutdown(self) -> None:
        self._loaded_model = None
