# file: backend/tests/integration/test_02_happy_path.py
"""Scenario 2 — Full document lifecycle (all 5 services)."""
from __future__ import annotations

import asyncio
import uuid

import httpx
import pytest

from .conftest import wait_for_status, delete_doc


pytestmark = pytest.mark.asyncio


async def test_full_document_lifecycle(
    admin_client: httpx.AsyncClient,
    executor_client: httpx.AsyncClient,
):
    """Upload → classify → assign → sign → verify history & notifications."""

    # 1. Admin uploads a document
    filename = f"lifecycle_{uuid.uuid4().hex[:8]}.txt"
    content = (
        "Счёт-фактура №456 от 15.07.2026\n"
        "Поставщик: ООО Ромашка\n"
        "Покупатель: ООО Солнышко\n"
        "НДС 20%, сумма 250 000 рублей\n"
    )
    files = {"file": (filename, content.encode(), "text/plain")}
    resp = await admin_client.post("/documents", files=files)
    assert resp.status_code == 200
    doc_id = resp.json()["id"]
    assert resp.json()["status"] == "pending"

    try:
        # 2. Wait for Go agent to process (pending → awaiting_signature)
        doc = await wait_for_status(admin_client, doc_id, "awaiting_signature", timeout=10.0)

        # 3. Verify classification results
        assert doc["doc_type"] is not None, "Go agent should have classified the document"
        assert doc["executor_id"] is not None, "Go agent should have assigned an executor"
        assert doc["processed_at"] is not None

        # 4. Executor signs the document
        resp = await executor_client.patch(
            f"/documents/{doc_id}/status",
            json={"new_status": "signed"},
        )
        assert resp.status_code == 200

        # 5. Verify signed status
        resp = await admin_client.get(f"/documents/{doc_id}")
        assert resp.status_code == 200
        signed_doc = resp.json()
        assert signed_doc["status"] == "signed"
        assert signed_doc["signed_at"] is not None
        assert signed_doc["signed_by"] is not None

        # 6. Verify history has ≥2 entries (processing/assigned → signed)
        resp = await admin_client.get(f"/documents/{doc_id}/history")
        assert resp.status_code == 200
        history = resp.json()
        assert len(history) >= 2, f"Expected ≥2 history entries, got {len(history)}"

        # 7. Verify admin received a "signed" notification
        resp = await admin_client.get("/notifications", params={"per_page": 100})
        assert resp.status_code == 200
        notifications = resp.json()["items"]
        signed_notifs = [n for n in notifications if n["type"] == "signed" and n["document_id"] == doc_id]
        assert len(signed_notifs) >= 1, "Admin should have a 'signed' notification"

    finally:
        await delete_doc(admin_client, doc_id)
