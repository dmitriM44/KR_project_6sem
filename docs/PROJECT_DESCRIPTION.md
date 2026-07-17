# DocFlow AI — Описание проекта

> **Версия:** 0.1.0-demo · **Дата:** Июль 2026 · **Статус:** MVP

---

## 1. Общая информация

**DocFlow AI** — MVP-демо системы документооборота с автоматической ИИ-классификацией.

**Цель проекта:**
Автоматическая обработка входящих документов: загрузка → распознавание (OCR) → классификация по типу (invoice / contract / report / other) → присвоение статуса `classified` с указанием типа, уверенности (confidence) и исходного текста (ocr_text).

**Ключевые особенности:**
- Микросервисная архитектура: Python (оркестратор) + Go (агенты обработки)
- Асинхронное взаимодействие через NATS Message Broker
- Персистентное хранение в PostgreSQL
- Контейнеризация всего стека через Docker Compose
- Полный цикл: upload → processing → classified, с обратной связью через API

---

## 2. Стек технологий

| Категория | Технологии |
|-----------|-----------|
| **Backend (Python)** | FastAPI, Uvicorn, Pydantic V2, pydantic-settings |
| **Агенты обработки (Go)** | Gin (HTTP), nats.go (NATS client), goroutines/channels |
| **Message Broker** | NATS 2.10 (Alpine) с JetStream |
| **База данных** | PostgreSQL 16 (Alpine), SQLAlchemy 2.0 (async), asyncpg |
| **Контейнеризация** | Docker, Docker Compose |
| **Тестирование (Python)** | pytest, pytest-asyncio, httpx (ASGI transport), unittest.mock |
| **Тестирование (Go)** | testing (stdlib) |
| **Frontend** | Планируется: HTMX + Tailwind CSS (пока не реализовано) |
| **AI/ML компоненты** | Пока rule-based классификация (ключевые слова). Tesseract OCR планируется |

---

## 3. Архитектура

### 3.1. High-Level Overview

```
┌─────────────────────────────────────────────────────────────┐
│                        Клиент (curl / UI)                    │
│                    POST /upload  ·  GET /documents           │
└──────────────────────────┬──────────────────────────────────┘
                           │
                           ▼
┌──────────────────────────────────────────────────────────────┐
│              Python Backend (FastAPI · port 8000)             │
│                                                              │
│  ┌──────────┐   ┌──────────┐   ┌─────────────────────────┐  │
│  │ /upload  │──▶│  DB ORM  │──▶│  NATS Publish            │  │
│  │ /docs    │   │ Postgres │   │  document.uploaded       │  │
│  │ /health  │   └──────────┘   │  docs.process            │  │
│  └──────────┘                   └────────────┬────────────┘  │
│                                              │               │
│  ┌──────────────────────────────────┐        │               │
│  │  Python Worker (NATS Subscribe)  │◀───────┘               │
│  │  document.processed /            │   (результат от Go)    │
│  │  docs.classified                 │                        │
│  │  → UPDATE documents SET ...      │                        │
│  └──────────────────────────────────┘                        │
└──────────────────────────────────────────────────────────────┘
                           │
                    NATS Message Broker
                    (JetStream · :4222)
                           │
                           ▼
┌──────────────────────────────────────────────────────────────┐
│              Go Agent (Gin · port 8080)                       │
│                                                              │
│  ┌──────────────────────┐    ┌───────────────────────────┐   │
│  │  NATS Subscribe       │    │  Worker Pool (3 горутины) │   │
│  │  document.uploaded    │───▶│  1. simulateOCR(file)    │   │
│  │  docs.process         │    │  2. classify(text, name)  │   │
│  └──────────────────────┘    │  3. Publish result        │   │
│                              └─────────────┬─────────────┘   │
│                                            │                 │
│  ┌──────────────────────┐                  │                 │
│  │  NATS Publish         │◀─────────────────┘                │
│  │  document.processed   │                                   │
│  │  docs.classified      │                                   │
│  └──────────────────────┘                                   │
└──────────────────────────────────────────────────────────────┘
                           │
                           ▼
┌──────────────────────────────────────────────────────────────┐
│              PostgreSQL 16 (port 5432)                        │
│              Таблица: documents (10 колонок)                  │
└──────────────────────────────────────────────────────────────┘
```

