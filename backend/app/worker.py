# file: backend/app/worker.py
from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone

import nats
from sqlalchemy import select

from .database import async_session
from .models import (
    Document,
    DocumentHistory,
    DocumentStatus,
    Notification,
    NotificationType,
    RoutingRule,
    User,
    UserRole,
)

logger = logging.getLogger(__name__)


async def _handle_classification(msg: nats.Msg) -> None:
    try:
        data: dict = json.loads(msg.data)
        doc_id_str = data.get("document_id")
        if doc_id_str is None:
            return

        doc_id = uuid.UUID(str(doc_id_str))
        doc_type_str = data.get("doc_type")
        executor_id_str = data.get("executor_id")
        keywords = data.get("keywords")

        async with async_session() as session:
            result = await session.execute(
                select(Document).where(Document.id == doc_id)
            )
            doc = result.scalar_one_or_none()
            if doc is None:
                logger.warning("[worker] Document %s not found", doc_id)
                return

            if doc.status != DocumentStatus.pending:
                logger.info("[worker] Document %s already processed (status=%s), skipping", doc_id, doc.status.value)
                return

            old_status = doc.status.value

            if doc_type_str:
                doc.doc_type = doc_type_str
            if executor_id_str:
                doc.executor_id = uuid.UUID(str(executor_id_str))
            if keywords:
                doc.keywords = keywords

            if not doc.executor_id and doc.doc_type:
                executor_id = None
                rule_result = await session.execute(
                    select(RoutingRule)
                    .where(
                        RoutingRule.company_ogrn == doc.company_ogrn,
                        RoutingRule.doc_type == doc.doc_type,
                        RoutingRule.is_active == True,
                    )
                    .order_by(RoutingRule.priority.desc())
                )
                rule = rule_result.scalar_one_or_none()
                if rule:
                    if rule.target_user_id:
                        executor_id = rule.target_user_id
                    elif rule.target_position:
                        pos_result = await session.execute(
                            select(User).where(
                                User.company_ogrn == doc.company_ogrn,
                                User.role == UserRole.executor,
                                User.position == rule.target_position,
                                User.is_active == True,
                            )
                        )
                        pos_user = pos_result.scalar_one_or_none()
                        if pos_user:
                            executor_id = pos_user.id

                if executor_id is None:
                    fallback_result = await session.execute(
                        select(User).where(
                            User.company_ogrn == doc.company_ogrn,
                            User.role == UserRole.executor,
                            User.is_active == True,
                        )
                    )
                    fallback_user = fallback_result.scalar_one_or_none()
                    if fallback_user:
                        executor_id = fallback_user.id

                if executor_id:
                    doc.executor_id = executor_id
                    logger.info("[worker] Fallback routing assigned executor %s for doc %s", executor_id, doc_id)

            doc.processed_at = datetime.now(timezone.utc)
            doc.status = DocumentStatus.awaiting_signature

            history = DocumentHistory(
                document_id=doc.id,
                changed_by=doc.executor_id or doc.uploader_id,
                old_status=old_status,
                new_status="awaiting_signature",
                comment="Обработано Go-агентом",
            )
            session.add(history)

            if doc.executor_id:
                notif = Notification(
                    user_id=doc.executor_id,
                    document_id=doc.id,
                    type=NotificationType.assigned,
                    message=f"Документ обработан и назначен на вас: {doc.original_filename}",
                )
                session.add(notif)

            await session.commit()

        logger.info("[worker] Updated document %s: %s", doc_id, data)
    except Exception as exc:
        logger.error("[worker] Error processing message: %s", exc)


async def start_classifier_listener(nc: nats.NATS) -> None:
    await nc.subscribe("document.processed", cb=_handle_classification)
    logger.info("[worker] Subscribed to 'document.processed'")
