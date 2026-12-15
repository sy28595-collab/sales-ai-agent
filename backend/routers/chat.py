import logging
import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.schemas import APIResponse
from backend.services.gemini_service import (
    GeminiConfigurationError,
    GeminiServiceError,
    generate_reply,
)
from backend.services.lead_extraction import (
    GeminiConfigurationError as LeadGeminiConfigurationError,
    LeadExtractionError,
    extract_lead,
)
from backend.services.lead_management import (
    add_message,
    create_lead,
    get_conversation,
    get_conversation_history,
    lead_to_dict,
    link_conversation_to_lead,
)
from backend.services.lead_scoring import apply_score, calculate_score
from backend.services.missing_information import detect_missing_information
from backend.services.validation import validate_lead

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/chat", tags=["Chat"])
CONTACT_PATTERN = re.compile(
    r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\\.[A-Z]{2,}|"
    r"(?<!\\w)(?:\\+?\\d[\\d ()-]{7,}\\d)(?!\\w)",
    re.IGNORECASE,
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


@router.post("/message", response_model=APIResponse[dict])
def send_chat_message(
    payload: ChatMessageCreate,
    db: Session = Depends(get_db),
):
    history = get_conversation_history(db, payload.session_id, limit=12)

    try:
        reply = generate_reply(message=payload.message, history=history)
    except GeminiConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except GeminiServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    add_message(db, payload.session_id, "user", payload.message)
    add_message(db, payload.session_id, "assistant", reply)

    lead_result = {"saved": False, "lead": None, "missing_information": []}
    conversation = get_conversation(db, payload.session_id)

    # Do not repeatedly extract or create a second CRM lead for one chat session.
    if conversation is None or conversation.lead_id is None:
        transcript = "\\n".join(
            f"{item['role']}: {item['content']}"
            for item in history
        )
        transcript = f"{transcript}\\nuser: {payload.message}\\nassistant: {reply}".strip()

        # Wait until the visitor has shared a contact method and a concrete need.
        has_contact = bool(CONTACT_PATTERN.search(transcript))
        user_turns = sum(1 for item in history if item.get("role") == "user") + 1
        requirement_signal = any(
            word in transcript.lower()
            for word in ("need", "looking for", "interested in", "want", "require", "looking to")
        )

        if has_contact and requirement_signal and user_turns >= 2:
            try:
                extraction = extract_lead(transcript)
                lead_data = extraction["lead"]
                validation_errors = validate_lead(lead_data)
                missing = detect_missing_information(lead_data)

                # Save only a useful enquiry with a valid email/phone and requirement.
                if (
                    not validation_errors
                    and (lead_data.get("email") or lead_data.get("phone"))
                    and lead_data.get("requirement")
                ):
                    lead = create_lead(
                        db,
                        {
                            "name": lead_data.get("name"),
                            "email": lead_data.get("email"),
                            "phone": lead_data.get("phone"),
                            "company": lead_data.get("company"),
                            "business_type": lead_data.get("business_type"),
                            "source": "chat",
                            # No consent prompt is shown; preserve the explicit false state.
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
                    lead_result = {
                        "saved": True,
                        "lead": lead_to_dict(lead),
                        "missing_information": missing["missing_fields"],
                    }
            except (LeadGeminiConfigurationError, LeadExtractionError):
                # Chat replies must remain available if background lead extraction fails.
                logger.exception("Automatic lead extraction failed for chat session %s", payload.session_id)
            except Exception:
                db.rollback()
                logger.exception("Automatic CRM lead save failed for chat session %s", payload.session_id)

    if lead_result["saved"]:
        reply += "\\n\\nThanks! I've saved your enquiry to our CRM. Our team can review your requirements."

    return APIResponse(
        success=True,
        message="AI response generated successfully.",
        data={
            "session_id": payload.session_id,
            "reply": reply,
            "lead_saved": lead_result["saved"],
            "lead": lead_result["lead"],
            "missing_information": lead_result["missing_information"],
        },
    )
