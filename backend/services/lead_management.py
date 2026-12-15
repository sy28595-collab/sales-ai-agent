"""
Lead management: every database read/write the other modules need.

Owner: Yeshna (Database & Lead Management)

Other modules should call these functions instead of writing SQL themselves.
Every function takes a SQLAlchemy `Session` as its first argument
(from `backend.database.get_db` in a route, or `SessionLocal()` in a script)
and commits its own changes.

Who uses what:
    Saksham  (website form)   -> create_lead
    Papiya   (AI assistant)   -> add_message, get_conversation_history,
                                 set_conversation_status, link_conversation_to_lead
    Amisha   (extraction)     -> find_duplicate_lead, find_matching_customer,
                                 create_lead, update_lead_details
    Kamlesh  (scoring/notif.) -> save_lead_score, get_score_factors,
                                 create_notification, list_notifications
    Pooja    (CRM dashboard)  -> list_leads, get_lead_details, assign_lead,
                                 update_lead_status, update_pipeline_stage,
                                 add_note, get_lead_history, override_lead_score,
                                 reporting functions at the bottom of this file

Note: input *validation* (email/phone format etc.) is Amisha's module.
This module only normalises values so duplicates can be matched, and checks
that status/category/stage values are from the allowed lists.
"""

import re
import functools
import threading
import logging
logger = logging.getLogger(__name__)
from datetime import datetime, timedelta, timezone
from typing import Any
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload


from backend.models import (
    Assignment,
    Conversation,
    Customer,
    Lead,
    LeadHistory,
    LeadScoreFactor,
    Message,
    Note,
    Notification,
)
from backend.models.constants import (
    CONVERSATION_STATUSES,
    LEAD_CATEGORIES,
    LEAD_SOURCES,
    LEAD_STATUSES,
    MESSAGE_ROLES,
    NOTIFICATION_TYPES,
    PIPELINE_STAGES,
)

# A new enquiry from the same email/phone within this many days is flagged as a duplicate.
DUPLICATE_WINDOW_DAYS = 30
# Leads in these statuses are finished, so a new enquiry is a new opportunity, not a duplicate.
FINISHED_STATUSES = ["closed", "converted", "disqualified"]

CUSTOMER_FIELDS = ["name", "email", "phone", "company", "business_type"]
# Free-text lead fields (checked with _clean_text)
LEAD_TEXT_FIELDS = [
    "service_requirement",
    "budget",
    "timeline",
    "urgency",
    "purchase_intent",
    "decision_role",
    "message",
]
LEAD_DETAIL_FIELDS = [
    "service_requirement",
    "budget",
    "timeline",
    "urgency",
    "purchase_intent",
    "decision_role",
    "message",
    "missing_fields",
    "consent",
]


# Longest text we store per field. SQLite does not enforce String(n) lengths itself.
MAX_LENGTHS = {
    "name": 150,
    "email": 255,
    "phone": 30,
    "company": 200,
    "business_type": 100,
    "service_requirement": 5000,
    "budget": 100,
    "timeline": 100,
    "urgency": 50,
    "purchase_intent": 50,
    "decision_role": 100,
    "message": 5000,
    "missing field": 50,
    "assigned_to": 100,
    "person": 100,
    "reason": 1000,
    "note": 5000,
    "session_id": 100,
    "chat message": 10000,
    "factor": 50,
    "ruleset_version": 20,
    "title": 200,
    "notification message": 2000,
}
# Largest page a list function returns, so one request can't fetch the whole table.
MAX_PAGE_SIZE = 500
# Highest max_points a single score factor may have.
MAX_FACTOR_POINTS = 100

# "Find, then insert" steps (customer matching, new chat sessions) run one at a time,
# so two requests arriving together can't both create the same customer or session.
# This covers one server process, which is how the app runs on Render.
_write_lock = threading.RLock()

_TRUE_WORDS = {"true", "yes", "y", "1", "on"}
_FALSE_WORDS = {"false", "no", "n", "0", "off", "", "none", "null"}


class LeadNotFoundError(LookupError):
    """Raised when a lead id does not exist."""


def _transaction(func):
    """
    Undo everything the function wrote if it fails part-way.

    Without this, a half-finished write stays pending in the session and is saved
    by the next successful call, and a database error leaves the session unusable.
    """

    @functools.wraps(func)
    def wrapper(db: Session, *args, **kwargs):
        try:
            return func(db, *args, **kwargs)
        except Exception:
            db.rollback()
            raise

    return wrapper


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _now() -> datetime:
    return datetime.now(timezone.utc)


def normalize_email(email: str | None) -> str | None:
    if email is None or not str(email).strip():
        return None
    return str(email).strip().lower()


def normalize_phone(phone: str | int | None) -> str | None:
    """Keep digits only (and a leading +). '+91 98765-43210' -> '+919876543210'."""
    if phone is None or isinstance(phone, bool) or not str(phone).strip():
        return None
    phone = str(phone).strip()
    digits = re.sub(r"\D", "", phone)
    if not digits:
        return None
    return ("+" if phone.startswith("+") else "") + digits


def _phone_match_key(phone: str | None) -> str | None:
    """Last 10 digits, so '+91 98765 43210' and '9876543210' match."""
    normalized = normalize_phone(phone)
    if not normalized:
        return None
    digits = normalized.lstrip("+")
    return digits[-10:] if len(digits) >= 10 else digits


