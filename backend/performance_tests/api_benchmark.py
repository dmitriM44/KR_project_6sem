#!/usr/bin/env python3
"""API benchmark: measures response time of all key endpoints."""
from __future__ import annotations

import asyncio
import json
import logging
import statistics
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import httpx

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

BASE_URL = "http://localhost:8000"
RESULTS_PATH = Path(__file__).parent / "api_benchmark_results.json"


class APIClient:
    def __init__(self, base_url: str):
        self.base_url = base_url
        self.token: str | None = None

    async def login(self, company_ogrn: str, username: str, password: str) -> str:
        async with httpx.AsyncClient(base_url=self.base_url, timeout=30.0) as c:
            r = await c.post("/auth/login", json={
                "company_ogrn": company_ogrn,
                "username": username,
                "password": password,
            })
            r.raise_for_status()
            self.token = r.json()["access_token"]
            return self.token

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}

    async def list_documents(self) -> httpx.Response:
        async with httpx.AsyncClient(base_url=self.base_url, timeout=30.0, headers=self._headers()) as c:
            return await c.get("/documents", params={"page": 1, "per_page": 20})

    async def get_document(self, doc_id: str) -> httpx.Response:
        async with httpx.AsyncClient(base_url=self.base_url, timeout=30.0, headers=self._headers()) as c:
            return await c.get(f"/documents/{doc_id}")

    async def get_notifications(self) -> httpx.Response:
        async with httpx.AsyncClient(base_url=self.base_url, timeout=30.0, headers=self._headers()) as c:
            return await c.get("/notifications", params={"page": 1, "per_page": 20})

    async def upload_document(self, content: bytes, filename: str) -> httpx.Response:
        async with httpx.AsyncClient(base_url=self.base_url, timeout=30.0, headers=self._headers()) as c:
            files = {"file": (filename, content, "text/plain")}
            return await c.post("/documents", files=files)

    async def get_health(self) -> httpx.Response:
        async with httpx.AsyncClient(base_url=self.base_url, timeout=30.0) as c:
            return await c.get("/health")


async def run_benchmark(name: str, func, iterations: int = 10) -> dict:
    times: list[float] = []
    errors = 0
    for i in range(iterations):
        try:
            start = time.perf_counter()
            await func()
            elapsed = (time.perf_counter() - start) * 1000
            times.append(elapsed)
        except Exception as e:
            errors += 1
            log.warning("  [%s] iteration %d failed: %s", name, i + 1, e)

    if not times:
        return {"endpoint": name, "error": "all iterations failed"}

    result = {
        "endpoint": name,
        "iterations": iterations,
        "errors": errors,
        "min_ms": round(min(times), 2),
        "max_ms": round(max(times), 2),
        "mean_ms": round(statistics.mean(times), 2),
        "median_ms": round(statistics.median(times), 2),
        "stdev_ms": round(statistics.stdev(times), 2) if len(times) > 1 else 0,
        "p95_ms": round(sorted(times)[int(len(times) * 0.95)], 2) if len(times) >= 2 else round(times[0], 2),
        "p99_ms": round(sorted(times)[int(len(times) * 0.99)], 2) if len(times) >= 2 else round(times[0], 2),
    }
    return result


def print_table(results: list[dict]):
    print("\n" + "=" * 80)
    print(f"{'Endpoint':<40} {'Min(ms)':>8} {'Max(ms)':>8} {'Mean(ms)':>9} {'Med(ms)':>8} {'StdDev':>8} {'P95':>8}")
    print("-" * 80)
    for r in results:
        if "error" in r:
            print(f"{r['endpoint']:<40} {'ERROR':>8}")
            continue
        print(
            f"{r['endpoint']:<40} {r['min_ms']:>8.1f} {r['max_ms']:>8.1f} "
            f"{r['mean_ms']:>9.1f} {r['median_ms']:>8.1f} {r['stdev_ms']:>8.1f} {r['p95_ms']:>8.1f}"
        )
    print("=" * 80)


async def main():
    log.info("Starting API benchmark against %s", BASE_URL)

    client = APIClient(BASE_URL)

    # Health check
    try:
        r = await client.get_health()
        log.info("Backend healthy: %s", r.json())
    except Exception as e:
        log.error("Backend not reachable: %s", e)
        sys.exit(1)

    # Login
    await client.login("1027700132195", "admin", "admin123")
    log.info("Logged in as admin")

    # Get a doc_id for detail tests
    r = await client.list_documents()
    docs = r.json().get("items", [])
    sample_doc_id = docs[0]["id"] if docs else None

    results: list[dict] = []

    # 1. Health
    log.info("Benchmarking GET /health ...")
    results.append(await run_benchmark("GET /health", client.get_health))

    # 2. List documents
    log.info("Benchmarking GET /documents ...")
    results.append(await run_benchmark("GET /documents (list)", client.list_documents))

    # 3. Get document detail
    if sample_doc_id:
        log.info("Benchmarking GET /documents/{id} ...")
        results.append(await run_benchmark("GET /documents/{id}", lambda: client.get_document(sample_doc_id)))

    # 4. Notifications
    log.info("Benchmarking GET /notifications ...")
    results.append(await run_benchmark("GET /notifications", client.get_notifications))

    # 5. Upload
    upload_content = ("Тестовый документ для бенчмарка\n" * 50).encode()
    log.info("Benchmarking POST /documents (upload) ...")
    results.append(await run_benchmark(
        "POST /documents (upload)",
        lambda: client.upload_document(upload_content, f"bench_{uuid.uuid4().hex[:6]}.txt"),
    ))

    print_table(results)

    # Save
    output = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "base_url": BASE_URL,
        "results": results,
    }
    RESULTS_PATH.write_text(json.dumps(output, indent=2, ensure_ascii=False), encoding="utf-8")
    log.info("Results saved to %s", RESULTS_PATH)


if __name__ == "__main__":
    asyncio.run(main())
