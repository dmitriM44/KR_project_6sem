#!/usr/bin/env python3
"""Generate INTEGRATION_REPORT.md from integration test results.

Usage:
    cd backend
    python tests/integration/report_generator.py
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

REPORT_PATH = Path(__file__).parent / "INTEGRATION_REPORT.md"
JSON_PATH = Path(__file__).parent / "integration_results.json"

MODULE_MAP = {
    "test_01_health":       "Health checks",
    "test_02_happy_path":   "Happy path",
    "test_03_multitenancy": "Multi-tenancy",
    "test_04_rbac":         "RBAC",
    "test_05_resilience":   "Resilience",
}

MODULE_DESCRIPTIONS = {
    "test_01_health": "Проверка доступности всех сервисов и работоспособности авторизации (5 тестов).",
    "test_02_happy_path": "Полный цикл обработки документа: загрузка → классификация Go-агентом → назначение исполнителя → подписание → проверка истории и уведомлений.",
    "test_03_multitenancy": "Проверка изоляции данных между компаниями: документы, детали, пользователи, уведомления.",
    "test_04_rbac": "Проверка ролевой модели: ограничения по ролям для удаления, переназначения, смены статуса, подписания.",
    "test_05_resilience": "Проверка каскадного удаления, скачивания файлов, пагинации и фильтрации по статусу.",
}


def run_tests() -> dict:
    """Run pytest and collect JSON report."""
    cmd = [
        sys.executable, "-m", "pytest",
        "-c", "pytest_integration.ini",
        "-v", "--tb=short",
        f"--json-report",
        f"--json-report-file={JSON_PATH}",
        str(Path(__file__).parent),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, cwd=str(Path(__file__).parent.parent))
    return {"returncode": result.returncode, "stdout": result.stdout, "stderr": result.stderr}


def load_results() -> dict:
    """Load JSON report produced by pytest-json-report."""
    with open(JSON_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def build_report(data: dict) -> str:
    """Build Markdown report from JSON test data."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    tests = data.get("tests", [])
    summary = data.get("summary", {})

    total = summary.get("total", len(tests))
    passed = summary.get("passed", 0)
    failed = summary.get("failed", 0)
    skipped = summary.get("skipped", 0)

    lines = [
        f"# Отчёт об интеграционном тестировании DocFlow AI",
        "",
        f"**Дата:** {now}",
        f"**Окружение:** Docker Compose (5 сервисов)",
        f"**Backend URL:** http://localhost:8000",
        "",
        "---",
        "",
        "## Сводка результатов",
        "",
        "| Модуль | Тестов | Пройдено | Провалено | Статус |",
        "|--------|--------|----------|-----------|--------|",
    ]

    # Group by module
    modules: dict[str, list[dict]] = {}
    for t in tests:
        mod_name = t["nodeid"].split("::")[0].split("/")[-1].replace(".py", "")
        modules.setdefault(mod_name, []).append(t)

    for mod_key in ["test_01_health", "test_02_happy_path", "test_03_multitenancy", "test_04_rbac", "test_05_resilience"]:
        mod_tests = modules.get(mod_key, [])
        mod_total = len(mod_tests)
        mod_passed = sum(1 for t in mod_tests if t["outcome"] == "passed")
        mod_failed = sum(1 for t in mod_tests if t["outcome"] == "failed")
        status = "✅" if mod_failed == 0 else "❌"
        label = MODULE_MAP.get(mod_key, mod_key)
        lines.append(f"| {label} | {mod_total} | {mod_passed} | {mod_failed} | {status} |")

    overall_status = "✅" if failed == 0 else "❌"
    lines.append(f"| **ИТОГО** | **{total}** | **{passed}** | **{failed}** | **{overall_status}** |")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## Детализация по сценариям")
    lines.append("")

    for mod_key in ["test_01_health", "test_02_happy_path", "test_03_multitenancy", "test_04_rbac", "test_05_resilience"]:
        mod_tests = modules.get(mod_key, [])
        mod_total = len(mod_tests)
        mod_passed = sum(1 for t in mod_tests if t["outcome"] == "passed")
        mod_failed = sum(1 for t in mod_tests if t["outcome"] == "failed")
        label = MODULE_MAP.get(mod_key, mod_key)
        desc = MODULE_DESCRIPTIONS.get(mod_key, "")
        total_duration = sum(t.get("duration", 0) for t in mod_tests)
        status_text = "✅ Пройден" if mod_failed == 0 else f"❌ Провалено {mod_failed} тест(ов)"

        lines.append(f"### Сценарий {mod_key.split('_')[1]}: {label}")
        lines.append(f"- **Описание:** {desc}")
        lines.append(f"- **Результат:** {status_text}")
        lines.append(f"- **Тестов:** {mod_total} (пройдено: {mod_passed})")
        lines.append(f"- **Время выполнения:** {total_duration:.2f} сек")
        lines.append("")

        for t in mod_tests:
            tc_status = "✅" if t["outcome"] == "passed" else "❌"
            tc_name = t["nodeid"].split("::")[-1]
            tc_dur = t.get("duration", 0)
            lines.append(f"  - {tc_status} `{tc_name}` ({tc_dur:.2f}с)")

        lines.append("")

    lines.append("---")
    lines.append("")
    lines.append("## Выводы")
    lines.append("")

    if failed == 0:
        lines.append("Все интеграционные тесты пройдены успешно. Система DocFlow AI корректно работает:")
        lines.append("- Все микросервисы доступны и взаимодействуют друг с другом")
        lines.append("- Полный цикл обработки документа (загрузка → классификация → подписание) работает")
        lines.append("- Мульти-тенантность обеспечивает изоляцию данных между компаниями")
        lines.append("- Ролевая модель RBAC корректно ограничивает доступ")
        lines.append("- Каскадное удаление работает без нарушения ссылочной целостности")
    else:
        lines.append(f"Обнаружено {failed} непройденных тестов. Требуется анализ и исправление.")
        for t in tests:
            if t["outcome"] == "failed":
                tc_name = t["nodeid"].split("::")[-1]
                lines.append(f"- `{tc_name}`: {t.get('call', {}).get('longrepr', 'N/A')[:200]}")

    lines.append("")
    lines.append("---")
    lines.append(f"*Отчёт сгенерирован автоматически {now}*")
    lines.append("")

    return "\n".join(lines)


def main():
    print("Running integration tests...")
    run_tests()

    if not JSON_PATH.exists():
        print("ERROR: JSON report not found. Check that pytest-json-report is installed.")
        print("  pip install pytest-json-report")
        sys.exit(1)

    data = load_results()
    report = build_report(data)

    REPORT_PATH.write_text(report, encoding="utf-8")
    print(f"Report saved to {REPORT_PATH}")

    summary = data.get("summary", {})
    print(f"Results: {summary.get('passed', 0)} passed, {summary.get('failed', 0)} failed, {summary.get('total', 0)} total")


if __name__ == "__main__":
    main()
