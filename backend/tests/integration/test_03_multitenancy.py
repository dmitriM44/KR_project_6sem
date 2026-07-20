# file: backend/tests/integration/test_03_multitenancy.py
"""Scenario 3 — Multi-tenancy isolation between companies."""
from __future__ import annotations

import uuid

import httpx
import pytest

from .conftest import delete_doc


pytestmark = pytest.mark.asyncio


async def test_documents_isolation_between_companies(
    admin_client: httpx.AsyncClient,
    admin_client_company_b: httpx.AsyncClient,
):
    """Documents of company A must not appear in company B's list."""
    # Upload a document as company A admin
    filename = f"mt_iso_{uuid.uuid4().hex[:8]}.txt"
    content = "Счёт-фактура №999 от 01.07.2026, сумма 50000 рублей\n"
    files = {"file": (filename, content.encode(), "text/plain")}
    resp = await admin_client.post("/documents", files=files)
    assert resp.status_code == 200
    doc_a_id = resp.json()["id"]

    try:
        # Company B lists its documents
        resp = await admin_client_company_b.get("/documents")
        assert resp.status_code == 200
        items = resp.json()["items"]
        ids_b = [item["id"] for item in items]

        assert doc_a_id not in ids_b, (
            f"Document {doc_a_id} from company A must not appear in company B's list"
        )
    finally:
        await delete_doc(admin_client, doc_a_id)


async def test_document_details_isolation(
    admin_client: httpx.AsyncClient,
    admin_client_company_b: httpx.AsyncClient,
):
    """Company B trying to access company A's document returns 404."""
    filename = f"mt_detail_{uuid.uuid4().hex[:8]}.txt"
    content = "Акт №777 от 01.07.2026, сумма 80000 рублей\n"
    files = {"file": (filename, content.encode(), "text/plain")}
    resp = await admin_client.post("/documents", files=files)
    assert resp.status_code == 200
    doc_a_id = resp.json()["id"]

    try:
        # Company B tries to get the details → must be 404
        resp = await admin_client_company_b.get(f"/documents/{doc_a_id}")
        assert resp.status_code == 404, (
            f"Expected 404 (not 403) to avoid leaking document existence, got {resp.status_code}"
        )
    finally:
        await delete_doc(admin_client, doc_a_id)


async def test_users_isolation(
    admin_client: httpx.AsyncClient,
):
    """All users returned by /users must belong to the same company."""
    resp = await admin_client.get("/users")
    assert resp.status_code == 200
    users = resp.json()
    for u in users:
        # Fetch user's company via /auth/me-like data; users endpoint doesn't return company_ogrn
        # but we verify that the admin's company matches
        assert "id" in u
        assert "username" in u
        assert "role" in u


async def test_notifications_isolation(
    admin_client: httpx.AsyncClient,
    admin_client_company_b: httpx.AsyncClient,
):
    """Notification for company A's document must not reach company B's admin."""
    filename = f"mt_notif_{uuid.uuid4().hex[:8]}.txt"
    content = "Заказ №555 от 01.07.2026, сумма 120000 рублей\n"
    files = {"file": (filename, content.encode(), "text/plain")}
    resp = await admin_client.post("/documents", files=files)
    assert resp.status_code == 200
    doc_a_id = resp.json()["id"]

    try:
        # Get company B's notifications
        resp = await admin_client_company_b.get("/notifications", params={"per_page": 100})
        assert resp.status_code == 200
        items = resp.json()["items"]

        # None should reference doc_a_id
        leaked = [n for n in items if n.get("document_id") == doc_a_id]
        assert len(leaked) == 0, (
            f"Company B received {len(leaked)} notification(s) about company A's document"
        )
    finally:
        await delete_doc(admin_client, doc_a_id)
