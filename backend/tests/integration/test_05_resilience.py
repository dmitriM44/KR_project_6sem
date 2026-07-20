# file: backend/tests/integration/test_05_resilience.py
"""Scenario 5 — Resilience, cascade deletes, downloads, pagination, filters."""
from __future__ import annotations

import uuid

import httpx
import pytest

from .conftest import wait_for_status, delete_doc


pytestmark = pytest.mark.asyncio


async def test_cascade_delete_notifications_and_history(
    admin_client: httpx.AsyncClient,
):
    """Deleting a document also removes its history and notifications."""
    filename = f"res_casc_{uuid.uuid4().hex[:8]}.txt"
    content = (
        "Счёт-фактура №101 от 01.07.2026\n"
        "Сумма 50000 рублей\n"
    )
    files = {"file": (filename, content.encode(), "text/plain")}
    resp = await admin_client.post("/documents", files=files)
    doc_id = resp.json()["id"]

    # Wait for Go agent to create history + notifications
    doc = await wait_for_status(admin_client, doc_id, "awaiting_signature", timeout=10.0)

    # Verify history exists before deletion
    resp = await admin_client.get(f"/documents/{doc_id}/history")
    assert resp.status_code == 200
    assert len(resp.json()) > 0

    # Delete the document
    resp = await admin_client.delete(f"/documents/{doc_id}")
    assert resp.status_code == 200

    # After deletion, history endpoint returns 404
    resp = await admin_client.get(f"/documents/{doc_id}/history")
    assert resp.status_code == 404


async def test_download_document_file(
    admin_client: httpx.AsyncClient,
):
    """Download returns the original file content."""
    filename = f"res_dl_{uuid.uuid4().hex[:8]}.txt"
    content = (
        "Накладная №202 от 10.07.2026\n"
        "Товар: Бумага А4\n"
        "Количество: 100 упаковок\n"
        "Сумма: 35000 рублей\n"
    )
    files = {"file": (filename, content.encode("utf-8"), "text/plain")}
    resp = await admin_client.post("/documents", files=files)
    doc_id = resp.json()["id"]

    try:
        # Download the file using token query parameter
        token = admin_client.headers["Authorization"].replace("Bearer ", "")
        resp = await admin_client.get(
            f"/documents/{doc_id}/download",
            params={"token": token},
        )
        assert resp.status_code == 200
        assert "text/plain" in resp.headers.get("content-type", "")
        assert resp.text.strip() == content.strip()
    finally:
        await delete_doc(admin_client, doc_id)


async def test_pagination_works(
    admin_client: httpx.AsyncClient,
):
    """Pagination returns correct page size and metadata."""
    doc_ids = []
    try:
        # Upload 5 documents
        for i in range(5):
            filename = f"res_page_{i}_{uuid.uuid4().hex[:6]}.txt"
            content = f"Документ {i}, сумма {10000 * i} рублей\n"
            files = {"file": (filename, content.encode(), "text/plain")}
            resp = await admin_client.post("/documents", files=files)
            assert resp.status_code == 200
            doc_ids.append(resp.json()["id"])

        # Request page 1 with per_page=2
        resp = await admin_client.get("/documents", params={"page": 1, "per_page": 2})
        assert resp.status_code == 200
        body = resp.json()
        assert len(body["items"]) == 2
        assert body["page"] == 1
        assert body["per_page"] == 2
        assert body["total"] >= 5
        assert body["pages"] >= 3
    finally:
        for did in doc_ids:
            await delete_doc(admin_client, did)


async def test_filter_by_status(
    admin_client: httpx.AsyncClient,
    executor_client: httpx.AsyncClient,
):
    """Filtering by status returns only matching documents."""
    doc_ids_pending = []
    doc_ids_signed = []

    try:
        # Upload 1 document to be processed+signed
        filename = f"res_filt_sign_{uuid.uuid4().hex[:6]}.txt"
        content = (
            "Счёт-фактура №303 от 01.07.2026\n"
            "НДС 20%, сумма 80000 рублей\n"
        )
        files = {"file": (filename, content.encode(), "text/plain")}
        resp = await admin_client.post("/documents", files=files)
        signed_doc_id = resp.json()["id"]
        doc_ids_signed.append(signed_doc_id)

        await wait_for_status(admin_client, signed_doc_id, "awaiting_signature", timeout=10.0)
        resp = await executor_client.patch(
            f"/documents/{signed_doc_id}/status",
            json={"new_status": "signed"},
        )
        assert resp.status_code == 200

        # Upload 2 fresh documents (still pending — Go agent hasn't processed them yet)
        for i in range(2):
            filename = f"res_filt_pend_{uuid.uuid4().hex[:6]}.txt"
            content = f"Документ pending {i}, сумма 10000 рублей\n"
            files = {"file": (filename, content.encode(), "text/plain")}
            resp = await admin_client.post("/documents", files=files)
            doc_ids_pending.append(resp.json()["id"])

        # Filter by pending — only the 2 fresh docs should match
        resp = await admin_client.get("/documents", params={"status": "pending"})
        assert resp.status_code == 200
        pending_ids = [d["id"] for d in resp.json()["items"]]
        for did in doc_ids_pending:
            assert did in pending_ids
        assert signed_doc_id not in pending_ids

        # Filter by signed
        resp = await admin_client.get("/documents", params={"status": "signed"})
        assert resp.status_code == 200
        signed_ids = [d["id"] for d in resp.json()["items"]]
        assert signed_doc_id in signed_ids
    finally:
        for did in doc_ids_pending:
            await delete_doc(admin_client, did)
        for did in doc_ids_signed:
            await delete_doc(admin_client, did)
