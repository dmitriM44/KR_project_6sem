<div align="center">

# DocFlow AI

### Система документооборота с ИИ-классификацией

![Build](https://img.shields.io/badge/build-passing-brightgreen)
![Python Tests](https://img.shields.io/badge/python%20tests-4%20passed-brightgreen)
![Go Tests](https://img.shields.io/badge/go%20tests-7%20passed-brightgreen)
![License](https://img.shields.io/badge/license-MIT-blue)
![Version](https://img.shields.io/badge/version-0.1.0--demo-blue)

</div>

---

## Архитектура

```mermaid
flowchart TB
    Client["Клиент<br/>curl / UI"]
    Backend["Python Backend<br/>FastAPI · port 8000"]
    GoAgent["Go Agent<br/>Gin · port 8080"]
    NATS["NATS Message Broker<br/>JetStream · :4222"]
    PostgreSQL["PostgreSQL 16<br/>port 5432"]
    PythonWorker["Python Worker<br/>NATS Subscribe"]

    Client -- "POST /upload<br/>GET /documents" --> Backend
    Backend -- "INSERT INTO documents<br/>NATS Publish" --> PostgreSQL
    Backend -- "document.uploaded<br/>docs.process" --> NATS
    NATS -- "document.uploaded<br/>docs.process" --> GoAgent
    GoAgent -- "simulateOCR → classify<br/>NATS Publish" --> NATS
    NATS -- "document.processed<br/>docs.classified" --> PythonWorker
    PythonWorker -- "UPDATE documents<br/>SET status='classified'" --> PostgreSQL
```

## Стек технологий

| Компонент | Технологии |
|-----------|-----------|
| **Backend** | Python 3.11, FastAPI, Pydantic V2, SQLAlchemy 2.0 (async), asyncpg |
| **Агенты** | Go 1.26, Gin, nats.go, goroutines/channels |
| **Message Broker** | NATS 2.10 (Alpine) с JetStream |
| **База данных** | PostgreSQL 16 (Alpine) |
| **Frontend** | Tailwind CSS, vanilla JavaScript |
| **Контейнеризация** | Docker, Docker Compose |

## Быстрый старт

```bash
# Клонировать и запустить
git clone <repo-url> && cd docflow-ai
docker compose up --build -d

# Проверить health
curl http://localhost:8000/health
curl http://localhost:8080/health

# Загрузить документ
echo "This is an invoice for payment #12345" > test.txt
curl -X POST http://localhost:8000/upload -F "file=@test.txt"

# Проверить результат (через 2-3 сек)
curl http://localhost:8000/documents/1

# Запустить тесты
cd backend && pip install -r requirements.txt && pytest -v
cd go-agents && go test -v ./...
```

### UI

Откройте **http://localhost:8000** в браузере для доступа к веб-интерфейсу.

## Демонстрация

1. Откройте **http://localhost:8000** — отобразится список документов (пока пустой)
2. Нажмите **«Выберите файл»** и загрузите текстовый документ (например, `.txt` файл со словами `invoice` или `contract`)
3. Нажмите **«Загрузить»** — документ появится в таблице со статусом `pending` (серый бейдж)
4. Через 2-3 секунды статус автоматически обновится на **`classified`** (зелёный бейдж), появится определённый тип документа и исполнитель
5. Таблица обновляется автоматически каждые 3 секунды

### Примеры документов для тестирования

| Содержимое | Ожидаемый тип | Исполнитель |
|-----------|--------------|-------------|
| `"This is an invoice for payment"` | invoice | accounting@company.com |
| `"Contract agreement between parties"` | contract | legal@company.com |
| `"Quarterly report summary"` | report | management@company.com |
| Случайный текст | other | general@company.com |

## API Endpoints

| Метод | Путь | Описание |
|-------|------|----------|
| `GET` | `/` | Веб-интерфейс (UI) |
| `GET` | `/health` | Health-check (статус, NATS, версия) |
| `POST` | `/upload` | Загрузка файла (multipart/form-data) |
| `GET` | `/documents` | Список всех документов |
| `GET` | `/documents/{id}` | Детали документа по ID |

## Тесты

```bash
# Python — 4 теста
cd backend && pytest -v

# Go — 7 тестов
cd go-agents && go test -v ./...
```

## PROMPT_LOG

Учёт всех обращений к AI-ассистентам ведётся в [PROMPT_LOG.md](PROMPT_LOG.md).
