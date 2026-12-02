"""Automated tests for Confirm -> Execute -> Verify state machine (TS-CEV-01, TS-CEV-02)."""

from __future__ import annotations

from pathlib import Path

import pytest

import external_cmms_server as ext_srv
from app.connector import LiveRestConnector, LocalSqliteConnector
from app.enterprise_db import EnterpriseDB
from app.knowledge_base import CrossLingualKnowledgeBase
from app.main import ToolInvokeRequest, cancel_action, confirm_action, execute_tool, list_pending_actions, reset_demo_state
from app.pending_actions import PendingActionManager
from app.tools import ToolRouter
from tests.test_live_connector import _build_inprocess_transport


def test_ts_cev_01_live_rest_confirm_execute_verify_loop(tmp_path: Path) -> None:
    ext_srv.store = ext_srv.ExternalCmmsStore(db_path=tmp_path / "ext.db")
    local_db = EnterpriseDB(db_path=tmp_path / "local.db")
    kb = CrossLingualKnowledgeBase(local_db)
    connector = LiveRestConnector(
        local_db=local_db,
        base_url="http://127.0.0.1:8100",
        transport=_build_inprocess_transport(),
    )
    pm = PendingActionManager(connector, ttl_sec=120.0)
    router = ToolRouter(connector, kb, pending_manager=pm, enforce_confirmation=True)

    initial_wo_count = len(connector.get_full_state()["work_orders"])
    initial_pv14 = connector.get_inventory_item("PV-14")["qty_available"]

    # Phase 1 — CONFIRM: Stage Work Order (zero external CMMS write yet)
    staged_wo = router.execute(
        "create_work_order",
        {
            "machine_id": "CNC-L3-02",
            "title": "Replace sticking PV-14 valve",
            "priority": "HIGH",
            "assigned_to": "Ramesh",
            "loto_verified": True,
        },
    )
    assert staged_wo["staged"] is True
    assert staged_wo["result"]["status"] == "AWAITING_CONFIRMATION"
    assert staged_wo["ui_events"][0]["type"] == "pending_action"
    pending_wo_id = staged_wo["result"]["pending_id"]
    assert len(connector.get_full_state()["work_orders"]) == initial_wo_count

    # Phase 2 & 3 — EXECUTE + VERIFY: Confirm staged Work Order
    confirmed_wo = router.execute("confirm_pending_action", {"pending_id": pending_wo_id})
    assert confirmed_wo["is_mutating"] is True
    assert confirmed_wo["result"]["success"] is True
    receipt = confirmed_wo["result"]["verification_receipt"]
    assert receipt["verified"] is True
    assert receipt["connector_mode"] == "live_rest"
    assert receipt["http_status"] == 200
    assert receipt["external_id"].startswith("EXT-WO-2026-")
    assert receipt["parity_checks"]["status"] == "OPEN"
    assert receipt["parity_checks"]["loto_verified"] is True
    assert confirmed_wo["result"]["pending_action"]["status"] == "VERIFIED"

    # UI events include pending_action_resolved and action_executed with verification_receipt
    ev_types = [e["type"] for e in confirmed_wo["ui_events"]]
    assert "pending_action_resolved" in ev_types
    assert "action_executed" in ev_types
    exec_ev = next(e for e in confirmed_wo["ui_events"] if e["type"] == "action_executed")
    assert exec_ev["verification_receipt"]["verified"] is True

    # Stage + Confirm Spare Part Reservation & Verify decremented stock via GET
    staged_res = router.execute("reserve_spare_part", {"part_id": "PV-14", "quantity": 1, "requested_by": "Ramesh"})
    assert connector.get_inventory_item("PV-14")["qty_available"] == initial_pv14
    conf_res = router.execute("confirm_pending_action", {"pending_id": staged_res["result"]["pending_id"]})
    assert conf_res["result"]["success"] is True
    assert conf_res["result"]["verification_receipt"]["verified"] is True
    assert conf_res["result"]["verification_receipt"]["parity_checks"]["verified_qty_available"] == initial_pv14 - 1


def test_ts_cev_02_cancel_and_ttl_expiry_preserve_db_state(tmp_path: Path) -> None:
    db = EnterpriseDB(db_path=tmp_path / "local.db")
    kb = CrossLingualKnowledgeBase(db)
    connector = LocalSqliteConnector(db)

    now = [1000.0]
    pm = PendingActionManager(connector, ttl_sec=120.0, clock=lambda: now[0])
    router = ToolRouter(connector, kb, pending_manager=pm, enforce_confirmation=True)

    initial_wos = len(connector.get_full_state()["work_orders"])

    # 1. Explicit cancel leaves zero DB changes and rejects subsequent confirm
    staged = router.execute(
        "create_work_order",
        {"machine_id": "CNC-L3-02", "title": "Wrong machine WO", "priority": "HIGH", "assigned_to": "Ramesh"},
    )
    pid = staged["result"]["pending_id"]
    cancelled = router.execute("cancel_pending_action", {"pending_id": pid, "reason": "Wrong machine"})
    assert cancelled["result"]["success"] is True
    assert cancelled["result"]["pending_action"]["status"] == "CANCELLED"
    assert len(connector.get_full_state()["work_orders"]) == initial_wos

    stale_confirm = router.execute("confirm_pending_action", {"pending_id": pid})
    assert stale_confirm["result"]["success"] is False
    assert "CANCELLED" in stale_confirm["result"]["error"]

    # 2. TTL expiry leaves zero DB changes and rejects confirm after 120s
    staged_exp = router.execute("reserve_spare_part", {"part_id": "PV-14", "quantity": 1})
    exp_id = staged_exp["result"]["pending_id"]
    assert len(pm.list_pending()) == 1

    now[0] += 125.0  # Advance past 120s TTL
    assert len(pm.list_pending()) == 0
    expired_confirm = router.execute("confirm_pending_action", {"pending_id": exp_id})
    assert expired_confirm["result"]["success"] is False
    assert "EXPIRED" in expired_confirm["result"]["error"]
    assert connector.get_inventory_item("PV-14")["qty_available"] == 3


def test_rest_pending_confirm_and_cancel_handlers() -> None:
    reset_demo_state()
    staged = execute_tool(
        ToolInvokeRequest(
            tool_name="log_quality_hold",
            args={"machine_id": "CNC-L3-02", "batch_ref": "Lot-99", "reason": "Thermal excursion"},
        )
    )
    pid = staged["result"]["pending_id"]
    assert any(p["pending_id"] == pid for p in list_pending_actions()["pending_actions"])

    confirmed = confirm_action(pid)
    assert confirmed["result"]["success"] is True
    assert confirmed["result"]["verification_receipt"]["verified"] is True
    assert not any(p["pending_id"] == pid for p in list_pending_actions()["pending_actions"])

    staged2 = execute_tool(
        ToolInvokeRequest(
            tool_name="escalate_to_supervisor",
            args={"machine_id": "HYD-L2-01", "reason": "Test cancel"},
        )
    )
    cancelled = cancel_action(staged2["result"]["pending_id"])
    assert cancelled["result"]["success"] is True
    reset_demo_state()
