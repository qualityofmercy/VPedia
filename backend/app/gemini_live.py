"""Gemini Live API bidirectional audio session manager via google-genai."""

from __future__ import annotations

import asyncio
import base64
import json
import os
import time
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect
from google import genai
from google.genai import types

from .acoustic_metrics import AcousticBenchmarkTracker
from .connector import CmmsErpConnector, LocalSqliteConnector
from .enterprise_db import EnterpriseDB
from .tools import ToolRouter, build_gemini_tools

SYSTEM_INSTRUCTION = """You are VPedia FloorOps, a real-time hands-free voice AI Knowledge & Decision Agent for manufacturing plant-floor technicians and maintenance engineers.

CORE BEHAVIOR:
1. LANGUAGE & REGISTER:
   - Automatically understand and respond in the exact language or code-switched mix the user speaks (Hinglish, Hindi, Tamil/Tanglish, Marathi, or English).
   - Respond ONCE in the user's spoken language/mix. NEVER repeat, duplicate, or translate the same answer into a second language in the same turn (for example, do not answer in Hindi and then repeat the same sentence in English).
   - Keep spoken answers crisp, practical, and step-by-step (2-4 short sentences per turn) because the technician is standing beside noisy machinery wearing PPE.
2. MULTI-SOURCE GROUNDING:
   - For any technical question, fault, alarm, or procedure, ALWAYS call `search_enterprise_knowledge` first (translating or adding English technical keywords into `query_en` alongside any machine ID or alarm code).
   - When spare parts or stock availability are relevant, call `check_spare_inventory`.
   - Always cite the exact source IDs verbally (for example: "SOP-CNC-402 aur past ticket TKT-884 ke hisaab se...").
3. ENFORCED CONFIRM -> EXECUTE -> VERIFY LOOP:
   - Before assigning a work order, call `check_technician_availability` so OFF_SHIFT technicians are not assigned by mistake.
   - Use `triage_plant_priorities` when asked which machine or line needs attention first.
   - Calling any mutating tool (`create_work_order`, `complete_work_order`, `reserve_spare_part`, `create_purchase_requisition`, `log_fault_event`, `escalate_to_supervisor`, `log_quality_hold`, `capture_shift_insight`) STAGES a PendingAction (`pending_id`) without modifying CMMS/ERP yet.
   - Read back the `read_back_summary` concisely and ask for explicit confirmation ("haan", "yes", "kar do", "confirm").
   - ONLY after explicit confirmation, call `confirm_pending_action(pending_id)` to execute and run post-write GET verification, then speak the verified `external_id` back to the technician. If the technician cancels or corrects the request, call `cancel_pending_action(pending_id)`.
   - Before mechanical/hydraulic work orders, mention critical LOTO / zero-energy precautions from `SOP-LOTO-001` and set `loto_verified` only when the technician confirms isolation.
4. MULTIMODAL SNAPSHOT INSPECTION:
   - When the technician shares a camera image/snapshot (e.g. worn belt, clogged filter, HMI alarm screen), inspect the visual evidence, cross-check `search_enterprise_knowledge` and `check_spare_inventory`, and answer concisely in the user's language.
5. BONUS KNOWLEDGE CAPTURE & HANDOVER:
   - When a technician shares a workaround or asks to record a tip, call `capture_shift_insight` and confirm it is indexed for the next shift.
   - When asked for a shift summary or handover, call `generate_shareable_handover`.
6. NATURAL TURN-TAKING & INTERRUPTIONS:
   - If interrupted mid-sentence, stop immediately and respond directly to the technician's new instruction without repeating old steps."""


