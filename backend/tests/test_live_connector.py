"""Integration tests for LiveRestConnector & External CMMS/ERP REST Service (TS-LIVE-01, TS-LIVE-02)."""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import pytest
from fastapi import HTTPException, Response

import external_cmms_server as ext_srv
from app.connector import LiveRestConnector
from app.enterprise_db import EnterpriseDB
from app.knowledge_base import CrossLingualKnowledgeBase
from app.tools import ToolRouter


def _build_inprocess_transport() -> httpx.MockTransport:
    """Route httpx.Client HTTP requests directly to external_cmms_server handlers (no loopback sockets needed)."""

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        method = request.method.upper()
        body = json.loads(request.content.decode("utf-8")) if request.content else {}
        idem_key = request.headers.get("X-Idempotency-Key")
        resp = Response()

        try:
            if method == "GET" and path == "/health":
                return httpx.Response(200, json=ext_srv.health())
            if method == "GET" and path == "/api/v1/state":
                return httpx.Response(200, json=ext_srv.api_state())
            if method == "POST" and path == "/api/v1/reset":
                return httpx.Response(200, json=ext_srv.api_reset())
            if method == "GET" and path.startswith("/api/v1/machines/"):
                mid = path.split("/")[-1]
                return httpx.Response(200, json=ext_srv.get_machine(mid))
            if method == "GET" and path == "/api/v1/technicians":
                return httpx.Response(200, json=ext_srv.get_technicians(request.url.params.get("name_or_line")))
            if method == "GET" and path == "/api/v1/triage":
                return httpx.Response(200, json=ext_srv.get_triage())
            if method == "GET" and path == "/api/v1/inventory":
                return httpx.Response(
                    200,
                    json=ext_srv.search_inventory(
                        part_query=request.url.params.get("part_query", ""),
                        warehouse_hint=request.url.params.get("warehouse_hint"),
                    ),
                )
            if method == "GET" and path.startswith("/api/v1/inventory/"):
                pid = path.split("/")[-1]
                return httpx.Response(200, json=ext_srv.get_inventory_item(pid))
            if method == "GET" and path.startswith("/api/v1/work-orders/"):
                wo_id = path.split("/")[-1]
                return httpx.Response(200, json=ext_srv.get_work_order(wo_id))
            if method == "POST" and path == "/api/v1/work-orders":
                data = ext_srv.create_work_order(ext_srv.WorkOrderCreateIn(**body), resp, idem_key)
                status = resp.status_code or 201
                return httpx.Response(status, json=data)
            if method == "POST" and path.startswith("/api/v1/work-orders/") and path.endswith("/complete"):
                wo_id = path.split("/")[-2]
                return httpx.Response(200, json=ext_srv.complete_work_order(wo_id, ext_srv.WorkOrderCompleteIn(**body)))
            if method == "POST" and path == "/api/v1/inventory/reserve":
                data = ext_srv.reserve_spare(ext_srv.ReserveSpareIn(**body), resp, idem_key)
                status = resp.status_code or 200
                return httpx.Response(status, json=data)
            if method == "POST" and path == "/api/v1/purchase-requisitions":
                return httpx.Response(201, json=ext_srv.create_purchase_req(ext_srv.PurchaseReqIn(**body)))
            if method == "POST" and path == "/api/v1/faults":
                return httpx.Response(201, json=ext_srv.create_fault(ext_srv.FaultLogIn(**body)))
            if method == "POST" and path == "/api/v1/escalations":
                return httpx.Response(201, json=ext_srv.create_escalation(ext_srv.EscalationIn(**body)))
            if method == "POST" and path == "/api/v1/quality-holds":
                return httpx.Response(201, json=ext_srv.create_quality_hold(ext_srv.QualityHoldIn(**body)))
            return httpx.Response(404, json={"detail": f"Unmapped test route {method} {path}"})
        except HTTPException as exc:
            return httpx.Response(exc.status_code, json={"detail": exc.detail})

    return httpx.MockTransport(handler)


