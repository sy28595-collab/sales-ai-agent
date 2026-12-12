"""
Reliability tests from the detailed code review (round 2).

Each test is named after the problem it guards against. All of them failed
(or hung / raised the wrong error) on the code before the fixes.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import select

from backend.models import Conversation, Customer, Lead, Note
from backend.services import lead_management as lm

ROOT = Path(__file__).resolve().parent.parent
FACTOR = [{"factor": "budget_fit", "points": 10, "max_points": 20}]


def _run(db_url: str, code: str, timeout: int = 120) -> str:
    env = {**os.environ, "DATABASE_URL": db_url}
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, timeout=timeout
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


# --- 1. Failed calls never leave half-saved data or a broken session --------------

def test_invalid_lead_saves_nothing_and_session_still_works(db):
    with pytest.raises(ValueError):
        lm.create_lead(db, {"email": "orphan@test.com", "missing_fields": 5})
    lead = lm.create_lead(db, {"email": "ok@test.com"})
    lm.add_note(db, lead.id, "next call works")
    emails = db.scalars(select(Customer.email)).all()
    assert emails == ["ok@test.com"]  # no orphan customer was saved by the next call


def test_failed_update_changes_nothing(db):
    lead = lm.create_lead(db, {"email": "u@test.com", "budget": "1 lakh"})
    with pytest.raises(ValueError):
        lm.update_lead_details(db, lead.id, {"budget": "999", "missing_fields": 7})
    lm.add_note(db, lead.id, "note")  # a later successful call must not save budget=999
    db.expire_all()
    assert lm.get_lead(db, lead.id).budget == "1 lakh"


def test_database_error_does_not_break_the_session(db):
    with pytest.raises(lm.LeadNotFoundError):
        lm.create_notification(db, "alert", lead_id=99999)
    # Same session keeps working
    assert lm.create_notification(db, "alert").id is not None


def test_get_db_rolls_back_on_error():
    from backend.database import connection

    gen = connection.get_db()
    db = next(gen)
    db.add(Customer(email="pending@test.com"))
    with pytest.raises(RuntimeError):
        gen.throw(RuntimeError("request failed"))
    assert len(db.new) == 0  # pending write discarded


# --- 2 & 3. Simultaneous requests (real SQLite file, many threads) -----------------

def test_simultaneous_requests_are_safe(tmp_path):
    out = _run(f"sqlite:///{tmp_path / 'stress.db'}", """
import threading
from backend.database import init_db, SessionLocal
from backend.models import Customer, Conversation
from backend.services import lead_management as lm
init_db()

def run(n, fn):
    barrier = threading.Barrier(n)
    errors = []
    def work(i):
        db = SessionLocal()
        try:
            barrier.wait()
            fn(db, i)
        except Exception as ex:
            errors.append(repr(ex))
        finally:
            db.close()
    threads = [threading.Thread(target=work, args=(i,)) for i in range(n)]
    [t.start() for t in threads]; [t.join(60) for t in threads]
    assert not any(t.is_alive() for t in threads), "threads hung"
    return errors

# Same email submitted 10 times at once (double-clicks, retries)
errors = run(10, lambda db, i: lm.create_lead(db, {"email": "SAME@x.com" if i % 2 else "same@x.com"}))
db = SessionLocal()
leads = lm.list_leads(db)[0]
print(len(errors), db.query(Customer).count(), sum(not l.is_duplicate for l in leads), len({l.duplicate_of_id for l in leads if l.is_duplicate}))

# First message of a new chat sent 8 times at once
errors = run(8, lambda db, i: lm.add_message(db, "new-chat", "user", f"m{i}"))
print(len(errors), db.query(Conversation).count(), len(lm.get_conversation_history(db, "new-chat")))

# Mixed load: 16 workers creating, scoring and chatting (used to hang with a full connection pool)
def mixed(db, i):
    for j in range(10):
        lead = lm.create_lead(db, {"email": f"w{i}_{j}@x.com"})
        lm.save_lead_score(db, lead.id, 50, "Warm", [{"factor": "f", "points": 1, "max_points": 2}], "v1")
        lm.add_message(db, f"s{i}", "user", "hello")
