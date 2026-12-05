"""Audio file inspection, FFmpeg probe, and safe non-destructive speed processing."""
from __future__ import annotations

import os
import shutil
import subprocess
import wave
from pathlib import Path
from typing import Any

from app.core.config import default_user_data_dir

WINDOWS = os.name == "nt"


def inspect_wav(wav_path: Path) -> dict[str, Any]:
    """Read WAV header metadata safely."""
    p = Path(wav_path)
    if not p.is_file():
        raise FileNotFoundError(f"WAV file not found: {p}")
    size = p.stat().st_size
    with wave.open(str(p), "rb") as wf:
        frames = wf.getnframes()
        rate = wf.getframerate()
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
    duration_ms = int(round((frames / float(rate)) * 1000.0)) if rate > 0 else 0
    return {
        "file_path": str(p),
        "file_size": size,
        "frames": frames,
        "sample_rate": rate,
        "channels": channels,
        "bit_depth": sampwidth * 8,
        "duration_ms": duration_ms,
        "is_valid": size > 44 and frames > 0 and rate > 0,
    }


def resolve_ffmpeg_executable() -> str | None:
    """Find FFmpeg using the same precedence as Windows setup and diagnostics."""
    override = os.environ.get("GOCHAMAZEVOX_FFMPEG_PATH")
    tools = default_user_data_dir() / "tools" / "ffmpeg"
    for candidate in (Path(override) if override else None, tools / "bin" / "ffmpeg.exe", tools / "ffmpeg.exe"):
        if candidate is not None and candidate.is_file():
            return str(candidate.resolve())

    executable = shutil.which("ffmpeg")
    if executable:
        return executable

    local_app_data = os.environ.get("LOCALAPPDATA")
    if WINDOWS and local_app_data:
        winget = Path(local_app_data) / "Microsoft" / "WinGet"
        link = winget / "Links" / "ffmpeg.exe"
        if link.is_file():
            return str(link)
        for package in sorted((winget / "Packages").glob("Gyan.FFmpeg*")):
            for candidate in sorted(package.glob("**/bin/ffmpeg.exe")):
                if candidate.is_file():
                    return str(candidate)
    return None


def check_ffmpeg() -> dict[str, Any]:
    exe = resolve_ffmpeg_executable()
    if not exe:
        return {"available": False, "path": None, "version": None}
    try:
        proc = subprocess.run(
            [exe, "-version"],
            capture_output=True,
            text=True,
            timeout=10,
            shell=False,
            check=False,
        )
        first_line = proc.stdout.splitlines()[0] if proc.stdout else ""
        return {"available": proc.returncode == 0, "path": exe, "version": first_line}
    except Exception as exc:
        return {"available": False, "path": exe, "version": str(exc)}


def build_atempo_filter_chain(speed: float) -> str:
    """Build chained FFmpeg atempo filters for speeds outside [0.5, 2.0]."""
    if speed <= 0:
        raise ValueError("speed must be positive")
    factors: list[float] = []
    remaining = float(speed)
    while remaining > 2.0:
        factors.append(2.0)
        remaining /= 2.0
    while remaining < 0.5:
        factors.append(0.5)
        remaining /= 0.5
    factors.append(remaining)
    return ",".join(f"atempo={f:.6f}" for f in factors)


def validate_post_speed(speed: float) -> tuple[float, list[str]]:
    """Validate FFmpeg post-processing speed multiplier and return (speed, warnings)."""
    val = round(float(speed), 4)
    if val < 0.25 or val > 4.0:
        raise ValueError("生成済み音声の話速倍率は 0.25〜4.00 の範囲で指定してください。")
    if abs(val - 1.0) < 1e-4:
        raise ValueError("話速倍率 1.00x は元の音声と同一のため、変更後の倍率を指定してください。")
    warnings: list[str] = []
    if val < 0.6 or val > 1.8:
        warnings.append(
            f"加工倍率 {val:.2f}x は極端な値のため、音質劣化や不自然な響きが生じる可能性があります。"
        )
    return val, warnings


def compute_expected_duration_ms(source_duration_ms: int, speed: float) -> int:
    """Compute theoretical output duration in ms (source_duration / speed)."""
    if source_duration_ms <= 0 or speed <= 0:
        return 0
    return max(1, int(round(source_duration_ms / float(speed))))


