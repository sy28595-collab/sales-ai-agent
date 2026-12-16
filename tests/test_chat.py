
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.database import connection
from backend.database.connection import Base
from backend.main import app
from backend.routers import chat
from backend.services.gemini_service import (
    GeminiConfigurationError,
    GeminiServiceError,
)
from backend.services.lead_management import get_conversation_history


def make_chat_client(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    monkeypatch.setattr(connection, "engine", engine)
    monkeypatch.setattr(
        connection,
        "SessionLocal",
        sessionmaker(
            bind=engine,
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        ),
    )

    Base.metadata.create_all(bind=engine)

    return TestClient(app)


def test_successful_chat_saves_both_messages(monkeypatch):
    monkeypatch.setattr(
        chat,
        "generate_reply",
        lambda message, history: "Mock Gemini reply",
    )

    with make_chat_client(monkeypatch) as client:
        response = client.post(
            "/api/v1/chat/message",
            json={
                "session_id": "test-success",
                "message": "Hello hotel assistant",
            },
        )

        assert response.status_code == 200
        assert response.json()["data"]["reply"] == "Mock Gemini reply"

        with connection.SessionLocal() as db:
            history = get_conversation_history(db, "test-success")

        assert len(history) == 2
        assert [m["role"] for m in history] == [
            "user",
            "assistant",
        ]


def test_same_session_uses_previous_history(monkeypatch):
    received_history = []

    def fake_generate_reply(message, history):
        received_history.append(history)
        return "Mock reply"

    monkeypatch.setattr(chat, "generate_reply", fake_generate_reply)

    with make_chat_client(monkeypatch) as client:
        for message in ["First message", "Second message"]:
            response = client.post(
                "/api/v1/chat/message",
                json={
                    "session_id": "test-context",
                    "message": message,
                },
            )
            assert response.status_code == 200

        assert len(received_history) == 2
        assert received_history[0] == []
        assert len(received_history[1]) == 2
        assert received_history[1][0]["content"] == "First message"
        assert received_history[1][1]["content"] == "Mock reply"


def test_empty_chat_message_returns_422(monkeypatch):
    with make_chat_client(monkeypatch) as client:
        response = client.post(
            "/api/v1/chat/message",
            json={
                "session_id": "test-empty",
                "message": "",
            },
        )

        assert response.status_code == 422


def test_missing_gemini_api_key_returns_503(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    with make_chat_client(monkeypatch) as client:
        response = client.post(
            "/api/v1/chat/message",
            json={
                "session_id": "test-no-key",
                "message": "Hello",
            },
        )

        assert response.status_code == 503


def test_gemini_failure_returns_502(monkeypatch):
    def fake_generate_reply(message, history):
        raise GeminiServiceError("Mock Gemini failure")

    monkeypatch.setattr(chat, "generate_reply", fake_generate_reply)

    with make_chat_client(monkeypatch) as client:
        response = client.post(
            "/api/v1/chat/message",
            json={
                "session_id": "test-api-error",
                "message": "Hello",
            },
        )

        assert response.status_code == 502


def test_failed_gemini_request_does_not_save_messages(monkeypatch):
    def fake_generate_reply(message, history):
        raise GeminiServiceError("Mock Gemini failure")

    monkeypatch.setattr(chat, "generate_reply", fake_generate_reply)

    with make_chat_client(monkeypatch) as client:
        response = client.post(
            "/api/v1/chat/message",
            json={
                "session_id": "test-no-save",
                "message": "Hello",
            },
        )

        assert response.status_code == 502

        with connection.SessionLocal() as db:
            history = get_conversation_history(db, "test-no-save")

        assert len(history) == 0


def test_chat_saves_lead_only_when_ended_and_email_is_optional(monkeypatch):
    from backend.models import Lead

    monkeypatch.setattr(chat, "generate_reply", lambda message, history: "I can help with that.")
    extracted = {
        "name": "Rahul Sharma",
        "email": None,
        "phone": "+91 98765 43210",
        "company": "ABC Technologies",
        "business_type": "Technology",
        "requirement": "AI chatbot for website enquiries",
        "budget": "50000",
        "timeline": "30 days",
        "urgency": "High",
        "purchase_intent": "High",
        "decision_role": "Founder",
    }
    extraction_calls = []
    monkeypatch.setattr(
        chat,
        "extract_lead",
        lambda transcript: extraction_calls.append(transcript) or {"lead": extracted},
    )

    with make_chat_client(monkeypatch) as client:
        for message in [
            "I need an AI chatbot.",
            "My name is Rahul Sharma and my phone is +91 98765 43210.",
        ]:
            response = client.post(
                "/api/v1/chat/message",
                json={"session_id": "finished-chat", "message": message},
            )
            assert response.status_code == 200
            assert response.json()["data"]["lead_saved"] is False

        assert len(extraction_calls) == 2
        assert all("user:" in transcript for transcript in extraction_calls)
        with connection.SessionLocal() as db:
            assert db.query(Lead).filter(Lead.source == "chat").count() == 0

        ended = client.post(
            "/api/v1/chat/end",
            json={"session_id": "finished-chat"},
        )
        assert ended.status_code == 200
        data = ended.json()["data"]
        assert data["lead_saved"] is True
        assert data["lead"]["customer"]["name"] == "Rahul Sharma"
        assert data["lead"]["customer"]["email"] is None
        assert data["lead"]["customer"]["phone"] == "+919876543210"
        assert data["lead"]["source"] == "chat"
        assert data["lead"]["consent"] is False
        # Lead extraction runs incrementally after each message; ending the chat
        # should reuse the latest extracted details rather than call the LLM again.
        assert len(extraction_calls) == 2

        with connection.SessionLocal() as db:
            leads = db.query(Lead).filter(Lead.source == "chat").all()
            conversation = chat.get_conversation(db, "finished-chat")
            assert len(leads) == 1
            assert conversation.lead_id == leads[0].id


def test_chat_end_does_not_save_without_valid_name_and_phone(monkeypatch):
    from backend.models import Lead

    monkeypatch.setattr(chat, "generate_reply", lambda message, history: "Please share your details.")
    extracted = {
        "name": "Rahul Sharma",
        "email": None,
        "phone": None,
        "company": None,
        "business_type": None,
        "requirement": "AI chatbot",
        "budget": None,
        "timeline": None,
        "urgency": None,
        "purchase_intent": None,
        "decision_role": None,
    }
    monkeypatch.setattr(chat, "extract_lead", lambda transcript: {"lead": extracted})

    with make_chat_client(monkeypatch) as client:
        client.post(
            "/api/v1/chat/message",
            json={"session_id": "missing-phone", "message": "My name is Rahul Sharma."},
        )
        ended = client.post("/api/v1/chat/end", json={"session_id": "missing-phone"})
        assert ended.status_code == 200
        assert ended.json()["data"]["lead_saved"] is False
        assert "phone number" in ended.json()["data"]["required_missing"]

        with connection.SessionLocal() as db:
            assert db.query(Lead).filter(Lead.source == "chat").count() == 0


def test_chat_updates_extracted_details_and_abandonment_saves_valid_lead(monkeypatch):
    import json
    from backend.models import Lead

    monkeypatch.setattr(chat, "generate_reply", lambda message, history: "Thanks, I have noted that.")
    extracted = {
        "name": "Amit Verma",
        "email": None,
        "phone": "+91 98765 43210",
        "company": "Verma Tech",
        "business_type": "Technology",
        "requirement": "Website chatbot",
        "budget": "50000",
        "timeline": "1 month",
        "urgency": "Normal",
        "purchase_intent": "High",
        "decision_role": None,
    }
    monkeypatch.setattr(chat, "extract_lead", lambda transcript: {"lead": extracted})

    with make_chat_client(monkeypatch) as client:
        response = client.post(
            "/api/v1/chat/message",
            json={"session_id": "abandoned-valid", "message": "My name is Amit Verma and phone is +91 98765 43210"},
        )
        assert response.status_code == 200

        with connection.SessionLocal() as db:
            conversation = chat.get_conversation(db, "abandoned-valid")
            saved_fields = json.loads(conversation.lead_data)
            assert saved_fields["name"] == "Amit Verma"
            assert saved_fields["phone"] == "+91 98765 43210"
            assert conversation.status == "active"

        abandoned = client.post("/api/v1/chat/abandon", json={"session_id": "abandoned-valid"})
        assert abandoned.status_code == 200
        assert abandoned.json()["data"]["status"] == "abandoned"
        assert abandoned.json()["data"]["lead_saved"] is True

        with connection.SessionLocal() as db:
            conversation = chat.get_conversation(db, "abandoned-valid")
            assert conversation.status == "abandoned"
            assert db.query(Lead).filter(Lead.source == "chat").count() == 1


def test_abandoned_chat_without_name_or_phone_is_retained_without_lead(monkeypatch):
    from backend.models import Lead

    monkeypatch.setattr(chat, "generate_reply", lambda message, history: "How can I help?")
    extracted = {
        "name": None, "email": None, "phone": None, "company": None,
        "business_type": None, "requirement": "General enquiry", "budget": None,
        "timeline": None, "urgency": None, "purchase_intent": None, "decision_role": None,
    }
    monkeypatch.setattr(chat, "extract_lead", lambda transcript: {"lead": extracted})

    with make_chat_client(monkeypatch) as client:
        client.post(
            "/api/v1/chat/message",
            json={"session_id": "abandoned-incomplete", "message": "I need some information."},
        )
        abandoned = client.post("/api/v1/chat/abandon", json={"session_id": "abandoned-incomplete"})
        assert abandoned.status_code == 200
        assert abandoned.json()["data"]["lead_saved"] is False

        with connection.SessionLocal() as db:
            conversation = chat.get_conversation(db, "abandoned-incomplete")
            assert conversation.status == "abandoned"
            assert len(get_conversation_history(db, "abandoned-incomplete")) == 2
            assert db.query(Lead).filter(Lead.source == "chat").count() == 0
