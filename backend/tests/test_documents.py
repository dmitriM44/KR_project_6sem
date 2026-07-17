# file: backend/tests/test_documents.py
import pytest
from pydantic import TypeAdapter
from app.models import DocumentOut

@pytest.mark.asyncio(loop_scope="function")
async def test_create_document(app_client, mock_db, mock_nc):
    """POST /documents/ creates document with pending status"""
    payload = {
        "title": "Test Contract",
        "file_path": "/docs/test.pdf",
        "content": "Sample contract text"
    }
    
    response = await app_client.post("/documents/", json=payload)
    
    assert response.status_code == 200
    data = response.json()
    assert data["title"] == "Test Contract"
    assert data["status"] == "pending"
    assert "id" in data
    assert data["classifier"] is None
    
    # Verify NATS publish was called
    mock_nc.publish.assert_called_once()

@pytest.mark.asyncio(loop_scope="function")
async def test_get_document_not_found(app_client):
    """GET /documents/{id} returns 404 for non-existent doc"""
    response = await app_client.get("/documents/999")
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()

@pytest.mark.asyncio(loop_scope="function")
async def test_get_document_exists(app_client, mock_db):
    """GET /documents/{id} returns document if exists"""
    # Pre-populate mock_db с полными данными (как возвращает DocumentOut)
    from datetime import datetime
    mock_db[1] = DocumentOut(
        id=1,
        title="Existing Doc",
        file_path="/docs/existing.pdf",
        status="classified",
        classifier="invoice",
        confidence=0.95,
        created_at=datetime.now(),
    ).model_dump()
    
    response = await app_client.get("/documents/1")
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == 1
    assert data["classifier"] == "invoice"
    assert data["confidence"] == 0.95