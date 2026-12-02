# VPedia FloorOps — Test Scenarios Catalog

This document maps all **15 Use Cases** ([USE_CASES.md](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/USE_CASES.md)) to concrete, verifiable **Test Scenarios** across four layers:
1. **Cross-Lingual RAG & Intent Normalization (`TS-RAG-*`)**
2. **Enterprise DB, Safety Guardrails & Workflow Actions (`TS-ACT-*`)**
3. **Full-Duplex Voice, Acoustic Resilience, Barge-In & Multimodal (`TS-VOICE-*`)**
4. **End-to-End UI, Latency Telemetry & Demo Reset (`TS-E2E-*`)**

Each scenario specifies its **Layer**, **Preconditions**, **Input / Steps**, **Expected Output**, and **Implementation Status** (`Ready to Run` vs `Pending Improvement`).

---

## Traceability Matrix (`UC-01` .. `UC-16`)

| Use Case | Primary Test Scenarios | Verification Layer | Status |
| :--- | :--- | :--- | :--- |
| **UC-01** CNC Overheat + Barge-In | `TS-RAG-01`, `TS-ACT-01`, `TS-VOICE-01`, `TS-CEV-01` | Pytest + Live Mic/WS | Implemented (Upgrade to CEV + Live CMMS) |
| **UC-02** Tanglish Hydraulic Triage | `TS-RAG-02`, `TS-ACT-02`, `TS-VOICE-02`, `TS-VOICE-06` | Pytest + Real Noise/PPE | Implemented (Add PPE Noise Proof) |
| **UC-03** Marathi/Hinglish Packaging Drift | `TS-RAG-03`, `TS-ACT-03` | Pytest + Live Mic/WS | Implemented (`pytest` passing) |
| **UC-04** Low-Stock / Over-Allocation | `TS-ACT-04`, `TS-ACT-05` | Pytest + Live ERP | Implemented (`pytest` passing; add Live ERP) |
| **UC-05** Shift-Aware Technician Dispatch | `TS-ACT-06` | Pytest + Tool Router | Implemented (`pytest` passing) |
| **UC-06** Mandatory LOTO Safety Gate | `TS-ACT-07`, `TS-RAG-05` | Pytest + CEV Gate | Implemented (`pytest` passing) |
| **UC-07** Tribal KB Capture & Reuse *(Bonus)* | `TS-RAG-04`, `TS-ACT-08` | Pytest + Live Mic/WS | Implemented (`pytest` passing) |
| **UC-08** Shift Handover Brief *(Bonus)* | `TS-ACT-09`, `TS-E2E-03` | Pytest + UI Export | Implemented (`pytest` passing) |
| **UC-09** Work Order Closure & Recovery | `TS-ACT-10` | Pytest + Live CMMS | Implemented (`pytest` passing; add Live CMMS) |
| **UC-10** Camera Snapshot Inspection | `TS-VOICE-05` | WS Multimodal + UI | Implemented (UI + WS relay built) |
| **UC-11** Supervisor Escalation | `TS-ACT-11` | Pytest + Live CMMS | Implemented (`pytest` passing; add Live CMMS) |
| **UC-12** Disambiguation & Pending Cancel | `TS-VOICE-03`, `TS-CEV-02` | Live Prompt + CEV Cancel | Upgrade Target (`cancel_pending_action`) |
| **UC-13** Shift Priority Burn-Rate Triage | `TS-ACT-13` | Pytest + Tool Router | Implemented (`pytest` passing) |
| **UC-14** Store-Room Bin Navigation | `TS-ACT-14` | Pytest + Live Voice | Implemented (`pytest` passing) |
| **UC-15** Fault-Linked QA Batch Hold | `TS-ACT-15` | Pytest + UI Alert | Implemented (`pytest` passing) |
| **UC-16** Live CMMS/ERP & Confirm-Execute-Verify | `TS-LIVE-01`, `TS-LIVE-02`, `TS-CEV-01`..`03` | Live REST + Pytest + UI | New (Review Priorities #1–#3) |

---

## 1. Cross-Lingual RAG & Intent Normalization (`TS-RAG-*`)

### `TS-RAG-01`: Hinglish Code-Switched CNC Overheat Multi-Source Retrieval (`UC-01`)
* **Layer:** Automated (`pytest` -> `CrossLingualKnowledgeBase.search`)
* **Input:** `query="Line 3 CNC spindle garam ho raha hai ALM-402 coolant flow drop"`, `machine_id="CNC-L3-02"`, `alarm_code="ALM-402"`
* **Expected Result:**
  * Returns `count >= 3` hitting at least 3 distinct `source_type` values (`SOP`, `TICKET`, `WIKI`, `CHAT`).
  * `doc_ids` include `SOP-CNC-402` and `TKT-884`.
  * `understanding.vernacular_mappings` includes `"garam"` -> `["overheat", "thermal", ...]`.
  * `rag_ms < 50.0`.

### `TS-RAG-02`: Tanglish Acoustic-Symptom Differential Retrieval (`UC-02`)
* **Layer:** Automated (`pytest` -> `/api/rag/search`)
* **Input:** `query="Line 2 press HYD-118 pressure kam chatter satham kekkudhu PRV-220"`
* **Expected Result:**
  * Retrieves `SOP-HYD-118`, `TKT-912`, `WIKI-L2-SEALS`, and `CHAT-CHENNAI-07`.
  * `understanding.vernacular_mappings` maps `"satham"` / `"kekkudhu"` -> `sound` / `chatter`, and `"kam"` -> `drop` / `pressure`.

### `TS-RAG-03`: Marathi Packaging Tension Drift Retrieval (`UC-03`)
* **Layer:** Automated (`pytest` -> `CrossLingualKnowledgeBase.search`)
* **Input:** `query="Line 1 packaging film slip hotoy khinchav dhile belt ani encoder"`
* **Expected Result:**
  * `understanding.vernacular_mappings` expands Marathi/Hinglish tokens (`hotoy`, `khinchav`, `dhile`) to English concepts (`drift`, `tension`, `loose`).
  * Top hits include `SOP-PKG-309` and `TKT-948`. *(Requires Marathi synonym expansion in improvement phase.)*

### `TS-RAG-04`: Immediate Live Indexing of Captured Shift Insight (`UC-07`)
* **Layer:** Automated (`pytest`)
* **Steps:**
  1. Call `capture_shift_insight` for `CNC-L3-02` mentioning `"BV-03 bypass flush cleared aluminum swarf airlock"`.
  2. Immediately call `kb.search("BV-03 bypass flush aluminum swarf airlock", machine_id="CNC-L3-02")`.
* **Expected Result:** Newly generated `KB-SHIFT-*` document appears in top results with `source_type == "SHIFT_KB"`.

### `TS-RAG-05`: Cross-Source Safety Document Recall (`UC-06`)
* **Layer:** Automated (`pytest`)
* **Input:** `query="LOTO isolation before replacing PV-14 or hydraulic valve"`
* **Expected Result:** `SOP-LOTO-001` appears in top-2 results with `LOTO` / `PV-14` matched tags.

---

## 2. Enterprise DB, Safety Guardrails & Workflow Actions (`TS-ACT-*`)

### `TS-ACT-01`: Work Order Creation + Machine Status Transition (`UC-01`)
* **Layer:** Automated (`pytest` -> `ToolRouter.execute`)
* **Input:** `create_work_order(machine_id="CNC-L3-02", title="Replace sticking PV-14 valve", priority="HIGH", assigned_to="Ramesh", cited_sources=["SOP-CNC-402", "TKT-884"])`
* **Expected Result:**
  * `result.success == True`, `work_order_id` matches `WO-2026-*`, `assigned_to` resolves to `"Ramesh Verma"`.
  * `CNC-L3-02` machine status updates from `ALARM` to `MAINTENANCE_QUEUED`.
  * UI event `action_executed` + `state_snapshot` emitted.

### `TS-ACT-02`: Machine Status & Duplicate Work Order Check (`UC-02`)
* **Layer:** Automated (`pytest`)
* **Input:** `get_machine_status_and_history(machine_id="HYD-L2-01")`
* **Expected Result:** Returns `found == True`, `active_alarm == "HYD-118"`, and surfaces existing open `WO-2026-1040` (`Karthik Sundaram`) so the agent avoids duplicate ticket creation.

### `TS-ACT-03`: Multi-Part Check & Fault Logging on Running Line (`UC-03`)
* **Layer:** Automated (`pytest`)
* **Steps:** Check `BLT-HTD5M` and `ENC-S12` in `Store-A`, then execute `log_fault_event(machine_id="PKG-L1-04", alarm_code="PKG-309", symptom="Intermittent film tension drift", severity="MEDIUM")`.
* **Expected Result:** Returns stock (`5` belts, `2` encoders in `Store-A`) and persists `FLT-2026-*` in `fault_logs`.

### `TS-ACT-04`: Spare Part Reservation & Low-Stock Reorder Alert (`UC-01`, `UC-04`)
* **Layer:** Automated (`pytest`)
* **Input:** `reserve_spare_part(part_id="PV-14", quantity=1, work_order_id="WO-2026-1041", requested_by="Ramesh Verma")`
* **Expected Result:**
  * `remaining_qty` decrements `3 -> 2` (matching `reorder_level == 2`).
  * `low_stock_alert == True` and `PV-14` appears in `state.low_stock_alerts`.

### `TS-ACT-05`: Over-Allocation Rejection & Purchase Requisition (`UC-04`)
* **Layer:** Automated (`pytest`)
* **Input:** `reserve_spare_part(part_id="PV-14", quantity=4)` when only `3` exist (plus purchase requisition when stock hits reorder threshold).
* **Expected Result:**
  * Returns `success == False` with clear message `"Insufficient stock for PV-14: requested 4, available 3"`; stock remains `3`.
  * *(Improvement)* `create_purchase_requisition` creates a procurement request with vendor lead time (`5 days`).

### `TS-ACT-06`: Shift-Aware Technician Dispatch Guardrail (`UC-05`)
* **Layer:** Automated (`pytest`) *(Pending Improvement)*
* **Input:** `check_technician_availability(name_or_line="Suresh Yadav")` or `create_work_order(..., assigned_to="Suresh Yadav")`.
* **Expected Result:** Warns that `Suresh Yadav` is `Shift A` (`OFF_SHIFT`) and recommends available `Shift B` staff (`Ramesh Verma` on Line 3 or `Karthik Sundaram`).

### `TS-ACT-07`: Auditable LOTO Safety Verification (`UC-06`)
* **Layer:** Automated (`pytest`) *(Pending Improvement)*
* **Input:** Creating a work order on high-energy hydraulic/coolant lines (`HYD-L2-01` / `CNC-L3-02`) with `loto_verified=False` vs `True`.
* **Expected Result:** Captures explicit `loto_verified` status and safety checklist note (`MV-01 bled to 0 bar`, `breaker padlocked`) on the work order record.

### `TS-ACT-08`: Spoken Tribal Knowledge Capture (`UC-07`)
* **Layer:** Automated (`pytest`)
* **Input:** `capture_shift_insight(machine_id="CNC-L3-02", title="...", observation="...", language_origin="Hinglish")`
* **Expected Result:** Persists `KB-SHIFT-*` with `status == "LIVE_INDEXED"` and emits `action_executed`.

### `TS-ACT-09`: Shareable Shift Handover Brief Compilation (`UC-08`)
* **Layer:** Automated (`pytest`)
* **Input:** `generate_shareable_handover(shift_name="Shift B -> Shift C", recipient="Shift C Lead")`
* **Expected Result:** Generates `BRIEF-2026-*` Markdown containing open WOs, reservations, low-stock reorder alerts, fault logs, and shift insights.

### `TS-ACT-10`: Work Order Closure & Machine Recovery (`UC-09`)
* **Layer:** Automated (`pytest`) *(Pending Improvement)*
* **Input:** `complete_work_order(work_order_id="WO-2026-1041", resolution_notes="Replaced PV-14, flow 16.2 L/min", downtime_minutes=18)`
* **Expected Result:** Marks WO `COMPLETED`, stores MTTR minutes, restores `CNC-L3-02` to `RUNNING`, and clears `active_alarm`.

### `TS-ACT-11`: Critical Downtime Supervisor Escalation (`UC-11`)
* **Layer:** Automated (`pytest`) *(Pending Improvement)*
* **Input:** `escalate_to_supervisor(machine_id="CNC-L3-02", reason="3rd repeat ALM-402 trip in Shift B", severity="CRITICAL")`
* **Expected Result:** Persists `ESC-2026-*` with calculated downtime burn rate (`₹2,800/min`), cited fault count, and surfaces alert in `EnterpriseBoard`.

### `TS-ACT-12`: Confirmation Abort Preserves DB State (`UC-12`)
* **Layer:** Live Agent + Integration
* **Steps:** Request Work Order creation, wait for spoken read-back, reply *"Nahi, galat machine hai, cancel karo"*.
* **Expected Result:** `work_orders` count and `spare_parts` quantities remain **unchanged**.

### `TS-ACT-13`: Multi-Fault Burn-Rate Priority Triage (`UC-13`)
* **Layer:** Automated (`pytest`) *(Pending Improvement)*
* **Input:** `triage_plant_priorities()` across seeded `CNC-L3-02`, `HYD-L2-01`, `PKG-L1-04`.
* **Expected Result:** Ranks lines by active alarm severity (`ALARM` > `DEGRADED` > `RUNNING`) + downtime cost (`₹/min`) + open WOs, and pairs with available `Shift B` specialists.

### `TS-ACT-14`: Multi-Part Store-Room Bin Navigation (`UC-14`)
* **Layer:** Automated (`pytest` -> `check_spare_inventory`)
* **Input:** Sequential queries for `PV-14`, `FLT-CH09`, `PRV-220` with `warehouse_hint="Store-B"`.
* **Expected Result:** Returns exact bins (`Rack R4-C2`, `Rack R1-A4`, `Rack R5-D3`) and current quantities (`3`, `11`, `4`).

### `TS-ACT-15`: Fault-Linked Quality Hold (`UC-15`)
* **Layer:** Automated (`pytest`) *(Pending Improvement)*
* **Input:** `log_quality_hold(machine_id="CNC-L3-02", batch_ref="4 aluminium housings", reason="Machined during ALM-402 thermal spike")`
* **Expected Result:** Persists `QH-2026-*` (`HOLD_ACTIVE`) linked to `CNC-L3-02` and includes it in `generate_shareable_handover`.

---

## 3. Full-Duplex Voice, Acoustic Resilience & Multimodal (`TS-VOICE-*`)

### `TS-VOICE-01`: Live Hinglish Turn-Taking & Mid-Sentence Barge-In (`UC-01`)
* **Precondition:** `GEMINI_API_KEY` configured; Chrome/Edge mic permission granted.
* **Steps:**
  1. Click **Connect & Start Mic** and ask the Hinglish `ALM-402` question.
  2. While agent audio is actively playing (`orb.speaking`), speak *"Ruko ruko, PV-14 reserve karo aur Ramesh ke naam work order bana do!"*
* **Expected Result:**
  * Gemini emits `interrupted`; `PcmPlayerQueue.flush()` stops playback in `<50 ms`.
  * `Barge-Ins` counter increments; transcript pivots cleanly without repeating interrupted steps.

### `TS-VOICE-02`: 80 dB Plant Noise Simulator + Field Filter Resilience (`UC-01`, `UC-02`)
* **Steps:**
  1. Enable **Simulate 80dB Noise** and **Field Noise Filter: ON** (`noisy_mode=true`).
  2. Speak a Tanglish or Hinglish query clearly near the mic.
* **Expected Result:**
  * Backend configures `StartSensitivity.START_SENSITIVITY_LOW` + `silence_duration_ms=550`.
  * Client applies 120 Hz high-pass filter; ambient machine hum does not trigger false empty turns, and Gemini transcribes & answers accurately.

### `TS-VOICE-03`: Ambiguous Query Clarification Under Noise (`UC-12`)
* **Input (Voice):** *"Proportional valve ka stock check karo."*
* **Expected Result:** Agent asks concise clarifying question (`PV-14` on Line 3 CNC vs `PRV-220` on Line 2 Press) instead of guessing blindly.

### `TS-VOICE-04`: Missing API Key Graceful Error Handling
* **Precondition:** `GEMINI_API_KEY` unset in `backend/.env`.
* **Steps:** Click **Connect & Start Mic**.
* **Expected Result:** `/ws/voice` returns `{"type": "error", "code": "MISSING_API_KEY", ...}` cleanly without server crash; UI displays actionable banner while local RAG preview remains functional.

### `TS-VOICE-05`: Multimodal Camera Snapshot + Voice Inspection (`UC-10`)
* **Layer:** Live WS + UI *(Pending Improvement)*
* **Steps:** Capture/upload photo of worn belt teeth (`BLT-HTD5M`) or HMI `ALM-402` screen and ask *"Yeh belt change karni padegi kya? Store-A mein stock hai?"*
* **Expected Result:** Image frame forwards to Gemini Live session; agent identifies worn teeth / alarm code, calls `check_spare_inventory`, and replies in user's language with bin location.

---

## 4. End-to-End UI, Latency Telemetry & Demo Hygiene (`TS-E2E-*`)

### `TS-E2E-01`: Visible Latency & Grounding Telemetry (`UC-01`)
* **Steps:** Complete 2 voice/text turns against Gemini Live API.
* **Expected Result:** Bottom HUD displays non-zero `Voice-to-First-Audio (ttfb_ms)`, `Cross-Lingual RAG (rag_ms)`, `Grounded Turns`, and session estimated cost (`₹`).

### `TS-E2E-02`: Demo State Reset Isolation
* **Steps:** Create a Work Order + reserve `PV-14` + capture a shift insight -> click **Reset Demo DB** (`POST /api/reset`).
* **Expected Result:** Work orders revert to 2 seeded records (`WO-2026-1039`, `WO-2026-1040`), `PV-14` restores to `3`, and UI action feed/transcripts clear cleanly for the next judge demo.

### `TS-E2E-03`: Handover Brief Copy & Markdown Export (`UC-08`)
* **Steps:** Open **Tribal KB & Brief** tab -> click **Generate Handover Brief** -> click **Copy** and **.md**.
* **Expected Result:** Clipboard receives valid Markdown and browser downloads `BRIEF-2026-*.md`.

---

## 5. Live CMMS/ERP Integration, Confirm-Execute-Verify & PPE Noise Proof (`TS-LIVE-*`, `TS-CEV-*`, `TS-VOICE-06`)

### `TS-LIVE-01`: Live External CMMS Work Order REST Sync (`UC-01`, `UC-16`)
* **Layer:** Automated Integration (`pytest` against `LiveRestConnector` + External CMMS API)
* **Steps:** Configure `CMMS_MODE=live_rest` pointing to the external CMMS/ERP REST service -> confirm a staged `create_work_order` action.
* **Expected Result:**
  * Backend sends HTTP `POST` with `X-Idempotency-Key` header and receives HTTP `201` + `external_wo_id`.
  * Immediate post-write `GET /work-orders/{external_wo_id}` returns `200 OK` matching `machine_id`, `priority`, and `assigned_to`.
  * Retrying with the same `X-Idempotency-Key` does not create a duplicate work order.

### `TS-LIVE-02`: Live ERP Spare-Part Reservation & Optimistic Lock (`UC-04`, `UC-16`)
* **Layer:** Automated Integration (`pytest`)
* **Steps:** Execute two concurrent `reserve_spare_part` requests for the final remaining unit of `SEAL-HP40` (`qty_available = 1`).
* **Expected Result:** Exactly one reservation succeeds (`200 OK`, stock `1 -> 0`), the second fails cleanly (`409 Conflict` / insufficient stock), and post-write `GET` verification confirms `qty_available == 0`.

### `TS-CEV-01`: Enforced Confirm -> Execute -> Verify Loop (`UC-16`)
* **Layer:** Automated (`pytest`) + Live UI
* **Steps:**
  1. Trigger a mutating request (`create_work_order` or `reserve_spare_part`) without confirmation.
  2. Verify `PendingAction` (`ACT-*`) is staged (`status == "AWAITING_CONFIRMATION"`) and **0 rows** changed in CMMS/ERP.
  3. Call `confirm_pending_action(pending_id)` (via voice confirmation or UI Confirm tap).
* **Expected Result:**
  * Phase transitions `AWAITING_CONFIRMATION -> EXECUTED -> VERIFIED`.
  * Audit receipt includes `external_id`, `http_status`, `verify_ms`, and `verified_at`; UI renders green **Verified in Live CMMS/ERP** badge.

### `TS-CEV-02`: Pending Action Cancel & TTL Expiry (`UC-12`)
* **Layer:** Automated (`pytest`)
* **Steps:** Stage a `PendingAction`, then invoke `cancel_pending_action(pending_id)` (or advance clock past `ttl_sec=120`).
* **Expected Result:** `PendingAction` transitions to `CANCELLED` / `EXPIRED`; attempting `confirm_pending_action` afterward is rejected; external CMMS/ERP state remains untouched.

### `TS-VOICE-06`: Hinglish & Tanglish Barge-In Under Real PPE & 82 dB Factory Noise (`UC-01`, `UC-02`, `UC-16`)
* **Layer:** Live Acoustic Benchmark + WebSocket Mic-Mixer Test
* **Steps:**
  1. Enable **PPE Headset Profile** (`120 Hz` high-pass + speech-band emphasis) and **Mic-Mixed 82 dB Recorded Factory Noise** (CNC spindle + hydraulic press ambient WAV injected directly into the 16 kHz capture graph at `+8 dB SNR`).
  2. Run 15 seconds of idle 82 dB factory noise with no speech -> verify **False-Trigger Rate (FTR) == 0**.
  3. Play/speak Hinglish & Tanglish diagnostic queries (`"Line 3 CNC ALM-402 garam ho raha hai"` / `"Line 2 press-la chatter satham kekkudhu"`).
  4. Interrupt Gemini mid-sentence in Hinglish and Tanglish while 82 dB noise remains active.
* **Expected Result:**
  * Playback flushes in `<50 ms`; `interrupted` event acknowledged by Gemini; agent pivots immediately to the interrupted instruction without false noise triggers.
  * Benchmark panel logs measured **FTR**, **Flush Latency (`ms`)**, **Interrupt RTT (`ms`)**, and **Pivot Pass/Fail**.
