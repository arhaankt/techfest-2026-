# TideLoop OS 2.0 — SEA_CURE

Integrated environmental intelligence, field operations, alert response, and waste traceability platform for **SEA_CURE** (Mumbai & Jaipur).

---

## Architecture Overview

```text
techfest/
├── apps/
│   ├── web/        # Next.js 15 App Router (React, TypeScript, Tailwind CSS)
│   │   ├── /       # Municipal Command Centre (Dashboard, CCTV, GIS, Risk, EPR Ledger, Field Ops, Alerts)
│   │   └── /field  # Mobile-first Field Operations PWA (camera capture, GPS, offline queue, Gemini review)
│   └── api/        # Python FastAPI service (SQLAlchemy + OpenCV + Vision/Risk/GIS/Field/Alerts/EPR)
├── .env.example    # Safe template containing placeholders only (never put real secrets here)
├── .gitignore      # Excludes .env, *.db, data/, node_modules/, .next/, .venv/, *.pt
└── README.md
```

### Implemented Modules (Stages 1–9)
- **Stage 1–2 Command Centre (`/`):** City selector (`mumbai` / `jaipur`), backend health handshake (`/api/v1/health`), KPI strip, activity stream, and simulation indicators.
- **Stage 3 AI Vision & CCTV (`/api/v1/vision/*`):** OpenCV image decode/upload validation (10 MB cap), Ultralytics YOLO + ByteTrack runtime (when trained weights exist at `YOLO_MODEL_PATH`), RTSP credential redaction (`***@host:port`), 2D ROI pixel-area surface coverage estimates (never physical mass), and before/after cleanup pairs.
- **Stage 4 Environmental Intelligence & Risk (`/api/v1/environment/*`):** Live Open-Meteo proxy with caching, 3-hour forecast separation, Mumbai vs. Jaipur isolation (zero tidal fields for Jaipur), missing-input handling, and explicit `SIMULATION MODE` overrides.
- **Stage 5 GIS & Smart Routing (`/api/v1/gis/*`):** Interactive React Leaflet + OpenStreetMap workspace with boom markers (`M01–M04`, `J01–J04`), collection points, truck GPS ingestion, restricted zones, and OSRM / Haversine routing.
- **Stage 6 Field Operations PWA & Gemini Vision (`/field`, `/api/v1/field/*`):** Mobile-first photo upload, browser GPS with provenance (`LIVE`, `MANUALLY CONFIRMED`, `UNAVAILABLE`), offline local queue with duplicate-token deduplication, backend-only Gemini Vision estimates (`AI ESTIMATE`), worker confirmation (`MANUALLY CONFIRMED`), and fouling/Cat III routing advisories.
- **Stage 7 Telegram Alerts (`/api/v1/alerts/*`):** Backend-only Telegram Bot API integration (`CONNECTED`, `NOT CONFIGURED`, `ERROR`), automatic threshold/camera rules with cooldown deduplication, rate limiting, and municipal acknowledge/resolve workflow.
- **Stage 8 EPR Digital Ledger (`/api/v1/epr/*`):** Unique waste batch IDs (`EPR-{CITY}-{YYYYMMDD}-{HEX6}`), strict separation of `MEASURED` weighbridge kg vs. `AI ESTIMATE` composition, `COLLECTED -> WEIGHED -> CLASSIFIED -> ROUTED -> RECEIVED -> PROCESSED` journey, explicit `VERIFIED` vs. `UNVERIFIED` facility flags, append-only SHA-256 hash-chained audit ledger (`epr_ledger_events`), and 6-scope CSV exports.
- **Stage 9–11 Integration, Video CV & Techfest Readiness (`/camera`, `/api/v1/demo/*`):** Recorded MP4 video analysis (`taco_yolo11s.pt` MIT weights @ `imgsz=896`, sparse-FPS single-frame vs dense ByteTrack tracking, Confirmed vs Uncertain detection tiers, 7-category reliability matrix, Before/After cleanup video comparison, Pollution Analysis Report), mobile live test camera WebSockets, RTSP credential masking, full-screen presentation mode, and canonical 6-status System Health Matrix.

---

## Data Provenance & Security Rules

