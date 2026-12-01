# SMARTFLOW ODISHA — Intelligent Traffic & Emergency Management

GEC HACKATHON 2026 — Problem Statement 03. Adaptive traffic signals from
traffic density + safe emergency-vehicle priority + connected junctions.

## Live Prototype — Screenshots (Code Relay 5.0)

Live demo (free, public): https://muse.ai/s/ai-powered-intelligent-traffic-tq6u9xaaxcxgxexh/ZASQJcq2iIR0Ffk6i_tTq0LMVmn_FN28aD9IaUvTD00

AI-Powered Intelligent Traffic Management, Accident Detection & Emergency Response System — Code Relay 5.0, IIT Bhubaneswar, Web2 Track · AI for Bharat. UI matches Stitch Project 1 "Odisha Road Intelligence System" (dark navy #081321, cyan #12B8D5, teal #13B8A6). Screenshots below are print renders of the Stitch preview (light theme, top of each screen) — all data is DEMO SIMULATION, no live CCTV, no real emergency contact. Human verification comes before any 108/112 dispatch.

### 01 — Intelligent Traffic Overview
![01 Overview](screenshots/01-overview.png)

### 02 — Live Traffic Monitoring
![02 Live Monitoring](screenshots/02-live-monitoring.png)

### 03 — AI Camera Network
![03 Camera Network](screenshots/03-camera-network.png)

### 04 — Traffic Intelligence & Congestion Prediction
![04 Congestion Prediction](screenshots/04-congestion-prediction.png)

### 05 — AI Accident Detection & Verification
![05 Accident Detection](screenshots/05-accident-detection.png)

### 05b — After Verify & Dispatch (Unit #14 en route, Emergency Desk view)
![05b Accident Dispatched](screenshots/05b-accident-dispatched.png)

### 06 — Smart Route Planner
![06 Route Planner](screenshots/06-route-planner.png)

### 07 — Emergency Response Desk
![07 Emergency Desk](screenshots/07-emergency-desk.png)

### 08 — Analytics & Reports
![08 Analytics](screenshots/08-analytics.png)

### 09 — Settings & Administration
![09 Settings](screenshots/09-settings.png)

## What it is

- **Frontend** — React 19 + TypeScript + Vite + Tailwind, 9 routes, 8 screens
  (Login, Command Dashboard, Live Traffic Network J1–J4, AI Camera Monitoring,
  Adaptive Junction Control, Emergency, Analytics, Events, Admin).
  Design: dark navy `#0B1220`, teal `#15C6B3`, cyan `#38BDF8`, Inter, Lucide icons.
- **Backend** — Python FastAPI + SQLModel + SQLite, JWT (Argon2) auth with
  ADMIN / OPERATOR / VIEWER roles, REST under `/api`, WebSocket `/ws/live`.
- **Adaptive engine** — density `D = 0.5·queue + 0.3·count + 0.2·wait`,
  green `G = clip(Gmin + k·D, Gmin, Gmax)` with starvation prevention.
- **Safety** — conflict matrix (NS vs EW never green together) + state machine
  `GREEN_NS → YELLOW_NS → ALL_RED → GREEN_EW → YELLOW_EW → ALL_RED → GREEN_NS`.
  Yellow / all-red are never skipped, including for emergencies.
- **Emergency** — route validation, simulated GPS (labelled SIMULATED GPS in
  every response), safe priority walk, next-junction preparation, event log.
- **Vision** — lazy YOLOv8n (COCO car / motorcycle / bus / truck only — no fake
  ambulance class). Needs `opencv-python` + `ultralytics` installed; without
  them the endpoints report `available: false`.
- **Simulation** — `simulation/sumo/` has a real 2×2 SUMO network (J1–J4),
  routes and config + a TraCI `SumoEngine`. A deterministic seeded
  `SimulatedEngine` implements the same interface for machines without SUMO.

## Honest status (verified 2026-11-12)

| Check | Result |
|---|---|
| Backend `pytest -q` | **25 passed** |
| Frontend `npm run build` | **PASS** |
| Live link test (this VM) | login, sim start (rush), dashboard 119 vehicles / 4 junctions, emergency `PRIORITY_GRANTED` via YELLOW → ALL_RED → GREEN, traffic inject, events — all OK |
| SUMO | **NOT installed in this VM** — engine reports `sumo_available: false`, SUMO start returns 503. Network XML files are authored, **never run through netconvert**. See `docs/SUMO_LATER.md`. |
| YOLOv8 | `ultralytics`/`opencv-python` not installed here — vision reports unavailable, no fake detections. |
| Fixed vs adaptive | No experiment runs yet — `/api/analytics/comparison` returns `planned`, no invented % improvements. |

## Run it

```bash
# Backend (terminal 1)
cd backend
python -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m app.seed          # admin: admin@smartflow.local / ChangeMe123! — change after first login
.venv/bin/uvicorn app.main:app --reload --port 8000   # docs: http://127.0.0.1:8000/docs

# Frontend (terminal 2)
cd frontend
npm install
npm run dev                            # http://localhost:5173
```

SUMO (on Windows, after installing Eclipse SUMO):

```bash
python simulation/sumo/build_network.py
sumo-gui -c simulation/sumo/config/smartflow.sumocfg
```

## Docs

- `docs/STITCH_PROMPTS.md` — Google Stitch Prompt 01 + 02 (paste-ready; Stitch needs the user's own Google sign-in)
- `docs/SUMO_LATER.md` — deferred SUMO verification + reminder
- `docs/FINAL_QA_REPORT.md` — test evidence
- `frontend/DESIGN.md` — design tokens
- `backend/README.md` — API contract

## Installable app (PWA — no APK needed)
The frontend is a Progressive Web App: after `npm run dev` (or serving
`frontend/dist`), open http://localhost:5173 in Chrome/Edge → address-bar
"Install" icon → the app installs on Windows/Android with its own icon and
opens standalone, like a native app. No Play Store, no APK build needed —
and an APK alone could not run the FastAPI backend anyway (the backend must
run on the same laptop/server; see `start-smartflow.bat`).
PWA icons are generated by `frontend/scripts/generate_pwa_icons.py`
(the PNGs are binary and are regenerated after cloning, not stored in git).

## Windows one-click start
Double-click `start-smartflow.bat` in the repo root (creates the venv and
installs deps on first run). SUMO setup for Windows:
`docs/SUMO_WINDOWS_SETUP.md`.
