#!/usr/bin/env python3
"""Resource monitor: tracks CPU/memory of Docker containers and host."""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

RESULTS_PATH = Path(__file__).parent / "resource_usage.json"

CONTAINERS = ["docflow-backend", "docflow-agent", "docflow-postgres"]


def _run(cmd: list[str]) -> str | None:
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        return result.stdout.strip() if result.returncode == 0 else None
    except Exception:
        return None


def get_container_stats_docker_stats(container: str) -> dict | None:
    """Use 'docker stats --no-stream' for quick snapshot."""
    out = _run([
        "docker", "stats", "--no-stream",
        "--format", "{{.CPUPerc}}|{{.MemUsage}}|{{.MemPerc}}",
        container,
    ])
    if not out:
        return None

    parts = out.split("|")
    if len(parts) < 3:
        return None

    try:
        cpu_str = parts[0].strip().rstrip("%")
        mem_parts = parts[1].strip().split(" / ")
        mem_used = _parse_mem(mem_parts[0])
        mem_limit = _parse_mem(mem_parts[1]) if len(mem_parts) > 1 else 0
        mem_perc = float(parts[2].strip().rstrip("%"))
        return {
            "cpu_percent": float(cpu_str),
            "memory_mb": round(mem_used, 1),
            "memory_limit_mb": round(mem_limit, 1),
            "memory_percent": round(mem_perc, 1),
        }
    except (ValueError, IndexError):
        return None


def _parse_mem(s: str) -> float:
    """Parse docker memory string like '123.4MiB' or '1.2GiB' to MB."""
    s = s.strip()
    if s.endswith("GiB"):
        return float(s[:-3]) * 1024
    if s.endswith("MiB"):
        return float(s[:-3])
    if s.endswith("KiB"):
        return float(s[:-3]) / 1024
    if s.endswith("B"):
        return float(s[:-1]) / (1024 * 1024)
    return 0


def get_host_stats() -> dict:
    """Fallback: basic host stats without psutil."""
    try:
        import psutil
        cpu = psutil.cpu_percent(interval=0.5)
        mem = psutil.virtual_memory()
        return {
            "cpu_percent": round(cpu, 1),
            "memory_percent": round(mem.percent, 1),
            "memory_used_mb": round(mem.used / (1024 * 1024), 1),
            "memory_total_mb": round(mem.total / (1024 * 1024), 1),
        }
    except ImportError:
        # Fallback: use docker stats for host-level approximation
        return {"cpu_percent": 0, "memory_percent": 0, "memory_used_mb": 0, "memory_total_mb": 0}


async def run_monitoring(duration_sec: int = 120, interval_sec: int = 5) -> dict:
    log.info("Starting resource monitoring: %d sec, interval %d sec", duration_sec, interval_sec)

    container_data: dict[str, list[dict]] = {c: [] for c in CONTAINERS}
    host_cpu: list[float] = []
    host_mem: list[float] = []

    start = time.time()
    iterations = 0

    while time.time() - start < duration_sec:
        ts = datetime.now(timezone.utc).isoformat()

        for container in CONTAINERS:
            stats = get_container_stats_docker_stats(container)
            if stats:
                stats["timestamp"] = ts
                container_data[container].append(stats)
                log.info(
                    "  %-20s CPU: %5.1f%%  Mem: %6.1f MB",
                    container, stats["cpu_percent"], stats["memory_mb"],
                )

        host = get_host_stats()
        host_cpu.append(host["cpu_percent"])
        host_mem.append(host["memory_percent"])
        iterations += 1

        remaining = duration_sec - (time.time() - start)
        if remaining > interval_sec:
            await asyncio.sleep(interval_sec)

    result = {
        "duration_sec": int(time.time() - start),
        "interval_sec": interval_sec,
        "iterations": iterations,
        "containers": container_data,
        "host": {
            "cpu_percent": host_cpu,
            "memory_percent": host_mem,
        },
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

    return result


def print_summary(data: dict):
    print("\n" + "=" * 72)
    print(f"{'Container':<22} {'Avg CPU%':>9} {'Max CPU%':>9} {'Avg Mem(MB)':>11} {'Max Mem(MB)':>11}")
    print("-" * 72)

    for name, samples in data.get("containers", {}).items():
        if not samples:
            print(f"{name:<22} {'N/A':>9}")
            continue
        cpus = [s["cpu_percent"] for s in samples]
        mems = [s["memory_mb"] for s in samples]
        print(
            f"{name:<22} {sum(cpus)/len(cpus):>9.1f} {max(cpus):>9.1f} "
            f"{sum(mems)/len(mems):>11.1f} {max(mems):>11.1f}"
        )

    host_cpu = data.get("host", {}).get("cpu_percent", [])
    host_mem = data.get("host", {}).get("memory_percent", [])
    if host_cpu:
        print("-" * 72)
        print(
            f"{'HOST':<22} {sum(host_cpu)/len(host_cpu):>9.1f} {max(host_cpu):>9.1f} "
            f"{'':>11} {'':>11}"
        )
    print("=" * 72)


async def main():
    parser = argparse.ArgumentParser(description="DocFlow AI Resource Monitor")
    parser.add_argument("--duration", type=int, default=60, help="Monitoring duration (sec)")
    parser.add_argument("--interval", type=int, default=5, help="Sampling interval (sec)")
    args = parser.parse_args()

    result = await run_monitoring(args.duration, args.interval)

    print_summary(result)

    RESULTS_PATH.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    log.info("Results saved to %s", RESULTS_PATH)


if __name__ == "__main__":
    asyncio.run(main())
