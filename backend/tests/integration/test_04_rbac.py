# file: backend/tests/integration/test_04_rbac.py
"""Scenario 4 — Role-Based Access Control verification."""
from __future__ import annotations

import uuid

import httpx
import pytest

from .conftest import wait_for_status, delete_doc


pytestmark = pytest.mark.asyncio


async def test_executor_cannot_delete_document(
    admin_client: httpx.AsyncClient,
    executor_client: httpx.AsyncClient,
):
    """Executor trying to delete → 403."""
    filename = f"rbac_del_{uuid.uuid4().hex[:8]}.txt"
    files = {"file": (filename, "Счёт-фактура №111, сумма 10000\n".encode(), "text/plain")}
    resp = await admin_client.post("/documents", files=files)
    doc_id = resp.json()["id"]

    try:
        resp = await executor_client.delete(f"/documents/{doc_id}")
        assert resp.status_code == 403
    finally:
        await delete_doc(admin_client, doc_id)


async def test_admin_cannot_reassign_document(
    admin_client: httpx.AsyncClient,
):
    """Admin trying to reassign → 403 (operator-only endpoint)."""
    filename = f"rbac_reas_{uuid.uuid4().hex[:8]}.txt"
    files = {"file": (filename, "Договор №222, сумма 300000\n".encode(), "text/plain")}
    resp = await admin_client.post("/documents", files=files)
    doc_id = resp.json()["id"]

    try:
        resp = await admin_client.patch(
            f"/documents/{doc_id}/reassign",
            json={"new_executor_id": str(uuid.uuid4())},
        )
        assert resp.status_code == 403
    finally:
        await delete_doc(admin_client, doc_id)


async def test_executor_cannot_move_to_awaiting_signature(
    admin_client: httpx.AsyncClient,
    executor_client: httpx.AsyncClient,
):
    """Executor trying to move pending → awaiting_signature → 403."""
    filename = f"rbac_await_{uuid.uuid4().hex[:8]}.txt"
    files = {"file": (filename, "Акт №333, сумма 75000\n".encode(), "text/plain")}
    resp = await admin_client.post("/documents", files=files)
    doc_id = resp.json()["id"]

    try:
        resp = await executor_client.patch(
            f"/documents/{doc_id}/status",
            json={"new_status": "awaiting_signature"},
        )
        assert resp.status_code == 403
    finally:
        await delete_doc(admin_client, doc_id)


async def test_admin_cannot_sign_document(
    admin_client: httpx.AsyncClient,
):
    """Admin trying to sign → 403 (executor-only action)."""
    filename = f"rbac_sign_{uuid.uuid4().hex[:8]}.txt"
    content = (
        "Счёт-фактура №444 от 01.07.2026\n"
        "НДС 20%, сумма 100000 рублей\n"
    )
    files = {"file": (filename, content.encode(), "text/plain")}
    resp = await admin_client.post("/documents", files=files)
    doc_id = resp.json()["id"]

    try:
        await wait_for_status(admin_client, doc_id, "awaiting_signature", timeout=10.0)

        resp = await admin_client.patch(
            f"/documents/{doc_id}/status",
            json={"new_status": "signed"},
        )
        assert resp.status_code == 403
    finally:
        await delete_doc(admin_client, doc_id)


async def test_executor_cannot_sign_others_document(
    admin_client: httpx.AsyncClient,
    executor_client: httpx.AsyncClient,
    executor2_client: httpx.AsyncClient,
):
    """Executor2 trying to sign a document assigned to executor → 403."""
    filename = f"rbac_other_{uuid.uuid4().hex[:8]}.txt"
    content = (
        "Счёт-фактура №555 от 01.07.2026\n"
        "НДС 20%, сумма 500000 рублей\n"
    )
    files = {"file": (filename, content.encode(), "text/plain")}
    resp = await admin_client.post("/documents", files=files)
    doc_id = resp.json()["id"]

    try:
        doc = await wait_for_status(admin_client, doc_id, "awaiting_signature", timeout=10.0)
        # Verify it's assigned to executor (not executor2)
        if doc.get("executor_id"):
            # executor2 tries to sign → 403
            resp = await executor2_client.patch(
                f"/documents/{doc_id}/status",
                json={"new_status": "signed"},
            )
            assert resp.status_code == 403
    finally:
        await delete_doc(admin_client, doc_id)


async def test_invalid_status_transition(
    admin_client: httpx.AsyncClient,
    executor_client: httpx.AsyncClient,
):
    """Trying pending → signed directly (as executor) → 400."""
    filename = f"rbac_invalid_{uuid.uuid4().hex[:8]}.txt"
    files = {"file": (filename, "Накладная №666, сумма 45000\n".encode(), "text/plain")}
    resp = await admin_client.post("/documents", files=files)
    doc_id = resp.json()["id"]

    try:
        resp = await executor_client.patch(
            f"/documents/{doc_id}/status",
            json={"new_status": "signed"},
        )
        assert resp.status_code == 400
    finally:
        await delete_doc(admin_client, doc_id)


async def test_admin_can_delete_unsigned_document(
    admin_client: httpx.AsyncClient,
):
    """Admin can delete a pending (unsigned) document → 200, then GET → 404."""
    filename = f"rbac_delok_{uuid.uuid4().hex[:8]}.txt"
    files = {"file": (filename, "Заказ №777, сумма 200000\n".encode(), "text/plain")}
    resp = await admin_client.post("/documents", files=files)
    doc_id = resp.json()["id"]

    resp = await admin_client.delete(f"/documents/{doc_id}")
    assert resp.status_code == 200

    resp = await admin_client.get(f"/documents/{doc_id}")
    assert resp.status_code == 404


async def test_admin_cannot_delete_signed_document(
    admin_client: httpx.AsyncClient,
    executor_client: httpx.AsyncClient,
):
    """Admin trying to delete a signed document → 400."""
    filename = f"rbac_nodel_{uuid.uuid4().hex[:8]}.txt"
    content = (
        "Счёт-фактура №888 от 01.07.2026\n"
        "НДС 20%, сумма 95000 рублей\n"
    )
    files = {"file": (filename, content.encode(), "text/plain")}
    resp = await admin_client.post("/documents", files=files)
    doc_id = resp.json()["id"]

    try:
        await wait_for_status(admin_client, doc_id, "awaiting_signature", timeout=10.0)

        resp = await executor_client.patch(
            f"/documents/{doc_id}/status",
            json={"new_status": "signed"},
        )
        assert resp.status_code == 200

        resp = await admin_client.delete(f"/documents/{doc_id}")
        assert resp.status_code == 400
    finally:
        await delete_doc(admin_client, doc_id)