errors = run(16, mixed)
print(len(errors), lm.list_leads(db)[1])
""")
    same_email, chat, mixed = out.splitlines()
    assert same_email == "0 1 1 1"      # no errors, 1 customer, 1 original, all duplicates point to it
    assert chat == "0 1 8"              # no errors, 1 conversation, all 8 messages saved
    assert mixed == "0 170"             # no errors, 10 + 160 leads saved


# --- 4. Deleting leads -------------------------------------------------------------

def test_delete_original_lead_promotes_oldest_duplicate(db):
    a = lm.create_lead(db, {"email": "d@test.com"})
    b = lm.create_lead(db, {"email": "d@test.com"})
    c = lm.create_lead(db, {"email": "d@test.com"})
    lm.delete_lead(db, a.id)
    db.expire_all()
    b, c = lm.get_lead(db, b.id), lm.get_lead(db, c.id)
    assert lm.get_lead(db, a.id) is None
    assert (b.is_duplicate, b.duplicate_of_id) == (False, None)
    assert (c.is_duplicate, c.duplicate_of_id) == (True, b.id)


def test_delete_duplicate_relinks_to_original(db):
    a = lm.create_lead(db, {"email": "e@test.com"})
    b = lm.create_lead(db, {"email": "e@test.com"})
    child = lm.create_lead(db, {"email": "e@test.com"})
    child.duplicate_of_id = b.id  # a chain left over from older data
    db.commit()
    lm.delete_lead(db, b.id)
    db.expire_all()
    assert lm.get_lead(db, child.id).duplicate_of_id == a.id


def test_delete_lead_keeps_chat_and_removes_children(db):
    lead = lm.create_lead(db, {"email": "chat@test.com", "source": "chat"})
    lm.add_message(db, "keep-me", "user", "hello")
    lm.link_conversation_to_lead(db, "keep-me", lead.id)
    lm.add_note(db, lead.id, "note")
    lm.save_lead_score(db, lead.id, 50, "Warm", FACTOR, "v1")
    lm.create_notification(db, "alert", lead_id=lead.id)
    customer_id = lead.customer_id

    lm.delete_lead(db, lead.id)
    conversation = lm.get_conversation(db, "keep-me")
    assert conversation.lead_id is None and conversation.customer_id == customer_id
    assert len(lm.get_conversation_history(db, "keep-me")) == 1
    assert db.scalars(select(Note)).all() == [] and lm.list_notifications(db) == []
    with pytest.raises(lm.LeadNotFoundError):
        lm.delete_lead(db, lead.id)


def test_lead_ids_are_not_reused_after_delete(db):
    a = lm.create_lead(db, {"email": "id1@test.com"})
    lm.delete_lead(db, a.id)
    b = lm.create_lead(db, {"email": "id2@test.com"})
    assert b.id != a.id


# --- 5. Duplicate chains ------------------------------------------------------------

def test_all_duplicates_point_to_the_original(db):
    leads = [lm.create_lead(db, {"email": "chain@test.com"}) for _ in range(4)]
    assert [l.duplicate_of_id for l in leads] == [None, leads[0].id, leads[0].id, leads[0].id]


# --- 6 & 7 & 8. Contact details -------------------------------------------------------

def test_cannot_give_one_email_or_phone_to_two_customers(db):
    lm.create_lead(db, {"email": "p@test.com", "phone": "9000000001"})
    q = lm.create_lead(db, {"email": "q@test.com"})
    with pytest.raises(ValueError, match="email"):
        lm.update_lead_details(db, q.id, {"email": "P@test.com"})
    with pytest.raises(ValueError, match="phone"):
        lm.update_lead_details(db, q.id, {"phone": "+91 90000 00001"})
    db.expire_all()
    assert lm.get_lead(db, q.id).customer.email == "q@test.com"


def test_new_email_with_known_phone_is_recorded(db):
    first = lm.create_lead(db, {"email": "old@test.com", "phone": "9000000002"})
    second = lm.create_lead(db, {"email": "new@test.com", "phone": "9000000002"})
    assert second.customer_id == first.customer_id
    alt = [h for h in lm.get_lead_history(db, second.id) if h.action == "alternate_contact"]
    assert [(h.field, h.new_value) for h in alt] == [("customer.email", "new@test.com")]


def test_duplicate_found_when_email_and_phone_match_different_customers(db):
    a = lm.create_lead(db, {"email": "aa@test.com"})
    lm.update_lead_status(db, a.id, "closed")
    b = lm.create_lead(db, {"email": "bb@test.com", "phone": "9111111111"})
    new = lm.create_lead(db, {"email": "aa@test.com", "phone": "9111111111"})
    assert new.is_duplicate and new.duplicate_of_id == b.id


# --- 9. Paging limits -----------------------------------------------------------------

@pytest.mark.parametrize("kwargs", [{"limit": -1}, {"limit": 0}, {"offset": -5}, {"page": 0}, {"limit": "ten"}])
def test_invalid_paging_is_rejected(db, kwargs):
    with pytest.raises(ValueError):
        lm.list_leads(db, **kwargs)


def test_page_parameter_and_page_size_cap(db):
    ids = [lm.create_lead(db, {"email": f"p{i}@test.com"}).id for i in range(5)]
    page2, total = lm.list_leads(db, limit=2, page=2, sort_by="created_at", descending=False)
    assert total == 5 and [l.id for l in page2] == ids[2:4]
    lm.list_leads(db, limit=10_000)  # capped at MAX_PAGE_SIZE, no error


@pytest.mark.parametrize("limit", [0, -1])
def test_invalid_notification_and_over_time_limits(db, limit):
    with pytest.raises(ValueError):
        lm.list_notifications(db, limit=limit)

    with pytest.raises(ValueError):
        lm.leads_over_time(db, days=limit)


def test_negative_conversation_history_limit_rejected(db):
    with pytest.raises(ValueError):
        lm.get_conversation_history(db, "s", limit=-1)


# --- 10. Database folder ----------------------------------------------------------------

def test_database_in_missing_folder_is_created(tmp_path):
    db_file = tmp_path / "new" / "nested" / "app.db"
    _run(f"sqlite:///{db_file}", "from backend.database import init_db; init_db()")
    assert db_file.exists()


# --- 13. Number checks --------------------------------------------------------------------

@pytest.mark.parametrize("score", [True, 99.9, None, "abc", 101, -1])
def test_invalid_total_score_rejected(db, score):
    lead = lm.create_lead(db, {"email": "n@test.com"})
    with pytest.raises(ValueError):
        lm.save_lead_score(db, lead.id, score, "Warm", FACTOR, "v1")
    assert lm.get_lead(db, lead.id).score is None


def test_score_accepts_whole_numbers_in_any_form(db):
    lead = lm.create_lead(db, {"email": "w@test.com"})
    assert lm.save_lead_score(db, lead.id, "77", "Warm", FACTOR, "v1").score == 77
    assert lm.save_lead_score(db, lead.id, 80.0, "Hot", FACTOR, "v1").score == 80


@pytest.mark.parametrize(
    "factors",
    [None, "budget", [None], [{"factor": "f", "points": 1, "max_points": 10**20}],
     [{"factor": "  ", "points": 1, "max_points": 2}], [{"factor": "f", "points": True, "max_points": 2}]],
)
def test_invalid_factors_rejected(db, factors):
    lead = lm.create_lead(db, {"email": "f@test.com"})
    with pytest.raises(ValueError):
        lm.save_lead_score(db, lead.id, 50, "Warm", factors, "v1")


# --- 14. Text cleaning and length limits ----------------------------------------------------

def test_blank_text_is_stored_as_empty(db):
    lead = lm.create_lead(db, {"email": "b@test.com", "service_requirement": "   ", "budget": "\t"})
    assert lead.service_requirement is None and lead.budget is None


def test_blank_update_does_not_wipe_saved_values(db):
    lead = lm.create_lead(db, {"email": "k@test.com", "name": "Real Name", "company": "Real Co", "budget": "1 lakh"})
    lm.update_lead_details(db, lead.id, {"name": "   ", "company": "", "budget": "  "})
    assert (lead.customer.name, lead.customer.company, lead.budget) == ("Real Name", "Real Co", "1 lakh")


def test_text_is_trimmed(db):
    lead = lm.create_lead(db, {"email": "t@test.com", "name": "  Asha  ", "budget": " 2 lakh "})
    assert (lead.customer.name, lead.budget) == ("Asha", "2 lakh")


@pytest.mark.parametrize("field,length", [("budget", 101), ("name", 151), ("service_requirement", 5001)])
def test_too_long_text_rejected(db, field, length):
    with pytest.raises(ValueError, match="too long"):
        lm.create_lead(db, {"email": "long@test.com", field: "x" * length})
    assert lm.list_leads(db)[1] == 0


def test_numbers_accepted_as_text(db):
    lead = lm.create_lead(db, {"email": "num@test.com", "budget": 200000, "phone": 9876543210})
    assert lead.budget == "200000" and lead.customer.phone == "9876543210"


def test_wrong_types_rejected(db):
    with pytest.raises(ValueError):
        lm.create_lead(db, {"email": "x@test.com", "name": ["not", "text"]})
    with pytest.raises(ValueError):
        lm.create_lead(db, "not a dict")
    with pytest.raises(ValueError):
        lm.add_note(db, lm.create_lead(db, {"email": "y@test.com"}).id, {"text": "x"})


# --- 15. Consent words and overrides ----------------------------------------------------------

@pytest.mark.parametrize("value,expected", [
    ("yes", True), ("Y", True), ("1", True), ("on", True), (1, True),
    ("n", False), ("None", False), ("null", False), ("", False), (0, False), (None, False),
])
def test_consent_words(db, value, expected):
    assert lm.create_lead(db, {"email": "c@test.com", "consent": value}).consent is expected


def test_unknown_consent_word_rejected(db):
    with pytest.raises(ValueError):
        lm.create_lead(db, {"email": "c@test.com", "consent": "maybe"})


def test_score_override_needs_matching_category(db):
    lead = lm.create_lead(db, {"email": "ov@test.com"})
    lm.save_lead_score(db, lead.id, 90, "Hot", FACTOR, "v1")
    with pytest.raises(ValueError, match="category"):
        lm.override_lead_score(db, lead.id, reason="Low budget", changed_by="admin", score=5)
    assert (lead.score, lead.category) == (90, "Hot")
    lm.override_lead_score(db, lead.id, reason="Low budget", changed_by="admin", score=5, category="Disqualified")
    assert (lead.score, lead.category) == (5, "Disqualified")


# --- Remaining branches ----------------------------------------------------------------------

def test_new_phone_with_known_email_is_recorded(db):
    lm.create_lead(db, {"email": "ph@test.com", "phone": "9000000003"})
    second = lm.create_lead(db, {"email": "PH@test.com", "phone": "+91 9000000004"})
    alt = [(h.field, h.new_value) for h in lm.get_lead_history(db, second.id) if h.action == "alternate_contact"]
    assert alt == [("customer.phone", "+919000000004")]


def test_short_phone_does_not_match_longer_number(db):
    lm.create_lead(db, {"phone": "+1 1234567890"})
    other = lm.create_lead(db, {"phone": "34567890"})
    assert other.is_duplicate is False


def test_other_invalid_inputs(db):
    with pytest.raises(ValueError):
        lm.create_lead(db, {"email": "c@test.com", "consent": [True]})
    lead = lm.create_lead(db, {"email": "d@test.com"})
    with pytest.raises(ValueError):
        lm.update_lead_details(db, lead.id, ["budget"])
    with pytest.raises(ValueError):
        lm.create_notification(db, "   ")
    assert lm.lead_to_dict(lead)["customer"]["email"] == "d@test.com"


def test_chat_session_created_by_another_request_at_the_same_moment(db, monkeypatch):
    """If two requests create the same chat session together, the second uses the first one's."""
    db.add(Conversation(session_id="raced"))
    db.commit()
    real = lm.get_conversation
    calls = {"n": 0}

    def first_call_misses(session, session_id):
        calls["n"] += 1
        return None if calls["n"] == 1 else real(session, session_id)

    monkeypatch.setattr(lm, "get_conversation", first_call_misses)
    conversation = lm.get_or_create_conversation(db, "raced")
    assert conversation.session_id == "raced"
    assert len(db.scalars(select(Conversation)).all()) == 1