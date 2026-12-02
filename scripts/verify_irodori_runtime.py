#!/usr/bin/env python3
"""Phase 0 real-GPU technical verification script for Irodori-TTS integration.

Runs read-only inside the existing Irodori-TTS Python environment without
modifying any Irodori-TTS source files or user assets.
Outputs verification WAV files and a JSON report into an output directory
outside Git (e.g. user-data/cache/phase0-verification).
"""
from __future__ import annotations

import argparse
import gc
import json
import subprocess
import sys
import time
import wave
from pathlib import Path
from typing import Any


def read_wav_info(wav_path: Path) -> dict[str, Any]:
    with wave.open(str(wav_path), "rb") as wf:
        frames = wf.getnframes()
        rate = wf.getframerate()
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
    duration_sec = frames / float(rate) if rate > 0 else 0.0
    return {
        "path": str(wav_path),
        "bytes": wav_path.stat().st_size,
        "frames": frames,
        "sample_rate": rate,
        "channels": channels,
        "sample_width_bytes": sampwidth,
        "duration_sec": round(duration_sec, 4),
    }


def vram_snapshot(torch_mod: Any) -> dict[str, Any]:
    if not torch_mod.cuda.is_available():
        return {"cuda_available": False}
    free_b, total_b = torch_mod.cuda.mem_get_info()
    return {
        "cuda_available": True,
        "device_name": torch_mod.cuda.get_device_name(0),
        "allocated_mib": round(torch_mod.cuda.memory_allocated() / (1024**2), 1),
        "peak_allocated_mib": round(torch_mod.cuda.max_memory_allocated() / (1024**2), 1),
        "reserved_mib": round(torch_mod.cuda.memory_reserved() / (1024**2), 1),
        "free_mib": round(free_b / (1024**2), 1),
        "total_mib": round(total_b / (1024**2), 1),
    }


