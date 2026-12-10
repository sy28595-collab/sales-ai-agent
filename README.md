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

## Lead scoring and qualification

Each of five factors contributes 20 points:

- **Requirement clarity**: 20 when the service requirement is non-empty.
- **Valid contact**: 20 when either a conventional email address or a phone number containing 7–15 digits is provided.
- **Budget fit**: 20 when a budget is provided. No budget-fit threshold is configured.
- **Timeline**: 20 when a timeline is provided.
- **Purchase intent**: 20 when purchase intent is provided.

Scores classify as **Hot** (80–100), **Warm** (50–79), **Nurture** (30–49), or **Disqualified** (0–29). These factors are scored on presence only, except for contact format validation. Factor points and reasons are persisted.

A lead is marked qualified when it is Hot, has consent, and is not a duplicate. Newly Hot leads create an unread `high_priority_lead` in-app notification. Recalculating an already-Hot lead does not create another alert unless it first leaves the Hot category.

## API routes

- `POST /leads` — create and score a lead.
- `GET /leads` and `GET /leads/{lead_id}` — list or inspect scored leads.
- `PATCH /leads/{lead_id}` — update qualification data and recalculate.
- `GET /notifications?unread_only=true` — list notifications.
- `PATCH /notifications/{notification_id}/read` — mark a notification as read.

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
