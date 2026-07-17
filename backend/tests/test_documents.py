# file: backend/tests/test_documents.py
from __future__ import annotations

import io

import pytest


@pytest.mark.asyncio(loop_scope="function")
async def test_upload_document(app_client):
    """POST /upload creates document with pending status and publishes to NATS"""
    file_content = b"This is an invoice for payment #12345"
    response = await app_client.post(
        "/upload",
        files={"file": ("invoice.txt", io.BytesIO(file_content), "text/plain")},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["filename"] == "invoice.txt"
    assert data["status"] == "pending"
    assert "id" in data
    assert data["ocr_text"] is None


@pytest.mark.asyncio(loop_scope="function")
async def test_list_documents(app_client):
    """GET /documents returns a list"""
    await app_client.post(
        "/upload",
        files={"file": ("doc.txt", io.BytesIO(b"hello"), "text/plain")},
    )
    response = await app_client.get("/documents")

    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)


@pytest.mark.asyncio(loop_scope="function")
async def test_get_document_not_found(app_client):
    """GET /documents/{id} returns 404 for non-existent doc"""
    response = await app_client.get("/documents/999")
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


@pytest.mark.asyncio(loop_scope="function")
async def test_upload_then_get(app_client):
    """Upload a file, then retrieve it by id"""
    upload_resp = await app_client.post(
        "/upload",
        files={"file": ("test.txt", io.BytesIO(b"contract text"), "text/plain")},
    )
    doc_id = upload_resp.json()["id"]

    get_resp = await app_client.get(f"/documents/{doc_id}")
    assert get_resp.status_code == 200
    data = get_resp.json()
    assert data["id"] == doc_id
    assert data["filename"] == "test.txt"
