"""Gemini Live API FunctionDeclarations and tool execution router."""

from __future__ import annotations

import time
from typing import Any

from google.genai import types

from .connector import CmmsErpConnector, LocalSqliteConnector
from .enterprise_db import EnterpriseDB
from .knowledge_base import CrossLingualKnowledgeBase
from .pending_actions import STAGED_MUTATING_TOOLS, PendingActionManager

MUTATING_TOOLS = STAGED_MUTATING_TOOLS | {"confirm_pending_action", "generate_shareable_handover"}


def build_gemini_tools() -> list[types.Tool]:
    """Return all FunctionDeclarations exposed to Gemini Live API."""
    declarations = [
        types.FunctionDeclaration(
            name="search_enterprise_knowledge",
            description=(
                "Search across OEM SOP manuals, past CMMS fault tickets, engineering wikis, "
                "shift handover chats, and live captured shift insights. Always translate or "
                "include English technical keywords in query_en even when the user speaks Hinglish/Hindi/Tamil."
            ),
            parameters={
                "type": "OBJECT",
                "properties": {
                    "query_en": {
                        "type": "STRING",
                        "description": "English + technical keyword query capturing the user's spoken problem.",
                    },
                    "machine_id": {
                        "type": "STRING",
                        "description": "Optional machine ID such as CNC-L3-02, HYD-L2-01, or PKG-L1-04.",
                    },
                    "alarm_code": {
                        "type": "STRING",
                        "description": "Optional alarm code such as ALM-402, HYD-118, or PKG-309.",
                    },
                    "source_filter": {
                        "type": "STRING",
                        "description": "Optional filter: ALL, SOP, TICKET, WIKI, CHAT, or SHIFT_KB.",
                    },
                },
                "required": ["query_en"],
            },
        ),
        types.FunctionDeclaration(
            name="get_machine_status_and_history",
            description="Get live machine status, active alarm, recent work orders, and recent fault logs for a machine.",
            parameters={
                "type": "OBJECT",
                "properties": {
                    "machine_id": {
                        "type": "STRING",
                        "description": "Machine ID or line reference (e.g., CNC-L3-02, HYD-L2-01, PKG-L1-04, Line 3).",
                    }
                },
                "required": ["machine_id"],
            },
        ),
        types.FunctionDeclaration(
            name="check_spare_inventory",
            description="Check ERP spare-parts stock quantity, warehouse, bin location, and unit cost.",
            parameters={
                "type": "OBJECT",
                "properties": {
                    "part_query": {
                        "type": "STRING",
                        "description": "Part ID or descriptive name (e.g., PV-14, PRV-220, proportional valve, thermal sensor).",
                    },
                    "warehouse_hint": {
                        "type": "STRING",
                        "description": "Optional warehouse name such as Store-A or Store-B.",
                    },
                },
                "required": ["part_query"],
            },
        ),
        types.FunctionDeclaration(
            name="create_work_order",
            description=(
                "Create a maintenance work order in the CMMS. ONLY call after reading back the "
                "machine, priority, fault summary, and assignee to the user and getting explicit confirmation."
            ),
            parameters={
                "type": "OBJECT",
                "properties": {
                    "machine_id": {"type": "STRING", "description": "Target machine ID (e.g., CNC-L3-02)."},
                    "title": {"type": "STRING", "description": "Concise work order summary in English."},
                    "priority": {
                        "type": "STRING",
                        "description": "Priority level: LOW, MEDIUM, HIGH, or CRITICAL.",
                    },
                    "assigned_to": {
                        "type": "STRING",
                        "description": "Technician name (e.g., Ramesh Verma, Karthik Sundaram, Priya Deshmukh).",
                    },
                    "cited_sources": {
                        "type": "ARRAY",
                        "items": {"type": "STRING"},
                        "description": "Source doc IDs used to ground this work order (e.g., ['SOP-CNC-402', 'TKT-884']).",
                    },
                    "loto_verified": {
                        "type": "BOOLEAN",
                        "description": "True only if technician confirmed Lockout/Tagout zero-energy isolation.",
                    },
                },
                "required": ["machine_id", "title", "priority", "assigned_to"],
            },
        ),
        types.FunctionDeclaration(
            name="check_technician_availability",
            description=(
                "Check technician shift roster and availability before assigning a work order, "
                "so OFF_SHIFT staff are not assigned."
            ),
            parameters={
                "type": "OBJECT",
                "properties": {
                    "name_or_line": {
                        "type": "STRING",
                        "description": "Optional technician name, line, or role to check.",
                    }
                },
                "required": [],
            },
        ),
        types.FunctionDeclaration(
            name="triage_plant_priorities",
            description="Rank all machines across lines by alarm severity, downtime cost/min (INR), open work orders, and available shift technicians.",
            parameters={"type": "OBJECT", "properties": {}, "required": []},
        ),
        types.FunctionDeclaration(
            name="complete_work_order",
            description="Mark a work order COMPLETED, record MTTR downtime minutes, and restore the machine to RUNNING if no other work orders remain open. Requires spoken confirmation.",
            parameters={
                "type": "OBJECT",
                "properties": {
                    "work_order_id": {"type": "STRING", "description": "Work order ID (e.g., WO-2026-1041)."},
                    "resolution_notes": {"type": "STRING", "description": "Concise fix verification summary."},
                    "downtime_minutes": {"type": "INTEGER", "description": "Total repair downtime in minutes."},
                },
                "required": ["work_order_id", "resolution_notes"],
            },
        ),
        types.FunctionDeclaration(
            name="create_purchase_requisition",
            description="Submit a spare-part purchase requisition when stock hits reorder threshold or is insufficient. Requires spoken confirmation.",
            parameters={
                "type": "OBJECT",
                "properties": {
                    "part_id": {"type": "STRING", "description": "Spare part ID (e.g., PV-14, SEAL-HP40)."},
                    "quantity": {"type": "INTEGER", "description": "Quantity to order."},
                    "reason": {"type": "STRING", "description": "Reorder justification."},
                    "requested_by": {"type": "STRING", "description": "Technician or lead requesting order."},
                },
                "required": ["part_id", "quantity"],
            },
        ),
        types.FunctionDeclaration(
            name="escalate_to_supervisor",
            description="Escalate a critical or repeat fault to the shift supervisor with live downtime burn rate (INR/min). Requires spoken confirmation.",
            parameters={
                "type": "OBJECT",
                "properties": {
                    "machine_id": {"type": "STRING", "description": "Target machine ID."},
                    "reason": {"type": "STRING", "description": "Escalation reason (e.g., 3rd repeat trip in shift)."},
                    "severity": {"type": "STRING", "description": "HIGH or CRITICAL."},
                    "requested_by": {"type": "STRING", "description": "Technician escalating."},
                },
                "required": ["machine_id", "reason"],
            },
        ),
        types.FunctionDeclaration(
            name="log_quality_hold",
            description="Place affected parts or batch on QA inspection hold when a machine fault occurred mid-production. Requires spoken confirmation.",
            parameters={
                "type": "OBJECT",
                "properties": {
                    "machine_id": {"type": "STRING", "description": "Machine ID where fault occurred."},
                    "batch_ref": {"type": "STRING", "description": "Batch ID or part count (e.g., '6 aluminium housings')."},
                    "reason": {"type": "STRING", "description": "Quality risk reason."},
                    "reported_by": {"type": "STRING", "description": "Operator reporting hold."},
                },
                "required": ["machine_id", "batch_ref", "reason"],
            },
        ),
        types.FunctionDeclaration(
            name="reserve_spare_part",
            description=(
                "Reserve a spare part from ERP inventory and decrement available stock. "
                "ONLY call after the user confirms the part ID, quantity, and reservation."
            ),
            parameters={
                "type": "OBJECT",
                "properties": {
                    "part_id": {"type": "STRING", "description": "Exact part ID (e.g., PV-14, PRV-220)."},
                    "quantity": {"type": "INTEGER", "description": "Quantity to reserve (default 1)."},
                    "work_order_id": {"type": "STRING", "description": "Linked work order ID if created."},
                    "requested_by": {"type": "STRING", "description": "Technician name requesting the part."},
                },
                "required": ["part_id", "quantity"],
            },
        ),
        types.FunctionDeclaration(
            name="log_fault_event",
            description="Log a machine fault observation into the plant fault log after user confirmation.",
            parameters={
                "type": "OBJECT",
                "properties": {
                    "machine_id": {"type": "STRING", "description": "Machine ID."},
                    "alarm_code": {"type": "STRING", "description": "Alarm code if present."},
                    "symptom": {"type": "STRING", "description": "Observed symptom summary."},
                    "severity": {"type": "STRING", "description": "LOW, MEDIUM, HIGH, or CRITICAL."},
                    "reported_by": {"type": "STRING", "description": "Reporter name."},
                },
                "required": ["machine_id", "symptom"],
            },
        ),
        types.FunctionDeclaration(
            name="capture_shift_insight",
            description=(
                "Capture spoken technician tribal knowledge or a verified workaround into the live enterprise "
                "knowledge base so other shifts can search it immediately."
            ),
            parameters={
                "type": "OBJECT",
                "properties": {
                    "machine_id": {"type": "STRING", "description": "Related machine ID."},
                    "title": {"type": "STRING", "description": "Short descriptive title in English."},
                    "observation": {"type": "STRING", "description": "Structured workaround / tip in clear English."},
                    "language_origin": {"type": "STRING", "description": "Language spoken (e.g., Hinglish, Tanglish, Hindi)."},
                    "captured_by": {"type": "STRING", "description": "Technician name or shift role."},
                },
                "required": ["machine_id", "title", "observation"],
            },
        ),
        types.FunctionDeclaration(
            name="generate_shareable_handover",
            description="Generate a structured, shareable Shift Handover Brief combining open work orders, reserved parts, faults, and captured insights.",
            parameters={
                "type": "OBJECT",
                "properties": {
                    "shift_name": {"type": "STRING", "description": "e.g., Shift B -> Shift C"},
                    "recipient": {"type": "STRING", "description": "Recipient name or role."},
                },
                "required": [],
            },
        ),
        types.FunctionDeclaration(
            name="confirm_pending_action",
            description=(
                "Execute and verify a staged PendingAction (ACT-*) against the live CMMS/ERP system. "
                "ONLY call after reading back the pending action summary and receiving explicit technician confirmation."
            ),
            parameters={
                "type": "OBJECT",
                "properties": {
                    "pending_id": {"type": "STRING", "description": "The staged pending action ID (e.g., ACT-1A2B3C)."}
                },
                "required": ["pending_id"],
            },
        ),
        types.FunctionDeclaration(
            name="cancel_pending_action",
            description="Cancel a staged PendingAction (ACT-*) without mutating any CMMS/ERP record when the technician declines or aborts.",
            parameters={
                "type": "OBJECT",
                "properties": {
                    "pending_id": {"type": "STRING", "description": "The staged pending action ID to cancel."},
                    "reason": {"type": "STRING", "description": "Optional reason for cancellation."},
                },
                "required": ["pending_id"],
            },
        ),
    ]
    return [types.Tool(function_declarations=declarations)]


