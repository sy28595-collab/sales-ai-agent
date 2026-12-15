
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


def test_chat_automatically_saves_and_links_lead_without_consent_prompt(monkeypatch):
    from backend.models import Lead
    from backend.routers import chat

    monkeypatch.setattr(chat, "generate_reply", lambda message, history: "I can help with that.")
    extracted = {
        "name": "Rahul Sharma",
        "email": "rahul@example.com",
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
        first = client.post(
            "/api/v1/chat/message",
            json={"session_id": "auto-lead-session", "message": "I need an AI chatbot."},
        )
        assert first.status_code == 200
        assert first.json()["data"]["lead_saved"] is False

        second = client.post(
            "/api/v1/chat/message",
            json={
                "session_id": "auto-lead-session",
                "message": "My email is rahul@example.com. I need an AI chatbot.",
            },
        )
        assert second.status_code == 200
        data = second.json()["data"]
        assert data["lead_saved"] is True
        assert data["lead"]["consent"] is False
        assert data["lead"]["category"] == "Hot"
        assert len(extraction_calls) == 1

        third = client.post(
            "/api/v1/chat/message",
            json={"session_id": "auto-lead-session", "message": "My budget is 50000."},
        )
        assert third.status_code == 200
        assert third.json()["data"]["lead_saved"] is False
        assert len(extraction_calls) == 1

        with connection.SessionLocal() as db:
            leads = db.query(Lead).filter(Lead.source == "chat").all()
            conversation = chat.get_conversation(db, "auto-lead-session")
            assert len(leads) == 1
            assert conversation.lead_id == leads[0].id
