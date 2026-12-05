**English** | [日本語](ja/IRODORI_INTEGRATION.md)

# Irodori-TTS Integration & Real-GPU Benchmarks

## 1. Verified Environment

These historical results were recorded in the v0.5.1 documentation. The measurement date and the exact GochamazeVox version used for the benchmark are unconfirmed. The Irodori-TTS test environment is listed below.

- Local `Irodori-TTS`: commit `f728820` (`v4-Large` / `rf_velocity` / local model selection), Python 3.10.18, PyTorch `2.10.0+cu128`, CUDA 12.8, RTX 4090 (24,564 MiB VRAM)
- Upstream checked: `Aratako/Irodori-TTS` (`f01c08c`), `Aratako/Irodori-TTS-Server` (`b3c34e1`)

## 2. Connection Architecture
- **Default Adapter (`LocalIrodoriWorkerAdapter`)**: Launches your existing `Irodori-TTS\.venv\Scripts\python.exe` read-only as a persistent worker process, keeping `InferenceRuntime` resident in VRAM across batch jobs.
- On base model switching, VRAM is released safely via `runtime.unload()`, `gc.collect()`, and `torch.cuda.empty_cache()` before loading the next checkpoint.

## 3. Verified Parameter Rules

| Parameter / Feature | Upstream Constraint | Handling in GochamazeVox |
|---|---|---|
| Speaker Mode (Exclusive) | Exactly **one** of `ref_wav`, `ref_wavs`, `ref_latent`, `ref_latents`, `ref_embed` (`.speaker.safetensors`), or `no_ref` | Enforced via single `speaker_mode`; conflicts rejected before queuing |
| PEFT LoRA (`lora_adapter`) | Dynamically loaded & cached directory (`adapter_config.json`); incompatible with `compile_model=True`; no runtime strength parameter | Forces `compile_model=False`; does not expose unsupported sliders |
| Caption (`caption`) | Supported on v4 / VoiceDesign models alongside reference audio, SI, and LoRA | 5 combine/override modes with live preview |
| Speed / Duration (`duration_scale` / `seconds`) | `seconds` overrides auto duration & `duration_scale` (`1 / speed`) | Mutually exclusive Auto / Speed Multiplier / Target Seconds modes with extreme-value warnings |
| Multi-Candidate (`num_candidates`) | Returns multiple waveforms per call | Saved non-destructively as sequential Takes |
| Output Format | DACVAE outputs **48,000 Hz / 16-bit PCM / mono WAV** | Saved verbatim (never disables audio watermarking) |
| Style Emojis & Dictionaries | 45 official style emojis; no built-in dictionary API | Engine-independent 6-tier dictionary + ruby preprocessor protecting emojis & ZWJ sequences |
| Capability Probing | Features like `length_check` / `MeanFlow` vary by local checkout | Probed on startup; unsupported controls disabled in UI with explanations |

## 4. Real-GPU Verification Benchmarks (RTX 4090 / 20 steps)

Measured via `scripts/verify_irodori_runtime.py` (read-only against existing `Irodori-TTS`):

| Case | Result | Time | Duration | Format | Peak PyTorch VRAM | Notes |
|---|---|---:|---:|---|---:|---|
| Initial Model Load (`v4.1-Small` FP32) | Pass | 22.25s | — | — | 3,484 MiB | Includes codec & watermark |
| 01. No Ref + Caption | Pass | 1.59s | 4.88s | 48kHz/16bit/1ch | 4,155 MiB | Includes warmup |
| 02. Reference Audio (`ref_wav`) | Pass | 0.78s | 4.20s | 48kHz/16bit/1ch | 4,733 MiB | `-16 dB` auto-normalized |
| 03. Speaker Inversion (`ref_embed`) | Pass | 0.55s | 3.88s | 48kHz/16bit/1ch | 4,142 MiB | 16 tokens / `uncond_mode=mask` |
| 04. LoRA + Caption | Pass | 1.38s | 3.56s | 48kHz/16bit/1ch | 4,154 MiB | First PEFT load |
| 05. SI + LoRA + Caption + `speed=1.25x` | Pass | 0.69s | 3.12s | 48kHz/16bit/1ch | 4,261 MiB | Cached LoRA, `scale=0.800` |
| 06. Fixed `seconds=4.0` + Base Restore | Pass | 0.67s | 4.00s | 48kHz/16bit/1ch | 4,096 MiB | `lora_adapter=None` verified |
| 07. Multi-Candidate (`num_candidates=2`) | Pass | 0.94s | 3.24s×2 | 48kHz/16bit/1ch | 4,548 MiB | Both finite & non-silent |
| Unload (`unload` + `empty_cache`) | Pass | — | — | — | 9.1 MiB alloc | Reserved 6,000 → 52 MiB |
| 08. Model Switch (`v4.1-Anime` FP32) | Pass | 0.71s | 4.00s | 48kHz/16bit/1ch | 4,081 MiB | Load 8.32s, cleanly freed |
| 09. FFmpeg `atempo=1.2` | Pass | 0.09s | 4.07s | 48kHz/16bit/1ch | — | 4.88s → 4.07s exact |
