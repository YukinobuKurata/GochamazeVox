"""Opt-in load check. Run from backend with uv run pytest -q -s ../tests/backend/automation_load.py."""
from __future__ import annotations

import json
import statistics
import time
import tracemalloc
from pathlib import Path

from test_cli import local_server
from test_generation import setup_project

from app.operations import Tools


def test_300_lines_with_replay_and_another_project(tmp_path: Path):
    """Exercise real HTTP requests and a synthetic worker. No production data or GPU needed."""
    root = tmp_path / "automation-load"
    with local_server(root) as (_, client, app):
        project, lines = setup_project(app, [{} for _ in range(300)])
        other, unrelated = setup_project(app, [{}], with_character=False)
        client.origin = "CLI"
        tools = Tools(client).handlers
        pages = [tools["list_lines"]({"project_id": project, "offset": i, "limit": 100})
                 for i in range(0, 400, 100)]
        assert not pages[-1] and [line["id"] for page in pages for line in page] == lines

        # This covers Python allocations in the client and server in this process, not the worker.
        assert not tracemalloc.is_tracing(), "Run without a separate allocation profiler"
        tracemalloc.start()
        try:
            body = {"project_id": project, "line_ids": lines, "count": 3}
            preview = tools["preview_generation"](body)
            assert preview["total"] == 900
            start = time.perf_counter()
            request = {**body, "request_id": "load-1", "preview_token": preview["preview_token"]}
            jobs = tools["generate"](request)["job_ids"]
            assert len(jobs) == len(set(jobs)) == 300
            assert tools["generate"](request)["job_ids"] == jobs
            extra = tools["generate"]({"project_id": other, "line_ids": unrelated, "count": 1,
                                       "request_id": "load-unrelated"})["job_ids"]
            assert len(extra) == 1 and extra[0] not in jobs
            timings = []
            while True:
                before = time.perf_counter()
                status = tools["list_jobs"]({"project_id": project, "job_ids": jobs})
                timings.append((time.perf_counter() - before) * 1000)
                assert {job["id"] for job in status} == set(jobs)
                assert all(job["project_id"] == project and job["status"] in ("queued", "running", "done")
                           for job in status)
                if all(job["status"] == "done" for job in status):
                    break
                assert time.perf_counter() - start < 1800
                time.sleep(.75)
            duration = time.perf_counter() - start
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()

        assert sum(job["done_count"] for job in status) == 900
        assert [line["takes"] for line in tools["list_lines"]({"project_id": project})] == [3] * 300
        deadline = time.perf_counter() + 60
        while tools["get_job"]({"job_id": extra[0]})["status"] != "done":
            assert time.perf_counter() < deadline
            time.sleep(.2)
        assert len(list(root.rglob("*take*.wav"))) == 901
        print(json.dumps({"takes": 900, "seconds": round(duration, 2), "python_peak_MiB": round(peak / 2**20, 2),
                          "polls": len(timings), "status_median_ms": round(statistics.median(timings), 2),
                          "status_max_ms": round(max(timings), 2)}))
