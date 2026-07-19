# file: backend/tests/test_documents.py
from __future__ import annotations

import io
import os
import tempfile
import uuid
from datetime import datetime, timezone

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from unittest.mock import AsyncMock, MagicMock, patch

from app.models import Document, DocumentHistory, DocumentStatus, User, UserRole
from tests.fake_session import FakeSession


def _make_user(role: UserRole, username: str = "testuser") -> User:
    return User(
        id=uuid.uuid4(),
        company_ogrn="1027700132195",
        username=username,
        password_hash="unused",
        full_name=f"Test {username.title()}",
        role=role,
        position="Тестовая должность",
        is_active=True,
    )


def _make_doc(uploader_id: uuid.UUID, status: DocumentStatus = DocumentStatus.pending, **kwargs) -> Document:
    defaults = dict(
        company_ogrn="1027700132195",
        uploader_id=uploader_id,
        original_filename="test.txt",
        file_path="/tmp/test.txt",
        file_size=100,
        mime_type="text/plain",
        status=status,
    )
    defaults.update(kwargs)
    return Document(**defaults)


def _make_client(session, mock_nc, current_user):
    from app.database import get_db
    from app.dependencies import get_current_user
    from app.main import app

    async def override_get_db():
        yield session

    async def override_get_current_user():
        return current_user

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user

    return app, get_current_user


