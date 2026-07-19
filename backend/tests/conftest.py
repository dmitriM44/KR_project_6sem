# file: backend/tests/conftest.py
from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.models import User, UserRole
from tests.fake_session import FakeSession


@pytest.fixture
def mock_nc():
    nc = MagicMock()
    nc.is_connected = True
    nc.publish = AsyncMock()
    nc.drain = AsyncMock()
    return nc


@pytest_asyncio.fixture(loop_scope="function")
async def app_client(mock_nc):
    from app.database import get_db
    from app.dependencies import get_current_user
    from app.main import app

    session = FakeSession()

    test_user = User(
        id=uuid.uuid4(),
        company_ogrn="1027700132195",
        username="admin",
        password_hash="unused",
        full_name="Test Admin",
        role=UserRole.admin,
        position="Генеральный директор",
        is_active=True,
    )
    session.add(test_user)

    async def override_get_db():
        yield session

    async def override_get_current_user():
        return test_user

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user

    with patch("app.api.documents._get_nats_client", return_value=mock_nc):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            yield client

    app.dependency_overrides.clear()
