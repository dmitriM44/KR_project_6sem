#!/usr/bin/env bash
# Generate coverage report for DocFlow AI Go agent (bash)
set -euo pipefail
cd "$(dirname "$0")/.."

echo "[1/4] Running go test with coverage..."
go test -v -coverprofile=coverage.out ./... || true

echo "[2/4] Parsing coverage profile..."
total_stmts=0
total_covered=0
declare -A file_stmts
declare -A file_covered

while IFS= read -r line; do
    if [[ "$line" =~ ^([^:]+):([0-9]+)\.([0-9]+),([0-9]+)\.([0-9]+)[[:space:]]+([0-9]+)[[:space:]]+([0-9]+)$ ]]; then
        file="${BASH_REMATCH[1]}"
        covered="${BASH_REMATCH[6]}"
        stmts="${BASH_REMATCH[7]}"
        file_stmts[$file]=$(( ${file_stmts[$file]:-0} + stmts ))
        file_covered[$file]=$(( ${file_covered[$file]:-0} + covered ))
        total_stmts=$(( total_stmts + stmts ))
        total_covered=$(( total_covered + covered ))
    fi
done < coverage.out

if [ "$total_stmts" -gt 0 ]; then
    overall_pct=$(awk "BEGIN { printf \"%.1f\", $total_covered/$total_stmts*100 }")
else
    overall_pct="0.0"
fi

echo "[3/4] Generating HTML report..."
go tool cover -html=coverage.out -o coverage.html

echo "[4/4] Generating coverage_report.md..."
cat > coverage_report.md << EOF
# Отчёт о покрытии кода — Go Agent

**Общее покрытие: ${overall_pct}%** (${total_covered}/${total_stmts} строк)

## Покрытие по файлам

| Файл | Строк | Покрыто | Покрытие (%) |
|------|-------|---------|-------------|
EOF

for file in $(echo "${!file_stmts[@]}" | tr ' ' '\n' | sort); do
    s=${file_stmts[$file]}
    c=${file_covered[$file]}
    pct=$(awk "BEGIN { printf \"%.1f\", $c/$s*100 }")
    echo "| \`$file\` | $s | $c | ${pct}% |" >> coverage_report.md
done

cat >> coverage_report.md << EOF

## Файлы отчётов

| Файл | Формат | Назначение |
|------|--------|-----------|
| \`coverage.out\` | Go profile | Исходные данные |
| \`coverage.html\` | HTML | Визуальный просмотр |
| \`coverage_report.md\` | Markdown | Вставка в отчёт |
EOF

echo ""
echo "Done! Files generated:"
echo "  - coverage_report.md"
echo "  - coverage.html"
echo "  - coverage.out"
echo ""
echo "Overall coverage: ${overall_pct}% (${total_covered}/${total_stmts} statements)"
