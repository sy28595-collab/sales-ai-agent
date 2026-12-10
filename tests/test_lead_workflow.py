import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.database import connection
from backend.database.connection import Base
from backend.main import app
from backend.models.crm import LeadScoreFactor
from backend.models.customer import Customer
from backend.models.lead import Lead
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
    Base.metadata.drop_all(bind=engine)
    return TestClient(app)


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
        first = client.post("/leads", json=payload)
        duplicate = client.post("/leads", json={**payload, "source": "chat"})

        assert first.status_code == 201
        assert duplicate.status_code == 201
        first_lead = first.json()
        duplicate_lead = duplicate.json()
        assert duplicate_lead["customer"]["id"] == first_lead["customer"]["id"]
        assert duplicate_lead["is_duplicate"] is True
        assert duplicate_lead["duplicate_of_id"] == first_lead["id"]
        assert duplicate_lead["category"] == "Warm"
        assert duplicate_lead["status"] == "new"


def test_qualified_lead_is_scored_and_notified(monkeypatch) -> None:
    with make_client(monkeypatch) as client:
        response = client.post(
            "/leads",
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
        lead = response.json()
        assert lead["score"] == 100
        assert lead["category"] == "Hot"
        assert lead["status"] == "qualified"
        assert len(lead["score_factors"]) == 5
        assert lead["scoring_version"] == "2.0"

        notifications = client.get("/notifications?unread_only=true")
        assert notifications.status_code == 200
        assert len(notifications.json()) == 1
        notification_id = notifications.json()[0]["id"]

        marked_read = client.patch(f"/notifications/{notification_id}/read")
        assert marked_read.status_code == 200
        assert marked_read.json()["is_read"] is True
        assert client.get("/notifications?unread_only=true").json() == []


def test_scoring_scenarios_persist_factors_and_notify_only_hot(monkeypatch) -> None:
    scenarios = [
        ("empty", {}, 0, "Disqualified", [0, 0, 0, 0, 0]),
        (
            "requirement only",
            {"service_requirement": "CRM setup"},
            20,
            "Disqualified",
            [20, 0, 0, 0, 0],
        ),
        (
            "two signals",
            {"service_requirement": "CRM setup", "budget": "$5k"},
            40,
            "Nurture",
            [20, 0, 20, 0, 0],
        ),
        (
            "three signals",
            {
                "service_requirement": "CRM setup",
                "budget": "$5k",
                "timeline": "Next month",
            },
            60,
            "Warm",
            [20, 0, 20, 20, 0],
        ),
        (
            "four signals",
            {
                "service_requirement": "CRM setup",
                "budget": "$5k",
                "timeline": "Next month",
                "purchase_intent": "Ready",
            },
            80,
            "Hot",
            [20, 0, 20, 20, 20],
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
            [20, 20, 20, 20, 20],
        ),
    ]

    with make_client(monkeypatch) as client:
        hot_lead_ids = []
        for label, signals, expected_score, expected_category, expected_points in scenarios:
            payload = {
                "customer": {
                    "name": label,
                    "email": "complete@example.com" if label == "all factors" else None,
                },
                "source": "manual",
                "consent": True,
                **signals,
            }
            response = client.post("/leads", json=payload)

            assert response.status_code == 201
            lead = response.json()
            assert lead["score"] == expected_score
            assert lead["category"] == expected_category
            assert [factor["factor"] for factor in lead["score_factors"]] == [
                "requirement_clarity",
                "valid_contact",
                "budget_fit",
                "timeline",
                "purchase_intent",
            ]
            assert [factor["points"] for factor in lead["score_factors"]] == expected_points
            assert [factor["max_points"] for factor in lead["score_factors"]] == [20] * 5

            persisted = client.get(f"/leads/{lead['id']}")
            assert persisted.status_code == 200
            assert persisted.json()["score"] == expected_score
            assert persisted.json()["category"] == expected_category
            assert persisted.json()["score_factors"] == lead["score_factors"]

            if expected_category == "Hot":
                hot_lead_ids.append(lead["id"])

        notifications = client.get("/notifications")
        assert notifications.status_code == 200
        assert [notification["lead_id"] for notification in notifications.json()] == list(
            reversed(hot_lead_ids)
        )
        assert all(
            notification["type"] == "high_priority_lead"
            for notification in notifications.json()
        )


def test_consent_is_required_and_score_updates_after_lead_changes(monkeypatch) -> None:
    with make_client(monkeypatch) as client:
        response = client.post(
            "/leads",
            json={
                "customer": {"name": "Jordan Lee"},
                "source": "chat",
                "consent": False,
                "service_requirement": "Lead management",
                "budget": "$5k",
                "timeline": "Next month",
            },
        )
        lead = response.json()
        assert lead["score"] == 60
        assert lead["status"] == "new"
        assert client.get("/notifications").json() == []

        updated = client.patch(f"/leads/{lead['id']}", json={"consent": True})
        assert updated.status_code == 200
        assert updated.json()["status"] == "new"
        assert client.get("/notifications").json() == []

        updated = client.patch(
            f"/leads/{lead['id']}", json={"purchase_intent": "Interested"}
        )
        assert updated.status_code == 200
        assert updated.json()["score"] == 80
        assert updated.json()["status"] == "qualified"
        assert len(client.get("/notifications").json()) == 1

        updated_again = client.patch(f"/leads/{lead['id']}", json={"message": "Follow-up"})
        assert updated_again.status_code == 200
        assert len(client.get("/notifications").json()) == 1


def test_score_threshold_qualifies_on_update(monkeypatch) -> None:
    with make_client(monkeypatch) as client:
        response = client.post(
            "/leads",
            json={
                "customer": {"name": "Taylor Kim"},
                "source": "website_form",
                "consent": True,
                "service_requirement": "CRM integration",
                "budget": "$8k",
                "timeline": "This quarter",
            },
        )
        lead = response.json()
        assert lead["score"] == 60
        assert lead["category"] == "Warm"
        assert lead["status"] == "new"

        updated = client.patch(f"/leads/{lead['id']}", json={"purchase_intent": "High"})
        assert updated.status_code == 200
        assert updated.json()["score"] == 80
        assert updated.json()["category"] == "Hot"
        assert updated.json()["status"] == "qualified"
        assert len(client.get("/notifications").json()) == 1


def test_score_categories_and_contact_validation(monkeypatch) -> None:
    with make_client(monkeypatch) as client:
        response = client.post(
            "/leads",
            json={
                "customer": {"name": "Morgan"},
                "source": "website_form",
                "consent": True,
            },
        )
        lead = response.json()
        assert lead["score"] == 0
        assert lead["category"] == "Disqualified"
        assert lead["status"] == "disqualified"
        assert client.get("/notifications").json() == []

        response = client.post(
            "/leads",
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
        lead = response.json()
        assert lead["score"] == 80
        assert lead["category"] == "Hot"
        contact = next(factor for factor in lead["score_factors"] if factor["factor"] == "valid_contact")
        assert contact["points"] == 0
        assert contact["reason"] == "No valid email or phone provided"
        assert len(client.get("/notifications").json()) == 1


def test_valid_phone_and_warm_nurture_classification(monkeypatch) -> None:
    with make_client(monkeypatch) as client:
        response = client.post(
            "/leads",
            json={
                "customer": {"name": "Riley", "phone": "+1 (415) 555-0132"},
                "source": "website_form",
                "consent": True,
                "service_requirement": "Consulting",
                "budget": "$3k",
                "timeline": "Next month",
            },
        )
        warm_lead = response.json()
        assert warm_lead["score"] == 80
        assert warm_lead["category"] == "Hot"

        nurture_response = client.post(
            "/leads",
            json={
                "customer": {"name": "Sam"},
                "source": "website_form",
                "consent": True,
                "service_requirement": "Consulting",
                "budget": "$3k",
            },
        )
        nurture_lead = nurture_response.json()
        assert nurture_lead["score"] == 40
        assert nurture_lead["category"] == "Nurture"

        warm_response = client.post(
            "/leads",
            json={
                "customer": {"name": "Jamie", "phone": "4155550132"},
                "source": "website_form",
                "consent": True,
                "service_requirement": "Consulting",
                "budget": "$3k",
            },
        )
        warm_lead = warm_response.json()
        assert warm_lead["score"] == 60
        assert warm_lead["category"] == "Warm"
        assert len(client.get("/notifications").json()) == 1

