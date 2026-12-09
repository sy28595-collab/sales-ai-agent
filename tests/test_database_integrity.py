"""
Extra database tests for the final testing round:
CRUD, relationships / foreign keys, persistence across restarts,
and regression tests for bugs found during testing.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy.exc import IntegrityError

from backend.models import Conversation, Customer, Lead, Message
from backend.services import lead_management as lm

ROOT = Path(__file__).resolve().parent.parent


# --- CRUD ---------------------------------------------------------------------

def test_crud_create_read_update_delete(db):
    # Create
    lead = lm.create_lead(db, {"name": "Crud User", "email": "crud@test.com", "budget": "1 lakh"})
    lead_id, customer_id = lead.id, lead.customer_id

    # Read
    found = lm.get_lead(db, lead_id)
    assert found is not None and found.budget == "1 lakh"
    assert lm.get_lead_details(db, lead_id)["customer"]["name"] == "Crud User"

    # Update
    lm.update_lead_details(db, lead_id, {"budget": "2 lakh"}, "tester")
    db.expire_all()
    assert lm.get_lead(db, lead_id).budget == "2 lakh"

    # Delete
    db.delete(lm.get_lead(db, lead_id))
    db.commit()
    assert lm.get_lead(db, lead_id) is None
    assert db.get(Customer, customer_id) is not None  # customer record is kept


def test_unknown_lead_raises_clear_error(db):
    with pytest.raises(lm.LeadNotFoundError):
        lm.get_lead_details(db, 12345)
    with pytest.raises(lm.LeadNotFoundError):
        lm.add_note(db, 12345, "hello")
    with pytest.raises(lm.LeadNotFoundError):
        lm.save_lead_score(db, 12345, 50, "Warm", [], "v1")


# --- Relationships & foreign keys ------------------------------------------------

def test_relationships_link_correctly(db):
    lead = lm.create_lead(db, {"email": "rel@test.com", "source": "chat"})
    lm.add_message(db, "rel-session", "user", "Hello")
    lm.link_conversation_to_lead(db, "rel-session", lead.id)
    lm.add_note(db, lead.id, "note", "admin")
    lm.assign_lead(db, lead.id, "Rahul")
    lm.save_lead_score(db, lead.id, 70, "Warm",
                       [{"factor": "budget_fit", "points": 10, "max_points": 20}], "v1")
    lm.create_notification(db, "Lead alert", lead_id=lead.id)
    db.expire_all()

    lead = lm.get_lead(db, lead.id)
    customer = lead.customer
    assert lead in customer.leads
    assert lead.conversations[0].session_id == "rel-session"
    assert lead.conversations[0].customer_id == customer.id
    assert lead.conversations[0].messages[0].content == "Hello"
    assert len(lead.notes) == 1 and len(lead.assignments) == 1
    assert len(lead.score_factors) == 1 and len(lead.notifications) == 1
    assert len(lead.history) >= 4


def test_foreign_keys_are_enforced(db):
    db.add(Lead(customer_id=9999))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()

    db.add(Message(conversation_id=9999, role="user", content="orphan"))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_customer_with_leads_cannot_be_deleted(db):
    lead = lm.create_lead(db, {"email": "keep@test.com"})
    db.delete(db.get(Customer, lead.customer_id))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_conversation_session_id_is_unique(db):
    db.add(Conversation(session_id="same"))
    db.add(Conversation(session_id="same"))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_messages_keep_their_order(db):
    for i in range(10):
        lm.add_message(db, "order", "user" if i % 2 == 0 else "assistant", f"message {i}")
    assert [m["content"] for m in lm.get_conversation_history(db, "order")] == [f"message {i}" for i in range(10)]


# --- Persistence (real SQLite file, separate processes) --------------------------

def _run(db_file: Path, code: str) -> str:
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{db_file}"}
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, timeout=60
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


def test_data_persists_after_restart(tmp_path):
    """Write in one process, 'restart', then read everything back in a new process."""
    db_file = tmp_path / "persist.db"
    _run(db_file, (
        "from backend.database import init_db, SessionLocal\n"
        "from backend.services import lead_management as lm\n"
        "init_db(); db = SessionLocal()\n"
        "lead = lm.create_lead(db, {'name': 'Persist', 'email': 'p@test.com', 'phone': '9876543210'})\n"
        "lm.add_message(db, 'persist-session', 'user', 'saved message')\n"
        "lm.link_conversation_to_lead(db, 'persist-session', lead.id)\n"
        "lm.save_lead_score(db, lead.id, 80, 'Hot', [{'factor': 'timeline', 'points': 15, 'max_points': 15}], 'v1')\n"
        "lm.add_note(db, lead.id, 'saved note', 'admin')\n"
        "db.close()\n"
    ))
    assert db_file.exists()

    out = _run(db_file, (
        "from backend.database import init_db, SessionLocal\n"
        "from backend.services import lead_management as lm\n"
        "init_db(); db = SessionLocal()\n"
        "d = lm.get_lead_details(db, 1)\n"
        "print(d['customer']['email'], d['score'], d['category'], d['notes'][0]['content'],\n"
        "      d['conversations'][0]['messages'][0]['content'], len(d['score_factors']), sep='|')\n"
        "dup = lm.create_lead(db, {'phone': '+91 98765 43210'})\n"
        "print(dup.is_duplicate, dup.duplicate_of_id, sep='|')\n"
    ))
    first, second = out.splitlines()
    assert first == "p@test.com|80|Hot|saved note|saved message|1"
    assert second == "True|1"  # duplicate detected against data from the earlier run


def test_foreign_keys_enforced_on_real_database(tmp_path):
    """The app's own engine (not just the test one) must turn foreign keys on."""
    out = _run(tmp_path / "fk.db", (
        "from backend.database import init_db, SessionLocal\n"
        "from backend.models import Lead\n"
        "from sqlalchemy.exc import IntegrityError\n"
        "init_db(); db = SessionLocal(); db.add(Lead(customer_id=9999))\n"
        "try:\n"
        "    db.commit(); print('NOT ENFORCED')\n"
        "except IntegrityError:\n"
        "    print('ENFORCED')\n"
    ))
    assert out == "ENFORCED"


