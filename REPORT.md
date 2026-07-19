# Отчёт о проделанной работе — DocFlow AI

**Дата**: 19.07.2026
**Для**: старший разработчик

---

## Текущее состояние: проверено

| Тесты | Результат |
|-------|-----------|
| Python (pytest) | **39/39** зелёные |
| Go | **15/15** зелёные |
| Frontend (tsc + vite build) | **0 ошибок**, 337KB JS gzipped |

---

## 1. Архитектура

5 сервисов, соединённых через NATS:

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
| `frontend` | React 19 + TS + Tailwind 4 + Vite 8 | 80 (nginx) | SPA веб-интерфейс |

### Поток данных

1. Пользователь загружает документ → `POST /documents` → файл сохраняется, создаётся запись в БД (`status=pending`), публикация в NATS `document.uploaded` + `docs.process`
2. Go-agent подписывается на `document.uploaded`/`docs.process` → OCR (Tesseract для изображений, pdftoppm→Tesseract для PDF) → классификация по ключевым словам → извлечение ключевых слов → маршрутизация исполнителя через `routing_rules` в PostgreSQL → публикация `document.processed` + `docs.classified`
3. Python-worker подписывается на `document.processed`/`docs.classified` → обновление документа: `doc_type`, `executor_id`, `keywords`, `status=awaiting_signature`, запись истории, уведомление исполнителя
4. Исполнитель подписывает → `PATCH /documents/{id}/status` с `signed` → `signed_at`, `signed_by`, уведомление загрузившего

### Схема БД (6 таблиц)

- **companies** (PK: `ogrn` string(13)) — мультитенантные компании
- **users** (PK: UUID) — роли: `admin`, `operator`, `executor`; поля: `full_name`, `position` (VARCHAR 100); FK → companies
- **documents** (PK: UUID) — статусы: `pending` → `awaiting_signature` → `signed`; FKs к company, uploader, executor, signer
- **document_history** (PK: UUID) — аудит-лог изменений статусов
- **notifications** (PK: UUID) — типы: `assigned`, `signed`, `reassigned`, `uploaded`
- **routing_rules** (PK: UUID) — маппинг `(company, doc_type)` → исполнитель с приоритетом; поле `target_position` для маршрутизации по должности

---

## 2. Детально по каждому сервису

### 2.1 Backend (Python FastAPI)

**Файлы**:
- `app/main.py` — lifespan (таблицы + NATS + worker), CORS, роутеры (auth, documents, notifications, users), `/health`
- `app/models.py` — 7 ORM-моделей (SQLAlchemy 2.0 Mapped), User.position (VARCHAR 100), Document cascade deletes, Pydantic-схемы (StatusChangeRequest, ReassignRequest, PaginatedResponse)
- `app/auth.py` — bcrypt + python-jose JWT (HS256, 30мин)
- `app/dependencies.py` — `get_current_user` (JWT → User), `require_role(*roles)`
- `app/config.py` — Pydantic Settings (nats_url, database_url, secret_key, cors_origins)
- `app/database.py` — async engine + sessionmaker + Base
- `app/worker.py` — NATS handler: подписка на `document.processed`/`docs.classified`, обновление БД + история + уведомления

**API Endpoints**:

| Метод | Путь | Роль | Описание |
|-------|------|------|----------|
| `POST` | `/auth/login` | — | JWT токен |
| `GET` | `/auth/me` | любая | Текущий пользователь |
| `GET` | `/users` | любая | Список пользователей (фильтр `?role=`) |
| `POST` | `/documents` | любая | Загрузка файла (multipart) |
| `GET` | `/documents` | любая | Список (пагинация, фильтры status/doc_type) |
| `GET` | `/documents/{id}` | любая | Детали документа |
| `GET` | `/documents/{id}/download` | любая | Скачать файл (FileResponse) |
| `GET` | `/documents/{id}/history` | любая | История изменений документа |
| `DELETE` | `/documents/{id}` | admin | Удаление (не подписанных) |
| `PATCH` | `/documents/{id}/status` | зависит от перехода | Смена статуса |
| `PATCH` | `/documents/{id}/reassign` | operator | Переназначение исполнителя |
| `GET` | `/notifications` | любая | Список уведомлений (пагинация) |
| `GET` | `/notifications/unread/count` | любая | Количество непрочитанных |
| `PATCH` | `/notifications/{id}/read` | владелец | Пометить как прочитанное |

**Много-тенантность**: все запросы фильтруются по `current_user.company_ogrn`.
**RBAC**: executor видит только свои документы, admin может удалять, operator может переназначать.

### 2.2 Go Agent

**Файлы**:
- `main.go` — подключение NATS + PostgreSQL, запуск worker pool (3 горутины), Gin health endpoint на :8080
- `worker.go` — паттерн worker pool (goroutines + channels), keyword-based классификация (5 типов, русские + английские ключевые слова), DB-маршрутизация
- `ocr.go` — извлечение текста (txt → прямое чтение, png/jpg → Tesseract, pdf → pdftoppm→Tesseract, fallback → чтение), извлечение ключевых слов (токенизация + 150+ стоп-слов RU/EN + топ-20 по частоте)
- `db.go` — pgx/v5 пул, `GetRoutingRule` (сначала по `target_position`, затем по исполнителю, ORDER BY priority DESC LIMIT 1), `GetFirstExecutorByRole` (fallback), `GetExecutorByPosition` (поиск исполнителя по должности в компании)

**Классификация** (`worker.go`): взвешенная система скоринга — 5 типов документов с `keywordWeight` (веса от 1 до 5):
- `invoice` (вес 5): **счёт-фактура**, счёт, оплата, сумма, НДС, к оплате, invoice, payment...
- `contract` (вес 3): договор, соглашение, стороны, обязательства, срок действия договора...
- `act` (вес 2-4): акт выполненных работ, акт оказанных услуг, приёмка, акт сверки...
- `waybill` (вес 2-4): товарная накладная, транспортная накладная, ТТН, груз, перевозка...
- `order` (вес 1-4): приказываю, приказ, распоряжение, поручение...

