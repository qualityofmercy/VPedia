# VPedia FloorOps — Real-Time Vernacular Voice Knowledge & Action Agent

Built by **Team V-Pedia** for real-time, hands-free manufacturing plant-floor troubleshooting and CMMS/ERP action execution using the **Gemini Live API on Vertex AI** (`google-genai` Python SDK + FastAPI WebSocket proxy + React/Vite Web Audio cockpit).

### Live Deployment (Google Cloud Run — `asia-south1`)
* **VPedia FloorOps Voice Cockpit:** https://vpedia-floorops-614616088622.asia-south1.run.app
* **External Live CMMS & ERP REST API (Swagger):** https://vpedia-cmms-614616088622.asia-south1.run.app/docs
* **GitHub Repository:** https://github.com/qualityofmercy/VPedia

---

## Architecture & Capabilities Implemented

1. **Native Full-Duplex Audio Streaming & PPE Acoustic Resilience (`backend/app/gemini_live.py`, `acoustic_metrics.py` + `frontend/src/audio/audioPipeline.ts`)**
   - 16 kHz PCM16 mono mic capture via Web Audio `AudioWorklet` -> FastAPI `/ws/voice` -> `client.aio.live.connect(...)`, plus multimodal camera snapshot upload (`Snap`).
   - 24 kHz PCM16 mono streaming playback with measured `<50 ms` barge-in queue flush on `interrupted` events.
   - **PPE Headset DSP & Mic-Mixed Factory Noise Benchmark:** `120 Hz` motor-rumble high-pass + `2.2 kHz` speech boost + compressor, selectable **82 dB CNC / 85 dB Press** noise injected directly into the live 16 kHz stream, and a one-click **15s Idle-Noise FTR Test**.

2. **Cross-Lingual Multi-Source Enterprise Knowledge (`backend/app/knowledge_base.py` & `seed_enterprise.json`)**
   - Bridges **Hinglish, Hindi, Tamil/Tanglish, Marathi, and English** queries to English **OEM SOPs (`SOP-*`)**, historical **CMMS Tickets (`TKT-*`)**, **Engineering Wikis (`WIKI-*`)**, **Shift Handover Chats (`CHAT-*`)**, and **Live Tribal Knowledge (`KB-SHIFT-*`)**.
   - Surfaces a transparent **Semantic Understanding Breakdown** (detected codes + vernacular concept mappings) alongside scored source citations.

3. **Live CMMS/ERP REST Connector & Confirm -> Execute -> Verify Loop (`external_cmms_server.py`, `connector.py`, `pending_actions.py`, `tools.py`)**
   - Pluggable `CmmsErpConnector` supporting `CMMS_MODE=live_rest` (standalone external CMMS/ERP REST server on port `8100` with `X-Idempotency-Key` deduplication and `409 Conflict` optimistic stock locking) or `CMMS_MODE=local` SQLite fallback.
   - **Enforced Confirm -> Execute -> Verify State Machine:** Mutating actions (`create_work_order`, `complete_work_order`, `reserve_spare_part`, `create_purchase_requisition`, `log_fault_event`, `escalate_to_supervisor`, `log_quality_hold`, `capture_shift_insight`) stage a `PendingAction` (`ACT-*`, 120s TTL) first, execute only on explicit spoken/tap confirmation, and immediately run a post-write `GET` verification returning a **Verified in Live CMMS/ERP** receipt.
   - **16 Gemini Function Declarations**, including `check_technician_availability`, `triage_plant_priorities`, `confirm_pending_action`, `cancel_pending_action`, and bonus `generate_shareable_handover`.

4. **Observability & Commercial Viability (`TelemetryRoiPanel.tsx`)**
   - Live Voice-to-First-Audio latency (`ttfb_ms`), RAG retrieval latency (`rag_ms`), barge-in flush latency (`ms`), Est. SNR (`dB`), 15s Idle FTR status, and interactive unit-economics ROI calculator.

---

## Quick Start

### 1. (Optional) Live External CMMS & ERP REST Server (Port 8100)
```powershell
cd backend
uvicorn external_cmms_server:app --reload --port 8100
```
Set `CMMS_MODE=live_rest` and `CMMS_BASE_URL=http://127.0.0.1:8100` in `backend/.env` (or keep `CMMS_MODE=local` for single-process SQLite fallback).

### 2. Backend (FastAPI + Gemini Live Proxy)
```powershell
cd backend
copy .env.example .env
# Edit backend\.env and set GEMINI_API_KEY=<your_api_key>

uvicorn app.main:app --reload --port 8000
```

Run all 13 automated backend, Live CMMS, CEV, and PPE acoustic tests:
```powershell
cd backend
python -m pytest tests -v
```

### 3. Frontend (React + Vite)
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173` in Chrome/Edge, click **Connect & Start Mic**, and speak in Hinglish, Tanglish, Marathi, or English!

---

## 3-Minute Demo Flow
1. Enable **Inject Factory Noise** (`82 dB CNC` or `85 dB Press`) and **PPE DSP + VAD: ON**, then optionally run **Run 15s Idle-Noise FTR Test** to prove `0` false triggers.
2. Ask in Hinglish: *"Bhai, Line 3 ke CNC spindle mein ALM-402 overheat alarm aa raha hai, coolant check kar liya, ab kya check karoon?"*
3. Observe grounded citations across `SOP-CNC-402`, `TKT-884`, `WIKI-L3-CHILLER`, and `CHAT-NIGHT-11`.
4. Interrupt mid-sentence: *"Ruko ruko, Store-B mein PV-14 valve check karo aur Ramesh ke naam High Priority work order bana do."* -> observe `<50 ms` playback flush and staged **Pending Confirmation Card (`ACT-*`)**.
5. Confirm verbally (*"Haan confirm kar do"*) or tap **Confirm & Execute** -> watch live external `EXT-WO-2026-1041` sync + green **Verified in Live CMMS/ERP (HTTP 200)** receipt + `PV-14` stock drop (`3 -> 2 REORDER`).
6. Speak a shift insight or generate the **Shareable Shift Handover Brief** under **Tribal KB & Brief**.