### 3.2. Flow документа (полный цикл)

```
1. POST /upload (файл)
   │
   ├─► Сохранение файла на диск (uploads/)
   ├─► INSERT INTO documents (status='pending')
   ├─► NATS Publish → "document.uploaded" {document_id, file_path}
   └─► NATS Publish → "docs.process"     {document_id, file_path}
       │
2. Go Agent (NATS Subscribe)
   │  ├─► Receive message from "document.uploaded" или "docs.process"
   │  ├─► simulateOCR(file_path) → чтение файла (txt/binary)
   │  ├─► classify(ocr_text, filename) → rule-based + fallback по имени
   │  └─► NATS Publish → "document.processed" {document_id, status, classification_type, confidence, ocr_text}
   │
3. Python Worker (NATS Subscribe)
   │  ├─► Receive message from "document.processed" или "docs.classified"
   │  └─► UPDATE documents SET status='classified', classification_type=..., confidence=..., ocr_text=...
   │
4. GET /documents/{id}
      └─► { status: "classified", classification_type: "invoice", confidence: 0.93, ocr_text: "..." }
```

### 3.3. NATS Subjects

| Subject | Publisher | Subscriber | Payload |
|---------|-----------|------------|---------|
| `document.uploaded` | Backend | Go Agent | `{document_id, file_path}` |
| `docs.process` | Backend | Go Agent | `{document_id, file_path}` |
| `document.processed` | Go Agent | Python Worker | `{document_id, status, classification_type, confidence, ocr_text}` |
| `docs.classified` | Go Agent | Python Worker | `{document_id, status, classification_type, confidence, ocr_text}` |

> Дублирование на два subject (`document.*` и `docs.*`) обеспечивает обратную совместимость между компонентами.

### 3.4. Роли компонентов

| Компонент | Роль | Язык |
|-----------|------|------|
| **Python Backend** | Оркестратор: HTTP API, управление БД, публикация событий, обработка результатов | Python |
| **Go Agent** | Воркер обработки: OCR (симуляция), классификация, публикация результатов | Go |
| **NATS** | Шина сообщений: асинхронная доставка событий между сервисами | — |
| **PostgreSQL** | Персистентное хранение документов и их статусов | — |

---

## 4. Структура проекта

```
docflow-ai/
├── docker-compose.yml              # Оркестрация 4 сервисов
├── .env                             # Переменные окружения (NATS_URL, DATABASE_URL)
├── .gitignore
├── README.md
├── PROMPT_LOG.md                    # Журнал обращений к AI-ассистентам
│
├── backend/                         # Python Backend (FastAPI)
│   ├── Dockerfile                   # python:3.11-slim, uvicorn
│   ├── requirements.txt             # Зависимости Python
│   ├── pyproject.toml               # Конфигурация pytest
│   ├── pytest.ini                   # Конфигурация pytest (asyncio_mode=auto)
│   │
│   ├── app/
│   │   ├── __init__.py
│   │   ├── config.py                # pydantic-settings: Settings (NATS_URL, DATABASE_URL, upload_dir)
│   │   ├── database.py              # SQLAlchemy async engine, session factory, Base, get_db()
│   │   ├── main.py                  # FastAPI app, lifespan (DB init, NATS connect), CORS, /health
│   │   ├── models.py                # SQLAlchemy ORM (Document) + Pydantic V2 schemas
│   │   ├── worker.py                # NATS subscriber: _handle_classification → UPDATE DB
│   │   └── api/
│   │       ├── __init__.py
│   │       └── documents.py         # Router: POST /upload, GET /documents, GET /documents/{id}
│   │
│   └── tests/
│       ├── __init__.py
│       ├── conftest.py              # Fixtures: mock_nc, mock_session, app_client
│       └── test_documents.py        # 4 async теста
│
├── go-agents/                       # Go Agent (Gin + NATS)
│   ├── Dockerfile                   # Multi-stage: golang:1.26-alpine → alpine:latest
│   ├── go.mod                       # Go 1.26.1, gin v1.12.0, nats.go v1.52.0
│   ├── go.sum
│   ├── main.go                      # NATS connect, worker pool start, Gin /health
│   ├── worker.go                    # OCR sim, classify, worker pool, NATS pub/sub
│   └── worker_test.go               # 6 unit тестов
│
├── docs/                            # Тестовые документы
│   ├── invoice_sample.doc
│   ├── some_document.pdf
│   └── tmp/
│
└── frontend/                        # Планируется (HTMX + Tailwind CSS)
```

