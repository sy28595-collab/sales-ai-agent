from datetime import datetime, timezone
from typing import Any, Generic, Literal, TypeVar
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from backend.services.validation import validate_email, validate_indian_phone, validate_phone


T = TypeVar("T")


class APIResponse(BaseModel, Generic[T]):
    success: bool
    message: str
    data: T | None = None
    meta: dict[str, Any] | None = None


class CustomerCreate(BaseModel):
    name: str | None = Field(default=None, max_length=150)
    email: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=30)
    company: str | None = Field(default=None, max_length=200)
    business_type: str | None = Field(default=None, max_length=100)

    @field_validator("email", "phone", mode="before")
    @classmethod
    def blank_contact_to_none(cls, value: Any) -> Any:
        return value.strip() or None if isinstance(value, str) else value

    @field_validator("email")
    @classmethod
    def valid_email_if_provided(cls, value: str | None) -> str | None:
        if value is not None and not validate_email(value):
            raise ValueError("Enter a valid email address.")
        return value

    @field_validator("phone")
    @classmethod
    def valid_phone_if_provided(cls, value: str | None) -> str | None:
        if value is not None and not validate_phone(value):
            raise ValueError("Enter a valid phone number.")
        return value


class LeadCreate(BaseModel):
    customer: CustomerCreate
    source: Literal["website_form", "chat", "manual"] = "manual"
    consent: bool
    service_requirement: str | None = None
    budget: str | None = Field(default=None, max_length=100)
    timeline: str | None = Field(default=None, max_length=100)
    urgency: str | None = Field(default=None, max_length=50)
    purchase_intent: str | None = Field(default=None, max_length=50)
    decision_role: str | None = Field(default=None, max_length=100)
    message: str | None = None

    @model_validator(mode="before")
    @classmethod
    def normalize_website_form_payload(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            return value

        data = dict(value)
        if "customer" not in data:
            customer_fields = ("name", "email", "phone", "company", "business_type")
            data["customer"] = {
                field: data.pop(field) for field in customer_fields if field in data
            }

        service = data.pop("service", None)
        if service is not None and "service_requirement" not in data:
            data["service_requirement"] = service
        return data

    @model_validator(mode="after")
    def validate_website_form_contact(self) -> "LeadCreate":
        if self.source == "website_form":
            email = self.customer.email
            phone = self.customer.phone
            if not email and not phone:
                raise ValueError(
                    "Provide at least one valid contact: email address or Indian mobile number."
                )
            if phone and not validate_indian_phone(phone):
                raise ValueError(
                    "Enter a valid Indian mobile number with 10 digits (or +91 followed by 10 digits)."
                )
        if self.source == "manual" and self.customer.phone and not validate_indian_phone(self.customer.phone):
            raise ValueError(
                "Manual CRM entries must use a valid Indian mobile number with 10 digits."
            )
        return self


class LeadUpdate(BaseModel):
    consent: bool | None = None
    service_requirement: str | None = None
    budget: str | None = Field(default=None, max_length=100)
    timeline: str | None = Field(default=None, max_length=100)
    urgency: str | None = Field(default=None, max_length=50)
    purchase_intent: str | None = Field(default=None, max_length=50)
    decision_role: str | None = Field(default=None, max_length=100)
    message: str | None = None
    status: Literal[
        "new",
        "in_progress",
        "qualified",
        "disqualified",
        "converted",
        "closed"
    ] | None = None


class CustomerRead(CustomerCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int


class LeadSubmissionRead(BaseModel):
    id: int


class ScoreFactorRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    factor: str
    points: int
    max_points: int
    reason: str | None


class NoteRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    lead_id: int | None = None
    author: str | None = None
    content: str
    created_at: datetime


class LeadRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    customer: CustomerRead
    source: str
    consent: bool
    service_requirement: str | None
    budget: str | None
    timeline: str | None
    urgency: str | None
    purchase_intent: str | None
    decision_role: str | None
    message: str | None
    missing_fields: list[str] | None
    score: int | None
    category: str | None
    scoring_version: str | None
    score_overridden: bool
    override_reason: str | None
    assigned_to: str | None
    status: str
    pipeline_stage: str
    is_duplicate: bool
    duplicate_of_id: int | None
    score_factors: list[ScoreFactorRead]
    notes: list[NoteRead] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime

    @field_validator("created_at", "updated_at")
    @classmethod
    def normalize_timestamps_to_utc(cls, value: datetime) -> datetime:
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


class NotificationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    lead_id: int | None
    type: str
    title: str
    message: str | None
    is_read: bool
    created_at: datetime

    @field_validator("created_at")
    @classmethod
    def normalize_timestamp_to_utc(cls, value: datetime) -> datetime:
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value
