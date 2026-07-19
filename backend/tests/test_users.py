# file: backend/tests/test_users.py
from __future__ import annotations

import uuid

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.models import User, UserRole
from tests.fake_session import FakeSession


def _make_user(role: UserRole, username: str = "testuser", company: str = "1027700132195") -> User:
    return User(
        id=uuid.uuid4(),
        company_ogrn=company,
        username=username,
        password_hash="unused",
        full_name=f"Test {username.title()}",
        role=role,
        position="Тестовая должность",
        is_active=True,
    )


def _make_client(session, current_user):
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
async def test_list_users():
    """GET /users returns all active users in the company"""
    session = FakeSession()
    admin = _make_user(UserRole.admin, "admin1")
    executor1 = _make_user(UserRole.executor, "exec1")
    executor2 = _make_user(UserRole.executor, "exec2")
    session.add(admin)
    session.add(executor1)
    session.add(executor2)

    app = _make_client(session, admin)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get("/users")

    app.dependency_overrides.clear()
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 3
    roles = {u["role"] for u in data}
    assert "admin" in roles
    assert "executor" in roles


@pytest.mark.asyncio(loop_scope="function")
async def test_list_users_filter_by_role():
    """GET /users?role=executor returns only executors"""
    session = FakeSession()
    admin = _make_user(UserRole.admin, "admin1")
    executor1 = _make_user(UserRole.executor, "exec1")
    executor2 = _make_user(UserRole.executor, "exec2")
    operator = _make_user(UserRole.operator, "op1")
    session.add(admin)
    session.add(executor1)
    session.add(executor2)
    session.add(operator)

    app = _make_client(session, admin)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get("/users", params={"role": "executor"})

    app.dependency_overrides.clear()
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 2
    assert all(u["role"] == "executor" for u in data)


@pytest.mark.asyncio(loop_scope="function")
async def test_list_users_excludes_other_companies():
    """GET /users only returns users from the same company"""
    session = FakeSession()
    admin = _make_user(UserRole.admin, "admin1", company="1027700132195")
    other_user = _make_user(UserRole.executor, "other", company="1027700067174")
    session.add(admin)
    session.add(other_user)

    app = _make_client(session, admin)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get("/users")

    app.dependency_overrides.clear()
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["username"] == "admin1"