def _check_choice(value: str, allowed: list[str], name: str) -> None:
    if value not in allowed:
        raise ValueError(f"Invalid {name} '{value}'. Allowed: {', '.join(allowed)}")


def _log_history(
    db: Session,
    lead: Lead,
    action: str,
    field: str | None = None,
    old_value: Any = None,
    new_value: Any = None,
    changed_by: str | None = None,
    reason: str | None = None,
) -> None:
    db.add(
        LeadHistory(
            lead_id=lead.id,
            action=action,
            field=field,
            old_value=None if old_value is None else str(old_value),
            new_value=None if new_value is None else str(new_value),
            changed_by=changed_by,
            reason=reason,
        )
    )


def _get_lead_or_raise(db: Session, lead_id: int) -> Lead:
    lead = db.get(Lead, lead_id)
    if lead is None:
        raise LeadNotFoundError(f"Lead {lead_id} not found")
    return lead


def _iso(value: datetime | None) -> str | None:
    """
    ISO time string with timezone. SQLite gives dates back without a timezone,
    but they are always saved in UTC, so we mark them as UTC. Without this the
    browser would read them as local time (5h30m off in India).
    """
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat()


def _to_bool(value: Any, field: str = "consent") -> bool:
    """
    Read yes/no values from forms. "true"/"yes"/"1"/"on" are True,
    "false"/"no"/"0"/"off"/"null"/"" are False, anything else is an error.
    """
    if value is None:
        return False
    if isinstance(value, str):
        word = value.strip().lower()
        if word in _TRUE_WORDS:
            return True
        if word in _FALSE_WORDS:
            return False
        raise ValueError(f"{field} must be true or false, got '{value}'")
    if isinstance(value, (bool, int)):
        return bool(value)
    raise ValueError(f"{field} must be true or false")


def _clean_text(value: Any, field: str) -> str | None:
    """
    Strip spaces, turn empty text into None and enforce the field's maximum length.
    Numbers are accepted and stored as text (e.g. a budget of 200000).
    """
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise ValueError(f"{field} must be text")
    value = str(value).strip()
    if not value:
        return None
    limit = MAX_LENGTHS.get(field)
    if limit and len(value) > limit:
        raise ValueError(f"{field} is too long ({len(value)} characters, max {limit})")
    return value


def _to_list(value: Any) -> list[str]:
    """missing_fields: a list of field names. A single string becomes a one-item list."""
    if value is None:
        return []
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, (list, tuple, set)):
        raise ValueError("missing_fields must be a list of field names")
    cleaned = [_clean_text(item, "missing field") for item in value]
    return [item for item in cleaned if item]


def _to_int(value: Any, field: str) -> int:
    """Whole numbers only: 85, 85.0 and "85" are fine; True, 85.5 and "abc" are rejected."""
    if isinstance(value, bool) or value is None:
        raise ValueError(f"{field} must be a whole number")
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        try:
            return int(value.strip())
        except ValueError:
            pass
    raise ValueError(f"{field} must be a whole number")


def _check_page(limit: Any, offset: Any = 0) -> tuple[int, int]:
    limit = _to_int(limit, "limit")
    offset = _to_int(offset, "offset")
    if limit < 1:
        raise ValueError("limit must be at least 1")
    if offset < 0:
        raise ValueError("offset cannot be negative")
    return min(limit, MAX_PAGE_SIZE), offset


