# GochamazeVox: unpack a task package on Colab and start run_tasks.py in the background.
# ASCII only. Runs inside the Colab kernel; the process is kept in _GV_RUNS for poll.py.
import os
import subprocess
import sys
import time
import zipfile

CONF = {}  # replaced
run_dir = os.path.join(CONF["root"], "runs", CONF["run_id"])
pkg_dir = os.path.join(run_dir, "pkg")
out_dir = os.path.join(run_dir, "out")
os.makedirs(out_dir, exist_ok=True)
with open(os.path.join(CONF["root"], "heartbeat"), "w") as f:
    f.write(str(time.time()))
with zipfile.ZipFile(CONF["package"]) as zf:
    for name in zf.namelist():
        target = os.path.realpath(os.path.join(pkg_dir, name))
        if not target.startswith(os.path.realpath(pkg_dir) + os.sep):
            raise SystemExit("unsafe name in package: " + name)
    zf.extractall(pkg_dir)
log = open(os.path.join(run_dir, "progress.log"), "ab")
proc = subprocess.Popen(
    [sys.executable, "-u", os.path.join(pkg_dir, "worker", "run_tasks.py"), "--package", pkg_dir, "--out", out_dir,
     "--repo", CONF["repo"], "--checkpoint", CONF["checkpoint"], "--chunk", str(CONF["chunk"]), "--location", "colab"],
    stdout=log, stderr=subprocess.STDOUT, cwd=pkg_dir,
)
runs = globals().setdefault("_GV_RUNS", {})
runs[CONF["run_id"]] = proc
print("started", proc.pid, flush=True)
print(CONF["sentinel"])
