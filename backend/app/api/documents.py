# file: backend/app/api/documents.py
from __future__ import annotations
import json
import os
import shutil

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from ..database import get_db
from ..models import Document, DocumentResponse

router = APIRouter(tags=["documents"])


def _get_nats_client():
    from ..main import nc
    return nc


@router.post("/upload", response_model=DocumentResponse)
async def upload_document(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
):
    upload_dir = settings.upload_dir
    os.makedirs(upload_dir, exist_ok=True)
    file_path = os.path.join(upload_dir, file.filename)

    with open(file_path, "wb") as f:
        shutil.copyfileobj(file.file, f)

    doc = Document(
        filename=file.filename,
        file_path=file_path,
        status="pending",
    )
    db.add(doc)
    await db.commit()
    await db.refresh(doc)

    nc = _get_nats_client()
    if nc and nc.is_connected:
        payload = json.dumps(
            {"document_id": doc.id, "file_path": doc.file_path}
        ).encode()
        await nc.publish("document.uploaded", payload)
        await nc.publish("docs.process", payload)

    return doc


@router.get("/documents", response_model=list[DocumentResponse])
async def list_documents(
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Document).order_by(Document.created_at.desc())
    )
    return result.scalars().all()


@router.get("/documents/{doc_id}", response_model=DocumentResponse)
async def get_document(
    doc_id: int,
    db: AsyncSession = Depends(get_db),
):
    doc = await db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(
            status_code=404, detail=f"Document {doc_id} not found"
        )
    return doc
