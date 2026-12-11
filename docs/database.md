# Database & Lead Management (Yeshna, Member 6)

SQLite + SQLAlchemy. Tables are created automatically when the backend starts
(`init_db()` runs in `backend/main.py`).

## Where things live

| File | Purpose |
|---|---|
| `backend/database/connection.py` | Engine, `SessionLocal`, `Base`, `get_db()`, `init_db()` |
| `backend/models/` | Tables (`customer.py`, `lead.py`, `conversation.py`, `crm.py`) and allowed values (`constants.py`) |
| `backend/services/lead_management.py` | All read/write functions other modules call |
| `tests/test_database*.py` | 122 tests (run with `pytest`) |
| `docs/testing/` | Testing report and evidence |

`database.py` / `models.py` from the original plan live inside the existing `backend/database/` and
`backend/models/` packages. Imports: `from backend.database import get_db`, `from backend.models import Lead`.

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

Relationships: a customer has many leads and conversations; a lead has many score factors, assignments,
notes, history rows and notifications (deleted with the lead); a conversation has many messages.
Foreign keys are enforced (`PRAGMA foreign_keys=ON`).

Allowed values (sources, categories, statuses, pipeline stages, roles, notification types) are in
`backend/models/constants.py`.

## Duplicate rules

1. **Same customer** = same email (ignoring capitals), otherwise same phone (last 10 digits,
   so `+91 98765-43210` = `9876543210`).
2. A new lead is a **duplicate** if a customer with the same email **or** the same phone already has an
   **open** lead (not closed / converted / disqualified) from the last **30 days**.
3. Duplicates are still saved (no enquiry is lost) with `is_duplicate=True`, and `duplicate_of_id`
   always points to the **original** lead, never to another duplicate.
4. Existing customer details are never overwritten by a new enquiry; only empty fields are filled.
   If the enquiry gives a *different* email or phone, it is kept in the lead's history
   (`action = "alternate_contact"`).
5. Simultaneous submissions (double-click, retries) are handled one at a time, so they still create
   only one customer and are flagged correctly.

## Input rules (what raises `ValueError`)

All input is checked **before** anything is saved. Your route can turn `ValueError` into a 400/422 response
and `LeadNotFoundError` into a 404.

| Input | Rule |
|---|---|
| Text fields | Spaces trimmed; blank text is stored as empty (`None`) and never overwrites a saved value. Too long → error (e.g. name 150, budget 100, requirement 5000, note 5000, chat message 10000 characters). Numbers are accepted as text (budget `200000`). |
| `consent` | `true/yes/y/1/on` → True; `false/no/n/0/off/null/""` → False; anything else → error |
| `missing_fields` | A list of field names (a single string becomes a one-item list) |
| Scores | Whole numbers 0–100 (`85`, `85.0`, `"85"` OK; `True`, `85.5`, `"abc"` rejected) |
| Score factors | List of `{"factor", "points", "max_points"}`; `max_points` 1–100; `points` 0–max_points |
| Status / stage / category / source / role | Must be one of the values in `constants.py` |
| Contact update | An email or phone that already belongs to another customer → error |
| Score override | Needs a reason and the admin's name; overriding the score also needs the category |
| Paging | `limit` ≥ 1 (capped at 500), `offset` ≥ 0, `page` ≥ 1 |
| `lead_id` that doesn't exist | `LeadNotFoundError` |

If a function fails, **nothing it started is saved** (it rolls back), and the session keeps working.
Note: this also discards any unsaved changes your own code made in the same session before the call.

## How to use it from your module

```python
from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.services import lead_management as lm


@router.post("/api/v1/leads", status_code=201)
def submit_lead(
    payload: LeadCreate,
    db: Session = Depends(get_db),
):
    try:
        data = payload.model_dump()

        # Merge nested customer details into the lead data.
        data.update(data.pop("customer", {}))

        lead = lm.create_lead(db, data)

    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error))

    return lm.lead_to_dict(lead)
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
| Pooja (CRM) | `list_leads(db, status=, category=, source=, pipeline_stage=, assigned_to=, search=, limit=, offset= or page=)` → `(leads, total)`, `get_lead_details`, `assign_lead`, `update_lead_status`, `update_pipeline_stage`, `add_note`, `get_lead_history`, `override_lead_score(db, lead_id, reason, changed_by, score=, category=)`, `delete_lead`, `get_dashboard_summary`, `count_leads_by(db, "category")`, `leads_over_time(db, days=30)`, `list_notifications`, `mark_notification_read` |

Use `lead_to_dict`, `get_lead_details` and the other `*_to_dict` helpers to return JSON.
Dates are returned in UTC with the timezone (`...+00:00`), so `new Date(...)` in JavaScript shows local time.

`factors` for `save_lead_score`:

```python
[{"factor": "budget_fit", "points": 15, "max_points": 20, "reason": "Budget in range"}, ...]
```

**Please save scores through `save_lead_score`** rather than setting `lead.score` directly:
it keeps an admin's manual override in place and records the change in the lead history.

**Deleting a lead:** use `delete_lead(db, lead_id)`, not `db.delete(lead)`. It re-links any duplicates
of that lead and keeps its chats; a plain `db.delete` fails when other leads are duplicates of it.

## Configuration and deployment

- `DATABASE_URL` (optional, in `.env`). Default: `sqlite:///./sales_ai_agent.db` in the folder the app is
  started from.
- The folder in `DATABASE_URL` is created automatically if it doesn't exist.
- **Render:** the default disk is wiped on every deploy. Attach a persistent disk and set
  `DATABASE_URL=sqlite:////var/data/sales_ai_agent.db`, otherwise all leads are lost on each deploy.
- Run the backend as **one process** (the default `uvicorn backend.main:app`). Duplicate protection for
  simultaneous submissions works inside one process; several worker processes would need a database-level
  unique rule.
- **Schema changes:** `init_db()` creates missing tables but does not change existing ones. After changing a
  model, delete the local `.db` file (test data only) or add the column by hand. Coordinate any change with Yeshna.
- New databases never reuse the id of a deleted lead.

## Testing

```bash
pip install -r requirements.txt
pytest -q
```

Expected: `122 passed`. See `docs/testing/database_testing_report.md` for the full report.
