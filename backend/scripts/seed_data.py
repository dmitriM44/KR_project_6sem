# file: backend/scripts/seed_data.py
"""
Seed script: заполняет БД тестовыми компаниями, пользователями и правилами маршрутизации.

Запуск:
    cd backend
    python -m scripts.seed_data
"""
from __future__ import annotations

import asyncio
import sys
import uuid
from pathlib import Path

import bcrypt as bcrypt_lib
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings
from app.database import Base, async_session, engine
from app.models import (
    Company,
    DocType,
    Document,
    DocumentStatus,
    Notification,
    RoutingRule,
    User,
    UserRole,
)

# ── Тестовые данные ───────────────────────────────────────────────────

COMPANIES = [
    {
        "ogrn": "1027700132195",
        "inn": "7701234567",
        "kpp": "770101001",
        "legal_name": 'ООО "Альфа-Документы"',
        "legal_address": "г. Москва, ул. Ленина, д. 10",
    },
    {
        "ogrn": "1027700067174",
        "inn": "7809876543",
        "kpp": "780101001",
        "legal_name": 'ООО "Бета-Контракты"',
        "legal_address": "г. СанктПетербург, Невский пр., д. 25",
    },
    {
        "ogrn": "1027700126762",
        "inn": "5401234567",
        "kpp": "540101001",
        "legal_name": 'АО "Гамма-Отчёты"',
        "legal_address": "г. Новосибирск, Красный пр., д. 55",
    },
]

USERS_PER_COMPANY = [
    {"username": "admin",       "password": "admin123",     "full_name": "Иванов Иван Иванович",       "role": UserRole.admin,    "position": "Генеральный директор"},
    {"username": "operator",    "password": "operator123",  "full_name": "Петров Пётр Петрович",        "role": UserRole.operator, "position": "Оператор документооборота"},
    {"username": "executor",    "password": "executor123",  "full_name": "Сидоров Сидор Сидорович",     "role": UserRole.executor, "position": "Главный бухгалтер"},
    {"username": "executor2",   "password": "executor123",  "full_name": "Козлов Кирилл Кириллович",   "role": UserRole.executor, "position": "Юрист"},
    {"username": "executor3",   "password": "executor123",  "full_name": "Николаев Никита Николаевич",  "role": UserRole.executor, "position": "Менеджер по логистике"},
]

ROUTING_BY_DOC_TYPE = {
    DocType.invoice: "Главный бухгалтер",
    DocType.contract: "Юрист",
    DocType.act: "Главный бухгалтер",
    DocType.waybill: "Менеджер по логистике",
    DocType.order: "Юрист",
}


async def seed():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    print("[seed] Tables created")

    async with async_session() as session:
        # ── Companies ──
        for c in COMPANIES:
            existing = await session.get(Company, c["ogrn"])
            if not existing:
                session.add(Company(**c))
        await session.commit()
        print(f"[seed] {len(COMPANIES)} companies inserted")

        # ── Users ──
        created_users: list[User] = []
        for company in COMPANIES:
            for u in USERS_PER_COMPANY:
                stmt = select(User).where(
                    User.company_ogrn == company["ogrn"],
                    User.username == u["username"],
                )
                result = await session.execute(stmt)
                if result.scalar_one_or_none() is None:
                    user = User(
                        company_ogrn=company["ogrn"],
                        username=u["username"],
                        password_hash=bcrypt_lib.hashpw(u["password"].encode(), bcrypt_lib.gensalt()).decode(),
                        full_name=u["full_name"],
                        role=u["role"],
                        position=u["position"],
                    )
                    session.add(user)
                    created_users.append(user)
        await session.commit()
        print(f"[seed] {len(created_users)} users inserted")

        # ── Routing Rules ──
        rules_count = 0
        for company in COMPANIES:
            for doc_type in DocType:
                stmt = select(RoutingRule).where(
                    RoutingRule.company_ogrn == company["ogrn"],
                    RoutingRule.doc_type == doc_type,
                )
                result = await session.execute(stmt)
                if result.scalar_one_or_none() is None:
                    rule = RoutingRule(
                        company_ogrn=company["ogrn"],
                        doc_type=doc_type,
                        target_role=UserRole.executor,
                        target_position=ROUTING_BY_DOC_TYPE.get(doc_type),
                        priority=0,
                        is_active=True,
                    )
                    session.add(rule)
                    rules_count += 1
        await session.commit()
        print(f"[seed] {rules_count} routing rules inserted")

        # ── Verification ──
        companies_count = len((await session.execute(select(Company))).scalars().all())
        users_count = len((await session.execute(select(User))).scalars().all())
        rules_total = len((await session.execute(select(RoutingRule))).scalars().all())
        docs_count = len((await session.execute(select(Document))).scalars().all())
        notif_count = len((await session.execute(select(Notification))).scalars().all())

        print("\n" + "=" * 50)
        print("SEED VERIFICATION")
        print("=" * 50)
        print(f"  Companies:        {companies_count}")
        print(f"  Users:            {users_count}")
        print(f"  Routing Rules:    {rules_total}")
        print(f"  Documents:        {docs_count}")
        print(f"  Notifications:    {notif_count}")
        print("=" * 50)

        # ── Print all users ──
        all_users = (await session.execute(select(User))).scalars().all()
        print("\nUsers:")
        for u in all_users:
            print(f"  [{u.role.value:10s}] {u.username:10s} | {u.full_name:30s} | company={u.company_ogrn}")

        # ── Print all routing rules ──
        all_rules = (await session.execute(select(RoutingRule))).scalars().all()
        print("\nRouting Rules:")
        for r in all_rules:
            print(f"  {r.company_ogrn} | {r.doc_type.value:10s} -> {r.target_role.value:10s} pos={r.target_position or '-':20s} (priority={r.priority}, active={r.is_active})")

        print("\n[seed] Done!")


if __name__ == "__main__":
    asyncio.run(seed())
