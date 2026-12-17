"""DeNA v5-Small PDD 4-step for the dedicated local worker only.

See https://huggingface.co/dena-ai/Irodori-TTS-v5-Small-PDD-4step
"""
import hashlib
import math
from functools import lru_cache
from pathlib import Path

COMMIT = "671c62b078acc6477662488d12da8e5814029e45"
WEIGHTS = "d012100123a4ac959a6911d3137a015a8dffd00d639e0e6050193442f96a6ddd"
STEPS = 4


@lru_cache(maxsize=2)
def _digest(path: Path, mtime_ns: int, size: int) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def valid_weights(path: Path) -> bool:
    if not path.is_file():
        return False
    stat = path.stat()
    return _digest(path, stat.st_mtime_ns, stat.st_size) == WEIGHTS


def install(commit: str | None) -> None:
    if commit != COMMIT:
        raise RuntimeError(f"PDD 4step requires Irodori-TTS {COMMIT}")
    import irodori_tts.checkpoint as checkpoint
    import irodori_tts.generation as generation
    import torch

    class PDDModel(checkpoint.TextToLatentRFDiT):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            layer = self.out_proj
            self.out_proj = torch.nn.Linear(layer.in_features, STEPS * layer.out_features)

    @torch.inference_mode()
    def sample(model, conditions, latent_mask, *, initial_noise, use_context_kv_cache=True,
               step_callback=None, **_):
        # The training grid is divided into four blocks, each with its own output head.
        grid = torch.cos(torch.arange(129, dtype=torch.float64) * (math.pi / 256))
        grid[0], grid[-1] = 1.0, 0.0
        times = grid.float()[::128 // STEPS].to(initial_noise.device)
        latent = initial_noise.float()
        context = model.project_context(conditions) if use_context_kv_cache else None
        for step in range(STEPS):
            if step_callback:
                step_callback(step, STEPS)
            t = times[step].expand(latent.shape[0]).to(model.dtype)
            output = model.velocity(latent.to(model.dtype), t, conditions, latent_mask, context_kv=context)
            velocity = output.reshape(*latent.shape[:2], STEPS, latent.shape[2])[:, :, step].float()
            latent = latent + (times[step + 1] - times[step]) * velocity
        if step_callback:
            step_callback(STEPS, STEPS)
        return latent.to(model.dtype)

    checkpoint.TextToLatentRFDiT = PDDModel
    generation.sample_euler_rf_cfg = sample
