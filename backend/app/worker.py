# file: backend/app/worker.py
from __future__ import annotations
import json

import nats
from sqlalchemy import update

from .database import async_session
from .models import Document


async def _handle_classification(msg: nats.Msg) -> None:
    try:
        data: dict = json.loads(msg.data)
        doc_id = data.get("document_id") or data.get("id")
        if doc_id is None:
            return

        async with async_session() as session:
            await session.execute(
                update(Document)
                .where(Document.id == doc_id)
                .values(
                    status=data.get("status", "classified"),
                    classification_type=data.get("classification_type")
                    or data.get("type"),
                    confidence=data.get("confidence"),
                    ocr_text=data.get("ocr_text"),
                    assigned_to=data.get("assigned_to"),
                )
            )
            await session.commit()

        print(f"[worker] Updated document {doc_id}: {data}")
    except Exception as exc:
        print(f"[worker] Error processing message: {exc}")


async def start_classifier_listener(nc: nats.NATS) -> None:
    await nc.subscribe("document.processed", cb=_handle_classification)
    await nc.subscribe("docs.classified", cb=_handle_classification)
    print("[worker] Subscribed to 'document.processed' and 'docs.classified'")
