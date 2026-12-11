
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