@pytest.mark.asyncio(loop_scope="function")
async def test_upload_document(app_client):
    """POST /documents creates document with pending status"""
    file_content = b"This is an invoice for payment #12345"
    response = await app_client.post(
        "/documents",
        files={"file": ("invoice.txt", io.BytesIO(file_content), "text/plain")},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "pending"
    assert "id" in data


@pytest.mark.asyncio(loop_scope="function")
async def test_list_documents(app_client):
    """GET /documents returns paginated response"""
    await app_client.post(
        "/documents",
        files={"file": ("doc.txt", io.BytesIO(b"hello"), "text/plain")},
    )
    response = await app_client.get("/documents")

    assert response.status_code == 200
    data = response.json()
    assert "items" in data
    assert "total" in data
    assert "page" in data
    assert "per_page" in data
    assert "pages" in data
    assert isinstance(data["items"], list)
    assert data["total"] >= 1
    assert data["page"] == 1
    assert data["per_page"] == 20


@pytest.mark.asyncio(loop_scope="function")
async def test_list_documents_pagination(app_client):
    """GET /documents respects page and per_page params"""
    for i in range(5):
        await app_client.post(
            "/documents",
            files={
                "file": (f"doc{i}.txt", io.BytesIO(b"content"), "text/plain")
            },
        )

    response = await app_client.get("/documents?page=1&per_page=2")
    data = response.json()
    assert len(data["items"]) == 2
    assert data["total"] == 5
    assert data["pages"] == 3
    assert data["page"] == 1
    assert data["per_page"] == 2


@pytest.mark.asyncio(loop_scope="function")
async def test_list_documents_page_beyond_total(app_client):
    """GET /documents page beyond total returns empty items"""
    response = await app_client.get("/documents?page=999&per_page=10")
    data = response.json()
    assert data["items"] == []
    assert data["page"] == 999


@pytest.mark.asyncio(loop_scope="function")
async def test_get_document_not_found(app_client):
    """GET /documents/{id} returns 404 for non-existent doc"""
    fake_id = "00000000-0000-0000-0000-000000000000"
    response = await app_client.get(f"/documents/{fake_id}")
    assert response.status_code == 404


@pytest.mark.asyncio(loop_scope="function")
async def test_upload_then_get(app_client):
    """Upload a file, then retrieve it by id"""
    upload_resp = await app_client.post(
        "/documents",
        files={"file": ("test.txt", io.BytesIO(b"contract text"), "text/plain")},
    )
    doc_id = upload_resp.json()["id"]

    get_resp = await app_client.get(f"/documents/{doc_id}")
    assert get_resp.status_code == 200
    data = get_resp.json()
    assert data["id"] == doc_id
    assert data["original_filename"] == "test.txt"


@pytest.mark.asyncio(loop_scope="function")
async def test_delete_document(app_client):
    """DELETE /documents/{id} removes document from DB"""
    upload_resp = await app_client.post(
        "/documents",
        files={"file": ("to_delete.txt", io.BytesIO(b"delete me"), "text/plain")},
    )
    doc_id = upload_resp.json()["id"]

    del_resp = await app_client.delete(f"/documents/{doc_id}")
    assert del_resp.status_code == 200
    assert del_resp.json()["message"] == "Document deleted successfully"

    get_resp = await app_client.get(f"/documents/{doc_id}")
    assert get_resp.status_code == 404


@pytest.mark.asyncio(loop_scope="function")
async def test_delete_document_not_found(app_client):
    """DELETE /documents/{id} returns 404 for non-existent doc"""
    fake_id = "00000000-0000-0000-0000-000000000000"
    response = await app_client.delete(f"/documents/{fake_id}")
    assert response.status_code == 404


@pytest.mark.asyncio(loop_scope="function")
async def test_update_status_validation_error(app_client):
    """PATCH /documents/{id}/status without new_status returns 422"""
    upload_resp = await app_client.post(
        "/documents",
        files={"file": ("val.txt", io.BytesIO(b"test"), "text/plain")},
    )
    doc_id = upload_resp.json()["id"]

    response = await app_client.patch(
        f"/documents/{doc_id}/status",
        json={},
    )
    assert response.status_code == 422


@pytest.mark.asyncio(loop_scope="function")
async def test_update_status_invalid_value(app_client):
    """PATCH /documents/{id}/status with invalid status returns 422"""
    upload_resp = await app_client.post(
        "/documents",
        files={"file": ("val2.txt", io.BytesIO(b"test"), "text/plain")},
    )
    doc_id = upload_resp.json()["id"]

    response = await app_client.patch(
        f"/documents/{doc_id}/status",
        json={"new_status": "invalid_status"},
    )
    assert response.status_code == 422


@pytest.mark.asyncio(loop_scope="function")
async def test_reassign_validation_error(app_client):
    """PATCH /documents/{id}/reassign with invalid body returns 422"""
    upload_resp = await app_client.post(
        "/documents",
        files={"file": ("re.txt", io.BytesIO(b"test"), "text/plain")},
    )
    doc_id = upload_resp.json()["id"]

    from app.dependencies import get_current_user
    from app.main import app

    operator = _make_user(UserRole.operator, "operator")

    async def override_operator():
        return operator

    app.dependency_overrides[get_current_user] = override_operator
    response = await app_client.patch(
        f"/documents/{doc_id}/reassign",
        json={},
    )
    app.dependency_overrides[get_current_user] = lambda: None
    assert response.status_code == 422


@pytest.mark.asyncio(loop_scope="function")
async def test_reassign_invalid_uuid(app_client):
    """PATCH /documents/{id}/reassign with invalid UUID returns 422"""
    upload_resp = await app_client.post(
        "/documents",
        files={"file": ("re2.txt", io.BytesIO(b"test"), "text/plain")},
    )
    doc_id = upload_resp.json()["id"]

    from app.dependencies import get_current_user
    from app.main import app

    operator = _make_user(UserRole.operator, "operator")

    async def override_operator():
        return operator

    app.dependency_overrides[get_current_user] = override_operator
    response = await app_client.patch(
        f"/documents/{doc_id}/reassign",
        json={"new_executor_id": "not-a-uuid"},
    )
    app.dependency_overrides[get_current_user] = lambda: None
    assert response.status_code == 422


# ── Role enforcement tests ─────────────────────────────────────────


@pytest.mark.asyncio(loop_scope="function")
async def test_delete_requires_admin_role(app_client):
    """DELETE /documents/{id} returns 403 for non-admin user"""
    upload_resp = await app_client.post(
        "/documents",
        files={"file": ("del.txt", io.BytesIO(b"x"), "text/plain")},
    )
    doc_id = upload_resp.json()["id"]

    from app.dependencies import get_current_user
    from app.main import app

    operator = _make_user(UserRole.operator, "operator")

    async def override_operator():
        return operator

    app.dependency_overrides[get_current_user] = override_operator
    resp = await app_client.delete(f"/documents/{doc_id}")
    app.dependency_overrides[get_current_user] = lambda: None

    assert resp.status_code == 403


@pytest.mark.asyncio(loop_scope="function")
async def test_reassign_requires_operator_role(app_client):
    """PATCH /documents/{id}/reassign returns 403 for non-operator"""
    upload_resp = await app_client.post(
        "/documents",
        files={"file": ("ra.txt", io.BytesIO(b"x"), "text/plain")},
    )
    doc_id = upload_resp.json()["id"]

    from app.dependencies import get_current_user
    from app.main import app

    admin = _make_user(UserRole.admin, "admin2")

    async def override_admin():
        return admin

    app.dependency_overrides[get_current_user] = override_admin
    resp = await app_client.patch(
        f"/documents/{doc_id}/reassign",
        json={"new_executor_id": str(uuid.uuid4())},
    )
    app.dependency_overrides[get_current_user] = lambda: None

    assert resp.status_code == 403


@pytest.mark.asyncio(loop_scope="function")
async def test_status_transition_to_awaiting_signature_requires_admin_or_operator(app_client):
    """PATCH /documents/{id}/status awaiting_signature returns 403 for executor"""
    upload_resp = await app_client.post(
        "/documents",
        files={"file": ("st.txt", io.BytesIO(b"x"), "text/plain")},
    )
    doc_id = upload_resp.json()["id"]

    from app.dependencies import get_current_user
    from app.main import app

    executor = _make_user(UserRole.executor, "executor")

    async def override_executor():
        return executor

    app.dependency_overrides[get_current_user] = override_executor
    resp = await app_client.patch(
        f"/documents/{doc_id}/status",
        json={"new_status": "awaiting_signature"},
    )
    app.dependency_overrides[get_current_user] = lambda: None

    assert resp.status_code == 403


@pytest.mark.asyncio(loop_scope="function")
async def test_status_transition_to_signed_requires_executor(app_client):
    """PATCH /documents/{id}/status signed returns 403 for admin"""
    upload_resp = await app_client.post(
        "/documents",
        files={"file": ("st2.txt", io.BytesIO(b"x"), "text/plain")},
    )
    doc_id = upload_resp.json()["id"]

    resp = await app_client.patch(
        f"/documents/{doc_id}/status",
        json={"new_status": "signed"},
    )

    assert resp.status_code == 403


@pytest.mark.asyncio(loop_scope="function")
async def test_status_transition_invalid_from(app_client):
    """PATCH /documents/{id}/status signed from pending returns 400 (must be awaiting_signature)"""
    session = FakeSession()
    executor = _make_user(UserRole.executor, "executor")
    session.add(executor)

    doc = _make_doc(executor.id, status=DocumentStatus.pending)
    doc.id = uuid.uuid4()
    session.add(doc)

    from app.database import get_db
    from app.dependencies import get_current_user
    from app.main import app
    from unittest.mock import patch as mock_patch

    async def override_get_db():
        yield session

    async def override_get_current_user():
        return executor

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user

    nc = MagicMock()
    nc.is_connected = True
    nc.publish = AsyncMock()

    with mock_patch("app.api.documents._get_nats_client", return_value=nc):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.patch(
                f"/documents/{doc.id}/status",
                json={"new_status": "signed"},
            )

    app.dependency_overrides.clear()
    assert resp.status_code == 400
    assert "Недопустимый переход статуса" in resp.json()["detail"]


# ── Download tests ─────────────────────────────────────────────────


@pytest.mark.asyncio(loop_scope="function")
async def test_download_document(app_client):
    """GET /documents/{id}/download?token=... returns the file"""
    from app.auth import create_access_token

    with tempfile.NamedTemporaryFile(delete=False, suffix=".txt") as f:
        f.write(b"hello world")
        tmp_path = f.name

    session = FakeSession()
    admin = _make_user(UserRole.admin, "admin")
    session.add(admin)
    doc = Document(
        id=uuid.uuid4(),
        company_ogrn="1027700132195",
        uploader_id=admin.id,
        original_filename="test.txt",
        file_path=tmp_path,
        file_size=11,
        mime_type="text/plain",
        status=DocumentStatus.pending,
    )
    session.add(doc)

    from app.database import get_db
    from app.main import app

    async def override_get_db():
        yield session

    app.dependency_overrides[get_db] = override_get_db

    token = create_access_token({"sub": str(admin.id)})

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get(f"/documents/{doc.id}/download", params={"token": token})
        assert resp.status_code == 200
        assert resp.text == "hello world"
    finally:
        app.dependency_overrides.clear()
        os.unlink(tmp_path)


@pytest.mark.asyncio(loop_scope="function")
async def test_download_document_not_found():
    """GET /documents/{id}/download returns 404 for non-existent doc"""
    from app.auth import create_access_token
    from app.database import get_db
    from app.main import app

    fake_id = "00000000-0000-0000-0000-000000000000"
    session = FakeSession()
    admin = _make_user(UserRole.admin, "admin")
    session.add(admin)

    async def override_get_db():
        yield session

    app.dependency_overrides[get_db] = override_get_db

    token = create_access_token({"sub": str(admin.id)})
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get(f"/documents/{fake_id}/download", params={"token": token})
        assert resp.status_code == 404
    finally:
        app.dependency_overrides.pop(get_db, None)


# ── History tests ──────────────────────────────────────────────────


@pytest.mark.asyncio(loop_scope="function")
async def test_get_document_history_empty(app_client):
    """GET /documents/{id}/history returns empty list when no history"""
    upload_resp = await app_client.post(
        "/documents",
        files={"file": ("hist.txt", io.BytesIO(b"test"), "text/plain")},
    )
    doc_id = upload_resp.json()["id"]

    resp = await app_client.get(f"/documents/{doc_id}/history")
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)
    assert len(data) == 0


