import pytest
from fastapi.testclient import TestClient

from backend.database.connection import get_db
from backend.main import app
from backend.models import Lead
from backend.routers import lead_extraction as extraction_router
from backend.services import lead_extraction

VALID_LEAD = {
    "name": "Rahul Sharma",
    "email": "rahul@gmail.com",
    "phone": "+91 98765 43210",
    "company": "ABC Technologies",
    "business_type": "Technology",
    "requirement": "AI Chatbot",
    "budget": "50000",
    "timeline": "30 days",
    "urgency": "High",
    "purchase_intent": "High",
    "decision_role": "Founder",
}


def client_for_db(db):
    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app)


@pytest.fixture
def client(db):
    test_client = client_for_db(db)
    yield test_client
    app.dependency_overrides.pop(get_db, None)


def mock_extraction(monkeypatch, lead=None):
    extracted = {**VALID_LEAD, **(lead or {})}
    monkeypatch.setattr(
        extraction_router,
        "extract_lead",
        lambda _conversation: {
            "lead": extracted,
            "validation_errors": [],
            "missing_information": {},
            "status": "Extracted",
        },
    )


def test_valid_extraction_persists_and_scores_lead(client, db, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    mock_extraction(monkeypatch)
    response = client.post(
        "/api/v1/leads/extract",
        json={"conversation": "I need an AI chatbot.", "consent": True},
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["success"] is True
    assert payload["data"]["lead"]["source"] == "chat"
    assert payload["data"]["lead"]["consent"] is True
    assert payload["data"]["lead"]["score"] == 100
    assert payload["data"]["lead"]["category"] == "Hot"
    assert db.query(Lead).count() == 1


def test_missing_optional_fields_are_saved_and_reported(client, db, monkeypatch):
    mock_extraction(monkeypatch, {"company": None, "budget": None, "timeline": None})
    response = client.post(
        "/api/v1/leads/extract",
        json={"conversation": "I need a website."},
    )

    assert response.status_code == 201
    data = response.json()["data"]
    assert "company" in data["missing_information"]["missing_fields"]
    assert "budget" in data["missing_information"]["missing_fields"]
    assert data["lead"]["consent"] is False
    assert data["lead"]["category"] != "Hot" or data["lead"]["status"] != "qualified"


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("email", "not-an-email", "Invalid email address"),
        ("phone", "12-ab", "Invalid phone number"),
    ],
)
def test_invalid_supplied_contact_is_rejected(client, monkeypatch, field, value, message):
    mock_extraction(monkeypatch, {field: value})
    response = client.post(
        "/api/v1/leads/extract",
        json={"conversation": "Please contact me."},
    )
    assert response.status_code == 422
    assert message in str(response.json())


def test_duplicate_detection_uses_canonical_database_matcher(client, db, monkeypatch):
    from backend.services.lead_management import create_lead

    create_lead(
        db,
        {
            "name": "Rahul Sharma",
            "email": "rahul@gmail.com",
            "phone": "9876543210",
            "source": "chat",
            "consent": True,
            "service_requirement": "AI Chatbot",
        },
    )
    mock_extraction(monkeypatch)
    response = client.post(
        "/api/v1/leads/extract",
        json={"conversation": "I need an AI chatbot."},
    )

    assert response.status_code == 201
    duplicate = response.json()["data"]["duplicate_check"]
    assert duplicate["duplicate"] is True
    assert duplicate["duplicate_of_id"] is not None


def test_empty_conversation_is_rejected(client, monkeypatch):
    response = client.post(
        "/api/v1/leads/extract",
        json={"conversation": "   "},
    )
    assert response.status_code == 422


def test_missing_gemini_key_raises_configuration_error(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(lead_extraction.GeminiConfigurationError):
        lead_extraction.get_gemini_client()


def test_gemini_failure_is_mapped_to_502(client, monkeypatch):
    def fail(_conversation):
        raise lead_extraction.LeadExtractionError("provider failure")

    monkeypatch.setattr(extraction_router, "extract_lead", fail)
    response = client.post(
        "/api/v1/leads/extract",
        json={"conversation": "I need a CRM."},
    )
    assert response.status_code == 502


def test_gemini_configuration_error_is_mapped_to_503(client, monkeypatch):
    def fail(_conversation):
        raise lead_extraction.GeminiConfigurationError("missing key")

    monkeypatch.setattr(extraction_router, "extract_lead", fail)
    response = client.post(
        "/api/v1/leads/extract",
        json={"conversation": "I need a CRM."},
    )
    assert response.status_code == 503


def test_existing_application_routes_remain_registered(client):
    response = client.get("/openapi.json")

    assert response.status_code == 200

    paths = set(response.json()["paths"].keys())

    assert "/api/v1/leads/extract" in paths
    assert "/api/v1/leads" in paths
    assert "/api/v1/chat/message" in paths
    assert "/api/v1/notifications" in paths
    assert "/api/v1/dashboard/summary" in paths


def test_extraction_service_rejects_invalid_json(monkeypatch):
    class FakeModels:
        def generate_content(self, **_kwargs):
            return type("Response", (), {"text": "not json"})()

    class FakeClient:
        models = FakeModels()

        def close(self):
            pass

    monkeypatch.setattr(lead_extraction, "get_gemini_client", lambda: FakeClient())
    with pytest.raises(lead_extraction.LeadExtractionError, match="invalid JSON"):
        lead_extraction.extract_lead("Customer wants a CRM.")
