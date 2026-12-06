"""Standalone Live External CMMS & ERP REST Service (runs separately on port 8100).

Provides real HTTP REST endpoints with X-Idempotency-Key deduplication and
atomic/optimistic spare-part locking (HTTP 409 Conflict on contention).
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

from fastapi import FastAPI, Header, HTTPException, Response
from pydantic import BaseModel, Field

from app.enterprise_db import resolve_part_id

IST = timezone(timedelta(hours=5, minutes=30))
DATA_DIR = Path(__file__).resolve().parent / "app" / "data"
SEED_PATH = DATA_DIR / "seed_enterprise.json"
EXT_DB_PATH = DATA_DIR / "external_cmms.db"


def _now_iso() -> str:
    return datetime.now(IST).isoformat(timespec="seconds")


class ExternalCmmsStore:
    """External CMMS & ERP persistence simulating a standalone plant ERP/CMMS backend."""

    def __init__(self, db_path: Path | str = EXT_DB_PATH, seed_path: Path | str = SEED_PATH) -> None:
        self.db_path = Path(db_path)
        self.seed_path = Path(seed_path)
        self._lock = threading.RLock()
        self._init_schema()
        if self._is_empty():
            self.reset_from_seed()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_schema(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS machines (
                    machine_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    line TEXT NOT NULL,
                    status TEXT NOT NULL,
                    active_alarm TEXT,
                    alarm_summary TEXT,
                    downtime_cost_per_min_inr INTEGER NOT NULL,
                    last_serviced TEXT
                );
                CREATE TABLE IF NOT EXISTS technicians (
                    tech_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    role TEXT NOT NULL,
                    shift TEXT NOT NULL,
                    languages_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    assigned_line TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS spare_parts (
                    part_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    warehouse TEXT NOT NULL,
                    bin_location TEXT NOT NULL,
                    qty_available INTEGER NOT NULL,
                    reorder_level INTEGER NOT NULL,
                    unit_cost_inr INTEGER NOT NULL,
                    lead_time_days INTEGER NOT NULL,
                    compatible_machines_json TEXT NOT NULL,
                    version INTEGER NOT NULL DEFAULT 1
                );
                CREATE TABLE IF NOT EXISTS part_reservations (
                    reservation_id TEXT PRIMARY KEY,
                    external_id TEXT NOT NULL,
                    part_id TEXT NOT NULL,
                    quantity INTEGER NOT NULL,
                    work_order_id TEXT,
                    requested_by TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS work_orders (
                    work_order_id TEXT PRIMARY KEY,
                    external_id TEXT NOT NULL,
                    machine_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    priority TEXT NOT NULL,
                    status TEXT NOT NULL,
                    assigned_to TEXT NOT NULL,
                    cited_sources_json TEXT NOT NULL,
                    loto_verified INTEGER NOT NULL DEFAULT 0,
                    resolution_notes TEXT,
                    downtime_minutes INTEGER,
                    completed_at TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS fault_logs (
                    fault_id TEXT PRIMARY KEY,
                    external_id TEXT NOT NULL,
                    machine_id TEXT NOT NULL,
                    alarm_code TEXT,
                    symptom TEXT NOT NULL,
                    reported_by TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS purchase_requisitions (
                    req_id TEXT PRIMARY KEY,
                    external_id TEXT NOT NULL,
                    part_id TEXT NOT NULL,
                    part_name TEXT NOT NULL,
                    quantity INTEGER NOT NULL,
                    lead_time_days INTEGER NOT NULL,
                    estimated_cost_inr INTEGER NOT NULL,
                    reason TEXT NOT NULL,
                    status TEXT NOT NULL,
                    requested_by TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS supervisor_escalations (
                    escalation_id TEXT PRIMARY KEY,
                    external_id TEXT NOT NULL,
                    machine_id TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    downtime_burn_rate_inr_min INTEGER NOT NULL,
                    open_fault_count INTEGER NOT NULL,
                    requested_by TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS quality_holds (
                    hold_id TEXT PRIMARY KEY,
                    external_id TEXT NOT NULL,
                    machine_id TEXT NOT NULL,
                    batch_ref TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    status TEXT NOT NULL,
                    reported_by TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS idempotency_keys (
                    idem_key TEXT PRIMARY KEY,
                    endpoint TEXT NOT NULL,
                    status_code INTEGER NOT NULL,
                    response_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

    def _is_empty(self) -> bool:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM machines").fetchone()
            return int(row["cnt"]) == 0

    def load_seed(self) -> dict[str, Any]:
        return json.loads(self.seed_path.read_text(encoding="utf-8"))

    def reset_from_seed(self) -> dict[str, Any]:
        seed = self.load_seed()
        with self._lock, self._connect() as conn:
            for tbl in (
                "machines",
                "technicians",
                "spare_parts",
                "part_reservations",
                "work_orders",
                "fault_logs",
                "purchase_requisitions",
                "supervisor_escalations",
                "quality_holds",
                "idempotency_keys",
            ):
                conn.execute(f"DELETE FROM {tbl}")

            for m in seed.get("machines", []):
                conn.execute(
                    """
                    INSERT INTO machines
                    (machine_id, name, line, status, active_alarm, alarm_summary, downtime_cost_per_min_inr, last_serviced)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        m["machine_id"],
                        m["name"],
                        m["line"],
                        m["status"],
                        m.get("active_alarm"),
                        m.get("alarm_summary"),
                        m["downtime_cost_per_min_inr"],
                        m.get("last_serviced"),
                    ),
                )
            for t in seed.get("technicians", []):
                conn.execute(
                    """
                    INSERT INTO technicians
                    (tech_id, name, role, shift, languages_json, status, assigned_line)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        t["tech_id"],
                        t["name"],
                        t["role"],
                        t["shift"],
                        json.dumps(t["languages"]),
                        t["status"],
                        t["assigned_line"],
                    ),
                )
            for p in seed.get("spare_parts", []):
                conn.execute(
                    """
                    INSERT INTO spare_parts
                    (part_id, name, category, warehouse, bin_location, qty_available,
                     reorder_level, unit_cost_inr, lead_time_days, compatible_machines_json, version)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
                    """,
                    (
                        p["part_id"],
                        p["name"],
                        p["category"],
                        p["warehouse"],
                        p["bin_location"],
                        p["qty_available"],
                        p["reorder_level"],
                        p["unit_cost_inr"],
                        p["lead_time_days"],
                        json.dumps(p["compatible_machines"]),
                    ),
                )
            for wo in seed.get("work_orders", []):
                conn.execute(
                    """
                    INSERT INTO work_orders
                    (work_order_id, external_id, machine_id, title, priority, status, assigned_to, cited_sources_json, loto_verified, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
                    """,
                    (
                        wo["work_order_id"],
                        f"EXT-{wo['work_order_id']}",
                        wo["machine_id"],
                        wo["title"],
                        wo["priority"],
                        wo["status"],
                        wo["assigned_to"],
                        json.dumps(wo.get("cited_sources", [])),
                        wo["created_at"],
                    ),
                )
            for fl in seed.get("fault_logs", []):
                conn.execute(
                    """
                    INSERT INTO fault_logs (fault_id, external_id, machine_id, alarm_code, symptom, reported_by, severity, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        fl["fault_id"],
                        f"EXT-{fl['fault_id']}",
                        fl["machine_id"],
                        fl.get("alarm_code"),
                        fl["symptom"],
                        fl["reported_by"],
                        fl["severity"],
                        fl["created_at"],
                    ),
                )
        return self.get_state()

    def _get_idempotent(self, conn: sqlite3.Connection, idem_key: str | None) -> tuple[int, dict[str, Any]] | None:
        if not idem_key:
            return None
        row = conn.execute(
            "SELECT status_code, response_json FROM idempotency_keys WHERE idem_key = ?", (idem_key,)
        ).fetchone()
        if not row:
            return None
        return int(row["status_code"]), json.loads(row["response_json"])

    def _save_idempotent(
        self, conn: sqlite3.Connection, idem_key: str | None, endpoint: str, status_code: int, payload: dict[str, Any]
    ) -> None:
        if not idem_key:
            return
        conn.execute(
            """
            INSERT OR REPLACE INTO idempotency_keys (idem_key, endpoint, status_code, response_json, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (idem_key, endpoint, status_code, json.dumps(payload), _now_iso()),
        )

    def get_state(self) -> dict[str, Any]:
        seed = self.load_seed()
        with self._lock, self._connect() as conn:
            machines = [dict(r) for r in conn.execute("SELECT * FROM machines ORDER BY machine_id")]
            technicians = []
            for r in conn.execute("SELECT * FROM technicians ORDER BY tech_id"):
                d = dict(r)
                d["languages"] = json.loads(d.pop("languages_json"))
                technicians.append(d)
            spare_parts = []
            low_stock_alerts = []
            for r in conn.execute("SELECT * FROM spare_parts ORDER BY part_id"):
                d = dict(r)
                d["compatible_machines"] = json.loads(d.pop("compatible_machines_json"))
                d["low_stock"] = d["qty_available"] <= d["reorder_level"]
                spare_parts.append(d)
                if d["low_stock"]:
                    low_stock_alerts.append(
                        {
                            "part_id": d["part_id"],
                            "name": d["name"],
                            "qty_available": d["qty_available"],
                            "reorder_level": d["reorder_level"],
                            "warehouse": d["warehouse"],
                        }
                    )
            work_orders = []
            for r in conn.execute("SELECT * FROM work_orders ORDER BY created_at DESC"):
                d = dict(r)
                d["cited_sources"] = json.loads(d.pop("cited_sources_json"))
                d["loto_verified"] = bool(d.get("loto_verified", 0))
                work_orders.append(d)

            return {
                "plant_meta": seed.get("plant_meta", {}),
                "machines": machines,
                "technicians": technicians,
                "spare_parts": spare_parts,
                "part_reservations": [
                    dict(r) for r in conn.execute("SELECT * FROM part_reservations ORDER BY created_at DESC")
                ],
                "low_stock_alerts": low_stock_alerts,
                "work_orders": work_orders,
                "fault_logs": [dict(r) for r in conn.execute("SELECT * FROM fault_logs ORDER BY created_at DESC")],
                "purchase_requisitions": [
                    dict(r) for r in conn.execute("SELECT * FROM purchase_requisitions ORDER BY created_at DESC")
                ],
                "supervisor_escalations": [
                    dict(r) for r in conn.execute("SELECT * FROM supervisor_escalations ORDER BY created_at DESC")
                ],
                "quality_holds": [dict(r) for r in conn.execute("SELECT * FROM quality_holds ORDER BY created_at DESC")],
            }


class WorkOrderCreateIn(BaseModel):
    machine_id: str
    title: str
    priority: str = "HIGH"
    assigned_to: str = "Ramesh Verma"
    cited_sources: list[str] = Field(default_factory=list)
    loto_verified: bool = False


class WorkOrderCompleteIn(BaseModel):
    resolution_notes: str
    downtime_minutes: int = 15


class ReserveSpareIn(BaseModel):
    part_id: str
    quantity: int = 1
    work_order_id: str | None = None
    requested_by: str = "Floor Technician"


class PurchaseReqIn(BaseModel):
    part_id: str
    quantity: int = 2
    reason: str = "Stock hit reorder threshold"
    requested_by: str = "Floor Technician"


class FaultLogIn(BaseModel):
    machine_id: str
    symptom: str
    alarm_code: str | None = None
    severity: str = "HIGH"
    reported_by: str = "Floor Technician"


class EscalationIn(BaseModel):
    machine_id: str
    reason: str
    severity: str = "CRITICAL"
    requested_by: str = "Floor Technician"


class QualityHoldIn(BaseModel):
    machine_id: str
    batch_ref: str
    reason: str
    reported_by: str = "Floor Operator"


store = ExternalCmmsStore()
app = FastAPI(title="External Live CMMS & ERP REST Service", version="1.0.0")


@app.get("/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "service": "external_cmms_erp", "port": int(os.getenv("CMMS_PORT", "8100"))}


@app.get("/api/v1/state")
def api_state() -> dict[str, Any]:
    return store.get_state()


@app.post("/api/v1/reset")
def api_reset() -> dict[str, Any]:
    return {"status": "reset", "state": store.reset_from_seed()}


@app.get("/api/v1/machines/{machine_id}")
def get_machine(machine_id: str) -> dict[str, Any]:
    needle = machine_id.strip().upper()
    with store._lock, store._connect() as conn:
        row = conn.execute(
            "SELECT * FROM machines WHERE UPPER(machine_id) = ? OR UPPER(line) LIKE ?", (needle, f"%{needle}%")
        ).fetchone()
        if not row:
            avail = [dict(r) for r in conn.execute("SELECT machine_id, name, status FROM machines")]
            return {"found": False, "error": f"Machine '{machine_id}' not found", "available": avail}
        machine = dict(row)
        wos = []
        for r in conn.execute(
            "SELECT * FROM work_orders WHERE machine_id = ? ORDER BY created_at DESC LIMIT 5", (machine["machine_id"],)
        ):
            d = dict(r)
            d["cited_sources"] = json.loads(d.pop("cited_sources_json"))
            d["loto_verified"] = bool(d.get("loto_verified", 0))
            wos.append(d)
        faults = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM fault_logs WHERE machine_id = ? ORDER BY created_at DESC LIMIT 5", (machine["machine_id"],)
            )
        ]
    return {"found": True, "machine": machine, "recent_work_orders": wos, "recent_faults": faults}


@app.get("/api/v1/technicians")
def get_technicians(name_or_line: str | None = None) -> dict[str, Any]:
    with store._lock, store._connect() as conn:
        rows = [dict(r) for r in conn.execute("SELECT * FROM technicians ORDER BY tech_id")]
    techs = []
    for r in rows:
        d = dict(r)
        d["languages"] = json.loads(d.pop("languages_json"))
        d["is_on_shift"] = d["status"] != "OFF_SHIFT"
        techs.append(d)
    on_shift = [t for t in techs if t["is_on_shift"]]
    if not name_or_line or not name_or_line.strip():
        return {"technicians": techs, "on_shift_available": on_shift}
    needle = name_or_line.strip().lower()
    matched = [
        t
        for t in techs
        if needle in t["name"].lower() or needle in t["assigned_line"].lower() or needle in t["role"].lower()
    ]
    return {
        "query": name_or_line,
        "matched": matched,
        "off_shift_warning": any(not t["is_on_shift"] for t in matched),
        "recommended_on_shift": on_shift,
    }


@app.get("/api/v1/triage")
def get_triage() -> dict[str, Any]:
    state = store.get_state()
    weights = {"ESCALATED": 400, "ALARM": 300, "MAINTENANCE_QUEUED": 220, "DEGRADED": 150, "RUNNING": 10}
    on_shift = [t for t in state["technicians"] if t["status"] != "OFF_SHIFT"]
    ranked = []
    for m in state["machines"]:
        open_wos = [w for w in state["work_orders"] if w["machine_id"] == m["machine_id"] and w["status"] != "COMPLETED"]
        score = weights.get(m["status"], 50) + (m["downtime_cost_per_min_inr"] / 50.0)
        if not open_wos and m["status"] in {"ALARM", "ESCALATED", "DEGRADED"}:
            score += 60
        ranked.append(
            {
                "machine_id": m["machine_id"],
                "name": m["name"],
                "line": m["line"],
                "status": m["status"],
                "active_alarm": m["active_alarm"],
                "downtime_cost_per_min_inr": m["downtime_cost_per_min_inr"],
                "open_work_orders": [w["work_order_id"] for w in open_wos],
                "priority_score": round(score, 1),
            }
        )
    ranked.sort(key=lambda item: -item["priority_score"])
    return {"ranked_machines": ranked, "on_shift_technicians": on_shift}


@app.get("/api/v1/inventory")
def search_inventory(part_query: str = "", warehouse_hint: str | None = None) -> dict[str, Any]:
    tokens = [t.lower() for t in part_query.replace("-", " ").split() if t.strip()]
    raw_upper = part_query.strip().upper()
    with store._lock, store._connect() as conn:
        rows = [dict(r) for r in conn.execute("SELECT * FROM spare_parts")]
    known_ids = [r["part_id"] for r in rows]
    fuzzy_pid = resolve_part_id(part_query, known_ids) if part_query.strip() else ""
    matches = []
    for r in rows:
        part = dict(r)
        part["compatible_machines"] = json.loads(part.pop("compatible_machines_json"))
        part["low_stock"] = part["qty_available"] <= part["reorder_level"]
        if not tokens:
            matches.append((1, part))
            continue
        hay = " ".join(
            [part["part_id"], part["name"], part["category"], part["warehouse"], " ".join(part["compatible_machines"])]
        ).lower()
        score = 15 if (fuzzy_pid and part["part_id"].upper() == fuzzy_pid.upper()) else 0
        if raw_upper and raw_upper in part["part_id"].upper():
            score += 10
        score += sum(2 for tok in tokens if tok in hay)
        if warehouse_hint and warehouse_hint.lower() in part["warehouse"].lower():
            score += 1
        if score > 0:
            matches.append((score, part))
    matches.sort(key=lambda item: (-item[0], item[1]["part_id"]))
    parts = [m[1] for m in matches[:5]]
    return {"query": part_query, "count": len(parts), "parts": parts}


@app.get("/api/v1/inventory/{part_id}")
def get_inventory_item(part_id: str) -> dict[str, Any]:
    with store._lock, store._connect() as conn:
        known_ids = [r["part_id"] for r in conn.execute("SELECT part_id FROM spare_parts").fetchall()]
        norm_part = resolve_part_id(part_id, known_ids)
        row = conn.execute("SELECT * FROM spare_parts WHERE UPPER(part_id) = ?", (norm_part.upper(),)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail=f"Spare part '{part_id}' not found")
    d = dict(row)
    d["compatible_machines"] = json.loads(d.pop("compatible_machines_json"))
    d["low_stock"] = d["qty_available"] <= d["reorder_level"]
    return d


@app.get("/api/v1/work-orders/{work_order_id}")
def get_work_order(work_order_id: str) -> dict[str, Any]:
    with store._lock, store._connect() as conn:
        row = conn.execute(
            "SELECT * FROM work_orders WHERE UPPER(work_order_id) = ? OR UPPER(external_id) = ?",
            (work_order_id.strip().upper(), work_order_id.strip().upper()),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail=f"Work order '{work_order_id}' not found")
    d = dict(row)
    d["cited_sources"] = json.loads(d.pop("cited_sources_json"))
    d["loto_verified"] = bool(d.get("loto_verified", 0))
    return d


@app.post("/api/v1/work-orders", status_code=201)
def create_work_order(
    body: WorkOrderCreateIn,
    response: Response,
    x_idempotency_key: str | None = Header(default=None),
) -> dict[str, Any]:
    with store._lock, store._connect() as conn:
        cached = store._get_idempotent(conn, x_idempotency_key)
        if cached:
            response.status_code = 200
            return {**cached[1], "idempotent_replay": True}

        norm_machine = body.machine_id.strip().upper()
        m_row = conn.execute("SELECT * FROM machines WHERE UPPER(machine_id) = ?", (norm_machine,)).fetchone()
        if not m_row:
            raise HTTPException(status_code=404, detail=f"Unknown machine_id '{body.machine_id}'")

        # Resolve technician name
        hint = body.assigned_to.strip().lower()
        assignee = body.assigned_to.strip() or "Unassigned"
        for tr in conn.execute("SELECT name FROM technicians").fetchall():
            if hint in tr["name"].lower():
                assignee = tr["name"]
                break

        tech_row = conn.execute("SELECT shift, status FROM technicians WHERE name = ?", (assignee,)).fetchone()
        off_shift_warning = None
        if tech_row and tech_row["status"] == "OFF_SHIFT":
            off_shift_warning = f"{assignee} is currently OFF_SHIFT ({tech_row['shift']})."

        norm_priority = body.priority.strip().upper()
        if norm_priority not in {"LOW", "MEDIUM", "HIGH", "CRITICAL"}:
            norm_priority = "HIGH"

        cnt = int(conn.execute("SELECT COUNT(*) AS cnt FROM work_orders").fetchone()["cnt"])
        wo_id = f"WO-2026-{1039 + cnt}"
        ext_id = f"EXT-{wo_id}"
        created_at = _now_iso()

        conn.execute(
            """
            INSERT INTO work_orders
            (work_order_id, external_id, machine_id, title, priority, status, assigned_to, cited_sources_json, loto_verified, created_at)
            VALUES (?, ?, ?, ?, ?, 'OPEN', ?, ?, ?, ?)
            """,
            (
                wo_id,
                ext_id,
                norm_machine,
                body.title.strip(),
                norm_priority,
                assignee,
                json.dumps(body.cited_sources),
                1 if body.loto_verified else 0,
                created_at,
            ),
        )
        conn.execute("UPDATE machines SET status = 'MAINTENANCE_QUEUED' WHERE machine_id = ?", (norm_machine,))

        payload: dict[str, Any] = {
            "success": True,
            "external_id": ext_id,
            "work_order": {
                "work_order_id": wo_id,
                "external_id": ext_id,
                "machine_id": norm_machine,
                "title": body.title.strip(),
                "priority": norm_priority,
                "status": "OPEN",
                "assigned_to": assignee,
                "cited_sources": body.cited_sources,
                "loto_verified": body.loto_verified,
                "resolution_notes": None,
                "downtime_minutes": None,
                "completed_at": None,
                "created_at": created_at,
            },
        }
        if off_shift_warning:
            payload["warning"] = off_shift_warning
        store._save_idempotent(conn, x_idempotency_key, "POST /api/v1/work-orders", 201, payload)
        response.status_code = 201
        return payload


@app.post("/api/v1/work-orders/{work_order_id}/complete")
def complete_work_order(work_order_id: str, body: WorkOrderCompleteIn) -> dict[str, Any]:
    norm_wo = work_order_id.strip().upper()
    completed_at = _now_iso()
    dt_mins = max(0, int(body.downtime_minutes))
    with store._lock, store._connect() as conn:
        row = conn.execute("SELECT * FROM work_orders WHERE UPPER(work_order_id) = ?", (norm_wo,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail=f"Work order '{work_order_id}' not found")
        machine_id = row["machine_id"]
        conn.execute(
            """
            UPDATE work_orders
            SET status = 'COMPLETED', resolution_notes = ?, downtime_minutes = ?, completed_at = ?
            WHERE work_order_id = ?
            """,
            (body.resolution_notes.strip(), dt_mins, completed_at, row["work_order_id"]),
        )
        open_other = conn.execute(
            "SELECT COUNT(*) AS cnt FROM work_orders WHERE machine_id = ? AND status != 'COMPLETED'", (machine_id,)
        ).fetchone()
        restored = int(open_other["cnt"]) == 0
        if restored:
            conn.execute(
                "UPDATE machines SET status = 'RUNNING', active_alarm = NULL, alarm_summary = ? WHERE machine_id = ?",
                (f"Recovered ({row['work_order_id']}: {body.resolution_notes.strip()})", machine_id),
            )
    return {
        "success": True,
        "external_id": row["external_id"],
        "work_order_id": row["work_order_id"],
        "machine_id": machine_id,
        "status": "COMPLETED",
        "downtime_minutes": dt_mins,
        "resolution_notes": body.resolution_notes.strip(),
        "machine_restored_to_running": restored,
        "completed_at": completed_at,
    }


@app.post("/api/v1/inventory/reserve")
def reserve_spare(
    body: ReserveSpareIn,
    response: Response,
    x_idempotency_key: str | None = Header(default=None),
) -> dict[str, Any]:
    qty = max(1, int(body.quantity))
    with store._lock, store._connect() as conn:
        cached = store._get_idempotent(conn, x_idempotency_key)
        if cached:
            response.status_code = cached[0]
            return {**cached[1], "idempotent_replay": True}

        known_ids = [r["part_id"] for r in conn.execute("SELECT part_id FROM spare_parts").fetchall()]
        norm_part = resolve_part_id(body.part_id, known_ids)
        row = conn.execute("SELECT * FROM spare_parts WHERE UPPER(part_id) = ?", (norm_part.upper(),)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail=f"Spare part '{body.part_id}' not found")
        available = int(row["qty_available"])
        current_ver = int(row["version"])
        if available < qty:
            raise HTTPException(
                status_code=409,
                detail=f"Optimistic lock / stock conflict for {norm_part}: requested {qty}, available {available}",
            )

        new_qty = available - qty
        cur = conn.execute(
            "UPDATE spare_parts SET qty_available = ?, version = version + 1 WHERE part_id = ? AND version = ? AND qty_available >= ?",
            (new_qty, row["part_id"], current_ver, qty),
        )
        if cur.rowcount != 1:
            raise HTTPException(status_code=409, detail=f"Concurrent update conflict on {norm_part}")

        res_count = int(conn.execute("SELECT COUNT(*) AS cnt FROM part_reservations").fetchone()["cnt"])
        res_id = f"RES-2026-{201 + res_count}"
        ext_id = f"EXT-{res_id}"
        created_at = _now_iso()
        conn.execute(
            """
            INSERT INTO part_reservations
            (reservation_id, external_id, part_id, quantity, work_order_id, requested_by, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (res_id, ext_id, row["part_id"], qty, body.work_order_id, body.requested_by, created_at),
        )
        payload = {
            "success": True,
            "external_id": ext_id,
            "reservation": {
                "reservation_id": res_id,
                "external_id": ext_id,
                "part_id": row["part_id"],
                "part_name": row["name"],
                "warehouse": row["warehouse"],
                "bin_location": row["bin_location"],
                "quantity_reserved": qty,
                "remaining_qty": new_qty,
                "reorder_level": int(row["reorder_level"]),
                "low_stock_alert": new_qty <= int(row["reorder_level"]),
                "work_order_id": body.work_order_id,
                "requested_by": body.requested_by,
                "created_at": created_at,
            },
        }
        store._save_idempotent(conn, x_idempotency_key, "POST /api/v1/inventory/reserve", 200, payload)
        return payload


@app.post("/api/v1/purchase-requisitions", status_code=201)
def create_purchase_req(body: PurchaseReqIn) -> dict[str, Any]:
    qty = max(1, int(body.quantity))
    with store._lock, store._connect() as conn:
        known_ids = [r["part_id"] for r in conn.execute("SELECT part_id FROM spare_parts").fetchall()]
        norm_part = resolve_part_id(body.part_id, known_ids)
        row = conn.execute("SELECT * FROM spare_parts WHERE UPPER(part_id) = ?", (norm_part.upper(),)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail=f"Spare part '{body.part_id}' not found")
        cnt = int(conn.execute("SELECT COUNT(*) AS cnt FROM purchase_requisitions").fetchone()["cnt"])
        req_id = f"PR-2026-{301 + cnt}"
        ext_id = f"EXT-{req_id}"
        created_at = _now_iso()
        est_cost = qty * int(row["unit_cost_inr"])
        conn.execute(
            """
            INSERT INTO purchase_requisitions
            (req_id, external_id, part_id, part_name, quantity, lead_time_days, estimated_cost_inr, reason, status, requested_by, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'SUBMITTED', ?, ?)
            """,
            (
                req_id,
                ext_id,
                row["part_id"],
                row["name"],
                qty,
                int(row["lead_time_days"]),
                est_cost,
                body.reason.strip(),
                body.requested_by,
                created_at,
            ),
        )
    return {
        "success": True,
        "external_id": ext_id,
        "requisition": {
            "req_id": req_id,
            "external_id": ext_id,
            "part_id": row["part_id"],
            "part_name": row["name"],
            "quantity": qty,
            "lead_time_days": int(row["lead_time_days"]),
            "estimated_cost_inr": est_cost,
            "reason": body.reason.strip(),
            "status": "SUBMITTED",
            "requested_by": body.requested_by,
            "created_at": created_at,
        },
    }


@app.post("/api/v1/faults", status_code=201)
def create_fault(body: FaultLogIn) -> dict[str, Any]:
    norm_machine = body.machine_id.strip().upper()
    norm_sev = body.severity.strip().upper()
    if norm_sev not in {"LOW", "MEDIUM", "HIGH", "CRITICAL"}:
        norm_sev = "HIGH"
    with store._lock, store._connect() as conn:
        m_row = conn.execute("SELECT * FROM machines WHERE UPPER(machine_id) = ?", (norm_machine,)).fetchone()
        if not m_row:
            raise HTTPException(status_code=404, detail=f"Unknown machine_id '{body.machine_id}'")
        cnt = int(conn.execute("SELECT COUNT(*) AS cnt FROM fault_logs").fetchone()["cnt"])
        fault_id = f"FLT-2026-{501 + cnt}"
        ext_id = f"EXT-{fault_id}"
        created_at = _now_iso()
        conn.execute(
            """
            INSERT INTO fault_logs (fault_id, external_id, machine_id, alarm_code, symptom, reported_by, severity, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (fault_id, ext_id, norm_machine, body.alarm_code, body.symptom.strip(), body.reported_by, norm_sev, created_at),
        )
        if body.alarm_code:
            conn.execute(
                "UPDATE machines SET active_alarm = ?, alarm_summary = ? WHERE machine_id = ?",
                (body.alarm_code, body.symptom.strip(), norm_machine),
            )
    return {
        "success": True,
        "external_id": ext_id,
        "fault": {
            "fault_id": fault_id,
            "external_id": ext_id,
            "machine_id": norm_machine,
            "alarm_code": body.alarm_code,
            "symptom": body.symptom.strip(),
            "reported_by": body.reported_by,
            "severity": norm_sev,
            "created_at": created_at,
        },
    }


@app.post("/api/v1/escalations", status_code=201)
def create_escalation(body: EscalationIn) -> dict[str, Any]:
    norm_machine = body.machine_id.strip().upper()
    norm_sev = body.severity.strip().upper()
    if norm_sev not in {"HIGH", "CRITICAL"}:
        norm_sev = "CRITICAL"
    with store._lock, store._connect() as conn:
        m_row = conn.execute("SELECT * FROM machines WHERE UPPER(machine_id) = ?", (norm_machine,)).fetchone()
        if not m_row:
            raise HTTPException(status_code=404, detail=f"Unknown machine_id '{body.machine_id}'")
        fault_cnt = int(
            conn.execute("SELECT COUNT(*) AS cnt FROM fault_logs WHERE machine_id = ?", (norm_machine,)).fetchone()["cnt"]
        )
        cnt = int(conn.execute("SELECT COUNT(*) AS cnt FROM supervisor_escalations").fetchone()["cnt"])
        esc_id = f"ESC-2026-{401 + cnt}"
        ext_id = f"EXT-{esc_id}"
        created_at = _now_iso()
        burn_rate = int(m_row["downtime_cost_per_min_inr"])
        conn.execute(
            """
            INSERT INTO supervisor_escalations
            (escalation_id, external_id, machine_id, severity, reason, downtime_burn_rate_inr_min, open_fault_count, requested_by, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'ESCALATED', ?)
            """,
            (esc_id, ext_id, norm_machine, norm_sev, body.reason.strip(), burn_rate, fault_cnt, body.requested_by, created_at),
        )
        conn.execute("UPDATE machines SET status = 'ESCALATED' WHERE machine_id = ?", (norm_machine,))
    return {
        "success": True,
        "external_id": ext_id,
        "escalation": {
            "escalation_id": esc_id,
            "external_id": ext_id,
            "machine_id": norm_machine,
            "severity": norm_sev,
            "reason": body.reason.strip(),
            "downtime_burn_rate_inr_min": burn_rate,
            "open_fault_count": fault_cnt,
            "requested_by": body.requested_by,
            "status": "ESCALATED",
            "created_at": created_at,
        },
    }


@app.post("/api/v1/quality-holds", status_code=201)
def create_quality_hold(body: QualityHoldIn) -> dict[str, Any]:
    norm_machine = body.machine_id.strip().upper()
    with store._lock, store._connect() as conn:
        m_row = conn.execute("SELECT * FROM machines WHERE UPPER(machine_id) = ?", (norm_machine,)).fetchone()
        if not m_row:
            raise HTTPException(status_code=404, detail=f"Unknown machine_id '{body.machine_id}'")
        cnt = int(conn.execute("SELECT COUNT(*) AS cnt FROM quality_holds").fetchone()["cnt"])
        hold_id = f"QH-2026-{601 + cnt}"
        ext_id = f"EXT-{hold_id}"
        created_at = _now_iso()
        conn.execute(
            """
            INSERT INTO quality_holds (hold_id, external_id, machine_id, batch_ref, reason, status, reported_by, created_at)
            VALUES (?, ?, ?, ?, ?, 'HOLD_ACTIVE', ?, ?)
            """,
            (hold_id, ext_id, norm_machine, body.batch_ref.strip(), body.reason.strip(), body.reported_by, created_at),
        )
    return {
        "success": True,
        "external_id": ext_id,
        "quality_hold": {
            "hold_id": hold_id,
            "external_id": ext_id,
            "machine_id": norm_machine,
            "batch_ref": body.batch_ref.strip(),
            "reason": body.reason.strip(),
            "status": "HOLD_ACTIVE",
            "reported_by": body.reported_by,
            "created_at": created_at,
        },
    }
