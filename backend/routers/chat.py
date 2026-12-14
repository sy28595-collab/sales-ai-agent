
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
from backend.services.lead_management import (
    add_message,
    get_conversation_history,
)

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


class ChatMessageRead(BaseModel):
    session_id: str
    reply: str


@router.post("/message", response_model=APIResponse[ChatMessageRead])
def send_chat_message(
    payload: ChatMessageCreate,
    db: Session = Depends(get_db),
):
    # Get previous conversation history.
    history = get_conversation_history(
        db,
        payload.session_id,
        limit=12,
    )

    # Generate AI response first.
    try:
        reply = generate_reply(
            message=payload.message,
            history=history,
        )
    except GeminiConfigurationError as exc:
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc
    except GeminiServiceError as exc:
        raise HTTPException(
            status_code=502,
            detail=str(exc),
        ) from exc

    # Save customer message after successful generation.
    add_message(
        db,
        payload.session_id,
        "user",
        payload.message,
    )

    # Save assistant response.
    add_message(
        db,
        payload.session_id,
        "assistant",
        reply,
    )

    return APIResponse(
        success=True,
        message="AI response generated successfully.",
        data=ChatMessageRead(
            session_id=payload.session_id,
            reply=reply,
        ),
    )