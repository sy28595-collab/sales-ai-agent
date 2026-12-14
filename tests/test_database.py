"""Tests for Yeshna's database module (tables, relationships, lead management)."""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import inspect

from backend.models import Lead
from backend.services import lead_management as lm

FORM_LEAD = {
    "name": "Test Customer",
    "email": "Test.Customer@Example.com",
    "phone": "+91 98765-43210",
    "company": "Demo Pvt Ltd",
    "business_type": "Retail",
    "source": "website_form",
    "consent": True,
    "service_requirement": "Need an e-commerce website",
    "budget": "2-3 lakh",
    "timeline": "1 month",
}

FACTORS = [
    {"factor": "requirement_clarity", "points": 20, "max_points": 25, "reason": "Clear requirement"},
    {"factor": "contact_validity", "points": 20, "max_points": 20, "reason": "Email and phone valid"},
    {"factor": "budget_fit", "points": 15, "max_points": 20, "reason": "Budget in range"},
    {"factor": "timeline", "points": 15, "max_points": 15, "reason": "Within 1 month"},
    {"factor": "purchase_intent", "points": 15, "max_points": 20, "reason": "Asked for a quote"},
]


# --- schema -----------------------------------------------------------------

def test_all_tables_created(db):
    tables = set(inspect(db.get_bind()).get_table_names())
    assert {
        "customers", "leads", "conversations", "messages", "lead_score_factors",
        "assignments", "notes", "lead_history", "notifications",
    } <= tables


def test_app_startup_creates_file_database(tmp_path):
    """Starting the FastAPI app creates the tables in the DATABASE_URL file (run twice = safe)."""
    import os
    import subprocess
    import sys
    from pathlib import Path

    db_file = tmp_path / "test.db"
    script = (
        "from fastapi.testclient import TestClient\n"
        "from backend.main import app\n"
        "for _ in range(2):\n"
        "    with TestClient(app) as c:\n"
        "        assert c.get('/').status_code == 200\n"
        "from sqlalchemy import inspect\n"
        "from backend.database import engine\n"
        "print(sorted(inspect(engine).get_table_names()))\n"
    )
    root = Path(__file__).resolve().parent.parent
    env = {
    **os.environ,
    "DATABASE_URL": f"sqlite:///{db_file.as_posix()}"
}
    result = subprocess.run(
        [sys.executable, "-c", script], cwd=root, env=env, capture_output=True, text=True, timeout=60
    )
    assert result.returncode == 0, result.stderr
    assert "leads" in result.stdout and "messages" in result.stdout
    assert db_file.exists(), result.stdout


# --- normalisation ----------------------------------------------------------

def test_normalize_email_and_phone():
    assert lm.normalize_email("  A@B.COM ") == "a@b.com"
    assert lm.normalize_email("") is None
    assert lm.normalize_phone("+91 98765-43210") == "+919876543210"
    assert lm.normalize_phone("(987) 654 3210") == "9876543210"
    assert lm.normalize_phone("abc") is None


# --- creating leads & duplicates -------------------------------------------

def test_create_lead_creates_customer_and_history(db):
    lead = lm.create_lead(db, FORM_LEAD)
    assert lead.id is not None
    assert lead.customer.email == "test.customer@example.com"
    assert lead.customer.phone == "+919876543210"
    assert lead.status == "new" and lead.pipeline_stage == "new"
    assert lead.is_duplicate is False
    assert [h.action for h in lm.get_lead_history(db, lead.id)] == ["created"]


def test_create_lead_rejects_unknown_source(db):
    with pytest.raises(ValueError):
        lm.create_lead(db, {**FORM_LEAD, "source": "fax"})


def test_duplicate_by_email(db):
    first = lm.create_lead(db, FORM_LEAD)
    second = lm.create_lead(db, {"email": "TEST.customer@example.com", "source": "chat"})
    assert second.customer_id == first.customer_id
    assert second.is_duplicate is True
    assert second.duplicate_of_id == first.id


def test_duplicate_by_phone_last_10_digits(db):
    first = lm.create_lead(db, FORM_LEAD)
    second = lm.create_lead(db, {"phone": "9876543210", "name": "Other Name"})
    assert second.customer_id == first.customer_id
    assert second.is_duplicate is True
    # Existing name is kept, not overwritten
    assert second.customer.name == "Test Customer"


def test_different_service_requirement_is_not_a_duplicate(db):
    first = lm.create_lead(db, {"email": "services@test.com", "service_requirement": "Website"})
    second = lm.create_lead(db, {"email": "services@test.com", "service_requirement": "Mobile app"})
    assert second.is_duplicate is False
    same_service = lm.create_lead(db, {"email": "services@test.com", "service_requirement": "Website"})
    assert same_service.is_duplicate is True
    assert same_service.duplicate_of_id == first.id


def test_existing_customer_missing_fields_are_filled(db):
    first = lm.create_lead(db, {"email": "x@y.com"})
    lm.create_lead(db, {"email": "x@y.com", "company": "New Co"})
    db.refresh(first.customer)
    assert first.customer.company == "New Co"


