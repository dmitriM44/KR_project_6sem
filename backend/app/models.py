# file: backend/app/models.py
from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from .database import Base


# ── Enums ──────────────────────────────────────────────────────────────
class UserRole(str, enum.Enum):
    admin = "admin"
    operator = "operator"
    executor = "executor"


class DocumentStatus(str, enum.Enum):
    pending = "pending"
    awaiting_signature = "awaiting_signature"
    signed = "signed"


class DocType(str, enum.Enum):
    invoice = "invoice"
    contract = "contract"
    act = "act"
    waybill = "waybill"
    order = "order"


class NotificationType(str, enum.Enum):
    assigned = "assigned"
    signed = "signed"
    reassigned = "reassigned"
    uploaded = "uploaded"


# ── ORM models (SQLAlchemy 2.0 Mapped style) ──────────────────────────
class Company(Base):
    __tablename__ = "companies"

    ogrn: Mapped[str] = mapped_column(String(13), primary_key=True)
    inn: Mapped[str] = mapped_column(String(12), unique=True, nullable=False)
    kpp: Mapped[Optional[str]] = mapped_column(String(9), nullable=True)
    legal_name: Mapped[str] = mapped_column(String(255), nullable=False)
    legal_address: Mapped[str] = mapped_column(String(500), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    users: Mapped[list[User]] = relationship(back_populates="company")
    documents: Mapped[list[Document]] = relationship(back_populates="company")
    routing_rules: Mapped[list[RoutingRule]] = relationship(back_populates="company")


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("company_ogrn", "username", name="uq_user_company_username"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_ogrn: Mapped[str] = mapped_column(
        String(13), ForeignKey("companies.ogrn"), nullable=False
    )
    username: Mapped[str] = mapped_column(String(50), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    position: Mapped[str] = mapped_column(String(100), nullable=False, server_default="")
    role: Mapped[UserRole] = mapped_column(
        Enum(UserRole, name="user_role", create_constraint=True), nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    company: Mapped[Company] = relationship(back_populates="users")
    uploaded_documents: Mapped[list[Document]] = relationship(
        back_populates="uploader", foreign_keys="Document.uploader_id"
    )
    executed_documents: Mapped[list[Document]] = relationship(
        back_populates="executor", foreign_keys="Document.executor_id"
    )
    notifications: Mapped[list[Notification]] = relationship(back_populates="user")
    history_entries: Mapped[list[DocumentHistory]] = relationship(
        back_populates="changed_by_user"
    )
    routing_rules: Mapped[list[RoutingRule]] = relationship(
        back_populates="target_user"
    )


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_ogrn: Mapped[str] = mapped_column(
        String(13), ForeignKey("companies.ogrn"), nullable=False
    )
    uploader_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    executor_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False, default="application/octet-stream")
    doc_type: Mapped[Optional[DocType]] = mapped_column(
        Enum(DocType, name="doc_type_enum", create_constraint=True), nullable=True
    )
    status: Mapped[DocumentStatus] = mapped_column(
        Enum(DocumentStatus, name="document_status", create_constraint=True),
        default=DocumentStatus.pending,
        server_default="pending",
    )
    extracted_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    keywords: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    processed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    signed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    signed_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )

    company: Mapped[Company] = relationship(back_populates="documents")
    uploader: Mapped[User] = relationship(
        back_populates="uploaded_documents", foreign_keys=[uploader_id]
    )
    executor: Mapped[Optional[User]] = relationship(
        back_populates="executed_documents", foreign_keys=[executor_id]
    )
    signer: Mapped[Optional[User]] = relationship(foreign_keys=[signed_by])
    notifications: Mapped[list[Notification]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )
    history: Mapped[list[DocumentHistory]] = relationship(
        back_populates="document", order_by="DocumentHistory.changed_at",
        cascade="all, delete-orphan",
    )


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    document_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id"), nullable=True
    )
    type: Mapped[NotificationType] = mapped_column(
        Enum(NotificationType, name="notification_type", create_constraint=True),
        nullable=False,
    )
    message: Mapped[str] = mapped_column(Text, nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    user: Mapped[User] = relationship(back_populates="notifications")
    document: Mapped[Optional[Document]] = relationship(back_populates="notifications")


class DocumentHistory(Base):
    __tablename__ = "document_history"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id"), nullable=False
    )
    changed_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    old_status: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    new_status: Mapped[str] = mapped_column(String(30), nullable=False)
    comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    document: Mapped[Document] = relationship(back_populates="history")
    changed_by_user: Mapped[User] = relationship(back_populates="history_entries")


class RoutingRule(Base):
    __tablename__ = "routing_rules"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_ogrn: Mapped[str] = mapped_column(
        String(13), ForeignKey("companies.ogrn"), nullable=False
    )
    doc_type: Mapped[DocType] = mapped_column(
        Enum(DocType, name="doc_type_enum", create_constraint=True), nullable=False
    )
    target_role: Mapped[UserRole] = mapped_column(
        Enum(UserRole, name="user_role", create_constraint=True), nullable=False
    )
    target_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    priority: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    target_position: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    company: Mapped[Company] = relationship(back_populates="routing_rules")
    target_user: Mapped[Optional[User]] = relationship(back_populates="routing_rules")


# ── Pydantic V2 schemas ──────────────────────────────────────────────
class DocumentBase(BaseModel):
    original_filename: str
    file_path: str


class DocumentCreate(DocumentBase):
    company_ogrn: str
    uploader_id: uuid.UUID
    content: Optional[str] = None


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_ogrn: str
    uploader_id: uuid.UUID
    executor_id: Optional[uuid.UUID] = None
    original_filename: str
    file_path: str
    file_size: int = 0
    mime_type: str = "application/octet-stream"
    doc_type: Optional[DocType] = None
    status: DocumentStatus = DocumentStatus.pending
    extracted_text: Optional[str] = None
    keywords: Optional[str] = None
    confidence: Optional[float] = None
    uploaded_at: datetime
    processed_at: Optional[datetime] = None
    signed_at: Optional[datetime] = None
    signed_by: Optional[uuid.UUID] = None


class StatusChangeRequest(BaseModel):
    new_status: DocumentStatus


class ReassignRequest(BaseModel):
    new_executor_id: uuid.UUID


class PaginatedResponse(BaseModel):
    items: list
    total: int
    page: int
    per_page: int
    pages: int


class ProcessingTask(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    document_id: uuid.UUID
    task_type: str
    status: str = "pending"
    created_at: datetime = Field(default_factory=datetime.utcnow)


class ClassificationResult(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    document_id: uuid.UUID
    doc_type: str
    confidence: float
