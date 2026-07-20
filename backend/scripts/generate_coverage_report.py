#!/usr/bin/env python3
"""Generate coverage report for DocFlow AI backend."""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path


def run_tests_with_coverage() -> int:
    backend_dir = Path(__file__).resolve().parent.parent
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "--cov=app", "--cov-report=term-missing",
         "--cov-report=html:htmlcov", "--cov-report=xml:coverage.xml", "-v"],
        cwd=str(backend_dir),
    )
    return result.returncode


def parse_coverage_xml(xml_path: Path) -> dict[str, dict[str, float]]:
    import xml.etree.ElementTree as ET

    tree = ET.parse(xml_path)
    root = tree.getroot()

    packages: dict[str, dict[str, float]] = {}
    for pkg in root.findall(".//package"):
        pkg_name = pkg.get("name", "")
        for cls in pkg.findall(".//class"):
            cls_name = cls.get("filename", "")
            line_rate = float(cls.get("line-rate", "0"))
            packages.setdefault(pkg_name, {})[cls_name] = line_rate * 100
    return packages


def parse_coverage_html(html_dir: Path) -> list[dict]:
    index_file = html_dir / "index.html"
    if not index_file.exists():
        return []
    content = index_file.read_text(encoding="utf-8")
    rows = []
    pattern = re.compile(
        r'<td class="coverName"><a href="([^"]+)">([^<]+)</a></td>\s*'
        r'<td class="coverPer">&nbsp;([\d.]+)%</td>',
        re.MULTILINE,
    )
    for m in pattern.finditer(content):
        rows.append({"file": m.group(2), "coverage": float(m.group(3))})
    return rows


def generate_markdown_report(backend_dir: Path, coverage_data: list[dict], overall_pct: float) -> str:
    lines = [
        "# Отчёт о покрытии кода — Backend (Python)",
        "",
        f"**Общее покрытие: {overall_pct:.1f}%**",
        "",
        "## Покрытие по файлам",
        "",
        "| Файл | Покрытие (%) |",
        "|------|-------------|",
    ]

    for row in sorted(coverage_data, key=lambda r: r["coverage"]):
        lines.append(f"| `{row['file']}` | {row['coverage']:.1f} |")

    lines += [
        "",
        "## Методы",
        "",
        "- `pytest-cov` на базе `coverage.py`",
        "- Покрытие измеряется по строкам кода (line coverage)",
        "- Отчёт сформирован автоматически скриптом `scripts/generate_coverage_report.py`",
        "",
        "## Файлы отчётов",
        "",
        "| Файл | Формат | Назначение |",
        "|------|--------|-----------|",
        "| `coverage.xml` | XML | Интеграция с CI/CD |",
        "| `htmlcov/index.html` | HTML | Визуальный просмотр |",
        "| `coverage_report.md` | Markdown | Вставка в отчёт курсовой |",
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    backend_dir = Path(__file__).resolve().parent.parent
    xml_path = backend_dir / "coverage.xml"
    html_dir = backend_dir / "htmlcov"
    md_path = backend_dir / "coverage_report.md"

    print("[1/4] Running tests with coverage...")
    rc = run_tests_with_coverage()
    if rc != 0:
        print(f"WARNING: pytest exited with code {rc}")

    print("[2/4] Parsing coverage.xml...")
    if not xml_path.exists():
        print(f"ERROR: {xml_path} not found. Coverage report not generated.")
        sys.exit(1)

    try:
        packages = parse_coverage_xml(xml_path)
    except Exception as e:
        print(f"ERROR parsing XML: {e}")
        sys.exit(1)

    coverage_data = []
    for pkg_name, classes in packages.items():
        for cls_file, pct in classes.items():
            display = cls_file
            if display.startswith("app/"):
                display = display
            coverage_data.append({"file": display, "coverage": pct})

    overall_pct = 0.0
    total_lines = 0
    covered_lines = 0
    try:
        import xml.etree.ElementTree as ET
        tree = ET.parse(xml_path)
        root = tree.getroot()
        overall_pct = float(root.get("line-rate", "0")) * 100
    except Exception:
        pass

    print(f"[3/4] Overall coverage: {overall_pct:.1f}%")
    print(f"       Files tracked: {len(coverage_data)}")

    print("[4/4] Generating coverage_report.md...")
    md_content = generate_markdown_report(backend_dir, coverage_data, overall_pct)
    md_path.write_text(md_content, encoding="utf-8")

    print(f"\nDone! Files generated:")
    print(f"  - {md_path}")
    print(f"  - {html_dir / 'index.html'}")
    print(f"  - {xml_path}")


if __name__ == "__main__":
    main()
