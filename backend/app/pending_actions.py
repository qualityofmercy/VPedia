"""Stateful Confirm -> Execute -> Verify (CEV) action manager for mutating enterprise tools."""

from __future__ import annotations

import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from .connector import CmmsErpConnector

IST = timezone(timedelta(hours=5, minutes=30))

STAGED_MUTATING_TOOLS = {
    "create_work_order",
    "complete_work_order",
    "reserve_spare_part",
    "create_purchase_requisition",
    "log_fault_event",
    "escalate_to_supervisor",
    "log_quality_hold",
    "capture_shift_insight",
}


def _now_iso() -> str:
    return datetime.now(IST).isoformat(timespec="seconds")


def build_read_back_summary(tool_name: str, args: dict[str, Any]) -> str:
    """Create a concise human-readable summary for spoken and UI confirmation."""
    if tool_name == "create_work_order":
        loto = "LOTO Verified" if args.get("loto_verified") else "LOTO Pending"
        return (
            f"Create {str(args.get('priority', 'HIGH')).upper()} Work Order on {args.get('machine_id')} "
            f"assigned to {args.get('assigned_to', 'Ramesh Verma')} ({loto}): {args.get('title')}"
        )
    if tool_name == "complete_work_order":
        return (
            f"Complete Work Order {args.get('work_order_id')} "
            f"(MTTR {args.get('downtime_minutes', 15)} min): {args.get('resolution_notes')}"
        )
    if tool_name == "reserve_spare_part":
        wo_ref = f" for {args['work_order_id']}" if args.get("work_order_id") else ""
        return f"Reserve {args.get('quantity', 1)}x {args.get('part_id')}{wo_ref}"
    if tool_name == "create_purchase_requisition":
        return f"Submit Purchase Requisition for {args.get('quantity', 2)}x {args.get('part_id')} ({args.get('reason', 'Reorder')})"
    if tool_name == "log_fault_event":
        code = f" [{args['alarm_code']}]" if args.get("alarm_code") else ""
        return f"Log {str(args.get('severity', 'HIGH')).upper()} fault on {args.get('machine_id')}{code}: {args.get('symptom')}"
    if tool_name == "escalate_to_supervisor":
        return f"Escalate {args.get('machine_id')} ({str(args.get('severity', 'CRITICAL')).upper()}) to Supervisor: {args.get('reason')}"
    if tool_name == "log_quality_hold":
        return f"Place QA Hold on {args.get('machine_id')} batch '{args.get('batch_ref')}': {args.get('reason')}"
    if tool_name == "capture_shift_insight":
        return f"Index Shift Insight on {args.get('machine_id', 'GENERAL')}: {args.get('title')}"
    return f"Execute {tool_name} with {args}"


