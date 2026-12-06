# VPedia FloorOps — Project Task Tracker

**Team:** V-Pedia | **Team Leader:** Nidhi Sharma  
**Last Updated:** 2026-12-06

---

## Completed Tasks (Phase 1 & Phase 2)

### 1. Solution Design, Pitch Deck & Requirements Alignment
- [x] Define target persona, manufacturing plant-floor setting (75–85 dB, PPE), operational friction, action execution path, and unit-economics ROI model in [SOLUTION_DESIGN.md](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/SOLUTION_DESIGN.md)
- [x] Generate 12-slide **YourStory / Build with Google Gemini** pitch deck in [VPedia_FloorOps_Pitch_Deck.html](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/VPedia_FloorOps_Pitch_Deck.html) and [PITCH_DECK_CONTENT.md](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/PITCH_DECK_CONTENT.md)
- [x] Document setup & 3-minute live demo script in [README.md](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/README.md)

### 2. Multi-Source Enterprise Dataset & Cross-Lingual RAG
- [x] Build 3-line manufacturing dataset (`CNC-L3-02`, `HYD-L2-01`, `PKG-L1-04`), 4 multilingual technicians, 7 spare parts, work orders, fault logs, and 11 enterprise documents (`SOP`, `TICKET`, `WIKI`, `CHAT`) in [seed_enterprise.json](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/backend/app/data/seed_enterprise.json)
- [x] Implement hybrid BM25 + code-boost + vernacular synonym normalizer (`Hinglish`, `Hindi`, `Tanglish`, `Marathi`) with live `SHIFT_KB` indexing in [knowledge_base.py](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/backend/app/knowledge_base.py)

### 3. Backend Proxy, Enterprise Actions & Multimodal Support
- [x] Implement SQLite persistence with safe schema migration, WO lifecycle (`create_work_order`, `complete_work_order` + MTTR + machine recovery), spare reservation + low-stock alerts, `create_purchase_requisition`, `check_technician_availability`, `escalate_to_supervisor`, `log_quality_hold`, `triage_plant_priorities`, `capture_shift_insight`, and `generate_shareable_handover` in [enterprise_db.py](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/backend/app/enterprise_db.py)
- [x] Expose all 14 `FunctionDeclaration` tools and event routing in [tools.py](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/backend/app/tools.py)
- [x] Build bidirectional `/ws/voice` WebSocket proxy using `google-genai` (`client.aio.live.connect`), adaptive VAD (`StartSensitivity.START_SENSITIVITY_LOW` for noisy floors), `START_OF_ACTIVITY_INTERRUPTS` barge-in, latency instrumentation, and JPEG camera snapshot forwarding in [gemini_live.py](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/backend/app/gemini_live.py) and [main.py](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/backend/app/main.py)

### 4. React/Vite Full-Duplex Audio Cockpit UI
- [x] Build 16 kHz PCM16 `AudioWorklet` capture, 120 Hz high-pass filter, 24 kHz PCM16 playback queue with `<50 ms` `.flush()` barge-in, and 80 dB ambient noise simulator in [audioPipeline.ts](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/frontend/src/audio/audioPipeline.ts)
- [x] Build 3-column cockpit UI with live transcripts, camera snapshot upload (`Snap`), semantic intent/citation cards, live CMMS/Spares/Machines/Tribal KB & Handover Brief tabs, escalation & QA hold banners, and Latency/ROI calculator in [App.tsx](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/frontend/src/App.tsx), [CitationPanel.tsx](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/frontend/src/components/CitationPanel.tsx), [EnterpriseBoard.tsx](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/frontend/src/components/EnterpriseBoard.tsx), and [TelemetryRoiPanel.tsx](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/frontend/src/components/TelemetryRoiPanel.tsx)

