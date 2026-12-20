"""GochamazeVox 0.9 inference worker for Irodori-TTS v5 (docs/ARCHITECTURE.md chapter 3).

Runs with the Python of the Irodori-TTS v5 environment, working directory = the v5 folder.
It imports nothing from this app. Protocol: one JSON object per line.

  backend -> worker   {"id": "...", "cmd": "hello" | "probe_env" | "load" | "generate" |
                       "cancel" | "unload" | "shutdown", ...}
  worker -> backend   {"event": "reply", "id": "...", "ok": true, ...}
                      {"event": "reply", "id": "...", "ok": false, "error": {"code", "detail"}}
                      {"event": "step" | "stage" | "log", "job_id": "...", ...}

stdout carries the protocol only. Everything that v5, torch or Python prints goes to stderr,
which the backend writes to its log.

Only fields of the verified v5 API (main 8761685) are used: RuntimeKey and SamplingRequest.
Unknown fields are refused, never dropped.
"""

from __future__ import annotations

import dataclasses
import json
import os
import platform
import sys
import threading
import time
import traceback
from pathlib import Path
from typing import Any

PROTOCOL_VERSION = 1
STEP_EVENT_INTERVAL = 0.2  # seconds: at most about five step events per second
HEAD_TRIM_WINDOW = 0.010  # seconds
HEAD_TRIM_THRESHOLD_DBFS = -50.0  # very low: a soft first syllable stays (decision 7-9)
HEAD_TRIM_PREROLL = 0.060  # seconds kept before the first sound
CODEC_REPO = "Aratako/Semantic-DACVAE-Japanese-32dim"
WATERMARK_REPO = "sony/silentcipher"

# --- keep stdout for the protocol --------------------------------------------------------------
_protocol_out = os.fdopen(os.dup(1), "w", encoding="utf-8", newline="\n")
os.dup2(2, 1)  # C-level writes to fd 1 now go to stderr
sys.stdout = sys.stderr
_out_lock = threading.Lock()


def emit(message: dict[str, Any]) -> None:
    line = json.dumps(message, ensure_ascii=False)
    with _out_lock:
        _protocol_out.write(line + "\n")
        _protocol_out.flush()


class WorkerError(Exception):
    def __init__(self, code: str, detail: str = "", **params: Any) -> None:
        super().__init__(detail or code)
        self.code = code
        self.detail = detail
        self.params = params


class Canceled(Exception):
    pass


def _git_commit(folder: Path) -> str | None:
    head = folder / ".git" / "HEAD"
    try:
        ref = head.read_text(encoding="utf-8").strip()
        if ref.startswith("ref: "):
            ref_path = folder / ".git" / ref[5:]
            if ref_path.is_file():
                return ref_path.read_text(encoding="utf-8").strip()
            packed = folder / ".git" / "packed-refs"
            for line in packed.read_text(encoding="utf-8").splitlines():
                if line.endswith(" " + ref[5:]):
                    return line.split(" ", 1)[0]
            return None
        return ref
    except OSError:
        return None


def _hf_cached(repo: str) -> bool:
    # A failed download can leave an empty repository directory. Resolve
    # the actual files offline using the worker's configured cache.
    from huggingface_hub import try_to_load_from_cache

    files = ["weights.pth"] if repo == CODEC_REPO else [
        "44_1_khz/73999_iteration/" + name for name in ("hparams.yaml", "enc_c.ckpt", "dec_m_0.ckpt", "dec_c.ckpt")
    ]
    return all(isinstance(try_to_load_from_cache(repo, name), str) for name in files)


PDD4 = "--pdd4" in sys.argv


