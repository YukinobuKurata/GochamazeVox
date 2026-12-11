"""A stand-in for backend/worker/itts_v5_worker.py, for automated tests only.

It speaks the same protocol and writes short sine-wave WAV files with the standard library.
It is never selectable from settings or the screen (AGENTS.md rule 3). Behaviour switches,
read from the environment:
  FAKE_WORKER_OOM_ABOVE=N   a generate call with more than N candidates fails with OOM
  FAKE_WORKER_STEP_DELAY=S  seconds per sampling step (default 0.002)
  text containing "CRASH"   the process exits in the middle of generate
  text containing "TOOLONG" TOKEN_LIMIT
"""
from __future__ import annotations

import json
import math
import os
import struct
import sys
import threading
import time
import wave
from pathlib import Path

SAMPLE_RATE = 48000
STEPS = 10
_lock = threading.Lock()
_cancel: set[str] = set()
_loaded: dict | None = None


def emit(message: dict) -> None:
    with _lock:
        sys.stdout.write(json.dumps(message, ensure_ascii=False) + "\n")
        sys.stdout.flush()


def write_wav(path: Path, seed: int, seconds: float) -> None:
    frames = bytearray()
    head = int(SAMPLE_RATE * 0.1)
    total = int(SAMPLE_RATE * seconds)
    freq = 200 + seed % 300
    for i in range(total):
        value = 0 if i < head else int(8000 * math.sin(2 * math.pi * freq * i / SAMPLE_RATE))
        frames += struct.pack("<h", value)
    part = path.with_name(path.stem + ".part.wav")  # the extension tells the writer the format
    with wave.open(str(part), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(bytes(frames))
    os.replace(part, path)


def generate(msg: dict) -> dict:
    req = msg.get("request") or {}
    job_id = str(msg.get("job_id") or "")
    count = int(req.get("num_candidates", 1))
    paths = [Path(p) for p in msg.get("out_paths") or []]
    if _loaded is None:
        return {"ok": False, "error": {"code": "MODEL_NOT_LOADED", "detail": "", "params": {}}}
    if len(paths) != count or req.get("seed") is None:
        return {"ok": False, "error": {"code": "BAD_REQUEST", "detail": "", "params": {}}}
    oom_above = os.environ.get("FAKE_WORKER_OOM_ABOVE")
    if oom_above and count > int(oom_above):
        return {"ok": False, "error": {"code": "OOM", "detail": "fake", "params": {}}}
    text = str(req.get("text", ""))
    if "TOOLONG" in text:
        return {"ok": False, "error": {"code": "TOKEN_LIMIT", "detail": "text: 2000 > 1024",
                                       "params": {"field": "text", "tokens": 2000, "limit": 1024}}}
    for path in paths:
        if path.exists():
            return {"ok": False, "error": {"code": "FILE_EXISTS", "detail": str(path), "params": {}}}
    delay = float(os.environ.get("FAKE_WORKER_STEP_DELAY", "0.002"))
    emit({"event": "stage", "job_id": job_id, "stage": "sampling"})
    for step in range(STEPS + 1):
        if job_id in _cancel:
            _cancel.discard(job_id)
            return {"ok": False, "error": {"code": "CANCELED", "detail": "", "params": {}}}
        if "CRASH" in text and step == 3:
            os._exit(3)
        emit({"event": "step", "job_id": job_id, "done": step, "total": STEPS})
        time.sleep(delay)
    seconds = 0.4 / float(req.get("duration_scale", 1.0))
    takes = []
    for index, path in enumerate(paths):
        seed = int(req["seed"]) + index * 100000
        path.parent.mkdir(parents=True, exist_ok=True)
        write_wav(path, seed, seconds)
        takes.append({"path": str(path), "duration_sec": round(seconds, 3), "sample_rate": SAMPLE_RATE,
                      "seed": seed, "head_trim_sec": 0.0})
    return {"ok": True, "job_id": job_id, "takes": takes, "messages": ["info: fake worker"]}


def handle(msg: dict) -> dict:
    global _loaded
    cmd = msg.get("cmd")
    if cmd == "hello":
        return {"ok": True, "protocol": 1, "versions": {"python": "fake", "torch": "fake", "cuda": None,
                "irodori_commit": "fake"}, "gpu": None}
    if cmd == "probe_env":
        return {"ok": True, "models": {}, "codec_cached": True, "watermark_cached": True, "hf_offline": True}
    if cmd == "load":
        same = _loaded == msg.get("runtime_key")
        _loaded = msg.get("runtime_key")
        return {"ok": True, "loaded": not same, "load_seconds": 0.0}
    if cmd == "unload":
        _loaded = None
        return {"ok": True, "vram": {}}
    if cmd == "generate":
        return generate(msg)
    return {"ok": False, "error": {"code": "BAD_REQUEST", "detail": str(cmd), "params": {}}}


def main() -> None:
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    busy = threading.Lock()
    for raw in sys.stdin:
        if not raw.strip():
            continue
        msg = json.loads(raw)
        cmd = msg.get("cmd")
        if cmd == "cancel":
            _cancel.add(str(msg.get("job_id") or ""))
            emit({"event": "reply", "id": msg.get("id"), "ok": True})
            continue
        if cmd == "shutdown":
            emit({"event": "reply", "id": msg.get("id"), "ok": True})
            return

        def run(m: dict = msg) -> None:
            try:
                reply = handle(m)
            except Exception as exc:  # noqa: BLE001 - always answer
                reply = {"ok": False, "error": {"code": "WORKER_ERROR", "detail": repr(exc), "params": {}}}
            try:
                emit({"event": "reply", "id": m.get("id"), **reply})
            finally:
                busy.release()

        busy.acquire()
        threading.Thread(target=run, daemon=True).start()


if __name__ == "__main__":
    main()
