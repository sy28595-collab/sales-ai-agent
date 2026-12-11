# Database & Lead Management (Yeshna, Member 6)

SQLite + SQLAlchemy. Tables are created automatically when the backend starts
(`init_db()` runs in `backend/main.py`).

## Where things live

| File | Purpose |
|---|---|
| `backend/database/connection.py` | Engine, `SessionLocal`, `Base`, `get_db()`, `init_db()` |
| `backend/models/` | Tables (`customer.py`, `lead.py`, `conversation.py`, `crm.py`) and allowed values (`constants.py`) |
| `backend/services/lead_management.py` | All read/write functions other modules call |
| `tests/test_database.py` | Tests (in-memory DB, run with `pytest`) |

> The repo already had `backend/database/` and `backend/models/` as **packages**, so the
> plan's `database.py` / `models.py` live inside them. Imports stay simple:
> `from backend.database import get_db` and `from backend.models import Lead`.

## Tables

| Table | Key columns |
|---|---|
| `customers` | name, email (lower-case), phone (digits), company, business_type |
| `leads` | customer_id, source, consent, service_requirement, budget, timeline, urgency, purchase_intent, decision_role, message, missing_fields, score, category, scoring_version, score_overridden, override_reason, status, pipeline_stage, assigned_to, is_duplicate, duplicate_of_id |
| `conversations` | session_id (unique), customer_id, lead_id, channel, status |
| `messages` | conversation_id, role (user/assistant/system), content |
| `lead_score_factors` | lead_id, factor, points, max_points, reason, ruleset_version |
| `assignments` | lead_id, assigned_to, assigned_by, reason |
| `notes` | lead_id, author, content |
| `lead_history` | lead_id, action, field, old_value, new_value, changed_by, reason |
| `notifications` | lead_id, type, title, message, is_read |

Allowed values (sources, categories, statuses, pipeline stages, roles, notification types)
are in `backend/models/constants.py`. Invalid values raise `ValueError`; an unknown lead id raises `LeadNotFoundError`.

## Duplicate matching rules

1. Same customer = same email (case-insensitive), otherwise same phone (last 10 digits).
2. A new lead is a duplicate if that customer already has an **open** lead
   (not closed / converted / disqualified) from the last **30 days**.
3. Duplicates are still saved (no data lost) with `is_duplicate=True` and `duplicate_of_id`.
4. Existing customer details are kept; only empty fields are filled in.

## How to use it from your module

In a FastAPI route:

```python
from backend.services import lead_management as lm

def submit_lead(db, payload):
    data = payload.model_dump()
    data.update(data.pop("customer", {}))
    lead = lm.create_lead(db, data)
    return lm.lead_to_dict(lead)
```

The HTTP API uses a shared response envelope; see [api.md](./api.md). This
service example demonstrates the internal lead-management call only.

| Member | Functions |
|---|---|
| Saksham (form) | `create_lead(db, data)` |
| Papiya (chat) | `add_message(db, session_id, role, content)`, `get_conversation_history(db, session_id, limit=20)`, `link_conversation_to_lead(db, session_id, lead_id)`, `set_conversation_status(db, session_id, "human_requested")` |
| Amisha (extraction) | `find_duplicate_lead(db, email, phone)`, `find_matching_customer(...)`, `create_lead(...)`, `update_lead_details(db, lead_id, data)` |
| Kamlesh (scoring) | `save_lead_score(db, lead_id, total_score, category, factors, ruleset_version)`, `create_notification(db, title, message, lead_id, "high_priority_lead")` |
| Pooja (CRM) | `list_leads(db, status=, category=, source=, pipeline_stage=, assigned_to=, search=, limit=, offset=)` → `(leads, total)`, `get_lead_details(db, lead_id)`, `assign_lead`, `update_lead_status`, `update_pipeline_stage`, `add_note`, `get_lead_history`, `override_lead_score(db, lead_id, reason, changed_by, score=, category=)`, `get_dashboard_summary`, `count_leads_by(db, "category")`, `leads_over_time(db, days=30)`, `list_notifications`, `mark_notification_read` |

Use `lead_to_dict`, `get_lead_details` and the other `*_to_dict` helpers to return JSON.

`factors` for `save_lead_score`:

```python
[{"factor": "budget_fit", "points": 15, "max_points": 20, "reason": "Budget in range"}, ...]
```

If an admin has overridden a score, a later `save_lead_score` keeps the override and only
records the new calculation in the history.

## Configuration

`DATABASE_URL` (optional, in `.env`). Default: `sqlite:///./sales_ai_agent.db` in the project root.
On Render, the default disk is wiped on every deploy; attach a persistent disk and point
`DATABASE_URL` at it (e.g. `sqlite:////var/data/sales_ai_agent.db`) if data must survive.

## Testing

```bash
pip install -r requirements.txt
pytest -q
```
