"""SQLite-backed mocked enterprise CMMS, ERP spare inventory, fault log, and shift KB."""

from __future__ import annotations

import difflib
import json
import re
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

IST = timezone(timedelta(hours=5, minutes=30))
DATA_DIR = Path(__file__).resolve().parent / "data"
SEED_PATH = DATA_DIR / "seed_enterprise.json"
DEFAULT_DB_PATH = DATA_DIR / "floorops.db"


def _now_iso() -> str:
    return datetime.now(IST).isoformat(timespec="seconds")


def resolve_part_id(raw_part_id: str, known_part_ids: list[str]) -> str:
    """Resolve phonetic / spaced / hyphen-dropped spoken part IDs (e.g. 'PV 14', 'BLTH t d 5m' -> 'BLT-HTD5M')."""
    cleaned = raw_part_id.strip().upper()
    if not cleaned or not known_part_ids:
        return cleaned
    for pid in known_part_ids:
        if pid.upper() == cleaned:
            return pid
    compact = re.sub(r"[^A-Z0-9]", "", cleaned)
    compact_map = {re.sub(r"[^A-Z0-9]", "", pid.upper()): pid for pid in known_part_ids}
    if compact in compact_map:
        return compact_map[compact]
    matches = difflib.get_close_matches(compact, list(compact_map.keys()), n=1, cutoff=0.72)
    if matches:
        return compact_map[matches[0]]
    return cleaned


