# file: backend/tests/integration/conftest.py
from __future__ import annotations

import asyncio
import os
import uuid
from typing import AsyncGenerator

import httpx
import pytest
import pytest_asyncio


BASE_URL = os.getenv("BASE_URL", "http://localhost:8000")

COMPANY_A_OGRN = os.getenv("COMPANY_A_OGRN", "1027700132195")
COMPANY_B_OGRN = os.getenv("COMPANY_B_OGRN", "1027700067174")

CREDENTIALS = {
    "admin":      {"username": "admin",    "password": "admin123"},
    "operator":   {"username": "operator", "password": "operator123"},
    "executor":   {"username": "executor", "password": "executor123"},
    "executor2":  {"username": "executor2","password": "executor123"},
}


async def _login(client: httpx.AsyncClient, company_ogrn: str, username: str, password: str) -> str:
    resp = await client.post("/auth/login", json={
        "company_ogrn": company_ogrn,
        "username": username,
        "password": password,
    })
    resp.raise_for_status()
    return resp.json()["access_token"]


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _make_client(token: str) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url=BASE_URL,
        headers=_auth_header(token),
        timeout=30.0,
    )


@pytest_asyncio.fixture
async def client() -> AsyncGenerator[httpx.AsyncClient, None]:
    """Unauthenticated client for health/login checks."""
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=30.0) as c:
        yield c


@pytest_asyncio.fixture
async def admin_client() -> AsyncGenerator[httpx.AsyncClient, None]:
    """Client authenticated as admin of company A."""
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=30.0) as raw:
        token = await _login(raw, COMPANY_A_OGRN, CREDENTIALS["admin"]["username"], CREDENTIALS["admin"]["password"])
    cl = _make_client(token)
    yield cl
    await cl.aclose()


@pytest_asyncio.fixture
async def operator_client() -> AsyncGenerator[httpx.AsyncClient, None]:
    """Client authenticated as operator of company A."""
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=30.0) as raw:
        token = await _login(raw, COMPANY_A_OGRN, CREDENTIALS["operator"]["username"], CREDENTIALS["operator"]["password"])
    cl = _make_client(token)
    yield cl
    await cl.aclose()


@pytest_asyncio.fixture
async def executor_client() -> AsyncGenerator[httpx.AsyncClient, None]:
    """Client authenticated as executor (Главный бухгалтер) of company A."""
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=30.0) as raw:
        token = await _login(raw, COMPANY_A_OGRN, CREDENTIALS["executor"]["username"], CREDENTIALS["executor"]["password"])
    cl = _make_client(token)
    yield cl
    await cl.aclose()


@pytest_asyncio.fixture
async def executor2_client() -> AsyncGenerator[httpx.AsyncClient, None]:
    """Client authenticated as executor2 (Юрист) of company A."""
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=30.0) as raw:
        token = await _login(raw, COMPANY_A_OGRN, CREDENTIALS["executor2"]["username"], CREDENTIALS["executor2"]["password"])
    cl = _make_client(token)
    yield cl
    await cl.aclose()


@pytest_asyncio.fixture
async def admin_client_company_b() -> AsyncGenerator[httpx.AsyncClient, None]:
    """Client authenticated as admin of company B."""
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=30.0) as raw:
        token = await _login(raw, COMPANY_B_OGRN, CREDENTIALS["admin"]["username"], CREDENTIALS["admin"]["password"])
    cl = _make_client(token)
    yield cl
    await cl.aclose()


@pytest.fixture
def sample_text_content() -> str:
    """Plain text mimicking a Russian invoice for the Go classifier."""
    return (
        "Счёт-фактура №123 от 01.07.2026\n"
        "Поставщик: ООО Ромашка\n"
        "Покупатель: ООО Солнышко\n"
        "НДС 20%, сумма 100 000 рублей\n"
    )


@pytest_asyncio.fixture
async def uploaded_doc_id(
    admin_client: httpx.AsyncClient,
    sample_text_content: str,
) -> AsyncGenerator[str, None]:
    """Upload a .txt document and yield its id, then delete on teardown."""
    filename = f"integration_test_{uuid.uuid4().hex[:8]}.txt"
    files = {"file": (filename, sample_text_content.encode(), "text/plain")}
    resp = await admin_client.post("/documents", files=files)
    resp.raise_for_status()
    doc_id = resp.json()["id"]
    yield doc_id
    # Teardown: best-effort delete (ignore errors)
    await admin_client.delete(f"/documents/{doc_id}")


async def wait_for_status(
    client: httpx.AsyncClient,
    doc_id: str,
    expected_status: str,
    timeout: float = 10.0,
    interval: float = 1.0,
) -> dict:
    """Poll document until status matches or timeout."""
    elapsed = 0.0
    while elapsed < timeout:
        resp = await client.get(f"/documents/{doc_id}")
        if resp.status_code == 200:
            data = resp.json()
            if data.get("status") == expected_status:
                return data
        await asyncio.sleep(interval)
        elapsed += interval
    raise TimeoutError(
        f"Document {doc_id} did not reach status '{expected_status}' within {timeout}s"
    )


async def delete_doc(client: httpx.AsyncClient, doc_id: str):
    """Best-effort document deletion."""
    await client.delete(f"/documents/{doc_id}")
