# Database Integration Guide

**Project:** AI Lead Generation & Qualification Agent
**Module owner:** Yeshna (Database & Lead Management)
**Applies to:** the code on `main` (database merged in PR #4 and PR #7)

This guide explains how to use the existing database from your module. Everything here is taken from the
current code. Please **don't create new models, database connections or services**. Use the ones below, and
talk to Yeshna before changing any database file.

> PR #12 (database hardening) is still in review. When it is merged, this guide will be updated
> (it adds `delete_lead`, `page` paging and stricter input checks).

---

## 1. Database Overview

| Item | Value |
|---|---|
| Database | SQLite (one file) |
| ORM | SQLAlchemy 2.x |
| Default location | `sales_ai_agent.db` in the folder the backend is started from (git-ignored) |
| Configured by | `DATABASE_URL` environment variable (optional) |
| Tables created | Automatically when the backend starts (`init_db()` in `backend/main.py`) |
| Foreign keys | Enforced (`PRAGMA foreign_keys=ON` on every connection) |
| Times | Stored in UTC; returned by the `*_to_dict` helpers with the timezone (`2026-12-10T09:30:00+00:00`) |

### Architecture

```
Your route / module
        │  calls
        ▼
backend/services/lead_management.py   ← all reads and writes (validation, duplicates, history)
        │  uses
        ▼
backend/models/                       ← SQLAlchemy models (9 tables)
        │  stored through
        ▼
backend/database/connection.py        ← engine, sessions, get_db(), init_db()
        │
        ▼
SQLite file (sales_ai_agent.db)
```

### Files

| File | Contents |
|---|---|
| `backend/database/connection.py` | `engine`, `SessionLocal`, `Base`, `get_db()`, `init_db()`, `DATABASE_URL` |
| `backend/database/__init__.py` | Re-exports the above: `from backend.database import get_db` |
| `backend/models/customer.py` | `Customer` |
| `backend/models/lead.py` | `Lead` |
| `backend/models/conversation.py` | `Conversation`, `Message` |
| `backend/models/crm.py` | `LeadScoreFactor`, `Assignment`, `Note`, `LeadHistory`, `Notification` |
| `backend/models/constants.py` | Allowed values (sources, categories, statuses, stages, roles, notification types) |
| `backend/models/__init__.py` | Re-exports all models: `from backend.models import Lead` |
| `backend/services/lead_management.py` | All database functions (section 5) |
| `tests/test_database.py`, `tests/test_database_integrity.py` | 38 tests |

> The original plan said `backend/database.py` and `backend/models.py`. The repository already had
> `backend/database/` and `backend/models/` as folders, so the code lives inside them.

---

## 2. Database Schema

9 tables. "Required" means the column can't be empty (`NOT NULL`). Columns with a default are filled in
automatically.

### Relationships

```
customers 1 ──< leads 1 ──< lead_score_factors
    │              ├──< assignments
    │              ├──< notes
    │              ├──< lead_history
    │              ├──< notifications      (notifications.lead_id is optional)
    │              └──< conversations      (conversations.lead_id is optional)
    │
    └──< conversations 1 ──< messages
         (conversations.customer_id is optional)

leads.duplicate_of_id ──> leads.id        (a duplicate points to the earlier lead)
```

- One **customer** can have many **leads** and many **conversations**.
- One **lead** has many score factors, assignments, notes, history rows and notifications. These are
  **deleted with the lead**.
- One **conversation** has many **messages** (deleted with the conversation). A conversation can exist
  before it is linked to a lead or customer.

### customers

| Column | Type | Required | Default | Notes |
|---|---|---|---|---|
| `id` | INTEGER | auto | | Primary key |
| `name` | VARCHAR(150) | no | | |
| `email` | VARCHAR(255) | no | | Indexed. Saved in lower case |
| `phone` | VARCHAR(30) | no | | Indexed. Saved as digits (with a leading `+` if given) |
| `company` | VARCHAR(200) | no | | |
| `business_type` | VARCHAR(100) | no | | |
| `created_at` | DATETIME | yes | now (UTC) | |
| `updated_at` | DATETIME | yes | now (UTC) | Updated on every change |

### leads

| Column | Type | Required | Default | Notes |
|---|---|---|---|---|
| `id` | INTEGER | auto | | Primary key |
| `customer_id` | INTEGER | yes | | → `customers.id`, indexed. Set by `create_lead` |
| `source` | VARCHAR(30) | yes | `website_form` | One of `LEAD_SOURCES`. Indexed |
| `consent` | BOOLEAN | yes | `False` | |
| `service_requirement` | TEXT | no | | |
| `budget` | VARCHAR(100) | no | | Free text, e.g. `"2-3 lakh"` |
| `timeline` | VARCHAR(100) | no | | Free text, e.g. `"1 month"` |
| `urgency` | VARCHAR(50) | no | | |
| `purchase_intent` | VARCHAR(50) | no | | |
| `decision_role` | VARCHAR(100) | no | | |
| `message` | TEXT | no | | The customer's original message |
| `missing_fields` | JSON | no | `[]` | List of field names, e.g. `["budget", "timeline"]` |
| `score` | INTEGER | no | | 0–100. Written by `save_lead_score` / `override_lead_score` |
| `category` | VARCHAR(20) | no | | One of `LEAD_CATEGORIES`. Indexed |
| `scoring_version` | VARCHAR(20) | no | | Ruleset version used for the score |
| `score_overridden` | BOOLEAN | yes | `False` | True after a manual override |
| `override_reason` | TEXT | no | | |
| `status` | VARCHAR(30) | yes | `new` | One of `LEAD_STATUSES`. Indexed |
| `pipeline_stage` | VARCHAR(30) | yes | `new` | One of `PIPELINE_STAGES`. Indexed |
| `assigned_to` | VARCHAR(100) | no | | Sales person's name. Indexed |
| `is_duplicate` | BOOLEAN | yes | `False` | Set by `create_lead` |
| `duplicate_of_id` | INTEGER | no | | → `leads.id` (the earlier lead) |
| `created_at` | DATETIME | yes | now (UTC) | Indexed |
| `updated_at` | DATETIME | yes | now (UTC) | Updated on every change |

> `category` (Hot / Warm / Nurture / Disqualified) and `pipeline_stage` (new … won / lost) are **separate
> fields**. Don't use `Disqualified` as a pipeline stage.

### conversations

| Column | Type | Required | Default | Notes |
|---|---|---|---|---|
| `id` | INTEGER | auto | | Primary key |
| `session_id` | VARCHAR(100) | yes | | **Unique**, indexed. The id the chat page keeps |
| `customer_id` | INTEGER | no | | → `customers.id`, indexed |
| `lead_id` | INTEGER | no | | → `leads.id`, indexed |
| `channel` | VARCHAR(30) | yes | `chat` | |
| `status` | VARCHAR(30) | yes | `active` | One of `CONVERSATION_STATUSES` |
| `created_at` | DATETIME | yes | now (UTC) | |
| `updated_at` | DATETIME | yes | now (UTC) | Updated on every new message |

### messages

| Column | Type | Required | Default | Notes |
|---|---|---|---|---|
| `id` | INTEGER | auto | | Primary key (gives the message order) |
| `conversation_id` | INTEGER | yes | | → `conversations.id`, indexed |
| `role` | VARCHAR(20) | yes | | One of `MESSAGE_ROLES` |
| `content` | TEXT | yes | | Can't be empty |
| `created_at` | DATETIME | yes | now (UTC) | |

### lead_score_factors

| Column | Type | Required | Default | Notes |
|---|---|---|---|---|
| `id` | INTEGER | auto | | Primary key |
| `lead_id` | INTEGER | yes | | → `leads.id`, indexed |
| `factor` | VARCHAR(50) | yes | | e.g. `budget_fit` |
| `points` | INTEGER | yes | | 0 … `max_points` |
| `max_points` | INTEGER | yes | | |
| `reason` | TEXT | no | | Why these points were given |
| `ruleset_version` | VARCHAR(20) | yes | | |
| `created_at` | DATETIME | yes | now (UTC) | |

### assignments

| Column | Type | Required | Default | Notes |
|---|---|---|---|---|
| `id` | INTEGER | auto | | Primary key |
| `lead_id` | INTEGER | yes | | → `leads.id`, indexed |
| `assigned_to` | VARCHAR(100) | yes | | |
| `assigned_by` | VARCHAR(100) | no | | |
| `reason` | TEXT | no | | |
| `created_at` | DATETIME | yes | now (UTC) | |

### notes

| Column | Type | Required | Default | Notes |
|---|---|---|---|---|
| `id` | INTEGER | auto | | Primary key |
| `lead_id` | INTEGER | yes | | → `leads.id`, indexed |
| `author` | VARCHAR(100) | no | | |
| `content` | TEXT | yes | | |
| `created_at` | DATETIME | yes | now (UTC) | |

### lead_history

| Column | Type | Required | Default | Notes |
|---|---|---|---|---|
| `id` | INTEGER | auto | | Primary key (gives the order) |
| `lead_id` | INTEGER | yes | | → `leads.id`, indexed |
| `action` | VARCHAR(50) | yes | | See the list below |
| `field` | VARCHAR(50) | no | | Field that changed, e.g. `status`, `customer.email` |
| `old_value` | TEXT | no | | |
| `new_value` | TEXT | no | | |
| `changed_by` | VARCHAR(100) | no | | |
| `reason` | TEXT | no | | |
| `created_at` | DATETIME | yes | now (UTC) | |

History rows are written automatically by the service functions. Actions: `created`, `duplicate_detected`,
`updated`, `status_changed`, `stage_changed`, `assigned`, `reassigned`, `note_added`, `scored`,
`rescored_while_overridden`, `score_override`.

### notifications

| Column | Type | Required | Default | Notes |
|---|---|---|---|---|
| `id` | INTEGER | auto | | Primary key |
| `lead_id` | INTEGER | no | | → `leads.id`, indexed |
| `type` | VARCHAR(50) | yes | `general` | One of `NOTIFICATION_TYPES` |
| `title` | VARCHAR(200) | yes | | |
| `message` | TEXT | no | | |
| `is_read` | BOOLEAN | yes | `False` | Indexed |
| `created_at` | DATETIME | yes | now (UTC) | |

### Allowed values (`backend/models/constants.py`)

| Constant | Values | Used in |
|---|---|---|
| `LEAD_SOURCES` | `website_form`, `chat`, `manual` | `leads.source` |
| `LEAD_CATEGORIES` | `Hot`, `Warm`, `Nurture`, `Disqualified` | `leads.category` |
| `LEAD_STATUSES` | `new`, `in_progress`, `qualified`, `disqualified`, `converted`, `closed` | `leads.status` |
| `PIPELINE_STAGES` | `new`, `contacted`, `qualified`, `proposal`, `negotiation`, `won`, `lost` | `leads.pipeline_stage` |
| `MESSAGE_ROLES` | `user`, `assistant`, `system` | `messages.role` |
| `CONVERSATION_STATUSES` | `active`, `human_requested`, `closed` | `conversations.status` |
| `NOTIFICATION_TYPES` | `high_priority_lead`, `human_assistance`, `lead_assigned`, `general` | `notifications.type` |

Import them instead of typing the strings: `from backend.models.constants import LEAD_STATUSES`.

---

## 3. SQLAlchemy Models

All models inherit from `Base` (`backend/database/connection.py`) and are imported from `backend.models`:

```python
from backend.models import (
    Customer, Lead, Conversation, Message,
    LeadScoreFactor, Assignment, Note, LeadHistory, Notification,
)
```

| Model | Table | Purpose | Relationships (attributes) |
|---|---|---|---|
| `Customer` | `customers` | A person or company that contacted us | `leads`, `conversations` |
| `Lead` | `leads` | One enquiry (form, chat or manual) | `customer`, `conversations`, `score_factors`, `assignments`, `notes`, `history`, `notifications` |
| `Conversation` | `conversations` | One chat session | `customer`, `lead`, `messages` (oldest first) |
| `Message` | `messages` | One chat message | `conversation` |
| `LeadScoreFactor` | `lead_score_factors` | One scoring factor and why it got its points | `lead` |
| `Assignment` | `assignments` | Every assignment / reassignment of a lead | `lead` |
| `Note` | `notes` | Internal admin notes | `lead` |
| `LeadHistory` | `lead_history` | Audit trail of every change to a lead | `lead` |
| `Notification` | `notifications` | In-app alerts (e.g. new Hot lead) | `lead` |

**Use the models for reading. Write through the service functions** (section 5). The services add things the
models don't: duplicate detection, value checks, normalised email and phone, and the lead history. For
example, setting `lead.status = "won"` directly skips the check that `won` is a valid status (it's a
pipeline stage) and leaves no history record.

---

## 4. Database Connection

### Configuration

| Setting | Where | Default |
|---|---|---|
| `DATABASE_URL` | `.env` (see `.env.example`) or the environment | `sqlite:///./sales_ai_agent.db` |

```
# .env
DATABASE_URL=sqlite:///./sales_ai_agent.db
```

On Render, the normal disk is wiped on every deploy. Attach a persistent disk and set e.g.
`DATABASE_URL=sqlite:////var/data/sales_ai_agent.db` (four slashes = absolute path), or all leads are lost.

### What `connection.py` provides

| Name | What it is |
|---|---|
| `engine` | The SQLAlchemy engine for `DATABASE_URL` (`check_same_thread=False` so FastAPI threads can use it) |
| `SessionLocal` | Session factory (`autoflush=False`, `expire_on_commit=False`) |
| `Base` | Base class of all models |
| `get_db()` | FastAPI dependency: gives a session per request and always closes it |
| `init_db()` | Creates any missing tables. Safe to call many times. Already called at startup |

### Session management

**In a FastAPI route**, use the `get_db` dependency. Don't create your own engine or session factory:

```python
from fastapi import Depends
from sqlalchemy.orm import Session
from backend.database import get_db

@router.get("/something")
def my_route(db: Session = Depends(get_db)):
    ...
```

**In a script or background job**, open and close a session yourself:

```python
from backend.database import SessionLocal, init_db

init_db()
db = SessionLocal()
try:
    ...  # call lead_management functions with db
finally:
    db.close()
```

### Transactions

- Every **write** function in `lead_management.py` **commits its own changes**. You don't need to call
  `db.commit()` after it.
- If a write function raises an error, call `db.rollback()` before using the same session again (see the
  error-handling example in section 7). `get_db()` on `main` does not roll back for you.

---

## 5. CRUD Operations

All functions are in `backend/services/lead_management.py` and take the session `db` as the first argument:

```python
from backend.services import lead_management as lm
```

**Errors:** an invalid value (unknown status, category, source, role…) raises `ValueError` with a clear
message. A lead id that doesn't exist raises `lm.LeadNotFoundError` in the functions marked ⚠️ below.
`get_lead` returns `None` instead.

### Create

| Function | Returns | What it does |
|---|---|---|
| `create_lead(db, data, created_by="system")` | `Lead` | Saves a lead. Finds or creates the customer, checks for duplicates and writes the history (fields: section 6) |
| `get_or_create_customer(db, data)` | `Customer` | Finds the customer by email/phone or creates one; fills empty fields. Used by `create_lead`; **doesn't commit** on its own |
| `add_note(db, lead_id, content, author=None)` ⚠️ | `Note` | Adds an internal note. Empty content → `ValueError` |
| `assign_lead(db, lead_id, assigned_to, assigned_by=None, reason=None)` ⚠️ | `Lead` | Assigns or reassigns; keeps every assignment |
| `get_or_create_conversation(db, session_id, channel="chat")` | `Conversation` | Returns the chat session, creating it the first time |
| `add_message(db, session_id, role, content)` | `Message` | Saves a chat message; creates the conversation on the first message |
| `create_notification(db, title, message=None, lead_id=None, type="general")` | `Notification` | Creates an in-app notification |

### Retrieve

| Function | Returns | What it does |
|---|---|---|
| `get_lead(db, lead_id)` | `Lead` or `None` | One lead |
| `get_lead_details(db, lead_id)` ⚠️ | `dict` | Lead + customer + score factors + notes + assignments + history + conversations (for the details page) |
| `list_leads(db, status=None, category=None, source=None, pipeline_stage=None, assigned_to=None, search=None, include_duplicates=True, sort_by="created_at", descending=True, limit=50, offset=0)` | `(list[Lead], total)` | Filter, search and paginate. `search` matches customer name, email, phone, company and requirement. `sort_by`: `created_at`, `score` or `updated_at` |
| `find_matching_customer(db, email=None, phone=None)` | `Customer` or `None` | Same email (any case), otherwise same phone (last 10 digits) |
| `find_duplicate_lead(db, email=None, phone=None, within_days=30)` | `Lead` or `None` | The open lead from the last 30 days that a new enquiry would duplicate |
| `get_notes(db, lead_id)` | `list[Note]` | Newest first |
| `get_assignments(db, lead_id)` | `list[Assignment]` | Oldest first |
| `get_lead_history(db, lead_id)` | `list[LeadHistory]` | Oldest first |
| `get_score_factors(db, lead_id)` | `list[LeadScoreFactor]` | |
| `get_conversation(db, session_id)` | `Conversation` or `None` | |
| `get_conversation_history(db, session_id, limit=None)` | `list[dict]` | `[{"role", "content", "created_at"}]` oldest first; `limit` = only the last N messages. Unknown session → `[]` |
| `list_notifications(db, unread_only=False, limit=50)` | `list[Notification]` | Newest first |
| `count_unread_notifications(db)` | `int` | |
| `get_dashboard_summary(db)` | `dict` | `total_leads`, `new_today`, `new_this_week`, `hot_leads`, `unassigned_leads`, `duplicate_leads`, `average_score`, `by_category`, `by_source`, `by_pipeline_stage`, `unread_notifications` |
| `count_leads_by(db, field, include_duplicates=True)` | `dict` | Counts by `category`, `source`, `status`, `pipeline_stage` or `assigned_to`, e.g. `{"Hot": 3, "Unscored": 2}` |
| `leads_over_time(db, days=30)` | `list[dict]` | `[{"date": "2026-12-08", "count": 4}, …]` |

### Update

| Function | Returns | What it does |
|---|---|---|
| `update_lead_details(db, lead_id, data, changed_by="system")` ⚠️ | `Lead` | Changes requirement fields and/or customer contact fields. Only keys present with a non-`None` value change; each change is logged |
| `update_lead_status(db, lead_id, status, changed_by=None, reason=None)` ⚠️ | `Lead` | Status must be in `LEAD_STATUSES` |
| `update_pipeline_stage(db, lead_id, stage, changed_by=None, reason=None)` ⚠️ | `Lead` | Stage must be in `PIPELINE_STAGES` |
| `save_lead_score(db, lead_id, total_score, category, factors, ruleset_version, changed_by="scoring_engine")` ⚠️ | `Lead` | Stores a calculated score. Replaces previous factors. Keeps a manual override if there is one |
| `override_lead_score(db, lead_id, reason, changed_by, score=None, category=None)` ⚠️ | `Lead` | Manual override from the CRM. `reason` and `changed_by` required |
| `link_conversation_to_lead(db, session_id, lead_id)` ⚠️ | `Conversation` | Attaches a chat to its lead and that lead's customer |
| `set_conversation_status(db, session_id, status)` | `Conversation` | e.g. `"human_requested"` |
| `mark_notification_read(db, notification_id)` | `Notification` or `None` | |

### Delete

There is **no delete function in the service on `main`**. Deleting a lead with the session deletes its score
factors, assignments, notes, history and notifications, and unlinks its conversations:

```python
db.delete(lead)
db.commit()
```

⚠️ This **fails with a foreign key error** if another lead is a duplicate of it (`duplicate_of_id`). PR #12 adds
`delete_lead()` to handle that. A customer who still has leads can't be deleted.

### Turning results into JSON

| Function | For |
|---|---|
| `lead_to_dict(lead)` | A lead with its customer |
| `customer_to_dict(customer)` | A customer |
| `get_lead_details(db, lead_id)` | Already a dict |
| `score_factor_to_dict`, `note_to_dict`, `history_to_dict`, `assignment_to_dict`, `message_to_dict`, `notification_to_dict` | Single rows |

`lead_to_dict` keys: `id`, `customer` (`id`, `name`, `email`, `phone`, `company`, `business_type`, `created_at`),
`source`, `consent`, `service_requirement`, `budget`, `timeline`, `urgency`, `purchase_intent`, `decision_role`,
`message`, `missing_fields`, `score`, `category`, `scoring_version`, `score_overridden`, `override_reason`,
`status`, `pipeline_stage`, `assigned_to`, `is_duplicate`, `duplicate_of_id`, `created_at`, `updated_at`.

---

## 6. Field Reference

"Required" here means what **you** must pass to the service function. Everything not listed is filled in by
the database or the service.

### Customer (passed inside the `data` dict of `create_lead`)

| Field | Required | Notes |
|---|---|---|
| `name` | no | |
| `email` | no\* | Trimmed and lower-cased. Used to match an existing customer |
| `phone` | no\* | Spaces, dashes and brackets removed. Matched on the last 10 digits (`+91 98765-43210` = `9876543210`) |
| `company` | no | |
| `business_type` | no | |

\* Give at least an email or a phone, otherwise the lead can't be matched to an existing customer or checked
for duplicates (it is still saved). If the customer already exists, their saved details are kept and only
empty fields are filled.

### Lead (`create_lead(db, data)`)

| Field | Required | Notes |
|---|---|---|
| `source` | no | `website_form` (default), `chat` or `manual`. Anything else → `ValueError` |
| `consent` | no | `True`/`False`. The strings `"false"`, `"no"`, `"0"`, `"off"` and `""` count as `False`; other strings count as `True` |
| `service_requirement` | no | |
| `budget` | no | |
| `timeline` | no | |
| `urgency` | no | |
| `purchase_intent` | no | |
| `decision_role` | no | |
| `message` | no | |
| `missing_fields` | no | List of field names. A single string becomes a one-item list |

Set by the system, **don't pass them**: `customer_id`, `is_duplicate`, `duplicate_of_id`, `status` (`new`),
`pipeline_stage` (`new`), `score`, `category`, `scoring_version`, `score_overridden`, `assigned_to`, dates.
Use the update functions to change these later.

**Duplicate rule:** the new lead is saved with `is_duplicate=True` and `duplicate_of_id` set when the matched
customer already has an **open** lead (status not `closed`, `converted` or `disqualified`) created in the last
**30 days**.

### Conversation

| Field | Required | Notes |
|---|---|---|
| `session_id` | **yes** | Any unique string the chat page keeps (e.g. a UUID) |
| `channel` | no | Default `chat` |
| `status` | no | Starts as `active`; change with `set_conversation_status` |
| `lead_id`, `customer_id` | no | Set with `link_conversation_to_lead` |

### Message (`add_message(db, session_id, role, content)`)

| Field | Required | Notes |
|---|---|---|
| `session_id` | **yes** | The conversation is created automatically on the first message |
| `role` | **yes** | `user`, `assistant` or `system` |
| `content` | **yes** | Empty or blank → `ValueError` |

### Notification (`create_notification(db, title, message=None, lead_id=None, type="general")`)

| Field | Required | Notes |
|---|---|---|
| `title` | **yes** | Short heading shown in the CRM |
| `message` | no | |
| `lead_id` | no | Must be an existing lead if given |
| `type` | no | `high_priority_lead`, `human_assistance`, `lead_assigned` or `general` (default) |

### Score (`save_lead_score`)

| Field | Required | Notes |
|---|---|---|
| `total_score` | **yes** | Whole number 0–100 |
| `category` | **yes** | `Hot`, `Warm`, `Nurture` or `Disqualified` |
| `factors` | **yes** | List of `{"factor", "points", "max_points", "reason"}`; `reason` optional; `points` between 0 and `max_points`. Can be `[]` |
| `ruleset_version` | **yes** | e.g. `"v1.0"` |

---

## 7. Code Examples

All examples below run against the current code. They are checked by running them one after another on a
fresh database.

### Setup (script)

```python
from backend.database import SessionLocal, init_db
from backend.services import lead_management as lm

init_db()
db = SessionLocal()
```

### Create a lead from the website form

```python
lead = lm.create_lead(db, {
    "name": "Test Customer",
    "email": "Test.Customer@Example.com",
    "phone": "+91 98765-43210",
    "company": "Demo Pvt Ltd",
    "business_type": "Retail",
    "source": "website_form",
    "consent": True,
    "service_requirement": "E-commerce website",
    "budget": "2-3 lakh",
    "timeline": "1 month",
})
print(lead.id, lead.customer.email, lead.customer.phone, lead.is_duplicate)
# -> 1 test.customer@example.com +919876543210 False
```

### Check for a duplicate before saving (extraction)

```python
earlier = lm.find_duplicate_lead(db, email="test.customer@example.com", phone=None)
print(earlier.id if earlier else None)          # -> 1

repeat = lm.create_lead(db, {"phone": "9876543210", "source": "chat"})
print(repeat.is_duplicate, repeat.duplicate_of_id, repeat.customer_id == lead.customer_id)
# -> True 1 True
```

### Save chat messages and read the history (AI assistant)

```python
lm.add_message(db, "chat-123", "user", "Hi, I need a website")
lm.add_message(db, "chat-123", "assistant", "Sure! What is your budget?")
lm.add_message(db, "chat-123", "user", "Around 2 lakh")

history = lm.get_conversation_history(db, "chat-123", limit=20)
print([(m["role"], m["content"]) for m in history][-1])
# -> ('user', 'Around 2 lakh')

lm.link_conversation_to_lead(db, "chat-123", repeat.id)
lm.set_conversation_status(db, "chat-123", "human_requested")
```

### Update lead details as you learn more (extraction / chat)

```python
lm.update_lead_details(db, repeat.id, {
    "budget": "2 lakh",
    "decision_role": "Owner",
    "missing_fields": ["timeline"],
}, changed_by="ai_assistant")
print(repeat.budget, repeat.missing_fields)     # -> 2 lakh ['timeline']
```

### Save a score and notify (scoring)

```python
factors = [
    {"factor": "requirement_clarity", "points": 18, "max_points": 20, "reason": "Clear requirement"},
    {"factor": "valid_contact", "points": 20, "max_points": 20, "reason": "Email and phone valid"},
    {"factor": "budget_fit", "points": 15, "max_points": 20, "reason": "Budget in range"},
    {"factor": "timeline", "points": 16, "max_points": 20, "reason": "Within 1 month"},
    {"factor": "purchase_intent", "points": 16, "max_points": 20, "reason": "Asked for a quote"},
]
lm.save_lead_score(db, lead.id, 85, "Hot", factors, "v1.0")

if lead.category == "Hot":
    lm.create_notification(db, "New Hot lead", f"Lead {lead.id} scored {lead.score}",
                           lead_id=lead.id, type="high_priority_lead")
print(lead.score, lead.category, lm.count_unread_notifications(db))   # -> 85 Hot 1
```

### CRM actions (dashboard)

```python
lm.assign_lead(db, lead.id, "Rahul", assigned_by="admin")
lm.update_lead_status(db, lead.id, "in_progress", changed_by="admin")
lm.update_pipeline_stage(db, lead.id, "contacted", changed_by="admin")
lm.add_note(db, lead.id, "Called the customer, follow up Friday", author="Rahul")
lm.override_lead_score(db, lead.id, reason="Referred by an existing client",
                       changed_by="admin", score=95, category="Hot")

leads, total = lm.list_leads(db, category="Hot", search="demo", limit=20, offset=0)
print(total, [l.id for l in leads])             # -> 1 [1]

details = lm.get_lead_details(db, lead.id)
print(details["assigned_to"], len(details["notes"]), details["history"][-1]["action"])
# -> Rahul 1 score_override

summary = lm.get_dashboard_summary(db)
print(summary["total_leads"], summary["hot_leads"], summary["by_source"])
# -> 2 1 {'chat': 1, 'website_form': 1}
```

### Handle errors

```python
try:
    lm.update_lead_status(db, lead.id, "won")   # "won" is a pipeline stage, not a status
except ValueError as error:
    db.rollback()
    print(error)
# -> Invalid status 'won'. Allowed: new, in_progress, qualified, disqualified, converted, closed

try:
    lm.get_lead_details(db, 9999)
except lm.LeadNotFoundError as error:
    db.rollback()
    print(error)                                # -> Lead 9999 not found

db.close()
```

### A FastAPI route (follows `docs/api-contract.md`)

```python
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.services import lead_management as lm

router = APIRouter(prefix="/api/v1/leads", tags=["Leads"])


@router.post("", status_code=201)
def create_lead(payload: dict, db: Session = Depends(get_db)):
    try:
        lead = lm.create_lead(db, payload)
    except ValueError as error:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(error))
    return {"success": True, "message": "Lead created", "data": lm.lead_to_dict(lead), "error": None}


@router.get("")
def list_leads(
    status: str | None = None,
    category: str | None = None,
    search: str | None = None,
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    leads, total = lm.list_leads(db, status=status, category=category, search=search,
                                 limit=limit, offset=(page - 1) * limit)
    return {"success": True, "message": "Leads retrieved",
            "data": {"items": [lm.lead_to_dict(l) for l in leads], "total": total, "page": page},
            "error": None}


@router.get("/{lead_id}")
def lead_details(lead_id: int, db: Session = Depends(get_db)):
    try:
        return {"success": True, "message": "Lead retrieved",
                "data": lm.get_lead_details(db, lead_id), "error": None}
    except lm.LeadNotFoundError:
        raise HTTPException(status_code=404, detail="Lead not found")
```

Register it in `backend/main.py` with `app.include_router(router)` (coordinate with the team; `main.py` is a
shared file). In your real routes, use your module's Pydantic schema instead of `dict` and pass
`payload.model_dump()`.

---

## 8. Integration Instructions

### Rules (from `docs/api-contract.md` §6)

1. **Don't create another database connection, engine, session factory or model.** Use `get_db` /
   `SessionLocal` and the models in `backend/models/`.
2. **Write through `lead_management.py`.** It handles duplicates, valid values, normalised contact details and
   the lead history.
3. **Use the constants** from `backend/models/constants.py`. Don't type status or category strings by hand.
4. **Keep category and pipeline stage separate.**
5. **Validate before saving.** Email/phone format is checked by the extraction & validation module (Amisha);
   the database checks allowed values and ranges.
6. **Any schema change** (new table, new column, renamed field) must be agreed with Yeshna first.
   `init_db()` only creates *missing tables*; it does **not** add columns to an existing database file.

### By module

| Module | Owner | What to call |
|---|---|---|
| Website lead form | Saksham | `create_lead(db, data)` with `source="website_form"` and `consent`. Return `lead_to_dict(lead)` |
| AI assistant | Papiya | `add_message` for each user and assistant message; `get_conversation_history(db, session_id, limit=20)` to build the Gemini context; `set_conversation_status(db, session_id, "human_requested")` when the customer asks for a person; `link_conversation_to_lead` once a lead exists |
| Lead extraction | Amisha | `find_duplicate_lead` / `find_matching_customer` for the duplicate check (don't write a separate one); `create_lead` with `source="chat"` for a new lead; `update_lead_details` to add what you extract later, including `missing_fields` |
| Lead scoring & notifications | Kamlesh | Calculate the score in your module, then **store it with `save_lead_score`** (don't set `lead.score` directly: this keeps manual overrides and the history). `create_notification(..., type="high_priority_lead")` for Hot leads; `list_notifications`, `mark_notification_read` for the API |
| CRM dashboard & reports | Pooja | `list_leads`, `get_lead_details`, `assign_lead`, `update_lead_status`, `update_pipeline_stage`, `add_note`, `get_lead_history`, `override_lead_score`, `get_dashboard_summary`, `count_leads_by`, `leads_over_time` |

### Lead flow through the database

```
Website form  ──create_lead(source="website_form")──┐
Chat          ──add_message ... create_lead(source="chat") + link_conversation_to_lead──┤
                                                     ▼
                                     leads (+ customers, duplicate check, history)
                                                     │
Extraction    ──update_lead_details──────────────────┤
Scoring       ──save_lead_score → create_notification┤
                                                     ▼
CRM           ──list_leads / get_lead_details / assign / status / stage / notes / reports
```

### Checklist before opening your PR

- [ ] No new `create_engine`, `sessionmaker` or model classes in your module
- [ ] Routes use `db: Session = Depends(get_db)`
- [ ] Writes go through `lead_management` functions
- [ ] `ValueError` → 400/422 response, `LeadNotFoundError` → 404 response (with `db.rollback()`)
- [ ] Database files (`backend/database/`, `backend/models/`, `lead_management.py`) unchanged, or agreed with Yeshna
- [ ] `pytest -q` still passes

---

## 9. Testing Guide

### Setup

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

No database setup is needed: tests use a temporary in-memory database (`tests/conftest.py`) and never touch
`sales_ai_agent.db`.

### Run the tests

```bash
pytest -q
```

Expected result:

```
38 passed
```

Run one file or one test:

```bash
pytest -v tests/test_database.py
```

```bash
pytest -v tests/test_database_integrity.py -k persists
```

### What the tests cover

| File | Tests | Covers |
|---|---:|---|
| `tests/test_database.py` | 23 | Tables, lead creation, duplicates, updates, CRM actions, scoring, chat, notifications, reports |
| `tests/test_database_integrity.py` | 15 | CRUD, relationships, foreign keys, data surviving a restart, regression tests |

### Testing your own module with the database

Use the `db` fixture from `tests/conftest.py`. It gives each test a fresh, empty in-memory database:

```python
from backend.services import lead_management as lm

def test_my_module_saves_a_lead(db):
    lead = lm.create_lead(db, {"email": "someone@example.com", "source": "chat"})
    assert lead.id is not None
```

### Check the real database file

Start the backend:

```bash
uvicorn backend.main:app --reload
```

The tables are created in `sales_ai_agent.db`. Then list them:

```bash
sqlite3 sales_ai_agent.db ".tables"
```

Expected:

```
assignments         lead_history        messages
conversations       lead_score_factors  notes
customers           leads               notifications
```

More details: `docs/database.md` and `docs/testing/database_testing_report.md`.

---

**Questions or missing information?** Ask Yeshna before changing database code or making assumptions.