def format_speed_tag(speed: float) -> str:
    """Format speed multiplier as filename-safe tag (e.g. 1.15 -> 'speed115')."""
    pct = int(round(float(speed) * 100.0))
    return f"speed{pct:03d}"


def apply_post_speed_ffmpeg(source_wav: Path, output_wav: Path, speed: float) -> dict[str, Any]:
    """Create a speed-adjusted WAV atomically without modifying the original file."""
    exe = resolve_ffmpeg_executable()
    if not exe:
        raise RuntimeError("FFmpeg が見つかりません。セットアップまたは診断で FFmpeg の導入手順を確認してください。")
    src = Path(source_wav).resolve()
    dst = Path(output_wav).resolve()
    if src == dst:
        raise ValueError("出力ファイルに元の音声ファイルと同じパスは指定できません。")
    if not src.is_file():
        raise FileNotFoundError(f"元の音声ファイルが見つかりません: {src}")

    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dst.with_name(f".{dst.name}.tmp.{os.getpid()}.wav")
    filter_expr = build_atempo_filter_chain(speed)
    cmd = [
        exe,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(src),
        "-filter:a",
        filter_expr,
        str(tmp_path),
    ]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=120,
            shell=False,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"FFmpeg 実行エラー: {proc.stderr.strip()}")
        meta = inspect_wav(tmp_path)
        if not meta["is_valid"]:
            raise RuntimeError("FFmpeg 出力 WAV が不完全です。")
        os.replace(tmp_path, dst)
        meta["file_path"] = str(dst)
        return meta
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


ALLOWED_SAMPLE_RATES = frozenset({24000, 44100, 48000})


def validate_audio_process_params(
    *,
    post_speed: float | None = None,
    gain_db: float | None = None,
    normalize_lufs: float | None = None,
    trim_silence: bool = False,
    trim_threshold_db: float = -45.0,
    pad_start_ms: int = 0,
    pad_end_ms: int = 0,
    target_sample_rate: int | None = None,
) -> tuple[dict[str, Any], list[str]]:
    """Validate unified non-destructive FFmpeg audio processing parameters."""
    warnings: list[str] = []
    norm_speed: float | None = None
    if post_speed is not None:
        val = round(float(post_speed), 4)
        if val < 0.25 or val > 4.0:
            raise ValueError("話速倍率は 0.25〜4.00 の範囲で指定してください。")
        if abs(val - 1.0) >= 1e-4:
            norm_speed = val
            if val < 0.6 or val > 1.8:
                warnings.append(
                    f"加工倍率 {val:.2f}x は極端な値のため、音質劣化が生じる可能性があります。"
                )

    norm_gain: float | None = None
    if gain_db is not None:
        g = round(float(gain_db), 2)
        if g < -24.0 or g > 24.0:
            raise ValueError("ゲインは -24.0〜+24.0 dB の範囲で指定してください。")
        if abs(g) >= 0.05:
            norm_gain = g
            if g > 12.0:
                warnings.append("ゲイン +12 dB 超は音割れ（クリッピング）のリスクがあります。")

    norm_lufs: float | None = None
    if normalize_lufs is not None:
        lufs = round(float(normalize_lufs), 1)
        if lufs < -30.0 or lufs > -6.0:
            raise ValueError("ラウドネス目標は -30.0〜-6.0 LUFS の範囲で指定してください。")
        norm_lufs = lufs

    if norm_gain is not None and norm_lufs is not None:
        raise ValueError("ゲイン指定とラウドネス正規化は同時に指定できません。どちらか一方を選択してください。")

    thresh = round(float(trim_threshold_db), 1)
    if thresh < -70.0 or thresh > -15.0:
        raise ValueError("無音トリムしきい値は -70.0〜-15.0 dB の範囲で指定してください。")

    p_start = int(pad_start_ms)
    p_end = int(pad_end_ms)
    if p_start < 0 or p_start > 5000 or p_end < 0 or p_end > 5000:
        raise ValueError("前後無音パディングは 0〜5000 ms の範囲で指定してください。")

    sr: int | None = None
    if target_sample_rate is not None:
        sr_int = int(target_sample_rate)
        if sr_int not in ALLOWED_SAMPLE_RATES:
            raise ValueError("サンプリングレートは 24000 / 44100 / 48000 Hz から選択してください。")
        sr = sr_int

    has_any = any(
        [
            norm_speed is not None,
            norm_gain is not None,
            norm_lufs is not None,
            bool(trim_silence),
            p_start > 0,
            p_end > 0,
            sr is not None,
        ]
    )
    if not has_any:
        raise ValueError("少なくとも 1 つの加工項目（話速・音量・正規化・無音調整・サンプリングレート）を指定してください。")

    return (
        {
            "post_speed": norm_speed,
            "gain_db": norm_gain,
            "normalize_lufs": norm_lufs,
            "trim_silence": bool(trim_silence),
            "trim_threshold_db": thresh,
            "pad_start_ms": p_start,
            "pad_end_ms": p_end,
            "target_sample_rate": sr,
        },
        warnings,
    )


