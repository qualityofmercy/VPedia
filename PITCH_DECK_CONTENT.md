# VPedia FloorOps — Filled Pitch Deck Content
**Event:** YourStory presents Build with Google Gemini (with support from Google Cloud, powered by H2S)  
**Team Name:** V-Pedia  
**Team Leader Name:** Nidhi Sharma  

---

## Slide 1 — Title & Problem Statement
* **Team Name:** V-Pedia
* **Team Leader Name:** Nidhi Sharma
* **Problem Statement:**  
  Plant-floor technicians and regional field staff lose **12–22 minutes per machine fault** hunting through fragmented English OEM manuals, past CMMS tickets, engineering wikis, and shift handover chats—then switching to a separate ERP/CMMS terminal to check spare parts and raise work orders. Away from a desk, wearing PPE in 75–85 dB noise, and thinking in Hinglish or regional vernaculars, workers need a **hands-free, real-time voice-to-voice AI Knowledge & Decision Agent** powered by the **Gemini Live API** that understands code-switched speech, synthesizes grounded cross-lingual answers, and executes real backend actions safely.

---

## Slide 2 — Brief about the Idea
**VPedia FloorOps** is a real-time, full-duplex voice-to-voice Knowledge & Action Agent built on **Gemini Live API (`google-genai`)** for discrete and process manufacturing floors (CNC machining, hydraulic presses, automated packaging).

* **Speak Naturally, Hands-Free:** Technicians speak in **Hinglish, Hindi, Tamil/Tanglish, Marathi, or English** beside noisy 80 dB machinery—with natural turn-taking and mid-sentence interruptions (`barge-in`).
* **Cross-Lingual Multi-Source Synthesis:** Translates and grounds vernacular speech across **English OEM SOPs, historical CMMS fault tickets, engineering wikis, and informal shift chats**, responding vocally in the technician's language with source citations.
* **Action-Oriented with Safety Guardrails:** Checks ERP spare-part stock automatically and—after an explicit **spoken read-back confirmation**—creates CMMS work orders, reserves parts (triggering low-stock alerts), logs faults, and captures spoken night-shift workarounds back into the live knowledge base.

---

## Slide 3 — Opportunity & Differentiation
* **How different is it from existing ideas?**
  * Existing enterprise copilots are **text-first, English-biased, passive Q&A bots** requiring screens and keyboards. Legacy voice assistants chain separate ASR -> LLM -> TTS stages with 2–4s lag and break on interruptions or code-switching.
  * **VPedia FloorOps** streams **native audio-to-audio** via Gemini Live API with `<50 ms` barge-in audio flush, adaptive noisy-floor VAD, transparent cross-lingual grounding, and live SQLite/CMMS execution.
* **How will it solve the problem?**
  * Eliminates terminal walks and system switching—compressing fault lookup, spare check, and work-order creation from **~15 minutes to under 5 minutes** while keeping hands on tools and eyes on the machine.
  * Captures tribal knowledge from verbal shift handovers directly into the searchable KB so repeat faults don't stall the next shift.
* **USP of the proposed solution:**
  1. **Sub-second Full-Duplex Vernacular Voice** (Hinglish/Tanglish/Hindi/Marathi/English) with instant mid-sentence interruption.
  2. **Acoustic Plant Resilience** (120 Hz high-pass DSP filter + `StartSensitivity.START_SENSITIVITY_LOW` + 80 dB noise test mode).
  3. **Spoken Read-Back Safety Gate** separating auto-run read lookups from confirmation-gated CMMS/ERP mutations.
  4. **Closed-Loop Tribal Knowledge & Shareable Handover Brief** (Bonus: live KB indexing + one-click Shift Handover Markdown card).

---

## Slide 4 — List of Features Offered
1. **Native Full-Duplex Voice & Instant Barge-In:** 16 kHz `AudioWorklet` capture & 24 kHz ring-queued playback with `<50 ms` buffer flush when interrupted mid-sentence.
2. **Vernacular & Code-Switched Fluency:** Understands Hinglish (*"spindle garam ho raha hai"*), Tanglish (*"chatter sound kekkudhu"*), Hindi, Marathi, and English seamlessly.
3. **Cross-Lingual Hybrid RAG:** Searches across 5 organizational sources (`SOP`, `TICKET`, `WIKI`, `CHAT`, `SHIFT_KB`) with live semantic normalization cards showing how vernacular words mapped to technical concepts.
4. **Confirmation-Gated Action Execution:** Auto-checks machine status & ERP stock (`Store-A`/`Store-B` bins); enforces spoken read-back before creating Work Orders (`WO-2026-*`), reserving parts, or raising low-stock alerts.
5. **Shop-Floor Acoustic Resilience:** Built-in 120 Hz motor-rumble high-pass filter, WebRTC echo/noise suppression, adaptive VAD, and an 80 dB ambient plant noise simulator for live demos.
6. **Live Latency & Commercial ROI Cockpit:** Real-time Voice-to-First-Audio (`ttfb_ms`), RAG retrieval (`rag_ms`), grounding rate, and interactive plant ROI/unit-economics sliders.
7. **Tribal Knowledge Capture & Shift Handover Brief (Bonus):** Converts spoken technician fixes into immediately searchable `KB-SHIFT-*` entries and generates copyable/downloadable Shift Handover Briefs.