---

## 5. Что реализовано

### API Endpoints

| Метод | Путь | Описание |
|-------|------|----------|
| `GET` | `/health` | Health-check (Python + Go): статус сервиса, подключение к NATS, версия |
| `POST` | `/upload` | Загрузка файла (multipart): сохранение на диск, INSERT в БД, публикация в NATS |
| `GET` | `/documents` | Список всех документов (sorted by created_at DESC) |
| `GET` | `/documents/{id}` | Детали документа по ID |

### Работающие фичи

- **Сохранение в PostgreSQL** — таблица `documents` с 10 колонками, async SQLAlchemy
- **Асинхронная обработка через NATS** — полный pub/sub цикл с 4 subjects
- **Go-agent: OCR (симуляция)** — чтение .txt как текст, .pdf/.doc как placeholder, graceful fallback при ошибке чтения
- **Go-agent: Rule-based классификация** — ключевые слова EN/RU:
  - `invoice` / `счёт` / `payment` → invoice (confidence 0.88–0.99)
  - `contract` / `договор` / `agreement` → contract (confidence 0.88–0.99)
  - `report` / `отчёт` / `summary` → report (confidence 0.88–0.99)
  - Fallback по имени файла (confidence 0.75–0.89)
  - Default → other (confidence 0.70–0.85)
- **Обновление статуса** — Python worker обновляет БД: `status`, `classification_type`, `confidence`, `ocr_text`, `assigned_to`
- **Shared volume `uploads`** — именованный Docker volume, доступен backend и go-agent
- **Health-check** — оба сервиса отдают `/health` с NATS connectivity status
- **Тесты Python** — 4 async теста (upload, list, 404, upload-then-get), mock SQLAlchemy session
- **Тесты Go** — 6 unit тестов (worker pipeline, classify by text, classify by filename, unknown, missing file, binary file)
- **Detailed logging** — Go-agent логирует получение NATS-сообщения, OCR результат, классификацию, публикацию
- **Error handling** — lifespan с try/except, graceful NATS drain, отсутствие crash при missing files

### База данных

Таблица `documents`:

| Колонка | Тип | Описание |
|---------|-----|----------|
| `id` | Integer (PK) | Auto-increment |
| `filename` | String(255) | Имя загруженного файла |
| `file_path` | String(512) | Путь к файлу на диске |
| `status` | String(50) | `pending` → `classified` / `error` |
| `ocr_text` | Text | Распознанный текст (или placeholder) |
| `classification_type` | String(100) | `invoice` / `contract` / `report` / `other` |
| `confidence` | Float | 0.0 – 1.0 |
| `assigned_to` | String(255) | Назначенное лицо (будущее) |
| `created_at` | DateTime | Серверное время создания |
| `updated_at` | DateTime | Время последнего обновления |

### Pydantic V2 Schemas

| Schema | Назначение |
|--------|-----------|
| `DocumentBase` | Базовый: `filename`, `file_path` |
| `DocumentCreate` | Входной: `DocumentBase` + `content` |
| `DocumentResponse` | Выходной: все поля + `id`, `status`, `ocr_text`, `classification_type`, `confidence`, `assigned_to`, `created_at` |
| `ProcessingTask` | Внутренний: `document_id`, `task_type`, `status`, `created_at` |
| `ClassificationResult` | Внутренний: `document_id`, `classification_type`, `confidence` |

