**English** | [日本語](ja/ARCHITECTURE.md)

# Architecture Design

## 1. Design Principles
- **Local-First & Maintainable**: Binds exclusively to `127.0.0.1` with zero unnecessary cloud dependencies, cleanly separating source code from user data (`../user-data/`).
- **Non-Destructive Reuse of Irodori-TTS**: Runs its own Python 3.12 (`uv`) backend separated by a process boundary from your existing `Irodori-TTS` environment (Python 3.10 + PyTorch CUDA), never modifying existing code, `.venv`, or models.
- **UI / Logic Separation**: The local REST API (`/api/v1/*`) and SSE (`/api/v1/events`) expose core operations. The CLI and stdio MCP server call the REST API through a shared HTTP client. See the [API reference](API.md) for the endpoint inventory.

---

## 2. Layered Architecture

```mermaid
flowchart TB
    UI["Frontend (React + TypeScript + Vite / pnpm)\nWorkspace (List/Matrix) / Library / Presets / Dictionaries / Queue / Settings & Backups"]
    CLI["Non-interactive JSON CLI"]
    MCP["stdio MCP server"]
    CLIENT["Shared HTTP client (backend/app/agent/)"]
    API["FastAPI REST + SSE (/api/v1/*)\nLocalSecurityMiddleware (Host/Origin Guard)"]
    SVC["Domain & Services\nConfig Inheritance / 6-Tier Dictionary / Staleness Diff / Tabular I/O / FFmpeg Processing /\nWaveform Cache / Library Reuse / Persistent Queue / Online Backup / Maintenance"]
    DB[("SQLite 3 (WAL + FK ON)\nuser-data/database/irodori_studio.db")]
    ENG["TTSEngineAdapter Layer\nLocalIrodoriWorkerAdapter / MockTTSEngineAdapter"]
    WRK["Persistent Inference Worker (backend/worker/irodori_worker.py)\nExisting Irodori-TTS .venv (Read-Only, VRAM-Resident, UTF-8 JSON Lines)"]

    UI <-->|"REST + SSE (127.0.0.1)"| API
    CLI --> CLIENT
    MCP --> CLIENT
    CLIENT -->|"REST (127.0.0.1)"| API
    API --> SVC
    SVC <--> DB
    SVC --> ENG
    ENG <-->|"stdin/stdout JSON Lines"| WRK
```

### 2-1. Frontend (`frontend/src/`)
- Built with React 19 + TypeScript + Vite (`pnpm`, `trustPolicy: no-downgrade`).
- 6 main views: Workspace (List/Matrix, virtual scrolling, parallel compare, waveforms, bulk edit), Audio Library, Character Presets, Dictionaries, Generation Queue, and Settings/Diagnostics/Backups.
- Bilingual **EN / JA** i18n (`frontend/src/i18n/`: zero-dependency typed dictionaries `ja.ts` / `en.ts`, `I18nProvider` / `useI18n()`, `navigator.language` auto-detection, `localStorage` cross-tab sync, and automatic `Accept-Language` header injection in `api/http.ts`), light/dark themes (`light-dark()` + `localStorage` sync), native `<dialog>` modals, and `ErrorBoundary` crash protection.
- Organized by domain across `i18n/`, `types/api/`, `api/`, `hooks/`, `components/{app,workspace,presets,ui,ui/scriptImport}/`, and `styles/components/`.

### 2-2. Backend API & Services (`backend/app/`)
- `api/`: `deps.py`, 14 domain `APIRouter` modules under `routers/`, `schemas.py`, and compatibility facade `routes.py`.
- `core/`: `config.py` (paths, model presets, 45 official style emojis, filename placeholders, defaults), `i18n.py` (request-scoped `ContextVar` `RequestLanguageMiddleware` parsing `Accept-Language`, defaulting to `ja` for backward compatibility), and `security.py` (Host/Origin guard, allowed-root path checks, Windows reserved-name sanitization, log redaction, Zip Slip/ZIP bomb checks, CSV formula escaping, disk-space guard).
- `db/`: `database.py` (WAL, `foreign_keys=ON`, SQLite Online Backup API) and `migrations.py` (forward-compatible `001–006` with automatic pre-migration backups).
- `domain/`: `config_resolver.py` (6-stage inheritance, 5 Caption modes, validation, normalized hash) and `lora_compat.py` (Safetensors header inspection for LoRA/SI compatibility).
- `services/`: `repositories/`, `tabular/`, dictionary/impact/staleness/queue/audio/waveform/library/export/backup/maintenance/native-dialog services.

### 2-3. TTS Engine Adapter & Persistent Worker (`backend/app/engines/`, `backend/worker/`)
- `LocalIrodoriWorkerAdapter` (default): launches `irodori_worker.py` inside `Irodori-TTS\.venv\Scripts\python.exe` and communicates over ASCII-escaped UTF-8 JSON Lines (avoiding Windows CP932 encoding issues). Separate RPC and state locks keep queue polling non-blocking during inference.
- `MockTTSEngineAdapter` (test-only): fast GPU-free test double marked `is_mock: true`.

---

## 3. Security Boundaries
- FastAPI binds strictly to `127.0.0.1`; `LocalSecurityMiddleware` rejects disallowed `Host` / `Origin` headers with `403` on both REST and SSE.
- File browsing, media streaming, Explorer reveal, and backup inspection are restricted to allowed roots.
- All subprocess calls use `shell=False` argument lists (enforced by an AST static audit test).
- Google OAuth credentials (`user-data/config/google_oauth/`) use `spreadsheets.readonly` only and are isolated from Git, settings exports, backup ZIPs, diagnostic bundles, and logs.
