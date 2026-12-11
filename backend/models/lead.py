"""Leads table: one row per enquiry (form submission or chat)."""

from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database.connection import Base
from backend.models.customer import utcnow


class Lead(Base):
    __tablename__ = "leads"
    # Never reuse the id of a deleted lead (applies to newly created databases).
    __table_args__ = {"sqlite_autoincrement": True}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True)

    # Where it came from
    source: Mapped[str] = mapped_column(String(30), default="website_form", index=True)
    consent: Mapped[bool] = mapped_column(Boolean, default=False)

    # Requirement details (filled by the form or by lead extraction)
    service_requirement: Mapped[str | None] = mapped_column(Text)
    budget: Mapped[str | None] = mapped_column(String(100))
    timeline: Mapped[str | None] = mapped_column(String(100))
    urgency: Mapped[str | None] = mapped_column(String(50))
    purchase_intent: Mapped[str | None] = mapped_column(String(50))
    decision_role: Mapped[str | None] = mapped_column(String(100))
    message: Mapped[str | None] = mapped_column(Text)
    missing_fields: Mapped[list | None] = mapped_column(JSON, default=list)

    # Scoring (written only through lead_management.save_lead_score)
    score: Mapped[int | None] = mapped_column(Integer)
    category: Mapped[str | None] = mapped_column(String(20), index=True)
    scoring_version: Mapped[str | None] = mapped_column(String(20))
    score_overridden: Mapped[bool] = mapped_column(Boolean, default=False)
    override_reason: Mapped[str | None] = mapped_column(Text)

    # CRM fields
    status: Mapped[str] = mapped_column(String(30), default="new", index=True)
    pipeline_stage: Mapped[str] = mapped_column(String(30), default="new", index=True)
    assigned_to: Mapped[str | None] = mapped_column(String(100), index=True)

    # Duplicate detection
    is_duplicate: Mapped[bool] = mapped_column(Boolean, default=False)
    duplicate_of_id: Mapped[int | None] = mapped_column(ForeignKey("leads.id"))

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    customer = relationship("Customer", back_populates="leads")
    conversations = relationship("Conversation", back_populates="lead")
    score_factors = relationship("LeadScoreFactor", back_populates="lead", cascade="all, delete-orphan")
    assignments = relationship("Assignment", back_populates="lead", cascade="all, delete-orphan")
    notes = relationship("Note", back_populates="lead", cascade="all, delete-orphan")
    history = relationship("LeadHistory", back_populates="lead", cascade="all, delete-orphan")
    notifications = relationship("Notification", back_populates="lead", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<Lead id={self.id} category={self.category!r} score={self.score}>"