---

## 6. Текущий статус

### Работает стабильно

- ✅ 4 контейнера в Docker Compose, health-check на каждом
- ✅ Go-agent обрабатывает .txt, .pdf, .doc файлы
- ✅ Rule-based классификация с EN/RU ключевыми словами
- ✅ Fallback классификация по имени файла
- ✅ Shared volume: файлы доступны обоим сервисам
- ✅ Python тесты (4 passed), Go тесты (6 passed)
- ✅ Детальное логирование в Go-agent
- ✅ NATS: dual-subject поддержка для обратной совместимости

### Известные ограничения

| Ограничение | Описание | План |
|-------------|----------|------|
| **OCR — симуляция** | .txt читаются как текст; .pdf/.doc возвращают placeholder `[OCR] binary file ...` | Интеграция Tesseract (gosseract) или cloud OCR |
| **Нет настоящего AI** | Классификация rule-based (ключевые слова), не ML-модель | Интеграция LLM или fine-tuned classifier |
| **Нет frontend** | Планируется HTMX + Tailwind CSS | Sprint 2 |
| **Нет авторизации** | API открыт, нет auth middleware | JWT / OAuth2 |
| **Нет валидации файлов** | Принимаются любые форматы без проверки | Максимальный размер, белый список расширений |
| **Нет retry/error queue** | Если Go-agent упал — сообщение может потеряться | NATS JetStream durable consumers |
| **Нет Alembic миграций** | Таблицы создаются через `create_all` | Подключить Alembic |
| **Нет assigned_to логики** | Поле `assigned_to` не заполняется автоматически | Rule-based / ML назначение |
| **Нет масштабирования** | Один Go-agent (3 воркера) | Horizontal scaling через NATS queue groups |

---

## 7. Быстрый старт

```bash
# 1. Клонировать и запустить
git clone <repo-url> && cd docflow-ai
docker compose up --build -d

# 2. Проверить health
curl http://localhost:8000/health
curl http://localhost:8080/health

# 3. Загрузить документ
echo "This is an invoice for payment #12345" > test.txt
curl -X POST http://localhost:8000/upload -F "file=@test.txt"

# 4. Проверить результат (через 2-3 сек)
curl http://localhost:8000/documents/1

# 5. Запустить тесты
cd backend && pip install -r requirements.txt && pytest -v
cd go-agents && go test -v ./...
```

---

## 8. Рекомендации по дальнейшей разработке (1 неделя)

### День 1–2: OCR

- Интеграция **gosseract** (Go Tesseract binding) в `worker.go`
- Условие: если файл .pdf → попытка извлечения текста через `pdfcpu` или `unipdf`
- Fallback: если OCR не удался → использовать текущий placeholder
- Тест: загрузить реальный PDF с текстом → проверить `ocr_text` содержимое

### День 2–3: Frontend (HTMX)

- Минимальный UI: форма загрузки + список документов + статус в реальном времени
- HTMX polling на `GET /documents` каждые 3 сек
- Tailwind CSS для стилизации
- Путь: `frontend/` → отдельный контейнер nginx

### День 3–4: Auth + Validation

- JWT middleware для FastAPI (вход/регистрация)
- Валидация загрузки: максимальный размер файла (10MB), белый список расширений
- Rate limiting на upload endpoint

### День 4–5: Alembic + Error Handling

- Подключить Alembic для управления миграциями
- Обработка ошибок Go-agent: NATS JetStream с durable consumers (персистентные очереди)
- Retry-логика для неудачных обработок
- Error queue: документы со статусом `error` попадают в отдельный список

### День 5–6: Monitoring + Logging

- Structured logging (JSON) в Python backend
- Prometheus metrics: количество загрузок, среднее время обработки, распределение типов
- Grafana dashboard (опционально)

### День 7: Documentation + CI

- Обновить README.md актуальной информацией
- GitHub Actions: pytest + go test при пуше
- Docker Compose профили: `dev` (с hot-reload) и `prod`
