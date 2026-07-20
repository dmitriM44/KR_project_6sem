#!/usr/bin/env python3
"""Load test: simulates concurrent users hitting the API."""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import random
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import httpx

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

BASE_URL = "http://localhost:8000"
RESULTS_PATH = Path(__file__).parent / "load_test_results.json"


class UserStats:
    def __init__(self, user_id: int):
        self.user_id = user_id
        self.total_requests = 0
        self.successful = 0
        self.failed = 0
        self.response_times: list[float] = []

    def record(self, success: bool, elapsed_ms: float):
        self.total_requests += 1
        if success:
            self.successful += 1
        else:
            self.failed += 1
        self.response_times.append(elapsed_ms)

    def avg_response_time(self) -> float:
        return statistics.mean(self.response_times) if self.response_times else 0


import statistics


class LoadTester:
    def __init__(self, base_url: str, num_users: int):
        self.base_url = base_url
        self.num_users = num_users
        self.doc_ids: list[str] = []

    async def _get_doc_ids(self):
        """Fetch some document IDs for random access."""
        try:
            async with httpx.AsyncClient(base_url=self.base_url, timeout=30.0) as c:
                r = await c.post("/auth/login", json={
                    "company_ogrn": "1027700132195", "username": "admin", "password": "admin123",
                })
                token = r.json()["access_token"]
                r = await c.get("/documents", params={"per_page": 100},
                                headers={"Authorization": f"Bearer {token}"})
                self.doc_ids = [d["id"] for d in r.json().get("items", [])]
        except Exception:
            pass

    async def simulate_user(self, user_id: int, duration_sec: float) -> UserStats:
        stats = UserStats(user_id)
        rng = random.Random(user_id)
        end_time = time.time() + duration_sec

        try:
            async with httpx.AsyncClient(base_url=self.base_url, timeout=30.0) as client:
                # Login
                r = await client.post("/auth/login", json={
                    "company_ogrn": "1027700132195",
                    "username": "admin",
                    "password": "admin123",
                })
                if r.status_code != 200:
                    return stats
                token = r.json()["access_token"]
                headers = {"Authorization": f"Bearer {token}"}

                while time.time() < end_time:
                    roll = rng.random()
                    start = time.perf_counter()
                    success = True
                    try:
                        if roll < 0.60:
                            # List documents
                            r = await client.get("/documents", params={"page": 1, "per_page": 20}, headers=headers)
                            r.raise_for_status()
                        elif roll < 0.80:
                            # Get random doc detail
                            if self.doc_ids:
                                doc_id = rng.choice(self.doc_ids)
                                r = await client.get(f"/documents/{doc_id}", headers=headers)
                                # 404 is ok (doc might not belong to this user)
                            else:
                                r = await client.get("/documents", params={"per_page": 1}, headers=headers)
                        elif roll < 0.90:
                            # Upload
                            content = f"Load test doc {user_id}-{uuid.uuid4().hex[:6]}\n".encode() * 10
                            files = {"file": (f"load_{uuid.uuid4().hex[:6]}.txt", content, "text/plain")}
                            r = await client.post("/documents", files=files, headers=headers)
                            r.raise_for_status()
                            # Track new doc_id
                            if r.status_code == 200:
                                new_id = r.json().get("id")
                                if new_id:
                                    self.doc_ids.append(new_id)
                        else:
                            # Get notifications
                            r = await client.get("/notifications", params={"per_page": 10}, headers=headers)
                            r.raise_for_status()
                    except Exception:
                        success = False

                    elapsed = (time.perf_counter() - start) * 1000
                    stats.record(success, elapsed)
                    await asyncio.sleep(rng.uniform(0.5, 2.0))

        except Exception as e:
            log.warning("User %d fatal error: %s", user_id, e)

        return stats


async def run_load_test(num_users: int, duration_sec: float, base_url: str = BASE_URL) -> dict:
    log.info("Starting load test: %d users, %d seconds", num_users, int(duration_sec))

    tester = LoadTester(base_url, num_users)
    await tester._get_doc_ids()

    start_time = time.time()
    tasks = [tester.simulate_user(i, duration_sec) for i in range(num_users)]
    all_stats: list[UserStats] = await asyncio.gather(*tasks)
    elapsed = time.time() - start_time

    total_requests = sum(s.total_requests for s in all_stats)
    total_success = sum(s.successful for s in all_stats)
    total_failed = sum(s.failed for s in all_stats)
    all_times = [t for s in all_stats for t in s.response_times]

    rps = total_requests / elapsed if elapsed > 0 else 0
    success_rate = (total_success / total_requests * 100) if total_requests > 0 else 0
    avg_rt = statistics.mean(all_times) if all_times else 0
    p95 = sorted(all_times)[int(len(all_times) * 0.95)] if len(all_times) >= 2 else avg_rt
    p99 = sorted(all_times)[int(len(all_times) * 0.99)] if len(all_times) >= 2 else avg_rt

    result = {
        "num_users": num_users,
        "duration_sec": int(elapsed),
        "total_requests": total_requests,
        "successful_requests": total_success,
        "failed_requests": total_failed,
        "requests_per_second": round(rps, 2),
        "success_rate": round(success_rate, 1),
        "avg_response_time_ms": round(avg_rt, 1),
        "p95_response_time_ms": round(p95, 1),
        "p99_response_time_ms": round(p99, 1),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

    log.info(
        "  Results: %d requests, %.1f RPS, %.1f%% success, avg %.1fms",
        total_requests, rps, success_rate, avg_rt,
    )
    return result


async def main():
    parser = argparse.ArgumentParser(description="DocFlow AI Load Test")
    parser.add_argument("--users", type=int, default=10, help="Number of concurrent users")
    parser.add_argument("--duration", type=int, default=60, help="Duration in seconds")
    parser.add_argument("--url", default=BASE_URL, help="Backend URL")
    args = parser.parse_args()

    url = args.url

    # Check backend
    try:
        async with httpx.AsyncClient(base_url=url, timeout=5.0) as c:
            r = await c.get("/health")
            log.info("Backend healthy: %s", r.json())
    except Exception as e:
        log.error("Backend not reachable: %s", e)
        sys.exit(1)

    result = await run_load_test(args.users, args.duration, url)

    # Save
    existing = []
    if RESULTS_PATH.exists():
        try:
            existing = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
        except Exception:
            existing = []
    if not isinstance(existing, list):
        existing = [existing]
    existing.append(result)
    RESULTS_PATH.write_text(json.dumps(existing, indent=2, ensure_ascii=False), encoding="utf-8")
    log.info("Results saved to %s", RESULTS_PATH)


if __name__ == "__main__":
    asyncio.run(main())
