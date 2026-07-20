# Performance Testing — DocFlow AI

## Быстрый старт

```powershell
cd backend

# Все тесты сразу
.\performance_tests\run_all_tests.ps1

# Или по отдельности
python performance_tests/api_benchmark.py
python performance_tests/load_test.py --users 50 --duration 60
python performance_tests/resource_monitor.py --duration 120
python performance_tests/generate_report.py
```

## Зависимости

```bash
pip install httpx psutil
```

## Результаты

| Файл | Описание |
|------|----------|
| `api_benchmark_results.json` | Замеры времени отклика API |
| `load_test_results.json` | Результаты нагрузочного тестирования |
| `resource_usage.json` | Мониторинг CPU/памяти контейнеров |
| `PERFORMANCE_REPORT.md` | Итоговый Markdown-отчёт |

## Настройка

### API Benchmark

Замеряет каждый эндпоинт 10 раз и выводит min/max/mean/median/stdev/p95.

### Load Test

```powershell
python performance_tests/load_test.py --users 50 --duration 60
```

- `--users` — количество одновременных пользователей (по умолчанию 10)
- `--duration` — длительность теста в секундах (по умолчанию 60)

Сценарии поведения пользователя:
- 60% — просмотр списка документов
- 20% — просмотр деталей документа
- 10% — загрузка файла
- 10% — просмотр уведомлений

### Resource Monitor

```powershell
python performance_tests/resource_monitor.py --duration 120 --interval 5
```

Мониторит CPU% и память контейнеров: `docflow-backend`, `docflow-agent`, `docflow-postgres`.