- **Provenance Labels:** Every surface distinguishes `LIVE`, `AI ESTIMATE`, `MANUAL ENTRY` / `MANUALLY CONFIRMED`, `MEASURED`, `SIMULATED`, `UNAVAILABLE`, `VERIFIED`, and `UNVERIFIED`. Forecasts are never presented as current observations; AI estimates or 2D pixel areas are never added to physical weighbridge tonnage.
- **Secrets Hygiene:** `GEMINI_API_KEY`, `TELEGRAM_BOT_TOKEN`, and `TELEGRAM_CHAT_ID` reside strictly in `apps/api/.env` (excluded by `.gitignore`) and are never exposed to `apps/web/src` or API error responses.
- **RTSP Protection:** RTSP URLs are opened strictly on the backend via OpenCV and credentials are masked (`***@host:port`) before returning camera metadata to the frontend.

---

## Environment Setup

Copy placeholder keys from `.env.example` into `apps/api/.env` (backend) and optionally `apps/web/.env.local` (frontend):

- **Backend (`apps/api/.env`):**
  - `DATABASE_URL` — Defaults to `sqlite:///./data/tideloop.db`. For PostgreSQL, use `postgresql+psycopg://...`.
  - `CORS_ORIGINS` — Comma-separated allowed frontend origins (e.g., `https://your-domain.com,http://localhost:3000`).
  - `GEMINI_API_KEY`, `GEMINI_MODEL` — Required for Stage 6 Gemini Vision classification (`AI UNAVAILABLE` is shown safely when unset).
  - `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` — Required for live Telegram Bot API alerts (`NOT CONFIGURED` when unset).
  - `YOLO_MODEL_PATH` — Defaults to `./models/taco_yolo11s.pt` (18.3 MB MIT TACO weights tracked cleanly; set `YOLO_ENABLED=false` for low-memory 512 MB cloud hosting).
- **Frontend (`apps/web/.env.local`):**
  - `NEXT_PUBLIC_API_BASE_URL` — Public HTTPS/HTTP origin of the FastAPI server (defaults to `http://localhost:8000`).

---

## Local Development Startup

### 1. Backend (`apps/api`, Python 3.11+)
```powershell
cd apps\api
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 2. Frontend (`apps/web`, Node.js 20+)
```powershell
cd apps\web
npm install
npm run dev
```

Open:
- Desktop Command Centre: `http://localhost:3000/`
- Field Operations PWA: `http://localhost:3000/field`
- Backend Health: `http://localhost:8000/api/v1/health`

---

## Production Deployment Preparation

### Backend Deployment Requirements
- **Runtime:** Python 3.11+ behind a process supervisor (e.g., systemd, Docker, Render, Railway, Cloud Run) running:
  ```bash
  uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 2
  ```
  *(Note: When running multi-worker production processes, migrate from SQLite to PostgreSQL so concurrent writes and SHA-256 ledger sequence numbers serialize cleanly across workers.)*
- **Persistent Storage:** Mount persistent volumes for uploaded field photographs (`FIELD_UPLOADS_DIR`) and vision/cleanup images (`VISION_UPLOADS_DIR`), plus PostgreSQL (or persistent volume if single-worker SQLite).
- **System Libraries:** OpenCV (`opencv-python-headless`) + FFmpeg support if RTSP cameras are probed in deployment.

### Frontend Deployment Requirements
- **Build & Serve (`apps/web`):**
  ```powershell
  cd apps\web
  npm ci
  npm run build
  npm run start
  ```
- Configure `NEXT_PUBLIC_API_BASE_URL` at build/runtime to point to the TLS-terminated FastAPI backend URL and add that frontend origin to backend `CORS_ORIGINS`.

### Required External Services
- **Open-Meteo API** (`api.open-meteo.com`) — Live weather & 3h forecast (free, no key).
- **OSRM** (`router.project-osrm.org`) & **OpenStreetMap / CARTO** — Street routing & basemap tiles (public endpoints; self-host OSRM for SLA-guaranteed municipal deployments).
- **Google Gemini API** (`generativelanguage.googleapis.com`) — Waste image classification (`GEMINI_API_KEY`).
- **Telegram Bot API** (`api.telegram.org`) — Municipal alert delivery (`TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`).

---

## Verification Commands

```powershell
# Backend full suite (Stages 1–9)
cd apps\api
.\.venv\Scripts\python.exe -m pytest -v

# Frontend lint, TypeScript check, and production build
cd apps\web
npm run lint
npx tsc --noEmit
npm run build
```