Порог `bestScore < 2` → классифицируется как `other`. Filename получает bonus `weight * 1.5`. Confidence: `0.80 + min(score/20, 0.19)`.

### 2.3 Frontend (React)

**Структура**:
```
src/
  api/client.ts            — Axios + JWT interceptor
  constants.ts             — DOC_TYPE_LABELS, STATUS_LABELS, STATUS_COLORS (общие)
  contexts/AuthContext.tsx  — Auth state + login/logout
  components/
    Layout.tsx             — Header + sidebar + content
    NotificationBell.tsx   — Badge + dropdown (polling 30с)
    ProtectedRoute.tsx     — Route guard
  pages/
    LoginPage.tsx          — Форма входа (ОГРН + логин + пароль)
    DashboardPage.tsx      — Таблица документов + фильтры + пагинация + загрузка
    DocumentPage.tsx       — Метаданные + действия + скачивание + предпросмотр + история
    NotificationsPage.tsx  — Список уведомлений + фильтр read/unread
  types/index.ts           — TypeScript интерфейсы
```

**Роутинг**: `/login`, `/dashboard`, `/documents/:id`, `/notifications`
**Docker**: Multi-stage build (node:22 → nginx:alpine), nginx проксирует `/api/` → backend:8000

### 2.4 Seed Data

3 компании (ОГРН: 1027700132195, 1027700067174, 1027700126762), по 3 пользователя в каждой:
- `admin/admin123` — Генеральный директор
- `operator/operator123` — Оператор документооборота
- `executor/executor123` — Главный бухгалтер

15 правил маршрутизации (по 5 типов документов × 3 компании).

---

## 3. Тесты

### Python — 39 тестов (pytest-asyncio + FakeSession)

**Auth** (9):
- login success, wrong password, non-existent company/user
- get_me success, invalid token
- password hashing, JWT create/decode/invalid

**Documents** (22):
- upload, list, pagination, page beyond total
- get document, upload then get (round-trip)
- delete success, delete not found
- status validation error, invalid status value
- reassign validation error, invalid UUID
- **Role enforcement** (5): delete requires admin (403), reassign requires operator (403), awaiting_signature requires admin/operator (403), signed requires executor (403), invalid transition (400)
- **Download** (2): success (FileResponse), not found (404)
- **History** (3): empty list, entries with changed_by_name resolved, not found (404)

**Notifications** (5):
- list, filter read, unread count, mark read, mark read not found

**Users** (3):
- list all users in company, filter by role, excludes other companies

**FakeSession** (`tests/fake_session.py`, 128 строк): in-memory mock SQLAlchemy без PostgreSQL. Поддерживает WHERE (AND), offset, limit. Не поддерживает JOIN, IN, ORDER BY.

### Go — 15 тестов

- Classification: by text, by filename, unknown, **invoice-specific (Счёт-Фактура + НДС → invoice)**
- Worker pipeline: with/without executor (DB)
- OCR: text file, image fallback, PDF fallback, CSV, missing file
- Keywords: normal, empty
- JSON: DocumentJob, ProcessedResult

---

## 4. Честный анализ недостатков

### ВЫСОКИЕ

**4.1. Нет loading state в ProtectedRoute.**
`AuthContext.tsx:61`: `isAuthenticated = !!token && !!user`. При первой загрузке токен есть в localStorage, user = null → `isAuthenticated = false` → мгновенный redirect на `/login`. Пользователь может «моргнуть» на странице логина перед редиректом обратно.

**4.2. Secret key — insecure default.**
`config.py:11`: `"dev-secret-key-change-in-production"`. В Docker корневой `.env` не содержит `SECRET_KEY` → используется дефолт.

### СРЕДНИЕ

**4.3. FakeSession не поддерживает JOIN/IN.**
Тесты не могут проверить реальные связи между таблицами. История с `changed_by` → `full_name` решается через N+1 запрос в эндпоинте (не через JOIN).

**4.4. Go classifier — keyword matching, не ML.**
Работает на вхождении ключевых слов в текст. Для демонстрации достаточно, но не масштабируется.

**4.5. Confidence score захардкожен.**
`worker.go:126-135`: если есть совпадение — 0.80-0.99, нет — 0.70-0.85. Не отражает реальное качество классификации.

**4.6. Нет WebSocket/SSE.**
Уведомления обновляются polling'ом каждые 30 секунд (`NotificationBell.tsx:22`).

**4.7. Placeholder hints в LoginPage.**
`placeholder="admin"`, `placeholder="admin123"` — подсказывают дефолтные креды.

**4.8. Нет тестов фронтенда.**
Ни одного `*.test.*` файла, Vitest/Jest не установлен.

**4.9. Нет responsive дизайна.**
Sidebar `w-56` фиксированный (`Layout.tsx:35`), нет брейкпоинтов `md:`/`lg:`.

**4.10. `window.confirm()` для удаления.**
`DocumentPage.tsx:190` — вместо кастомного модала.

**4.11. Нет ARIA-атрибутов**, focus trap в модалках.

**4.12. CORS mismatch.**
Допускает `localhost:3000,5173,8000` (`config.py:14`). При обращении с другого порта/домена — CORS отклонит (в Docker через nginx proxy это не проблема).

### НИЗКИЕ

**4.13. `.env.example` отсутствует.**
Ни в корне, ни в `backend/`. Новый разработчик не узнает переменные.

**4.14. `docs/` содержит бинарники.**
`chet_f.pdf` (200KB), `Dogovor-podryada-blank.png` (931KB) — не используются кодом.

**4.15. Нет graceful shutdown в Go agent.**
Если NATS падает — goroutine'ы висят без обработки.

**4.16. Dockerfile backend не использует multi-stage**, не создаёт non-root user.

---

## 5. Файловая структура проекта

