
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models.conversation import Conversation, Message
from backend.services.ai_service import AIService

router = APIRouter(prefix="/conversations", tags=["Conversations"])


class MessageRequest(BaseModel):
    message: str


@router.post("/")
def create_conversation(db: Session = Depends(get_db)):
    conversation = Conversation(session_id=str(uuid4()))

    db.add(conversation)
    db.commit()
    db.refresh(conversation)

    return {
        "session_id": conversation.session_id,
        "message": "Conversation created successfully."
    }


@router.post("/{session_id}/messages")
def send_message(
    session_id: str,
    request: MessageRequest,
    db: Session = Depends(get_db),
):
    message_text = request.message.strip()

    if not message_text:
        raise HTTPException(
            status_code=400,
            detail="Message cannot be empty."
        )

    conversation = (
        db.query(Conversation)
        .filter(Conversation.session_id == session_id)
        .first()
    )

    if not conversation:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found."
        )

    # Save the customer's message first.
    user_message = Message(
        conversation_id=conversation.id,
        role="user",
        content=message_text,
    )

    db.add(user_message)
    db.commit()
    db.refresh(user_message)

    # Read previous messages to maintain conversation context.
    history = [
        {
            "role": item.role,
            "content": item.content,
        }
        for item in (
            db.query(Message)
            .filter(
                Message.conversation_id == conversation.id,
                Message.id != user_message.id,
            )
            .order_by(Message.id.asc())
            .all()
        )
    ]

    # Generate the AI response.
    try:
        ai_service = AIService()
        reply = ai_service.generate_response(
            message=message_text,
            history=history,
        )

    except Exception as error:
        print("Conversation AI Error:", error)
        raise HTTPException(
            status_code=503,
            detail="AI service is temporarily unavailable."
        )

    # Save the AI response.
    assistant_message = Message(
        conversation_id=conversation.id,
        role="assistant",
        content=reply,
    )

    db.add(assistant_message)
    db.commit()
    db.refresh(assistant_message)

    return {
        "session_id": session_id,
        "user_message": message_text,
        "reply": reply,
    }


@router.get("/{session_id}/messages")
def get_conversation_history(
    session_id: str,
    db: Session = Depends(get_db),
):
    conversation = (
        db.query(Conversation)
        .filter(Conversation.session_id == session_id)
        .first()
    )

    if not conversation:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found."
        )

    messages = (
        db.query(Message)
        .filter(Message.conversation_id == conversation.id)
        .order_by(Message.id.asc())
        .all()
    )

    return {
        "session_id": session_id,
        "messages": [
            {
                "role": item.role,
                "content": item.content,
                "created_at": item.created_at,
            }
            for item in messages
        ],
    }