### 5. Use Cases, Test Scenarios & Automated Verification
- [x] Define 16 plant-floor use cases (`UC-01`–`UC-16`) in [USE_CASES.md](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/USE_CASES.md)
- [x] Define traceable test scenarios (`TS-RAG-*`, `TS-ACT-*`, `TS-VOICE-*`, `TS-E2E-*`, `TS-LIVE-*`, `TS-CEV-*`) in [TEST_SCENARIOS.md](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/TEST_SCENARIOS.md)
- [x] Pass all 5 backend `pytest` suites (`1.23s`) in [test_backend.py](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/backend/tests/test_backend.py) and `tsc && vite build` (`1.98s`)
- [x] Incorporate review-team feedback into `SOLUTION_DESIGN.md`, `USE_CASES.md`, and `TEST_SCENARIOS.md`

---

## Upcoming Tasks (Phase 3 — Review Team Feedback Execution)

### Track A — Move Beyond SQLite Mocks to Live CMMS & Spare-Parts Reservations
- [x] **A1.** Design and implement a standalone **Live External CMMS & ERP REST Service** ([external_cmms_server.py](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/backend/external_cmms_server.py) on port `8100`) with idempotency-key enforcement (`X-Idempotency-Key`) and optimistic spare-part stock locking (`409 Conflict` on concurrent last-unit contention).
- [x] **A2.** Create pluggable `CmmsErpConnector` ([connector.py](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/backend/app/connector.py): `LiveRestConnector` + `LocalSqliteConnector` fallback controlled via `CMMS_MODE=live_rest|local` in `.env`) and wire `ToolRouter`, `GeminiLiveBridge`, and `main.py` through it.
- [x] **A3.** Surface external CMMS/ERP sync metadata (`external_id`, `connector_mode`, `http_status`, `sync_latency_ms`) in the UI Work Orders, Topbar, and Action Audit Stream.
- [x] **A4.** Implement automated integration tests `TS-LIVE-01` (live WO `POST` + idempotency retry + `GET` parity) and `TS-LIVE-02` (concurrent spare-part reservation lock) in [test_live_connector.py](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/backend/tests/test_live_connector.py).

### Track B — Verify the Backend-Enforced Confirm -> Execute -> Verify Loop
- [x] **B1.** Implement a stateful `PendingAction` manager ([pending_actions.py](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/backend/app/pending_actions.py)) with `pending_id`, `tool_name`, `args`, `read_back_summary`, `ttl_sec=120`, and states `AWAITING_CONFIRMATION -> EXECUTED -> VERIFIED | CANCELLED | EXPIRED`.
- [x] **B2.** Enforce staging in [tools.py](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/backend/app/tools.py) (`ToolRouter`), add `confirm_pending_action` and `cancel_pending_action` tools (16 total), update [gemini_live.py](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/backend/app/gemini_live.py), and expose `GET /api/actions/pending`, `POST /api/actions/{pending_id}/confirm`, and `/cancel` in [main.py](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/backend/app/main.py).
- [x] **B3.** Implement post-write `GET` read-back verification against `CmmsErpConnector` (`verification_receipt` with `verified`, `http_status`, `external_id`, `verify_ms`, and `parity_checks`).
- [x] **B4.** Add live **Pending Confirmation Card** (Confirm / Cancel buttons + 1s countdown TTL) and green **"Verified in Live CMMS/ERP"** receipt badges in [CitationPanel.tsx](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/frontend/src/components/CitationPanel.tsx) and [App.tsx](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/frontend/src/App.tsx).
- [x] **B5.** Add automated tests `TS-CEV-01` and `TS-CEV-02` in [test_cev_loop.py](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/backend/tests/test_cev_loop.py).

