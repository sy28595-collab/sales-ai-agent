import sys
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.database import connection
from backend.database.connection import Base
from backend.main import app
from backend.models.constants import PIPELINE_STAGES
from backend.models.crm import LeadScoreFactor
from backend.models.customer import Customer
from backend.models.lead import Lead
from backend.services import lead_management, lead_scoring
from backend.services.lead_scoring import FactorResult, save_lead_score


def make_client(monkeypatch) -> TestClient:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    monkeypatch.setattr(connection, "engine", engine)
    monkeypatch.setattr(
        connection,
        "SessionLocal",
        sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False),
    )
    monkeypatch.setenv("ADMIN_API_KEY", "test-admin-api-key-with-at-least-32-characters")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    Base.metadata.drop_all(bind=engine)
    return TestClient(
        app,
        headers={"X-API-Key": "test-admin-api-key-with-at-least-32-characters"},
    )


def response_data(response):
    payload = response.json()
    assert payload["success"] is True
    assert "message" in payload
    assert "data" in payload
    assert "meta" in payload
    return payload["data"]


def created_lead(client: TestClient, response) -> dict:
    submission = response_data(response)
    assert set(submission) == {"id"}
    detail = client.get(f"/api/v1/leads/{submission['id']}")
    assert detail.status_code == 200
    return response_data(detail)


@pytest.mark.parametrize(
    ("incomplete_factor", "error_message"),
    [
        (
            FactorResult(name="", points=0, maximum=20, reason="No requirement provided"),
            "Score factor 2 is incomplete: name is required.",
        ),
        (
            FactorResult(name="budget_fit", points=0, maximum=20, reason=" "),
            "Score factor 'budget_fit' is incomplete: reason is required.",
        ),
    ],
)
def test_save_lead_score_rejects_incomplete_factors(
    monkeypatch, incomplete_factor: FactorResult, error_message: str
) -> None:
    with make_client(monkeypatch):
        lead = Lead(
            customer=Customer(name="Incomplete Factor"),
            source="test",
            consent=True,
        )
        previous_factor = LeadScoreFactor(
            factor="previous",
            points=10,
            max_points=20,
            reason="Previous score",
            ruleset_version="2.0",
        )
        lead.score_factors.append(previous_factor)

        with connection.SessionLocal() as db:
            with pytest.raises(ValueError, match=error_message):
                save_lead_score(
                    db,
                    lead,
                    [
                        FactorResult(
                            name="requirement_clarity",
                            points=20,
                            maximum=20,
                            reason="Requirement provided",
                        ),
                        incomplete_factor,
                    ],
                )

        assert lead.score_factors == [previous_factor]


def test_duplicate_lead_reuses_customer_and_is_not_qualified(monkeypatch) -> None:
    with make_client(monkeypatch) as client:
        payload = {
            "customer": {"name": "Duplicate Contact", "email": "duplicate@example.com"},
            "source": "website_form",
            "consent": True,
            "service_requirement": "CRM integration",
            "budget": "$5k",
        }
        first = client.post("/api/v1/leads", json=payload)
        duplicate = client.post("/api/v1/leads", json={**payload, "source": "chat"})

        assert first.status_code == 201
        assert duplicate.status_code == 201
        first_lead = created_lead(client, first)
        duplicate_lead = created_lead(client, duplicate)
        assert duplicate_lead["customer"]["id"] == first_lead["customer"]["id"]
        assert duplicate_lead["is_duplicate"] is True
        assert duplicate_lead["duplicate_of_id"] == first_lead["id"]
        assert duplicate_lead["category"] == "Nurture"
        assert duplicate_lead["status"] == "new"


def test_flat_website_payload_and_common_response_contract(monkeypatch) -> None:
    with make_client(monkeypatch) as client:
        response = client.post(
            "/api/v1/leads",
            json={
                "name": "Website Contact",
                "email": "website@example.com",
                "phone": "+91 9876543210",
                "company": "Northwind",
                "service": "CRM integration",
                "message": "Please contact me",
                "consent": True,
            },
        )

        assert response.status_code == 201
        envelope = response.json()
        assert envelope["success"] is True
        assert envelope["message"] == "Lead created successfully"
        assert envelope["meta"] is None
        assert set(envelope["data"]) == {"id"}
        lead = created_lead(client, response)
        assert lead["customer"]["name"] == "Website Contact"
        assert lead["service_requirement"] == "CRM integration"
        assert lead["score"] == 30
        assert lead["created_at"].endswith(("Z", "+00:00"))
        assert lead["updated_at"].endswith(("Z", "+00:00"))

        health = client.get("/")
        assert health.status_code == 200
        assert health.json()["success"] is True
        assert health.json()["data"]["message"] == "Sales AI Agent API is running"