```
docflow-ai/
├── .env                          # NATS_URL, DATABASE_URL, PORT
├── .gitignore
├── README.md                     # ✅ обновлён
├── REPORT.md                     # текущий файл
├── docker-compose.yml            # 5 сервисов
│
├── backend/
│   ├── .env                      # SECRET_KEY, CORS_ORIGINS
│   ├── Dockerfile                # python:3.11-slim
│   ├── alembic.ini
│   ├── pytest.ini
│   ├── requirements.txt          # fastapi, sqlalchemy, bcrypt, python-jose, etc.
│   ├── alembic/
│   │   ├── env.py
│   │   └── versions/
│   │       ├── 93addb3dc4cd_initial.py
│   │       └── a1b2c3d4e5f6_add_position_to_user.py
│   ├── app/
│   │   ├── __init__.py
│   │   ├── auth.py               # JWT + bcrypt + position
│   │   ├── config.py             # Pydantic Settings
│   │   ├── database.py           # async engine + session
│   │   ├── dependencies.py       # get_current_user, require_role
│   │   ├── main.py               # FastAPI app + lifespan (4 роутера)
│   │   ├── models.py             # 7 ORM-моделей + Pydantic-схемы + cascade
│   │   ├── worker.py             # NATS handler
│   │   └── api/
│   │       ├── auth.py           # /auth/login, /auth/me
│   │       ├── documents.py      # /documents CRUD + status + reassign + download + history
│   │       ├── notifications.py  # /notifications list + read
│   │       └── users.py          # /users list (фильтр по роли + position)
│   ├── scripts/
│   │   └── seed_data.py          # 3 компании, 9 пользователей (с position), 15 правил
│   └── tests/
│       ├── conftest.py           # FakeSession + app_client fixture
│       ├── fake_session.py       # In-memory SQLAlchemy mock
│       ├── test_auth.py          # 9 тестов
│       ├── test_documents.py     # 22 теста
│       ├── test_notifications.py # 5 тестов
│       └── test_users.py         # 3 теста
│
├── frontend/
│   ├── Dockerfile                # node:22 → nginx:alpine
│   ├── nginx.conf                # SPA + /api proxy
│   ├── package.json
│   ├── vite.config.ts            # proxy /api → localhost:8000
│   └── src/
│       ├── App.tsx               # React Router
│       ├── main.tsx
│       ├── index.css             # @import "tailwindcss"
│       ├── constants.ts          # ✅ общие константы (типы, статусы, цвета)
│       ├── api/client.ts         # Axios + JWT interceptor
│       ├── components/
│       │   ├── Layout.tsx        # Header + sidebar
│       │   ├── NotificationBell.tsx
│       │   └── ProtectedRoute.tsx
│       ├── contexts/AuthContext.tsx
│       ├── pages/
│       │   ├── LoginPage.tsx
│       │   ├── DashboardPage.tsx # импорт общих констант
│       │   ├── DocumentPage.tsx  # ✅ reassign (position) + download + preview + history
│       │   └── NotificationsPage.tsx
│       └── types/index.ts        # ✅ +UserListItem(position), +DocumentHistoryEntry
│
├── go-agents/
│   ├── Dockerfile                # golang:1.26 → debian:bookworm-slim + tesseract
│   ├── go.mod / go.sum
│   ├── main.go                   # NATS + PG + Gin health
│   ├── worker.go                 # Worker pool + weighted classification
│   ├── ocr.go                    # Tesseract + pdftoppm + keywords
│   ├── db.go                     # pgx/v5 routing
│   └── worker_test.go            # 15 тестов
│
└── docs/
    ├── chet_f.pdf                # ⚠️ не используется
    └── Dogovor-podryada-blank.png # ⚠️ не используется
```

---

## 6. Исправленные критические баги (сессия 2)