### Track C — Prove Hinglish/Tanglish Barge-In Under Real PPE & Factory Noise
- [x] **C1.** Upgrade [audioPipeline.ts](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/frontend/src/audio/audioPipeline.ts) so the **82 dB CNC / 85 dB Press Factory Noise Simulator** mixes realistic industrial audio directly into the **16 kHz capture stream** sent to Gemini alongside a **PPE Headset DSP chain** (`120 Hz` high-pass + `2.2 kHz` speech boost + compressor).
- [x] **C2.** Instrument backend & frontend barge-in telemetry in [acoustic_metrics.py](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/backend/app/acoustic_metrics.py) and [gemini_live.py](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/backend/app/gemini_live.py): **False-Trigger Rate (FTR)** during idle factory noise, measured **Local Playback Flush (`ms`)**, **Server `interrupted` RTT (`ms`)**, **Est. SNR (`dB`)**, and Hinglish/Tanglish pivot counters.
- [x] **C3.** Add the **PPE & Factory-Noise Barge-In Benchmark Card** (with 15s Idle-Noise FTR Test button) in [TelemetryRoiPanel.tsx](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/frontend/src/components/TelemetryRoiPanel.tsx) + automated `TS-VOICE-06` tests in [test_acoustic_barge_in.py](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/backend/tests/test_acoustic_barge_in.py).

### Track D — Final Verification & Pitch Deck Sync
- [x] **D1.** Run full 13-test `pytest` suite (`1.48s`) + `tsc && vite build` (`1.72s`) and update [README.md](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/README.md) with Live CMMS REST (`port 8100`), Confirm-Execute-Verify, and PPE noise FTR benchmark runbook. *(Live Gemini cloud audio dry run ready once `GEMINI_API_KEY` is added to `backend/.env`.)*
- [x] **D2.** Sync [VPedia_FloorOps_Pitch_Deck.html](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/VPedia_FloorOps_Pitch_Deck.html) and [PITCH_DECK_CONTENT.md](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/PITCH_DECK_CONTENT.md) with Live CMMS/ERP REST sync receipts, Confirm-Execute-Verify state machine, PPE noise barge-in benchmark, and 13/13 passing tests.

---

## Completed Tasks (Phase 4 — Production Cloud Run Deploy & Mobile-First Foundation)
- [x] **4.1** Deploy VPedia FloorOps (Vertex AI `gemini-live-2.5-flash-native-audio`, `v1beta1`) and External Live CMMS/ERP REST API to Google Cloud Run (`asia-south1`).
- [x] **4.2** Fix multi-turn audio receive loop (`while True` around `session.receive()`) and unlock `AudioContext` on user interaction.
- [x] **4.3** Implement fuzzy phonetic part-ID matching (`resolve_part_id`, e.g., `PV 14` → `PV-14`, `BLTH t d 5m` → `BLT-HTD5M`) across local SQLite and external CMMS REST server.
- [x] **4.4** Build mobile-first 4-tab technician shell (`Voice`, `Actions`, `My Status`, `Test Device`) with `Dashboard` toggle and update 13-slide Pitch Deck PDF.

---

## First UX & Code Review — Floor Worker Experience (Phase 5)
*Review Date: 2026-12-06 | Scope: Codebase (`main@8a2c61a`) + Live Deployed App (`vpedia-floorops-614616088622.asia-south1.run.app`)*  
*Focus: Optimize hands-free, gloved, high-noise (80–85 dB), vernacular usability for shop-floor maintenance technicians.*