---

## Slide 5 — Process Flow / Use-Case Diagram
* **End-to-End Technician Workflow:**
  1. **Voice Input (Hinglish over 80 dB Floor):** *"Line 3 CNC mein ALM-402 overheat aa raha hai, coolant full hai, ab kya check karoon?"*
  2. **Edge Audio Pipeline:** 16 kHz PCM16 `AudioWorklet` + 120 Hz High-Pass DSP -> FastAPI `/ws/voice` -> Gemini Live API.
  3. **Auto Read Tools:** `search_enterprise_knowledge` (hits `SOP-CNC-402`, `TKT-884`, `WIKI-L3-CHILLER`, `CHAT-NIGHT-11`) + `check_spare_inventory` (`PV-14` in Store-B).
  4. **Grounded Spoken Answer + Citations:** Agent responds in crisp Hinglish citing `SOP-CNC-402` & `TKT-884`, while UI displays source excerpts.
  5. **Mid-Sentence Interruption (Barge-In):** Technician interrupts: *"Ruko—PV-14 reserve karo aur Ramesh ke naam High Priority work order bana do!"* -> playback flushes in `<50 ms`.
  6. **Spoken Read-Back Gate:** Agent confirms parameters (*"CNC-L3-02, High Priority, Ramesh Verma, 1x PV-14. Confirm?"*).
  7. **Verified Backend Mutation:** Technician says *"Haan kar do"* -> `WO-2026-1041` created, `PV-14` decremented `3 -> 2 (REORDER ALERT)`, and spoken workaround indexed via `capture_shift_insight`.

---

## Slide 6 — Wireframes / Mockup of the Proposed Solution
**3-Column Operator Cockpit + Telemetry/ROI Strip (Implemented in React 19 + Vite):**
* **Top Control Bar:** Plant & Shift status, Gemini Live connection badge, **Simulate 80dB Noise** toggle, **Field Noise Filter (120Hz + VAD)** toggle, and **Reset Demo DB**.
* **Left Column — Live Voice Console:** Dynamic Voice Orb (`Listening` / `Speaking` / `Barge-In`), RMS mic meter, bilingual live transcript bubbles, text fallback bar, and 6 one-click Hinglish/Tanglish/Bonus demo chips.
* **Center Column — Grounded Understanding & Action Stream:** Semantic normalization chips (`garam -> overheat, thermal`), color-coded evidence cards (`SOP`, `TICKET`, `WIKI`, `CHAT`, `SHIFT_KB`), RAG latency pill, and real-time Verified Backend Action Stream.
* **Right Column — Connected Enterprise Systems:** Tabbed live view of **CMMS Orders**, **ERP Spares & Reorder Alerts**, **Machines & Downtime ₹/min**, and **Tribal KB & Downloadable Shift Handover Brief**.
* **Bottom Strip — Telemetry & Unit Economics:** Live Voice TTFB ms, RAG ms, Barge-Ins, Grounded Turns %, and interactive ROI sliders.

---

## Slide 7 — Mobile-First Floor UI (4 Split Views for Technicians)
Automatically activates on phones/tablets (`<900px`) with a top-bar toggle to switch between **Mobile View** and **Dashboard View**:
1. **Voice Tab:** Oversized glove-friendly **Start Hands-Free Voice** hero button, live Voice Orb & SNR meter, **Interrupt / Flush**, inline **Pending Confirmation Card (`ACT-*` Confirm / Cancel)**, live Marathi/Hinglish/Tanglish transcripts, and Camera **Snap**.
2. **Actions Tab:** Full **Confirm -> Execute -> Verify** history with green `Verified in Live CMMS/ERP (HTTP 200)` receipts, grounded 4-source citations, fuzzy phonetic part-ID resolution (`BLTH t d 5m -> BLT-HTD5M`), and one-tap **Handover Brief**.
3. **My Status Tab:** Operator switcher (`Ramesh Verma • Line 3`, `Karthik Sundaram • Line 2`, `Priya Deshmukh • Line 1`, `All Lines`) filtering directly owned machinery, active alarms, downtime burn (`₹/min`), assigned Work Orders, Escalations/QA Holds, and line spares.
4. **Test Device Tab:** 2-step **Shop-Floor Placement Test** using live Web Audio FFT (`<140 Hz` rumble vs `0.3–3.4 kHz` speech band) — measures 5s machine noise floor + 5s voice from working spot and outputs an **`EXCELLENT` / `ACCEPTABLE` / `POOR — Move Closer`** placement verdict + 15s live Gemini FTR test.

