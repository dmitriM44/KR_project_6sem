"""
Generate synthetic documents, history and notifications for demo/testing.

Usage:
    cd backend
    python -m scripts.generate_synthetic_data [--clean] [--seed N]
"""
from __future__ import annotations

import argparse
import asyncio
import random
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import async_session, engine, Base
from app.models import (
    Company,
    DocType,
    Document,
    DocumentHistory,
    DocumentStatus,
    Notification,
    NotificationType,
    User,
    UserRole,
)

# ── Constants ─────────────────────────────────────────────────────────

DOC_TYPE_DIST = [
    (DocType.invoice, 0.40),
    (DocType.contract, 0.20),
    (DocType.act, 0.20),
    (DocType.waybill, 0.15),
    (DocType.order, 0.05),
]

STATUS_DIST = [
    (DocumentStatus.pending, 0.10),
    (DocumentStatus.awaiting_signature, 0.30),
    (DocumentStatus.signed, 0.60),
]

DATE_START = datetime(2026, 6, 1, tzinfo=timezone.utc)
DATE_END = datetime(2026, 7, 19, 23, 59, 59, tzinfo=timezone.utc)

MIME_TYPES = [
    ("application/pdf", 0.70),
    ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", 0.25),
    ("application/msword", 0.05),
]

FILE_SIZES = {
    DocType.invoice:  (50_000, 200_000),
    DocType.contract: (100_000, 500_000),
    DocType.act:      (50_000, 300_000),
    DocType.waybill:  (80_000, 250_000),
    DocType.order:    (30_000, 150_000),
}

FILENAME_TEMPLATES = {
    DocType.invoice: [
        "Schet-{num}_ot_{date}.pdf",
        "Invoice_{num}_{dmy}.pdf",
        "Счёт_на_оплату_{num}.pdf",
        "Счёт_фактура_{num}_ot_{date}.docx",
        "Schet-faktura_{num}.pdf",
    ],
    DocType.contract: [
        "Dogovor_{num}_ot_{date}.pdf",
        "Contract_{num}_{dmy}.docx",
        "Договор_{num}_оказания_услуг.pdf",
        "Договор_{num}_поставки.pdf",
        "Dogovor_postavki_{num}.pdf",
    ],
    DocType.act: [
        "Akt_{num}_ot_{date}.pdf",
        "Act_{num}_priemki.pdf",
        "Акт_выполненных_работ_{num}.docx",
        "Akt_vipolnennyh_rabot_{num}.pdf",
        "Act_priemki_{num}.pdf",
    ],
    DocType.waybill: [
        "Nakladnaya_{num}_ot_{date}.pdf",
        "Waybill_{num}_TTN.docx",
        "Товарная_накладная_{num}.pdf",
        "Nakladnaya_TTN_{num}.pdf",
        "Waybill_{num}.pdf",
    ],
    DocType.order: [
        "Prikaz_{num}_ot_{date}.pdf",
        "Order_{num}_{dmy}.docx",
        "Приказ_{num}_о_назначении.pdf",
        "Prikaz_o_naznachenii_{num}.pdf",
        "Order_{num}.pdf",
    ],
}

KEYWORDS = {
    DocType.invoice: [
        "оплата", "счёт", "НДС", "сумма", "банковские реквизиты",
        "плательщик", "получатель", "платёжное поручение", "invoice",
        "счёт-фактура", "к оплате", "срок оплаты",
    ],
    DocType.contract: [
        "договор", "стороны", "обязательства", "сроки", "ответственность",
        "подпись", "предмет договора", "условия", "расторжение", "штраф",
        "гарантия", "конфиденциальность",
    ],
    DocType.act: [
        "акт", "выполненные работы", "приёмка", "услуги", "подписание",
        "объём работ", "качество", "сроки выполнения", "приёмочный",
        "акт о выполнении",
    ],
    DocType.waybill: [
        "накладная", "товар", "груз", "перевозка", "отправитель",
        "получатель", "ТТН", "транспортная накладная", "количество",
        "стоимость груза", "маршрут",
    ],
    DocType.order: [
        "приказ", "распоряжение", "назначить", "утвердить", "руководитель",
        "приказ по организации", "внутренний приказ", "приказ о назначении",
        "приказ о переводе", "приказ об увольнении",
    ],
}