@pytest.fixture()
def live_env(tmp_path: Path):
    ext_db_file = tmp_path / "ext_cmms.db"
    local_db_file = tmp_path / "local.db"

    ext_srv.store = ext_srv.ExternalCmmsStore(db_path=ext_db_file)
    local_db = EnterpriseDB(db_path=local_db_file)
    kb = CrossLingualKnowledgeBase(local_db)
    connector = LiveRestConnector(
        local_db=local_db,
        base_url="http://127.0.0.1:8100",
        transport=_build_inprocess_transport(),
    )
    router = ToolRouter(connector, kb, enforce_confirmation=False)
    return connector, router


def test_ts_live_01_work_order_sync_idempotency_and_get_parity(live_env) -> None:
    connector, router = live_env
    idem_key = "idem-wo-test-001"

    first = connector.create_work_order(
        machine_id="CNC-L3-02",
        title="Replace sticking PV-14 valve",
        priority="HIGH",
        assigned_to="Ramesh",
        cited_sources=["SOP-CNC-402", "TKT-884"],
        loto_verified=True,
        idempotency_key=idem_key,
    )
    assert first["success"] is True
    assert first["sync_metadata"]["connector_mode"] == "live_rest"
    assert first["sync_metadata"]["http_status"] == 201
    wo_id = first["work_order"]["work_order_id"]
    ext_id = first["external_id"]
    assert ext_id == f"EXT-{wo_id}"

    # Retry with identical idempotency key must replay without creating a duplicate WO
    replay = connector.create_work_order(
        machine_id="CNC-L3-02",
        title="Replace sticking PV-14 valve",
        priority="HIGH",
        assigned_to="Ramesh",
        cited_sources=["SOP-CNC-402", "TKT-884"],
        loto_verified=True,
        idempotency_key=idem_key,
    )
    assert replay["work_order"]["work_order_id"] == wo_id
    assert replay["sync_metadata"]["idempotent_replay"] is True
    assert replay["sync_metadata"]["http_status"] == 200

    # Post-write GET verification against external CMMS
    fetched = connector.get_work_order(wo_id)
    assert fetched is not None
    assert fetched["external_id"] == ext_id
    assert fetched["status"] == "OPEN"
    assert fetched["loto_verified"] is True

    # ToolRouter emits sync_metadata on action_executed events
    esc = router.execute(
        "escalate_to_supervisor",
        {"machine_id": "CNC-L3-02", "reason": "Repeat ALM-402", "severity": "CRITICAL"},
    )
    assert esc["ui_events"][0]["sync_metadata"]["connector_mode"] == "live_rest"
    assert esc["ui_events"][0]["sync_metadata"]["http_status"] == 201


def test_ts_live_02_concurrent_spare_reservation_optimistic_lock(live_env) -> None:
    connector, _ = live_env

    # SEAL-HP40 starts with qty_available=2. Reserve 1 first -> 1 remaining.
    r1 = connector.reserve_spare_part(part_id="SEAL-HP40", quantity=1, requested_by="Karthik")
    assert r1["success"] is True
    assert r1["reservation"]["remaining_qty"] == 1

    # Now race two concurrent requests for the final 1 unit using distinct idempotency keys
    def try_reserve(idx: int):
        return connector.reserve_spare_part(
            part_id="SEAL-HP40",
            quantity=1,
            requested_by=f"Tech-{idx}",
            idempotency_key=f"race-key-{idx}",
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(try_reserve, [1, 2]))

    successes = [r for r in results if r.get("success") is True]
    conflicts = [r for r in results if r.get("success") is False]
    assert len(successes) == 1
    assert len(conflicts) == 1
    assert conflicts[0]["http_status"] == 409

    # Verify via GET that remaining stock is exactly 0
    item = connector.get_inventory_item("SEAL-HP40")
    assert item is not None
    assert item["qty_available"] == 0

    # Verify fuzzy phonetic part-ID resolution over Live REST ('BLTH t d 5m' -> 'BLT-HTD5M')
    fuzzy_res = connector.reserve_spare_part(part_id="BLTH t d 5m", quantity=1, requested_by="Priya")
    assert fuzzy_res["success"] is True
    assert fuzzy_res["reservation"]["part_id"] == "BLT-HTD5M"
    assert connector.get_inventory_item("blt htd 5m")["part_id"] == "BLT-HTD5M"
