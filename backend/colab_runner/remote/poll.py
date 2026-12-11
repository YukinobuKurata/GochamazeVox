# GochamazeVox: one poll of a background run on Colab. ASCII only.
# Touches the heartbeat (keeps the watchdog quiet), asks run_tasks.py to stop when CONF["cancel"],
# prints the progress lines written since CONF["offset"], then one state line.
import json
import os
import time

CONF = {}  # replaced
with open(os.path.join(CONF["root"], "heartbeat"), "w") as f:
    f.write(str(time.time()))
run_dir = os.path.join(CONF["root"], "runs", CONF["run_id"])
if CONF["cancel"]:
    open(os.path.join(run_dir, "out", "CANCEL"), "w").close()
offset = CONF["offset"]
path = os.path.join(run_dir, "progress.log")
data = b""
if os.path.exists(path):
    with open(path, "rb") as f:
        f.seek(offset)
        data = f.read(2000000)
    cut = data.rfind(b"\n") + 1  # whole lines only
    data = data[:cut]
for line in data.decode("utf-8", "replace").splitlines():
    print(line, flush=True)
proc = globals().get("_GV_RUNS", {}).get(CONF["run_id"])
state = {"offset": offset + len(data), "known": proc is not None,
         "alive": proc is not None and proc.poll() is None,
         "returncode": None if proc is None else proc.poll()}
print("__GV_STATE__ " + json.dumps(state), flush=True)
print(CONF["sentinel"])
