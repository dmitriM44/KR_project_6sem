# file: backend/app/api/documents.py
from __future__ import annotations

import json
import logging
import math
import os
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from ..database import get_db
from ..dependencies import get_current_user, require_role
from ..models import (
    Document,
    DocumentHistory,
    DocumentStatus,
    Notification,
    NotificationType,
    PaginatedResponse,
    ReassignRequest,
    RoutingRule,
    StatusChangeRequest,
    User,
    UserRole,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["documents"])

ALLOWED_MIME_TYPES = {
    "application/pdf",
    "image/png",
    "image/jpeg",
    "text/plain",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB

ROLE_LABELS_RU = {
    "admin": "Администратор",
    "operator": "Оператор",
    "executor": "Исполнитель",
}


async def _resolve_user_names(db: AsyncSession, user_ids: list) -> dict:
    if not user_ids:
        return {}
    unique_ids = list(set(user_ids))
    result = await db.execute(select(User).where(User.id.in_(unique_ids)))
    users = result.scalars().all()
    return {str(u.id): u for u in users}


def _get_nats_client():
    from ..main import nc

    return nc


def _build_doc_list_query(current_user: User, status: str | None, doc_type: str | None):
    stmt = select(Document).where(Document.company_ogrn == current_user.company_ogrn)
    if current_user.role == UserRole.executor:
        stmt = stmt.where(Document.executor_id == current_user.id)
    if status:
        stmt = stmt.where(Document.status == status)
    if doc_type:
        stmt = stmt.where(Document.doc_type == doc_type)
    return stmt


@router.post("/documents")
async def upload_document(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if file.content_type and file.content_type not in ALLOWED_MIME_TYPES:
        raise HTTPException(
            status_code=400, detail=f"Тип MIME '{file.content_type}' не допущен"
        )

    content = await file.read()
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(status_code=400, detail="Файл слишком большой (макс. 10 МБ)")

    company_dir = os.path.join(settings.upload_dir, current_user.company_ogrn)
    os.makedirs(company_dir, exist_ok=True)

    unique_name = f"{uuid.uuid4()}_{file.filename}"
    file_path = os.path.abspath(os.path.join(company_dir, unique_name))

    with open(file_path, "wb") as f:
        f.write(content)

    doc = Document(
        company_ogrn=current_user.company_ogrn,
        uploader_id=current_user.id,
        original_filename=file.filename,
        file_path=file_path,
        file_size=len(content),
        mime_type=file.content_type or "application/octet-stream",
        status=DocumentStatus.pending,
    )
    db.add(doc)
    await db.commit()
    await db.refresh(doc)

    nc = _get_nats_client()
    if nc and nc.is_connected:
        payload = json.dumps(
            {
                "document_id": str(doc.id),
                "company_ogrn": doc.company_ogrn,
                "file_path": doc.file_path,
            }
        ).encode()
        await nc.publish("document.uploaded", payload)

    stmt = select(User).where(
        User.company_ogrn == current_user.company_ogrn,
        User.role.in_([UserRole.admin, UserRole.operator]),
    )
    result = await db.execute(stmt)
    recipients = result.scalars().all()
    for recipient in recipients:
        if recipient.id == current_user.id:
            continue
        notif = Notification(
            user_id=recipient.id,
            document_id=doc.id,
            type=NotificationType.uploaded,
            message=f"Загружен новый документ: {file.filename}",
        )
        db.add(notif)
    await db.commit()

    return {"id": str(doc.id), "status": doc.status.value}


@router.get("/documents")
async def list_documents(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    status: str | None = Query(None),
    doc_type: str | None = Query(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    base_stmt = _build_doc_list_query(current_user, status, doc_type)

    count_stmt = select(func.count()).select_from(base_stmt.subquery())
    total = (await db.execute(count_stmt)).scalar() or 0
    pages = math.ceil(total / per_page) if total > 0 else 0

    offset = (page - 1) * per_page
    stmt = base_stmt.order_by(Document.uploaded_at.desc()).offset(offset).limit(per_page)
    result = await db.execute(stmt)
    docs = result.scalars().all()

    user_ids = []
    for d in docs:
        if d.executor_id:
            user_ids.append(d.executor_id)
        user_ids.append(d.uploader_id)
    users_map = await _resolve_user_names(db, user_ids)

    return PaginatedResponse(
        items=[
            {
                "id": str(d.id),
                "original_filename": d.original_filename,
                "doc_type": d.doc_type.value if d.doc_type else None,
                "status": d.status.value,
                "executor_id": str(d.executor_id) if d.executor_id else None,
                "executor_name": f"{users_map[str(d.executor_id)].position} — {users_map[str(d.executor_id)].full_name}" if d.executor_id and str(d.executor_id) in users_map else None,
                "uploader_name": users_map[str(d.uploader_id)].full_name if str(d.uploader_id) in users_map else None,
                "uploaded_at": d.uploaded_at.isoformat(),
            }
            for d in docs
        ],
        total=total,
        page=page,
        per_page=per_page,
        pages=pages,
    )


@router.get("/documents/{doc_id}")
async def get_document(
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
        raise HTTPException(status_code=404, detail="Документ не найден")

    executor_user = await db.get(User, doc.executor_id) if doc.executor_id else None
    uploader_user = await db.get(User, doc.uploader_id)

    return {
        "id": str(doc.id),
        "company_ogrn": doc.company_ogrn,
        "uploader_id": str(doc.uploader_id),
        "uploader_name": uploader_user.full_name if uploader_user else None,
        "executor_id": str(doc.executor_id) if doc.executor_id else None,
        "executor_name": executor_user.full_name if executor_user else None,
        "executor_position": executor_user.position if executor_user else None,
        "original_filename": doc.original_filename,
        "file_path": doc.file_path,
        "file_size": doc.file_size,
        "mime_type": doc.mime_type,
        "doc_type": doc.doc_type.value if doc.doc_type else None,
        "status": doc.status.value,
        "extracted_text": doc.extracted_text,
        "keywords": doc.keywords,
        "confidence": doc.confidence,
        "uploaded_at": doc.uploaded_at.isoformat(),
        "processed_at": doc.processed_at.isoformat() if doc.processed_at else None,
        "signed_at": doc.signed_at.isoformat() if doc.signed_at else None,
        "signed_by": str(doc.signed_by) if doc.signed_by else None,
    }


@router.delete("/documents/{doc_id}")
async def delete_document(
    doc_id: uuid.UUID,
    current_user: User = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
):
    doc = await db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Документ не найден")

    if doc.company_ogrn != current_user.company_ogrn:
        raise HTTPException(status_code=404, detail="Документ не найден")

    if doc.status == DocumentStatus.signed:
        raise HTTPException(status_code=400, detail="Нельзя удалить подписанный документ")

    if doc.file_path:
        try:
            os.remove(doc.file_path)
        except OSError:
            logger.warning("Could not delete file: %s", doc.file_path)

    await db.delete(doc)
    await db.commit()

    return {"message": "Document deleted successfully"}


@router.patch("/documents/{doc_id}/status")
async def update_status(
    doc_id: uuid.UUID,
    body: StatusChangeRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    new_status = body.new_status

    doc = await db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Документ не найден")

    if doc.company_ogrn != current_user.company_ogrn:
        raise HTTPException(status_code=404, detail="Документ не найден")

    old_status = doc.status.value

    if new_status == DocumentStatus.awaiting_signature:
        if current_user.role not in (UserRole.admin, UserRole.operator):
            raise HTTPException(
                status_code=403,
                detail="Только администратор или оператор могут перевести на подпись",
            )

        if doc.status != DocumentStatus.pending:
            raise HTTPException(
                status_code=400,
                detail=f"Недопустимый переход статуса с «{old_status}» на «awaiting_signature»",
            )

        executor_id = None
        if doc.doc_type:
            result = await db.execute(
                select(RoutingRule)
                .where(
                    RoutingRule.company_ogrn == current_user.company_ogrn,
                    RoutingRule.doc_type == doc.doc_type,
                    RoutingRule.is_active == True,
                )
                .order_by(RoutingRule.priority.desc())
            )
            rule = result.scalar_one_or_none()
            if rule:
                if rule.target_user_id:
                    executor_id = rule.target_user_id
                elif rule.target_position:
                    pos_result = await db.execute(
                        select(User).where(
                            User.company_ogrn == current_user.company_ogrn,
                            User.role == UserRole.executor,
                            User.position == rule.target_position,
                            User.is_active == True,
                        )
                    )
                    pos_user = pos_result.scalar_one_or_none()
                    if pos_user:
                        executor_id = pos_user.id

        if executor_id is None:
            result = await db.execute(
                select(User).where(
                    User.company_ogrn == current_user.company_ogrn,
                    User.role == UserRole.executor,
                    User.is_active == True,
                )
            )
            executor = result.scalar_one_or_none()
            if executor:
                executor_id = executor.id

        doc.executor_id = executor_id
        doc.status = DocumentStatus.awaiting_signature

        if executor_id:
            notif = Notification(
                user_id=executor_id,
                document_id=doc.id,
                type=NotificationType.assigned,
                message=f"Вам назначен документ: {doc.original_filename}",
            )
            db.add(notif)

    elif new_status == DocumentStatus.signed:
        if current_user.role != UserRole.executor:
            raise HTTPException(
                status_code=403, detail="Только исполнитель может подписать документ"
            )

        if doc.status != DocumentStatus.awaiting_signature:
            raise HTTPException(
                status_code=400,
                detail=f"Недопустимый переход статуса с «{old_status}» на «signed»",
            )

        if doc.executor_id != current_user.id:
            raise HTTPException(
                status_code=403,
                detail="Вы не назначены на этот документ",
            )

        doc.status = DocumentStatus.signed
        doc.signed_at = datetime.now(timezone.utc)
        doc.signed_by = current_user.id

        notif = Notification(
            user_id=doc.uploader_id,
            document_id=doc.id,
            type=NotificationType.signed,
            message=f"Документ подписан: {doc.original_filename}",
        )
        db.add(notif)

    history = DocumentHistory(
        document_id=doc.id,
        changed_by=current_user.id,
        old_status=old_status,
        new_status=new_status.value,
    )
    db.add(history)
    await db.commit()

    return {"message": "Статус обновлён", "new_status": doc.status.value}


@router.patch("/documents/{doc_id}/reassign")
async def reassign_document(
    doc_id: uuid.UUID,
    body: ReassignRequest,
    current_user: User = Depends(require_role("operator")),
    db: AsyncSession = Depends(get_db),
):
    new_executor_id = body.new_executor_id

    doc = await db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Документ не найден")

    if doc.company_ogrn != current_user.company_ogrn:
        raise HTTPException(status_code=404, detail="Документ не найден")

    if doc.status == DocumentStatus.signed:
        raise HTTPException(status_code=400, detail="Нельзя переназначить подписанный документ")

    doc.executor_id = new_executor_id

    notif = Notification(
        user_id=new_executor_id,
        document_id=doc.id,
        type=NotificationType.reassigned,
        message=f"Документ переназначен на вас: {doc.original_filename}",
    )
    db.add(notif)

    history = DocumentHistory(
        document_id=doc.id,
        changed_by=current_user.id,
        old_status=doc.status.value,
        new_status=doc.status.value,
        comment="Переназначен оператором",
    )
    db.add(history)
    await db.commit()

    return {"message": "Документ переназначен", "executor_id": str(new_executor_id)}


@router.get("/documents/{doc_id}/download")
async def download_document(
    doc_id: uuid.UUID,
    token: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    credentials_exception = HTTPException(
        status_code=401, detail="Требуется авторизация",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if not token:
        raise credentials_exception

    from ..auth import decode_access_token

    payload = decode_access_token(token)
    if payload is None:
        raise credentials_exception

    user_id_str = payload.get("sub")
    if user_id_str is None:
        raise credentials_exception

    try:
        uid = uuid.UUID(user_id_str)
    except ValueError:
        raise credentials_exception

    result = await db.execute(select(User).where(User.id == uid))
    current_user = result.scalar_one_or_none()
    if current_user is None or not current_user.is_active:
        raise credentials_exception

    doc = await db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Документ не найден")

    if doc.company_ogrn != current_user.company_ogrn:
        raise HTTPException(status_code=404, detail="Документ не найден")

    if (
        current_user.role == UserRole.executor
        and doc.executor_id != current_user.id
    ):
        raise HTTPException(status_code=404, detail="Документ не найден")

    logger.info("Download request for doc %s, file_path: %s, exists=%s",
                doc_id, doc.file_path, os.path.exists(doc.file_path) if doc.file_path else False)

    if not doc.file_path or not os.path.exists(doc.file_path):
        raise HTTPException(status_code=404, detail="Файл не найден на диске")

    return FileResponse(
        path=doc.file_path,
        filename=doc.original_filename,
        media_type=doc.mime_type,
        content_disposition_type="inline",
    )


@router.get("/documents/{doc_id}/history")
async def get_document_history(
    doc_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    doc = await db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Документ не найден")

    if doc.company_ogrn != current_user.company_ogrn:
        raise HTTPException(status_code=404, detail="Документ не найден")

    if (
        current_user.role == UserRole.executor
        and doc.executor_id != current_user.id
    ):
        raise HTTPException(status_code=404, detail="Документ не найден")

    result = await db.execute(
        select(DocumentHistory)
        .where(DocumentHistory.document_id == doc_id)
        .order_by(DocumentHistory.changed_at.desc())
    )
    entries = result.scalars().all()

    user_ids = [e.changed_by for e in entries]
    users_map = await _resolve_user_names(db, user_ids)

    history = []
    for entry in entries:
        if entry.old_status == entry.new_status and not entry.comment:
            continue

        changed_by_user = users_map.get(str(entry.changed_by))
        history.append({
            "id": str(entry.id),
            "old_status": entry.old_status,
            "new_status": entry.new_status,
            "comment": entry.comment,
            "changed_by": str(entry.changed_by),
            "changed_by_name": changed_by_user.full_name if changed_by_user else "Неизвестно",
            "changed_at": entry.changed_at.isoformat(),
        })

    return history