def test_not_duplicate_when_previous_lead_closed(db):
    first = lm.create_lead(db, FORM_LEAD)
    lm.update_lead_status(db, first.id, "closed")
    second = lm.create_lead(db, FORM_LEAD)
    assert second.is_duplicate is False
    assert second.customer_id == first.customer_id


def test_not_duplicate_after_window(db):
    first = lm.create_lead(db, FORM_LEAD)
    first.created_at = datetime.now(timezone.utc) - timedelta(days=lm.DUPLICATE_WINDOW_DAYS + 1)
    db.commit()
    second = lm.create_lead(db, FORM_LEAD)
    assert second.is_duplicate is False


def test_different_customers_not_duplicates(db):
    lm.create_lead(db, FORM_LEAD)
    other = lm.create_lead(db, {"email": "someone@else.com", "phone": "9123456780"})
    assert other.is_duplicate is False
    assert lm.find_duplicate_lead(db, email="nobody@nowhere.com") is None


# --- updates, CRM actions -------------------------------------------------

def test_update_lead_details_logs_changes(db):
    lead = lm.create_lead(db, {"email": "a@b.com", "source": "chat"})
    lm.update_lead_details(
        db, lead.id, {"budget": "5 lakh", "name": "New Name", "missing_fields": ["timeline"]}, "ai_assistant"
    )
    assert lead.budget == "5 lakh"
    assert lead.customer.name == "New Name"
    assert lead.missing_fields == ["timeline"]
    fields = {h.field for h in lm.get_lead_history(db, lead.id) if h.action == "updated"}
    assert fields == {"budget", "customer.name", "missing_fields"}


def test_status_stage_assign_and_notes(db):
    lead = lm.create_lead(db, FORM_LEAD)
    lm.update_lead_status(db, lead.id, "in_progress", "admin")
    lm.update_pipeline_stage(db, lead.id, "contacted", "admin")
    lm.assign_lead(db, lead.id, "Rahul", "admin")
    lm.assign_lead(db, lead.id, "Priya", "admin", reason="Rahul on leave")
    lm.add_note(db, lead.id, "Called the customer", "Priya")

    assert lead.status == "in_progress"
    assert lead.pipeline_stage == "contacted"
    assert lead.assigned_to == "Priya"
    assert [a.assigned_to for a in lm.get_assignments(db, lead.id)] == ["Rahul", "Priya"]
    assert lm.get_notes(db, lead.id)[0].content == "Called the customer"
    actions = [h.action for h in lm.get_lead_history(db, lead.id)]
    assert actions == ["created", "status_changed", "stage_changed", "assigned", "reassigned", "note_added"]


def test_invalid_values_rejected(db):
    lead = lm.create_lead(db, FORM_LEAD)
    with pytest.raises(ValueError):
        lm.update_lead_status(db, lead.id, "maybe")
    with pytest.raises(ValueError):
        lm.update_pipeline_stage(db, lead.id, "dreaming")
    with pytest.raises(ValueError):
        lm.add_note(db, lead.id, "   ")
    with pytest.raises(lm.LeadNotFoundError):
        lm.update_lead_status(db, 9999, "closed")


# --- scoring storage --------------------------------------------------------

def test_save_lead_score_and_rescore_replaces_factors(db):
    lead = lm.create_lead(db, FORM_LEAD)
    lm.save_lead_score(db, lead.id, 85, "Hot", FACTORS, "v1.0")
    assert (lead.score, lead.category, lead.scoring_version) == (85, "Hot", "v1.0")
    assert len(lm.get_score_factors(db, lead.id)) == 5

    lm.save_lead_score(db, lead.id, 60, "Warm", FACTORS[:2], "v1.1")
    assert (lead.score, lead.category) == (60, "Warm")
    assert len(lm.get_score_factors(db, lead.id)) == 2


def test_save_lead_score_validation(db):
    lead = lm.create_lead(db, FORM_LEAD)
    with pytest.raises(ValueError):
        lm.save_lead_score(db, lead.id, 150, "Hot", FACTORS, "v1.0")
    with pytest.raises(ValueError):
        lm.save_lead_score(db, lead.id, 50, "Lukewarm", FACTORS, "v1.0")


def test_override_requires_reason_and_survives_rescore(db):
    lead = lm.create_lead(db, FORM_LEAD)
    lm.save_lead_score(db, lead.id, 40, "Nurture", FACTORS, "v1.0")
    with pytest.raises(ValueError):
        lm.override_lead_score(db, lead.id, reason="", changed_by="admin", category="Hot")

    lm.override_lead_score(db, lead.id, reason="CEO called directly", changed_by="admin", score=90, category="Hot")
    assert (lead.score, lead.category, lead.score_overridden) == (90, "Hot", True)

    lm.save_lead_score(db, lead.id, 45, "Nurture", FACTORS, "v1.1")
    assert (lead.score, lead.category) == (90, "Hot")  # manual override kept
    assert lm.get_lead_history(db, lead.id)[-1].action == "rescored_while_overridden"


# --- conversations -----------------------------------------------------------

