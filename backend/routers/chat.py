import json
import logging
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from backend.models import Conversation

from backend.database import get_db
from backend.schemas import APIResponse
from backend.services.gemini_service import GeminiConfigurationError, GeminiServiceError, generate_reply
from backend.services.lead_extraction import (
    GeminiConfigurationError as LeadGeminiConfigurationError,
    LeadExtractionError,
    extract_lead,
)
from backend.services.lead_management import (
    add_message, create_lead, get_conversation, get_conversation_history,
    lead_to_dict, link_conversation_to_lead, get_lead_details, _write_lock,
)
from backend.services.lead_scoring import apply_score, calculate_score
from backend.services.missing_information import detect_missing_information
from backend.services.validation import validate_lead, validate_phone

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/chat", tags=["Chat"])
ABANDON_AFTER_MINUTES = 5
LEAD_FIELDS = (
    "name", "email", "phone", "company", "business_type", "requirement",
    "budget", "timeline", "urgency", "purchase_intent", "decision_role",
)


class ChatMessageCreate(BaseModel):
    session_id: str = Field(min_length=1, max_length=100)
    message: str = Field(min_length=1, max_length=4000)

    @field_validator("session_id", "message")
    @classmethod
    def strip_whitespace(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("This field cannot be empty.")
        return value


class ChatEndRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=100)

    @field_validator("session_id")
    @classmethod
    def strip_session_id(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Session ID cannot be empty.")
        return value


def _transcript(db: Session, session_id: str) -> str:
    history = get_conversation_history(db, session_id)
    return "\n".join(f"{item['role']}: {item['content']}" for item in history).strip()


def _merge_extracted(existing_json: str | None, extracted: dict) -> dict:
    try:
        merged = json.loads(existing_json) if existing_json else {}
    except (TypeError, json.JSONDecodeError):
        merged = {}
    for field in LEAD_FIELDS:
        value = extracted.get(field)
        if value is not None and str(value).strip():
            merged[field] = value
    return {field: merged.get(field) for field in LEAD_FIELDS}


def _save_lead_from_conversation(db: Session, conversation, status: str) -> dict:
    """Serialize finalization and re-read state before creating a CRM lead."""
    with _write_lock:
        db.expire_all()
        current = get_conversation(db, conversation.session_id)
        if current is None:
            raise LookupError(f"Conversation {conversation.session_id} not found")
        return _save_lead_from_conversation_locked(db, current, status)


def _save_lead_from_conversation_locked(db: Session, conversation, status: str) -> dict:
    """Finalize using the latest persisted extraction. Caller holds _write_lock."""
    if conversation.lead_id:
        existing = get_lead_details(db, conversation.lead_id)
        conversation.status = status
        db.commit()
        return {"lead_saved": True, "lead": existing, "required_missing": []}

    transcript = _transcript(db, conversation.session_id)
    if not transcript:
        conversation.status = status
        db.commit()
        return {"lead_saved": False, "lead": None, "required_missing": ["name", "phone number"]}

    try:
        lead_data = json.loads(conversation.lead_data or "{}")
    except json.JSONDecodeError:
        lead_data = {}

    # Retry extraction at finalization if the latest per-message extraction was unavailable.
    if not lead_data:
        try:
            lead_data = extract_lead(transcript)["lead"]
        except (LeadGeminiConfigurationError, LeadExtractionError):
            logger.exception("Lead extraction failed while finalizing chat %s", conversation.session_id)
            conversation.status = status
            db.commit()
            return {"lead_saved": False, "lead": None, "required_missing": ["name", "phone number"]}

    name = lead_data.get("name")
    phone = lead_data.get("phone")
    valid_name = isinstance(name, str) and len(name.strip()) >= 2 and any(ch.isalpha() for ch in name)
    valid_phone = validate_phone(phone)
    required_missing = []
    if not valid_name:
        required_missing.append("name")
    if not valid_phone:
        required_missing.append("phone number")

    conversation.status = status
    if required_missing:
        db.commit()
        return {"lead_saved": False, "lead": None, "required_missing": required_missing}

    errors = validate_lead(lead_data)
    if errors:
        db.commit()
        return {"lead_saved": False, "lead": None, "required_missing": [], "validation_errors": errors}

    missing = detect_missing_information(lead_data)
    try:
        lead = create_lead(
            db,
            {
                "name": name.strip(),
                "email": lead_data.get("email"),
                "phone": phone,
                "company": lead_data.get("company"),
                "business_type": lead_data.get("business_type"),
                "source": "chat",
                "consent": False,
                "service_requirement": lead_data.get("requirement"),
                "budget": lead_data.get("budget"),
                "timeline": lead_data.get("timeline"),
                "urgency": lead_data.get("urgency"),
                "purchase_intent": lead_data.get("purchase_intent"),
                "decision_role": lead_data.get("decision_role"),
                "message": transcript,
                "missing_fields": missing["missing_fields"],
            },
            created_by="chatbot",
        )
        apply_score(db, lead, calculate_score(lead))
        db.commit()
        db.refresh(lead)
        link_conversation_to_lead(db, conversation.session_id, lead.id)
        conversation.status = status
        db.commit()
        return {
            "lead_saved": True,
            "lead": lead_to_dict(lead),
            "required_missing": [],
            "missing_information": missing["missing_fields"],
        }
    except Exception:
        db.rollback()
        logger.exception("Could not save lead for chat session %s", conversation.session_id)
        raise


@router.post("/message", response_model=APIResponse[dict])
def send_chat_message(payload: ChatMessageCreate, db: Session = Depends(get_db)):
    history = get_conversation_history(db, payload.session_id, limit=12)
    conversation = get_conversation(db, payload.session_id)
    if conversation and conversation.status in {"closed", "abandoned"}:
        raise HTTPException(status_code=409, detail="This chat has already ended. Start a new chat.")

    try:
        reply = generate_reply(message=payload.message, history=history)
    except GeminiConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except GeminiServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    add_message(db, payload.session_id, "user", payload.message)
    add_message(db, payload.session_id, "assistant", reply)

    # Save the transcript and the latest available extracted fields on every turn.
    conversation = get_conversation(db, payload.session_id)
    conversation.status = "active"
    transcript = _transcript(db, payload.session_id)
    try:
        extracted = extract_lead(transcript).get("lead", {})
        merged = _merge_extracted(conversation.lead_data, extracted)
        conversation.lead_data = json.dumps(merged)
    except (LeadGeminiConfigurationError, LeadExtractionError):
        # Chat remains usable even if extraction is temporarily unavailable.
        logger.warning("Incremental lead extraction failed for chat %s", payload.session_id, exc_info=True)
    conversation.updated_at = datetime.now(timezone.utc)
    db.commit()

    return APIResponse(
        success=True,
        message="AI response generated and conversation saved.",
        data={
            "session_id": payload.session_id,
            "reply": reply,
            "lead_saved": False,
            "lead": None,
        },
    )


@router.post("/end", response_model=APIResponse[dict])
def end_chat(payload: ChatEndRequest, db: Session = Depends(get_db)):
    conversation = get_conversation(db, payload.session_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Chat session not found.")
    try:
        result = _save_lead_from_conversation(db, conversation, "closed")
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Could not save this lead. Please try again.") from exc
    return APIResponse(
        success=True,
        message="Chat completed. " + ("Lead saved to CRM." if result["lead_saved"] else "Conversation retained; required contact details were not available."),
        data=result,
    )


@router.post("/abandon", response_model=APIResponse[dict])
def abandon_chat(payload: ChatEndRequest, db: Session = Depends(get_db)):
    """Best-effort browser-exit signal; server-side inactivity is also checked on chat requests."""
    conversation = get_conversation(db, payload.session_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Chat session not found.")
    try:
        result = _save_lead_from_conversation(db, conversation, "abandoned")
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Could not finalize abandoned chat.") from exc
    return APIResponse(
        success=True,
        message="Chat marked as Abandoned Chat.",
        data={**result, "status": "abandoned"},
    )


def process_idle_conversations(db: Session) -> int:
    """Mark active chats idle for five minutes as abandoned and finalize eligible leads."""
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=ABANDON_AFTER_MINUTES)
    stale = db.query(Conversation).filter(
        Conversation.status == "active",
        Conversation.updated_at < cutoff,
    ).all()
    processed = 0
    for conversation in stale:
        try:
            _save_lead_from_conversation(db, conversation, "abandoned")
            processed += 1
        except Exception:
            db.rollback()
            logger.exception("Failed to finalize stale conversation %s", conversation.session_id)
    return processed