def format_process_tag(params: dict[str, Any]) -> str:
    """Build concise filename-safe tag describing active audio processing options."""
    parts: list[str] = []
    if params.get("post_speed") is not None:
        parts.append(format_speed_tag(float(params["post_speed"])))
    if params.get("gain_db") is not None:
        g = float(params["gain_db"])
        sign = "p" if g >= 0 else "m"
        parts.append(f"gain{sign}{abs(g):.1f}".replace(".", "_"))
    if params.get("normalize_lufs") is not None:
        parts.append(f"lufs{abs(int(round(float(params['normalize_lufs']))))}")
    if params.get("trim_silence"):
        parts.append("trim")
    if int(params.get("pad_start_ms") or 0) > 0 or int(params.get("pad_end_ms") or 0) > 0:
        parts.append(f"pad{int(params.get('pad_start_ms') or 0)}_{int(params.get('pad_end_ms') or 0)}")
    if params.get("target_sample_rate") is not None:
        sr = int(params["target_sample_rate"])
        parts.append(f"{sr // 1000}k")
    return "_".join(parts) if parts else "proc"


def apply_audio_processing_ffmpeg(
    source_wav: Path,
    output_wav: Path,
    params: dict[str, Any],
) -> dict[str, Any]:
    """Run a single-pass, non-destructive FFmpeg audio pipeline atomically from source_wav."""
    exe = resolve_ffmpeg_executable()
    if not exe:
        raise RuntimeError("FFmpeg が見つかりません。セットアップまたは診断で FFmpeg の導入手順を確認してください。")
    src = Path(source_wav).resolve()
    dst = Path(output_wav).resolve()
    if src == dst:
        raise ValueError("出力ファイルに元の音声ファイルと同じパスは指定できません。")
    if not src.is_file():
        raise FileNotFoundError(f"元の音声ファイルが見つかりません: {src}")

    filters: list[str] = []
    if params.get("trim_silence"):
        thresh = float(params.get("trim_threshold_db", -45.0))
        # Trim leading & trailing silence safely
        filters.append(f"silenceremove=start_periods=1:start_duration=0.02:start_threshold={thresh:.1f}dB")
        filters.append("areverse")
        filters.append(f"silenceremove=start_periods=1:start_duration=0.02:start_threshold={thresh:.1f}dB")
        filters.append("areverse")

    if params.get("post_speed") is not None:
        filters.append(build_atempo_filter_chain(float(params["post_speed"])))

    if params.get("gain_db") is not None:
        filters.append(f"volume={float(params['gain_db']):.2f}dB")
    elif params.get("normalize_lufs") is not None:
        lufs = float(params["normalize_lufs"])
        filters.append(f"loudnorm=I={lufs:.1f}:TP=-1.5:LRA=11")

    pad_start = int(params.get("pad_start_ms") or 0)
    if pad_start > 0:
        filters.append(f"adelay={pad_start}:all=1")

    pad_end = int(params.get("pad_end_ms") or 0)
    if pad_end > 0:
        filters.append(f"apad=pad_dur={pad_end / 1000.0:.3f}")

    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dst.with_name(f".{dst.name}.tmp.{os.getpid()}.wav")
    cmd = [
        exe,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(src),
    ]
    if filters:
        cmd.extend(["-filter:a", ",".join(filters)])
    if params.get("target_sample_rate") is not None:
        cmd.extend(["-ar", str(int(params["target_sample_rate"]))])
    cmd.append(str(tmp_path))

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=120,
            shell=False,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"FFmpeg 実行エラー: {proc.stderr.strip()}")
        meta = inspect_wav(tmp_path)
        if not meta["is_valid"]:
            raise RuntimeError("FFmpeg 出力 WAV が不完全です。")
        os.replace(tmp_path, dst)
        meta["file_path"] = str(dst)
        return meta
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
