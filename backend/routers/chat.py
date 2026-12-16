import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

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
    lead_to_dict, link_conversation_to_lead, get_lead_details,
)
from backend.services.lead_scoring import apply_score, calculate_score
from backend.services.missing_information import detect_missing_information
from backend.services.validation import validate_lead, validate_phone

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/chat", tags=["Chat"])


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


@router.post("/message", response_model=APIResponse[dict])
def send_chat_message(payload: ChatMessageCreate, db: Session = Depends(get_db)):
    history = get_conversation_history(db, payload.session_id, limit=12)

    try:
        reply = generate_reply(message=payload.message, history=history)
    except GeminiConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except GeminiServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    add_message(db, payload.session_id, "user", payload.message)
    add_message(db, payload.session_id, "assistant", reply)

    return APIResponse(
        success=True,
        message="AI response generated successfully.",
        data={
            "session_id": payload.session_id,
            "reply": reply,
            "lead_saved": False,
            "lead": None,
        },
    )


@router.post("/end", response_model=APIResponse[dict])
def end_chat(payload: ChatEndRequest, db: Session = Depends(get_db)):
    """Extract and save one lead after the visitor explicitly ends the chat."""
    conversation = get_conversation(db, payload.session_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Chat session not found.")

    # Repeated clicks must not create another lead for the same chat.
    if conversation.lead_id:
        existing = get_lead_details(db, conversation.lead_id)
        return APIResponse(
            success=True,
            message="This chat has already been saved.",
            data={"lead_saved": True, "lead": existing, "missing_information": []},
        )

    history = get_conversation_history(db, payload.session_id)
    transcript = "\n".join(
        f"{item['role']}: {item['content']}" for item in history
    ).strip()
    if not transcript:
        raise HTTPException(status_code=422, detail="There are no messages to save.")

    try:
        extraction = extract_lead(transcript)
    except LeadGeminiConfigurationError as exc:
        raise HTTPException(status_code=503, detail="Lead extraction is not configured.") from exc
    except LeadExtractionError as exc:
        raise HTTPException(status_code=502, detail="Could not extract lead details from this chat.") from exc

    lead_data = extraction["lead"]
    missing = detect_missing_information(lead_data)

    # Name and a valid phone number are the minimum required details.
    name = lead_data.get("name")
    phone = lead_data.get("phone")
    valid_name = isinstance(name, str) and len(name.strip()) >= 2 and any(
        character.isalpha() for character in name
    )
    valid_phone = validate_phone(phone)
    if not valid_name or not valid_phone:
        required_missing = []
        if not valid_name:
            required_missing.append("name")
        if not valid_phone:
            required_missing.append("phone number")
        return APIResponse(
            success=True,
            message="Chat ended, but the lead was not saved because a valid name and phone number are required.",
            data={
                "lead_saved": False,
                "lead": None,
                "missing_information": missing["missing_fields"],
                "required_missing": required_missing,
            },
        )

    validation_errors = validate_lead(lead_data)
    if validation_errors:
        return APIResponse(
            success=True,
            message="Chat ended, but the lead contains invalid contact information.",
            data={
                "lead_saved": False,
                "lead": None,
                "missing_information": missing["missing_fields"],
                "validation_errors": validation_errors,
            },
        )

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
        link_conversation_to_lead(db, payload.session_id, lead.id)
    except Exception:
        db.rollback()
        logger.exception("Could not save completed chat session %s", payload.session_id)
        raise HTTPException(status_code=500, detail="Could not save this lead. Please try again.")

    return APIResponse(
        success=True,
        message="Chat completed and lead saved successfully.",
        data={
            "lead_saved": True,
            "lead": lead_to_dict(lead),
            "missing_information": missing["missing_fields"],
        },
    )
