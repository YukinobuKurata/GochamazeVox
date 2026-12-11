# GochamazeVox 0.9: run an exported task package with the v5 worker, anywhere (D-44).
#
# Runs with the Python of an Irodori-TTS v5 environment (this PC, Google Colab, another PC).
# Standard library only, ASCII only (Colab reads files with the OS locale). It imports nothing
# from the app; it talks to itts_v5_worker.py (next to this file) over JSON lines, exactly as the
# app does.
#
#   python run_tasks.py --package <unzipped package> --out <folder> --repo <Irodori-TTS folder>
#                       --checkpoint <model.safetensors>
#
# Writes <out>/results.json (rewritten after every chunk, so an interrupted run can continue:
# run the same command again) and one WAV per take, <task_id>_<index>.wav. Progress goes to
# stdout as lines starting with "@@ " followed by JSON. Create <out>/CANCEL to stop.
# Exit code: 0 all done, 2 some tasks failed, 3 canceled, 1 could not run.
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import threading
from pathlib import Path

PACKAGE_SCHEMA = "gochamazevox-task-package"
RESULTS_SCHEMA = "gochamazevox-task-results"
VERSION = 1
STRIDE = 100000  # seed of candidate k = base + k * STRIDE (same as the app)


def say(event, **fields):
    sys.stdout.write("@@ " + json.dumps(dict(event=event, **fields), ensure_ascii=True) + "\n")
    sys.stdout.flush()


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def write_json_atomic(path, data):
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


class Worker:
    def __init__(self, python, script, repo, log_path):
        env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
        self.log = open(log_path, "a", encoding="utf-8")
        self.proc = subprocess.Popen(
            [python, str(script)], cwd=str(repo), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=self.log, env=env, text=True, encoding="utf-8", bufsize=1,
        )
        self.replies = {}
        self.cond = threading.Condition()
        self.next_id = 0
        self.write_lock = threading.Lock()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in self.proc.stdout:
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if msg.get("event") == "reply":
                with self.cond:
                    self.replies[msg.get("id")] = msg
                    self.cond.notify_all()
            elif msg.get("event") in ("step", "stage"):
                say(msg["event"], job_id=msg.get("job_id"), done=msg.get("done"), total=msg.get("total"), stage=msg.get("stage"))

    def send(self, cmd, **params):
        with self.write_lock:  # the cancel watcher writes from another thread
            self.next_id += 1
            rid = f"r{self.next_id}"
            self.proc.stdin.write(json.dumps(dict(id=rid, cmd=cmd, **params), ensure_ascii=False) + "\n")
            self.proc.stdin.flush()
        return rid

    def wait(self, rid):
        with self.cond:
            while rid not in self.replies:
                if self.proc.poll() is not None:
                    raise RuntimeError(f"worker exited with {self.proc.returncode}")
                self.cond.wait(1.0)
            return self.replies.pop(rid)

    def call(self, cmd, **params):
        return self.wait(self.send(cmd, **params))

    def close(self):
        try:
            if self.proc.poll() is None:
                self.call("shutdown")
                self.proc.wait(timeout=60)
        except Exception:  # noqa: BLE001
            self.proc.kill()
        self.log.close()


