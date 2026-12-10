# Sales AI Agent

An AI-powered system for capturing, qualifying, and managing potential customer leads through a sales assistant and CRM dashboard.

## Project overview

The service captures lead details, evaluates lead quality, stores leads in SQLite, and provides in-app notifications. The project also includes a static frontend and shared database/CRM services.

## Technology stack

| Component | Technology |
|---|---|
| Frontend | HTML, CSS, JavaScript |
| Backend | Python, FastAPI |
| AI integration | Google Gemini API |
| Database | SQLite |
| API testing | pytest |
| Deployment | Vercel (frontend), Render (backend) |

## Development setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn backend.main:app --reload
```

By default, the API uses `sales_ai_agent.db` in the project root. Set `DATABASE_URL` in `.env` to use another SQLAlchemy database URL. Copy `.env.example` as a starting point and never commit real API keys.

Interactive API documentation: `http://127.0.0.1:8000/docs`.

The API permits local frontend origins on ports 5500 and 3000 by default. Set
`CORS_ORIGINS` to a comma-separated list of exact frontend origins when deploying
or using a different development port, for example
`CORS_ORIGINS=https://sales.example.com`.

## Lead scoring and qualification

Each of five factors contributes 20 points:

- **Requirement clarity**: 20 when the service requirement is non-empty.
- **Valid contact**: 20 when either a conventional email address or a phone number containing 7–15 digits is provided.
- **Budget fit**: 20 when a budget is provided. No budget-fit threshold is configured.
- **Timeline**: 20 when a timeline is provided.
- **Purchase intent**: 20 when purchase intent is provided.

Scores classify as **Hot** (80–100), **Warm** (50–79), **Nurture** (30–49), or **Disqualified** (0–29). These factors are scored on presence only, except for contact format validation. Factor points and reasons are persisted.

A lead is marked qualified when it is Hot, has consent, and is not a duplicate. Newly Hot leads create an unread `high_priority_lead` in-app notification. Recalculating an already-Hot lead does not create another alert unless it first leaves the Hot category.
The Disqualified category keeps the lead status `disqualified` and uses the valid CRM pipeline stage `lost`.

## API routes

- `POST /api/v1/leads` — create and score a lead. Accepts both the nested CRM
  payload and the website form's flat `name`/`email`/`phone`/`company`/`service`
  payload.
- `GET /api/v1/leads` and `GET /api/v1/leads/{lead_id}` — list or inspect scored
  leads. List supports `search`, `status`, `category`, `source`, `pipeline_stage`,
  `assigned_to`, `include_duplicates`, `sort_by`, `descending`, `limit`, and
  `offset`; the response metadata includes `total`, `limit`, and `offset`.
- `PATCH /api/v1/leads/{lead_id}` — update qualification data and recalculate.
- `GET /api/v1/notifications?unread_only=true` — list notifications.
- `PATCH /api/v1/notifications/{notification_id}/read` — mark a notification as read.

Successful responses use `{ "success": true, "message": "...", "data": ...,
"meta": ... }`. HTTP and request-validation errors use the same fields with
`success: false` and `data: null`.

Other CRM, conversation, assignment, note, reporting, and duplicate-matching operations are provided by `backend.services.lead_management`.

## Tests

Run the test suite with:

```powershell
python -m pytest -q
```

## Project structure

```text
sales-ai-agent/
├── frontend/
├── backend/
│   ├── agent/
│   ├── database/
│   ├── models/
│   ├── routes/
│   ├── routers/
│   └── services/
├── tests/
├── docs/
├── .env.example
├── README.md
└── requirements.txt
```

## Team responsibilities

| Member | Responsibility |
|---|---|
| Saksham | Website UI and lead enquiry form |
| Papiya Dhar | AI sales assistant |
| Amisha | Lead extraction and data validation |
| Kamlesh | Lead scoring, qualification, and notifications |
| Pooja | CRM dashboard and reports |
| Yeshna | Database and lead management |
| Sandeep Yadav | Project coordination and GitHub management |

Work on assigned feature branches and submit pull requests for review before merging into `main`. Never commit API keys or other secrets.
