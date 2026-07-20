<div align="center">

# DocFlow AI

### Система документооборота с ИИ-классификацией

![Build](https://img.shields.io/badge/build-passing-brightgreen)
![Tests](https://img.shields.io/badge/tests-150%20passed-brightgreen)
![Backend Coverage](https://img.shields.io/badge/backend-75%25-brightgreen)
![Go Coverage](https://img.shields.io/badge/go%20agent-58.6%25-yellow)
![TypeScript](https://img.shields.io/badge/typescript-0%20errors-brightgreen)
![Version](https://img.shields.io/badge/version-0.1.0--demo-blue)

</div>

---

## Описание

**DocFlow AI** — система автоматизированного документооборота с ИИ-классификацией документов. Загружайте документы, а система автоматически распознаёт текст (OCR), определяет тип (счёт, договор, акт, накладная, приказ), извлекает ключевые слова и назначает ответственного исполнителя.

## Возможности

- Загрузка документов (PDF, PNG, JPG, TXT, DOCX)
- Автоматическая классификация по типу с confidence score
- OCR-распознавание текста (Tesseract)
- Извлечение ключевых слов
- Маршрутизация исполнителей по правилам (должность, роль)
- Ролевая модель: администратор, оператор, исполнитель
- Мульти-тенантность (изоляция данных по ОГРН)
- Уведомления и аудит-лог изменений
- Предпросмотр и скачивание файлов

## Архитектура

`
Frontend (React+TS :80) --> Backend (Python+FastAPI :8000) <--> PostgreSQL 16 (:5432)
                                              | NATS
                                        Go Agent (:8080)
                                        (OCR + классификация)
`

### Поток данных

1. Пользователь загружает документ -> POST /documents -> файл сохраняется, запись в БД (status=pending), публикация в NATS
2. Go-agent: OCR (Tesseract) -> классификация -> извлечение ключевых слов -> маршрутизация исполнителя -> публикация результата
3. Python-worker: обновление doc_type, executor_id, keywords, status=awaiting_signature, история, уведомление
4. Исполнитель подписывает -> PATCH /documents/{id}/status -> signed

### Сервисы

| Сервис | Стек | Порт | Роль |
|--------|------|------|------|
| postgres | PostgreSQL 16-alpine | 5433->5432 | База данных |
| 
ats | NATS 2.10 + JetStream | 4222 | Брокер сообщений |
| ackend | Python 3.11 + FastAPI + SQLAlchemy 2.0 async | 8000 | REST API, auth, CRUD |
| go-agent | Go 1.26 + Gin + Tesseract OCR + pgx/v5 | 8080 | OCR, классификация, маршрутизация |
| rontend | React 19 + TypeScript + Tailwind CSS 4 + Vite 8 | 80 (nginx) | SPA веб-интерфейс |

## Стек технологий

| Компонент | Технологии |
|-----------|-----------|
| **Backend** | Python 3.11, FastAPI, Pydantic V2, SQLAlchemy 2.0 (async), asyncpg, bcrypt, python-jose |
| **Go Agent** | Go 1.26, Gin, nats.go, pgx/v5, Tesseract OCR, goroutines/channels |
| **Message Broker** | NATS 2.10 (Alpine) с JetStream |
| **База данных** | PostgreSQL 16 (Alpine) |
| **Frontend** | React 19, TypeScript, Tailwind CSS 4, Vite 8, Axios, React Query |
| **Контейнеризация** | Docker, Docker Compose (5 сервисов) |

## Быстрый старт

### Требования

- Docker и Docker Compose

### Установка

`ash
git clone <repo-url>
cd docflow-ai
cp .env.example .env
cp backend/.env.example backend/.env
docker compose up --build -d
docker compose exec backend alembic upgrade head
docker compose exec backend python -m scripts.seed_data
`

### URLs

| Сервис | URL |
|--------|-----|
| Фронтенд | http://localhost |
| API документация (Swagger) | http://localhost:8000/docs |
| Go Agent Health | http://localhost:8080/health |

## Тестовые данные

### Учётные записи

| Роль | Логин | Пароль | ОГРН |
|------|-------|--------|------|
| Администратор | admin | admin123 | 1027700132195 |
| Оператор | operator | operator123 | 1027700132195 |
| Исполнитель | executor | executor123 | 1027700132195 |

### Тестовые компании

| Название | ОГРН |
|----------|------|
| OOO "Al'fa" | 1027700132195 |
| OOO "Beta" | 1027700067174 |
| OOO "Gamma" | 1027700126762 |

### Маршрутизация

| Тип документа | Должность исполнителя |
|---------------|----------------------|
| Счёт-фактура | Главный бухгалтер |
| Договор | Юрист |
| Акт | Главный бухгалтер |
| Накладная | Менеджер по логистике |
| Приказ | Юрист |

## API Endpoints

| Метод | Путь | Роль | Описание |
|-------|------|------|----------|
| POST | /auth/login | -- | Аутентификация, JWT токен |
| GET | /auth/me | любая | Текущий пользователь |
| GET | /users | любая | Список пользователей (?role=) |
| POST | /documents | любая | Загрузка файла (multipart) |
| GET | /documents | любая | Список документов (пагинация, фильтры) |
| GET | /documents/{id} | любая | Детали документа |
| GET | /documents/{id}/download?token= | любая | Скачать файл |
| GET | /documents/{id}/history | любая | История изменений |
| DELETE | /documents/{id} | admin | Удаление документа |
| PATCH | /documents/{id}/status | зависит | Смена статуса |
| PATCH | /documents/{id}/reassign | operator | Переназначение исполнителя |
| GET | /notifications | любая | Список уведомлений |
| GET | /notifications/unread/count | любая | Непрочитанные уведомления |
| PATCH | /notifications/{id}/read | владелец | Пометить прочитанным |

## Тестирование

### Запуск тестов

`ash
# Backend - 39 тестов (pytest-asyncio)
cd backend
pytest tests -v

# Go Agent - 33 теста
cd go-agents
go test -v ./...

# Frontend - 56 тестов (Vitest)
cd frontend
npm run test

# Интеграционные тесты - 22 теста
cd backend
pytest -c pytest_integration.ini -v

# Тесты производительности
cd backend/performance_tests
python api_benchmark.py
python load_test.py --users 50 --duration 60
python resource_monitor.py --duration 60
`

### Сводная таблица

| Компонент | Тестов | Покрытие | Статус |
|-----------|--------|----------|--------|
| Backend (Python) | 39 | 75% | Все проходят |
| Go Agent | 33 | 58.6% | Все проходят |
| Frontend (React) | 56 | -- | Все проходят |
| Интеграционные | 22 | -- | Все проходят |
| **Итого** | **150** | -- | **Все проходят** |

## Структура проекта

`
docflow-ai/
+-- backend/                  # Python FastAPI backend
|   +-- app/
|   |   +-- api/              # REST эндпоинты (auth, documents, notifications, users)
|   |   +-- core/             # Конфигурация, JWT, безопасность
|   |   +-- models/           # SQLAlchemy ORM модели
|   |   +-- schemas/          # Pydantic V2 схемы
|   |   +-- main.py           # FastAPI app factory
|   +-- scripts/              # Seed data, coverage reports
|   +-- tests/                # Unit + integration тесты
|   |   +-- integration/      # Интеграционные тесты
|   +-- performance_tests/    # Бенчмарки и нагрузочные тесты
|   +-- alembic/              # Миграции БД
|   +-- Dockerfile
+-- go-agents/                # Go OCR + классификация агент
|   +-- main.go               # Точка входа + graceful shutdown
|   +-- worker.go             # Worker pool + классификация
|   +-- ocr.go                # OCR + DOCX + keywords
|   +-- db.go                 # Querier interface + PgQuerier
|   +-- mock_db.go            # Mock для тестов
|   +-- *_test.go             # Unit тесты
|   +-- Dockerfile            # Multi-stage: Go build + Tesseract
+-- frontend/                 # React SPA
|   +-- src/
|   |   +-- api/              # Axios клиент
|   |   +-- components/       # UI компоненты
|   |   +-- contexts/         # Auth провайдер
|   |   +-- pages/            # Страницы (Login, Dashboard, Document)
|   |   +-- types/            # TypeScript типы
|   +-- vitest.config.ts
|   +-- Dockerfile            # Nginx production build
+-- docker-compose.yml        # Оркестрация 5 сервисов
+-- .env.example              # Пример переменных окружения
+-- README.md
`

## Разработка

### Запуск в dev-режиме

`ash
# Backend
cd backend
python -m venv .venv
.venv/Scripts/activate        # Windows
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# Go Agent
cd go-agents
go run .

# Frontend
cd frontend
npm install
npm run dev
`

### Как добавить новый эндпоинт

1. Создайте схему в ackend/app/schemas/
2. Добавьте route в ackend/app/api/
3. Подключите в ackend/app/main.py
4. Добавьте тесты в ackend/tests/

## Лицензия

MIT

## Авторы

- Студент группы 220032-11
- Руководитель: доцент Сафронова М.А.
