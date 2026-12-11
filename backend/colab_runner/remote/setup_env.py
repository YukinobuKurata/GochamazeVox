# GochamazeVox: prepare a Colab runtime for the v5 worker. ASCII only.
# Runs inside the Colab kernel through `colab exec`. CONF is filled in by this PC.
# 1. Arms a watchdog thread: when this PC stops touching the heartbeat file for
#    CONF["watchdog_sec"] seconds, the runtime unassigns itself (no GPU left rented).
# 2. Gets Irodori-TTS at the verified commit, the missing packages and the model.
import json
import os
import subprocess
import sys
import threading
import time

CONF = {}  # replaced
print("@@ " + json.dumps({"event": "setup_start"}), flush=True)
ROOT = CONF["root"]
os.makedirs(os.path.join(ROOT, "runs"), exist_ok=True)
HEARTBEAT = os.path.join(ROOT, "heartbeat")


def say(event, **fields):
    print("@@ " + json.dumps(dict(event=event, **fields)), flush=True)


def touch():
    with open(HEARTBEAT, "w") as f:
        f.write(str(time.time()))


def watchdog(limit):
    while True:
        time.sleep(15)
        try:
            age = time.time() - os.path.getmtime(HEARTBEAT)
        except OSError:
            age = 0
        if age > limit:
            with open(os.path.join(ROOT, "watchdog.txt"), "w") as f:
                f.write("unassign at {}, heartbeat {:.0f} s old".format(time.strftime("%H:%M:%S"), age))
            try:
                from google.colab import runtime
                runtime.unassign()
            except Exception:
                os._exit(1)
            return


touch()
if not globals().get("_GV_WATCHDOG"):
    _GV_WATCHDOG = threading.Thread(target=watchdog, args=(CONF["watchdog_sec"],), daemon=True)
    _GV_WATCHDOG.start()
    say("watchdog", seconds=CONF["watchdog_sec"])


def sh(cmd, label):
    t = time.time()
    p = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if p.returncode != 0:
        say("setup_failed", step=label, tail=(p.stdout + p.stderr)[-1500:])
        raise SystemExit(1)
    say("setup_step", step=label, seconds=round(time.time() - t, 1))


def version(mod):
    code = f"import importlib.metadata as m\ntry:\n print(m.version({mod!r}))\nexcept Exception:\n print('')"
    return subprocess.run([sys.executable, "-c", code], capture_output=True, text=True).stdout.strip()


def at_least(v, wanted):
    try:
        return tuple(int(x) for x in v.split("+")[0].split(".")[:3]) >= wanted
    except ValueError:
        return False


ready_file = os.path.join(ROOT, "ready-{}.json".format(CONF["model_kind"]))
if os.path.exists(ready_file):
    ready = json.load(open(ready_file))
    if ready.get("commit") == CONF["commit"]:
        say("ready", **ready)
        print(CONF["sentinel"])
        raise SystemExit(0)

repo = os.path.join(ROOT, "Irodori-TTS")
if not os.path.isdir(os.path.join(repo, ".git")):
    sh("git clone -q {} {}".format(CONF["repo_url"], repo), "clone")
sh("cd {} && git fetch -q origin && git checkout -q {}".format(repo, CONF["commit"]), "checkout")

torch_v = version("torch")
if not at_least(torch_v, (2, 10)):
    sh("pip install -q 'torch>=2.10,<2.11' 'torchaudio>=2.10,<2.11' 'torchcodec>=0.10,<0.11' "
       "--index-url https://download.pytorch.org/whl/cu128", "torch")
pkgs = list(CONF["packages"])
if not at_least(version("transformers"), (5, 12, 1)) or at_least(version("transformers"), (6, 0)):
    pkgs.append("'transformers>=5.12.1,<6'")
if CONF["model_kind"] == "int8":
    pkgs.append("'torchao>=0.16.0'")
sh("pip install -q " + " ".join(pkgs), "packages")

t = time.time()
from huggingface_hub import snapshot_download  # noqa: E402

model_dir = os.path.join(ROOT, "models", CONF["model_kind"])
snapshot_download(CONF["model_repo"], local_dir=model_dir)
checkpoint = os.path.join(model_dir, CONF["model_file"])
if not os.path.isfile(checkpoint):
    say("setup_failed", step="model", tail="missing " + CONF["model_file"])
    raise SystemExit(1)
say("setup_step", step="model", seconds=round(time.time() - t, 1))

gpu = subprocess.run("nvidia-smi --query-gpu=name --format=csv,noheader", shell=True, capture_output=True, text=True).stdout.strip()
ready = {
    "commit": CONF["commit"], "checkpoint": checkpoint, "repo": repo, "gpu": gpu, "python": sys.version.split()[0],
    "versions": {m: version(m) for m in ("torch", "torchaudio", "torchcodec", "transformers", "dacvae", "silentcipher", "torchao")},
}
json.dump(ready, open(ready_file, "w"))
say("ready", **ready)
print(CONF["sentinel"])