def test_conversation_history_and_linking(db):
    lm.add_message(db, "sess-1", "user", "Hi, I need a website")
    lm.add_message(db, "sess-1", "assistant", "Sure! What is your budget?")
    lm.add_message(db, "sess-1", "user", "Around 2 lakh")

    history = lm.get_conversation_history(db, "sess-1")
    assert [m["role"] for m in history] == ["user", "assistant", "user"]
    assert [m["content"] for m in lm.get_conversation_history(db, "sess-1", limit=2)] == [
        "Sure! What is your budget?", "Around 2 lakh",
    ]
    assert lm.get_conversation_history(db, "sess-1", limit=0) == []
    with pytest.raises(ValueError, match="limit"):
        lm.get_conversation_history(db, "sess-1", limit=-1)
    assert lm.get_conversation_history(db, "unknown") == []

    lead = lm.create_lead(db, {**FORM_LEAD, "source": "chat"})
    conversation = lm.link_conversation_to_lead(db, "sess-1", lead.id)
    assert conversation.lead_id == lead.id and conversation.customer_id == lead.customer_id

    lm.set_conversation_status(db, "sess-1", "human_requested")
    details = lm.get_lead_details(db, lead.id)
    assert details["conversations"][0]["status"] == "human_requested"
    assert len(details["conversations"][0]["messages"]) == 3

    with pytest.raises(ValueError):
        lm.add_message(db, "sess-1", "robot", "beep")


# --- notifications -----------------------------------------------------------

def test_notifications(db):
    lead = lm.create_lead(db, FORM_LEAD)
    n = lm.create_notification(db, "New Hot lead", "Score 85", lead.id, "high_priority_lead")
    lm.create_notification(db, "Info")
    assert lm.count_unread_notifications(db) == 2
    lm.mark_notification_read(db, n.id)
    assert [x.title for x in lm.list_notifications(db, unread_only=True)] == ["Info"]
    with pytest.raises(ValueError, match="limit"):
        lm.list_notifications(db, limit=0)
    with pytest.raises(ValueError):
        lm.create_notification(db, "x", type="spam")


# --- listing & reports -------------------------------------------------------

def _seed(db):
    a = lm.create_lead(db, {**FORM_LEAD})
    b = lm.create_lead(db, {"name": "Second Person", "email": "b@demo.com", "source": "chat",
                            "service_requirement": "Mobile app"})
    c = lm.create_lead(db, {"name": "Third", "email": "c@demo.com", "source": "manual"})
    lm.save_lead_score(db, a.id, 85, "Hot", FACTORS, "v1.0")
    lm.save_lead_score(db, b.id, 55, "Warm", FACTORS, "v1.0")
    lm.assign_lead(db, a.id, "Rahul")
    return a, b, c


def test_list_leads_filters_search_and_pagination(db):
    a, b, c = _seed(db)
    leads, total = lm.list_leads(db)
    assert total == 3 and len(leads) == 3

    assert [l.id for l in lm.list_leads(db, category="Hot")[0]] == [a.id]
    assert [l.id for l in lm.list_leads(db, source="chat")[0]] == [b.id]
    assert [l.id for l in lm.list_leads(db, assigned_to="Rahul")[0]] == [a.id]
    assert [l.id for l in lm.list_leads(db, search="mobile")[0]] == [b.id]
    assert [l.id for l in lm.list_leads(db, search="demo pvt")[0]] == [a.id]

    page, total = lm.list_leads(db, limit=2, offset=0)
    assert total == 3 and len(page) == 2
    by_score, _ = lm.list_leads(db, sort_by="score", descending=True)
    assert by_score[0].id == a.id


def test_reports(db):
    _seed(db)
    assert lm.count_leads_by(db, "category") == {"Hot": 1, "Warm": 1, "Unscored": 1}
    assert lm.count_leads_by(db, "source") == {"website_form": 1, "chat": 1, "manual": 1}
    with pytest.raises(ValueError):
        lm.count_leads_by(db, "password")

    summary = lm.get_dashboard_summary(db)
    assert summary["total_leads"] == 3
    assert summary["new_today"] == 3
    assert summary["hot_leads"] == 1
    assert summary["unassigned_leads"] == 2
    assert summary["average_score"] == 70.0

    over_time = lm.leads_over_time(db, days=7)
    assert sum(row["count"] for row in over_time) == 3


def test_serialisers_are_json_ready(db):
    import json

    a, _, _ = _seed(db)
    lm.add_note(db, a.id, "note")
    details = lm.get_lead_details(db, a.id)
    json.dumps(details)  # must not raise
    json.dumps([lm.lead_to_dict(l) for l in lm.list_leads(db)[0]])
    assert details["customer"]["email"] == "test.customer@example.com"
    assert len(details["score_factors"]) == 5


def test_deleting_lead_cascades(db):
    a, _, _ = _seed(db)
    lm.add_note(db, a.id, "note")
    db.delete(db.get(Lead, a.id))
    db.commit()
    assert lm.get_notes(db, a.id) == []
    assert lm.get_score_factors(db, a.id) == []