class Worker:
    def __init__(self) -> None:
        self.runtime = None
        self.runtime_key: dict[str, Any] | None = None
        self.cancel_job: str | None = None
        self.busy = threading.Lock()

    # ------------------------------------------------------------------------- commands
    def hello(self, _: dict[str, Any]) -> dict[str, Any]:
        import torch

        gpu = None
        if torch.cuda.is_available():
            props = torch.cuda.get_device_properties(0)
            gpu = {"name": props.name, "total_mib": round(props.total_memory / 2**20)}
        return {
            "protocol": PROTOCOL_VERSION,
            "versions": {
                "python": platform.python_version(),
                "torch": torch.__version__,
                "cuda": torch.version.cuda,
                "irodori_commit": _git_commit(Path.cwd()),
            },
            "gpu": gpu,
        }

    def probe_env(self, msg: dict[str, Any]) -> dict[str, Any]:
        from irodori_tts.checkpoint import find_bundled_tokenizer

        models = {}
        for kind, path in (msg.get("checkpoints") or {}).items():
            if not path:
                models[kind] = {"configured": False}
                continue
            checkpoint = Path(path)
            tokenizer = find_bundled_tokenizer(checkpoint, search_parent_dir=True)
            models[kind] = {
                "configured": True,
                "exists": checkpoint.is_file(),
                "tokenizer": str(tokenizer) if tokenizer else None,
            }
        if PDD4:
            from pdd4 import valid_weights

        return {
            "pdd4_weights": PDD4 and valid_weights(Path(msg["checkpoints"]["pdd4"])),
            "models": models,
            "codec_cached": _hf_cached(CODEC_REPO),
            "watermark_cached": _hf_cached(WATERMARK_REPO),
            "hf_offline": os.environ.get("HF_HUB_OFFLINE") == "1",
        }

    def load(self, msg: dict[str, Any]) -> dict[str, Any]:
        from irodori_tts.inference_runtime import InferenceRuntime, RuntimeKey

        key_fields = msg.get("runtime_key") or {}
        allowed = {f.name for f in dataclasses.fields(RuntimeKey)}
        unknown = sorted(set(key_fields) - allowed)
        if unknown:
            raise WorkerError("BAD_REQUEST", f"unknown RuntimeKey fields: {unknown}")
        if self.runtime is not None and self.runtime_key == key_fields:
            return {"loaded": False, "load_seconds": 0.0}
        checkpoint = Path(str(key_fields.get("checkpoint", "")))
        if not checkpoint.is_file():
            raise WorkerError("MODEL_NOT_FOUND", str(checkpoint))
        if PDD4:
            from irodori_tts.checkpoint import find_bundled_tokenizer
            from pdd4 import valid_weights

            tokenizer = find_bundled_tokenizer(checkpoint, search_parent_dir=True)
            if not tokenizer or not (Path(tokenizer) / "tokenizer.json").is_file() or not valid_weights(checkpoint):
                raise WorkerError("PDD4_WEIGHTS")
        self._unload()
        started = time.perf_counter()
        try:
            self.runtime = InferenceRuntime.from_key(RuntimeKey(**key_fields))
            if PDD4 and (not self.runtime.watermarker.ready or self.runtime.codec.sample_rate != 48000):
                self._unload()
                raise WorkerError("PDD4_CODEC")
        except WorkerError:
            raise
        except Exception as exc:  # noqa: BLE001 - reported with its class name
            self._unload()
            raise _classify(exc, loading=True) from exc
        self.runtime_key = dict(key_fields)
        return {"loaded": True, "load_seconds": round(time.perf_counter() - started, 3)}

    def unload(self, _: dict[str, Any]) -> dict[str, Any]:
        self._unload()
        return {"vram": _vram()}

    def generate(self, msg: dict[str, Any]) -> dict[str, Any]:
        from irodori_tts.inference_runtime import SamplingRequest, save_wav

        job_id = str(msg.get("job_id") or "")
        if self.runtime is None:
            raise WorkerError("MODEL_NOT_LOADED")
        fields = dict(msg.get("request") or {})
        allowed = {f.name for f in dataclasses.fields(SamplingRequest)}
        unknown = sorted(set(fields) - allowed)
        if unknown:
            raise WorkerError("BAD_REQUEST", f"unknown SamplingRequest fields: {unknown}")
        out_paths = [Path(p) for p in msg.get("out_paths") or []]
        count = int(fields.get("num_candidates", 1))
        if len(out_paths) != count or fields.get("seed") is None:
            raise WorkerError("BAD_REQUEST", "one output path per candidate and a seed are required")
        for path in out_paths:
            if path.exists():
                raise WorkerError("FILE_EXISTS", str(path))
        if PDD4 and (fields.get("num_steps") != 4 or fields.get("ref_embed") or fields.get("lora_adapter")):
            raise WorkerError("BAD_REQUEST", "Unsupported PDD request")
        req = SamplingRequest(**fields)
        self._check_tokens(req)
        emit({"event": "stage", "job_id": job_id, "stage": "sampling"})
        last_sent = [0.0]

        def on_step(done: int, total: int) -> None:
            if self.cancel_job == job_id:
                raise Canceled()
            now = time.monotonic()
            if PDD4 or done >= total or now - last_sent[0] >= STEP_EVENT_INTERVAL:
                last_sent[0] = now
                emit({"event": "step", "job_id": job_id, "done": done, "total": total})

        try:
            result = self.runtime.synthesize(req, log_fn=_log_line, step_callback=on_step)
        except Canceled:
            raise WorkerError("CANCELED") from None
        except Exception as exc:  # noqa: BLE001
            raise _classify(exc) from exc

        if self.cancel_job == job_id:
            raise WorkerError("CANCELED")
        emit({"event": "stage", "job_id": job_id, "stage": "writing"})
        takes = []
        for index, (audio, path) in enumerate(zip(result.audios, out_paths, strict=True)):
            audio, trimmed = _trim_head(audio, result.sample_rate)
            if path.exists():
                raise WorkerError("FILE_EXISTS", str(path))
            part = path.with_name(path.stem + ".part.wav")  # the extension tells the writer the format
            save_wav(part, audio, result.sample_rate)
            os.replace(part, path)
            takes.append(
                {
                    "path": str(path),
                    "duration_sec": round(audio.shape[-1] / float(result.sample_rate), 3),
                    "sample_rate": int(result.sample_rate),
                    "seed": int(result.used_seed) + index * 100000,
                    "head_trim_sec": round(trimmed, 3),
                }
            )
        return {"job_id": job_id, "takes": takes, "messages": list(result.messages)}

    # ---------------------------------------------------------------------------- helpers
    def _unload(self) -> None:
        runtime, self.runtime, self.runtime_key = self.runtime, None, None
        if runtime is not None:
            runtime.unload()

    def _check_tokens(self, req: Any) -> None:
        """Decision 18-5: refuse what v5 would refuse, before sampling, with the counts."""
        from irodori_tts.request import conditioning_text, resolve_text, resolve_token_limits

        runtime = self.runtime
        try:
            normalized = resolve_text(req)
        except ValueError as exc:
            raise WorkerError("EMPTY_TEXT", str(exc)) from exc
        text_limit, voice_limit, style_limit = resolve_token_limits(
            req,
            default_text=runtime.defaults.max_text_len,
            default_voice=runtime.defaults.max_voice_len,
            default_style=runtime.defaults.max_style_len,
        )
        checks = [("text", runtime.tokenizer, conditioning_text(req, normalized), text_limit)]
        if (req.voice_caption or "").strip():
            checks.append(("voice_caption", runtime.caption_tokenizer, req.voice_caption, voice_limit))
        if (req.style_caption or "").strip():
            checks.append(("style_caption", runtime.caption_tokenizer, req.style_caption, style_limit))
        for name, tokenizer, text, limit in checks:
            tokens = int(tokenizer.encode(text).numel())
            if tokens > limit:
                raise WorkerError("TOKEN_LIMIT", f"{name}: {tokens} > {limit}", field=name, tokens=tokens, limit=limit)


