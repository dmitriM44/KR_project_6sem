<div align="center">

# DocFlow AI

### Система документооборота с ИИ-классификацией

![Build](https://img.shields.io/badge/build-passing-brightgreen)
![Python Tests](https://img.shields.io/badge/python%20tests-39%20passed-brightgreen)
![Go Tests](https://img.shields.io/badge/go%20tests-14%20passed-brightgreen)
![License](https://img.shields.io/badge/license-MIT-blue)
![Version](https://img.shields.io/badge/version-0.1.0--demo-blue)

</div>

---

## Архитектура

```
[React Frontend :5173/:80] → [Python Backend :8000] ↔ [PostgreSQL :5432]
                                        ↕ NATS
                              [Go Agent :8080] (OCR + классификация)
```

| Сервис | Стек | Порт | Роль |
|--------|------|------|------|
| `postgres` | PostgreSQL 16-alpine | 5433→5432 | БД |
| `nats` | NATS 2.10 + JetStream | 4222 | Брокер сообщений |
| `backend` | Python 3.11 + FastAPI + SQLAlchemy 2.0 async | 8000 | REST API, auth, CRUD |
| `go-agent` | Go 1.26 + Gin + Tesseract + pgx/v5 | 8080 | OCR, классификация, маршрутизация |
| `frontend` | React 19 + TypeScript + Tailwind 4 + Vite 8 | 80 (nginx) | SPA веб-интерфейс |

### Поток данных

1. Пользователь загружает документ → `POST /documents` → файл сохраняется, создаётся запись в БД (`status=pending`), публикация в NATS
2. Go-agent подписывается → OCR (Tesseract) → классификация по ключевым словам → извлечение ключевых слов → маршрутизация исполнителя → публикация результата
3. Python-worker обновляет документ: `doc_type`, `executor_id`, `keywords`, `status=awaiting_signature`, запись истории, уведомление исполнителя
4. Исполнитель подписывает → `PATCH /documents/{id}/status` → `signed`

### Схема БД

- **companies** (PK: `ogrn`) — мультитенантные компании
- **users** (PK: UUID) — роли: `admin`, `operator`, `executor`
- **documents** (PK: UUID) — статусы: `pending` → `awaiting_signature` → `signed`
- **document_history** (PK: UUID) — аудит-лог изменений
- **notifications** (PK: UUID) — уведомления
- **routing_rules** (PK: UUID) — маппинг `(company, doc_type)` → исполнитель

## Быстрый старт

```bash
# Клонировать и запустить
git clone <repo-url> && cd docflow-ai
docker compose up --build -d

# Проверить health
curl http://localhost:8000/health
curl http://localhost:8080/health

# Тестовые данные (3 компании, 9 пользователей, 15 правил)
docker compose exec backend python scripts/seed_data.py
```

### Учётные записи

| Роль | Логин | Пароль | ОГРН |
|------|-------|--------|------|
| Администратор | admin | admin123 | 1027700132195 |
| Оператор | operator | operator123 | 1027700132195 |
| Исполнитель | executor | executor123 | 1027700132195 |

### UI

Откройте **http://localhost:5173** (dev) или **http://localhost:80** (Docker) в браузере.

## API Endpoints

| Метод | Путь | Роль | Описание |
|-------|------|------|----------|
| `POST` | `/auth/login` | — | JWT токен |
| `GET` | `/auth/me` | любая | Текущий пользователь |
| `GET` | `/users` | любая | Список пользователей (фильтр `?role=`) |
| `POST` | `/documents` | любая | Загрузка файла (multipart) |
| `GET` | `/documents` | любая | Список документов (пагинация, фильтры) |
| `GET` | `/documents/{id}` | любая | Детали документа |
| `GET` | `/documents/{id}/download` | любая | Скачать файл |
| `GET` | `/documents/{id}/history` | любая | История изменений |
| `DELETE` | `/documents/{id}` | admin | Удаление документа |
| `PATCH` | `/documents/{id}/status` | зависит | Смена статуса |
| `PATCH` | `/documents/{id}/reassign` | operator | Переназначение исполнителя |
| `GET` | `/notifications` | любая | Список уведомлений |
| `GET` | `/notifications/unread/count` | любая | Кол-во непрочитанных |
| `PATCH` | `/notifications/{id}/read` | владелец | Пометить прочитанным |

## Тесты

```bash
# Python — 39 тестов (pytest-asyncio)
cd backend && .venv/Scripts/python -m pytest tests -v

# Go — 14 тестов
cd go-agents && go test -v ./...

# Frontend — TypeScript build (0 ошибок)
cd frontend && npx tsc --noEmit && npx vite build
```

## Стек технологий

| Компонент | Технологии |
|-----------|-----------|
| **Backend** | Python 3.11, FastAPI, Pydantic V2, SQLAlchemy 2.0 (async), asyncpg, bcrypt, python-jose |
| **Агенты** | Go 1.26, Gin, nats.go, pgx/v5, Tesseract OCR, goroutines/channels |
| **Message Broker** | NATS 2.10 (Alpine) с JetStream |
| **База данных** | PostgreSQL 16 (Alpine) |
| **Frontend** | React 19, TypeScript, Tailwind CSS 4, Vite 8, Axios, React Query |
| **Контейнеризация** | Docker, Docker Compose (5 сервисов) |