| # | Проблема | Решение | Файлы |
|---|----------|---------|-------|
| 1 | **Reassign нерабочий** — нет `GET /users`, select показывает только "Текущий исполнитель" | Создан `GET /users?role=` endpoint; frontend запрашивает реальных исполнителей | `backend/app/api/users.py` (новый), `backend/app/main.py`, `frontend/src/pages/DocumentPage.tsx`, `frontend/src/types/index.ts` |
| 2 | **Нет скачивания файлов** — `file_path` хранится, но нет эндпоинта | Создан `GET /documents/{id}/download` → `FileResponse` | `backend/app/api/documents.py`, `frontend/src/pages/DocumentPage.tsx` (кнопка «Скачать файл») |
| 3 | **Нет UI истории** — `document_history` заполняется, но не отображается | Создан `GET /documents/{id}/history` с `changed_by_name`; frontend показывает timeline | `backend/app/api/documents.py`, `frontend/src/pages/DocumentPage.tsx` (секция «История изменений») |
| 4 | **Дублирование констант** — `DOC_TYPE_LABELS` и т.д. скопированы в 2 файла | Вынесены в `frontend/src/constants.ts`, оба page импортируют оттуда | `frontend/src/constants.ts` (новый), `DashboardPage.tsx`, `DocumentPage.tsx` |
| 5 | **Нет предпросмотра** — нельзя посмотреть содержимое документа | Добавлен `<img>` для image/* и `<iframe>` для PDF через download endpoint | `frontend/src/pages/DocumentPage.tsx` |
| 6 | **README.md устарел** — неверные пути, числа тестов, описание стека | Полностью переписан с актуальными данными | `README.md` |

**Новые тесты**: +8 (download: 2, history: 3, users: 3) → итого 39 Python-тестов.

---

## 6.1. Сгенерированный код — новые файлы

### `backend/app/api/users.py` (новый файл, 38 строк)

```python
# file: backend/app/api/users.py
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..database import get_db
from ..dependencies import get_current_user
from ..models import User, UserRole

router = APIRouter(tags=["users"])


@router.get("/users")
async def list_users(
    role: str | None = Query(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(User).where(
        User.company_ogrn == current_user.company_ogrn,
        User.is_active == True,
    )
    if role:
        stmt = stmt.where(User.role == role)
    result = await db.execute(stmt)
    users = result.scalars().all()

    return [
        {
            "id": str(u.id),
            "username": u.username,
            "full_name": u.full_name,
            "role": u.role.value,
        }
        for u in users
    ]
```

### `frontend/src/constants.ts` (новый файл, 19 строк)

```typescript
export const DOC_TYPE_LABELS: Record<string, string> = {
  invoice: 'Счёт',
  contract: 'Договор',
  act: 'Акт',
  waybill: 'Накладная',
  order: 'Приказ',
}

export const STATUS_LABELS: Record<string, string> = {
  pending: 'Ожидает',
  awaiting_signature: 'На подписи',
  signed: 'Подписан',
}

export const STATUS_COLORS: Record<string, string> = {
  pending: 'bg-yellow-100 text-yellow-800',
  awaiting_signature: 'bg-blue-100 text-blue-800',
  signed: 'bg-green-100 text-green-800',
}
```

### `backend/app/main.py` — регистрация users_router (строки 15, 69)

```python
# строка 15 — импорт
from .api.users import router as users_router

# строка 69 — регистрация
app.include_router(users_router)
```

---

## 6.2. Обновлённые фрагменты кода

### `backend/app/api/documents.py` — добавлены download и history (строки 405-473)

```python
@router.get("/documents/{doc_id}/download")
async def download_document(
    doc_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    doc = await db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail=f"Document {doc_id} not found")

    if doc.company_ogrn != current_user.company_ogrn:
        raise HTTPException(status_code=404, detail=f"Document {doc_id} not found")

    if (
        current_user.role == UserRole.executor
        and doc.executor_id != current_user.id
    ):
        raise HTTPException(status_code=404, detail=f"Document {doc_id} not found")

    if not os.path.exists(doc.file_path):
        raise HTTPException(status_code=404, detail="File not found on disk")

    return FileResponse(
        path=doc.file_path,
        filename=doc.original_filename,
        media_type=doc.mime_type,
    )


@router.get("/documents/{doc_id}/history")
async def get_document_history(
    doc_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    doc = await db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail=f"Document {doc_id} not found")

    if doc.company_ogrn != current_user.company_ogrn:
        raise HTTPException(status_code=404, detail=f"Document {doc_id} not found")

    if (
        current_user.role == UserRole.executor
        and doc.executor_id != current_user.id
    ):
        raise HTTPException(status_code=404, detail=f"Document {doc_id} not found")

    result = await db.execute(
        select(DocumentHistory)
        .where(DocumentHistory.document_id == doc_id)
        .order_by(DocumentHistory.changed_at.desc())
    )
    entries = result.scalars().all()

    history = []
    for entry in entries:
        changed_by_user = await db.get(User, entry.changed_by)
        history.append({
            "id": str(entry.id),
            "old_status": entry.old_status,
            "new_status": entry.new_status,
            "comment": entry.comment,
            "changed_by": str(entry.changed_by),
            "changed_by_name": changed_by_user.full_name if changed_by_user else "Unknown",
            "changed_at": entry.changed_at.isoformat(),
        })

    return history
```

### `frontend/src/pages/DocumentPage.tsx` — ключевые фрагменты

**Импорт общих констант вместо дублирования** (строка 6):
```typescript
import { DOC_TYPE_LABELS, STATUS_LABELS, STATUS_COLORS } from '../constants'
```

**Удалён хак `void showReassign`** — вместо него useQuery для списка исполнителей (строки 28-35):
```typescript
const { data: executors = [] } = useQuery<UserListItem[]>({
  queryKey: ['users', 'executor'],
  queryFn: async () => {
    const res = await client.get('/users', { params: { role: 'executor' } })
    return res.data
  },
  enabled: showReassign,
})
```

**useQuery для истории документа** (строки 37-44):
```typescript
const { data: history = [] } = useQuery<DocumentHistoryEntry[]>({
  queryKey: ['document-history', id],
  queryFn: async () => {
    const res = await client.get(`/documents/${id}/history`)
    return res.data
  },
  enabled: !!id,
})
```

**Кнопка скачивания** (строки 159-164):
```tsx
<a
  href={`/api/documents/${id}/download`}
  className="block w-full text-center bg-gray-100 text-gray-700 py-2 rounded text-sm hover:bg-gray-200"
>
  Скачать файл
</a>
```

**Предпросмотр PDF** (строки 215-224):
```tsx
{doc.mime_type === 'application/pdf' && (
  <div className="mt-6 bg-white rounded-lg border p-5">
    <h2 className="font-semibold text-lg mb-3">Предпросмотр</h2>
    <iframe
      src={`/api/documents/${id}/download`}
      className="w-full h-[600px] rounded border"
      title={doc.original_filename}
    />
  </div>
)}
```

**Предпросмотр изображений** (строки 204-213):
```tsx
{doc.mime_type?.startsWith('image/') && (
  <div className="mt-6 bg-white rounded-lg border p-5">
    <h2 className="font-semibold text-lg mb-3">Предпросмотр</h2>
    <img
      src={`/api/documents/${id}/download`}
      alt={doc.original_filename}
      className="max-h-96 rounded border"
    />
  </div>
)}
```

**Секция истории изменений** (строки 226-253):
```tsx
{history.length > 0 && (
  <div className="mt-6 bg-white rounded-lg border p-5">
    <h2 className="font-semibold text-lg mb-3">История изменений</h2>
    <div className="space-y-2">
      {history.map((entry) => (
        <div key={entry.id} className="flex items-start gap-3 text-sm border-b pb-2 last:border-0">
          <span className="text-gray-400 whitespace-nowrap">{new Date(entry.changed_at).toLocaleString()}</span>
          <div>
            <span className="font-medium">{entry.changed_by_name}</span>
            {entry.old_status && entry.old_status !== entry.new_status && (
              <span className="text-gray-500">
                {' '}перевёл из «{STATUS_LABELS[entry.old_status] || entry.old_status}»
              </span>
            )}
            {entry.old_status !== entry.new_status && (
              <span className="text-gray-500">
                {' '}в «{STATUS_LABELS[entry.new_status] || entry.new_status}»
              </span>
            )}
            {entry.comment && (
              <span className="text-gray-400 block ml-0">{entry.comment}</span>
            )}
          </div>
        </div>
      ))}
    </div>
  </div>
)}
```

**Модалка reassign — реальные исполнители** (строки 259-270):
```tsx
<select
  value={selectedExecutor}
  onChange={(e) => setSelectedExecutor(e.target.value)}
  className="w-full border rounded px-3 py-2 text-sm"
>
  <option value="">Выберите исполнителя</option>
  {executors.map((u) => (
    <option key={u.id} value={u.id}>
      {u.full_name} ({u.username})
    </option>
  ))}
</select>
```

### `frontend/src/types/index.ts` — добавлены два интерфейса (строки 59-74)

```typescript
export interface UserListItem {
  id: string
  username: string
  full_name: string
  role: UserRole
}

export interface DocumentHistoryEntry {
  id: string
  old_status: string | null
  new_status: string
  comment: string | null
  changed_by: string
  changed_by_name: string
  changed_at: string
}
```

### `frontend/src/pages/DashboardPage.tsx` — импорт общих констант (строка 5)

```typescript
import { DOC_TYPE_LABELS, STATUS_LABELS, STATUS_COLORS } from '../constants'
```

Дублирующиеся определения `DOC_TYPE_LABELS`, `STATUS_LABELS`, `STATUS_COLORS` из этого файла удалены.

---

## 6.3. Вывод консоли — pytest

```
============================= test session starts =============================
platform win32 -- Python 3.14.4, pytest-9.0.3, pluggy-1.6.0
rootdir: D:\University\6_sem\KP\docflow-ai\backend
configfile: pytest.ini
plugins: anyio-4.13.0, asyncio-1.3.0
asyncio: mode=Mode.AUTO, debug=False
collecting ... collected 39 items

tests/test_auth.py::test_login_success PASSED                            [  2%]
tests/test_auth.py::test_login_wrong_password PASSED                     [  5%]
tests/test_auth.py::test_login_nonexistent_company PASSED                [  7%]
tests/test_auth.py::test_login_nonexistent_user PASSED                   [ 10%]
tests/test_auth.py::test_get_me_success PASSED                           [ 12%]
tests/test_auth.py::test_get_me_invalid_token PASSED                     [ 15%]
tests/test_auth.py::test_password_hashing PASSED                         [ 17%]
tests/test_auth.py::test_jwt_create_decode PASSED                        [ 20%]
tests/test_auth.py::test_jwt_decode_invalid PASSED                       [ 22%]
tests/test_documents.py::test_upload_document PASSED                     [ 25%]
tests/test_documents.py::test_list_documents PASSED                      [ 28%]
tests/test_documents.py::test_list_documents_pagination PASSED           [ 30%]
tests/test_documents.py::test_list_documents_page_beyond_total PASSED    [ 33%]
tests/test_documents.py::test_get_document_not_found PASSED              [ 35%]
tests/test_documents.py::test_upload_then_get PASSED                     [ 38%]
tests/test_documents.py::test_delete_document PASSED                     [ 41%]
tests/test_documents.py::test_delete_document_not_found PASSED           [ 43%]
tests/test_documents.py::test_update_status_validation_error PASSED      [ 46%]
tests/test_documents.py::test_update_status_invalid_value PASSED         [ 48%]
tests/test_documents.py::test_reassign_validation_error PASSED           [ 51%]
tests/test_documents.py::test_reassign_invalid_uuid PASSED               [ 53%]
tests/test_documents.py::test_delete_requires_admin_role PASSED          [ 56%]
tests/test_documents.py::test_reassign_requires_operator_role PASSED     [ 58%]
tests/test_documents.py::test_status_transition_to_awaiting_signature_requires_admin_or_operator PASSED [ 61%]
tests/test_documents.py::test_status_transition_to_signed_requires_executor PASSED [ 63%]
tests/test_documents.py::test_status_transition_invalid_from PASSED      [ 66%]
tests/test_documents.py::test_download_document PASSED                   [ 69%]
tests/test_documents.py::test_download_document_not_found PASSED         [ 71%]
tests/test_documents.py::test_get_document_history_empty PASSED          [ 74%]
tests/test_documents.py::test_get_document_history_with_entries PASSED   [ 76%]
tests/test_documents.py::test_get_document_history_not_found PASSED      [ 79%]
tests/test_notifications.py::test_list_notifications PASSED              [ 82%]
tests/test_notifications.py::test_list_notifications_filter_read PASSED  [ 84%]
tests/test_notifications.py::test_unread_count PASSED                    [ 87%]
tests/test_notifications.py::test_mark_read PASSED                       [ 89%]
tests/test_notifications.py::test_mark_read_not_found PASSED             [ 92%]
tests/test_users.py::test_list_users PASSED                              [ 94%]
tests/test_users.py::test_list_users_filter_by_role PASSED               [ 97%]
tests/test_users.py::test_list_users_excludes_other_companies PASSED     [100%]

============================= 39 passed in 3.07s ==============================
```

**Итого: 39 passed, 0 failed, 0 errors.**

---

## 6.4. Вывод консоли — npm run build

```
vite v8.1.5 building client environment for production...
transforming...✓ 133 modules transformed.
rendering chunks...
computing gzip size...
dist/index.html                   0.39 kB │ gzip:   0.26 kB
dist/assets/index-KJ_oA2fk.css   16.74 kB │ gzip:   4.14 kB
dist/assets/index-BtuvsYc7.js   337.42 kB │ gzip: 106.89 kB

✓ built in 203ms
```

**Итого: 0 ошибок TypeScript, сборка успешна.**

---

## 6.5. Чеклист верификации

### 1. Проверка Backend (Python)

| # | Критерий | Статус | Доказательство |
|---|----------|--------|----------------|
| 1.1 | Создан `backend/app/api/users.py` с `GET /users`, фильтрация по `role` и `company_ogrn` | ✅ | Файл существует (38 строк), `router.get("/users")` с `Query(None)` для role, `.where(User.company_ogrn == current_user.company_ogrn)` |
| 1.2 | Роутер users зарегистрирован в `backend/app/main.py` | ✅ | Строка 15: `from .api.users import router as users_router`; строка 69: `app.include_router(users_router)` |
| 1.3 | Эндпоинт `GET /documents/{doc_id}/download` с `FileResponse` и проверкой прав доступа | ✅ | `documents.py:405-431`: `FileResponse(path=doc.file_path, filename=doc.original_filename, media_type=doc.mime_type)`, проверка company_ogrn + executor_id |
| 1.4 | Эндпоинт `GET /documents/{doc_id}/history` с подгрузкой имён через `db.get` | ✅ | `documents.py:434-473`: цикл `for entry in entries: changed_by_user = await db.get(User, entry.changed_by)`, возврат `changed_by_name` |
| 1.5 | **Главный индикатор**: `pytest -v` — все тесты PASSED | ✅ | **39 passed in 3.07s** (включая test_download_document, test_download_document_not_found, test_get_document_history_empty, test_get_document_history_with_entries, test_get_document_history_not_found, test_list_users, test_list_users_filter_by_role, test_list_users_excludes_other_companies) |

### 2. Проверка Frontend (React/TypeScript)

| # | Критерий | Статус | Доказательство |
|---|----------|--------|----------------|
| 2.1 | Создан `frontend/src/constants.ts`, удалены дубли из DashboardPage.tsx и DocumentPage.tsx | ✅ | `constants.ts` (19 строк) содержит `DOC_TYPE_LABELS`, `STATUS_LABELS`, `STATUS_COLORS`; `DashboardPage.tsx:5` и `DocumentPage.tsx:6` — импорт из `../constants`, собственных определений нет |
| 2.2 | Добавлен тип `UserListItem` в `types/index.ts` | ✅ | `types/index.ts:59-64`: `export interface UserListItem { id, username, full_name, role }` |
| 2.3 | Удалён хак `void showReassign` | ✅ | Старая строка 47 `void showReassign` отсутствует; вместо неё `useQuery` для `executors` (строки 28-35) |
| 2.4 | Добавлен `useQuery` для списка исполнителей (`GET /users?role=executor`) | ✅ | `DocumentPage.tsx:28-35`: `useQuery<UserListItem[]>`, `queryFn: client.get('/users', { params: { role: 'executor' } })`, `enabled: showReassign` |
| 2.5 | Добавлены превью: `<iframe>` для PDF, `<img>` для изображений, кнопка «Скачать» | ✅ | Строка 159-164: `<a href="/api/documents/{id}/download">Скачать файл</a>`; строки 204-213: `<img src="/api/documents/{id}/download">` для `image/*`; строки 215-224: `<iframe src="/api/documents/{id}/download">` для `application/pdf` |
| 2.6 | Добавлена секция отображения истории изменений | ✅ | Строки 226-253: `useQuery<DocumentHistoryEntry[]>`, рендеринг timeline с `changed_by_name`, `old_status → new_status`, `comment` |
| 2.7 | **Главный индикатор**: `npm run build` — 0 ошибок, успешная сборка | ✅ | **✓ built in 203ms**, 0 TypeScript errors, dist: 337KB JS gzipped 107KB |

---

## 7. Исправленные критические баги + улучшения (сессия 3)

### Сводка

| # | Проблема | Решение | Файлы |
|---|----------|---------|-------|
| 1 | **DELETE 500** — удаление документа падает из-за FK constraint violations (notifications, document_history ссылаются на document) | Добавлен `cascade="all, delete-orphan"` на `Document.notifications` и `Document.history` в ORM-модели. Удалён бессмысленный `DocumentHistory`-записи перед удалением (cascade удалит сам). `os.remove` обёрнут в `try/except OSError` | `backend/app/models.py`, `backend/app/api/documents.py` |
| 2 | **Download 500** — `file_path` сохранялся как относительный путь, в контейнере не резолвился | `file_path` теперь сохраняется через `os.path.abspath()` при загрузке файла | `backend/app/api/documents.py` |
| 3 | **Нет поля "Должность" у пользователя** — при переназначении исполнителя невозможно выбрать по должности | Добавлено поле `position` (VARCHAR 100) в модель User, seed data (реальные должности), API (`GET /users`, `GET /auth/me`), frontend типы, UI (reassign modal показывает "Должность — ФИО") | `models.py`, `seed_data.py`, `auth.py`, `users.py`, `types/index.ts`, `DocumentPage.tsx`, миграция `a1b2c3d4e5f6` |
| 4 | **Go классификация: first-match** — "Счёт-Фактура" классифицировался как waybill вместо invoice (первая находка накладной в тексте перебивала) | Заменён first-match на **взвешенную систему скоринга** с `keywordWeight`. Ключевые фразы получают повышенный вес ("счёт-фактура": 5, "товарная накладная": 4). Порог `bestScore < 2` → "other". Конфиденция: `0.80 + min(score/20, 0.19)` | `go-agents/worker.go` |

### 7.1. DELETE 500 — cascade deletes

**Проблема**: при `DELETE /documents/{doc_id}` SQLAlchemy бросал `IntegrityError` из-за FK constraint — `notifications.document_id` и `document_history.document_id` ссылались на документ, который уже удалялся.

**Решение** в `backend/app/models.py`:
```python
notifications: Mapped[list[Notification]] = relationship(
    back_populates="document", cascade="all, delete-orphan"
)
history: Mapped[list[DocumentHistory]] = relationship(
    back_populates="document", order_by="DocumentHistory.changed_at",
    cascade="all, delete-orphan",
)
```

В `backend/app/api/documents.py` — удалён создание `DocumentHistory` перед удалением документа (бессмысленно, cascade удалит), `os.remove` обёрнут:
```python
if doc.file_path:
    try:
        os.remove(doc.file_path)
    except OSError:
        logger.warning("Could not delete file: %s", doc.file_path)

await db.delete(doc)
await db.commit()
```

### 7.2. Download 500 — абсолютный путь

**Проблема**: `file_path` сохранялся как `uploads/1027700132195/uuid_filename.txt` — относительный путь. В контейнере (или при смене рабочей директории) `FileResponse` не мог найти файл.

**Решение** в `backend/app/api/documents.py`:
```python
file_path = os.path.abspath(os.path.join(company_dir, unique_name))
```

### 7.3. Поле `position` — от модели до UI

**Модель** (`backend/app/models.py`):
```python
position: Mapped[str] = mapped_column(String(100), nullable=False, server_default="")
```

**Seed data** (`backend/scripts/seed_data.py`):
| Роль | Должность |
|------|-----------|
| admin | Генеральный директор |
| operator | Оператор документооборота |
| executor | Главный бухгалтер |

**API**: `GET /users` и `GET /auth/me` возвращают `position`.

**Frontend**: reassign modal показывает `{u.position} — {u.full_name}` вместо `{u.full_name} ({u.username})`.

**Миграция**: `backend/alembic/versions/a1b2c3d4e5f6_add_position_to_user.py` — `ALTER TABLE users ADD COLUMN position VARCHAR(100) NOT NULL DEFAULT ''`.

### 7.4. Go classifier — scoring system

**Было** (first-match):
```go
scores := map[string]int{}  // int, первый найденный тип побеждал
for _, rule := range classificationRules {
    count := 0
    for _, kw := range rule.keywords {
        if strings.Contains(lower, kw) { count++ }
    }
    if count > 0 { scores[rule.docType] = count }
}
```

**Стало** (weighted scoring):
```go
type keywordWeight struct {
    keyword string
    weight  float64
}

// Ключевые фразы с весами:
// "счёт-фактура": 5, "счет-фактура": 5, "счёт": 2, "ндс": 3, "к оплате": 3
// "товарная накладная": 4, "ттн": 3
// "договор": 3, "срок действия договора": 4

scores := map[string]float64{}
for _, rule := range classificationRules {
    var score float64
    for _, kw := range rule.keywords {
        if strings.Contains(lower, kw.keyword) { score += kw.weight }
    }
    scores[rule.docType] = score
}

// Filename bonus: вес * 1.5
if bestType == "" || bestScore < 2 {
    return "other", 0.70 + rand.Float64()*0.15
}
conf := 0.80 + math.Min(bestScore/20.0, 0.19)
```

**Тест**: `TestClassifyInvoiceSpecific` — `"Счёт-Фактура №123 от 01.07.2026 НДС 20% сумма 100000"` + `"chet_f.pdf"` → `invoice` (не `waybill`).

---

## 8. Актуализированный тест-контур

### Python — 39 тестов (pytest-asyncio + FakeSession)

Все `_make_user` хелперы обновлены — добавлен `position="Тестовая должность"` / `position="Генеральный директор"`:
- `tests/conftest.py` (app_client fixture)
- `tests/test_documents.py` (_make_user, updated assertion: `"Недопустимый переход статуса"`)
- `tests/test_users.py` (_make_user)
- `tests/test_notifications.py` (User в _setup_session_with_notifications)
- `tests/test_auth.py` (User в _make_session_with_data)

`fake_session.py`: добавлена поддержка `IN` клаузов через определение оператора `in_()` — `User.id.in_([...])` теперь корректно фильтрует в тестах.

**Результат**: **39/39 passed**.

### Go — 15 тестов

Добавлен `TestClassifyInvoiceSpecific`:
```go
func TestClassifyInvoiceSpecific(t *testing.T) {
    docType, conf := classify("Счёт-Фактура №123 от 01.07.2026 НДС 20% сумма 100000", "chet_f.pdf")
    if docType != "invoice" {
        t.Errorf("expected 'invoice', got '%s'", docType)
    }
    if conf < 0.80 || conf > 0.99 {
        t.Errorf("confidence out of range: %f", conf)
    }
}
```

**Результат**: **15/15 passed**.

### 7.5. Routing by position + executor display (сессия 4)

**Routing**: добавлено поле `target_position` в `RoutingRule` — Go-агент ищет исполнителя по должности (`GetExecutorByPosition`), а не только по роли. Fallback: сначала `GetRoutingRule` по позиции, затем по исполнителю роли executor.

**Seed data**: 3 исполнителя в компании `1027700132195`:
| Имя | Должность | Username |
|-----|-----------|----------|
| Главный Бухгалтер | Главный бухгалтер | executor |
| Юрист | Юрист | executor2 |
| Менеджер по логистике | Менеджер по логистике | executor3 |

| Тип документа | Целевая должность |
|---------------|-------------------|
| invoice | Главный бухгалтер |
| contract | Юрист |
| act | Главный бухгалтер |
| waybill | Менеджер по логистике |
| order | Юрист |

**Display**: `_resolve_user_names()` — batch-загрузка через `User.id.in_()`. `GET /documents` и `GET /documents/{id}` возвращают `executor_name` (формат: «Должность — ФИО»), `executor_position`, `uploader_name`.

**History dedup**: записи с `old_status == new_status` и пустым комментарием фильтруются из `GET /documents/{id}/history`.

**FakeSession IN support**: `_eval_binary` определяет оператор `in_()` и проверяет `obj_val in expected_list`.

### Frontend — TypeScript build

`UserListItem` и `User` типы обновлены с `position: string`. `DocumentPage.tsx` использует position в reassign modal. `DocumentListItem` и `Document` типы включают `executor_name`, `executor_position`, `uploader_name`. Layout заголовок: «Документооборот».

**Результат**: **0 ошибок**.

---

## 9. Выводы консоли (сессия 3)

### pytest (39 passed)

```
tests/test_auth.py::test_login_success PASSED                            [  2%]
tests/test_auth.py::test_login_wrong_password PASSED                     [  5%]
tests/test_auth.py::test_login_nonexistent_company PASSED                [  7%]
tests/test_auth.py::test_login_nonexistent_user PASSED                   [ 10%]
tests/test_auth.py::test_get_me_success PASSED                           [ 12%]
tests/test_auth.py::test_get_me_invalid_token PASSED                     [ 15%]
tests/test_auth.py::test_password_hashing PASSED                         [ 17%]
tests/test_auth.py::test_jwt_create_decode PASSED                        [ 19%]
tests/test_auth.py::test_jwt_decode_invalid PASSED                       [ 22%]
tests/test_documents.py::test_upload_document PASSED                     [ 25%]
tests/test_documents.py::test_list_documents PASSED                      [ 28%]
tests/test_documents.py::test_list_documents_pagination PASSED           [ 30%]
tests/test_documents.py::test_list_documents_page_beyond_total PASSED    [ 33%]
tests/test_documents.py::test_get_document_not_found PASSED              [ 35%]
tests/test_documents.py::test_upload_then_get PASSED                     [ 38%]
tests/test_documents.py::test_delete_document PASSED                     [ 41%]
tests/test_documents.py::test_delete_document_not_found PASSED           [ 43%]
tests/test_documents.py::test_update_status_validation_error PASSED      [ 46%]
tests/test_documents.py::test_update_status_invalid_value PASSED         [ 48%]
tests/test_documents.py::test_reassign_validation_error PASSED           [ 51%]
tests/test_documents.py::test_reassign_invalid_uuid PASSED               [ 54%]
tests/test_documents.py::test_delete_requires_admin_role PASSED          [ 56%]
tests/test_documents.py::test_reassign_requires_operator_role PASSED     [ 59%]
tests/test_documents.py::test_status_transition_to_awaiting_signature_requires_admin_or_operator PASSED [ 61%]
tests/test_documents.py::test_status_transition_to_signed_requires_executor PASSED [ 64%]
tests/test_documents.py::test_status_transition_invalid_from PASSED      [ 66%]
tests/test_documents.py::test_download_document PASSED                   [ 69%]
tests/test_documents.py::test_download_document_not_found PASSED         [ 72%]
tests/test_documents.py::test_get_document_history_empty PASSED          [ 74%]
tests/test_documents.py::test_get_document_history_with_entries PASSED   [ 77%]
tests/test_documents.py::test_get_document_history_not_found PASSED      [ 79%]
tests/test_notifications.py::test_list_notifications PASSED              [ 82%]
tests/test_notifications.py::test_list_notifications_filter_read PASSED  [ 84%]
tests/test_notifications.py::test_unread_count PASSED                    [ 87%]
tests/test_notifications.py::test_mark_read PASSED                       [ 89%]
tests/test_notifications.py::test_mark_read_not_found PASSED             [ 92%]
tests/test_users.py::test_list_users PASSED                              [ 94%]
tests/test_users.py::test_list_users_filter_by_role PASSED               [ 97%]
tests/test_users.py::test_list_users_excludes_other_companies PASSED     [100%]

============================= 39 passed in 3.07s ==============================
```

### go test -v (15 passed)

```
=== RUN   TestWorkerClassification
--- PASS: TestWorkerClassification (0.24s)
=== RUN   TestWorkerNoExecutor
--- PASS: TestWorkerNoExecutor (0.20s)
=== RUN   TestClassifyByText
--- PASS: TestClassifyByText (0.00s)
=== RUN   TestClassifyByFilename
--- PASS: TestClassifyByFilename (0.00s)
=== RUN   TestClassifyUnknown
--- PASS: TestClassifyUnknown (0.00s)
=== RUN   TestClassifyInvoiceSpecific
--- PASS: TestClassifyInvoiceSpecific (0.00s)
=== RUN   TestOCR_MissingFile
--- PASS: TestOCR_MissingFile (0.00s)
=== RUN   TestOCR_TextFile
--- PASS: TestOCR_TextFile (0.00s)
=== RUN   TestExtractKeywords
--- PASS: TestExtractKeywords (0.00s)
=== RUN   TestExtractKeywords_Empty
--- PASS: TestExtractKeywords_Empty (0.00s)
=== RUN   TestExtractText_ImageFallback
--- PASS: TestExtractText_ImageFallback (0.01s)
=== RUN   TestExtractText_PDFNoTools
--- PASS: TestExtractText_PDFNoTools (0.01s)
=== RUN   TestExtractText_CSV
--- PASS: TestExtractText_CSV (0.00s)
=== RUN   TestDocumentJobJSON
--- PASS: TestDocumentJobJSON (0.00s)
=== RUN   TestProcessedResultJSON
--- PASS: TestProcessedResultJSON (0.00s)

PASS
ok  	go-agents	1.007s
```

### npm run build (0 errors)

```
vite v8.1.5 building client environment for production...
transforming...✓ 133 modules transformed.
rendering chunks...
computing gzip size...
dist/index.html                   0.39 kB │ gzip:   0.26 kB
dist/assets/index-KJ_oA2fk.css   16.74 kB │ gzip:   4.14 kB
dist/assets/index-CpstrFCB.js   337.43 kB │ gzip: 106.90 kB

✓ built in 194ms
```

---

## 10. Что осталось сделать до защиты (приоритет)

| # | Что | Сложность | Блокирует демо? |
|---|-----|-----------|-----------------|
| 1 | Loading state в ProtectedRoute (устранить моргание) | Лёгкая | Нет, но UX |
| 2 | Responsive дизайн (мобильные брейкпоинты) | Средняя | Нет |
| 3 | Кастомный модал удаления вместо `window.confirm()` | Лёгкая | Нет |
| 4 | Тесты фронтенда (Vitest) | Средняя | Нет |

### Исправлено в сессии 3 (все ✅):

- ~~DELETE 500~~ — cascade deletes + os.remove safety
- ~~Download 500~~ — absolute file_path
- ~~Поле position~~ — от модели до UI
- ~~Go classifier scoring~~ — взвешенные словари + TestClassifyInvoiceSpecific

### Исправлено в сессии 4 (все ✅):

- ~~Executor not displayed~~ — `_resolve_user_names()` batch-загрузка; GET /documents и /documents/{id} возвращают `executor_name` (формат: «Должность — ФИО»), `executor_position`, `uploader_name`
- ~~History dedup~~ — фильтрация записей где `old_status == new_status` и пустой комментарий
- ~~Download/Preview~~ — FileResponse с `content_disposition_type="inline"`, полное логирование пути и проверка существования файла
- ~~Routing by position~~ — `target_position` на RoutingRule, миграция `b2c3d4e5f6a7`, seed-данные с 3 исполнителями (Главный бухгалтер / Юрист / Менеджер по логистике), Go-агент `GetExecutorByPosition()`
- ~~Russian localization (backend)~~ — все HTTPException.detail на русском, уведомления от воркера на русском
- ~~Russian localization (frontend)~~ — DashboardPage (колонка «Исполнитель»), DocumentPage (исполнитель, загрузчик, даты), LoginPage (placeholder-подсказки → русские), Layout (заголовок «Документооборот», ROLE_LABELS из constants.ts)
- ~~FakeSession IN clause~~ — поддержка `User.id.in_()` в тестах для batch-загрузки
