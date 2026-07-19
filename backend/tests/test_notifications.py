# file: backend/tests/test_notifications.py
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.models import (
    Document,
    DocumentStatus,
    Notification,
    NotificationType,
    User,
    UserRole,
)
from tests.fake_session import FakeSession


@pytest.fixture
def mock_nc():
    nc = MagicMock()
    nc.is_connected = True
    nc.publish = AsyncMock()
    return nc


def _setup_session_with_notifications():
    session = FakeSession()

    user = User(
        id=uuid.uuid4(),
        company_ogrn="1027700132195",
        username="testuser",
        password_hash="unused",
        full_name="Test User",
        role=UserRole.executor,
        position="Тестовая должность",
        is_active=True,
    )
    session.add(user)

    doc = Document(
        id=uuid.uuid4(),
        company_ogrn="1027700132195",
        uploader_id=user.id,
        original_filename="test.txt",
        file_path="/tmp/test.txt",
        file_size=100,
        mime_type="text/plain",
        status=DocumentStatus.pending,
    )
    session.add(doc)

    notif_read = Notification(
        id=uuid.uuid4(),
        user_id=user.id,
        document_id=doc.id,
        type=NotificationType.assigned,
        message="Read notification",
        is_read=True,
        created_at=datetime.now(timezone.utc),
    )
    session.add(notif_read)

    notif_unread = Notification(
        id=uuid.uuid4(),
        user_id=user.id,
        document_id=doc.id,
        type=NotificationType.uploaded,
        message="Unread notification",
        is_read=False,
        created_at=datetime.now(timezone.utc),
    )
    session.add(notif_unread)

    return session, user, notif_read, notif_unread


def _make_test_client(session, mock_nc, current_user):
    from app.database import get_db
    from app.dependencies import get_current_user
    from app.main import app

    async def override_get_db():
        yield session

    async def override_get_current_user():
        return current_user

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user
    return app


@pytest.mark.asyncio(loop_scope="function")
async def test_list_notifications(mock_nc):
    """GET /notifications returns paginated notifications"""
    session, user, notif_read, notif_unread = _setup_session_with_notifications()
    app = _make_test_client(session, mock_nc, user)

    with patch("app.api.documents._get_nats_client", return_value=mock_nc):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/notifications")

    app.dependency_overrides.clear()

    assert resp.status_code == 200
    data = resp.json()
    assert "items" in data
    assert "total" in data
    assert data["total"] == 2
    assert len(data["items"]) == 2


@pytest.mark.asyncio(loop_scope="function")
async def test_list_notifications_filter_read(mock_nc):
    """GET /notifications?is_read=true returns only read notifications"""
    session, user, notif_read, notif_unread = _setup_session_with_notifications()
    app = _make_test_client(session, mock_nc, user)

    with patch("app.api.documents._get_nats_client", return_value=mock_nc):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/notifications?is_read=true")

    app.dependency_overrides.clear()

    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 1
    assert data["items"][0]["is_read"] is True


@pytest.mark.asyncio(loop_scope="function")
async def test_unread_count(mock_nc):
    """GET /notifications/unread/count returns correct count"""
    session, user, notif_read, notif_unread = _setup_session_with_notifications()
    app = _make_test_client(session, mock_nc, user)

    with patch("app.api.documents._get_nats_client", return_value=mock_nc):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/notifications/unread/count")

    app.dependency_overrides.clear()

    assert resp.status_code == 200
    assert resp.json()["count"] == 1


@pytest.mark.asyncio(loop_scope="function")
async def test_mark_read(mock_nc):
    """PATCH /notifications/{id}/read marks notification as read"""
    session, user, notif_read, notif_unread = _setup_session_with_notifications()
    app = _make_test_client(session, mock_nc, user)

    with patch("app.api.documents._get_nats_client", return_value=mock_nc):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.patch(f"/notifications/{notif_unread.id}/read")

    app.dependency_overrides.clear()

    assert resp.status_code == 200
    assert notif_unread.is_read is True


@pytest.mark.asyncio(loop_scope="function")
async def test_mark_read_not_found(mock_nc):
    """PATCH /notifications/{id}/read returns 404 for non-existent"""
    session, user, _, _ = _setup_session_with_notifications()
    app = _make_test_client(session, mock_nc, user)

    fake_id = uuid.uuid4()
    with patch("app.api.documents._get_nats_client", return_value=mock_nc):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.patch(f"/notifications/{fake_id}/read")

    app.dependency_overrides.clear()
    assert resp.status_code == 404