class EnterpriseDB:
    """Thread-safe SQLite store simulating CMMS, ERP inventory, and shift knowledge base."""

    def __init__(self, db_path: Path | str = DEFAULT_DB_PATH, seed_path: Path | str = SEED_PATH) -> None:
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
                    compatible_machines_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS part_reservations (
                    reservation_id TEXT PRIMARY KEY,
                    part_id TEXT NOT NULL,
                    quantity INTEGER NOT NULL,
                    work_order_id TEXT,
                    requested_by TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS work_orders (
                    work_order_id TEXT PRIMARY KEY,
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
                    machine_id TEXT NOT NULL,
                    alarm_code TEXT,
                    symptom TEXT NOT NULL,
                    reported_by TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS shift_insights (
                    insight_id TEXT PRIMARY KEY,
                    machine_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    observation TEXT NOT NULL,
                    language_origin TEXT NOT NULL,
                    captured_by TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS shift_briefs (
                    brief_id TEXT PRIMARY KEY,
                    shift_name TEXT NOT NULL,
                    recipient TEXT NOT NULL,
                    markdown_body TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS purchase_requisitions (
                    req_id TEXT PRIMARY KEY,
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
                    machine_id TEXT NOT NULL,
                    batch_ref TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    status TEXT NOT NULL,
                    reported_by TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
            # Safe schema migration for pre-existing floorops.db files
            existing_cols = {
                r["name"] for r in conn.execute("PRAGMA table_info(work_orders)").fetchall()
            }
            for col_name, col_def in (
                ("loto_verified", "INTEGER NOT NULL DEFAULT 0"),
                ("resolution_notes", "TEXT"),
                ("downtime_minutes", "INTEGER"),
                ("completed_at", "TEXT"),
            ):
                if col_name not in existing_cols:
                    conn.execute(f"ALTER TABLE work_orders ADD COLUMN {col_name} {col_def}")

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
                "shift_insights",
                "shift_briefs",
                "purchase_requisitions",
                "supervisor_escalations",
                "quality_holds",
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
                     reorder_level, unit_cost_inr, lead_time_days, compatible_machines_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                    (work_order_id, machine_id, title, priority, status, assigned_to, cited_sources_json, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        wo["work_order_id"],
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
                    INSERT INTO fault_logs
                    (fault_id, machine_id, alarm_code, symptom, reported_by, severity, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        fl["fault_id"],
                        fl["machine_id"],
                        fl.get("alarm_code"),
                        fl["symptom"],
                        fl["reported_by"],
                        fl["severity"],
                        fl["created_at"],
                    ),
                )

            for ins in seed.get("shift_insights", []):
                conn.execute(
                    """
                    INSERT INTO shift_insights
                    (insight_id, machine_id, title, observation, language_origin, captured_by, status, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        ins["insight_id"],
                        ins["machine_id"],
                        ins["title"],
                        ins["observation"],
                        ins["language_origin"],
                        ins["captured_by"],
                        ins["status"],
                        ins["created_at"],
                    ),
                )
        return self.get_full_state()

    def get_full_state(self) -> dict[str, Any]:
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

            reservations = [
                dict(r) for r in conn.execute("SELECT * FROM part_reservations ORDER BY created_at DESC")
            ]

            work_orders = []
            for r in conn.execute("SELECT * FROM work_orders ORDER BY created_at DESC"):
                d = dict(r)
                d["cited_sources"] = json.loads(d.pop("cited_sources_json"))
                d["loto_verified"] = bool(d.get("loto_verified", 0))
                work_orders.append(d)

            fault_logs = [dict(r) for r in conn.execute("SELECT * FROM fault_logs ORDER BY created_at DESC")]
            shift_insights = [
                dict(r) for r in conn.execute("SELECT * FROM shift_insights ORDER BY created_at DESC")
            ]
            shift_briefs = [dict(r) for r in conn.execute("SELECT * FROM shift_briefs ORDER BY created_at DESC")]
            purchase_requisitions = [
                dict(r) for r in conn.execute("SELECT * FROM purchase_requisitions ORDER BY created_at DESC")
            ]
            supervisor_escalations = [
                dict(r) for r in conn.execute("SELECT * FROM supervisor_escalations ORDER BY created_at DESC")
            ]
            quality_holds = [
                dict(r) for r in conn.execute("SELECT * FROM quality_holds ORDER BY created_at DESC")
            ]

        return {
            "plant_meta": seed.get("plant_meta", {}),
            "machines": machines,
            "technicians": technicians,
            "spare_parts": spare_parts,
            "part_reservations": reservations,
            "low_stock_alerts": low_stock_alerts,
            "work_orders": work_orders,
            "fault_logs": fault_logs,
            "shift_insights": shift_insights,
            "shift_briefs": shift_briefs,
            "purchase_requisitions": purchase_requisitions,
            "supervisor_escalations": supervisor_escalations,
            "quality_holds": quality_holds,
        }

    def get_machine_status(self, machine_id: str) -> dict[str, Any]:
        needle = machine_id.strip().upper()
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM machines WHERE UPPER(machine_id) = ? OR UPPER(line) LIKE ?",
                (needle, f"%{needle}%"),
            ).fetchone()
            if not row:
                all_machines = [dict(r) for r in conn.execute("SELECT machine_id, name, status FROM machines")]
                return {"found": False, "error": f"Machine '{machine_id}' not found", "available": all_machines}
            machine = dict(row)
            wos = []
            for r in conn.execute(
                "SELECT * FROM work_orders WHERE machine_id = ? ORDER BY created_at DESC LIMIT 5",
                (machine["machine_id"],),
            ):
                d = dict(r)
                d["cited_sources"] = json.loads(d.pop("cited_sources_json"))
                wos.append(d)
            faults = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM fault_logs WHERE machine_id = ? ORDER BY created_at DESC LIMIT 5",
                    (machine["machine_id"],),
                )
            ]
        return {"found": True, "machine": machine, "recent_work_orders": wos, "recent_faults": faults}

    def check_spare_inventory(self, part_query: str, warehouse_hint: str | None = None) -> dict[str, Any]:
        tokens = [t.lower() for t in part_query.replace("-", " ").split() if t.strip()]
        raw_upper = part_query.strip().upper()
        with self._lock, self._connect() as conn:
            rows = [dict(r) for r in conn.execute("SELECT * FROM spare_parts")]

        known_ids = [r["part_id"] for r in rows]
        fuzzy_pid = resolve_part_id(part_query, known_ids)

        matches: list[tuple[int, dict[str, Any]]] = []
        for r in rows:
            part = dict(r)
            part["compatible_machines"] = json.loads(part.pop("compatible_machines_json"))
            part["low_stock"] = part["qty_available"] <= part["reorder_level"]
            haystack = " ".join(
                [
                    part["part_id"],
                    part["name"],
                    part["category"],
                    part["warehouse"],
                    " ".join(part["compatible_machines"]),
                ]
            ).lower()
            score = 0
            if part["part_id"].upper() == fuzzy_pid.upper():
                score += 15
            if raw_upper and raw_upper in part["part_id"].upper():
                score += 10
            for tok in tokens:
                if tok in haystack:
                    score += 2
            if warehouse_hint and warehouse_hint.lower() in part["warehouse"].lower():
                score += 1
            if score > 0:
                matches.append((score, part))

        matches.sort(key=lambda item: (-item[0], item[1]["part_id"]))
        parts = [m[1] for m in matches[:5]]
        return {"query": part_query, "count": len(parts), "parts": parts}

    def resolve_technician_name(self, name_hint: str) -> str:
        hint = name_hint.strip().lower()
        with self._lock, self._connect() as conn:
            rows = [dict(r) for r in conn.execute("SELECT name FROM technicians")]
        for r in rows:
            if hint in r["name"].lower():
                return r["name"]
        return name_hint.strip() or "Unassigned"

    def check_technician_availability(self, name_or_line: str | None = None) -> dict[str, Any]:
        with self._lock, self._connect() as conn:
            rows = [dict(r) for r in conn.execute("SELECT * FROM technicians ORDER BY tech_id")]
        techs: list[dict[str, Any]] = []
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
            if needle in t["name"].lower()
            or needle in t["assigned_line"].lower()
            or needle in t["role"].lower()
        ]
        off_shift_hits = [t for t in matched if not t["is_on_shift"]]
        return {
            "query": name_or_line,
            "matched": matched,
            "off_shift_warning": bool(off_shift_hits),
            "recommended_on_shift": on_shift,
        }

    def create_work_order(
        self,
        machine_id: str,
        title: str,
        priority: str = "HIGH",
        assigned_to: str = "Ramesh Verma",
        cited_sources: list[str] | None = None,
        loto_verified: bool = False,
    ) -> dict[str, Any]:
        norm_machine = machine_id.strip().upper()
        norm_priority = priority.strip().upper()
        if norm_priority not in {"LOW", "MEDIUM", "HIGH", "CRITICAL"}:
            norm_priority = "HIGH"
        assignee = self.resolve_technician_name(assigned_to)
        sources = cited_sources or []

        with self._lock, self._connect() as conn:
            m_row = conn.execute("SELECT * FROM machines WHERE UPPER(machine_id) = ?", (norm_machine,)).fetchone()
            if not m_row:
                return {"success": False, "error": f"Unknown machine_id '{machine_id}'"}
            tech_row = conn.execute(
                "SELECT shift, status FROM technicians WHERE name = ?", (assignee,)
            ).fetchone()
            off_shift_warning = None
            if tech_row and tech_row["status"] == "OFF_SHIFT":
                off_shift_warning = (
                    f"{assignee} is currently OFF_SHIFT ({tech_row['shift']}). "
                    "Consider reassigning to an on-shift Shift B technician."
                )

            count_row = conn.execute("SELECT COUNT(*) AS cnt FROM work_orders").fetchone()
            next_num = 1039 + int(count_row["cnt"])
            wo_id = f"WO-2026-{next_num}"
            created_at = _now_iso()

            conn.execute(
                """
                INSERT INTO work_orders
                (work_order_id, machine_id, title, priority, status, assigned_to, cited_sources_json, loto_verified, created_at)
                VALUES (?, ?, ?, ?, 'OPEN', ?, ?, ?, ?)
                """,
                (
                    wo_id,
                    norm_machine,
                    title.strip(),
                    norm_priority,
                    assignee,
                    json.dumps(sources),
                    1 if loto_verified else 0,
                    created_at,
                ),
            )
            conn.execute(
                "UPDATE machines SET status = 'MAINTENANCE_QUEUED' WHERE machine_id = ?",
                (norm_machine,),
            )

        record = {
            "work_order_id": wo_id,
            "machine_id": norm_machine,
            "title": title.strip(),
            "priority": norm_priority,
            "status": "OPEN",
            "assigned_to": assignee,
            "cited_sources": sources,
            "loto_verified": bool(loto_verified),
            "resolution_notes": None,
            "downtime_minutes": None,
            "completed_at": None,
            "created_at": created_at,
        }
        out: dict[str, Any] = {"success": True, "work_order": record}
        if off_shift_warning:
            out["warning"] = off_shift_warning
        return out

    def complete_work_order(
        self,
        work_order_id: str,
        resolution_notes: str,
        downtime_minutes: int = 15,
    ) -> dict[str, Any]:
        norm_wo = work_order_id.strip().upper()
        completed_at = _now_iso()
        dt_mins = max(0, int(downtime_minutes))
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM work_orders WHERE UPPER(work_order_id) = ?", (norm_wo,)
            ).fetchone()
            if not row:
                return {"success": False, "error": f"Work order '{work_order_id}' not found"}
            machine_id = row["machine_id"]
            conn.execute(
                """
                UPDATE work_orders
                SET status = 'COMPLETED', resolution_notes = ?, downtime_minutes = ?, completed_at = ?
                WHERE work_order_id = ?
                """,
                (resolution_notes.strip(), dt_mins, completed_at, row["work_order_id"]),
            )
            open_other = conn.execute(
                "SELECT COUNT(*) AS cnt FROM work_orders WHERE machine_id = ? AND status != 'COMPLETED'",
                (machine_id,),
            ).fetchone()
            machine_restored = int(open_other["cnt"]) == 0
            if machine_restored:
                conn.execute(
                    """
                    UPDATE machines
                    SET status = 'RUNNING', active_alarm = NULL, alarm_summary = ?
                    WHERE machine_id = ?
                    """,
                    (f"Recovered ({row['work_order_id']}: {resolution_notes.strip()})", machine_id),
                )

        return {
            "success": True,
            "work_order_id": row["work_order_id"],
            "machine_id": machine_id,
            "status": "COMPLETED",
            "downtime_minutes": dt_mins,
            "resolution_notes": resolution_notes.strip(),
            "machine_restored_to_running": machine_restored,
            "completed_at": completed_at,
        }

    def reserve_spare_part(
        self,
        part_id: str,
        quantity: int = 1,
        work_order_id: str | None = None,
        requested_by: str = "Floor Technician",
    ) -> dict[str, Any]:
        qty = max(1, int(quantity))
        with self._lock, self._connect() as conn:
            known_ids = [r["part_id"] for r in conn.execute("SELECT part_id FROM spare_parts").fetchall()]
            norm_part = resolve_part_id(part_id, known_ids)
            row = conn.execute("SELECT * FROM spare_parts WHERE UPPER(part_id) = ?", (norm_part.upper(),)).fetchone()
            if not row:
                return {"success": False, "error": f"Spare part '{part_id}' not found"}
            available = int(row["qty_available"])
            if available < qty:
                return {
                    "success": False,
                    "error": f"Insufficient stock for {norm_part}: requested {qty}, available {available}",
                }
            new_qty = available - qty
            conn.execute("UPDATE spare_parts SET qty_available = ? WHERE part_id = ?", (new_qty, row["part_id"]))
            res_count = conn.execute("SELECT COUNT(*) AS cnt FROM part_reservations").fetchone()
            res_id = f"RES-2026-{201 + int(res_count['cnt'])}"
            created_at = _now_iso()
            conn.execute(
                """
                INSERT INTO part_reservations
                (reservation_id, part_id, quantity, work_order_id, requested_by, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (res_id, row["part_id"], qty, work_order_id, requested_by, created_at),
            )
            low_stock_triggered = new_qty <= int(row["reorder_level"])

        return {
            "success": True,
            "reservation": {
                "reservation_id": res_id,
                "part_id": row["part_id"],
                "part_name": row["name"],
                "warehouse": row["warehouse"],
                "bin_location": row["bin_location"],
                "quantity_reserved": qty,
                "remaining_qty": new_qty,
                "reorder_level": int(row["reorder_level"]),
                "low_stock_alert": low_stock_triggered,
                "work_order_id": work_order_id,
                "requested_by": requested_by,
                "created_at": created_at,
            },
        }

    def log_fault_event(
        self,
        machine_id: str,
        symptom: str,
        alarm_code: str | None = None,
        severity: str = "HIGH",
        reported_by: str = "Floor Technician",
    ) -> dict[str, Any]:
        norm_machine = machine_id.strip().upper()
        norm_sev = severity.strip().upper()
        if norm_sev not in {"LOW", "MEDIUM", "HIGH", "CRITICAL"}:
            norm_sev = "HIGH"
        with self._lock, self._connect() as conn:
            m_row = conn.execute("SELECT * FROM machines WHERE UPPER(machine_id) = ?", (norm_machine,)).fetchone()
            if not m_row:
                return {"success": False, "error": f"Unknown machine_id '{machine_id}'"}
            cnt = int(conn.execute("SELECT COUNT(*) AS cnt FROM fault_logs").fetchone()["cnt"])
            fault_id = f"FLT-2026-{501 + cnt}"
            created_at = _now_iso()
            conn.execute(
                """
                INSERT INTO fault_logs (fault_id, machine_id, alarm_code, symptom, reported_by, severity, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (fault_id, norm_machine, alarm_code, symptom.strip(), reported_by, norm_sev, created_at),
            )
            if alarm_code:
                conn.execute(
                    "UPDATE machines SET active_alarm = ?, alarm_summary = ? WHERE machine_id = ?",
                    (alarm_code, symptom.strip(), norm_machine),
                )
        return {
            "success": True,
            "fault": {
                "fault_id": fault_id,
                "machine_id": norm_machine,
                "alarm_code": alarm_code,
                "symptom": symptom.strip(),
                "reported_by": reported_by,
                "severity": norm_sev,
                "created_at": created_at,
            },
        }

    def capture_shift_insight(
        self,
        machine_id: str,
        title: str,
        observation: str,
        language_origin: str = "Hinglish",
        captured_by: str = "Shift Technician",
    ) -> dict[str, Any]:
        norm_machine = machine_id.strip().upper()
        with self._lock, self._connect() as conn:
            cnt = int(conn.execute("SELECT COUNT(*) AS cnt FROM shift_insights").fetchone()["cnt"])
            insight_id = f"KB-SHIFT-{cnt + 1:02d}"
            created_at = _now_iso()
            conn.execute(
                """
                INSERT INTO shift_insights
                (insight_id, machine_id, title, observation, language_origin, captured_by, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, 'LIVE_INDEXED', ?)
                """,
                (
                    insight_id,
                    norm_machine,
                    title.strip(),
                    observation.strip(),
                    language_origin,
                    captured_by,
                    created_at,
                ),
            )
        return {
            "success": True,
            "insight": {
                "insight_id": insight_id,
                "machine_id": norm_machine,
                "title": title.strip(),
                "observation": observation.strip(),
                "language_origin": language_origin,
                "captured_by": captured_by,
                "status": "LIVE_INDEXED",
                "created_at": created_at,
            },
        }

    def create_purchase_requisition(
        self,
        part_id: str,
        quantity: int = 2,
        reason: str = "Stock hit reorder threshold",
        requested_by: str = "Floor Technician",
    ) -> dict[str, Any]:
        qty = max(1, int(quantity))
        with self._lock, self._connect() as conn:
            known_ids = [r["part_id"] for r in conn.execute("SELECT part_id FROM spare_parts").fetchall()]
            norm_part = resolve_part_id(part_id, known_ids)
            row = conn.execute("SELECT * FROM spare_parts WHERE UPPER(part_id) = ?", (norm_part.upper(),)).fetchone()
            if not row:
                return {"success": False, "error": f"Spare part '{part_id}' not found"}
            cnt = int(conn.execute("SELECT COUNT(*) AS cnt FROM purchase_requisitions").fetchone()["cnt"])
            req_id = f"PR-2026-{301 + cnt}"
            created_at = _now_iso()
            est_cost = qty * int(row["unit_cost_inr"])
            conn.execute(
                """
                INSERT INTO purchase_requisitions
                (req_id, part_id, part_name, quantity, lead_time_days, estimated_cost_inr, reason, status, requested_by, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'SUBMITTED', ?, ?)
                """,
                (
                    req_id,
                    row["part_id"],
                    row["name"],
                    qty,
                    int(row["lead_time_days"]),
                    est_cost,
                    reason.strip(),
                    requested_by,
                    created_at,
                ),
            )
        return {
            "success": True,
            "requisition": {
                "req_id": req_id,
                "part_id": row["part_id"],
                "part_name": row["name"],
                "quantity": qty,
                "lead_time_days": int(row["lead_time_days"]),
                "estimated_cost_inr": est_cost,
                "reason": reason.strip(),
                "status": "SUBMITTED",
                "requested_by": requested_by,
                "created_at": created_at,
            },
        }

    def escalate_to_supervisor(
        self,
        machine_id: str,
        reason: str,
        severity: str = "CRITICAL",
        requested_by: str = "Floor Technician",
    ) -> dict[str, Any]:
        norm_machine = machine_id.strip().upper()
        norm_sev = severity.strip().upper()
        if norm_sev not in {"HIGH", "CRITICAL"}:
            norm_sev = "CRITICAL"
        with self._lock, self._connect() as conn:
            m_row = conn.execute("SELECT * FROM machines WHERE UPPER(machine_id) = ?", (norm_machine,)).fetchone()
            if not m_row:
                return {"success": False, "error": f"Unknown machine_id '{machine_id}'"}
            fault_cnt = int(
                conn.execute("SELECT COUNT(*) AS cnt FROM fault_logs WHERE machine_id = ?", (norm_machine,)).fetchone()[
                    "cnt"
                ]
            )
            cnt = int(conn.execute("SELECT COUNT(*) AS cnt FROM supervisor_escalations").fetchone()["cnt"])
            esc_id = f"ESC-2026-{401 + cnt}"
            created_at = _now_iso()
            burn_rate = int(m_row["downtime_cost_per_min_inr"])
            conn.execute(
                """
                INSERT INTO supervisor_escalations
                (escalation_id, machine_id, severity, reason, downtime_burn_rate_inr_min, open_fault_count, requested_by, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'ESCALATED', ?)
                """,
                (esc_id, norm_machine, norm_sev, reason.strip(), burn_rate, fault_cnt, requested_by, created_at),
            )
            conn.execute("UPDATE machines SET status = 'ESCALATED' WHERE machine_id = ?", (norm_machine,))

        return {
            "success": True,
            "escalation": {
                "escalation_id": esc_id,
                "machine_id": norm_machine,
                "severity": norm_sev,
                "reason": reason.strip(),
                "downtime_burn_rate_inr_min": burn_rate,
                "open_fault_count": fault_cnt,
                "requested_by": requested_by,
                "status": "ESCALATED",
                "created_at": created_at,
            },
        }

    def log_quality_hold(
        self,
        machine_id: str,
        batch_ref: str,
        reason: str,
        reported_by: str = "Floor Operator",
    ) -> dict[str, Any]:
        norm_machine = machine_id.strip().upper()
        with self._lock, self._connect() as conn:
            m_row = conn.execute("SELECT * FROM machines WHERE UPPER(machine_id) = ?", (norm_machine,)).fetchone()
            if not m_row:
                return {"success": False, "error": f"Unknown machine_id '{machine_id}'"}
            cnt = int(conn.execute("SELECT COUNT(*) AS cnt FROM quality_holds").fetchone()["cnt"])
            hold_id = f"QH-2026-{601 + cnt}"
            created_at = _now_iso()
            conn.execute(
                """
                INSERT INTO quality_holds (hold_id, machine_id, batch_ref, reason, status, reported_by, created_at)
                VALUES (?, ?, ?, ?, 'HOLD_ACTIVE', ?, ?)
                """,
                (hold_id, norm_machine, batch_ref.strip(), reason.strip(), reported_by, created_at),
            )
        return {
            "success": True,
            "quality_hold": {
                "hold_id": hold_id,
                "machine_id": norm_machine,
                "batch_ref": batch_ref.strip(),
                "reason": reason.strip(),
                "status": "HOLD_ACTIVE",
                "reported_by": reported_by,
                "created_at": created_at,
            },
        }

    def triage_plant_priorities(self) -> dict[str, Any]:
        state = self.get_full_state()
        status_weight = {
            "ESCALATED": 400,
            "ALARM": 300,
            "MAINTENANCE_QUEUED": 220,
            "DEGRADED": 150,
            "RUNNING": 10,
        }
        on_shift_techs = [t for t in state["technicians"] if t["status"] != "OFF_SHIFT"]
        ranked: list[dict[str, Any]] = []
        for m in state["machines"]:
            open_wos = [w for w in state["work_orders"] if w["machine_id"] == m["machine_id"] and w["status"] != "COMPLETED"]
            score = status_weight.get(m["status"], 50) + (m["downtime_cost_per_min_inr"] / 50.0)
            if not open_wos and m["status"] in {"ALARM", "ESCALATED", "DEGRADED"}:
                score += 60  # Unassigned fault needs immediate dispatch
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
        return {"ranked_machines": ranked, "on_shift_technicians": on_shift_techs}

    def generate_shareable_handover(
        self,
        shift_name: str = "Shift B -> Shift C",
        recipient: str = "Incoming Shift Lead",
    ) -> dict[str, Any]:
        state = self.get_full_state()
        open_wos = [w for w in state["work_orders"] if w["status"] != "COMPLETED"]
        recent_faults = state["fault_logs"][:5]
        recent_res = state["part_reservations"][:5]
        insights = state["shift_insights"][:5]
        low_stock = state["low_stock_alerts"]
        escalations = state["supervisor_escalations"]
        qa_holds = state["quality_holds"]
        requisitions = state["purchase_requisitions"]

        lines = [
            f"# VPedia FloorOps — Shift Handover Brief ({shift_name})",
            f"**Prepared for:** {recipient} | **Generated:** {_now_iso()}",
            f"**Plant:** {state['plant_meta'].get('plant_name', 'VPedia Plant')}",
            "",
            "## 1. Active Work Orders & Escalations",
        ]
        if escalations:
            for esc in escalations:
                lines.append(
                    f"- **ESCALATION {esc['escalation_id']}** [{esc['severity']}] `{esc['machine_id']}` (₹{esc['downtime_burn_rate_inr_min']}/min) — {esc['reason']}"
                )
        if open_wos:
            for w in open_wos:
                loto_tag = "LOTO Verified" if w.get("loto_verified") else "LOTO Pending"
                lines.append(
                    f"- **{w['work_order_id']}** [{w['priority']}] `{w['machine_id']}` — {w['title']} (Assigned: {w['assigned_to']}, {loto_tag})"
                )
        else:
            lines.append("- No open work orders.")

        lines.extend(["", "## 2. Spare Parts, Requisitions & Quality Holds"])
        if recent_res:
            for r in recent_res:
                lines.append(
                    f"- Reserved **{r['quantity']}x {r['part_id']}** (WO: {r['work_order_id'] or 'N/A'})"
                )
        else:
            lines.append("- No part reservations logged in this shift.")
        for alert in low_stock:
            lines.append(
                f"- **REORDER ALERT:** `{alert['part_id']}` ({alert['name']}) at {alert['qty_available']} units (Threshold: {alert['reorder_level']})"
            )
        for pr in requisitions:
            lines.append(
                f"- **Purchase Req {pr['req_id']}:** {pr['quantity']}x `{pr['part_id']}` (Lead time: {pr['lead_time_days']}d, ₹{pr['estimated_cost_inr']})"
            )
        for qh in qa_holds:
            lines.append(
                f"- **QA HOLD {qh['hold_id']}** `{qh['machine_id']}` — Batch `{qh['batch_ref']}`: {qh['reason']}"
            )

        lines.extend(["", "## 3. Logged Faults & Captured Tribal Knowledge"])
        for f in recent_faults:
            lines.append(f"- `{f['fault_id']}` ({f['machine_id']} / {f['alarm_code'] or 'NO-CODE'}): {f['symptom']}")
        for ins in insights:
            lines.append(f"- **{ins['insight_id']}** [{ins['language_origin']}]: {ins['title']} — {ins['observation']}")

        md_body = "\n".join(lines)
        with self._lock, self._connect() as conn:
            cnt = int(conn.execute("SELECT COUNT(*) AS cnt FROM shift_briefs").fetchone()["cnt"])
            brief_id = f"BRIEF-2026-{cnt + 1:03d}"
            created_at = _now_iso()
            conn.execute(
                """
                INSERT INTO shift_briefs (brief_id, shift_name, recipient, markdown_body, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (brief_id, shift_name, recipient, md_body, created_at),
            )
        return {
            "success": True,
            "brief": {
                "brief_id": brief_id,
                "shift_name": shift_name,
                "recipient": recipient,
                "markdown_body": md_body,
                "created_at": created_at,
            },
        }
