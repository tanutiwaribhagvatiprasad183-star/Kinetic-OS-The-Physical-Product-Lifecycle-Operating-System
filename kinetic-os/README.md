# Kinetic OS – The Physical Product Lifecycle Operating System

Full-stack technical exhibition prototype derived from the **Kinetic OS Technical Project Exhibition Blueprint**, featuring a Python Flask REST API, SQLite relational + JSON DPP database, asynchronous background AI/ML triage workers, and a responsive web frontend.

> **Exhibition Note:** In accordance with the blueprint status note, the 5 AI/ML modules, OCR extractor, OTP/WhatsApp/Razorpay/Exotel/IDfy integrations, and geospatial checks are implemented as working local prototype simulations in Python—no external paid APIs or cloud accounts are required to demonstrate the end-to-end system.

## Implemented Architecture & Features

### Backend (`backend/`)
- **`backend/db.py`** — SQLite schema mirroring the blueprint PostgreSQL + JSONB DPP tables:
  `users`, `societies`, `brands`, `technicians`, `assets`, `service_requests`, `ai_jobs`, `diagnostic_telemetry`, `spare_parts`, `parts_consumed`, `warranties`, `resale_listings`, and `whatsapp_logs`, plus SHA-256 `dpp_hash` tamper-evidence checksums.
- **`backend/ai_engine.py`** — Non-blocking async job queue (`threading.Thread`) simulating Celery + PyTorch CPU inference across the 5 AI/ML modules:
  1. Acoustic compressor diagnosis (`MFCC + 1D-CNN`)
  2. Visual error-code & PCB triage (`YOLOv8 + LED classifier`)
  3. Invoice & nameplate OCR (`Donut / TrOCR` simulation)
  4. Predictive failure engine (`XGBoost / LightGBM + Weibull hazard-rate`)
  5. Dynamic labour & parts pricing (`fair-price band + 3% warranty reserve`)
  - Enforces the **Confidence Gate** (`>=85%` High Determinism, `50–84%` Probabilistic, `<50%` Indeterminate → Level-3 technician) and **LEI Repair-vs-Replace Rule** (`<0.45` Repair, `0.45–0.70` Conditional, `>0.70` Replace/Buyback).
- **`backend/services.py`** — Core engineering mechanisms:
  - **Technician Allocation:** Skill gate + Haversine `<= 4.5 km` radius filter + weighted **Merit Index** (`25% FTR + 20% Rating + 20% Punctuality + 20% Parts Compliance + 15% Acceptance`) + masked call proxy.
  - **2D DataMatrix Spare-Parts Verification:** Matches catalog SKUs, rejects unknown or already-consumed barcodes, activates 12-month warranties, and holds/releases escrow.
  - **Geofenced 5-Point Close Gate:** Blocks completion unless technician GPS is within `<= 50 m` of the society, thermal-gun grille reading is `< 14.0 °C`, 6-point telemetry is logged, physical handshake items are checked, and customer 4-digit OTP matches.
  - **Lifecycle Phases 7–10 & DPDP Act 2023:** Refurbishment routing, DPP-certified resale listings, certified CPCB recycling manifests, and owner PII anonymization.
- **`backend/app.py`** — Flask REST API (`/api/*`) and static file server for `frontend/`.

### Frontend (`frontend/`)
- `frontend/index.html` — Control tower, live KPIs, 8-step workflow overview, simulated OTP auth, and WhatsApp notification feed.
- `frontend/register.html` — Simulated Nameplate OCR intake + Asset UUID & SHA-256 DPP creation.
- `frontend/diagnostics.html` — Non-blocking diagnostic request submission, async polling of all 5 AI module outputs, Confidence Gate & LEI badges, technician allocation, and part OTP approval.
- `frontend/technician.html` — Technician field app: 6-point telemetry, 2D DataMatrix scan (including anti-counterfeit duplicate test), 50m GPS geofence & 5-point handshake close gate, and Merit Index leaderboard.
- `frontend/passport.html` — Digital Product Passport viewer, SHA-256 hash verification, append-only genealogy, raw JSON DPP inspector, resale/recycling actions, and DPDP erasure.

## Project Structure

```text
kinetic-os/
├── run.py
├── README.md
├── backend/
│   ├── __init__.py
│   ├── app.py
│   ├── db.py
│   ├── ai_engine.py
│   └── services.py
└── frontend/
    ├── index.html
    ├── register.html
    ├── diagnostics.html
    ├── technician.html
    ├── passport.html
    ├── css/styles.css
    └── js/
        ├── api.js
        └── pages.js
```

## How to Run Locally

1. Open **PowerShell** in `C:\Users\TIWARI ANUBHAV\.gemini\antigravity\scratch\kinetic-os`:
   ```powershell
   cd "C:\Users\TIWARI ANUBHAV\.gemini\antigravity\scratch\kinetic-os"
   python run.py
   ```
2. Open **[http://localhost:8080](http://localhost:8080)** in your browser.
3. To restore the original seed database at any time, click **Reset SQLite Seed Data** in the footer.
