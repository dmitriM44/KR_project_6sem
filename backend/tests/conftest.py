# file: backend/tests/conftest.py
from __future__ import annotations
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient


@pytest.fixture
def mock_nc():
    nc = MagicMock()
    nc.is_connected = True
    nc.publish = AsyncMock()
    nc.drain = AsyncMock()
    return nc


class FakeSession:
    def __init__(self):
        self._docs: dict[int, object] = {}
        self._next_id = 1

    def add(self, doc):
        doc.id = self._next_id
        self._docs[self._next_id] = doc
        self._next_id += 1

    async def commit(self):
        pass

    async def refresh(self, doc):
        if getattr(doc, "id", None) is None:
            doc.id = self._next_id - 1
            self._docs[doc.id] = doc
        if getattr(doc, "created_at", None) is None:
            doc.created_at = datetime.now(timezone.utc)

    async def get(self, model, pk):
        return self._docs.get(pk)

    async def execute(self, stmt):
        result = MagicMock()
        result.scalars.return_value.all.return_value = list(self._docs.values())
        return result


@pytest_asyncio.fixture(loop_scope="function")
async def app_client(mock_nc):
    from app.main import app
    from app.database import get_db

    session = FakeSession()

    async def override_get_db():
        yield session

    app.dependency_overrides[get_db] = override_get_db

    with patch("app.api.documents._get_nats_client", return_value=mock_nc):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            yield client

    app.dependency_overrides.clear()
