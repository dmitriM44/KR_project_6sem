# file: backend/tests/integration/test_01_health.py
"""Scenario 1 — Health checks & authentication."""
from __future__ import annotations

import httpx
import pytest


pytestmark = pytest.mark.asyncio


async def test_backend_health(client: httpx.AsyncClient):
    """GET /health returns service info."""
    resp = await client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["service"] == "backend"
    assert "nats" in body
    assert "version" in body


async def test_auth_login_success(client: httpx.AsyncClient):
    """POST /auth/login with valid credentials returns JWT."""
    resp = await client.post("/auth/login", json={
        "company_ogrn": "1027700132195",
        "username": "admin",
        "password": "admin123",
    })
    assert resp.status_code == 200
    body = resp.json()
    assert "access_token" in body
    assert body["token_type"] == "bearer"


async def test_auth_login_wrong_password(client: httpx.AsyncClient):
    """POST /auth/login with wrong password returns 401."""
    resp = await client.post("/auth/login", json={
        "company_ogrn": "1027700132195",
        "username": "admin",
        "password": "wrongpassword",
    })
    assert resp.status_code == 401


async def test_auth_login_nonexistent_company(client: httpx.AsyncClient):
    """POST /auth/login with unknown OGRN returns 401."""
    resp = await client.post("/auth/login", json={
        "company_ogrn": "0000000000000",
        "username": "admin",
        "password": "admin123",
    })
    assert resp.status_code == 401


async def test_auth_me(client: httpx.AsyncClient, admin_client: httpx.AsyncClient):
    """GET /auth/me with valid token returns user data."""
    resp = await admin_client.get("/auth/me")
    assert resp.status_code == 200
    body = resp.json()
    assert body["username"] == "admin"
    assert body["role"] == "admin"
    assert body["company_ogrn"] == "1027700132195"
    assert "id" in body
    assert "full_name" in body
    assert "position" in body
