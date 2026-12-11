"""Google Colab runner for GochamazeVox 0.9 (stage C2, D-46).

Kept apart from ``app/``: the app only knows the runner protocol (``app/engine/runner.py``),
the generation task (``app/domain/task.py``) and the take check (``app/services/task_exchange``).
Everything about Colab (the official Colab CLI, GPU choice, the remote setup and watchdog)
lives here, so a change on Google's side stays in this package.
"""