class PendingActionManager:
    """Enforces Confirm -> Execute -> Verify lifecycle for all mutating CMMS/ERP actions."""

    def __init__(
        self,
        connector: CmmsErpConnector,
        ttl_sec: float = 120.0,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self.connector = connector
        self.ttl_sec = ttl_sec
        self._clock = clock or time.monotonic
        self._lock = threading.RLock()
        self._actions: dict[str, dict[str, Any]] = {}

    def _expire_stale_locked(self) -> None:
        now_m = self._clock()
        for act in self._actions.values():
            if act["status"] == "AWAITING_CONFIRMATION" and now_m >= act["_expires_mono"]:
                act["status"] = "EXPIRED"
                act["resolved_at"] = _now_iso()

    def _public_view(self, act: dict[str, Any]) -> dict[str, Any]:
        remaining = max(0, int(round(act["_expires_mono"] - self._clock()))) if act["status"] == "AWAITING_CONFIRMATION" else 0
        return {
            "pending_id": act["pending_id"],
            "tool_name": act["tool_name"],
            "args": act["args"],
            "read_back_summary": act["read_back_summary"],
            "status": act["status"],
            "ttl_sec": int(self.ttl_sec),
            "remaining_sec": remaining,
            "idempotency_key": act["idempotency_key"],
            "created_at": act["created_at"],
            "resolved_at": act.get("resolved_at"),
            "verification_receipt": act.get("verification_receipt"),
        }

    def list_pending(self) -> list[dict[str, Any]]:
        with self._lock:
            self._expire_stale_locked()
            items = [
                self._public_view(a)
                for a in self._actions.values()
                if a["status"] == "AWAITING_CONFIRMATION"
            ]
            items.sort(key=lambda x: x["created_at"], reverse=True)
            return items

    def get_action(self, pending_id: str) -> dict[str, Any] | None:
        with self._lock:
            self._expire_stale_locked()
            act = self._actions.get(pending_id.strip().upper())
            return self._public_view(act) if act else None

    def clear_all(self) -> None:
        with self._lock:
            self._actions.clear()

    def stage(self, tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            self._expire_stale_locked()
            pending_id = f"ACT-{uuid.uuid4().hex[:6].upper()}"
            idem_key = f"cev-{pending_id.lower()}-{uuid.uuid4().hex[:8]}"
            now_m = self._clock()
            record = {
                "pending_id": pending_id,
                "tool_name": tool_name,
                "args": dict(args),
                "read_back_summary": build_read_back_summary(tool_name, args),
                "status": "AWAITING_CONFIRMATION",
                "idempotency_key": idem_key,
                "created_at": _now_iso(),
                "resolved_at": None,
                "verification_receipt": None,
                "_expires_mono": now_m + self.ttl_sec,
            }
            self._actions[pending_id] = record
            return self._public_view(record)

    def cancel(self, pending_id: str, reason: str = "Cancelled by technician") -> dict[str, Any]:
        with self._lock:
            self._expire_stale_locked()
            norm_id = pending_id.strip().upper()
            act = self._actions.get(norm_id)
            if not act:
                return {"success": False, "error": f"Pending action '{pending_id}' not found"}
            if act["status"] != "AWAITING_CONFIRMATION":
                return {
                    "success": False,
                    "error": f"Cannot cancel '{norm_id}': current status is {act['status']}",
                    "pending_action": self._public_view(act),
                }
            act["status"] = "CANCELLED"
            act["resolved_at"] = _now_iso()
            view = self._public_view(act)
            view["cancel_reason"] = reason
            return {"success": True, "pending_action": view}

    def _execute_tool_write(self, tool_name: str, args: dict[str, Any], idem_key: str) -> dict[str, Any]:
        if tool_name == "create_work_order":
            return self.connector.create_work_order(
                machine_id=str(args.get("machine_id", "")),
                title=str(args.get("title", "")),
                priority=str(args.get("priority", "HIGH")),
                assigned_to=str(args.get("assigned_to", "Ramesh Verma")),
                cited_sources=list(args.get("cited_sources") or []),
                loto_verified=bool(args.get("loto_verified", False)),
                idempotency_key=idem_key,
            )
        if tool_name == "complete_work_order":
            return self.connector.complete_work_order(
                work_order_id=str(args.get("work_order_id", "")),
                resolution_notes=str(args.get("resolution_notes", "Completed")),
                downtime_minutes=int(args.get("downtime_minutes", 15)),
            )
        if tool_name == "reserve_spare_part":
            return self.connector.reserve_spare_part(
                part_id=str(args.get("part_id", "")),
                quantity=int(args.get("quantity", 1)),
                work_order_id=args.get("work_order_id"),
                requested_by=str(args.get("requested_by", "Floor Technician")),
                idempotency_key=idem_key,
            )
        if tool_name == "create_purchase_requisition":
            return self.connector.create_purchase_requisition(
                part_id=str(args.get("part_id", "")),
                quantity=int(args.get("quantity", 2)),
                reason=str(args.get("reason", "Reorder threshold reached")),
                requested_by=str(args.get("requested_by", "Floor Technician")),
            )
        if tool_name == "log_fault_event":
            return self.connector.log_fault_event(
                machine_id=str(args.get("machine_id", "")),
                symptom=str(args.get("symptom", "")),
                alarm_code=args.get("alarm_code"),
                severity=str(args.get("severity", "HIGH")),
                reported_by=str(args.get("reported_by", "Floor Technician")),
            )
        if tool_name == "escalate_to_supervisor":
            return self.connector.escalate_to_supervisor(
                machine_id=str(args.get("machine_id", "")),
                reason=str(args.get("reason", "")),
                severity=str(args.get("severity", "CRITICAL")),
                requested_by=str(args.get("requested_by", "Floor Technician")),
            )
        if tool_name == "log_quality_hold":
            return self.connector.log_quality_hold(
                machine_id=str(args.get("machine_id", "")),
                batch_ref=str(args.get("batch_ref", "")),
                reason=str(args.get("reason", "")),
                reported_by=str(args.get("reported_by", "Floor Operator")),
            )
        if tool_name == "capture_shift_insight":
            return self.connector.capture_shift_insight(
                machine_id=str(args.get("machine_id", "GENERAL")),
                title=str(args.get("title", "")),
                observation=str(args.get("observation", "")),
                language_origin=str(args.get("language_origin", "Hinglish")),
                captured_by=str(args.get("captured_by", "Shift Technician")),
            )
        return {"success": False, "error": f"Unsupported staged tool '{tool_name}'"}

    def _verify_post_write(self, tool_name: str, write_result: dict[str, Any]) -> dict[str, Any]:
        """Phase 3 — Post-write GET read-back verification against live CMMS/ERP connector."""
        t0 = time.perf_counter()
        verified = False
        method = "GET /api/v1/state"
        parity: dict[str, Any] = {}
        ext_id = write_result.get("external_id") or (write_result.get("sync_metadata") or {}).get("external_id")

        if tool_name == "create_work_order":
            wo = write_result["work_order"]
            wo_id = wo["work_order_id"]
            method = f"GET /api/v1/work-orders/{wo_id}" if self.connector.mode == "live_rest" else f"LOCAL GET work_order({wo_id})"
            fetched = self.connector.get_work_order(wo_id)
            if fetched and fetched["work_order_id"] == wo_id and fetched["status"] == "OPEN":
                verified = True
                ext_id = fetched.get("external_id") or ext_id or wo_id
                parity = {
                    "work_order_id": fetched["work_order_id"],
                    "status": fetched["status"],
                    "machine_id": fetched["machine_id"],
                    "loto_verified": fetched.get("loto_verified", False),
                }
        elif tool_name == "complete_work_order":
            wo_id = write_result["work_order_id"]
            method = f"GET /api/v1/work-orders/{wo_id}" if self.connector.mode == "live_rest" else f"LOCAL GET work_order({wo_id})"
            fetched = self.connector.get_work_order(wo_id)
            if fetched and fetched["status"] == "COMPLETED":
                verified = True
                ext_id = fetched.get("external_id") or ext_id or wo_id
                parity = {
                    "work_order_id": fetched["work_order_id"],
                    "status": fetched["status"],
                    "machine_restored_to_running": write_result.get("machine_restored_to_running"),
                }
        elif tool_name == "reserve_spare_part":
            res = write_result["reservation"]
            part_id = res["part_id"]
            method = f"GET /api/v1/inventory/{part_id}" if self.connector.mode == "live_rest" else f"LOCAL GET inventory({part_id})"
            item = self.connector.get_inventory_item(part_id)
            if item and int(item["qty_available"]) == int(res["remaining_qty"]):
                verified = True
                ext_id = res.get("external_id") or ext_id or res["reservation_id"]
                parity = {
                    "part_id": item["part_id"],
                    "verified_qty_available": item["qty_available"],
                    "low_stock_alert": res.get("low_stock_alert", False),
                }
        else:
            # Requisitions, fault logs, escalations, QA holds, shift insights verified via full state read-back
            state = self.connector.get_full_state()
            key_map = {
                "create_purchase_requisition": ("purchase_requisitions", "req_id", write_result.get("requisition", {}).get("req_id")),
                "log_fault_event": ("fault_logs", "fault_id", write_result.get("fault", {}).get("fault_id")),
                "escalate_to_supervisor": ("supervisor_escalations", "escalation_id", write_result.get("escalation", {}).get("escalation_id")),
                "log_quality_hold": ("quality_holds", "hold_id", write_result.get("quality_hold", {}).get("hold_id")),
                "capture_shift_insight": ("shift_insights", "insight_id", write_result.get("insight", {}).get("insight_id")),
            }
            list_key, id_field, target_id = key_map.get(tool_name, ("", "", None))
            records = state.get(list_key, []) if list_key else []
            matched = next((r for r in records if r.get(id_field) == target_id), None)
            if matched:
                verified = True
                ext_id = matched.get("external_id") or ext_id or target_id
                parity = {id_field: target_id, "status": matched.get("status", "RECORDED")}

        return {
            "verified": verified,
            "connector_mode": self.connector.mode,
            "verification_method": method,
            "external_id": ext_id,
            "http_status": 200 if verified else 500,
            "verify_ms": round((time.perf_counter() - t0) * 1000, 2),
            "verified_at": _now_iso(),
            "parity_checks": parity,
        }

    def confirm_and_execute(self, pending_id: str) -> dict[str, Any]:
        with self._lock:
            self._expire_stale_locked()
            norm_id = pending_id.strip().upper()
            act = self._actions.get(norm_id)
            if not act:
                return {"success": False, "error": f"Pending action '{pending_id}' not found"}
            if act["status"] != "AWAITING_CONFIRMATION":
                return {
                    "success": False,
                    "error": f"Pending action '{norm_id}' cannot execute (status: {act['status']})",
                    "pending_action": self._public_view(act),
                }

            write_res = self._execute_tool_write(act["tool_name"], act["args"], act["idempotency_key"])
            if not write_res.get("success"):
                return {
                    "success": False,
                    "error": write_res.get("error", "Execution failed"),
                    "http_status": write_res.get("http_status"),
                    "pending_action": self._public_view(act),
                }

            act["status"] = "EXECUTED"
            receipt = self._verify_post_write(act["tool_name"], write_res)
            if receipt["verified"]:
                act["status"] = "VERIFIED"
            act["resolved_at"] = _now_iso()
            act["verification_receipt"] = receipt

            write_res["verification_receipt"] = receipt
            write_res["pending_action"] = self._public_view(act)
            return write_res