---

## Slide 8 — Architecture Diagram
* **Client Layer (Browser — React 19 + Vite + TypeScript):**
  * **Mobile-First 4-Tab UI (`Voice`, `Actions`, `My Status`, `Test Device`)** + Desktop 3-column floor dashboard toggle
  * `MicCaptureManager` (AudioWorklet 16 kHz PCM16 + `120 Hz` HPF + `2.2 kHz` boost) & `PlantNoiseSimulator` (82/85 dB industrial audio bed)
  * `PcmPlayerQueue` (24 kHz PCM16 scheduled ring buffer + `.unlock()` + instant barge-in `.flush()`) + Web Audio FFT Placement Test
  * WebSocket client (`/ws/voice`) + REST client (`/api/state`, `/api/reset`, `/api/rag/search`)
* **Backend Layer (Google Cloud Run `asia-south1` — FastAPI + Uvicorn):**
  * `GeminiLiveBridge`: Bidirectional WebSocket proxy (`while True:` multi-turn `session.receive()`), latency timers, `interrupted` propagation, camera frame relay, and `usage_metadata`.
  * `ToolRouter` + `PendingActionManager`: Enforces 3-phase **Confirm -> Execute -> Verify** (`AWAITING_CONFIRMATION -> EXECUTED -> VERIFIED | CANCELLED | EXPIRED`) with 120s TTL, fuzzy phonetic part-ID matching (`BLTH t d 5m -> BLT-HTD5M`, `PV 14 -> PV-14`), and post-write `GET` parity receipts.
  * `CrossLingualKnowledgeBase`: BM25 + code-boost + Hinglish/Tanglish/Marathi vernacular synonym normalization across static docs and live `shift_insights`.
  * `CmmsErpConnector` (`LiveRestConnector` + `LocalSqliteConnector` fallback): Connects over HTTP REST (`X-Idempotency-Key`, `409 Conflict` optimistic locking) to standalone External CMMS/ERP Cloud Run service (`vpedia-cmms`).
* **Google Cloud / Vertex AI Layer:**
  * **Vertex AI Gemini Live API** (`gemini-live-2.5-flash-native-audio` via `v1beta1`, `us-central1`) providing native audio-to-audio streaming, multimodal camera snapshot inspection, VAD turn-taking, transcription, and 16 function declarations.

---

## Slide 9 — Technologies Used
* **AI & Multimodal Voice:** Vertex AI Gemini Live API (`gemini-live-2.5-flash-native-audio`, `v1beta1`), `google-genai` Python SDK, `LiveConnectConfig` (`AUDIO` modality, `AudioTranscriptionConfig`, `RealtimeInputConfig` with `START_OF_ACTIVITY_INTERRUPTS` + `START_SENSITIVITY_LOW`, 16 tools + camera frame streaming).
* **Backend & Live CMMS/ERP:** Python, FastAPI, Uvicorn (WebSockets), `httpx` REST Connector (`X-Idempotency-Key` + optimistic locking), `PendingActionManager` CEV state machine, fuzzy phonetic part-ID matcher, Hybrid Cross-Lingual RAG, SQLite, Pytest (13 passing tests).
* **Frontend & PPE Edge Audio:** React 19, TypeScript, Vite, Mobile 4-Tab + Desktop UI, Web Audio API (`AudioWorklet`, `120 Hz` High-Pass + `2.2 kHz` Speech Boost + `DynamicsCompressorNode`, live FFT Placement Test, mic-mixed 82/85 dB factory noise injector, `AudioBufferSourceNode` `<50 ms` flush).
* **Cloud Deployment:** Two live Google Cloud Run services in `asia-south1` (`vpedia-floorops` + `vpedia-cmms`) with Cloud Build CI/CD, Vertex AI Gemini Live API, and enterprise path to AlloyDB / Vertex AI Search / SAP PM / Jira / Odoo REST connectors.

---

## Slide 10 — How Does the Solution Use Gemini Enterprise & How Is the Agent Designed?
* **Gemini Enterprise / Vertex AI Live in Production:**
  * Built on the official `google-genai` SDK (`client.aio.live.connect`), running live on **Vertex AI on Google Cloud** (`GOOGLE_GENAI_USE_VERTEXAI=true`, `v1beta1`) for enterprise IAM, VPC Service Controls, data governance, and regional residency.
  * Structured `types.Tool` declarations (16 tools) separate read-only grounding/triage from staged CMMS/ERP mutations.
