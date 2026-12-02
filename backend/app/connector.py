"""Pluggable CMMS & ERP Connector (Live REST API + Local SQLite Fallback)."""

from __future__ import annotations

import os
import time
import uuid
from typing import Any, Protocol

import httpx

from .enterprise_db import EnterpriseDB


class CmmsErpConnector(Protocol):
    """Interface for enterprise CMMS & ERP inventory adapters."""

    mode: str
    base_url: str | None

    def get_full_state(self) -> dict[str, Any]: ...
    def reset_from_seed(self) -> dict[str, Any]: ...
    def get_machine_status(self, machine_id: str) -> dict[str, Any]: ...
    def check_spare_inventory(self, part_query: str, warehouse_hint: str | None = None) -> dict[str, Any]: ...
    def get_inventory_item(self, part_id: str) -> dict[str, Any] | None: ...
    def get_work_order(self, work_order_id: str) -> dict[str, Any] | None: ...
    def check_technician_availability(self, name_or_line: str | None = None) -> dict[str, Any]: ...
    def triage_plant_priorities(self) -> dict[str, Any]: ...
    def create_work_order(
        self,
        machine_id: str,
        title: str,
        priority: str = "HIGH",
        assigned_to: str = "Ramesh Verma",
        cited_sources: list[str] | None = None,
        loto_verified: bool = False,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]: ...
    def complete_work_order(
        self, work_order_id: str, resolution_notes: str, downtime_minutes: int = 15
    ) -> dict[str, Any]: ...
    def reserve_spare_part(
        self,
        part_id: str,
        quantity: int = 1,
        work_order_id: str | None = None,
        requested_by: str = "Floor Technician",
        idempotency_key: str | None = None,
    ) -> dict[str, Any]: ...
    def create_purchase_requisition(
        self, part_id: str, quantity: int = 2, reason: str = "Stock hit reorder threshold", requested_by: str = "Floor Technician"
    ) -> dict[str, Any]: ...
    def log_fault_event(
        self, machine_id: str, symptom: str, alarm_code: str | None = None, severity: str = "HIGH", reported_by: str = "Floor Technician"
    ) -> dict[str, Any]: ...
    def escalate_to_supervisor(
        self, machine_id: str, reason: str, severity: str = "CRITICAL", requested_by: str = "Floor Technician"
    ) -> dict[str, Any]: ...
    def log_quality_hold(
        self, machine_id: str, batch_ref: str, reason: str, reported_by: str = "Floor Operator"
    ) -> dict[str, Any]: ...
    def capture_shift_insight(
        self, machine_id: str, title: str, observation: str, language_origin: str = "Hinglish", captured_by: str = "Shift Technician"
    ) -> dict[str, Any]: ...
    def generate_shareable_handover(
        self, shift_name: str = "Shift B -> Shift C", recipient: str = "Incoming Shift Lead"
    ) -> dict[str, Any]: ...