def _escape_like(text: str) -> str:
    """Make % and _ in a search term match literally."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


# ---------------------------------------------------------------------------
# Serialisers (turn ORM objects into JSON-ready dicts for API responses)
# ---------------------------------------------------------------------------

def customer_to_dict(customer: Customer | None) -> dict | None:
    if customer is None:
        return None
    return {
        "id": customer.id,
        "name": customer.name,
        "email": customer.email,
        "phone": customer.phone,
        "company": customer.company,
        "business_type": customer.business_type,
        "created_at": _iso(customer.created_at),
    }


def lead_to_dict(lead: Lead) -> dict:
    return {
        "id": lead.id,
        "customer": customer_to_dict(lead.customer),
        "source": lead.source,
        "consent": lead.consent,
        "service_requirement": lead.service_requirement,
        "budget": lead.budget,
        "timeline": lead.timeline,
        "urgency": lead.urgency,
        "purchase_intent": lead.purchase_intent,
        "decision_role": lead.decision_role,
        "message": lead.message,
        "missing_fields": lead.missing_fields or [],
        "score": lead.score,
        "category": lead.category,
        "scoring_version": lead.scoring_version,
        "score_overridden": lead.score_overridden,
        "override_reason": lead.override_reason,
        "status": lead.status,
        "pipeline_stage": lead.pipeline_stage,
        "assigned_to": lead.assigned_to,
        "is_duplicate": lead.is_duplicate,
        "duplicate_of_id": lead.duplicate_of_id,
        "created_at": _iso(lead.created_at),
        "updated_at": _iso(lead.updated_at),
    }


def score_factor_to_dict(f: LeadScoreFactor) -> dict:
    return {
        "factor": f.factor,
        "points": f.points,
        "max_points": f.max_points,
        "reason": f.reason,
        "ruleset_version": f.ruleset_version,
    }


def note_to_dict(n: Note) -> dict:
    return {"id": n.id, "author": n.author, "content": n.content, "created_at": _iso(n.created_at)}


def history_to_dict(h: LeadHistory) -> dict:
    return {
        "id": h.id,
        "action": h.action,
        "field": h.field,
        "old_value": h.old_value,
        "new_value": h.new_value,
        "changed_by": h.changed_by,
        "reason": h.reason,
        "created_at": _iso(h.created_at),
    }


def assignment_to_dict(a: Assignment) -> dict:
    return {
        "id": a.id,
        "assigned_to": a.assigned_to,
        "assigned_by": a.assigned_by,
        "reason": a.reason,
        "created_at": _iso(a.created_at),
    }


def message_to_dict(m: Message) -> dict:
    return {"role": m.role, "content": m.content, "created_at": _iso(m.created_at)}


def notification_to_dict(n: Notification) -> dict:
    return {
        "id": n.id,
        "lead_id": n.lead_id,
        "type": n.type,
        "title": n.title,
        "message": n.message,
        "is_read": n.is_read,
        "created_at": _iso(n.created_at),
    }


# ---------------------------------------------------------------------------
# Customers & duplicate matching
# ---------------------------------------------------------------------------

def _customer_by_email(db: Session, email: str | None) -> Customer | None:
    email = normalize_email(email)
    if not email:
        return None
    return db.scalar(select(Customer).where(Customer.email == email).order_by(Customer.id))


def _customer_by_phone(db: Session, phone: str | None) -> Customer | None:
    phone_key = _phone_match_key(phone)
    if not phone_key:
        return None
    candidates = db.scalars(
        select(Customer).where(Customer.phone.like(f"%{phone_key}")).order_by(Customer.id)
    )
    for customer in candidates:
        if _phone_match_key(customer.phone) == phone_key:
            return customer
    return None


def find_matching_customer(db: Session, email: str | None = None, phone: str | None = None) -> Customer | None:
    """
    Duplicate matching rule for customers:
      1. Same email (case-insensitive) -> same customer.
      2. Otherwise, same phone (last 10 digits) -> same customer.
    """
    return _customer_by_email(db, email) or _customer_by_phone(db, phone)

def find_duplicate_lead(
    db: Session,
    email: str | None = None,
    phone: str | None = None,
    service_requirement: str | None = None,
    within_days: int = DUPLICATE_WINDOW_DAYS,
) -> Lead | None:
    """
    Duplicate matching rule for leads:
    a lead is a duplicate when a customer with the same email OR the same phone
    already has an *open* lead (not closed / converted / disqualified)
    created in the last `within_days` days. When a service requirement is given,
    only leads with the same requirement are considered.

    Returns the original lead (not one that is itself a duplicate) when there is one,
    so duplicates all point to the same first enquiry instead of forming a chain.
    """
    customer_ids = {
        c.id for c in (_customer_by_email(db, email), _customer_by_phone(db, phone)) if c is not None
    }
    if not customer_ids:
        return None

    since = _now() - timedelta(days=within_days)

    filters = [
        Lead.customer_id.in_(customer_ids),
        Lead.created_at >= since,
        Lead.status.not_in(FINISHED_STATUSES),
    ]
    if service_requirement is not None:
        filters.append(Lead.service_requirement == service_requirement)

    return db.scalar(
        select(Lead)
        .where(*filters)
        .order_by(Lead.is_duplicate.asc(), Lead.created_at.desc(), Lead.id.desc())
    )


def _clean_customer_fields(data: dict) -> dict:
    return {
        "name": _clean_text(data.get("name"), "name"),
        "email": normalize_email(_clean_text(data.get("email"), "email")),
        "phone": normalize_phone(_clean_text(data.get("phone"), "phone")),
        "company": _clean_text(data.get("company"), "company"),
        "business_type": _clean_text(data.get("business_type"), "business_type"),
    }


@_transaction
def get_or_create_customer(db: Session, data: dict) -> Customer:
    """Find the customer by email/phone, or create one. Fills in any empty fields."""
    clean = _clean_customer_fields(data)
    customer = find_matching_customer(db, email=clean["email"], phone=clean["phone"])

    if customer is None:
        customer = Customer(**clean)
        db.add(customer)
        db.flush()
    else:
        # Keep existing data; only fill fields we did not know before.
        for field, value in clean.items():
            if value and not getattr(customer, field):
                setattr(customer, field, value)
    return customer


# ---------------------------------------------------------------------------
# Leads: create / read / update
# ---------------------------------------------------------------------------

@_transaction
def create_lead(db: Session, data: dict, created_by: str = "system") -> Lead:
    """
    Save a new lead (from the website form, the chatbot or manual entry).

    `data` keys (all optional except what your module has):
        name, email, phone, company, business_type,          -> customer
        source ("website_form" | "chat" | "manual"), consent,
        service_requirement, budget, timeline, urgency,
        purchase_intent, decision_role, message, missing_fields (list)

    The customer is reused if the email/phone already exists. If that customer
    already has an open lead from the last 30 days, the new lead is still
    saved but marked `is_duplicate=True` with `duplicate_of_id` set.

    Raises ValueError for invalid input. All input is checked before anything is saved.
    """
    if not isinstance(data, dict):
        raise ValueError("Lead data must be a dictionary")
    source = data.get("source") or "website_form"
    _check_choice(source, LEAD_SOURCES, "source")

    # Check every value first, so invalid input never leaves half a lead behind.
    contact = _clean_customer_fields(data)
    fields = {field: _clean_text(data.get(field), field) for field in LEAD_TEXT_FIELDS}
    consent = _to_bool(data.get("consent", False))
    missing_fields = _to_list(data.get("missing_fields"))

    with _write_lock:
        duplicate_of = find_duplicate_lead(
            db,
            email=contact["email"],
            phone=contact["phone"],
            service_requirement=fields["service_requirement"],
        )
        customer = get_or_create_customer(db, data)

        lead = Lead(
            customer_id=customer.id,
            source=source,
            consent=consent,
            missing_fields=missing_fields,
            is_duplicate=duplicate_of is not None,
            duplicate_of_id=duplicate_of.id if duplicate_of else None,
            **fields,
        )
        db.add(lead)
        db.flush()

        _log_history(db, lead, "created", new_value=source, changed_by=created_by)
        if duplicate_of:
            _log_history(
                db, lead, "duplicate_detected", field="duplicate_of_id",
                new_value=duplicate_of.id, changed_by="system",
            )
        # The customer was matched by phone (or email) but gave a different email (or phone).
        # Keep the customer's saved contact, but record the new one so it isn't lost.
        if contact["email"] and customer.email and contact["email"] != customer.email:
            _log_history(db, lead, "alternate_contact", "customer.email", customer.email,
                         contact["email"], "system", "Different email given with this enquiry")
        if contact["phone"] and customer.phone and _phone_match_key(contact["phone"]) != _phone_match_key(customer.phone):
            _log_history(db, lead, "alternate_contact", "customer.phone", customer.phone,
                         contact["phone"], "system", "Different phone given with this enquiry")
        db.commit()
    db.refresh(lead)
    return lead


def get_lead(db: Session, lead_id: int) -> Lead | None:
    return db.get(Lead, lead_id)


def get_lead_details(db: Session, lead_id: int) -> dict:
    """Everything the CRM 'lead details' page needs, as one dict."""
    lead = _get_lead_or_raise(db, lead_id)
    result = lead_to_dict(lead)
    result["score_factors"] = [score_factor_to_dict(f) for f in lead.score_factors]
    result["notes"] = [note_to_dict(n) for n in sorted(lead.notes, key=lambda n: n.id, reverse=True)]
    result["assignments"] = [assignment_to_dict(a) for a in sorted(lead.assignments, key=lambda a: a.id)]
    result["history"] = [history_to_dict(h) for h in sorted(lead.history, key=lambda h: h.id)]
    result["conversations"] = [
        {
            "session_id": c.session_id,
            "status": c.status,
            "messages": [message_to_dict(m) for m in c.messages],
        }
        for c in lead.conversations
    ]
    return result


def list_leads(
    db: Session,
    status: str | None = None,
    category: str | None = None,
    source: str | None = None,
    pipeline_stage: str | None = None,
    assigned_to: str | None = None,
    search: str | None = None,
    include_duplicates: bool = True,
    sort_by: str = "created_at",
    descending: bool = True,
    limit: int = 50,
    offset: int = 0,
    page: int | None = None,
) -> tuple[list[Lead], int]:
    """
    Search and filter leads for the CRM list page.
    Returns (leads, total_count) so the UI can paginate.
    `search` matches customer name, email, phone, company and the requirement text.

    Paging: pass `limit` with either `offset` or `page` (1 = first page, as in the
    API contract). `limit` is capped at MAX_PAGE_SIZE; a limit below 1, a negative
    offset or a page below 1 raises ValueError.
    """
    limit, offset = _check_page(limit, offset)
    if page is not None:
        page = _to_int(page, "page")
        if page < 1:
            raise ValueError("page must be at least 1")
        offset = (page - 1) * limit

    query = select(Lead).join(Customer, Lead.customer_id == Customer.id)

    if status:
        query = query.where(Lead.status == status)
    if category:
        query = query.where(
        func.lower(Lead.category) == category.strip().lower()
    )
    if source:
        query = query.where(Lead.source == source)
    if pipeline_stage:
        query = query.where(Lead.pipeline_stage == pipeline_stage)
    if assigned_to:
        query = query.where(Lead.assigned_to == assigned_to)
    if not include_duplicates:
        query = query.where(Lead.is_duplicate.is_(False))
    if search and search.strip():
        term = f"%{_escape_like(search.strip())}%"
        query = query.where(
            or_(
                Customer.name.ilike(term, escape="\\"),
                Customer.email.ilike(term, escape="\\"),
                Customer.phone.ilike(term, escape="\\"),
                Customer.company.ilike(term, escape="\\"),
                Lead.service_requirement.ilike(term, escape="\\"),
            )
        )

    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0

    sortable = {"created_at": Lead.created_at, "score": Lead.score, "updated_at": Lead.updated_at}
    column = sortable.get(sort_by, Lead.created_at)
    query = query.order_by(column.desc() if descending else column.asc(), Lead.id.desc())
    query = query.options(
        selectinload(Lead.customer),
        selectinload(Lead.score_factors),
    ).limit(limit).offset(offset)

    return list(db.scalars(query)), total


@_transaction
def update_lead_details(db: Session, lead_id: int, data: dict, changed_by: str = "system") -> Lead:
    """
    Update requirement details and/or customer contact details on an existing lead
    (e.g. when the chatbot learns more during the conversation).
    Only keys present in `data` with a non-None value are changed. Blank text is ignored,
    so it never wipes out a saved value. Every change is logged.
    Score, status, stage and assignment have their own functions below.

    Contact details belong to the customer, so changing the email or phone here changes
    it for all of that customer's leads. An email or phone that already belongs to a
    different customer raises ValueError (two customers can't share one contact).
    """
    if not isinstance(data, dict):
        raise ValueError("Lead data must be a dictionary")
    lead = _get_lead_or_raise(db, lead_id)

    # 1. Check every value before changing anything.
    lead_changes = {}
    for field in LEAD_DETAIL_FIELDS:
        if data.get(field) is None:
            continue
        if field == "missing_fields":
            lead_changes[field] = _to_list(data[field])
        elif field == "consent":
            lead_changes[field] = _to_bool(data[field])
        else:
            value = _clean_text(data[field], field)
            if value is not None:
                lead_changes[field] = value

    present = {field: data.get(field) for field in CUSTOMER_FIELDS if data.get(field) is not None}
    customer_changes = {k: v for k, v in _clean_customer_fields(present).items() if k in present and v}

    customer = lead.customer
    if "email" in customer_changes:
        owner = _customer_by_email(db, customer_changes["email"])
        if owner is not None and owner.id != customer.id:
            raise ValueError("This email already belongs to another customer")
    if "phone" in customer_changes:
        owner = _customer_by_phone(db, customer_changes["phone"])
        if owner is not None and owner.id != customer.id:
            raise ValueError("This phone number already belongs to another customer")

    # 2. Apply and log the changes.
    for field, new_value in lead_changes.items():
        old_value = getattr(lead, field)
        if old_value != new_value:
            setattr(lead, field, new_value)
            _log_history(db, lead, "updated", field, old_value, new_value, changed_by)

    for field, new_value in customer_changes.items():
        old_value = getattr(customer, field)
        if old_value != new_value:
            setattr(customer, field, new_value)
            _log_history(db, lead, "updated", f"customer.{field}", old_value, new_value, changed_by)

    db.commit()
    db.refresh(lead)
    return lead


@_transaction
def delete_lead(db: Session, lead_id: int) -> None:
    """
    Permanently delete a lead with its notes, score factors, assignments, history
    and notifications. Use this instead of `db.delete(lead)`, which fails when other
    leads are marked as duplicates of this one.

    - Duplicates of this lead are re-linked: if this lead was itself a duplicate they
      point to its original; otherwise the oldest duplicate becomes the new original.
    - Chats stay saved (still linked to the customer) but are unlinked from the lead.
    """
    lead = _get_lead_or_raise(db, lead_id)
    children = list(db.scalars(select(Lead).where(Lead.duplicate_of_id == lead.id).order_by(Lead.id)))
    if children:
        if lead.duplicate_of_id is not None:
            new_original_id = lead.duplicate_of_id
        else:
            first = children.pop(0)
            first.is_duplicate = False
            first.duplicate_of_id = None
            _log_history(db, first, "duplicate_original_deleted", "duplicate_of_id", lead.id, None, "system",
                         f"Lead {lead.id} was deleted; this lead is now the original")
            new_original_id = first.id
        for child in children:
            _log_history(db, child, "duplicate_relinked", "duplicate_of_id", lead.id, new_original_id, "system",
                         f"Lead {lead.id} was deleted")
            child.duplicate_of_id = new_original_id

    for conversation in list(lead.conversations):
        conversation.lead_id = None
    db.flush()
    db.delete(lead)
    db.commit()


@_transaction
def update_lead_status(
    db: Session, lead_id: int, status: str, changed_by: str | None = None, reason: str | None = None
) -> Lead:
    _check_choice(status, LEAD_STATUSES, "status")
    changed_by, reason = _clean_text(changed_by, "person"), _clean_text(reason, "reason")
    lead = _get_lead_or_raise(db, lead_id)
    if lead.status != status:
        _log_history(db, lead, "status_changed", "status", lead.status, status, changed_by, reason)
        lead.status = status
        db.commit()
        db.refresh(lead)
    return lead


@_transaction
def update_pipeline_stage(
    db: Session, lead_id: int, stage: str, changed_by: str | None = None, reason: str | None = None
) -> Lead:
    _check_choice(stage, PIPELINE_STAGES, "pipeline stage")
    changed_by, reason = _clean_text(changed_by, "person"), _clean_text(reason, "reason")
    lead = _get_lead_or_raise(db, lead_id)
    if lead.pipeline_stage != stage:
        _log_history(db, lead, "stage_changed", "pipeline_stage", lead.pipeline_stage, stage, changed_by, reason)
        lead.pipeline_stage = stage
        db.commit()
        db.refresh(lead)
    return lead


@_transaction
def assign_lead(
    db: Session, lead_id: int, assigned_to: str, assigned_by: str | None = None, reason: str | None = None
) -> Lead:
    """Assign or reassign a lead. Every assignment is kept in the assignments table."""
    assigned_to = _clean_text(assigned_to, "assigned_to")
    if not assigned_to:
        raise ValueError("assigned_to is required")
    assigned_by, reason = _clean_text(assigned_by, "person"), _clean_text(reason, "reason")
    lead = _get_lead_or_raise(db, lead_id)
    old = lead.assigned_to
    lead.assigned_to = assigned_to
    db.add(Assignment(lead_id=lead.id, assigned_to=lead.assigned_to, assigned_by=assigned_by, reason=reason))
    _log_history(
        db, lead, "reassigned" if old else "assigned", "assigned_to", old, lead.assigned_to, assigned_by, reason
    )
    db.commit()
    db.refresh(lead)
    return lead


def get_assignments(db: Session, lead_id: int) -> list[Assignment]:
    return list(db.scalars(select(Assignment).where(Assignment.lead_id == lead_id).order_by(Assignment.id)))


@_transaction
def add_note(db: Session, lead_id: int, content: str, author: str | None = None) -> Note:
    content = _clean_text(content, "note")
    if not content:
        raise ValueError("Note content is required")
    author = _clean_text(author, "person")
    lead = _get_lead_or_raise(db, lead_id)
    note = Note(lead_id=lead.id, author=author, content=content)
    db.add(note)
    _log_history(db, lead, "note_added", changed_by=author)
    db.commit()
    db.refresh(note)
    return note


def get_notes(db: Session, lead_id: int) -> list[Note]:
    return list(db.scalars(select(Note).where(Note.lead_id == lead_id).order_by(Note.id.desc())))


def get_lead_history(db: Session, lead_id: int) -> list[LeadHistory]:
    return list(db.scalars(select(LeadHistory).where(LeadHistory.lead_id == lead_id).order_by(LeadHistory.id)))


# ---------------------------------------------------------------------------
# Scoring storage (scores are CALCULATED by Kamlesh's lead_scoring.py)
# ---------------------------------------------------------------------------

@_transaction
def save_lead_score(
    db: Session,
    lead_id: int,
    total_score: int,
    category: str,
    factors: list[dict],
    ruleset_version: str,
    changed_by: str = "scoring_engine",
) -> Lead:
    """
    Store the result of the backend scoring rules.

    factors: [{"factor": "budget_fit", "points": 20, "max_points": 25, "reason": "..."}, ...]

    Previous factor rows for this lead are replaced. If an admin has manually
    overridden the score, the override stays in place and the new calculated
    score is only recorded in the history and the factor rows.
    """
    total_score = _to_int(total_score, "total_score")
    if not 0 <= total_score <= 100:
        raise ValueError("total_score must be between 0 and 100")
    _check_choice(category, LEAD_CATEGORIES, "category")
    ruleset_version = _clean_text(ruleset_version, "ruleset_version")
    if not ruleset_version:
        raise ValueError("ruleset_version is required")
    changed_by = _clean_text(changed_by, "person")

    if not isinstance(factors, (list, tuple)):
        raise ValueError("factors must be a list")
    rows = []
    for f in factors:
        if not isinstance(f, dict):
            raise ValueError(f"Score factor {f!r} must be a dictionary")
        missing = [key for key in ("factor", "points", "max_points") if f.get(key) is None]
        if missing:
            raise ValueError(f"Score factor {f!r} is missing: {', '.join(missing)}")
        name = _clean_text(f["factor"], "factor")
        if not name:
            raise ValueError("Score factor name is required")
        max_points = _to_int(f["max_points"], f"{name}.max_points")
        points = _to_int(f["points"], f"{name}.points")
        if not 1 <= max_points <= MAX_FACTOR_POINTS:
            raise ValueError(f"Score factor '{name}': max_points must be between 1 and {MAX_FACTOR_POINTS}")
        if not 0 <= points <= max_points:
            raise ValueError(f"Score factor '{name}': points must be between 0 and max_points")
        rows.append(LeadScoreFactor(
            factor=name, points=points, max_points=max_points,
            reason=_clean_text(f.get("reason"), "reason"), ruleset_version=ruleset_version,
        ))

    with _write_lock:
        lead = _get_lead_or_raise(db, lead_id)

        lead.score_factors.clear()
        lead.score_factors.extend(rows)

        new_value = f"{total_score} ({category})"
        if lead.score_overridden:
            _log_history(
                db, lead, "rescored_while_overridden", "score", f"{lead.score} ({lead.category})",
                new_value, changed_by, f"ruleset {ruleset_version}; manual override kept",
            )
        else:
            old_value = f"{lead.score} ({lead.category})" if lead.score is not None else None
            lead.score = total_score
            lead.category = category
            _log_history(db, lead, "scored", "score", old_value, new_value, changed_by, f"ruleset {ruleset_version}")
        lead.scoring_version = ruleset_version

        db.commit()
        db.refresh(lead)
    return lead


def get_score_factors(db: Session, lead_id: int) -> list[LeadScoreFactor]:
    return list(db.scalars(select(LeadScoreFactor).where(LeadScoreFactor.lead_id == lead_id).order_by(LeadScoreFactor.id)))


@_transaction
def override_lead_score(
    db: Session,
    lead_id: int,
    reason: str,
    changed_by: str,
    score: int | None = None,
    category: str | None = None,
) -> Lead:
    """
    Manual score/category override from the CRM. A reason and the admin's name
    are required. (Checking that the user is *authorised* is done in the route.)

    Override the category alone, or the score together with its category,
    so a lead never ends up with e.g. score 5 but category "Hot".
    """
    reason = _clean_text(reason, "reason")
    if not reason:
        raise ValueError("A reason is required for a manual override")
    changed_by = _clean_text(changed_by, "person")
    if not changed_by:
        raise ValueError("changed_by is required for a manual override")
    if score is None and category is None:
        raise ValueError("Provide a score and/or a category to override")
    if score is not None:
        score = _to_int(score, "score")
        if not 0 <= score <= 100:
            raise ValueError("score must be between 0 and 100")
        if category is None:
            raise ValueError("When overriding the score, also give the matching category")
    if category is not None:
        _check_choice(category, LEAD_CATEGORIES, "category")

    lead = _get_lead_or_raise(db, lead_id)
    if score is not None:
        _log_history(db, lead, "score_override", "score", lead.score, score, changed_by, reason)
        lead.score = score
    if category is not None:
        _log_history(db, lead, "score_override", "category", lead.category, category, changed_by, reason)
        lead.category = category
    lead.score_overridden = True
    lead.override_reason = reason

    db.commit()
    db.refresh(lead)
    return lead


# ---------------------------------------------------------------------------
# Conversations (used by Papiya's AI assistant)
# ---------------------------------------------------------------------------

def get_conversation(db: Session, session_id: str) -> Conversation | None:
    return db.scalar(select(Conversation).where(Conversation.session_id == session_id))


@_transaction
def get_or_create_conversation(db: Session, session_id: str, channel: str = "chat") -> Conversation:
    session_id = _clean_text(session_id, "session_id")
    if not session_id:
        raise ValueError("session_id is required")
    with _write_lock:
        conversation = get_conversation(db, session_id)
        if conversation is None:
            conversation = Conversation(session_id=session_id, channel=channel)
            db.add(conversation)
            try:
                db.commit()
            except IntegrityError:
                # Another request created this session at the same moment: use theirs.
                db.rollback()
                conversation = get_conversation(db, session_id)
                if conversation is None:
                    raise
    return conversation


@_transaction
def add_message(db: Session, session_id: str, role: str, content: str) -> Message:
    """Save one chat message. Creates the conversation on the first message."""
    _check_choice(role, MESSAGE_ROLES, "role")
    content = _clean_text(content, "chat message")
    if not content:
        raise ValueError("Message content is required")
    with _write_lock:
        conversation = get_or_create_conversation(db, session_id)
        message = Message(conversation_id=conversation.id, role=role, content=content)
        db.add(message)
        conversation.updated_at = _now()
        db.commit()
        db.refresh(message)
    return message


def get_conversation_history(db: Session, session_id: str, limit: int | None = None) -> list[dict]:
    """
    Messages of a conversation, oldest first:
        [{"role": "user", "content": "...", "created_at": "..."}, ...]
    With `limit`, only the most recent `limit` messages are returned.
    """
    if limit is not None:
        limit = _to_int(limit, "limit")

        if limit < 0:
            raise ValueError("limit must be greater than or equal to zero")

        if limit == 0:
            return []
    conversation = get_conversation(db, session_id)

    if conversation is None:
        return []

    query = (
        select(Message)
        .where(Message.conversation_id == conversation.id)
        .order_by(Message.id.desc())
    )

    if limit is not None:
        query = query.limit(limit)

    messages = list(db.scalars(query))
    messages.reverse()

    return [message_to_dict(m) for m in messages]


@_transaction
def link_conversation_to_lead(db: Session, session_id: str, lead_id: int) -> Conversation:
    """Attach a chat to the lead it produced (and to that lead's customer)."""
    lead = _get_lead_or_raise(db, lead_id)
    conversation = get_or_create_conversation(db, session_id)
    conversation.lead_id = lead.id
    conversation.customer_id = lead.customer_id
    db.commit()
    db.refresh(conversation)
    return conversation


@_transaction
def set_conversation_status(db: Session, session_id: str, status: str) -> Conversation:
    """e.g. set_conversation_status(db, sid, "human_requested") when the customer asks for a person."""
    _check_choice(status, CONVERSATION_STATUSES, "conversation status")
    conversation = get_or_create_conversation(db, session_id)
    conversation.status = status
    db.commit()
    db.refresh(conversation)
    return conversation


# ---------------------------------------------------------------------------
# Notifications (created by Kamlesh's notifications.py, shown in Pooja's CRM)
# ---------------------------------------------------------------------------

@_transaction
def create_notification(
    db: Session,
    title: str,
    message: str | None = None,
    lead_id: int | None = None,
    type: str = "general",
) -> Notification:
    _check_choice(type, NOTIFICATION_TYPES, "notification type")
    title = _clean_text(title, "title")
    if not title:
        raise ValueError("Notification title is required")
    message = _clean_text(message, "notification message")
    if lead_id is not None:
        lead_id = _get_lead_or_raise(db, lead_id).id
    notification = Notification(title=title, message=message, lead_id=lead_id, type=type)
    db.add(notification)
    db.commit()
    db.refresh(notification)
    return notification


def list_notifications(db: Session, unread_only: bool = False, limit: int = 50) -> list[Notification]:
    limit = _to_int(limit, "limit")

    if limit < 1:
        raise ValueError("limit must be at least 1")

    limit, _ = _check_page(limit)
    query = select(Notification).order_by(Notification.id.desc()).limit(limit)
    if unread_only:
        query = query.where(Notification.is_read.is_(False))
    return list(db.scalars(query))


@_transaction
def mark_notification_read(db: Session, notification_id: int) -> Notification | None:
    notification = db.get(Notification, notification_id)
    if notification is not None:
        notification.is_read = True
        db.commit()
        db.refresh(notification)
    return notification


def count_unread_notifications(db: Session) -> int:
    return db.scalar(select(func.count(Notification.id)).where(Notification.is_read.is_(False))) or 0


# ---------------------------------------------------------------------------
# Reporting queries (for Pooja's dashboard / reports)
# ---------------------------------------------------------------------------

_GROUPABLE = {
    "category": Lead.category,
    "source": Lead.source,
    "status": Lead.status,
    "pipeline_stage": Lead.pipeline_stage,
    "assigned_to": Lead.assigned_to,
}


def count_leads_by(db: Session, field: str, include_duplicates: bool = True) -> dict[str, int]:
    """
    Lead counts grouped by one field: category, source, status, pipeline_stage or assigned_to.
    Example: count_leads_by(db, "category") -> {"Hot": 3, "Warm": 5, "Unscored": 2}
    """
    if field not in _GROUPABLE:
        raise ValueError(f"Cannot group by '{field}'. Allowed: {', '.join(_GROUPABLE)}")
    column = _GROUPABLE[field]
    query = select(column, func.count(Lead.id)).group_by(column)
    if not include_duplicates:
        query = query.where(Lead.is_duplicate.is_(False))
    empty_label = "Unscored" if field == "category" else "Unassigned" if field == "assigned_to" else "Unknown"
    return {(key if key is not None else empty_label): count for key, count in db.execute(query)}


def leads_over_time(db: Session, days: int = 30) -> list[dict]:
    """New leads per day for the last `days` days: [{"date": "2026-12-08", "count": 4}, ...]."""
    days = _to_int(days, "days")
    if days < 1:
        raise ValueError("days must be at least 1")
    since = _now() - timedelta(days=days)
    day = func.date(Lead.created_at)
    rows = db.execute(
        select(day, func.count(Lead.id)).where(Lead.created_at >= since).group_by(day).order_by(day)
    )
    return [{"date": str(d), "count": c} for d, c in rows]


def get_dashboard_summary(db: Session) -> dict:
    """Return dashboard headline numbers and full CRM reports."""

    now = _now()
    start_of_today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week_ago = now - timedelta(days=7)

    def count(*conditions) -> int:
        return db.scalar(
            select(func.count(Lead.id)).where(*conditions)
        ) or 0

    # Existing dashboard summary
    average = db.scalar(
        select(func.avg(Lead.score)).where(Lead.score.is_not(None))
    )

    # Reports: exclude duplicate leads
    eligible = Lead.is_duplicate.is_(False)

    by_status = count_leads_by(
        db, "status", include_duplicates=False
    )
    by_category = count_leads_by(
        db, "category", include_duplicates=False
    )
    by_source = count_leads_by(
        db, "source", include_duplicates=False
    )
    by_pipeline_stage = count_leads_by(
        db, "pipeline_stage", include_duplicates=False
    )

    total_eligible = sum(by_status.values())
    converted_leads = by_status.get("converted", 0)

    conversion_rate = (
        round(converted_leads / total_eligible * 100, 2)
        if total_eligible else 0
    )

    return {
        # Existing summary fields
        "total_leads": count(),
        "new_today": count(Lead.created_at >= start_of_today),
        "new_this_week": count(Lead.created_at >= week_ago),
        "hot_leads": count(Lead.category == "Hot"),
        "unassigned_leads": count(Lead.assigned_to.is_(None)),
        "duplicate_leads": count(Lead.is_duplicate.is_(True)),
        "average_score": round(float(average), 1) if average is not None else None,
        "unread_notifications": count_unread_notifications(db),

        # Full-dataset report fields
        "eligible_leads": total_eligible,
        "converted_leads": converted_leads,
        "conversion_rate": conversion_rate,
        "by_category": by_category,
        "by_status": by_status,
        "by_source": by_source,
        "by_pipeline_stage": by_pipeline_stage,
    }



def get_dashboard_reports(db: Session) -> dict:
    """Return CRM reports aggregated across all leads."""

    # Count every lead, including duplicates
    total_leads = db.scalar(
        select(func.count(Lead.id))
    ) or 0

    # Complete dataset for report breakdowns
    by_status = count_leads_by(db, "status", include_duplicates=False)
    by_category = count_leads_by(db, "category", include_duplicates=False)
    by_source = count_leads_by(db, "source", include_duplicates=False)
    by_pipeline_stage = count_leads_by(db, "pipeline_stage", include_duplicates=False)

    # Exclude duplicates for conversion calculations
    eligible_by_status = count_leads_by(
        db, "status", include_duplicates=False
    )

    total_eligible = sum(eligible_by_status.values())
    converted_leads = eligible_by_status.get("converted", 0)

    conversion_rate = (
        round((converted_leads / total_eligible) * 100, 2)
        if total_eligible else 0
    )

    return {
        "total_leads": total_leads,
        "eligible_leads": total_eligible,
        "converted_leads": converted_leads,
        "conversion_rate": conversion_rate,
        "by_category": by_category,
        "by_status": by_status,
        "by_source": by_source,
        "by_pipeline_stage": by_pipeline_stage,
    }
