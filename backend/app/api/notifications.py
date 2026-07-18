# file: backend/app/api/notifications.py
from __future__ import annotations

import math
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..database import get_db
from ..dependencies import get_current_user
from ..models import Notification, PaginatedResponse, User

router = APIRouter(prefix="/notifications", tags=["notifications"])


class NotificationResponse(BaseModel):
    id: str
    document_id: str | None
    type: str
    message: str
    is_read: bool
    created_at: str


class UnreadCountResponse(BaseModel):
    count: int


@router.get("/unread/count", response_model=UnreadCountResponse)
async def unread_count(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(func.count(Notification.id)).where(
            Notification.user_id == current_user.id,
            Notification.is_read == False,
        )
    )
    count = result.scalar() or 0
    return UnreadCountResponse(count=count)


@router.get("")
async def list_notifications(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    is_read: bool | None = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    base_stmt = select(Notification).where(
        Notification.user_id == current_user.id,
    )
    if is_read is not None:
        base_stmt = base_stmt.where(Notification.is_read == is_read)

    count_stmt = select(func.count()).select_from(base_stmt.subquery())
    total = (await db.execute(count_stmt)).scalar() or 0
    pages = math.ceil(total / per_page) if total > 0 else 0

    offset = (page - 1) * per_page
    stmt = base_stmt.order_by(Notification.created_at.desc()).offset(offset).limit(per_page)
    result = await db.execute(stmt)
    notifications = result.scalars().all()

    return PaginatedResponse(
        items=[
            NotificationResponse(
                id=str(n.id),
                document_id=str(n.document_id) if n.document_id else None,
                type=n.type.value,
                message=n.message,
                is_read=n.is_read,
                created_at=n.created_at.isoformat(),
            )
            for n in notifications
        ],
        total=total,
        page=page,
        per_page=per_page,
        pages=pages,
    )


@router.patch("/{notification_id}/read")
async def mark_read(
    notification_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Notification).where(Notification.id == notification_id)
    )
    notification = result.scalar_one_or_none()
    if notification is None:
        raise HTTPException(status_code=404, detail="Notification not found")
    if notification.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied")
    notification.is_read = True
    await db.commit()
    return {"message": "Marked as read"}
