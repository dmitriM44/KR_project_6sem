# file: backend/tests/test_auth.py
from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.auth import create_access_token, decode_access_token, get_password_hash, verify_password
from app.models import Company, User, UserRole
from tests.fake_session import FakeSession


@pytest.fixture
def mock_nc():
    nc = MagicMock()
    nc.is_connected = True
    nc.publish = AsyncMock()
    return nc


def _make_session_with_data():
    session = FakeSession()
    password_hash = get_password_hash("admin123")

    company = Company(
        ogrn="1027700132195",
        inn="7701234567",
        legal_name="Test Company",
        legal_address="Test Address",
        is_active=True,
    )
    session.add(company)

    admin = User(
        id=uuid.uuid4(),
        company_ogrn="1027700132195",
        username="admin",
        password_hash=password_hash,
        full_name="Test Admin",
        role=UserRole.admin,
        position="Генеральный директор",
        is_active=True,
    )
    session.add(admin)
    return session, admin


@pytest.mark.asyncio(loop_scope="function")
async def test_login_success(mock_nc):
    """POST /auth/login with valid credentials returns token"""
    session, admin = _make_session_with_data()

    from app.database import get_db
    from app.main import app

    async def override_get_db():
        yield session

    app.dependency_overrides[get_db] = override_get_db

    with patch("app.api.documents._get_nats_client", return_value=mock_nc):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.post(
                "/auth/login",
                json={
                    "company_ogrn": "1027700132195",
                    "username": "admin",
                    "password": "admin123",
                },
            )

    app.dependency_overrides.clear()

    assert resp.status_code == 200
    data = resp.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"

    payload = decode_access_token(data["access_token"])
    assert payload is not None
    assert payload["sub"] == str(admin.id)
    assert payload["role"] == "admin"
    assert payload["company_ogrn"] == "1027700132195"


@pytest.mark.asyncio(loop_scope="function")
async def test_login_wrong_password(mock_nc):
    """POST /auth/login with wrong password returns 401"""
    session, _ = _make_session_with_data()

    from app.database import get_db
    from app.main import app

    async def override_get_db():
        yield session

    app.dependency_overrides[get_db] = override_get_db

    with patch("app.api.documents._get_nats_client", return_value=mock_nc):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.post(
                "/auth/login",
                json={
                    "company_ogrn": "1027700132195",
                    "username": "admin",
                    "password": "wrongpassword",
                },
            )

    app.dependency_overrides.clear()
    assert resp.status_code == 401


@pytest.mark.asyncio(loop_scope="function")
async def test_login_nonexistent_company(mock_nc):
    """POST /auth/login with non-existent company returns 401"""
    session, _ = _make_session_with_data()

    from app.database import get_db
    from app.main import app

    async def override_get_db():
        yield session

    app.dependency_overrides[get_db] = override_get_db

    with patch("app.api.documents._get_nats_client", return_value=mock_nc):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.post(
                "/auth/login",
                json={
                    "company_ogrn": "0000000000000",
                    "username": "admin",
                    "password": "admin123",
                },
            )

    app.dependency_overrides.clear()
    assert resp.status_code == 401


@pytest.mark.asyncio(loop_scope="function")
async def test_login_nonexistent_user(mock_nc):
    """POST /auth/login with non-existent user returns 401"""
    session, _ = _make_session_with_data()

    from app.database import get_db
    from app.main import app

    async def override_get_db():
        yield session

    app.dependency_overrides[get_db] = override_get_db

    with patch("app.api.documents._get_nats_client", return_value=mock_nc):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.post(
                "/auth/login",
                json={
                    "company_ogrn": "1027700132195",
                    "username": "nobody",
                    "password": "admin123",
                },
            )

    app.dependency_overrides.clear()
    assert resp.status_code == 401


@pytest.mark.asyncio(loop_scope="function")
async def test_get_me_success(mock_nc):
    """GET /auth/me returns current user data"""
    session, admin = _make_session_with_data()

    from app.database import get_db
    from app.dependencies import get_current_user
    from app.main import app

    async def override_get_db():
        yield session

    async def override_get_current_user():
        return admin

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user

    with patch("app.api.documents._get_nats_client", return_value=mock_nc):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/auth/me")

    app.dependency_overrides.clear()

    assert resp.status_code == 200
    data = resp.json()
    assert data["username"] == "admin"
    assert data["role"] == "admin"
    assert data["company_ogrn"] == "1027700132195"
    assert data["id"] == str(admin.id)


@pytest.mark.asyncio(loop_scope="function")
async def test_get_me_invalid_token(mock_nc):
    """GET /auth/me with invalid token returns 401"""
    from app.database import get_db
    from app.main import app

    async def override_get_db():
        yield FakeSession()

    app.dependency_overrides[get_db] = override_get_db

    with patch("app.api.documents._get_nats_client", return_value=mock_nc):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get(
                "/auth/me",
                headers={"Authorization": "Bearer invalid-token-here"},
            )

    app.dependency_overrides.clear()
    assert resp.status_code == 401


def test_password_hashing():
    """Password hashing and verification works correctly"""
    password = "test_password_123"
    hashed = get_password_hash(password)
    assert verify_password(password, hashed) is True
    assert verify_password("wrong", hashed) is False
    assert hashed != password


def test_jwt_create_decode():
    """JWT token creation and decoding works correctly"""
    data = {"sub": "user-id-123", "role": "admin", "company_ogrn": "12345"}
    token = create_access_token(data)
    decoded = decode_access_token(token)
    assert decoded is not None
    assert decoded["sub"] == "user-id-123"
    assert decoded["role"] == "admin"


def test_jwt_decode_invalid():
    """Decoding invalid token returns None"""
    result = decode_access_token("totally.invalid.token")
    assert result is None
