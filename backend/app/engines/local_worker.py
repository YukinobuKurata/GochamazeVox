"""Persistent subprocess adapter calling the user's existing Irodori-TTS .venv read-only."""
from __future__ import annotations

import json
import logging
import os
import subprocess
import threading
import uuid
from pathlib import Path
from typing import Any

from app.core.i18n import bi
from app.engines.base import (
    EngineCapabilities,
    EngineSynthesisRequest,
    EngineSynthesisResult,
    GeneratedFileMeta,
)

logger = logging.getLogger(__name__)


class LocalIrodoriWorkerError(RuntimeError):
    """Raised when the local Irodori worker fails to start or synthesize."""


class LocalIrodoriWorkerAdapter:
    """Manages a single resident Irodori-TTS worker subprocess (zero modification to Irodori-TTS)."""

    def __init__(
        self,
        *,
        irodori_python_path: str,
        irodori_tts_dir: str,
        worker_script_path: Path,
        startup_timeout_sec: float = 60.0,
        command_timeout_sec: float = 600.0,
    ) -> None:
        self.irodori_python_path = irodori_python_path
        self.irodori_tts_dir = irodori_tts_dir
        self.worker_script_path = Path(worker_script_path).resolve()
        self.startup_timeout_sec = startup_timeout_sec
        self.command_timeout_sec = command_timeout_sec
        self._rpc_lock = threading.RLock()
        self._state_lock = threading.Lock()
        self._proc: subprocess.Popen[str] | None = None
        self._ready_info: dict[str, Any] = {}
        self._last_vram: dict[str, Any] = {}
        self._loaded_model: str | None = None
        self._stderr_lines: list[str] = []
        self._stderr_thread: threading.Thread | None = None

    @property
    def is_mock(self) -> bool:
        return False

    def configure(self, *, irodori_python_path: str, irodori_tts_dir: str) -> None:
        with self._rpc_lock:
            with self._state_lock:
                changed = (
                    irodori_python_path != self.irodori_python_path
                    or irodori_tts_dir != self.irodori_tts_dir
                )
                self.irodori_python_path = irodori_python_path
                self.irodori_tts_dir = irodori_tts_dir
                has_proc = self._proc is not None
            if changed and has_proc:
                self.shutdown()

    def _drain_stderr(self, stream: Any) -> None:
        try:
            for line in stream:
                cleaned = line.rstrip()
                if cleaned:
                    self._stderr_lines.append(cleaned)
                    if len(self._stderr_lines) > 80:
                        self._stderr_lines = self._stderr_lines[-80:]
        except Exception:
            pass

    def _is_alive(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def _ensure_started(self) -> None:
        if self._is_alive():
            return
        py = Path(self.irodori_python_path).expanduser()
        irodori = Path(self.irodori_tts_dir).expanduser()
        if not py.is_file():
            raise LocalIrodoriWorkerError(
                bi(
                    f"Irodori-TTS 用の Python 実行ファイルが見つかりません: {py}",
                    f"Irodori-TTS Python executable not found: {py}",
                )
            )
        if not irodori.is_dir():
            raise LocalIrodoriWorkerError(
                bi(
                    f"Irodori-TTS ディレクトリが見つかりません: {irodori}",
                    f"Irodori-TTS directory not found: {irodori}",
                )
            )
        if not self.worker_script_path.is_file():
            raise LocalIrodoriWorkerError(
                bi(
                    f"ワーカースクリプトが見つかりません: {self.worker_script_path}",
                    f"Worker script not found: {self.worker_script_path}",
                )
            )

        self._stderr_lines.clear()
        cmd = [
            str(py),
            "-X",
            "utf8",
            "-u",
            str(self.worker_script_path),
            "--irodori-dir",
            str(irodori),
        ]
        child_env = os.environ.copy()
        child_env["PYTHONUTF8"] = "1"
        child_env["PYTHONIOENCODING"] = "utf-8"
        logger.info("Starting resident Irodori-TTS worker: %s", cmd)
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            shell=False,
            env=child_env,
        )
        with self._state_lock:
            self._proc = proc
        assert proc.stderr is not None
        self._stderr_thread = threading.Thread(
            target=self._drain_stderr, args=(proc.stderr,), daemon=True
        )
        self._stderr_thread.start()

        ready_line = self._read_line_with_timeout(self.startup_timeout_sec)
        if not ready_line:
            stderr_tail = "\n".join(self._stderr_lines[-15:])
            self._force_kill()
            raise LocalIrodoriWorkerError(
                bi(
                    f"Irodori-TTS ワーカーの起動に失敗しました。\n{stderr_tail}",
                    f"Failed to start Irodori-TTS worker.\n{stderr_tail}",
                )
            )
        payload = json.loads(ready_line)
        if payload.get("event") != "ready":
            self._force_kill()
            raise LocalIrodoriWorkerError(
                bi(
                    f"Irodori-TTS ワーカーの初期化エラー: {payload.get('error', payload)}",
                    f"Irodori-TTS worker initialization error: {payload.get('error', payload)}",
                )
            )
        with self._state_lock:
            self._ready_info = payload
            self._last_vram = payload.get("vram", {})

    def _read_line_with_timeout(self, timeout_sec: float) -> str | None:
        assert self._proc is not None and self._proc.stdout is not None
        result: list[str | None] = [None]

        def _reader() -> None:
            try:
                assert self._proc is not None and self._proc.stdout is not None
                result[0] = self._proc.stdout.readline()
            except Exception:
                result[0] = None

        t = threading.Thread(target=_reader, daemon=True)
        t.start()
        t.join(timeout=timeout_sec)
        if t.is_alive():
            self._force_kill()
            raise LocalIrodoriWorkerError(
                bi(
                    f"Irodori-TTS ワーカーの応答がタイムアウトしました（{timeout_sec}秒）。",
                    f"Irodori-TTS worker timed out ({timeout_sec}s).",
                )
            )
        return result[0]

    def _call(self, cmd: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        with self._rpc_lock:
            self._ensure_started()
            assert self._proc is not None and self._proc.stdin is not None
            req_id = uuid.uuid4().hex
            wire = json.dumps(
                {"id": req_id, "cmd": cmd, "params": params or {}},
                ensure_ascii=True,
                separators=(",", ":"),
            )
            try:
                self._proc.stdin.write(wire + "\n")
                self._proc.stdin.flush()
            except OSError as exc:
                self._force_kill()
                raise LocalIrodoriWorkerError(
                    bi(
                        f"Irodori-TTS ワーカーへの送信に失敗しました: {exc}",
                        f"Failed to send command to Irodori-TTS worker: {exc}",
                    )
                ) from exc

            line = self._read_line_with_timeout(self.command_timeout_sec)
            if not line:
                stderr_tail = "\n".join(self._stderr_lines[-20:])
                self._force_kill()
                raise LocalIrodoriWorkerError(
                    bi(
                        f"Irodori-TTS ワーカーが予期せず終了しました。\n{stderr_tail}",
                        f"Irodori-TTS worker exited unexpectedly.\n{stderr_tail}",
                    )
                )
            resp = json.loads(line)
            if not resp.get("ok"):
                err = resp.get("error", "Unknown worker error")
                tb = resp.get("traceback")
                if tb:
                    logger.error("Irodori-TTS worker error (%s):\n%s", cmd, tb)
                raise LocalIrodoriWorkerError(err)
            return resp.get("result") or {}

    def _force_kill(self) -> None:
        with self._state_lock:
            proc = self._proc
            self._proc = None
            self._loaded_model = None
        if proc is not None:
            try:
                proc.terminate()
                proc.wait(timeout=5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass

    def probe(self) -> dict[str, Any]:
        res = self._call("probe")
        loaded_spec = res.get("loaded_spec") or {}
        with self._state_lock:
            self._last_vram = res.get("vram", self._last_vram)
            self._loaded_model = loaded_spec.get("base_model")
        return res

    def status(self) -> dict[str, Any]:
        with self._state_lock:
            proc = self._proc
            loaded_model = self._loaded_model
            last_vram = dict(self._last_vram)
            ready_info = dict(self._ready_info)
            py_path = self.irodori_python_path
            tts_dir = self.irodori_tts_dir

        alive = proc is not None and proc.poll() is None
        py_exists = bool(py_path and Path(py_path).is_file())
        dir_exists = bool(tts_dir and Path(tts_dir).is_dir())
        return {
            "adapter": "local_worker",
            "is_mock": False,
            "configured": py_exists and dir_exists,
            "irodori_python_exists": py_exists,
            "irodori_dir_exists": dir_exists,
            "worker_running": alive,
            "loaded_model": loaded_model if alive else None,
            "vram": last_vram if alive else {},
            "python": ready_info.get("python"),
            "torch": ready_info.get("torch"),
            "cuda": ready_info.get("cuda"),
            "has_length_check": bool(ready_info.get("has_length_check", False)),
        }

    def capabilities(self) -> EngineCapabilities:
        has_lc = bool(self._ready_info.get("has_length_check", False))
        notes = []
        if not has_lc:
            notes.append(
                bi(
                    "現在のローカル Irodori-TTS 環境には length_check モジュールが含まれていないため無効化されます。",
                    "Disabled because the local Irodori-TTS environment does not include the length_check module.",
                )
            )
        return EngineCapabilities(
            adapter_name="local_worker",
            is_mock=False,
            supports_model_switching=True,
            supports_dynamic_lora=True,
            supports_lora_scale=False,
            supports_speaker_inversion=True,
            supports_multi_ref=True,
            supports_caption=True,
            supports_duration_scale=True,
            supports_seconds=True,
            supports_multi_candidate=True,
            supports_length_check=has_lc,
            supports_speaker_uncond_mode=True,
            notes=notes,
        )

    def synthesize(self, request: EngineSynthesisRequest) -> EngineSynthesisResult:
        payload = {
            "text": request.text,
            "base_model": request.base_model,
            "model_precision": request.model_precision,
            "model_device": request.model_device,
            "codec_device": request.codec_device,
            "codec_precision": request.codec_precision,
            "caption": request.caption,
            "ref_wav": request.ref_wav,
            "ref_wavs": request.ref_wavs,
            "ref_latent": request.ref_latent,
            "ref_latents": request.ref_latents,
            "ref_embed": request.ref_embed,
            "no_ref": request.no_ref,
            "lora_adapter": request.lora_adapter,
            "duration_scale": request.duration_scale,
            "seconds": request.seconds,
            "num_candidates": request.num_candidates,
            "num_steps": request.num_steps,
            "cfg_scale_text": request.cfg_scale_text,
            "cfg_scale_caption": request.cfg_scale_caption,
            "cfg_scale_speaker": request.cfg_scale_speaker,
            "cfg_guidance_mode": request.cfg_guidance_mode,
            "t_schedule_mode": request.t_schedule_mode,
            "sway_coeff": request.sway_coeff,
            "trim_tail": request.trim_tail,
            "speaker_uncond_mode": request.speaker_uncond_mode,
            "seed": request.seed,
            "output_paths": [str(p) for p in request.output_paths],
        }
        res = self._call("synthesize", payload)
        vram_dict = dict(res.get("vram", {}))
        with self._state_lock:
            self._loaded_model = request.base_model
            self._last_vram = vram_dict
        files = [GeneratedFileMeta(**f) for f in res["files"]]
        return EngineSynthesisResult(
            files=files,
            used_seed=int(res["used_seed"]),
            sample_rate=int(res["sample_rate"]),
            elapsed_sec=float(res["elapsed_sec"]),
            engine_name="local_worker",
            is_mock=False,
            messages=list(res.get("messages", [])),
            vram=vram_dict,
            model_capabilities=dict(res.get("model_capabilities", {})),
        )

    def unload_model(self) -> dict[str, Any]:
        with self._rpc_lock:
            if not self._is_alive():
                return {"unloaded": True, "worker_running": False}
            res = self._call("unload_model")
            vram_dict = dict(res.get("vram", {}))
            with self._state_lock:
                self._loaded_model = None
                self._last_vram = vram_dict
            return {"unloaded": True, "vram": vram_dict}

    def shutdown(self) -> None:
        with self._rpc_lock:
            if not self._is_alive():
                with self._state_lock:
                    self._proc = None
                    self._loaded_model = None
                return
            try:
                self._call("shutdown")
            except Exception:
                pass
            finally:
                self._force_kill()
