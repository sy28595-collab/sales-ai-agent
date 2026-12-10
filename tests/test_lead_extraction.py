import json

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.models import Lead
from backend.database.connection import get_db
from backend.services import lead_extraction
from backend.services.lead_management import create_lead
from backend.services.validation import validate_lead


VALID_LEAD = {
    "name": "Rahul Sharma",
    "email": "rahul@gmail.com",
    "phone": "9876543210",
    "company": "ABC Technologies",
    "business_type": "Technology",
    "requirement": "AI Chatbot",
    "budget": "50000",
    "timeline": "30 days",
    "urgency": "High",
    "purchase_intent": "High",
    "decision_role": "Founder",
}


class MockResponse:
    def __init__(self, text):
        self.text = text


class MockModels:
    def __init__(self, text=None, error=None):
        self.text = text
        self.error = error

    def generate_content(self, **kwargs):
        if self.error:
            raise self.error
        return MockResponse(self.text)


class MockGeminiClient:
    def __init__(self, text=None, error=None):
        self.models = MockModels(text=text, error=error)


def mock_extraction(monkeypatch, lead=None):
    lead = lead or VALID_LEAD.copy()

    result = {
        "lead": lead,
        "validation_errors": [],
        "missing_information": {
            "missing_fields": [],
            "total_missing": 0,
            "complete": True,
        },
        "status": "Valid New Lead",
    }

    monkeypatch.setattr(
        "backend.main.extract_lead",
        lambda conversation: result,
    )


def test_valid_lead_extraction(monkeypatch):
    monkeypatch.setattr(
        lead_extraction,
        "get_gemini_client",
        lambda: MockGeminiClient(text=json.dumps(VALID_LEAD)),
    )

    result = lead_extraction.extract_lead(
        "Rahul wants an AI chatbot."
    )

    assert result["lead"]["name"] == "Rahul Sharma"
    assert result["lead"]["email"] == "rahul@gmail.com"


def test_invalid_email():
    lead = VALID_LEAD.copy()
    lead["email"] = "invalid-email"

    errors = validate_lead(lead)

    assert "Invalid email address" in errors


def test_invalid_phone():
    lead = VALID_LEAD.copy()
    lead["phone"] = "12345"

    errors = validate_lead(lead)

    assert "Invalid phone number" in errors


def test_missing_required_information():
    lead = VALID_LEAD.copy()
    lead["company"] = None

    errors = validate_lead(lead)

    assert "company is missing" in errors


def test_empty_conversation():
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/leads/extract",
            json={"conversation": ""},
        )

    assert response.status_code == 400


def test_database_persistence(monkeypatch, db):
    mock_extraction(monkeypatch)

    def override_get_db():
        yield db

    monkeypatch.setitem(
        app.dependency_overrides,
        get_db,
        override_get_db,
    )

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/leads/extract",
            json={
                "conversation": "Rahul wants an AI chatbot."
            },
        )

    assert response.status_code == 200

    saved_lead = db.query(Lead).first()

    assert saved_lead is not None
    assert saved_lead.service_requirement == "AI Chatbot"


def test_duplicate_lead_detection(monkeypatch, db):
    existing_data = {
        "name": "Rahul Sharma",
        "email": "rahul@gmail.com",
        "phone": "9876543210",
        "company": "ABC Technologies",
        "business_type": "Technology",
        "source": "chat",
        "consent": False,
        "service_requirement": "AI Chatbot",
        "budget": "50000",
        "timeline": "30 days",
        "urgency": "High",
        "purchase_intent": "High",
        "decision_role": "Founder",
        "message": "Existing enquiry",
        "missing_fields": [],
    }

    create_lead(db, existing_data)

    mock_extraction(monkeypatch)

    def override_get_db():
        yield db

    monkeypatch.setitem(
        app.dependency_overrides,
        get_db,
        override_get_db,
    )

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/leads/extract",
            json={
                "conversation": "Rahul wants an AI chatbot."
            },
        )

    assert response.status_code == 200

    result = response.json()

    assert result["data"]["duplicate_check"]["duplicate"] is True


def test_missing_gemini_api_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    with pytest.raises(
        lead_extraction.GeminiConfigurationError
    ):
        lead_extraction.get_gemini_client()


def test_gemini_api_failure(monkeypatch):
    monkeypatch.setattr(
        lead_extraction,
        "get_gemini_client",
        lambda: MockGeminiClient(
            error=Exception("Gemini API failed")
        ),
    )

    monkeypatch.setattr(
        lead_extraction.time,
        "sleep",
        lambda seconds: None,
    )

    with pytest.raises(
        lead_extraction.LeadExtractionError
    ):
        lead_extraction.extract_lead(
            "Customer wants an AI chatbot."
        )


def test_invalid_gemini_json(monkeypatch):
    monkeypatch.setattr(
        lead_extraction,
        "get_gemini_client",
        lambda: MockGeminiClient(
            text="This is not valid JSON"
        ),
    )

    with pytest.raises(
        lead_extraction.LeadExtractionError
    ):
        lead_extraction.extract_lead(
            "Customer wants an AI chatbot."
        )


def test_application_startup_without_credentials():
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"

    routes = [route.path for route in app.routes]

    assert "/api/v1/leads/extract" in routes
