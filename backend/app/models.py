# file: backend/app/models.py
from __future__ import annotations
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Column, DateTime, Float, Integer, String, Text
from sqlalchemy.sql import func

from .database import Base


# ── SQLAlchemy ORM model ──────────────────────────────────────────────
class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    filename = Column(String(255), nullable=False)
    file_path = Column(String(512), nullable=False)
    status = Column(String(50), default="pending")
    ocr_text = Column(Text, nullable=True)
    classification_type = Column(String(100), nullable=True)
    confidence = Column(Float, nullable=True)
    assigned_to = Column(String(255), nullable=True)
    created_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at = Column(DateTime(timezone=True), onupdate=func.now(), nullable=True)


# ── Pydantic V2 schemas ──────────────────────────────────────────────
class DocumentBase(BaseModel):
    filename: str
    file_path: str


class DocumentCreate(DocumentBase):
    content: Optional[str] = None


class DocumentResponse(DocumentBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: str = "pending"
    ocr_text: Optional[str] = None
    classification_type: Optional[str] = None
    confidence: Optional[float] = None
    assigned_to: Optional[str] = None
    created_at: datetime


class ProcessingTask(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    document_id: int
    task_type: str
    status: str = "pending"
    created_at: datetime = Field(default_factory=datetime.utcnow)


class ClassificationResult(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    document_id: int
    classification_type: str
    confidence: float
