### DocFlow AI
Система документооборота с ИИ-классификацией (DEMO)

## Стек
- **Backend**: Python (FastAPI, Pydantic V2, LangChain, Polars)
- **Agents**: Go (Gin, NATS, goroutines/channels)
- **Frontend**: HTMX + Tailwind CSS
- **Infra**: Docker Compose, NATS JetStream, SQLite

## 🛠 Быстрый старт
`bash
docker compose up --build
`
## Аналитика
Дашборд Polars доступен по `/analytics/docs`

## PROMPT_LOG
Учёт всех обращений к AI-ассистентам ведётся в [PROMPT_LOG.md]
