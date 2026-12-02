#!/usr/bin/env python3
"""Persistent Irodori-TTS worker process (JSON Lines over stdin/stdout).

Executed inside the user's existing Irodori-TTS virtual environment (read-only).
All informational output from PyTorch/HF/Irodori-TTS is sent to stderr so stdout
carries strictly framed JSON responses.
"""
from __future__ import annotations

import argparse
import contextlib
import gc
import importlib.util
import json
import os
import sys
import time
import traceback
import wave
from pathlib import Path
from typing import Any


def _emit(payload: dict[str, Any]) -> None:
    line = json.dumps(payload, ensure_ascii=True, separators=(",", ":"))
    sys.__stdout__.write(line + "\n")
    sys.__stdout__.flush()


def _vram_info(torch_mod: Any) -> dict[str, Any]:
    if not torch_mod.cuda.is_available():
        return {"cuda_available": False}
    free_b, total_b = torch_mod.cuda.mem_get_info()
    return {
        "cuda_available": True,
        "device_name": torch_mod.cuda.get_device_name(0),
        "allocated_mib": round(torch_mod.cuda.memory_allocated() / (1024**2), 1),
        "reserved_mib": round(torch_mod.cuda.memory_reserved() / (1024**2), 1),
        "free_mib": round(free_b / (1024**2), 1),
        "total_mib": round(total_b / (1024**2), 1),
    }


def _wav_metadata(wav_path: Path) -> dict[str, Any]:
    with wave.open(str(wav_path), "rb") as wf:
        frames = wf.getnframes()
        rate = wf.getframerate()
        channels = wf.getnchannels()
    duration_ms = int(round((frames / float(rate)) * 1000.0)) if rate > 0 else 0
    return {
        "file_path": str(wav_path),
        "file_size": wav_path.stat().st_size,
        "duration_ms": duration_ms,
        "sample_rate": rate,
        "channels": channels,
    }