def test_crm_search_filters_and_pagination_use_standard_envelope(monkeypatch) -> None:
    with make_client(monkeypatch) as client:
        for name, company in (
            ("Northwind One", "Northwind Labs"),
            ("Northwind Two", "Northwind Systems"),
            ("Contoso", "Contoso"),
        ):
            response = client.post(
                "/api/v1/leads",
                json={
                    "customer": {
                        "name": name,
                        "email": f"{name.lower().replace(' ', '.')}@example.com",
                        "company": company,
                    },
                    "source": "manual",
                    "consent": True,
                    "service_requirement": "CRM integration",
                    "budget": "$5k",
                    "timeline": "This quarter",
                },
            )
            assert response.status_code == 201

        response = client.get(
            "/api/v1/leads",
            params={
                "search": "Northwind",
                "category": "Warm",
                "source": "manual",
                "include_duplicates": "false",
                "sort_by": "score",
                "descending": "false",
                "limit": 1,
                "offset": 1,
            },
        )

        assert response.status_code == 200
        envelope = response.json()
        assert envelope["success"] is True
        assert envelope["meta"] == {"total": 2, "limit": 1, "offset": 1}
        assert len(envelope["data"]) == 1
        assert envelope["data"][0]["customer"]["name"].startswith("Northwind")


def test_clearing_scoring_input_recalculates_lead(monkeypatch) -> None:
    with make_client(monkeypatch) as client:
        created = client.post(
            "/api/v1/leads",
            json={
                "customer": {"name": "Clear Requirement", "email": "clear@example.com"},
                "source": "manual",
                "consent": True,
                "service_requirement": "CRM integration",
                "budget": "$5k",
                "timeline": "This quarter",
            },
        )
        lead = created_lead(client, created)
        assert lead["score"] == 70

        updated = client.patch(
            f"/api/v1/leads/{lead['id']}",
            json={"service_requirement": None},
        )
        assert updated.status_code == 200
        updated_lead = response_data(updated)
        assert updated_lead["service_requirement"] is None
        assert updated_lead["score"] == 50
        assert updated_lead["category"] == "Nurture"


def test_rescoring_preserves_manual_override_and_pipeline_stage(monkeypatch) -> None:
    with make_client(monkeypatch) as client:
        created = client.post(
            "/api/v1/leads",
            json={
                "customer": {"name": "Manual Override", "email": "override@example.com"},
                "source": "manual",
                "consent": True,
                "service_requirement": "CRM integration",
                "budget": "$5k",
                "timeline": "This quarter",
            },
        )
        lead = created_lead(client, created)
        with connection.SessionLocal() as db:
            lead_management.override_lead_score(
                db,
                lead["id"],
                reason="Reviewed by sales manager",
                changed_by="sales-manager",
                score=95,
                category="Hot",
            )
            lead_management.update_pipeline_stage(db, lead["id"], "won")

        updated = client.patch(
            f"/api/v1/leads/{lead['id']}",
            json={"service_requirement": None},
        )
        assert updated.status_code == 200
        updated_lead = response_data(updated)
        assert updated_lead["score"] == 95
        assert updated_lead["category"] == "Hot"
        assert updated_lead["score_overridden"] is True
        assert updated_lead["assigned_to"] is None
        assert updated_lead["status"] == "qualified"
        assert updated_lead["pipeline_stage"] == "won"

        with connection.SessionLocal() as db:
            assert lead_management.get_lead_history(db, lead["id"])[-1].action == (
                "rescored_while_overridden"
            )


