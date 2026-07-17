# file: backend/tests/conftest.py
import pytest
import pytest_asyncio
from unittest.mock import AsyncMock
from httpx import ASGITransport, AsyncClient

@pytest.fixture
def mock_db():
    """In-memory DB mock for tests"""
    return {}

@pytest.fixture
def mock_nc():
    """NATS client mock with all required methods"""
    nc = AsyncMock()
    nc.is_connected = True
    nc.publish = AsyncMock()
    nc.subscribe = AsyncMock(return_value=AsyncMock())
    nc.drain = AsyncMock()
    return nc

@pytest_asyncio.fixture(loop_scope="function")
async def app_client(mock_db, mock_nc):
    """Test client with mocked dependencies"""
    # Импортируем приложение ПОСЛЕ создания моков
    from app.main import app
    
    # Создаём зависимости-заглушки
    async def get_test_db():
        return mock_db
    
    async def get_test_nats():
        return mock_nc
    
    # Переопределяем зависимости
    app.dependency_overrides = {
        "app.main.get_db": get_test_db,
        "app.main.get_nats": get_test_nats,
    }
    
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client
    
    # Очищаем после теста
    app.dependency_overrides.clear()