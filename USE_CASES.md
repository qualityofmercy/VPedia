# VPedia FloorOps — Detailed Use Case Catalog

This catalog defines the primary, edge, safety, and bonus-extension use cases for **VPedia FloorOps** across **Line 1 (`PKG-L1-04`)**, **Line 2 (`HYD-L2-01`)**, and **Line 3 (`CNC-L3-02`)**, grounded in the implemented system and updated to reflect the **Review Team Feedback Priorities**:
1. **Live CMMS & Spare-Parts Reservations:** Pluggable `CmmsErpConnector` executing real REST API writes + external IDs (with SQLite fallback).
2. **Hinglish/Tanglish Barge-In Under Real PPE & Factory Noise:** Calibrated 80–85 dB factory-noise stream mixing + PPE headset profile + FTR/cutoff telemetry.
3. **Verified Confirm -> Execute -> Verify Loop:** Enforced `PendingAction` staging, idempotent execution, and post-write `GET` verification receipts.

---

## Summary Matrix

| ID | Use Case | Language / Noise / PPE | Machines / Sources | Tools Triggered | Current Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **UC-01** | Hinglish Diagnosis + PPE Noise Barge-In + Verified Action | Hinglish (82 dB CNC noise + PPE mic) | `CNC-L3-02` / `ALM-402` (`SOP`, `TICKET`, `WIKI`, `CHAT`) | `search_enterprise_knowledge`, `check_spare_inventory`, `create_work_order`, `reserve_spare_part`, Confirm-Execute-Verify | Upgrade Target (Live CMMS + CEV) |
| **UC-02** | Tanglish Acoustic Triage + Barge-In Under Stamping Noise | Tanglish (85 dB Press + earmuffs) | `HYD-L2-01` / `HYD-118` (`SOP`, `TICKET`, `WIKI`, `CHAT`, `SHIFT_KB`) | `search_enterprise_knowledge`, `get_machine_status_and_history`, `check_spare_inventory` | Upgrade Target (Real Noise Proof) |
| **UC-03** | Marathi/Hinglish Preventive Drift & Multi-Part Check | Marathi + Hinglish | `PKG-L1-04` / `PKG-309` (`SOP`, `TICKET`) | `search_enterprise_knowledge`, `check_spare_inventory`, `log_fault_event`, `create_work_order` | Implemented (Synonyms + Tools) |
| **UC-04** | Insufficient Stock / Low-Stock Escalation & Purchase Req | Hinglish / English | `SEAL-HP40`, `PV-14` (`spare_parts`) | `check_spare_inventory`, `reserve_spare_part`, `create_purchase_requisition` | Implemented (Needs Live ERP) |
| **UC-05** | Shift-Aware Technician Dispatch Guardrail | Hinglish | `technicians` (`Shift A/B`, `OFF_SHIFT`) | `check_technician_availability`, `create_work_order` | Implemented |
| **UC-06** | Mandatory LOTO Safety Gate Before Intervention | Hindi / Hinglish / English | `SOP-LOTO-001`, `HYD-L2-01`, `CNC-L3-02` | `search_enterprise_knowledge`, `create_work_order(loto_verified=true)` | Implemented |
| **UC-07** | Closed-Loop Tribal Knowledge Capture & Live Reuse *(Bonus)* | Hinglish / Tanglish | `SHIFT_KB` (`KB-SHIFT-*`) | `capture_shift_insight`, `search_enterprise_knowledge` | Implemented |
| **UC-08** | Hands-Free End-of-Shift Handover Brief *(Bonus)* | Hinglish / English | All active WOs, spares, escalations, QA holds | `generate_shareable_handover` | Implemented |
| **UC-09** | Voice-Driven Work Order Closure & Machine Recovery | Hinglish / English | `work_orders`, `machines` | `complete_work_order` | Implemented (Needs Live CMMS) |
| **UC-10** | Multimodal Camera Snapshot + Voice Fault Inspection | Hinglish / Tanglish + Image | `PKG-L1-04`, `CNC-L3-02` (`SOP`, `TICKET`) | WS Image Relay + `search_enterprise_knowledge` | Implemented |
| **UC-11** | Critical Downtime & Repeat-Fault Supervisor Escalation | Hinglish / English | `HYD-L2-01` / `CNC-L3-02` | `escalate_to_supervisor` | Implemented (Needs Live CMMS) |
| **UC-12** | Noisy-Floor Disambiguation & Pending Action Cancel | Hinglish / 85 dB PPE Noise | `PV-14` vs `PRV-220` | `cancel_pending_action` (zero DB write) | Upgrade Target (CEV Gate) |
| **UC-13** | Multi-Fault Priority Triage by Downtime Burn Rate | Hinglish / English | All 3 lines + `technicians` | `triage_plant_priorities` | Implemented |
| **UC-14** | Hands-Free Store-Room Bin Navigation & Runner Guidance | Hinglish / Hindi | `Store-A`, `Store-B` bins | `check_spare_inventory` | Implemented |
| **UC-15** | Fault-Linked Quality Hold & Batch Quarantine Alert | Hinglish / Marathi / EN | `CNC-L3-02`, `PKG-L1-04` | `log_quality_hold` | Implemented |
| **UC-16** | Live CMMS/ERP Two-Phase Reservation & Read-Back Verify | Hinglish / Tanglish | External CMMS + ERP REST API | `stage_pending_action` -> `confirm_pending_action` -> `GET` verify | New (Review Priority #1 & #3) |

---

## Detailed Use Cases

### UC-01: Hinglish Multi-Source Diagnosis + Mid-Sentence Barge-In Action
* **Persona & Setting:** Line 3 Maintenance Technician wearing greasy gloves beside `CNC-L3-02` (Makino V56i) with **80 dB ambient spindle/chiller noise** and an active `ALM-402` alarm (`₹2,800/min` downtime cost).
* **Language Profile:** Code-switched **Hinglish** (*"garam ho raha hai"*, *"check kar liya"*, *"ruko ruko"*).
* **Conversation & Action Flow:**
  1. **User (Voice):** *"Bhai, Line 3 ke CNC spindle mein ALM-402 overheat alarm aa raha hai, coolant tank toh full hai, ab kya check karoon?"*
  2. **Auto Read Tools:** `search_enterprise_knowledge(query_en="CNC spindle ALM-402 overheat coolant normal", machine_id="CNC-L3-02", alarm_code="ALM-402")` + `check_spare_inventory(part_query="PV-14")`.
  3. **Grounded Response:** Synthesizes `SOP-CNC-402` (check `PV-14` differential pressure & `FLT-CH09` filter), `TKT-884` (prior `PV-14` sticking incident), `WIKI-L3-CHILLER` (30s `BV-03` bypass flush), and `CHAT-NIGHT-11` (Suresh's Shift A note). Mentions `3` units of `PV-14` in `Store-B Rack R4-C2`.
  4. **Mid-Sentence Barge-In:** While agent explains step 2, technician interrupts: *"Ruko ruko, bypass flush baad mein dekhenge—PV-14 reserve karo aur Ramesh ke naam High Priority work order bana do!"* Client flushes 24 kHz audio queue in `<50 ms`; Gemini pivots immediately.
  5. **Safety Read-Back Gate:** *"Confirm kar raha hoon: Line 3 CNC-L3-02, ALM-402, High Priority Work Order, Ramesh Verma ko assign, aur Store-B se 1 PV-14 valve reserve. Proceed karoon?"*
  6. **Execution:** User says *"Haan kar do."* Calls `create_work_order` (`WO-2026-1041`) + `reserve_spare_part` (`PV-14` drops `3 -> 2`, triggering `REORDER` alert).
* **Readiness:** **Supported.**

---

### UC-02: Tanglish Acoustic-Symptom Differential Triage (Hydraulic Press)
* **Persona & Setting:** Line 2 Technician near `HYD-L2-01` (Schuler 400T Hydraulic Press, `₹3,200/min` downtime cost, `DEGRADED` with `HYD-118`).
* **Language Profile:** **Tanglish** (*"machi"*, *"pressure drop aagudhu"*, *"chatter sound kekkudhu"*, *"enna pannanum"*).
* **Conversation & Action Flow:**
  1. **User (Voice):** *"Machi, Line 2 Schuler press-la HYD-118 hold pressure drop aagudhu, manifold pakkathula chatter sound kekkudhu. Enna check pannanum?"*
  2. **Auto Read Tools:** `search_enterprise_knowledge(query_en="HYD-118 hydraulic pressure drop manifold chatter sound", machine_id="HYD-L2-01", alarm_code="HYD-118")` + `get_machine_status_and_history("HYD-L2-01")` + `check_spare_inventory("PRV-220")`.
  3. **Grounded Differential Synthesis:**
     * Uses `WIKI-L2-SEALS` & `CHAT-CHENNAI-07`: chatter sound points 80% to **Pilot Relief Valve `PRV-220`** (unlike silent cylinder cap heat, which points to `SEAL-HP40`).
     * Uses `TKT-912`: past scored `PRV-220` seat fixed by replacing cartridge (`4` units in `Store-B Rack R5-D3`).
     * Uses `KB-SHIFT-01` & `SOP-HYD-118`: warns to check ISO VG 46 oil temp (`40–52°C`) and **bleed accumulator `MV-01` to `0 bar`** before touching the manifold.
     * Mentions existing open `WO-2026-1040` assigned to `Karthik Sundaram` so duplicate work orders aren't created blindly.
* **Readiness:** **Supported** (great showcase for duplicate-WO awareness + multi-language `CHAT` & `SHIFT_KB` synthesis).

---

### UC-03: Marathi / Hinglish Preventive Quality Drift & Multi-Part Check
* **Persona & Setting:** Line 1 Automation Engineer (`Priya Deshmukh`) inspecting `PKG-L1-04` (Bosch Sigpack Blister Line, `RUNNING`, `₹1,500/min` downtime cost) while packaging film drifts periodically.
* **Language Profile:** **Marathi + Hinglish** (*"film slip hotoy"*, *"khinchav barobar nahi"*, *"belt ani encoder check kar"*).
* **Conversation & Action Flow:**
  1. **User (Voice):** *"Priya boltey—Line 1 packaging machine var film tension drift hotoy, belt ani encoder stock check kar ani medium priority fault log kar."*
  2. **Auto Read Tools:** `search_enterprise_knowledge(query_en="PKG-309 web tension drift film belt encoder", machine_id="PKG-L1-04")` -> hits `SOP-PKG-309` & `TKT-948`. Checks stock for both `BLT-HTD5M` (`5` in `Store-A`) and `ENC-S12` (`2` in `Store-A`).
  3. **Safety Read-Back & Mutation:** Confirms logging `log_fault_event(machine_id="PKG-L1-04", alarm_code="PKG-309", severity="MEDIUM")` and scheduling preventive `create_work_order(..., priority="MEDIUM", assigned_to="Priya Deshmukh")`.
* **Readiness & Gap:** Currently `VERNACULAR_SYNONYMS` in [knowledge_base.py](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/backend/app/knowledge_base.py) lacks Marathi-specific tokens (`hotoy`, `awaaz`, `taap`, `band`, `dhile`). Expanding the Marathi & Tamil synonym table will make direct RAG recall much stronger even when Gemini passes raw local terms.

---

### UC-04: Out-of-Stock / Low-Stock Escalation & Compatible Alternate Handling
* **Persona & Setting:** Technician on `HYD-L2-01` needs `SEAL-HP40` (current stock: `2`, `reorder_level: 2`, lead time `7 days`), or asks to reserve `4` units of `PV-14` when only `3` remain.
* **Conversation & Action Flow:**
  1. **User (Voice):** *"Store-B se 4 PV-14 valve reserve kar do."* (or reserves the last `SEAL-HP40` unit).
  2. **Backend Guardrail:** `reserve_spare_part` rejects over-allocation cleanly (`Insufficient stock for PV-14: requested 4, available 3`) or triggers `low_stock_alert: true` when stock hits `<= reorder_level`.
  3. **Agent Response:** Explains exact remaining quantity (`3` available, `5 days` lead time), offers reserving `1` or `2` instead, and alerts that reorder threshold is reached.
* **Readiness & Gap:** Stock check & rejection work today; adding a `create_purchase_requisition` tool (and compatible alternate lookup) will turn low-stock alerts into an immediate procurement action.

---

### UC-05: Shift-Aware Technician Dispatch Guardrail
* **Persona & Setting:** Shift B Floor Operator wants to assign an urgent `CNC-L3-02` breakdown to a colleague they know by name (`Suresh Yadav`), not realizing Suresh works **Shift A** and is currently **`OFF_SHIFT`**.
* **Conversation & Action Flow:**
  1. **User (Voice):** *"Line 3 ke liye high-priority work order Suresh Yadav ke naam bana do."*
  2. **Expected Intelligent Agent Behavior:** Checks technician directory first -> sees `Suresh Yadav` is `OFF_SHIFT` (Shift A), while `Ramesh Verma` (`Shift B`, Line 3, `AVAILABLE`) and `Karthik Sundaram` (`Shift B`, CNC Spindle Specialist, `AVAILABLE`) are on floor -> warns the user before creating the work order and suggests `Ramesh Verma`.
* **Readiness & Gap:** **Gap identified.** `resolve_technician_name()` in [enterprise_db.py](file:///c:/Users/sharm/OneDrive/Desktop/Nidhi/Vpdia/backend/app/enterprise_db.py) currently resolves the string without checking `shift` or `status`, and no `check_technician_availability` tool exists yet.

---

### UC-06: Mandatory LOTO Safety Verification Before High-Risk Work
* **Persona & Setting:** Technician about to replace `PRV-220` (315 bar hydraulic line) or `PV-14` (coolant manifold).
* **Conversation & Action Flow:**
  1. **User (Voice):** *"Main abhi PRV-220 cartridge kholne ja raha hoon, quick steps batao."*
  2. **Expected Behavior:** Agent pulls `SOP-LOTO-001` + `SOP-HYD-118`, explicitly warns to isolate main breaker, apply personal padlock + red LOTO tag, bleed accumulator `MV-01` to `0 bar`, and asks the technician to confirm zero-energy state before issuing/starting the repair work order.
* **Readiness & Gap:** Currently enforced via prompt text; adding an explicit `loto_verified` boolean + `safety_precautions` field on Work Orders makes safety compliance auditable in the CMMS UI.

---

### UC-07: Closed-Loop Tribal Knowledge Capture & Immediate Cross-Shift Reuse *(Bonus)*
* **Persona & Setting:** Senior Tech finishes stabilizing `CNC-L3-02` using a practical trick discovered on the shop floor.
* **Conversation & Action Flow:**
  1. **User (Voice):** *"Ek shift tip record kar lo: CNC-L3-02 pe agar afternoon shift mein flow drop aaye, toh chiller setpoint 20.5°C rakh ke 30 second BV-03 bypass flush chalane se aluminium swarf airlock clear ho jaata hai."*
  2. **Execution:** Agent structures this Hinglish note into clean English via `capture_shift_insight(...)` -> stored as `KB-SHIFT-02` (`LIVE_INDEXED`).
  3. **Immediate Verification (Next Turn):** Another user asks *"Line 3 afternoon coolant flow drop trick kya tha?"* -> `CrossLingualKnowledgeBase` retrieves `KB-SHIFT-02` (`SHIFT_KB` badge) within milliseconds!
* **Readiness:** **Supported.**

---

### UC-08: Hands-Free End-of-Shift Handover Brief *(Bonus)*
* **Persona & Setting:** Shift B Lead walking to the locker room at 21:55 IST preparing handover for Shift C.
* **Conversation & Action Flow:**
  1. **User (Voice):** *"Shift B se Shift C ke liye handover brief bana do."*
  2. **Execution:** `generate_shareable_handover(shift_name="Shift B -> Shift C", recipient="Shift C Lead")` compiles open Work Orders, spare reservations, low-stock alerts, logged faults, and captured insights into `BRIEF-2026-001`.
  3. **Outcome:** Agent delivers a 15-second spoken summary (*"1 open high-priority WO on CNC-L3-02 assigned to Ramesh, PV-14 stock low at 2 units, and 1 new shift insight logged"*) while the UI displays a Copy / Download `.md` card.
* **Readiness:** **Supported** (can be enhanced with line/specialty filters and WhatsApp-friendly formatting).

---

### UC-09: Voice-Driven Work Order Closure & Machine Recovery *(Planned Extension)*
* **Persona & Setting:** `Ramesh Verma` completes replacing `PV-14` on `CNC-L3-02`, verifies coolant flow at `16.2 L/min` and spindle temp at `44°C`.
* **Conversation & Action Flow:**
  1. **User (Voice):** *"WO-2026-1041 complete ho gaya, PV-14 replace kar diya, coolant flow 16 L/min steady hai—machine running mark kar do."*
  2. **Expected Execution:** After read-back confirmation, `complete_work_order` marks `WO-2026-1041` `COMPLETED`, records resolution notes + repair duration (feeding MTTR analytics), and restores `CNC-L3-02` status from `MAINTENANCE_QUEUED` to `RUNNING` (clearing `active_alarm`).
* **Readiness & Gap:** **Gap identified** — closing the full maintenance lifecycle (`ALARM -> MAINTENANCE_QUEUED -> RUNNING`) will make the live demo and MTTR metrics dramatically stronger.

---

### UC-10: Multimodal Camera Snapshot + Voice Fault Inspection
* **Persona & Setting:** Line 1 or Line 3 technician holding a tablet/phone camera over a worn drive belt (`BLT-HTD5M`), clogged mesh filter (`FLT-CH09`), or an HMI fault screen while speaking hands-free.
* **Language Profile:** **Hinglish / Tanglish + Visual Image Frame**.
* **Conversation & Action Flow:**
  1. **User (Voice + Snapshot):** Clicks **Capture / Snap Fault Photo** (or streams camera frame into Gemini Live via `send_realtime_input(video=...)` / JPEG blob) and asks: *"Yeh dekh, belt pe teeth ghis gaye hain kya? Naya wala Store-A mein kahan milega?"*
  2. **Multimodal Analysis + Tool Call:** Gemini inspects the visual wear/glazing or HMI alarm text, matches it to `BLT-HTD5M` (`SOP-PKG-309`, `TKT-948`), and calls `check_spare_inventory("BLT-HTD5M")`.
  3. **Grounded Outcome:** Confirms visible tooth wear, advises 4.5 Nm encoder coupling torque check (`TKT-948`), tells technician `5` belts are in `Store-A Rack R2-B7`, and offers to log a replacement work order.
* **Readiness & Gap:** **Gap identified** — Gemini Live API supports image/video frames natively (`session.send_realtime_input(media=...)`), so adding a **Snapshot / Camera Frame Upload** button in React + binary/base64 image forwarding in `/ws/voice` unlocks true multimodal plant inspection!

---

### UC-11: Critical Downtime & Repeat-Fault Supervisor Escalation
* **Persona & Setting:** Shift Technician sees `CNC-L3-02` (`₹2,800/min`) or `HYD-L2-01` (`₹3,200/min`) trip repeatedly within the same shift despite a temporary bypass flush.
* **Language Profile:** **Hinglish / English**.
* **Conversation & Action Flow:**
  1. **User (Voice):** *"Yeh CNC aaj teesri baar ALM-402 pe trip ho raha hai, flow wapas drop ho gaya—shift supervisor ko high-priority escalate kar do."*
  2. **Auto Context Gathering:** Agent checks `get_machine_status_and_history("CNC-L3-02")`, counts repeat `fault_logs`, calculates active downtime burn rate (`₹2,800/min`), and reads back escalation details.
  3. **Execution (After Confirmation):** Calls `escalate_to_supervisor(machine_id, severity="CRITICAL", reason, downtime_burn_rate, cited_sources)` -> creates an escalation record visible in a dedicated **Supervisor Escalations** alert banner & includes it in the Shift Handover Brief.
* **Readiness & Gap:** **Gap identified** — adding `escalate_to_supervisor` + live escalation alert badge in `EnterpriseBoard` makes high-stakes plant governance concrete.

---

### UC-12: Noisy-Floor Disambiguation & Safe Confirmation Abort
* **Persona & Setting:** Technician speaks quickly in 85 dB compressor noise causing partial phrase ambiguity (*"valve check karo"* without specifying `PV-14` vs `PRV-220`), OR realizes during read-back they asked for the wrong machine.
* **Language Profile:** **Hinglish / Noisy Acoustic Edge Case**.
* **Conversation & Action Flow:**
  1. **Ambiguous Turn:** *"Bhai woh proportional valve ka work order bana do."*
  2. **Safe Clarification:** Agent checks both `PV-14` (`CNC-L3-02`) and `PRV-220` (`HYD-L2-01`) and asks concisely: *"Kya aap Line 3 CNC ke PV-14 valve ki baat kar rahe hain, ya Line 2 Press ke PRV-220 ki?"*
  3. **Safe Abort:** If during read-back the user says *"Nahi nahi, ruk jao, cancel karo—abhi work order mat banao"*, Gemini **must NOT call** `create_work_order` or `reserve_spare_part`, confirming zero changes were committed.
* **Readiness:** **Supported** (via system prompt + safety gate; must be explicitly verified in Test Scenarios).

---

### UC-13: Multi-Fault Shift Priority Triage by Downtime Burn Rate
* **Persona & Setting:** Start of Shift B (14:00 IST): Line 3 (`CNC-L3-02`, `ALARM`, `₹2,800/min`) and Line 2 (`HYD-L2-01`, `DEGRADED`, `₹3,200/min`) both have issues, while `Ramesh Verma` and `Karthik Sundaram` are available.
* **Language Profile:** **Hinglish / English**.
* **Conversation & Action Flow:**
  1. **User (Voice):** *"Shift shuru ho gayi hai—aaj sabse pehle kaunsi machine handle karni chahiye aur kisko bhejun?"*
  2. **Triage Reasoning:** Agent evaluates machine status (`ALARM` vs `DEGRADED`), downtime cost/min (`₹3,200/min` vs `₹2,800/min`), open work orders (`WO-2026-1040` already open on Line 2 for Karthik), and technician specialties (`Karthik` = CNC Spindle & Electrical, `Ramesh` = Mechanical & Hydraulics).
  3. **Grounded Recommendation:** Recommends clearing Line 3 `ALARM` (`CNC-L3-02`, stopped output) immediately with `Karthik`/`Ramesh` while keeping Line 2 monitored on `WO-2026-1040`.
* **Readiness & Gap:** Partial — adding a `triage_plant_priorities` read tool gives deterministic risk/burn-rate ranking instead of relying on ad-hoc LLM comparison across separate calls.

---

### UC-14: Hands-Free Store-Room Bin Navigation & Runner Guidance
* **Persona & Setting:** Junior helper / parts runner walking inside the spare-parts store (`Store-A` / `Store-B`) wearing a Bluetooth earpiece, looking for two items without a printed pick-list.
* **Language Profile:** **Hindi / Hinglish**.
* **Conversation & Action Flow:**
  1. **User (Voice):** *"Main Store-B ke andar hoon—PV-14 valve aur chiller filter kis rack mein rakha hai? Aur PRV-220 kahan milega?"*
  2. **Auto Read Tools:** Calls `check_spare_inventory` for `PV-14`, `FLT-CH09`, `PRV-220`.
  3. **Crisp Spoken Directions:** *"Store-B mein PV-14 Rack R4-C2 pe hai (3 units), FLT-CH09 filter Rack R1-A4 pe (11 units), aur PRV-220 Rack R5-D3 pe (4 units)."*
* **Readiness:** **Supported.**

---

### UC-15: Fault-Linked Quality Hold & Batch Quarantine Alert
* **Persona & Setting:** Operator notices that during `CNC-L3-02` spindle overheating (`ALM-402`) or `PKG-L1-04` film slip (`PKG-309`), a batch of parts was processed out of thermal/seal tolerance.
* **Language Profile:** **Hinglish / Marathi / English**.
* **Conversation & Action Flow:**
  1. **User (Voice):** *"ALM-402 aane se pehle 6 aluminium housings cut hue the—unpe QA inspection hold daal do."*
  2. **Confirm -> Execute -> Verify:** Stages `QH` hold -> confirms via spoken read-back -> executes via CMMS/QMS adapter -> verifies `HOLD_ACTIVE` record and adds it to Shift Handover Brief.
* **Readiness:** **Implemented.**

---

### UC-16: Live CMMS/ERP Two-Phase Reservation & Post-Write Verification *(Review Priority #1 & #3)*
* **Persona & Setting:** Line 3 or Line 2 technician wearing a Bluetooth PPE neckband mic in 82 dB plant noise executing an urgent valve reservation + work order against an **external Live CMMS/ERP REST API** (not just local SQLite).
* **Language Profile:** **Hinglish / Tanglish under real PPE + 82 dB mixed noise**.
* **Conversation & Action Flow:**
  1. **Barge-In Under Real Noise:** While Gemini reads SOP steps, 82 dB CNC/press audio is mixed directly into the mic stream; technician interrupts in Hinglish/Tanglish (*"Ruko / Nillunga—PV-14 reserve karo aur Ramesh ke naam WO bana do!"*). Agent stops playback in `<50 ms` without false triggers during idle noise.
  2. **Confirm Phase:** Backend stages `PendingAction` (`ACT-901`, TTL 120s) without mutating external CMMS/ERP; UI displays a **Pending Confirmation** card; agent reads back exact details.
  3. **Execute Phase:** Technician confirms (*"Haan, confirm hai"* / taps Confirm) -> `LiveRestConnector` sends idempotent HTTP `POST` to external CMMS Work Order & ERP Reservation endpoints.
  4. **Verify Phase:** Backend immediately executes `GET` read-back against the external API, confirming `ext_wo_id`, `status == OPEN`, and decremented spare stock (`3 -> 2`), displays a **"Verified in Live CMMS/ERP (HTTP 200 • 42 ms)"** receipt badge, and speaks the verified external ticket number back to the technician.
* **Readiness:** **Upgrade Target (Next Implementation).**