* **Agentic Design Pattern (`Listen -> Ground -> Confirm -> Execute -> Verify -> Learn`):**
  1. **Acoustic Turn Detection:** `AutomaticActivityDetection` tuned dynamically (`START_SENSITIVITY_LOW` + `550 ms` silence in PPE noisy-floor mode) + `START_OF_ACTIVITY_INTERRUPTS` for natural barge-in.
  2. **Deterministic Tool-Loop & Live REST Connector:** `ToolRouter` resolves fuzzy spoken part IDs and routes reads/writes through `CmmsErpConnector` (`live_rest` HTTP REST with `X-Idempotency-Key` + `409 Conflict` stock lock, or `local` fallback).
  3. **Backend-Enforced Confirm -> Execute -> Verify Gate:** Mutating tools stage a `PendingAction` (`ACT-*`, 120s TTL) without touching CMMS/ERP; only explicit `confirm_pending_action` (spoken or UI tap) executes and triggers a post-write `GET` verification receipt.
  4. **Closed-Loop Memory:** `capture_shift_insight` immediately indexes spoken workarounds into `CrossLingualKnowledgeBase` for future turns.

---

## Slide 11 — Estimated Implementation Cost & Commercial Viability
* **Unit Economics per Resolved Floor Query:**
  * ~45 seconds bidirectional Flash-tier Gemini Live audio + 2 tool calls = **~₹2.10 ($0.025) per resolved query**.
* **Monthly Operating Cost (10-Line Plant, ~520 queries/month):**
  * Gemini Live API usage: **~₹1,092/month ($13)**
  * Cloud Run + Managed DB/Vector Hosting: **~₹8,000/month ($95)**
  * **Total COGS:** **~₹9,100/month ($110/month)**
* **Pilot Implementation Cost (2–4 Weeks):**
  * **~₹1.5–2.5 Lakh** one-time integration to sync plant SOP PDFs and connect SAP PM / Jira / ERP REST webhooks (prototype already runs live on Cloud Run + Vertex AI).
* **Measurable ROI at Scale:**
  * Saves **~10 minutes/incident** (20 incidents/day × 26 days = **86+ hours/month** saved).
  * At conservative ₹1,000/min effective downtime cost (15% bottleneck attribution) = **₹7.80 Lakh/month net value recovered**.
  * SaaS pricing at **₹45,000/plant/month** yields **>79% gross margin** and **<2-week customer payback**.

---

## Slide 12 — Hackathon Requirements Coverage & Proof Points
* **Live Voice + Natural Turn-Taking & Interruption:** Full-duplex `/ws/voice` AudioWorklet + measured `<50 ms` playback flush + 15s Idle-Noise FTR benchmark proving `0` false triggers + Mobile **Test Device** FFT placement wizard.
* **Non-English / Code-Switched Speech + PPE & Factory Noise:** Hinglish, Tanglish, and Marathi queries verified live on Vertex AI with mic-mixed **82 dB CNC / 85 dB Press** factory noise, `120 Hz` high-pass + `2.2 kHz` speech boost DSP, and `START_SENSITIVITY_LOW` VAD.
* **Grounded Response & Multimodal Inspection:** Semantic normalization (`garam -> overheat`, `satham -> chatter`, `hotoy -> drift`), fuzzy part-ID resolution (`BLTH t d 5m -> BLT-HTD5M`), 4-source citation cards (`SOP`, `TICKET`, `WIKI`, `CHAT`), and camera snapshot (`Snap`) relay.
* **Live CMMS/ERP Action + Confirm -> Execute -> Verify:** Standalone Cloud Run REST service (`vpedia-cmms` with `X-Idempotency-Key` + `409 Conflict` stock lock), staged `PendingAction` (`ACT-*`, 120s TTL), and post-write `GET` verification receipts (`Verified in Live CMMS/ERP`).
* **Mobile-First Split UX & Verified Quality:** Dedicated **Voice**, **Actions**, **My Status**, and **Test Device** mobile tabs + Desktop dashboard toggle. Verified via **13/13 passing `pytest` tests** and **clean Vite/TypeScript production build**.
* **Bonus Extension:** `capture_shift_insight` (voice-to-live-KB) + `generate_shareable_handover` (copyable/downloadable Shift Handover Markdown Brief).

---

## Slide 13 — Thank You
**Thank You!**  
**Team V-Pedia** | Team Leader: **Nidhi Sharma**  
*VPedia FloorOps — Built with Google Gemini & Google Cloud*  
* **Live App (Cloud Run):** https://vpedia-floorops-614616088622.asia-south1.run.app  
* **Live External CMMS/ERP API:** https://vpedia-cmms-614616088622.asia-south1.run.app/docs  
* **GitHub:** https://github.com/qualityofmercy/VPedia