def test_error_envelope_pipeline_stage_and_cors(monkeypatch) -> None:
    with make_client(monkeypatch) as client:
        disqualified = client.post(
            "/api/v1/leads",
            json={
                "customer": {"name": "Unqualified", "email": "unqualified@example.com"},
                "consent": True,
            },
        )
        assert disqualified.status_code == 201
        lead = created_lead(client, disqualified)
        assert lead["category"] == "Disqualified"
        assert lead["pipeline_stage"] == "lost"
        assert lead["pipeline_stage"] in PIPELINE_STAGES

        invalid_filter = client.get(
            "/api/v1/leads", params={"pipeline_stage": "disqualified"}
        )
        assert invalid_filter.status_code == 422
        error = invalid_filter.json()
        assert error["success"] is False
        assert error["message"].startswith("Invalid pipeline stage")
        assert error["data"] is None

        missing_lead = client.get("/api/v1/leads/999")
        assert missing_lead.status_code == 404
        assert missing_lead.json() == {
            "success": False,
            "message": "Lead not found",
            "data": None,
            "meta": None,
        }

        allowed_origin = "http://127.0.0.1:5500"
        preflight = client.options(
            "/api/v1/leads",
            headers={
                "Origin": allowed_origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        assert preflight.status_code == 200
        assert preflight.headers["access-control-allow-origin"] == allowed_origin

        rejected_preflight = client.options(
            "/api/v1/leads",
            headers={
                "Origin": "https://untrusted.example",
                "Access-Control-Request-Method": "POST",
            },
        )
        assert rejected_preflight.status_code == 400
        assert "access-control-allow-origin" not in rejected_preflight.headers


def test_validation_errors_and_openapi_routes(monkeypatch) -> None:
    with make_client(monkeypatch) as client:
        docs = client.get("/docs")
        spec_response = client.get("/openapi.json")
        assert docs.status_code == 200
        assert spec_response.status_code == 200
        paths = spec_response.json()["paths"]
        assert "/api/v1/leads" in paths
        assert "/api/v1/notifications" in paths
        assert paths["/api/v1/leads"]["post"].get("security") is None
        assert paths["/api/v1/leads"]["get"]["security"]

        invalid_source = client.post(
            "/api/v1/leads",
            json={
                "customer": {"name": "Invalid Source"},
                "source": "unknown",
                "consent": True,
            },
        )
        assert invalid_source.status_code == 422
        error = invalid_source.json()
        assert error["success"] is False
        assert error["message"] == "Request validation failed"
        assert error["data"] is None
        assert error["meta"]["errors"]

        invalid_limit = client.get("/api/v1/leads", params={"limit": 0})
        assert invalid_limit.status_code == 422
        assert invalid_limit.json()["success"] is False


def test_admin_api_key_protects_crm_and_notification_routes(monkeypatch) -> None:
    with make_client(monkeypatch) as client:
        created = client.post(
            "/api/v1/leads",
            headers={"X-API-Key": ""},
            json={
                "customer": {"name": "Protected Lead", "email": "protected@example.com"},
                "consent": True,
                "service_requirement": "Sales automation",
                "budget": "$10k",
                "timeline": "This month",
                "purchase_intent": "Ready",
            },
        )
        assert created.status_code == 201
        lead_id = response_data(created)["id"]

        assert client.get("/api/v1/leads", headers={"X-API-Key": ""}).status_code == 401
        assert client.get(
            f"/api/v1/leads/{lead_id}", headers={"X-API-Key": "wrong"}
        ).status_code == 401
        assert client.patch(
            f"/api/v1/leads/{lead_id}",
            headers={"X-API-Key": ""},
            json={"message": "unauthorized"},
        ).status_code == 401
        assert client.get(
            "/api/v1/notifications", headers={"X-API-Key": ""}
        ).status_code == 401
        assert client.patch(
            "/api/v1/notifications/1/read", headers={"X-API-Key": ""}
        ).status_code == 401

        monkeypatch.delenv("ADMIN_API_KEY")
        unavailable = client.get("/api/v1/leads")
        assert unavailable.status_code == 503
        assert unavailable.json()["message"] == "Admin API key is not configured"


def test_qualified_lead_is_scored_and_notified(monkeypatch) -> None:
    with make_client(monkeypatch) as client:
        response = client.post(
            "/api/v1/leads",
            json={
                "customer": {
                    "name": "Avery Smith",
                    "company": "Northwind",
                    "email": "avery@example.com",
                },
                "source": "website_form",
                "consent": True,
                "service_requirement": "Sales automation",
                "budget": "$10k",
                "timeline": "This month",
                "purchase_intent": "Ready to buy",
            },
        )

        assert response.status_code == 201
        lead = created_lead(client, response)
        assert lead["score"] == 100
        assert lead["category"] == "Hot"
        assert lead["status"] == "qualified"
        assert len(lead["score_factors"]) == 5
        assert lead["scoring_version"] == "3.2"

        notifications = client.get("/api/v1/notifications?unread_only=true")
        assert notifications.status_code == 200
        assert len(response_data(notifications)) == 1
        notification = response_data(notifications)[0]
        assert notification["created_at"].endswith(("Z", "+00:00"))
        notification_id = notification["id"]

        marked_read = client.patch(f"/api/v1/notifications/{notification_id}/read")
        assert marked_read.status_code == 200
        assert response_data(marked_read)["is_read"] is True
        assert response_data(client.get("/api/v1/notifications?unread_only=true")) == []


def test_manual_add_uses_shared_hybrid_scoring(monkeypatch) -> None:
    with make_client(monkeypatch) as client:
        monkeypatch.setattr(
            lead_scoring,
            "_gemini_factor_assessment",
            lambda _lead: [
                FactorResult("requirement_clarity", 18, 20, "Specific CRM integration need"),
                FactorResult("budget_fit", 16, 20, "Budget is explicitly stated"),
                FactorResult("timeline_urgency", 15, 20, "Timeline is stated"),
                FactorResult("purchase_intent", 24, 30, "Strong buying signal"),
            ],
        )
        response = client.post(
            "/api/v1/leads",
            json={
                "customer": {"name": "Manual Hybrid Lead", "email": "manual@example.com"},
                "source": "manual",
                "consent": True,
                "service_requirement": "CRM integration",
                "budget": "₹2 lakh",
                "timeline": "Within 30 days",
                "purchase_intent": "Ready to proceed",
            },
        )
        assert response.status_code == 201
        lead = created_lead(client, response)
        assert lead["score"] == 83
        assert lead["category"] == "Hot"
        assert [factor["max_points"] for factor in lead["score_factors"]] == [20, 10, 20, 20, 30]
        assert lead["score_factors"][1]["points"] == 10


def test_scoring_scenarios_persist_factors_and_notify_only_hot(monkeypatch) -> None:
    scenarios = [
        ("empty", {}, 10, "Disqualified", [0, 10, 0, 0, 0]),
        (
            "requirement only",
            {"service_requirement": "CRM setup"},
            30,
            "Disqualified",
            [20, 10, 0, 0, 0],
        ),
        (
            "two signals",
            {"service_requirement": "CRM setup", "budget": "$5k"},
            50,
            "Nurture",
            [20, 10, 20, 0, 0],
        ),
        (
            "three signals",
            {
                "service_requirement": "CRM setup",
                "budget": "$5k",
                "timeline": "Next month",
            },
            70,
            "Warm",
            [20, 10, 20, 20, 0],
        ),
        (
            "four signals",
            {
                "service_requirement": "CRM setup",
                "budget": "$5k",
                "timeline": "Next month",
                "purchase_intent": "Ready",
            },
            100,
            "Hot",
            [20, 10, 20, 20, 30],
        ),
        (
            "all factors",
            {
                "service_requirement": "CRM setup",
                "budget": "$5k",
                "timeline": "Next month",
                "purchase_intent": "Ready",
            },
            100,
            "Hot",
            [20, 10, 20, 20, 30],
        ),
    ]

    with make_client(monkeypatch) as client:
        hot_lead_ids = []
        for label, signals, expected_score, expected_category, expected_points in scenarios:
            payload = {
                "customer": {
                    "name": label,
                    "email": f"{label.replace(' ', '.')}@example.com",
                },
                "source": "manual",
                "consent": True,
                **signals,
            }
            response = client.post("/api/v1/leads", json=payload)

            assert response.status_code == 201
            lead = created_lead(client, response)
            assert lead["score"] == expected_score
            assert lead["category"] == expected_category
            assert [factor["factor"] for factor in lead["score_factors"]] == [
                "requirement_clarity",
                "valid_contact",
                "budget_fit",
                "timeline_urgency",
                "purchase_intent",
            ]
            assert [factor["points"] for factor in lead["score_factors"]] == expected_points
            assert [factor["max_points"] for factor in lead["score_factors"]] == [20, 10, 20, 20, 30]

            persisted = client.get(f"/api/v1/leads/{lead['id']}")
            assert persisted.status_code == 200
            persisted_lead = response_data(persisted)
            assert persisted_lead["score"] == expected_score
            assert persisted_lead["category"] == expected_category
            assert persisted_lead["score_factors"] == lead["score_factors"]

            if expected_category == "Hot":
                hot_lead_ids.append(lead["id"])

        notifications = client.get("/api/v1/notifications")
        assert notifications.status_code == 200
        notification_data = response_data(notifications)
        assert [notification["lead_id"] for notification in notification_data] == list(
            reversed(hot_lead_ids)
        )
        assert all(
            notification["type"] == "high_priority_lead"
            for notification in notification_data
        )


def test_consent_is_required_and_score_updates_after_lead_changes(monkeypatch) -> None:
    with make_client(monkeypatch) as client:
        response = client.post(
            "/api/v1/leads",
            json={
                "customer": {"name": "Jordan Lee", "email": "jordan@example.com"},
                "source": "chat",
                "consent": False,
                "service_requirement": "Lead management",
                "budget": "$5k",
                "timeline": "Next month",
            },
        )
        lead = created_lead(client, response)
        assert lead["score"] == 70
        assert lead["status"] == "new"
        assert response_data(client.get("/api/v1/notifications")) == []

        updated = client.patch(f"/api/v1/leads/{lead['id']}", json={"consent": True})
        assert updated.status_code == 200
        assert response_data(updated)["status"] == "new"
        assert response_data(client.get("/api/v1/notifications")) == []

        updated = client.patch(
            f"/api/v1/leads/{lead['id']}", json={"purchase_intent": "Interested"}
        )
        assert updated.status_code == 200
        assert response_data(updated)["score"] == 100
        assert response_data(updated)["status"] == "qualified"
        assert len(response_data(client.get("/api/v1/notifications"))) == 1

        updated_again = client.patch(
            f"/api/v1/leads/{lead['id']}", json={"message": "Follow-up"}
        )
        assert updated_again.status_code == 200
        assert len(response_data(client.get("/api/v1/notifications"))) == 1


def test_score_threshold_qualifies_on_update(monkeypatch) -> None:
    with make_client(monkeypatch) as client:
        response = client.post(
            "/api/v1/leads",
            json={
                "customer": {"name": "Taylor Kim", "phone": "9876543210"},
                "source": "website_form",
                "consent": True,
                "service_requirement": "CRM integration",
                "budget": "$8k",
            },
        )
        lead = created_lead(client, response)
        assert lead["score"] == 50
        assert lead["category"] == "Nurture"
        assert lead["status"] == "new"

        updated = client.patch(
            f"/api/v1/leads/{lead['id']}", json={"purchase_intent": "High"}
        )
        assert updated.status_code == 200
        assert response_data(updated)["score"] == 80
        assert response_data(updated)["category"] == "Hot"
        assert response_data(updated)["status"] == "qualified"
        assert len(response_data(client.get("/api/v1/notifications"))) == 1


def test_score_categories_and_contact_validation(monkeypatch) -> None:
    with make_client(monkeypatch) as client:
        # Website form must provide at least one valid contact.
        missing_contact = client.post(
            "/api/v1/leads",
            json={
                "customer": {"name": "Morgan"},
                "source": "website_form",
                "consent": True,
            },
        )
        assert missing_contact.status_code == 422

        # Malformed email is rejected even if the lead otherwise has strong signals.
        invalid_email = client.post(
            "/api/v1/leads",
            json={
                "customer": {"name": "Casey", "email": "not-an-email"},
                "source": "website_form",
                "consent": True,
                "service_requirement": "CRM setup",
                "budget": "$5k",
                "timeline": "This quarter",
                "purchase_intent": "Ready",
            },
        )
        assert invalid_email.status_code == 422

        invalid_manual_phone = client.post(
            "/api/v1/leads",
            json={
                "customer": {"name": "Invalid Manual Phone", "phone": "1234567"},
                "source": "manual",
                "consent": True,
            },
        )
        assert invalid_manual_phone.status_code == 422

        # A valid phone is sufficient even when an optional email is malformed.
        valid_phone_with_bad_email = client.post(
            "/api/v1/leads",
            json={
                "customer": {
                    "name": "Phone Contact",
                    "email": "not-an-email",
                    "phone": "9876543210",
                },
                "source": "website_form",
                "consent": True,
            },
        )
        assert valid_phone_with_bad_email.status_code == 201

        # Chat and manual CRM must also reject submissions without contact.
        missing_chat_contact = client.post(
            "/api/v1/leads",
            json={
                "customer": {"name": "Chat Without Contact"},
                "source": "chat",
                "consent": True,
            },
        )
        assert missing_chat_contact.status_code == 422

        # Every source, including manual CRM, must provide one valid contact method.
        missing_manual_contact = client.post(
            "/api/v1/leads",
            json={
                "customer": {"name": "Casey"},
                "source": "manual",
                "consent": True,
                "service_requirement": "CRM setup",
            },
        )
        assert missing_manual_contact.status_code == 422

        response = client.post(
            "/api/v1/leads",
            json={
                "customer": {"name": "Casey", "email": "casey@example.com"},
                "source": "manual",
                "consent": True,
                "service_requirement": "CRM setup",
                "budget": "$5k",
                "timeline": "This quarter",
                "purchase_intent": "Ready",
            },
        )
        lead = created_lead(client, response)
        assert lead["score"] == 100
        assert lead["category"] == "Hot"
        contact = next(
            factor for factor in lead["score_factors"]
            if factor["factor"] == "valid_contact"
        )
        assert contact["points"] == 10
        assert len(response_data(client.get("/api/v1/notifications"))) == 1


def test_valid_phone_and_warm_nurture_classification(monkeypatch) -> None:
    with make_client(monkeypatch) as client:
        response = client.post(
            "/api/v1/leads",
            json={
                "customer": {"name": "Riley", "phone": "+91 98765-43210"},
                "source": "website_form",
                "consent": True,
                "service_requirement": "Consulting",
                "budget": "$3k",
                "timeline": "Next month",
            },
        )
        warm_lead = created_lead(client, response)
        assert warm_lead["score"] == 70
        assert warm_lead["category"] == "Warm"

        nurture_response = client.post(
            "/api/v1/leads",
            json={
                "customer": {"name": "Sam", "email": "sam@example.com"},
                "source": "manual",
                "consent": True,
                "service_requirement": "Consulting",
                "budget": "$3k",
            },
        )
        nurture_lead = created_lead(client, nurture_response)
        assert nurture_lead["score"] == 50
        assert nurture_lead["category"] == "Nurture"

        warm_response = client.post(
            "/api/v1/leads",
            json={
                "customer": {"name": "Jamie", "phone": "9876543210"},
                "source": "website_form",
                "consent": True,
                "service_requirement": "Consulting",
                "budget": "$3k",
            },
        )
        warm_lead = created_lead(client, warm_response)
        assert warm_lead["score"] == 50
        assert warm_lead["category"] == "Nurture"
        assert len(response_data(client.get("/api/v1/notifications"))) == 0



def test_admin_api_key_protects_crm_dashboard_routes(monkeypatch) -> None:
    with make_client(monkeypatch) as client:
        created = client.post(
            "/api/v1/leads",
            headers={"X-API-Key": ""},
            json={"customer": {"name": "CRM Lead", "email": "crm@example.com"}, "consent": True},
        )
        assert created.status_code == 201
        lead_id = response_data(created)["id"]

        protected = [
            ("patch", f"/api/v1/leads/{lead_id}/status", {"status": "in_progress"}),
            ("post", f"/api/v1/leads/{lead_id}/assign", {"assigned_to": "Priya"}),
            ("post", f"/api/v1/leads/{lead_id}/notes", {"content": "Called"}),
            ("get", "/api/v1/dashboard/summary", None),
            ("get", "/api/v1/dashboard/reports", None),
        ]
        for method, url, body in protected:
            for key in ("", "wrong"):
                kwargs = {"headers": {"X-API-Key": key}}
                if body is not None:
                    kwargs["json"] = body
                response = getattr(client, method)(url, **kwargs)
                assert response.status_code == 401, (method, url, key)

        # Nothing was changed by the rejected requests.
        lead = response_data(client.get(f"/api/v1/leads/{lead_id}"))
        assert lead["assigned_to"] is None

        # With the admin key, the same routes work.
        assert client.patch(
            f"/api/v1/leads/{lead_id}/status",
            json={"status": "in_progress", "changed_by": "Admin"},
        ).status_code == 200
        assert client.post(
            f"/api/v1/leads/{lead_id}/assign",
            json={"assigned_to": "Priya", "assigned_by": "Admin"},
        ).status_code == 200
        assert client.post(
            f"/api/v1/leads/{lead_id}/notes",
            json={"content": "Called", "author": "Admin"},
        ).status_code == 200
        assert client.get("/api/v1/dashboard/summary").status_code == 200
        assert client.get("/api/v1/dashboard/reports").status_code == 200


def test_list_leads_filters_by_pipeline_stage(monkeypatch) -> None:
    with make_client(monkeypatch) as client:
        ids = [
            response_data(
                client.post(
                    "/api/v1/leads",
                    json={"customer": {"name": f"Stage Lead {n}", "email": f"stage{n}@example.com"}, "consent": True},
                )
            )["id"]
            for n in range(3)
        ]
        db = connection.SessionLocal()
        try:
            lead_management.update_pipeline_stage(db, ids[1], "proposal")
        finally:
            db.close()

        response = client.get("/api/v1/leads", params={"pipeline_stage": "proposal"})
        assert response.status_code == 200
        assert [lead["id"] for lead in response_data(response)] == [ids[1]]
        assert response.json()["meta"]["total"] == 1

        invalid = client.get("/api/v1/leads", params={"pipeline_stage": "not-a-stage"})
        assert invalid.status_code == 422


def test_crm_actions_on_missing_lead_return_404(monkeypatch) -> None:
    with make_client(monkeypatch) as client:
        requests = [
            ("patch", "/api/v1/leads/99999/status", {"status": "in_progress", "changed_by": "Admin"}),
            ("post", "/api/v1/leads/99999/assign", {"assigned_to": "Priya", "assigned_by": "Admin"}),
            ("post", "/api/v1/leads/99999/notes", {"content": "Called", "author": "Admin"}),
        ]
        for method, url, body in requests:
            response = getattr(client, method)(url, json=body)
            assert response.status_code == 404, (method, url, response.text)
            assert response.json() == {
                "success": False,
                "message": "Lead not found",
                "data": None,
                "meta": None,
            }

        # Invalid input on a lead that exists is still a 400, not a 404.
        created = client.post(
            "/api/v1/leads", json={"customer": {"name": "Real Lead", "email": "real@example.com"}, "consent": True}
        )
        lead_id = response_data(created)["id"]
        invalid = client.patch(f"/api/v1/leads/{lead_id}/status", json={"status": "super_hot"})
        assert invalid.status_code == 400

def test_gemini_uses_message_evidence_when_dedicated_fields_are_empty(monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.8-flash")

    response_text = (
        '{"requirement_clarity":{"points":15,"reason":"Message states a clear chatbot need"},'
        '"budget_fit":{"points":0,"reason":"No budget mentioned"},'
        '"timeline_urgency":{"points":12,"reason":"Message states a near-term timeline"},'
        '"purchase_intent":{"points":18,"reason":"Message asks to proceed with implementation"}}'
    )

    class FakeModels:
        def generate_content(self, **_kwargs):
            return SimpleNamespace(text=response_text)

    class FakeClient:
        def __init__(self, **_kwargs):
            self.models = FakeModels()

        def close(self):
            pass

    fake_google = SimpleNamespace(genai=SimpleNamespace(Client=FakeClient))
    monkeypatch.setitem(sys.modules, "google", fake_google)

    lead = SimpleNamespace(
        service_requirement=None,
        budget=None,
        timeline=None,
        urgency=None,
        purchase_intent=None,
        message="Need a website chatbot implemented next month. Please send the next steps.",
    )
    factors = lead_scoring._gemini_factor_assessment(lead)

    assert factors is not None
    assert [factor.points for factor in factors] == [15, 0, 12, 18]
\n