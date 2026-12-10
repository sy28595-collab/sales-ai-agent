# Sales AI Agent

FastAPI service for capturing, scoring, and qualifying sales leads with persistent in-app notifications.

## Run locally

Install dependencies and start the API:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn backend.main:app --reload
```

By default, the service uses `sales_ai_agent.db` in the project root. Set `DATABASE_URL` to use another SQLAlchemy database URL. The existing SQLite schema is reused; missing tables are created at startup.

Interactive API documentation is available at `/docs`.

## Lead scoring and qualification

The score is the sum of five 20-point factors:

- **Requirement clarity**: 20 when the service requirement is non-empty; otherwise 0.
- **Valid contact**: 20 when either a valid email address or phone number is present; otherwise 0. Email is checked for a conventional address/domain format. Phone numbers may include a leading `+`, spaces, parentheses, periods, and hyphens, and must contain 7–15 digits.
- **Budget fit**: 20 when a budget is provided; otherwise 0. No budget-fit threshold is configured.
- **Timeline**: 20 when a timeline is provided; otherwise 0.
- **Purchase intent**: 20 when purchase intent is provided; otherwise 0.

Scores classify as `hot` (80–100), `warm` (50–79), `nurture` (30–49), or `disqualified` (0–29). Requirement clarity, timeline, purchase intent, and budget are currently scored on presence only; they are not graded for quality or compared to a configured target. Missing fields and factor-level point/reason details are stored with each lead.

A lead is marked `qualified` when it is Hot, has consent, and is not marked as a duplicate. Scores in the Disqualified band set the lead status and pipeline stage to `disqualified`. Newly Hot leads create one unread in-app notification; existing Hot leads do not generate another alert when updated without first leaving that category.

Updating a lead through the API recalculates its score, category, qualification status, and factor details.

## API

- `POST /leads` — create a customer and lead, calculate its score, qualify it, and notify if qualified.
- `GET /leads` and `GET /leads/{lead_id}` — list and inspect scored leads.
- `PATCH /leads/{lead_id}` — update qualification signals and recalculate.
- `GET /notifications?unread_only=true` — list notifications.
- `PATCH /notifications/{notification_id}/read` — mark a notification as read.

Run tests with `pytest`.
