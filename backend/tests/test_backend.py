"""Comprehensive tests covering TS-RAG-01..05, TS-ACT-01..15, FastAPI handlers, and Gemini Live tools."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.enterprise_db import EnterpriseDB
from app.gemini_live import GeminiLiveBridge
from app.knowledge_base import CrossLingualKnowledgeBase
from app.main import (
    SearchRequest,
    ToolInvokeRequest,
    app,
    execute_tool,
    get_state,
    health,
    rag_search,
    reset_demo_state,
)
from app.tools import ToolRouter, build_gemini_tools


@pytest.fixture()
def temp_env(tmp_path: Path):
    db_file = tmp_path / "test_floorops.db"
    db = EnterpriseDB(db_path=db_file)
    kb = CrossLingualKnowledgeBase(db)
    router = ToolRouter(db, kb, enforce_confirmation=False)
    return db, kb, router


def test_cross_lingual_rag_hinglish_tanglish_marathi_and_safety(temp_env) -> None:
    _, kb, _ = temp_env

    # TS-RAG-01: Hinglish CNC Overheat
    res_hi = kb.search(
        query="Line 3 CNC spindle garam ho raha hai ALM-402 coolant flow drop",
        machine_id="CNC-L3-02",
        alarm_code="ALM-402",
    )
    assert res_hi["count"] >= 3
    doc_ids_hi = {r["doc_id"] for r in res_hi["results"]}
    assert {"SOP-CNC-402", "TKT-884"} <= doc_ids_hi
    assert "garam" in res_hi["understanding"]["vernacular_mappings"]

    # TS-RAG-02: Tanglish Press Acoustic Chatter
    res_ta = kb.search(query="Line 2 press HYD-118 pressure kam chatter satham kekkudhu PRV-220")
    assert res_ta["count"] >= 3
    assert "satham" in res_ta["understanding"]["vernacular_mappings"]
    assert "kekkudhu" in res_ta["understanding"]["vernacular_mappings"]

    # TS-RAG-03: Marathi Packaging Film Drift
    res_mr = kb.search(query="Line 1 packaging film slip hotoy khinchav dhile belt ani encoder")
    assert res_mr["count"] >= 2
    doc_ids_mr = {r["doc_id"] for r in res_mr["results"]}
    assert "SOP-PKG-309" in doc_ids_mr
    assert "hotoy" in res_mr["understanding"]["vernacular_mappings"]
    assert "dhile" in res_mr["understanding"]["vernacular_mappings"]

    # TS-RAG-05: LOTO Safety Recall
    res_loto = kb.search(query="LOTO isolation suraksha before replacing PV-14 valve")
    assert any(r["doc_id"] == "SOP-LOTO-001" for r in res_loto["results"][:2])


def test_work_order_lifecycle_loto_inventory_and_purchase_req(temp_env) -> None:
    db, _, router = temp_env

    # TS-ACT-01: Create WO with LOTO verified
    wo_out = router.execute(
        "create_work_order",
        {
            "machine_id": "CNC-L3-02",
            "title": "Replace sticking PV-14 coolant proportional valve (ALM-402)",
            "priority": "HIGH",
            "assigned_to": "Ramesh",
            "cited_sources": ["SOP-CNC-402", "TKT-884"],
            "loto_verified": True,
        },
    )
    assert wo_out["result"]["success"] is True
    wo = wo_out["result"]["work_order"]
    assert wo["assigned_to"] == "Ramesh Verma"
    assert wo["loto_verified"] is True

    # TS-ACT-04: Reserve PV-14 (3 -> 2, triggers low stock)
    res_out = router.execute(
        "reserve_spare_part",
        {"part_id": "PV-14", "quantity": 1, "work_order_id": wo["work_order_id"], "requested_by": "Ramesh Verma"},
    )
    assert res_out["result"]["success"] is True
    assert res_out["result"]["reservation"]["remaining_qty"] == 2
    assert res_out["result"]["reservation"]["low_stock_alert"] is True

    # TS-ACT-05: Reject over-allocation + submit purchase requisition
    over = router.execute("reserve_spare_part", {"part_id": "PV-14", "quantity": 4})
    assert over["result"]["success"] is False
    assert "Insufficient stock" in over["result"]["error"]

    pr = router.execute(
        "create_purchase_requisition",
        {"part_id": "PV-14", "quantity": 3, "reason": "Reorder threshold reached", "requested_by": "Ramesh Verma"},
    )
    assert pr["result"]["success"] is True
    assert pr["result"]["requisition"]["req_id"].startswith("PR-2026-")

    # TS-ACT-10: Complete Work Order -> restores machine CNC-L3-02 to RUNNING
    done = router.execute(
        "complete_work_order",
        {
            "work_order_id": wo["work_order_id"],
            "resolution_notes": "Swapped PV-14 & flushed chiller, flow steady at 16.2 L/min",
            "downtime_minutes": 18,
        },
    )
    assert done["result"]["success"] is True
    assert done["result"]["machine_restored_to_running"] is True
    m_status = db.get_machine_status("CNC-L3-02")
    assert m_status["machine"]["status"] == "RUNNING"
    assert m_status["machine"]["active_alarm"] is None


def test_technician_shift_guard_triage_escalation_and_qa_hold(temp_env) -> None:
    db, _, router = temp_env

    # TS-ACT-06: Shift-aware technician availability
    avail = router.execute("check_technician_availability", {"name_or_line": "Suresh"})
    assert avail["result"]["off_shift_warning"] is True
    assert any(t["name"] == "Ramesh Verma" for t in avail["result"]["recommended_on_shift"])

    wo_warn = router.execute(
        "create_work_order",
        {"machine_id": "CNC-L3-02", "title": "Check chiller valve", "priority": "HIGH", "assigned_to": "Suresh Yadav"},
    )
    assert "warning" in wo_warn["result"]

    # TS-ACT-13: Priority triage ranks ALARM/MAINTENANCE_QUEUED/DEGRADED above RUNNING
    triage = router.execute("triage_plant_priorities", {})
    ranked_ids = [m["machine_id"] for m in triage["result"]["ranked_machines"]]
    assert ranked_ids[-1] == "PKG-L1-04"
    assert len(triage["result"]["on_shift_technicians"]) == 3

    # TS-ACT-11: Supervisor escalation
    esc = router.execute(
        "escalate_to_supervisor",
        {"machine_id": "CNC-L3-02", "reason": "3rd ALM-402 trip in Shift B", "severity": "CRITICAL"},
    )
    assert esc["result"]["success"] is True
    assert esc["result"]["escalation"]["downtime_burn_rate_inr_min"] == 2800

    # TS-ACT-15: Quality hold
    qh = router.execute(
        "log_quality_hold",
        {"machine_id": "CNC-L3-02", "batch_ref": "6 aluminium housings", "reason": "Cut during thermal excursion"},
    )
    assert qh["result"]["success"] is True
    assert qh["result"]["quality_hold"]["status"] == "HOLD_ACTIVE"

    # TS-ACT-14: Store-B bin navigation + fuzzy phonetic part-ID matching
    bins = router.execute("check_spare_inventory", {"part_query": "FLT-CH09", "warehouse_hint": "Store-B"})
    assert bins["result"]["parts"][0]["bin_location"] == "Rack R1-A4"

    fuzzy_belt = router.execute("reserve_spare_part", {"part_id": "BLTH t d 5m", "quantity": 1, "requested_by": "Priya"})
    assert fuzzy_belt["result"]["success"] is True
    assert fuzzy_belt["result"]["reservation"]["part_id"] == "BLT-HTD5M"

    fuzzy_pv = router.execute("check_spare_inventory", {"part_query": "pv 14"})
    assert fuzzy_pv["result"]["parts"][0]["part_id"] == "PV-14"

    state = db.get_full_state()
    assert len(state["supervisor_escalations"]) == 1
    assert len(state["quality_holds"]) == 1


def test_bonus_capture_shift_insight_and_enriched_handover(temp_env) -> None:
    _, kb, router = temp_env
    cap = router.execute(
        "capture_shift_insight",
        {
            "machine_id": "CNC-L3-02",
            "title": "Bypass flush stabilizes flow for 4 hours",
            "observation": "Running BV-03 bypass flush for 30 seconds cleared aluminum swarf micro-airlock.",
            "language_origin": "Hinglish",
            "captured_by": "Ramesh Verma",
        },
    )
    assert cap["result"]["success"] is True
    insight_id = cap["result"]["insight"]["insight_id"]

    # TS-RAG-04: Immediate searchability
    search_res = kb.search(query="BV-03 bypass flush aluminum swarf airlock", machine_id="CNC-L3-02")
    assert any(r["doc_id"] == insight_id for r in search_res["results"])

    router.execute("log_quality_hold", {"machine_id": "PKG-L1-04", "batch_ref": "Lot-42", "reason": "Tension drift"})
    handover = router.execute(
        "generate_shareable_handover",
        {"shift_name": "Shift B -> Shift C", "recipient": "Shift C Lead"},
    )
    assert handover["result"]["success"] is True
    md = handover["result"]["brief"]["markdown_body"]
    assert insight_id in md
    assert "Lot-42" in md


def test_fastapi_handlers_and_gemini_live_config() -> None:
    h = health()
    assert h["status"] == "ok"

    reset = reset_demo_state()
    assert reset["status"] == "reset"
    assert len(reset["state"]["machines"]) == 3

    state = get_state()
    assert len(state["spare_parts"]) == 7

    rag = rag_search(SearchRequest(query="HYD-118 press chatter satham PRV-220"))
    assert rag["count"] >= 2

    tool_res = execute_tool(ToolInvokeRequest(tool_name="triage_plant_priorities", args={}))
    assert len(tool_res["result"]["ranked_machines"]) == 3

    routes = {getattr(r, "path", "") for r in app.routes}
    assert {
        "/api/health",
        "/api/state",
        "/api/reset",
        "/api/rag/search",
        "/api/tools/execute",
        "/api/actions/pending",
        "/api/actions/{pending_id}/confirm",
        "/api/actions/{pending_id}/cancel",
        "/ws/voice",
    } <= routes

    tools = build_gemini_tools()
    decl_names = {d.name for d in tools[0].function_declarations}
    assert {
        "search_enterprise_knowledge",
        "get_machine_status_and_history",
        "check_spare_inventory",
        "check_technician_availability",
        "triage_plant_priorities",
        "create_work_order",
        "complete_work_order",
        "reserve_spare_part",
        "create_purchase_requisition",
        "log_fault_event",
        "escalate_to_supervisor",
        "log_quality_hold",
        "capture_shift_insight",
        "generate_shareable_handover",
        "confirm_pending_action",
        "cancel_pending_action",
    } == decl_names

    bridge = GeminiLiveBridge(EnterpriseDB(), ToolRouter(EnterpriseDB(), CrossLingualKnowledgeBase(EnterpriseDB())))
    cfg_noisy = bridge._build_config(noisy_mode=True, tech_name="Ramesh Verma")
    assert cfg_noisy.realtime_input_config is not None
    assert isinstance(cfg_noisy.system_instruction, str)
    assert "Ramesh Verma" in cfg_noisy.system_instruction
    assert "CNC-L3-02" in cfg_noisy.system_instruction
    assert "Line 3" in cfg_noisy.system_instruction