### Priority P0 — Core Usability, Hands-Free Feedback & Ergonomics
- [x] **UX-01 — Processing State, Audio Earcons & Natural Scroll:** Add a visible `"Thinking / Checking SOPs..."` state during 3–9s live turns, Web Audio earcons (*Listening*, *Interrupted*, *Needs Confirmation*, *Verified*) in [audioPipeline.ts](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/frontend/src/audio/audioPipeline.ts), and remove nested mobile scroll-trapping with reliable auto-scroll in [App.tsx](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/frontend/src/App.tsx).
- [x] **UX-02 — Actionable Offline/Text Query Handling:** Replace the developer fallback (`[RAG Preview]... GEMINI_API_KEY`) when typing while Voice is `OFF` with actual top-SOP diagnostic steps and a one-tap `"Start Voice"` CTA in [App.tsx](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/frontend/src/App.tsx).
- [x] **UX-03 — Technician Context Propagation to Gemini Live:** Pass `selectedTech` (name, assigned line, shift, languages) over `/ws/voice` into [gemini_live.py](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/backend/app/gemini_live.py) `SYSTEM_INSTRUCTION` so machine queries, `requested_by`, and line-mismatch warnings automatically reflect the active technician.
- [x] **UX-04 — Plain-Language Floor UI (De-Jargon Mobile Tabs):** Keep technical telemetry (`PPE DSP`, `dBFS`, `Hz`, `RAG ms`, `HTTP 201`, `Reset Demo DB`) in Dashboard View; simplify mobile labels (`Interrupt / Flush` → `Stop Talking`, Red/Amber/Green placement verdict, `"My Approvals & Completed Jobs"`, hide `Reset` on mobile) across [App.tsx](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/frontend/src/App.tsx), [CitationPanel.tsx](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/frontend/src/components/CitationPanel.tsx), and [DevicePlacementTest.tsx](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/frontend/src/components/DevicePlacementTest.tsx).
- [x] **UX-05 — Sticky Header Fix & Gloved Touch Targets (`>= 48px`):** Prevent `.mobile-topbar` from clipping scrolled controls in [index.css](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/frontend/src/index.css); enlarge Camera (`Snap`), Send, quick prompts, and action buttons to `>= 48×48px` with clear visible labels.

### Priority P1 — Vernacular Localization & Actionable Workflows
- [x] **UX-06 — Vernacular UI Mode & Anti-Echo Prompting:** Add mobile UI language switcher (`English | Hinglish | हिंदी | தமிழ் | मराठी`) for tabs, main CTAs, and Confirm/Cancel buttons; refine `SYSTEM_INSTRUCTION` in [gemini_live.py](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/backend/app/gemini_live.py) to eliminate bilingual duplicate sentences in a single turn.
- [x] **UX-07 — Enhanced Action Confirmation & LOTO Safety UX:** Extend pending action TTL (`120s` → `240s`) in [pending_actions.py](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/backend/app/pending_actions.py), add `"Confirm All"` for multi-action staging, and highlight LOTO isolation verification clearly on mechanical/hydraulic work orders.
- [x] **UX-08 — Mobile Shift Handover Brief Viewer & Share:** Render generated `BRIEF-LIVE-*` content in a readable mobile card/sheet with **Copy**, **Web Share / WhatsApp**, and **Read Aloud** actions in [App.tsx](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/frontend/src/App.tsx).
- [x] **UX-09 — Actionable `My Status` & Badge Polish:** Add one-tap `"Troubleshoot by Voice"` on alarmed machines and `"Complete WO"` / `"Reserve Part"` shortcuts in [MyStatusPanel.tsx](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/frontend/src/components/MyStatusPanel.tsx); fix pill wrapping on `390px` screens, scope the `My Status` nav badge to `selectedTech`, and swap manager downtime cost for operator-relevant info.

### Priority P2 — Shop-Floor Resilience & Layout Polish
- [x] **UX-10 — Screen Wake Lock & WebSocket Auto-Reconnect:** Acquire `navigator.wakeLock` during active voice sessions and add exponential-backoff reconnect with a `"Reconnecting..."` status banner in [App.tsx](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/frontend/src/App.tsx).
- [x] **UX-11 — Mic Permission Recovery & Push-to-Talk Fallback:** Show clear mic-unblock instructions when `getUserMedia` is denied (instead of leaving WS half-open) and add an optional **Push-to-Talk (PTT)** mode for >90 dB impulse-noise zones.
- [x] **UX-12 — Mobile-on-Desktop Nav Alignment & Tappable Citations:** Constrain `.mobile-bottom-nav` to `max-width: 640px` centered in [index.css](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/frontend/src/index.css) and make the `N cited` pill on `Voice` tappable to inspect SOP sources directly.