@pytest.mark.asyncio(loop_scope="function")
async def test_get_document_history_with_entries():
    """GET /documents/{id}/history returns history entries with changed_by_name"""
    session = FakeSession()
    admin = _make_user(UserRole.admin, "admin")
    session.add(admin)

    doc = Document(
        id=uuid.uuid4(),
        company_ogrn="1027700132195",
        uploader_id=admin.id,
        original_filename="hist2.txt",
        file_path="/tmp/hist2.txt",
        file_size=10,
        mime_type="text/plain",
        status=DocumentStatus.pending,
    )
    session.add(doc)

    entry = DocumentHistory(
        id=uuid.uuid4(),
        document_id=doc.id,
        changed_by=admin.id,
        old_status="pending",
        new_status="awaiting_signature",
        comment="Advanced to awaiting",
        changed_at=datetime.now(timezone.utc),
    )
    session.add(entry)

    from app.database import get_db
    from app.dependencies import get_current_user
    from app.main import app

    async def override_get_db():
        yield session

    async def override_get_current_user():
        return admin

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get(f"/documents/{doc.id}/history")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["changed_by_name"] == "Test Admin"
        assert data[0]["old_status"] == "pending"
        assert data[0]["new_status"] == "awaiting_signature"
        assert data[0]["comment"] == "Advanced to awaiting"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio(loop_scope="function")
async def test_get_document_history_not_found(app_client):
    """GET /documents/{id}/history returns 404 for non-existent doc"""
    fake_id = "00000000-0000-0000-0000-000000000000"
    resp = await app_client.get(f"/documents/{fake_id}/history")
    assert resp.status_code == 404