def _summarize_executed_action(tool_name: str, result: dict[str, Any]) -> tuple[str, Any]:
    if tool_name == "create_work_order" and "work_order" in result:
        wo = result["work_order"]
        return f"Created {wo['work_order_id']} for {wo['machine_id']}", wo
    if tool_name == "complete_work_order":
        return (
            f"Completed {result['work_order_id']} ({result['machine_id']} -> {'RUNNING' if result.get('machine_restored_to_running') else 'OPEN WOs remain'})",
            result,
        )
    if tool_name == "reserve_spare_part" and "reservation" in result:
        r = result["reservation"]
        return f"Reserved {r['quantity_reserved']}x {r['part_id']} ({r['warehouse']} {r['bin_location']})", r
    if tool_name == "create_purchase_requisition" and "requisition" in result:
        req = result["requisition"]
        return f"Submitted {req['req_id']} for {req['quantity']}x {req['part_id']}", req
    if tool_name == "log_fault_event" and "fault" in result:
        f = result["fault"]
        return f"Logged {f['fault_id']} on {f['machine_id']}", f
    if tool_name == "escalate_to_supervisor" and "escalation" in result:
        esc = result["escalation"]
        return f"Escalated {esc['machine_id']} ({esc['escalation_id']}, ₹{esc['downtime_burn_rate_inr_min']}/min)", esc
    if tool_name == "log_quality_hold" and "quality_hold" in result:
        qh = result["quality_hold"]
        return f"QA Hold {qh['hold_id']} on {qh['machine_id']} ({qh['batch_ref']})", qh
    if tool_name == "capture_shift_insight" and "insight" in result:
        ins = result["insight"]
        return f"Indexed tribal insight {ins['insight_id']}", ins
    return f"Executed {tool_name}", result