def verify_ffmpeg_atempo(src_wav: Path, out_wav: Path, speed: float = 1.2) -> dict[str, Any]:
    cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(src_wav),
        "-filter:a",
        f"atempo={speed}",
        str(out_wav),
    ]
    t0 = time.perf_counter()
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    elapsed = time.perf_counter() - t0
    if proc.returncode != 0:
        return {"ok": False, "error": proc.stderr.strip(), "elapsed_sec": round(elapsed, 3)}
    src_info = read_wav_info(src_wav)
    out_info = read_wav_info(out_wav)
    expected = src_info["duration_sec"] / speed
    return {
        "ok": True,
        "speed": speed,
        "elapsed_sec": round(elapsed, 3),
        "source_duration_sec": src_info["duration_sec"],
        "expected_duration_sec": round(expected, 4),
        "actual_duration_sec": out_info["duration_sec"],
        "output": out_info,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify local Irodori-TTS runtime capabilities.")
    parser.add_argument("--irodori-dir", required=True, help="Path to existing Irodori-TTS repo")
    parser.add_argument("--out-dir", required=True, help="Output dir for verification WAVs & report")
    parser.add_argument("--ref-wav", default=None, help="Optional reference WAV for cloning test")
    parser.add_argument("--ref-embed", default=None, help="Optional .speaker.safetensors path")
    parser.add_argument("--lora-adapter", default=None, help="Optional PEFT LoRA directory")
    parser.add_argument(
        "--base-model",
        default="Aratako/Irodori-TTS-v4.1-Small",
        help="Primary HF checkpoint to verify",
    )
    parser.add_argument(
        "--switch-model",
        default="phasefield-audio/Irodori-TTS-v4.1-Anime",
        help="Secondary HF checkpoint for model switching test",
    )
    parser.add_argument("--num-steps", type=int, default=20, help="Sampling steps for quick check")
    args = parser.parse_args()

    irodori_dir = Path(args.irodori_dir).resolve()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(irodori_dir))

    import torch  # type: ignore[import-not-found]
    from irodori_tts.inference_runtime import (  # type: ignore[import-not-found]
        InferenceRuntime,
        RuntimeKey,
        SamplingRequest,
        download_hf_checkpoint,
        save_wav,
    )

    has_length_check = False
    try:
        import importlib.util

        has_length_check = importlib.util.find_spec("irodori_tts.length_check") is not None
    except Exception:
        has_length_check = False

    report: dict[str, Any] = {
        "python": sys.version,
        "torch": torch.__version__,
        "cuda_version": torch.version.cuda,
        "irodori_dir": str(irodori_dir),
        "capabilities_static": {
            "has_length_check": has_length_check,
            "sampling_request_fields": list(SamplingRequest.__dataclass_fields__.keys()),
        },
        "vram_initial": vram_snapshot(torch),
        "cases": [],
    }

    def load_runtime(hf_repo: str, precision: str = "fp32") -> tuple[InferenceRuntime, float]:
        t0 = time.perf_counter()
        ckpt = download_hf_checkpoint(hf_repo)
        key = RuntimeKey(
            checkpoint=str(ckpt),
            model_device="cuda",
            model_precision=precision,
            codec_device="cuda",
            codec_precision="fp32",
            compile_model=False,
        )
        rt = InferenceRuntime.from_key(key)
        return rt, round(time.perf_counter() - t0, 3)

    def run_case(
        rt: InferenceRuntime,
        name: str,
        req: SamplingRequest,
        expect_candidates: int = 1,
    ) -> dict[str, Any]:
        torch.cuda.reset_peak_memory_stats()
        t0 = time.perf_counter()
        try:
            res = rt.synthesize(req)
            elapsed = round(time.perf_counter() - t0, 3)
            audios = res.audios if len(res.audios) > 1 else [res.audio]
            saved_files = []
            for idx, audio_tensor in enumerate(audios, start=1):
                suffix = "" if len(audios) == 1 else f"_cand{idx:02d}"
                wav_path = out_dir / f"{name}{suffix}.wav"
                save_wav(str(wav_path), audio_tensor, res.sample_rate)
                finite = bool(torch.isfinite(audio_tensor).all().item())
                non_silent = bool(audio_tensor.abs().max().item() > 1e-4)
                info = read_wav_info(wav_path)
                info["finite"] = finite
                info["non_silent"] = non_silent
                saved_files.append(info)
            entry = {
                "case": name,
                "ok": all(f["finite"] and f["non_silent"] and f["frames"] > 0 for f in saved_files)
                and len(saved_files) == expect_candidates,
                "elapsed_sec": elapsed,
                "total_to_decode_sec": round(res.total_to_decode, 3),
                "used_seed": res.used_seed,
                "sample_rate": res.sample_rate,
                "files": saved_files,
                "messages": list(res.messages),
                "vram": vram_snapshot(torch),
            }
        except Exception as exc:
            entry = {
                "case": name,
                "ok": False,
                "elapsed_sec": round(time.perf_counter() - t0, 3),
                "error": f"{type(exc).__name__}: {exc}",
                "vram": vram_snapshot(torch),
            }
        report["cases"].append(entry)
        print(f"[verify] {name}: ok={entry['ok']} elapsed={entry['elapsed_sec']}s", flush=True)
        return entry

    rt, load_sec = load_runtime(args.base_model, "fp32")
    report["base_model"] = {
        "repo": args.base_model,
        "load_sec": load_sec,
        "use_caption_condition": bool(rt.model_cfg.use_caption_condition),
        "use_speaker_condition": bool(rt.model_cfg.use_speaker_condition_resolved),
        "use_duration_predictor": bool(rt.model_cfg.use_duration_predictor),
        "ref_max_seconds": getattr(rt.model_cfg, "ref_max_seconds", None),
        "flow_parameterization": getattr(rt.model_cfg, "flow_parameterization", "rf"),
        "vram_after_load": vram_snapshot(torch),
    }

    # 1. Single synthesis (no_ref + caption)
    c1 = run_case(
        rt,
        "01_no_ref_caption",
        SamplingRequest(
            text="こんにちは。今日は能舞台の構造について解説します。",
            caption="明るく親しみやすい声。知的で自然な話し方。",
            no_ref=True,
            num_steps=args.num_steps,
            seed=42,
        ),
    )

    # 2. Reference WAV synthesis
    if args.ref_wav and Path(args.ref_wav).is_file():
        run_case(
            rt,
            "02_ref_wav",
            SamplingRequest(
                text="能舞台って、普通の舞台とは違うの？",
                ref_wav=args.ref_wav,
                num_steps=args.num_steps,
                seed=42,
            ),
        )

    # 3. Speaker Inversion (.speaker.safetensors)
    if args.ref_embed and Path(args.ref_embed).is_file():
        run_case(
            rt,
            "03_speaker_inversion",
            SamplingRequest(
                text="役小角は修験道の開祖とされています。",
                ref_embed=args.ref_embed,
                num_steps=args.num_steps,
                seed=42,
            ),
        )

    # 4. LoRA + no_ref + caption
    if args.lora_adapter and Path(args.lora_adapter).is_dir():
        run_case(
            rt,
            "04_lora_with_caption",
            SamplingRequest(
                text="えんのおづぬは、しゅげんどうの開祖とされています。",
                caption="楽しそうに、少し早口で話す。",
                no_ref=True,
                lora_adapter=args.lora_adapter,
                num_steps=args.num_steps,
                seed=42,
            ),
        )

    # 5. Combined Speaker Inversion + LoRA + Caption + duration_scale (speed 1.25x)
    if (
        args.ref_embed
        and Path(args.ref_embed).is_file()
        and args.lora_adapter
        and Path(args.lora_adapter).is_dir()
    ):
        run_case(
            rt,
            "05_combo_si_lora_caption_speed125",
            SamplingRequest(
                text="なるほどね！それはとても面白い発見だね。",
                caption="驚きながら、好奇心を込めて話す。",
                ref_embed=args.ref_embed,
                lora_adapter=args.lora_adapter,
                duration_scale=1.0 / 1.25,
                num_steps=args.num_steps,
                seed=100,
            ),
        )

    # 6. Fixed seconds + base model return (lora_adapter=None) + resident consecutive check
    run_case(
        rt,
        "06_fixed_seconds_base_return",
        SamplingRequest(
            text="鏡板に描かれた松は老松と呼ばれています。",
            no_ref=True,
            lora_adapter=None,
            seconds=4.0,
            num_steps=args.num_steps,
            seed=77,
        ),
    )

    # 7. Multi-candidate generation (num_candidates=2)
    run_case(
        rt,
        "07_multi_candidate_2",
        SamplingRequest(
            text="それでは、次の話題に進みましょう。",
            caption="落ち着いた丁寧な話し方。",
            no_ref=True,
            num_candidates=2,
            num_steps=args.num_steps,
            seed=2026,
        ),
        expect_candidates=2,
    )

    # 8. Model unload & switch to secondary model (v4.1-Anime)
    rt.unload()
    del rt
    gc.collect()
    torch.cuda.empty_cache()
    report["vram_after_unload"] = vram_snapshot(torch)

    rt2, load_sec2 = load_runtime(args.switch_model, "fp32")
    report["switch_model"] = {
        "repo": args.switch_model,
        "load_sec": load_sec2,
        "vram_after_load": vram_snapshot(torch),
    }
    run_case(
        rt2,
        "08_switched_model_anime",
        SamplingRequest(
            text="モデル切り替え後も問題なく音声を生成できます。",
            caption="明るく元気な声。",
            no_ref=True,
            num_steps=args.num_steps,
            seed=42,
        ),
    )
    rt2.unload()
    del rt2
    gc.collect()
    torch.cuda.empty_cache()
    report["vram_final"] = vram_snapshot(torch)

    # 9. FFmpeg atempo verification
    if c1.get("ok") and c1.get("files"):
        src_wav = Path(c1["files"][0]["path"])
        report["ffmpeg_atempo"] = verify_ffmpeg_atempo(
            src_wav, out_dir / "09_ffmpeg_atempo_120.wav", speed=1.2
        )

    report_path = out_dir / "verification_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[verify] Report written to: {report_path}", flush=True)

    all_ok = all(c.get("ok") for c in report["cases"]) and report.get("ffmpeg_atempo", {}).get(
        "ok", False
    )
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