def main(argv=None):
    ap = argparse.ArgumentParser(description="Run a GochamazeVox task package with the Irodori-TTS v5 worker.")
    ap.add_argument("--package", required=True, help="folder of the unzipped package (task-package.json)")
    ap.add_argument("--out", required=True, help="folder for results.json and the WAV files")
    ap.add_argument("--repo", required=True, help="Irodori-TTS folder (the worker runs there)")
    ap.add_argument("--checkpoint", required=True, help="model.safetensors of the package's model kind")
    ap.add_argument("--worker", default=str(Path(__file__).with_name("itts_v5_worker.py")))
    ap.add_argument("--python", default=sys.executable)
    ap.add_argument("--chunk", type=int, default=4, help="takes per worker call (halved after running out of GPU memory)")
    ap.add_argument("--location", default="external", choices=("external", "colab"))
    args = ap.parse_args(argv)

    pkg_dir = Path(args.package).resolve()
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    package = json.loads((pkg_dir / "task-package.json").read_text(encoding="utf-8"))
    if package.get("schema") != PACKAGE_SCHEMA or package.get("version") != VERSION:
        say("fatal", code="unsupported_package")
        return 1
    results_path = out / "results.json"
    if results_path.is_file():
        results = json.loads(results_path.read_text(encoding="utf-8"))
        if results.get("package_id") != package["package_id"]:
            say("fatal", code="other_package_in_out")
            return 1
    else:
        results = {"schema": RESULTS_SCHEMA, "version": VERSION, "package_id": package["package_id"],
                   "runtime": {}, "results": []}
    by_task = {r["task_id"]: r for r in results["results"]}

    worker = Worker(args.python, args.worker, args.repo, out / "worker.log")
    cancel_file = out / "CANCEL"
    current = {"job": None}
    stop = threading.Event()

    def watch_cancel():
        while not stop.wait(1.0):
            if cancel_file.exists() and current["job"]:
                try:
                    worker.send("cancel", job_id=current["job"])
                except Exception:  # noqa: BLE001
                    pass
                current["job"] = None

    threading.Thread(target=watch_cancel, daemon=True).start()
    failed = False
    try:
        hello = worker.call("hello")
        if not hello.get("ok"):
            say("fatal", code="worker_hello_failed", error=hello.get("error"))
            return 1
        gpu = hello.get("gpu") or {}
        results["runtime"] = {"location": args.location, "gpu_name": gpu.get("name"), "versions": hello.get("versions") or {}}
        precision = "bf16" if package.get("model_kind") == "int8" else "fp32"
        key = {"checkpoint": str(Path(args.checkpoint).resolve()), "model_device": "cuda", "model_precision": precision,
               "codec_device": "cuda", "codec_precision": "fp32"}
        say("loading", gpu=gpu.get("name"))
        loaded = worker.call("load", runtime_key=key)
        if not loaded.get("ok"):
            say("fatal", code="load_failed", error=loaded.get("error"))
            return 1
        say("loaded", seconds=loaded.get("load_seconds"))
        chunk = max(1, int(args.chunk))
        tasks = package["tasks"]
        for number, task in enumerate(tasks, start=1):
            entry = by_task.get(task["task_id"])
            if entry is None:
                entry = {"task_id": task["task_id"], "takes": [], "messages": [], "error": None}
                results["results"].append(entry)
                by_task[task["task_id"]] = entry
            entry["error"] = None
            have = {t["index"] for t in entry["takes"]}
            todo = [i for i in range(task["count"]) if i not in have]
            say("task", task_id=task["task_id"], number=number, of=len(tasks), todo=len(todo))
            request_base = dict(task["request"])
            refs = []
            for f in task["files"]:
                path = pkg_dir / f["archive_path"]
                if f["field"] in ("ref_wav", "ref_wavs"):
                    refs.append(str(path))
                else:
                    request_base[f["field"]] = str(path)
            if len(refs) == 1:
                request_base["ref_wav"] = refs[0]
            elif refs:
                request_base["ref_wavs"] = refs
            while todo:
                if cancel_file.exists():
                    say("canceled")
                    write_json_atomic(results_path, results)
                    return 3
                # Consecutive indices only, so one call's seeds are base, base + STRIDE, ...
                size = 1
                while size < min(chunk, len(todo)) and todo[size] == todo[0] + size:
                    size += 1
                first = todo[0]
                names = [f"{task['task_id']}_{i:03d}.wav" for i in range(first, first + size)]
                paths = [out / n for n in names]
                for p in paths:
                    if p.exists():
                        p.unlink()  # a half-written leftover of an interrupted run (no result entry)
                request = dict(request_base, num_candidates=size,
                               seed=task["base_seed"] + (task["first_index"] + first) * STRIDE)
                current["job"] = task["task_id"]
                reply = worker.call("generate", job_id=task["task_id"], request=request, out_paths=[str(p) for p in paths])
                current["job"] = None
                if not reply.get("ok"):
                    code = (reply.get("error") or {}).get("code")
                    if code == "OOM" and chunk > 1:
                        chunk = max(1, chunk // 2)
                        say("oom", chunk=chunk)
                        continue
                    if code == "CANCELED":
                        say("canceled")
                        write_json_atomic(results_path, results)
                        return 3
                    entry["error"] = reply.get("error")
                    failed = True
                    say("task_failed", task_id=task["task_id"], error=reply.get("error"))
                    break
                for i, (name, take) in enumerate(zip(names, reply.get("takes", []), strict=False)):
                    index = first + i
                    record = {
                        "index": index, "file": name, "sha256": sha256_of(out / name),
                        "duration_sec": take.get("duration_sec"), "sample_rate": take.get("sample_rate"),
                        "seed": take.get("seed"), "head_trim_sec": take.get("head_trim_sec"),
                    }
                    entry["takes"].append(record)
                    say("take", task_id=task["task_id"], index=index, file=name, entry=record)
                entry["messages"] = reply.get("messages", [])
                write_json_atomic(results_path, results)
                todo = todo[size:]
            say("task_done", task_id=task["task_id"])
        write_json_atomic(results_path, results)
        say("done", failed=failed)
        return 2 if failed else 0
    finally:
        stop.set()
        worker.close()


if __name__ == "__main__":
    sys.exit(main())