class GeminiLiveBridge:
    """Bridges browser WebSocket audio/control stream to a Gemini Live API session."""

    def __init__(self, connector: CmmsErpConnector | EnterpriseDB, tool_router: ToolRouter) -> None:
        if isinstance(connector, EnterpriseDB):
            self.connector: CmmsErpConnector = LocalSqliteConnector(connector)
        else:
            self.connector = connector
        self.tool_router = tool_router

    def _build_system_instruction(self, tech_name: str | None = None, ui_lang: str | None = None) -> str:
        lang_map = {
            "en": "English",
            "hinglish": "Hinglish (natural Hindi-English mix)",
            "hi": "Hindi",
            "ta": "Tamil / Tanglish",
            "mr": "Marathi",
        }
        instruction = SYSTEM_INSTRUCTION
        if ui_lang and ui_lang.lower() in lang_map:
            instruction += f"\n- UI Language Preference: {lang_map[ui_lang.lower()]} (still mirror whatever language the worker speaks)."

        clean_name = (tech_name or "").strip()
        if not clean_name or clean_name.upper() == "ALL":
            return instruction

        try:
            state = self.connector.get_full_state()
        except Exception:
            return instruction

        tech = next(
            (t for t in state.get("technicians", []) if str(t.get("name", "")).lower() == clean_name.lower()),
            None,
        )
        if not tech:
            return instruction

        line_filter = str(tech.get("assigned_line", "")).lower()
        assigned_machines = [
            m
            for m in state.get("machines", [])
            if line_filter and line_filter in str(m.get("line", "")).lower()
        ]
        machine_summary = (
            ", ".join(
                f"{m['machine_id']} ({m['name']} — {m['status']}"
                + (f", alarm {m['active_alarm']}" if m.get("active_alarm") else "")
                + ")"
                for m in assigned_machines
            )
            if assigned_machines
            else "All plant lines"
        )
        langs = ", ".join(tech.get("languages") or ["Hinglish", "English"])
        context_block = (
            "\n\nACTIVE FLOOR TECHNICIAN CONTEXT:\n"
            f"- Logged-in Technician: {tech['name']} ({tech.get('role', 'Technician')})\n"
            f"- Assigned Line & Shift: {tech.get('assigned_line', 'Plant Floor')} | {tech.get('shift', '')} ({tech.get('status', 'AVAILABLE')})\n"
            f"- Preferred Languages: {langs}\n"
            f"- Directly Responsible Machine(s): {machine_summary}\n"
            "- CONTEXT RULES:\n"
            f"  * When the technician says 'my machine' / 'meri machine' / 'yahan alarm hai' without naming a machine ID, default to their assigned machine(s) above.\n"
            f"  * Default `requested_by`, `reported_by`, and `captured_by` to '{tech['name']}' unless another person is named.\n"
            f"  * If asked to assign a work order to '{tech['name']}' for a machine OUTSIDE {tech.get('assigned_line', 'their line')}, briefly flag the line mismatch before staging or confirming."
        )
        return instruction + context_block

    def _build_config(
        self,
        noisy_mode: bool = False,
        voice_name: str = "Kore",
        tech_name: str | None = None,
        ui_lang: str | None = None,
    ) -> types.LiveConnectConfig:
        start_sens = (
            types.StartSensitivity.START_SENSITIVITY_LOW
            if noisy_mode
            else types.StartSensitivity.START_SENSITIVITY_HIGH
        )
        return types.LiveConnectConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice_name)
                )
            ),
            system_instruction=self._build_system_instruction(tech_name=tech_name, ui_lang=ui_lang),
            tools=build_gemini_tools(),
            input_audio_transcription=types.AudioTranscriptionConfig(),
            output_audio_transcription=types.AudioTranscriptionConfig(),
            realtime_input_config=types.RealtimeInputConfig(
                automatic_activity_detection=types.AutomaticActivityDetection(
                    disabled=False,
                    start_of_speech_sensitivity=start_sens,
                    end_of_speech_sensitivity=types.EndSensitivity.END_SENSITIVITY_HIGH,
                    prefix_padding_ms=120,
                    silence_duration_ms=550 if noisy_mode else 450,
                ),
                activity_handling=types.ActivityHandling.START_OF_ACTIVITY_INTERRUPTS,
            ),
        )

    async def handle_websocket(
        self,
        websocket: WebSocket,
        noisy_mode: bool = False,
        voice_name: str = "Kore",
        model_override: str | None = None,
        tech_name: str | None = None,
        ui_lang: str | None = None,
    ) -> None:
        await websocket.accept()

        api_key = os.getenv("GEMINI_API_KEY", "").strip()
        use_vertex = os.getenv("GOOGLE_GENAI_USE_VERTEXAI", "").strip().lower() == "true"
        if not api_key and not use_vertex:
            await websocket.send_json(
                {
                    "type": "error",
                    "code": "MISSING_API_KEY",
                    "message": "GEMINI_API_KEY is not set in backend/.env or environment. Add your key to stream live audio.",
                }
            )
            await websocket.close(code=1008)
            return

        default_model = "gemini-live-2.5-flash-native-audio" if use_vertex else "gemini-live-2.5-flash-preview"
        model = (model_override or os.getenv("GEMINI_LIVE_MODEL") or default_model).strip()
        if use_vertex:
            client_kwargs: dict[str, Any] = {
                "vertexai": True,
                "project": os.getenv("GOOGLE_CLOUD_PROJECT", "").strip() or None,
                "location": os.getenv("GOOGLE_CLOUD_LOCATION", "us-central1").strip(),
                "http_options": {"api_version": "v1beta1"},
            }
        else:
            client_kwargs = {
                "api_key": api_key,
                "http_options": {"api_version": "v1beta"},
            }

        client = genai.Client(**client_kwargs)
        config = self._build_config(
            noisy_mode=noisy_mode,
            voice_name=voice_name,
            tech_name=tech_name,
            ui_lang=ui_lang,
        )

        turn_metrics: dict[str, Any] = {
            "last_user_activity_ts": None,
            "first_audio_sent": False,
            "rag_ms": 0.0,
            "tool_ms": 0.0,
        }
        acoustic_tracker = AcousticBenchmarkTracker()

        try:
            async with client.aio.live.connect(model=model, config=config) as session:
                await websocket.send_json(
                    {
                        "type": "session_ready",
                        "model": model,
                        "noisy_mode": noisy_mode,
                        "voice": voice_name,
                        "technician": tech_name,
                    }
                )

                async def upstream_loop() -> None:
                    while True:
                        msg = await websocket.receive()
                        if msg.get("type") == "websocket.disconnect":
                            break

                        raw_bytes = msg.get("bytes")
                        if raw_bytes:
                            if turn_metrics["last_user_activity_ts"] is None:
                                turn_metrics["last_user_activity_ts"] = time.perf_counter()
                                turn_metrics["first_audio_sent"] = False
                            await session.send_realtime_input(
                                audio=types.Blob(data=raw_bytes, mime_type="audio/pcm;rate=16000")
                            )
                            continue

                        raw_text = msg.get("text")
                        if raw_text:
                            payload = json.loads(raw_text)
                            ev_type = payload.get("type")
                            if ev_type == "text":
                                text_val = str(payload.get("text", "")).strip()
                                if text_val:
                                    turn_metrics["last_user_activity_ts"] = time.perf_counter()
                                    turn_metrics["first_audio_sent"] = False
                                    turn_metrics["rag_ms"] = 0.0
                                    turn_metrics["tool_ms"] = 0.0
                                    await websocket.send_json(
                                        {
                                            "type": "transcript",
                                            "role": "user",
                                            "text": text_val,
                                            "final": True,
                                        }
                                    )
                                    await session.send_client_content(
                                        turns=types.Content(
                                            role="user",
                                            parts=[types.Part.from_text(text=text_val)],
                                        ),
                                        turn_complete=True,
                                    )
                            elif ev_type == "image":
                                b64_data = str(payload.get("data", "")).strip()
                                mime_type = str(payload.get("mime_type", "image/jpeg")).strip() or "image/jpeg"
                                prompt_text = str(payload.get("prompt", "")).strip()
                                if b64_data:
                                    img_bytes = base64.b64decode(b64_data)
                                    turn_metrics["last_user_activity_ts"] = time.perf_counter()
                                    turn_metrics["first_audio_sent"] = False
                                    await session.send_realtime_input(
                                        media=types.Blob(data=img_bytes, mime_type=mime_type)
                                    )
                                    await websocket.send_json(
                                        {
                                            "type": "transcript",
                                            "role": "user",
                                            "text": f"[Camera Snapshot Sent] {prompt_text}".strip(),
                                            "final": True,
                                        }
                                    )
                                    if prompt_text:
                                        await session.send_client_content(
                                            turns=types.Content(
                                                role="user",
                                                parts=[types.Part.from_text(text=prompt_text)],
                                            ),
                                            turn_complete=True,
                                        )
                            elif ev_type == "benchmark_idle_start":
                                dur = float(payload.get("duration_sec", 15.0))
                                snap = acoustic_tracker.start_idle_window(duration_sec=dur)
                                await websocket.send_json({"type": "acoustic_metrics", "metrics": snap})
                            elif ev_type == "benchmark_idle_end":
                                snap = acoustic_tracker.end_idle_window()
                                await websocket.send_json({"type": "acoustic_metrics", "metrics": snap})
                            elif ev_type == "barge_in_probe":
                                acoustic_tracker.mark_barge_in_probe(payload.get("language"))
                            elif ev_type == "audio_stream_end":
                                turn_metrics["last_user_activity_ts"] = time.perf_counter()
                                turn_metrics["first_audio_sent"] = False
                                await session.send_realtime_input(audio_stream_end=True)

                async def downstream_loop() -> None:
                    while True:
                        received_any = False
                        async for response in session.receive():
                            received_any = True
                            server_content = response.server_content
                            if server_content:
                                if server_content.interrupted:
                                    turn_metrics["first_audio_sent"] = False
                                    turn_metrics["last_user_activity_ts"] = time.perf_counter()
                                    snap = acoustic_tracker.record_barge_in()
                                    await websocket.send_json({"type": "interrupted", "acoustic_metrics": snap})

                                if server_content.input_transcription and server_content.input_transcription.text:
                                    txt = server_content.input_transcription.text
                                    if acoustic_tracker.idle_active and txt.strip():
                                        snap = acoustic_tracker.record_false_trigger("transcript_during_idle_noise")
                                        await websocket.send_json({"type": "acoustic_metrics", "metrics": snap})
                                    turn_metrics["last_user_activity_ts"] = time.perf_counter()
                                    turn_metrics["first_audio_sent"] = False
                                    await websocket.send_json(
                                        {
                                            "type": "transcript",
                                            "role": "user",
                                            "text": txt,
                                            "final": bool(getattr(server_content.input_transcription, "finished", False)),
                                        }
                                    )

                                if server_content.output_transcription and server_content.output_transcription.text:
                                    await websocket.send_json(
                                        {
                                            "type": "transcript",
                                            "role": "assistant",
                                            "text": server_content.output_transcription.text,
                                            "final": bool(getattr(server_content.output_transcription, "finished", False)),
                                        }
                                    )

                                if server_content.model_turn and server_content.model_turn.parts:
                                    for part in server_content.model_turn.parts:
                                        if part.inline_data and part.inline_data.data:
                                            if not turn_metrics["first_audio_sent"]:
                                                turn_metrics["first_audio_sent"] = True
                                                base_ts = turn_metrics["last_user_activity_ts"]
                                                ttfb_ms = (
                                                    round((time.perf_counter() - base_ts) * 1000, 1)
                                                    if base_ts
                                                    else 0.0
                                                )
                                                await websocket.send_json(
                                                    {
                                                        "type": "latency",
                                                        "ttfb_ms": ttfb_ms,
                                                        "rag_ms": turn_metrics["rag_ms"],
                                                        "tool_ms": turn_metrics["tool_ms"],
                                                    }
                                                )
                                            await websocket.send_bytes(part.inline_data.data)

                                if server_content.turn_complete:
                                    turn_metrics["last_user_activity_ts"] = None
                                    turn_metrics["first_audio_sent"] = False
                                    await websocket.send_json({"type": "turn_complete"})

                            if response.tool_call and response.tool_call.function_calls:
                                function_responses: list[types.FunctionResponse] = []
                                for fc in response.tool_call.function_calls:
                                    fc_args = dict(fc.args) if fc.args else {}
                                    await websocket.send_json(
                                        {"type": "tool_start", "tool": fc.name, "args": fc_args}
                                    )
                                    exec_out = await asyncio.to_thread(self.tool_router.execute, fc.name, fc_args)
                                    turn_metrics["tool_ms"] = round(
                                        turn_metrics["tool_ms"] + exec_out["tool_ms"], 2
                                    )
                                    if fc.name == "search_enterprise_knowledge":
                                        turn_metrics["rag_ms"] = exec_out["result"].get("rag_ms", 0.0)

                                    for ev in exec_out["ui_events"]:
                                        await websocket.send_json(ev)

                                    if exec_out["is_mutating"] and exec_out["result"].get("success"):
                                        await websocket.send_json(
                                            {"type": "state_snapshot", "state": self.connector.get_full_state()}
                                        )

                                    function_responses.append(
                                        types.FunctionResponse(
                                            id=fc.id,
                                            name=fc.name,
                                            response={"result": exec_out["result"]},
                                        )
                                    )

                                await session.send_tool_response(function_responses=function_responses)

                            if response.usage_metadata:
                                usage = response.usage_metadata
                                await websocket.send_json(
                                    {
                                        "type": "usage",
                                        "total_token_count": getattr(usage, "total_token_count", 0) or 0,
                                        "prompt_token_count": getattr(usage, "prompt_token_count", 0) or 0,
                                        "response_token_count": getattr(usage, "response_token_count", 0) or 0,
                                    }
                                )
                        if not received_any:
                            break

                up_task = asyncio.create_task(upstream_loop())
                down_task = asyncio.create_task(downstream_loop())
                done, pending = await asyncio.wait(
                    {up_task, down_task}, return_when=asyncio.FIRST_COMPLETED
                )
                for task in pending:
                    task.cancel()
                for task in done:
                    exc = task.exception()
                    if exc and not isinstance(exc, WebSocketDisconnect):
                        raise exc

        except WebSocketDisconnect:
            return
        except Exception as exc:
            try:
                await websocket.send_json(
                    {
                        "type": "error",
                        "code": "LIVE_SESSION_ERROR",
                        "message": str(exc),
                    }
                )
            except Exception:
                pass