# --- Regression tests for bugs found during testing ------------------------------

def test_bug_consent_string_false_saved_as_false(db):
    assert lm.create_lead(db, {"email": "c1@test.com", "consent": "false"}).consent is False
    assert lm.create_lead(db, {"email": "c2@test.com", "consent": "true"}).consent is True
    assert lm.create_lead(db, {"email": "c3@test.com", "consent": True}).consent is True


def test_bug_missing_fields_string_not_split_into_letters(db):
    lead = lm.create_lead(db, {"email": "m@test.com", "missing_fields": "budget"})
    assert lead.missing_fields == ["budget"]
    lm.update_lead_details(db, lead.id, {"missing_fields": "timeline"})
    assert lead.missing_fields == ["timeline"]


def test_bug_bad_score_factor_gives_clear_error(db):
    lead = lm.create_lead(db, {"email": "f@test.com"})
    with pytest.raises(ValueError, match="missing"):
        lm.save_lead_score(db, lead.id, 50, "Warm", [{"factor": "budget_fit"}], "v1")
    with pytest.raises(ValueError):
        lm.save_lead_score(db, lead.id, 50, "Warm",
                           [{"factor": "budget_fit", "points": 30, "max_points": 20}], "v1")
    assert lm.get_score_factors(db, lead.id) == []  # nothing half-saved


def test_bug_empty_chat_message_rejected(db):
    with pytest.raises(ValueError):
        lm.add_message(db, "s", "user", "   ")
    assert lm.get_conversation_history(db, "s") == []


def test_bug_search_wildcards_match_literally(db):
    lm.create_lead(db, {"name": "Alpha", "email": "a@test.com"})
    lm.create_lead(db, {"name": "100% Discount Co", "email": "b@test.com"})
    assert lm.list_leads(db, search="%")[1] == 1
    assert lm.list_leads(db, search="_")[1] == 0


def test_bug_dates_returned_with_utc_timezone(db):
    lead = lm.create_lead(db, {"email": "t@test.com"})
    db.expire_all()  # force a fresh read from SQLite
    created = lm.lead_to_dict(lm.get_lead(db, lead.id))["created_at"]
    assert created.endswith("+00:00")