EXTRACTED_TEXT = {
    DocType.invoice: [
        "СЧЁТ НА ОПЛАТУ №{num} от {date}\nПлательщик: ООО «Компания\"\nПолучатель: ООО «Партнёр»\nСумма: {summa} руб.\nНДС 20%: {nds} руб.",
        "СЧЁТ-ФАКТУРА №{num} от {date}\nПоставщик: ИП Иванов\nПокупатель: ООО «Фирма»\nСумма без НДС: {summa} руб.\nНДС: {nds} руб.\nИтого: {total} руб.",
    ],
    DocType.contract: [
        "ДОГОВОР №{num} от {date}\nПредмет договора: оказание консультационных услуг\nСтороны: Заказчик и Исполнитель\nСрок действия: с {date} по 31.12.2026\nСтоимость: {summa} руб.",
        "ДОГОВОР №{num} от {date}\nО поставке товара\nПоставщик обязуется поставить товар в срок до {delivery}\nСумма: {summa} руб.\nУсловия оплаты: в течение 30 дней",
    ],
    DocType.act: [
        "АКТ №{num} от {date}\nо выполненных работах\nЗаказчик принял, Исполнитель сдал\nОбъём работ: 100%\nДата подписания: {date}\nСумма: {summa} руб.",
        "АКТ ПРИЁМКИ №{num} от {date}\nпо договору №{contract_num}\nРаботы выполнены в полном объёме\nПретензий нет\nСумма к оплате: {summa} руб.",
    ],
    DocType.waybill: [
        "ТОВАРНАЯ НАКЛАДНАЯ №{num} от {date}\nОтправитель: ООО «Склад»\nПолучатель: ООО «Магазин»\nТовар: электронные компоненты\nКоличество: {qty} шт.\nСумма: {summa} руб.",
        "ТРАНСПОРТНАЯ НАКЛАДНАЯ ТТН №{num} от {date}\nМаршрут: Москва — Санкт-Петербург\nГруз: строительные материалы\nВес: {weight} кг\nСтоимость перевозки: {summa} руб.",
    ],
    DocType.order: [
        "ПРИКАЗ №{num} от {date}\nО назначении ответственного лица\nНазначить: Сидоров С.С. ответственным за ведение документооборота\nОснование: штатное расписание",
        "ПРИКАЗ №{num} от {date}\nОб утверждении регламента работы\nУтвердить регламент работы с документами\nСрок: бессрочно\nПодпись руководителя: _______________",
    ],
}

COMPANY_NAMES = {
    "1027700132195": 'ООО «Альфа-Документы»',
    "1027700067174": 'ООО «Бета-Контракты»',
    "1027700126762": 'АО «Гамма-Отчёты»',
}


# ── Helpers ───────────────────────────────────────────────────────────

def weighted_choice(items: list[tuple], rng: random.Random):
    r = rng.random()
    cumulative = 0.0
    for item, weight in items:
        cumulative += weight
        if r <= cumulative:
            return item
    return items[-1][0]


def random_date(start: datetime, end: datetime, rng: random.Random) -> datetime:
    delta = end - start
    seconds = int(delta.total_seconds() * rng.random())
    return start + timedelta(seconds=seconds)


def generate_filename(doc_type: DocType, index: int, date: datetime, rng: random.Random) -> str:
    templates = FILENAME_TEMPLATES[doc_type]
    tpl = rng.choice(templates)
    num = rng.randint(100, 9999)
    return tpl.format(
        num=num,
        date=date.strftime("%d.%m.%Y"),
        dmy=date.strftime("%d%m%y"),
    )


def generate_keywords(doc_type: DocType, rng: random.Random) -> str:
    words = KEYWORDS[doc_type]
    k = rng.randint(5, min(12, len(words)))
    return ", ".join(rng.sample(words, k))


def generate_extracted_text(doc_type: DocType, rng: random.Random) -> str | None:
    if rng.random() > 0.20:
        return None
    templates = EXTRACTED_TEXT[doc_type]
    tpl = rng.choice(templates)
    num = rng.randint(100, 9999)
    date = random_date(DATE_START, DATE_END, rng)
    summa = rng.randint(10_000, 5_000_000)
    nds = int(summa * 0.2)
    return tpl.format(
        num=num,
        date=date.strftime("%d.%m.%Y"),
        summa=f"{summa:,}".replace(",", " "),
        nds=f"{nds:,}".replace(",", " "),
        total=f"{summa + nds:,}".replace(",", " "),
        delivery=(date + timedelta(days=rng.randint(14, 60))).strftime("%d.%m.%Y"),
        contract_num=rng.randint(100, 9999),
        qty=rng.randint(10, 5000),
        weight=rng.randint(100, 50000),
    )


# ── Main generator ───────────────────────────────────────────────────