def main() -> int:
    # Ensure UTF-8 stdio regardless of Windows locale (CP932)
    for stream in (sys.stdin, sys.__stdout__, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            with contextlib.suppress(Exception):
                reconf(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser()
    parser.add_argument("--irodori-dir", required=True)
    args = parser.parse_args()

    irodori_dir = Path(args.irodori_dir).resolve()
    if not irodori_dir.is_dir():
        _emit({"ok": False, "error": f"Irodori-TTS directory not found: {irodori_dir}"})
        return 2

    sys.path.insert(0, str(irodori_dir))
    # Redirect default print() to stderr so stdout stays strictly JSON-Lines
    sys.stdout = sys.stderr

    try:
        import torch  # type: ignore[import-not-found]
        from irodori_tts.inference_runtime import (  # type: ignore[import-not-found]
            InferenceRuntime,
            RuntimeKey,
            SamplingRequest,
            download_hf_checkpoint,
            save_wav,
        )
    except Exception as exc:
        _emit({"ok": False, "error": f"Failed to import Irodori-TTS: {exc}"})
        return 3

    has_length_check = importlib.util.find_spec("irodori_tts.length_check") is not None
    sampling_fields = list(SamplingRequest.__dataclass_fields__.keys())

    runtime: InferenceRuntime | None = None
    loaded_spec: dict[str, Any] | None = None

    def unload_current() -> None:
        nonlocal runtime, loaded_spec
        if runtime is not None:
            try:
                runtime.unload()
            except Exception:
                pass
            runtime = None
            loaded_spec = None
            gc.collect()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()

    def ensure_loaded(
        base_model: str,
        model_precision: str = "fp32",
        model_device: str = "cuda",
        codec_device: str = "cuda",
        codec_precision: str = "fp32",
    ) -> dict[str, Any]:
        nonlocal runtime, loaded_spec
        desired = {
            "base_model": base_model,
            "model_precision": model_precision,
            "model_device": model_device,
            "codec_device": codec_device,
            "codec_precision": codec_precision,
        }
        if runtime is not None and loaded_spec == desired:
            return {
                "reused": True,
                "loaded_model": base_model,
                "model_precision": model_precision,
                "capabilities": _model_caps(runtime),
                "vram": _vram_info(torch),
            }

        unload_current()
        t0 = time.perf_counter()
        p = Path(base_model).expanduser()
        if p.is_file():
            ckpt_path = str(p.resolve())
        else:
            ckpt_path = str(download_hf_checkpoint(base_model))

        key = RuntimeKey(
            checkpoint=ckpt_path,
            model_device=model_device,
            model_precision=model_precision,
            codec_device=codec_device,
            codec_precision=codec_precision,
            compile_model=False,  # required for dynamic LoRA support
        )
        runtime = InferenceRuntime.from_key(key)
        loaded_spec = desired
        return {
            "reused": False,
            "load_sec": round(time.perf_counter() - t0, 3),
            "loaded_model": base_model,
            "checkpoint_path": ckpt_path,
            "model_precision": model_precision,
            "capabilities": _model_caps(runtime),
            "vram": _vram_info(torch),
        }

    def _model_caps(rt: InferenceRuntime | None) -> dict[str, Any]:
        if rt is None:
            return {}
        cfg = rt.model_cfg
        return {
            "use_caption_condition": bool(getattr(cfg, "use_caption_condition", False)),
            "use_speaker_condition": bool(getattr(cfg, "use_speaker_condition_resolved", False)),
            "use_duration_predictor": bool(getattr(cfg, "use_duration_predictor", False)),
            "ref_max_seconds": getattr(cfg, "ref_max_seconds", None),
            "flow_parameterization": getattr(cfg, "flow_parameterization", "rf"),
        }

    # Emit initial ready message
    _emit(
        {
            "event": "ready",
            "python": sys.version,
            "torch": torch.__version__,
            "cuda": torch.version.cuda,
            "has_length_check": has_length_check,
            "sampling_request_fields": sampling_fields,
            "vram": _vram_info(torch),
        }
    )

    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        req_id = None
        try:
            msg = json.loads(line)
            req_id = msg.get("id")
            cmd = msg.get("cmd")
            params = msg.get("params") or {}

            if cmd == "probe":
                _emit(
                    {
                        "id": req_id,
                        "ok": True,
                        "result": {
                            "python": sys.version,
                            "torch": torch.__version__,
                            "cuda": torch.version.cuda,
                            "has_length_check": has_length_check,
                            "supports_lora_scale": "lora_scale" in sampling_fields,
                            "sampling_request_fields": sampling_fields,
                            "loaded_spec": loaded_spec,
                            "model_capabilities": _model_caps(runtime),
                            "vram": _vram_info(torch),
                        },
                    }
                )
            elif cmd == "load_model":
                res = ensure_loaded(
                    base_model=str(params["base_model"]),
                    model_precision=str(params.get("model_precision", "fp32")),
                    model_device=str(params.get("model_device", "cuda")),
                    codec_device=str(params.get("codec_device", "cuda")),
                    codec_precision=str(params.get("codec_precision", "fp32")),
                )
                _emit({"id": req_id, "ok": True, "result": res})
            elif cmd == "unload_model":
                unload_current()
                _emit({"id": req_id, "ok": True, "result": {"vram": _vram_info(torch)}})
            elif cmd == "synthesize":
                ensure_loaded(
                    base_model=str(params["base_model"]),
                    model_precision=str(params.get("model_precision", "fp32")),
                    model_device=str(params.get("model_device", "cuda")),
                    codec_device=str(params.get("codec_device", "cuda")),
                    codec_precision=str(params.get("codec_precision", "fp32")),
                )
                assert runtime is not None
                t0 = time.perf_counter()
                output_paths = [Path(p) for p in params["output_paths"]]
                num_candidates = max(1, int(params.get("num_candidates", len(output_paths))))
                if len(output_paths) < num_candidates:
                    raise ValueError("output_paths length is smaller than num_candidates.")

                sreq = SamplingRequest(
                    text=str(params["text"]),
                    caption=params.get("caption"),
                    ref_wav=params.get("ref_wav"),
                    ref_wavs=params.get("ref_wavs"),
                    ref_latent=params.get("ref_latent"),
                    ref_latents=params.get("ref_latents"),
                    ref_embed=params.get("ref_embed"),
                    no_ref=bool(params.get("no_ref", False)),
                    num_candidates=num_candidates,
                    decode_mode=str(params.get("decode_mode", "sequential")),
                    seconds=params.get("seconds"),
                    duration_scale=float(params.get("duration_scale", 1.0)),
                    num_steps=int(params.get("num_steps", 40)),
                    cfg_scale_text=float(params.get("cfg_scale_text", 3.0)),
                    cfg_scale_caption=float(params.get("cfg_scale_caption", 3.0)),
                    cfg_scale_speaker=float(params.get("cfg_scale_speaker", 5.0)),
                    cfg_guidance_mode=str(params.get("cfg_guidance_mode", "independent")),
                    t_schedule_mode=str(params.get("t_schedule_mode", "linear")),
                    sway_coeff=float(params.get("sway_coeff", -1.0)),
                    trim_tail=bool(params.get("trim_tail", True)),
                    speaker_uncond_mode=str(params.get("speaker_uncond_mode", "mask")),
                    seed=params.get("seed"),
                    lora_adapter=params.get("lora_adapter"),
                )
                with contextlib.redirect_stdout(sys.stderr):
                    sres = runtime.synthesize(sreq)

                audios = sres.audios if len(sres.audios) > 1 else [sres.audio]
                saved: list[dict[str, Any]] = []
                for idx, audio_tensor in enumerate(audios):
                    if not bool(torch.isfinite(audio_tensor).all().item()):
                        raise RuntimeError("Generated audio contains non-finite values.")
                    target = output_paths[idx].resolve()
                    target.parent.mkdir(parents=True, exist_ok=True)
                    tmp_path = target.with_name(f".{target.name}.tmp.{os.getpid()}.wav")
                    try:
                        save_wav(str(tmp_path), audio_tensor, sres.sample_rate)
                        meta = _wav_metadata(tmp_path)
                        if meta["file_size"] <= 44 or meta["duration_ms"] <= 0:
                            raise RuntimeError("Generated WAV file is empty or invalid.")
                        os.replace(tmp_path, target)
                        meta["file_path"] = str(target)
                        saved.append(meta)
                    finally:
                        if tmp_path.exists():
                            with contextlib.suppress(OSError):
                                tmp_path.unlink()

                _emit(
                    {
                        "id": req_id,
                        "ok": True,
                        "result": {
                            "files": saved,
                            "used_seed": int(sres.used_seed),
                            "sample_rate": int(sres.sample_rate),
                            "elapsed_sec": round(time.perf_counter() - t0, 3),
                            "total_to_decode_sec": round(float(sres.total_to_decode), 3),
                            "messages": list(sres.messages),
                            "vram": _vram_info(torch),
                            "model_capabilities": _model_caps(runtime),
                        },
                    }
                )
            elif cmd == "shutdown":
                unload_current()
                _emit({"id": req_id, "ok": True, "result": {"shutdown": True}})
                return 0
            else:
                _emit({"id": req_id, "ok": False, "error": f"Unknown command: {cmd}"})
        except Exception as exc:
            _emit(
                {
                    "id": req_id,
                    "ok": False,
                    "error": f"{type(exc).__name__}: {exc}",
                    "traceback": traceback.format_exc(),
                }
            )

    unload_current()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