class LocalSqliteConnector:
    """Offline/single-process fallback connector wrapping EnterpriseDB."""

    def __init__(self, db: EnterpriseDB) -> None:
        self.db = db
        self.mode = "local"
        self.base_url = None

    def _meta(self, endpoint: str, ext_id: str | None, t0: float, status: int = 200) -> dict[str, Any]:
        return {
            "connector_mode": "local",
            "external_id": ext_id,
            "http_status": status,
            "sync_latency_ms": round((time.perf_counter() - t0) * 1000, 2),
            "endpoint": endpoint,
        }

    def get_full_state(self) -> dict[str, Any]:
        state = self.db.get_full_state()
        state["connector_mode"] = self.mode
        return state

    def reset_from_seed(self) -> dict[str, Any]:
        state = self.db.reset_from_seed()
        state["connector_mode"] = self.mode
        return state

    def get_machine_status(self, machine_id: str) -> dict[str, Any]:
        return self.db.get_machine_status(machine_id)

    def check_spare_inventory(self, part_query: str, warehouse_hint: str | None = None) -> dict[str, Any]:
        return self.db.check_spare_inventory(part_query, warehouse_hint)

    def get_inventory_item(self, part_id: str) -> dict[str, Any] | None:
        res = self.db.check_spare_inventory(part_id)
        for p in res.get("parts", []):
            if p["part_id"].upper() == part_id.strip().upper():
                return p
        return None

    def get_work_order(self, work_order_id: str) -> dict[str, Any] | None:
        for wo in self.db.get_full_state().get("work_orders", []):
            if wo["work_order_id"].upper() == work_order_id.strip().upper():
                return wo
        return None

    def check_technician_availability(self, name_or_line: str | None = None) -> dict[str, Any]:
        return self.db.check_technician_availability(name_or_line)

    def triage_plant_priorities(self) -> dict[str, Any]:
        return self.db.triage_plant_priorities()

    def create_work_order(
        self,
        machine_id: str,
        title: str,
        priority: str = "HIGH",
        assigned_to: str = "Ramesh Verma",
        cited_sources: list[str] | None = None,
        loto_verified: bool = False,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        out = self.db.create_work_order(machine_id, title, priority, assigned_to, cited_sources, loto_verified)
        if out.get("success"):
            wo = out["work_order"]
            out["sync_metadata"] = self._meta("local://work-orders", wo["work_order_id"], t0, 201)
            wo["sync_metadata"] = out["sync_metadata"]
        return out

    def complete_work_order(
        self, work_order_id: str, resolution_notes: str, downtime_minutes: int = 15
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        out = self.db.complete_work_order(work_order_id, resolution_notes, downtime_minutes)
        if out.get("success"):
            out["sync_metadata"] = self._meta("local://work-orders/complete", out["work_order_id"], t0, 200)
        return out

    def reserve_spare_part(
        self,
        part_id: str,
        quantity: int = 1,
        work_order_id: str | None = None,
        requested_by: str = "Floor Technician",
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        out = self.db.reserve_spare_part(part_id, quantity, work_order_id, requested_by)
        if out.get("success"):
            res = out["reservation"]
            out["sync_metadata"] = self._meta("local://inventory/reserve", res["reservation_id"], t0, 200)
        return out

    def create_purchase_requisition(
        self, part_id: str, quantity: int = 2, reason: str = "Stock hit reorder threshold", requested_by: str = "Floor Technician"
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        out = self.db.create_purchase_requisition(part_id, quantity, reason, requested_by)
        if out.get("success"):
            out["sync_metadata"] = self._meta("local://purchase-requisitions", out["requisition"]["req_id"], t0, 201)
        return out

    def log_fault_event(
        self, machine_id: str, symptom: str, alarm_code: str | None = None, severity: str = "HIGH", reported_by: str = "Floor Technician"
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        out = self.db.log_fault_event(machine_id, symptom, alarm_code, severity, reported_by)
        if out.get("success"):
            out["sync_metadata"] = self._meta("local://faults", out["fault"]["fault_id"], t0, 201)
        return out

    def escalate_to_supervisor(
        self, machine_id: str, reason: str, severity: str = "CRITICAL", requested_by: str = "Floor Technician"
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        out = self.db.escalate_to_supervisor(machine_id, reason, severity, requested_by)
        if out.get("success"):
            out["sync_metadata"] = self._meta("local://escalations", out["escalation"]["escalation_id"], t0, 201)
        return out

    def log_quality_hold(
        self, machine_id: str, batch_ref: str, reason: str, reported_by: str = "Floor Operator"
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        out = self.db.log_quality_hold(machine_id, batch_ref, reason, reported_by)
        if out.get("success"):
            out["sync_metadata"] = self._meta("local://quality-holds", out["quality_hold"]["hold_id"], t0, 201)
        return out

    def capture_shift_insight(
        self, machine_id: str, title: str, observation: str, language_origin: str = "Hinglish", captured_by: str = "Shift Technician"
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        out = self.db.capture_shift_insight(machine_id, title, observation, language_origin, captured_by)
        if out.get("success"):
            out["sync_metadata"] = self._meta("local://shift-insights", out["insight"]["insight_id"], t0, 201)
        return out

    def generate_shareable_handover(
        self, shift_name: str = "Shift B -> Shift C", recipient: str = "Incoming Shift Lead"
    ) -> dict[str, Any]:
        return self.db.generate_shareable_handover(shift_name, recipient)


class LiveRestConnector:
    """REST client talking to external CMMS & ERP APIs with idempotency & sync receipts."""

    def __init__(
        self,
        local_db: EnterpriseDB,
        base_url: str = "http://127.0.0.1:8100",
        api_token: str | None = None,
        transport: httpx.BaseTransport | None = None,
        timeout: float = 5.0,
    ) -> None:
        self.db = local_db
        self.mode = "live_rest"
        self.base_url = base_url.rstrip("/")
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if api_token:
            headers["Authorization"] = f"Bearer {api_token}"
        self.client = httpx.Client(base_url=self.base_url, headers=headers, transport=transport, timeout=timeout)

    def _meta(
        self, endpoint: str, ext_id: str | None, t0: float, status: int, idem_key: str | None = None, replay: bool = False
    ) -> dict[str, Any]:
        return {
            "connector_mode": "live_rest",
            "external_id": ext_id,
            "http_status": status,
            "idempotency_key": idem_key,
            "idempotent_replay": replay,
            "sync_latency_ms": round((time.perf_counter() - t0) * 1000, 2),
            "endpoint": endpoint,
            "base_url": self.base_url,
        }

    def _request(
        self,
        method: str,
        path: str,
        json_body: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        idem_key: str | None = None,
    ) -> tuple[int, dict[str, Any], float]:
        t0 = time.perf_counter()
        headers = {"X-Idempotency-Key": idem_key} if idem_key else {}
        resp = self.client.request(method, path, json=json_body, params=params, headers=headers)
        data = resp.json() if resp.content else {}
        return resp.status_code, data, t0

    def get_full_state(self) -> dict[str, Any]:
        status, ext_state, _ = self._request("GET", "/api/v1/state")
        if status >= 400:
            fallback = self.db.get_full_state()
            fallback["connector_mode"] = "live_rest_degraded"
            return fallback
        local_state = self.db.get_full_state()
        ext_state["shift_insights"] = local_state.get("shift_insights", [])
        ext_state["shift_briefs"] = local_state.get("shift_briefs", [])
        ext_state["connector_mode"] = "live_rest"
        ext_state["cmms_base_url"] = self.base_url
        return ext_state

    def reset_from_seed(self) -> dict[str, Any]:
        self.db.reset_from_seed()
        self._request("POST", "/api/v1/reset")
        return self.get_full_state()

    def get_machine_status(self, machine_id: str) -> dict[str, Any]:
        _, data, _ = self._request("GET", f"/api/v1/machines/{machine_id.strip()}")
        return data

    def check_spare_inventory(self, part_query: str, warehouse_hint: str | None = None) -> dict[str, Any]:
        params: dict[str, Any] = {"part_query": part_query}
        if warehouse_hint:
            params["warehouse_hint"] = warehouse_hint
        _, data, _ = self._request("GET", "/api/v1/inventory", params=params)
        return data

    def get_inventory_item(self, part_id: str) -> dict[str, Any] | None:
        status, data, _ = self._request("GET", f"/api/v1/inventory/{part_id.strip()}")
        return data if status == 200 else None

    def get_work_order(self, work_order_id: str) -> dict[str, Any] | None:
        status, data, _ = self._request("GET", f"/api/v1/work-orders/{work_order_id.strip()}")
        return data if status == 200 else None

    def check_technician_availability(self, name_or_line: str | None = None) -> dict[str, Any]:
        params = {"name_or_line": name_or_line} if name_or_line else None
        _, data, _ = self._request("GET", "/api/v1/technicians", params=params)
        return data

    def triage_plant_priorities(self) -> dict[str, Any]:
        _, data, _ = self._request("GET", "/api/v1/triage")
        return data

    def create_work_order(
        self,
        machine_id: str,
        title: str,
        priority: str = "HIGH",
        assigned_to: str = "Ramesh Verma",
        cited_sources: list[str] | None = None,
        loto_verified: bool = False,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        idem = idempotency_key or str(uuid.uuid4())
        status, data, t0 = self._request(
            "POST",
            "/api/v1/work-orders",
            json_body={
                "machine_id": machine_id,
                "title": title,
                "priority": priority,
                "assigned_to": assigned_to,
                "cited_sources": cited_sources or [],
                "loto_verified": loto_verified,
            },
            idem_key=idem,
        )
        if status >= 400:
            return {"success": False, "error": data.get("detail", f"HTTP {status}"), "http_status": status}
        meta = self._meta(
            "POST /api/v1/work-orders",
            data.get("external_id"),
            t0,
            status,
            idem_key=idem,
            replay=bool(data.get("idempotent_replay", False)),
        )
        data["sync_metadata"] = meta
        if "work_order" in data:
            data["work_order"]["sync_metadata"] = meta
        return data

    def complete_work_order(
        self, work_order_id: str, resolution_notes: str, downtime_minutes: int = 15
    ) -> dict[str, Any]:
        status, data, t0 = self._request(
            "POST",
            f"/api/v1/work-orders/{work_order_id.strip()}/complete",
            json_body={"resolution_notes": resolution_notes, "downtime_minutes": downtime_minutes},
        )
        if status >= 400:
            return {"success": False, "error": data.get("detail", f"HTTP {status}"), "http_status": status}
        data["sync_metadata"] = self._meta("POST /api/v1/work-orders/complete", data.get("external_id"), t0, status)
        return data

    def reserve_spare_part(
        self,
        part_id: str,
        quantity: int = 1,
        work_order_id: str | None = None,
        requested_by: str = "Floor Technician",
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        idem = idempotency_key or str(uuid.uuid4())
        status, data, t0 = self._request(
            "POST",
            "/api/v1/inventory/reserve",
            json_body={
                "part_id": part_id,
                "quantity": quantity,
                "work_order_id": work_order_id,
                "requested_by": requested_by,
            },
            idem_key=idem,
        )
        if status >= 400:
            return {"success": False, "error": data.get("detail", f"HTTP {status}"), "http_status": status}
        meta = self._meta(
            "POST /api/v1/inventory/reserve",
            data.get("external_id"),
            t0,
            status,
            idem_key=idem,
            replay=bool(data.get("idempotent_replay", False)),
        )
        data["sync_metadata"] = meta
        if "reservation" in data:
            data["reservation"]["sync_metadata"] = meta
        return data

    def create_purchase_requisition(
        self, part_id: str, quantity: int = 2, reason: str = "Stock hit reorder threshold", requested_by: str = "Floor Technician"
    ) -> dict[str, Any]:
        status, data, t0 = self._request(
            "POST",
            "/api/v1/purchase-requisitions",
            json_body={"part_id": part_id, "quantity": quantity, "reason": reason, "requested_by": requested_by},
        )
        if status >= 400:
            return {"success": False, "error": data.get("detail", f"HTTP {status}"), "http_status": status}
        data["sync_metadata"] = self._meta("POST /api/v1/purchase-requisitions", data.get("external_id"), t0, status)
        return data

    def log_fault_event(
        self, machine_id: str, symptom: str, alarm_code: str | None = None, severity: str = "HIGH", reported_by: str = "Floor Technician"
    ) -> dict[str, Any]:
        status, data, t0 = self._request(
            "POST",
            "/api/v1/faults",
            json_body={"machine_id": machine_id, "symptom": symptom, "alarm_code": alarm_code, "severity": severity, "reported_by": reported_by},
        )
        if status >= 400:
            return {"success": False, "error": data.get("detail", f"HTTP {status}"), "http_status": status}
        data["sync_metadata"] = self._meta("POST /api/v1/faults", data.get("external_id"), t0, status)
        return data

    def escalate_to_supervisor(
        self, machine_id: str, reason: str, severity: str = "CRITICAL", requested_by: str = "Floor Technician"
    ) -> dict[str, Any]:
        status, data, t0 = self._request(
            "POST",
            "/api/v1/escalations",
            json_body={"machine_id": machine_id, "reason": reason, "severity": severity, "requested_by": requested_by},
        )
        if status >= 400:
            return {"success": False, "error": data.get("detail", f"HTTP {status}"), "http_status": status}
        data["sync_metadata"] = self._meta("POST /api/v1/escalations", data.get("external_id"), t0, status)
        return data

    def log_quality_hold(
        self, machine_id: str, batch_ref: str, reason: str, reported_by: str = "Floor Operator"
    ) -> dict[str, Any]:
        status, data, t0 = self._request(
            "POST",
            "/api/v1/quality-holds",
            json_body={"machine_id": machine_id, "batch_ref": batch_ref, "reason": reason, "reported_by": reported_by},
        )
        if status >= 400:
            return {"success": False, "error": data.get("detail", f"HTTP {status}"), "http_status": status}
        data["sync_metadata"] = self._meta("POST /api/v1/quality-holds", data.get("external_id"), t0, status)
        return data

    def capture_shift_insight(
        self, machine_id: str, title: str, observation: str, language_origin: str = "Hinglish", captured_by: str = "Shift Technician"
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        out = self.db.capture_shift_insight(machine_id, title, observation, language_origin, captured_by)
        if out.get("success"):
            out["sync_metadata"] = self._meta("local://shift-insights", out["insight"]["insight_id"], t0, 201)
        return out

    def generate_shareable_handover(
        self, shift_name: str = "Shift B -> Shift C", recipient: str = "Incoming Shift Lead"
    ) -> dict[str, Any]:
        # Build handover from live external CMMS state + local tribal KB
        state = self.get_full_state()
        open_wos = [w for w in state.get("work_orders", []) if w["status"] != "COMPLETED"]
        lines = [
            f"# VPedia FloorOps — Live Shift Handover Brief ({shift_name})",
            f"**Prepared for:** {recipient} | **CMMS Mode:** `{self.mode}` ({self.base_url})",
            "",
            "## 1. Active Work Orders & Escalations",
        ]
        for esc in state.get("supervisor_escalations", []):
            lines.append(
                f"- **ESCALATION {esc['external_id']}** [{esc['severity']}] `{esc['machine_id']}` (₹{esc['downtime_burn_rate_inr_min']}/min) — {esc['reason']}"
            )
        for w in open_wos:
            lines.append(
                f"- **{w.get('external_id', w['work_order_id'])}** [{w['priority']}] `{w['machine_id']}` — {w['title']} (Assigned: {w['assigned_to']})"
            )
        if not open_wos:
            lines.append("- No open work orders.")
        lines.extend(["", "## 2. Low-Stock Alerts & Quality Holds"])
        for alert in state.get("low_stock_alerts", []):
            lines.append(f"- **REORDER:** `{alert['part_id']}` at {alert['qty_available']} units")
        for qh in state.get("quality_holds", []):
            lines.append(f"- **QA HOLD {qh.get('external_id', qh['hold_id'])}** `{qh['machine_id']}`: {qh['batch_ref']} — {qh['reason']}")
        lines.extend(["", "## 3. Tribal Knowledge Insights"])
        for ins in state.get("shift_insights", [])[:5]:
            lines.append(f"- **{ins['insight_id']}**: {ins['title']} — {ins['observation']}")
        brief_md = "\n".join(lines)
        return {
            "success": True,
            "brief": {
                "brief_id": f"BRIEF-LIVE-{int(time.time()) % 10000:04d}",
                "shift_name": shift_name,
                "recipient": recipient,
                "markdown_body": brief_md,
                "created_at": "",
            },
        }


def build_connector(db: EnterpriseDB) -> CmmsErpConnector:
    mode = os.getenv("CMMS_MODE", "local").strip().lower()
    if mode == "live_rest":
        base_url = os.getenv("CMMS_BASE_URL", "http://127.0.0.1:8100").strip()
        token = os.getenv("CMMS_API_TOKEN", "").strip() or None
        return LiveRestConnector(local_db=db, base_url=base_url, api_token=token)
    return LocalSqliteConnector(db)