async def generate_synthetic_data(seed: int = 42, clean: bool = False):
    rng = random.Random(seed)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with async_session() as session:
        companies = (await session.execute(select(Company))).scalars().all()
        users = (await session.execute(select(User))).scalars().all()

        if not companies:
            print("ERROR: No companies found. Run seed_data.py first.")
            return

        company_ogrns = [c.ogrn for c in companies]

        users_by_company: dict[str, dict[str, User]] = {}
        for u in users:
            users_by_company.setdefault(u.company_ogrn, {})[u.role.value] = u
            if u.role == UserRole.executor:
                key = f"executor_{u.position}"
                users_by_company[u.company_ogrn][key] = u

        if clean:
            await session.execute(delete(Notification))
            await session.execute(delete(DocumentHistory))
            await session.execute(delete(Document))
            await session.commit()
            print("[clean] Deleted all documents, history and notifications")

        # Check existing count
        existing = (await session.execute(select(func.count(Document.id)))).scalar() or 0
        if existing > 0:
            print(f"[warn] {existing} documents already exist. Adding more.")

        total_docs = 0
        total_history = 0
        total_notifs = 0
        status_counts = {s.value: 0 for s in DocumentStatus}
        type_counts = {t.value: 0 for t in DocType}
        notif_read = 0
        notif_unread = 0

        for ogrn in company_ogrns:
            company_users = users_by_company.get(ogrn, {})
            admin = company_users.get("admin")
            operator = company_users.get("operator")
            executors = [v for k, v in company_users.items() if k.startswith("executor_")]
            if not executors:
                executors = [v for k, v in company_users.items() if k == "executor"]
            if not admin or not executors:
                print(f"[skip] Company {ogrn}: missing admin or executors")
                continue

            uploader_candidates = [admin, operator]
            num_docs = rng.randint(100, 150)
            print(f"[gen] Company {ogrn}: generating {num_docs} documents...")

            batch_docs = []
            batch_history = []
            batch_notifs = []

            for i in range(num_docs):
                doc_type = weighted_choice(DOC_TYPE_DIST, rng)
                status = weighted_choice(STATUS_DIST, rng)
                uploaded_at = random_date(DATE_START, DATE_END, rng)
                uploader = rng.choice(uploader_candidates)
                executor = rng.choice(executors)

                filename = generate_filename(doc_type, i, uploaded_at, rng)
                mime = weighted_choice(MIME_TYPES, rng)
                size_lo, size_hi = FILE_SIZES[doc_type]
                file_size = rng.randint(size_lo, size_hi)

                doc = Document(
                    id=uuid.uuid4(),
                    company_ogrn=ogrn,
                    uploader_id=uploader.id,
                    executor_id=executor.id if status != DocumentStatus.pending else None,
                    original_filename=filename,
                    file_path=f"/app/uploads/{ogrn}/synthetic_{uuid.uuid4().hex[:8]}",
                    file_size=file_size,
                    mime_type=mime,
                    doc_type=doc_type,
                    status=status,
                    extracted_text=generate_extracted_text(doc_type, rng),
                    keywords=generate_keywords(doc_type, rng),
                    confidence=round(0.80 + rng.random() * 0.19, 2) if status != DocumentStatus.pending else None,
                    uploaded_at=uploaded_at,
                    processed_at=uploaded_at + timedelta(minutes=rng.randint(3, 30)) if status != DocumentStatus.pending else None,
                    signed_at=(uploaded_at + timedelta(days=rng.randint(1, 14), hours=rng.randint(1, 12))) if status == DocumentStatus.signed else None,
                    signed_by=executor.id if status == DocumentStatus.signed else None,
                )
                batch_docs.append(doc)
                type_counts[doc_type.value] += 1
                status_counts[status.value] += 1

                # ── History entries ──
                h_time = uploaded_at

                # Entry 1: creation
                batch_history.append(DocumentHistory(
                    id=uuid.uuid4(),
                    document_id=doc.id,
                    changed_by=uploader.id,
                    old_status=None,
                    new_status="pending",
                    comment="Загружен",
                    changed_at=h_time,
                ))
                total_history += 1

                if status != DocumentStatus.pending:
                    # Entry 2: processing (Go agent)
                    h_time += timedelta(minutes=rng.randint(3, 15))
                    batch_history.append(DocumentHistory(
                        id=uuid.uuid4(),
                        document_id=doc.id,
                        changed_by=admin.id,
                        old_status="pending",
                        new_status="awaiting_signature",
                        comment="Обработано автоматически",
                        changed_at=h_time,
                    ))
                    total_history += 1

                    # Optional: reassignment (15% of non-pending docs)
                    if rng.random() < 0.15 and len(executors) > 1:
                        h_time += timedelta(minutes=rng.randint(15, 60))
                        other_exec = rng.choice([e for e in executors if e.id != executor.id])
                        batch_history.append(DocumentHistory(
                            id=uuid.uuid4(),
                            document_id=doc.id,
                            changed_by=operator.id,
                            old_status="awaiting_signature",
                            new_status="awaiting_signature",
                            comment="Переназначен оператором",
                            changed_at=h_time,
                        ))
                        total_history += 1

                    if status == DocumentStatus.signed:
                        # Entry: signed
                        h_time = doc.signed_at
                        batch_history.append(DocumentHistory(
                            id=uuid.uuid4(),
                            document_id=doc.id,
                            changed_by=executor.id,
                            old_status="awaiting_signature",
                            new_status="signed",
                            comment="Подписан",
                            changed_at=h_time,
                        ))
                        total_history += 1

                # ── Notifications ──
                notif_time = uploaded_at + timedelta(minutes=rng.randint(0, 5))

                # Notification to other admin/operator about upload
                for recipient in uploader_candidates:
                    if recipient.id == uploader.id:
                        continue
                    is_read = rng.random() < 0.65
                    batch_notifs.append(Notification(
                        id=uuid.uuid4(),
                        user_id=recipient.id,
                        document_id=doc.id,
                        type=NotificationType.uploaded,
                        message=f"Загружен новый документ: {filename}",
                        is_read=is_read,
                        created_at=notif_time,
                    ))
                    total_notifs += 1
                    if is_read:
                        notif_read += 1
                    else:
                        notif_unread += 1

                # Notification to executor about assignment
                if status != DocumentStatus.pending:
                    is_read = rng.random() < 0.65
                    batch_notifs.append(Notification(
                        id=uuid.uuid4(),
                        user_id=executor.id,
                        document_id=doc.id,
                        type=NotificationType.assigned,
                        message=f"Вам назначен документ: {filename}",
                        is_read=is_read,
                        created_at=notif_time + timedelta(minutes=5),
                    ))
                    total_notifs += 1
                    if is_read:
                        notif_read += 1
                    else:
                        notif_unread += 1

                # Notification to admin about signing
                if status == DocumentStatus.signed:
                    is_read = rng.random() < 0.65
                    batch_notifs.append(Notification(
                        id=uuid.uuid4(),
                        user_id=admin.id,
                        document_id=doc.id,
                        type=NotificationType.signed,
                        message=f"Документ подписан: {filename}",
                        is_read=is_read,
                        created_at=doc.signed_at,
                    ))
                    total_notifs += 1
                    if is_read:
                        notif_read += 1
                    else:
                        notif_unread += 1

                # Batch flush every 100 docs
                if len(batch_docs) >= 100:
                    session.add_all(batch_docs)
                    session.add_all(batch_history)
                    session.add_all(batch_notifs)
                    await session.commit()
                    batch_docs.clear()
                    batch_history.clear()
                    batch_notifs.clear()
                    total_docs += 0  # counted below

            # Flush remaining
            if batch_docs:
                session.add_all(batch_docs)
                session.add_all(batch_history)
                session.add_all(batch_notifs)
                await session.commit()

            total_docs += num_docs
            print(f"[gen] Company {ogrn}: {num_docs} documents done (total: {total_docs})")

    # ── Final stats ──
    print("\n" + "=" * 50)
    print("SYNTHETIC DATA GENERATED")
    print("=" * 50)
    print(f"  Companies:       {len(company_ogrns)}")
    print(f"  Documents:       {total_docs}")
    for dt, count in sorted(type_counts.items()):
        pct = count / total_docs * 100 if total_docs else 0
        print(f"    - {dt:20s}: {count:4d} ({pct:.0f}%)")
    print(f"  Statuses:")
    for st, count in sorted(status_counts.items()):
        pct = count / total_docs * 100 if total_docs else 0
        print(f"    - {st:22s}: {count:4d} ({pct:.0f}%)")
    print(f"  History entries:  {total_history}")
    print(f"  Notifications:    {total_notifs}")
    print(f"    - Unread:       {notif_unread} ({notif_unread/total_notifs*100:.0f}%)" if total_notifs else "")
    print(f"    - Read:         {notif_read} ({notif_read/total_notifs*100:.0f}%)" if total_notifs else "")
    print(f"  Period:           {DATE_START.strftime('%d.%m.%Y')} — {DATE_END.strftime('%d.%m.%Y')}")
    print("=" * 50)


def main():
    parser = argparse.ArgumentParser(description="Generate synthetic data for DocFlow AI")
    parser.add_argument("--seed", type=int, default=42, help="Random seed (default: 42)")
    parser.add_argument("--clean", action="store_true", help="Delete existing synthetic data first")
    args = parser.parse_args()

    asyncio.run(generate_synthetic_data(seed=args.seed, clean=args.clean))


if __name__ == "__main__":
    main()
