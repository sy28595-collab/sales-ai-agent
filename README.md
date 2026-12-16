# Sales AI Agent

## Project overview

Sales AI Agent is an AI-assisted lead generation and qualification prototype. It accepts website enquiries, validates and scores leads, stores CRM records in SQLite, and creates in-app notifications for newly Hot leads. It also provides a Gemini-powered sales chat endpoint that maintains conversation history, plus a separate endpoint for extracting lead details from a conversation and saving the resulting lead to the CRM.\n\n**Workflow boundary:** sending a message to the chat endpoint generates and stores a reply; it does not automatically create a CRM lead. To convert a conversation into a CRM lead, the client must separately submit the transcript to the lead-extraction endpoint.

## Technology stack

| Component | Technology |
|---|---|
| Frontend | HTML, CSS, JavaScript |
| Backend | Python, FastAPI |
| Generative AI | Google Gemini API |
| Database | SQLite |
| API testing | pytest |
| Deployment | Vercel (frontend), Render (backend) |

## AI chatbot and lead extraction\n\n### Chat endpoint\n\nThe active chat route is `POST /api/v1/chat/message`. It uses the Google Gemini API to generate replies, loads up to 12 previous messages for the supplied session, and saves the customer message and assistant reply after successful generation. It requires `GEMINI_API_KEY`. The model defaults to `gemini-3.8-flash`; set `GEMINI_MODEL` to override it.\n\nThe active chat service uses a general sales-assistant system instruction: understand customer requirements, explain services simply, ask about budget and timeline when relevant, and avoid inventing prices, features, or promises. The instruction does not contain a verified company-specific service catalogue or pricing. Add approved business information to the prompt or a retrieval workflow before relying on the bot for precise company-specific answers.\n\n### Lead extraction endpoint\n\n`POST /api/v1/leads/extract` is a separate workflow. It accepts a conversation transcript and a consent flag, extracts lead fields with the Gemini-powered extraction service, validates contact details, identifies missing information, creates a CRM lead with source `chat`, calculates and applies the lead score, and returns the saved lead plus extraction and duplicate-check details. It is not automatically invoked by `POST /api/v1/chat/message`.\n\n## Development setup

Requires Python 3.10 or later.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn backend.main:app --reload
```

By default, the API uses `sales_ai_agent.db` in the project root. Set `DATABASE_URL` in `.env` to use another SQLAlchemy database URL. Copy `.env.example` as a starting point and never commit real API keys.

Interactive API documentation: `http://127.0.0.1:8000/docs`.
Set a long random `ADMIN_API_KEY` in `.env` to enable CRM read/update and
notification endpoints. The public website form only calls lead creation and
must never receive this key.

The API permits local frontend origins on ports 5500 and 3000 by default. Set
`CORS_ORIGINS` to a comma-separated list of exact frontend origins when deploying
or using a different development port. Set the website form's
`sales-ai-api-base-url` meta tag in [contact.html](./frontend/contact.html)
to the deployed API base URL ending in `/api/v1`.

## Lead scoring and qualification

All lead sources use the same shared scoring engine: website form, AI chatbot,
CRM manual entry, and lead updates. The scorer combines Gemini's evidence-based
assessment of qualitative buying signals with deterministic contact validation
and qualification rules. If Gemini is unavailable or returns an invalid result,
the service safely falls back to deterministic presence-based scoring.

| Factor | Maximum points | Scoring responsibility |
|---|---:|---|
| Requirement clarity | 20 | Gemini assesses specificity of the stated need |
| Valid contact | 10 | Python validates a valid email or Indian mobile number |
| Budget fit | 20 | Gemini assesses clarity/readiness of the stated budget; no prices are invented |
| Timeline & urgency | 20 | Gemini assesses the stated timeline and urgency |
| Purchase intent | 30 | Gemini assesses explicit buying signals and readiness |
| **Total** | **100** | |

Gemini receives only the lead's supplied qualification details. Missing
information must receive zero points; the model cannot invent facts or score
contact validity. Python validates every returned score, enforces each factor's
maximum, calculates the final total/category, and applies consent and duplicate
qualification rules.

Scores classify as **Hot** (80–100), **Warm** (60–79), **Nurture** (35–59),
or **Disqualified** (0–34). Factor points, reasons, and ruleset version are
persisted. A lead is qualified when it is Hot, has consent, and is not a
duplicate. Newly Hot leads create an unread `high_priority_lead` notification.
Manual score overrides are preserved during rescoring. The Disqualified
category keeps status `disqualified` and uses pipeline stage `lost`;
scoring does not overwrite manually advanced pipeline stages.

## API routes

- `POST /api/v1/leads` — create and score a lead. Accepts both nested CRM payloads
  and the website form's flat `name`/`email`/`phone`/`company`/`service` payload.
- `GET /api/v1/leads` and `GET /api/v1/leads/{lead_id}` — list or inspect scored
  leads. List supports `search`, `status`, `category`, `source`, `pipeline_stage`,
  `assigned_to`, `include_duplicates`, `sort_by`, `descending`, `limit`, and
  `offset`; the response metadata includes `total`, `limit`, and `offset`. Requires
  the `X-API-Key` header.
- `PATCH /api/v1/leads/{lead_id}` — update qualification data and recalculate.
  Requires the `X-API-Key` header.
- `GET /api/v1/notifications?unread_only=true` — list notifications; requires
  the `X-API-Key` header.
- `PATCH /api/v1/notifications/{notification_id}/read` — mark a notification as
  read; requires the `X-API-Key` header.

Successful responses use `{ "success": true, "message": "...", "data": ...,
"meta": ... }`. HTTP and request-validation errors use the same fields with
`success: false` and `data: null`.

Request/response examples and filter values are documented in [docs/api.md](./docs/api.md). OpenAPI is available at `/openapi.json`.

**Security limitation:** CRM and notification routes require a server-to-server
API key, but the public lead-submission endpoint has no rate limiting or spam
protection. The shared key is not user identity or role-based authorization.
Protect public submission with deployment-level abuse controls before
production, and never embed the admin key in the static frontend.

The database service layer also provides customer matching, conversation storage, assignments, notes, manual score overrides, and reporting helpers. These are Python services, not necessarily individually exposed HTTP endpoints. The five lead-scoring factors are currently presence-based (except contact format validation); the scoring calculation is not an AI/NLP assessment.

## Tests

Run the test suite with:

```powershell
python -m pytest -q
```

Check Python syntax and dependency consistency with:

```powershell
python -m compileall -q backend tests
python -m pip check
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
│   ├── security.py
│   └── services/
├── tests/
├── docs/
│   └── api.md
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