def _trim_head(audio: Any, sample_rate: int) -> tuple[Any, float]:
    """Cut silence before the first sound, keeping a short pre-roll. The threshold is far below
    speech, so a soft or low first syllable is kept (decision 7-9)."""
    import torch

    window = max(1, int(sample_rate * HEAD_TRIM_WINDOW))
    mono = audio.float().mean(dim=0) if audio.ndim > 1 else audio.float()
    usable = (mono.shape[-1] // window) * window
    if usable == 0:
        return audio, 0.0
    rms = mono[:usable].reshape(-1, window).pow(2).mean(dim=1).sqrt()
    threshold = 10 ** (HEAD_TRIM_THRESHOLD_DBFS / 20)
    loud = torch.nonzero(rms > threshold)
    if loud.numel() == 0:
        return audio, 0.0
    start = max(0, int(loud[0].item()) * window - int(sample_rate * HEAD_TRIM_PREROLL))
    if start == 0:
        return audio, 0.0
    return audio[..., start:], start / float(sample_rate)


def _classify(exc: BaseException, *, loading: bool = False) -> WorkerError:
    import torch

    if isinstance(exc, WorkerError):
        return exc
    if isinstance(exc, torch.cuda.OutOfMemoryError):
        torch.cuda.empty_cache()
        return WorkerError("OOM", str(exc).splitlines()[0] if str(exc) else "")
    text = f"{type(exc).__name__}: {exc}"
    if isinstance(exc, FileNotFoundError):
        if "LoRA" in str(exc):
            return WorkerError("LORA_NOT_FOUND", text)
        if loading:
            if CODEC_REPO in text or WATERMARK_REPO in text:
                return WorkerError("AUX_MODEL_NOT_FOUND", text)
            return WorkerError("MODEL_NOT_FOUND", text)
        return WorkerError("REF_NOT_FOUND", text)
    if "tokens outside" in str(exc):
        return WorkerError("TOKEN_LIMIT", text)
    if "LoRA" in str(exc) or "adapter" in str(exc):
        return WorkerError("LORA_INCOMPATIBLE", text)
    return WorkerError("GENERATION_FAILED", text)


def _vram() -> dict[str, Any]:
    try:
        import torch

        if not torch.cuda.is_available():
            return {}
        return {
            "allocated_mib": round(torch.cuda.memory_allocated() / 2**20, 1),
            "reserved_mib": round(torch.cuda.memory_reserved() / 2**20, 1),
        }
    except Exception:  # noqa: BLE001
        return {}


def _log_line(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def main() -> None:
    # Commands come from a private copy of stdin (UTF-8: paths may contain Japanese). Libraries get
    # an empty stdin: on Windows, a library touching sys.stdin while this thread waits on it hangs.
    commands = os.fdopen(os.dup(0), "r", encoding="utf-8")
    null_in = open(os.devnull, encoding="utf-8")  # noqa: SIM115 - kept open for the process
    os.dup2(null_in.fileno(), 0)
    sys.stdin = null_in
    # The working directory is the v5 folder; irodori_tts is imported from there.
    sys.path.insert(0, str(Path.cwd()))
    # Import torch and v5 here, before reading stdin. On Windows, importing them in a command
    # thread while this thread is blocked reading stdin hangs.
    import irodori_tts.inference_runtime  # noqa: F401
    import irodori_tts.request  # noqa: F401
    import torch  # noqa: F401
    if PDD4:
        from pdd4 import install

        install(_git_commit(Path.cwd()))
    worker = Worker()
    long_commands = {"load", "generate", "unload", "hello", "probe_env"}

    def run(msg: dict[str, Any]) -> None:
        cmd = msg.get("cmd")
        try:
            reply = getattr(worker, cmd)(msg)
            emit({"event": "reply", "id": msg.get("id"), "ok": True, **reply})
        except WorkerError as exc:
            emit({"event": "reply", "id": msg.get("id"), "ok": False,
                  "error": {"code": exc.code, "detail": exc.detail, "params": exc.params}})
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            emit({"event": "reply", "id": msg.get("id"), "ok": False,
                  "error": {"code": "WORKER_ERROR", "detail": f"{type(exc).__name__}: {exc}", "params": {}}})
        finally:
            worker.busy.release()

    for raw in commands:
        raw = raw.strip()
        if not raw:
            continue
        try:
            msg = json.loads(raw)
        except ValueError:
            emit({"event": "log", "message": "invalid JSON line"})
            continue
        cmd = msg.get("cmd")
        if cmd == "cancel":
            worker.cancel_job = str(msg.get("job_id") or "")
            emit({"event": "reply", "id": msg.get("id"), "ok": True})
        elif cmd == "shutdown":
            emit({"event": "reply", "id": msg.get("id"), "ok": True})
            break
        elif cmd in long_commands:
            if not worker.busy.acquire(blocking=False):
                emit({"event": "reply", "id": msg.get("id"), "ok": False,
                      "error": {"code": "BUSY", "detail": "", "params": {}}})
                continue
            threading.Thread(target=run, args=(msg,), daemon=True).start()
        else:
            emit({"event": "reply", "id": msg.get("id"), "ok": False,
                  "error": {"code": "BAD_REQUEST", "detail": f"unknown cmd {cmd!r}", "params": {}}})
    worker._unload()


if __name__ == "__main__":
    main()