class ToolRouter:
    """Executes Gemini Live tool calls with enforced Confirm -> Execute -> Verify staging."""

    def __init__(
        self,
        connector: CmmsErpConnector | EnterpriseDB,
        kb: CrossLingualKnowledgeBase,
        pending_manager: PendingActionManager | None = None,
        enforce_confirmation: bool = True,
    ) -> None:
        if isinstance(connector, EnterpriseDB):
            self.connector: CmmsErpConnector = LocalSqliteConnector(connector)
        else:
            self.connector = connector
        self.kb = kb
        self.pending_manager = pending_manager or PendingActionManager(self.connector)
        self.enforce_confirmation = enforce_confirmation

    def execute(
        self,
        name: str,
        args: dict[str, Any],
        require_confirmation: bool | None = None,
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        result: dict[str, Any]
        ui_events: list[dict[str, Any]] = []
        must_stage = self.enforce_confirmation if require_confirmation is None else require_confirmation

        # Phase 1 — CONFIRM: Stage mutating tools instead of writing directly
        if must_stage and name in STAGED_MUTATING_TOOLS:
            staged = self.pending_manager.stage(name, args)
            ui_events.append({"type": "pending_action", "pending_action": staged})
            return {
                "tool_name": name,
                "is_mutating": False,
                "staged": True,
                "tool_ms": round((time.perf_counter() - t0) * 1000, 2),
                "result": {
                    "staged": True,
                    "status": "AWAITING_CONFIRMATION",
                    "pending_id": staged["pending_id"],
                    "read_back_summary": staged["read_back_summary"],
                    "ttl_sec": staged["ttl_sec"],
                    "instruction": (
                        "Action staged without mutating CMMS/ERP. Read back the summary concisely to the "
                        "technician and call confirm_pending_action(pending_id) ONLY after explicit confirmation, "
                        "or cancel_pending_action(pending_id) if they decline."
                    ),
                },
                "ui_events": ui_events,
            }

        # Phase 2 & 3 — EXECUTE + VERIFY via PendingActionManager
        if name == "confirm_pending_action":
            pending_id = str(args.get("pending_id", "")).strip()
            exec_res = self.pending_manager.confirm_and_execute(pending_id)
            result = exec_res
            if exec_res.get("success"):
                pa = exec_res["pending_action"]
                orig_tool = pa["tool_name"]
                summary, record = _summarize_executed_action(orig_tool, exec_res)
                ui_events.append({"type": "pending_action_resolved", "pending_action": pa})
                ui_events.append(
                    {
                        "type": "action_executed",
                        "action": orig_tool,
                        "summary": summary,
                        "record": record,
                        "sync_metadata": exec_res.get("sync_metadata"),
                        "verification_receipt": exec_res.get("verification_receipt"),
                    }
                )
            elif exec_res.get("pending_action"):
                ui_events.append({"type": "pending_action_resolved", "pending_action": exec_res["pending_action"]})
            return {
                "tool_name": name,
                "is_mutating": bool(exec_res.get("success")),
                "staged": False,
                "tool_ms": round((time.perf_counter() - t0) * 1000, 2),
                "result": result,
                "ui_events": ui_events,
            }

        if name == "cancel_pending_action":
            pending_id = str(args.get("pending_id", "")).strip()
            reason = str(args.get("reason", "Cancelled by technician")).strip()
            cancel_res = self.pending_manager.cancel(pending_id, reason=reason)
            if cancel_res.get("pending_action"):
                ui_events.append({"type": "pending_action_resolved", "pending_action": cancel_res["pending_action"]})
            return {
                "tool_name": name,
                "is_mutating": False,
                "staged": False,
                "tool_ms": round((time.perf_counter() - t0) * 1000, 2),
                "result": cancel_res,
                "ui_events": ui_events,
            }

        if name == "search_enterprise_knowledge":
            search_res = self.kb.search(
                query=str(args.get("query_en", "")),
                machine_id=args.get("machine_id"),
                alarm_code=args.get("alarm_code"),
                source_filter=args.get("source_filter"),
                top_k=4,
            )
            result = search_res
            ui_events.append(
                {
                    "type": "citations",
                    "understanding": search_res["understanding"],
                    "sources": search_res["results"],
                    "rag_ms": search_res["rag_ms"],
                }
            )
        elif name == "get_machine_status_and_history":
            result = self.connector.get_machine_status(str(args.get("machine_id", "")))
        elif name == "check_spare_inventory":
            result = self.connector.check_spare_inventory(
                part_query=str(args.get("part_query", "")),
                warehouse_hint=args.get("warehouse_hint"),
            )
        elif name == "check_technician_availability":
            result = self.connector.check_technician_availability(args.get("name_or_line"))
        elif name == "triage_plant_priorities":
            result = self.connector.triage_plant_priorities()
        elif name == "create_work_order":
            result = self.connector.create_work_order(
                machine_id=str(args.get("machine_id", "")),
                title=str(args.get("title", "")),
                priority=str(args.get("priority", "HIGH")),
                assigned_to=str(args.get("assigned_to", "Ramesh Verma")),
                cited_sources=list(args.get("cited_sources") or []),
                loto_verified=bool(args.get("loto_verified", False)),
            )
            if result.get("success"):
                ui_events.append(
                    {
                        "type": "action_executed",
                        "action": "create_work_order",
                        "summary": f"Created {result['work_order']['work_order_id']} for {result['work_order']['machine_id']}",
                        "record": result["work_order"],
                        "sync_metadata": result.get("sync_metadata"),
                    }
                )
        elif name == "complete_work_order":
            result = self.connector.complete_work_order(
                work_order_id=str(args.get("work_order_id", "")),
                resolution_notes=str(args.get("resolution_notes", "Completed")),
                downtime_minutes=int(args.get("downtime_minutes", 15)),
            )
            if result.get("success"):
                ui_events.append(
                    {
                        "type": "action_executed",
                        "action": "complete_work_order",
                        "summary": f"Completed {result['work_order_id']} ({result['machine_id']} -> {'RUNNING' if result['machine_restored_to_running'] else 'OPEN WOs remain'})",
                        "record": result,
                        "sync_metadata": result.get("sync_metadata"),
                    }
                )
        elif name == "create_purchase_requisition":
            result = self.connector.create_purchase_requisition(
                part_id=str(args.get("part_id", "")),
                quantity=int(args.get("quantity", 2)),
                reason=str(args.get("reason", "Reorder threshold reached")),
                requested_by=str(args.get("requested_by", "Floor Technician")),
            )
            if result.get("success"):
                req = result["requisition"]
                ui_events.append(
                    {
                        "type": "action_executed",
                        "action": "create_purchase_requisition",
                        "summary": f"Submitted {req['req_id']} for {req['quantity']}x {req['part_id']}",
                        "record": req,
                        "sync_metadata": result.get("sync_metadata"),
                    }
                )
        elif name == "escalate_to_supervisor":
            result = self.connector.escalate_to_supervisor(
                machine_id=str(args.get("machine_id", "")),
                reason=str(args.get("reason", "")),
                severity=str(args.get("severity", "CRITICAL")),
                requested_by=str(args.get("requested_by", "Floor Technician")),
            )
            if result.get("success"):
                esc = result["escalation"]
                ui_events.append(
                    {
                        "type": "action_executed",
                        "action": "escalate_to_supervisor",
                        "summary": f"Escalated {esc['machine_id']} ({esc['escalation_id']}, ₹{esc['downtime_burn_rate_inr_min']}/min)",
                        "record": esc,
                        "sync_metadata": result.get("sync_metadata"),
                    }
                )
        elif name == "log_quality_hold":
            result = self.connector.log_quality_hold(
                machine_id=str(args.get("machine_id", "")),
                batch_ref=str(args.get("batch_ref", "")),
                reason=str(args.get("reason", "")),
                reported_by=str(args.get("reported_by", "Floor Operator")),
            )
            if result.get("success"):
                qh = result["quality_hold"]
                ui_events.append(
                    {
                        "type": "action_executed",
                        "action": "log_quality_hold",
                        "summary": f"QA Hold {qh['hold_id']} on {qh['machine_id']} ({qh['batch_ref']})",
                        "record": qh,
                        "sync_metadata": result.get("sync_metadata"),
                    }
                )
        elif name == "reserve_spare_part":
            result = self.connector.reserve_spare_part(
                part_id=str(args.get("part_id", "")),
                quantity=int(args.get("quantity", 1)),
                work_order_id=args.get("work_order_id"),
                requested_by=str(args.get("requested_by", "Floor Technician")),
            )
            if result.get("success"):
                res_obj = result["reservation"]
                ui_events.append(
                    {
                        "type": "action_executed",
                        "action": "reserve_spare_part",
                        "summary": f"Reserved {res_obj['quantity_reserved']}x {res_obj['part_id']} ({res_obj['warehouse']} {res_obj['bin_location']})",
                        "record": res_obj,
                        "sync_metadata": result.get("sync_metadata"),
                    }
                )
        elif name == "log_fault_event":
            result = self.connector.log_fault_event(
                machine_id=str(args.get("machine_id", "")),
                symptom=str(args.get("symptom", "")),
                alarm_code=args.get("alarm_code"),
                severity=str(args.get("severity", "HIGH")),
                reported_by=str(args.get("reported_by", "Floor Technician")),
            )
            if result.get("success"):
                ui_events.append(
                    {
                        "type": "action_executed",
                        "action": "log_fault_event",
                        "summary": f"Logged {result['fault']['fault_id']} on {result['fault']['machine_id']}",
                        "record": result["fault"],
                        "sync_metadata": result.get("sync_metadata"),
                    }
                )
        elif name == "capture_shift_insight":
            result = self.connector.capture_shift_insight(
                machine_id=str(args.get("machine_id", "GENERAL")),
                title=str(args.get("title", "")),
                observation=str(args.get("observation", "")),
                language_origin=str(args.get("language_origin", "Hinglish")),
                captured_by=str(args.get("captured_by", "Shift Technician")),
            )
            if result.get("success"):
                ui_events.append(
                    {
                        "type": "action_executed",
                        "action": "capture_shift_insight",
                        "summary": f"Indexed tribal insight {result['insight']['insight_id']}",
                        "record": result["insight"],
                        "sync_metadata": result.get("sync_metadata"),
                    }
                )
        elif name == "generate_shareable_handover":
            result = self.connector.generate_shareable_handover(
                shift_name=str(args.get("shift_name", "Shift B -> Shift C")),
                recipient=str(args.get("recipient", "Incoming Shift Lead")),
            )
            if result.get("success"):
                ui_events.append(
                    {
                        "type": "action_executed",
                        "action": "generate_shareable_handover",
                        "summary": f"Generated {result['brief']['brief_id']} shift handover card",
                        "record": result["brief"],
                        "sync_metadata": result.get("sync_metadata"),
                    }
                )
        else:
            result = {"error": f"Unknown tool '{name}'"}

        tool_ms = round((time.perf_counter() - t0) * 1000, 2)
        return {
            "tool_name": name,
            "is_mutating": name in MUTATING_TOOLS,
            "tool_ms": tool_ms,
            "result": result,
            "ui_events": ui_events,
        }
