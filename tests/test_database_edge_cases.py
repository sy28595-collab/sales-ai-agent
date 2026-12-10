"""
Edge-case tests for the database module: invalid input, boundary values,
unusual text, and the validation branches not reached by the other test files.
"""

import pytest

from backend.services import lead_management as lm

FACTOR = [{"factor": "timeline", "points": 10, "max_points": 20}]


# --- Invalid input on every write function ---------------------------------------

@pytest.mark.parametrize(
    "kwargs",
    [
        {"reason": "ok", "changed_by": "", "score": 50},          # no admin name
        {"reason": "ok", "changed_by": "admin"},                    # nothing to override
        {"reason": "ok", "changed_by": "admin", "score": 101},      # score too high
        {"reason": "ok", "changed_by": "admin", "score": -1},       # score too low
        {"reason": "ok", "changed_by": "admin", "category": "Cold"},
    ],
)
def test_override_rejects_invalid_input(db, kwargs):
    lead = lm.create_lead(db, {"email": "o@test.com"})
    with pytest.raises(ValueError):
        lm.override_lead_score(db, lead.id, **kwargs)
    assert lead.score_overridden is False


def test_override_category_only(db):
    lead = lm.create_lead(db, {"email": "o2@test.com"})
    lm.override_lead_score(db, lead.id, reason="Known client", changed_by="admin", category="Warm")
    assert (lead.score, lead.category, lead.score_overridden) == (None, "Warm", True)


def test_score_boundaries_and_missing_ruleset(db):
    lead = lm.create_lead(db, {"email": "s@test.com"})
    lm.save_lead_score(db, lead.id, 0, "Disqualified", [], "v1")
    assert lead.score == 0
    lm.save_lead_score(db, lead.id, 100, "Hot", [], "v1")
    assert lead.score == 100
    with pytest.raises(ValueError):
        lm.save_lead_score(db, lead.id, 50, "Warm", FACTOR, "")


@pytest.mark.parametrize("name", ["", "   ", None])
def test_assign_requires_a_name(db, name):
    lead = lm.create_lead(db, {"email": "a@test.com"})
    with pytest.raises(ValueError):
        lm.assign_lead(db, lead.id, name)
    assert lm.get_assignments(db, lead.id) == []


@pytest.mark.parametrize("session_id", ["", None])
def test_conversation_requires_session_id(db, session_id):
    with pytest.raises(ValueError):
        lm.get_or_create_conversation(db, session_id)


def test_invalid_conversation_status(db):
    with pytest.raises(ValueError):
        lm.set_conversation_status(db, "s1", "sleeping")


def test_link_conversation_to_missing_lead(db):
    with pytest.raises(lm.LeadNotFoundError):
        lm.link_conversation_to_lead(db, "s1", 404)


def test_same_status_twice_is_not_logged_twice(db):
    lead = lm.create_lead(db, {"email": "st@test.com"})
    lm.update_lead_status(db, lead.id, "qualified")
    lm.update_lead_status(db, lead.id, "qualified")
    lm.update_pipeline_stage(db, lead.id, "contacted")
    lm.update_pipeline_stage(db, lead.id, "contacted")
    actions = [h.action for h in lm.get_lead_history(db, lead.id)]
    assert actions.count("status_changed") == 1 and actions.count("stage_changed") == 1


def test_mark_missing_notification_returns_none(db):
    assert lm.mark_notification_read(db, 999) is None


# --- Updating contact details ----------------------------------------------------

def test_update_contact_details_are_normalised(db):
    lead = lm.create_lead(db, {"email": "old@test.com", "source": "chat"})
    lm.update_lead_details(db, lead.id, {"email": " NEW@Test.com ", "phone": "+91 99999-88888", "consent": "yes"})
    assert lead.customer.email == "new@test.com"
    assert lead.customer.phone == "+919999988888"
    assert lead.consent is True


def test_update_with_nothing_new_logs_nothing(db):
    lead = lm.create_lead(db, {"email": "same@test.com", "budget": "1 lakh"})
    lm.update_lead_details(db, lead.id, {"budget": "1 lakh", "email": "SAME@test.com", "timeline": None})
    assert [h.action for h in lm.get_lead_history(db, lead.id)] == ["created"]


# --- Filters not covered elsewhere ------------------------------------------------

def test_filters_status_stage_and_hide_duplicates(db):
    first = lm.create_lead(db, {"email": "f@test.com"})
    dup = lm.create_lead(db, {"email": "f@test.com"})
    other = lm.create_lead(db, {"email": "g@test.com"})
    lm.update_lead_status(db, other.id, "qualified")
    lm.update_pipeline_stage(db, other.id, "proposal")

    assert [l.id for l in lm.list_leads(db, status="qualified")[0]] == [other.id]
    assert [l.id for l in lm.list_leads(db, pipeline_stage="proposal")[0]] == [other.id]
    ids = {l.id for l in lm.list_leads(db, include_duplicates=False)[0]}
    assert ids == {first.id, other.id} and dup.id not in ids
    assert lm.count_leads_by(db, "category", include_duplicates=False) == {"Unscored": 2}


def test_empty_database_reports(db):
    assert lm.list_leads(db) == ([], 0)
    summary = lm.get_dashboard_summary(db)
    assert summary["total_leads"] == 0 and summary["average_score"] is None
    assert lm.leads_over_time(db) == []
    assert lm.count_leads_by(db, "assigned_to") == {}


def test_unassigned_label_in_reports(db):
    a = lm.create_lead(db, {"email": "u1@test.com"})
    lm.create_lead(db, {"email": "u2@test.com"})
    lm.assign_lead(db, a.id, "Rahul")
    assert lm.count_leads_by(db, "assigned_to") == {"Rahul": 1, "Unassigned": 1}


# --- Unusual text -----------------------------------------------------------------

def test_unicode_and_emoji_are_stored_correctly(db):
    lead = lm.create_lead(db, {"name": "राहुल शर्मा", "company": "Café Ünïcode 🚀", "email": "u@test.com",
                               "service_requirement": "वेबसाइट चाहिए"})
    db.expire_all()
    lead = lm.get_lead(db, lead.id)
    assert lead.customer.name == "राहुल शर्मा"
    assert lead.customer.company == "Café Ünïcode 🚀"
    assert [l.id for l in lm.list_leads(db, search="वेबसाइट")[0]] == [lead.id]


def test_sql_injection_text_is_treated_as_plain_text(db):
    evil = "x'); DROP TABLE leads; --"
    lead = lm.create_lead(db, {"name": evil, "email": "evil@test.com"})
    assert lm.list_leads(db, search=evil)[1] == 1
    assert lm.list_leads(db, search="' OR '1'='1")[1] == 0
    assert lm.get_lead(db, lead.id).customer.name == evil  # table still there, value stored as-is


def test_contact_values_without_digits_or_text(db):
    assert lm.normalize_phone("   ") is None
    assert lm.normalize_phone(None) is None
    lead = lm.create_lead(db, {"name": "No Contact", "phone": "n/a", "email": "  "})
    assert lead.customer.phone is None and lead.customer.email is None
