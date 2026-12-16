# Sales AI Agent API

The API is served by `backend.main:app`. Interactive Swagger UI is at `/docs`;
the OpenAPI document is at `/openapi.json`. Application endpoints use the
`/api/v1` prefix.

## Lead endpoints

### `POST /api/v1/leads`

Creates and scores a lead. The website form may send a flat body:

```json
{
  "name": "Avery Smith",
  "email": "avery@example.com",
  "phone": "+91 98765 43210",
  "company": "Northwind",
  "service": "CRM integration",
  "message": "Please contact me",
  "consent": true
}
```

CRM clients may instead provide a nested `customer` object and
`service_requirement`. `source` defaults to `website_form`; supported sources
are `website_form`, `chat`, and `manual`. A successful creation returns HTTP
201 with only the new lead id under `data`; customer details and scoring results
must be read through the authenticated CRM endpoint.
All three lead sources use the same shared hybrid scoring engine. CRM manual
entries therefore receive the same factor breakdown and scoring rules as website
and chatbot leads. Gemini assesses requirement clarity (20), budget fit (20),
timeline/urgency (20), and purchase intent (30). Python validates contact
details separately (10 points), enforces factor limits, and computes the final
score. If Gemini is unavailable or returns invalid output, deterministic
presence-based fallback scoring is used. Missing information is never inferred.

A valid Indian mobile number is 10 digits beginning with 6–9 (optional +91,
91, or 0 prefix), or the customer may provide a valid email address.

### `GET /api/v1/leads` — requires `X-API-Key`

Supports these query parameters:

| Parameter | Values / behavior |
|---|---|
| `search` | Case-insensitive match on customer name, email, phone, company, or requirement |
| `status` | `new`, `in_progress`, `qualified`, `disqualified`, `converted`, `closed` |
| `category` | `Hot`, `Warm`, `Nurture`, `Disqualified` |
| `source` | `website_form`, `chat`, `manual` |
| `pipeline_stage` | `new`, `contacted`, `qualified`, `proposal`, `negotiation`, `won`, `lost` |
| `assigned_to` | Exact assignee name |
| `include_duplicates` | Include duplicate leads; defaults to `true` |
| `sort_by` | `created_at`, `updated_at`, or `score` |
| `descending` | Sort direction; defaults to `true` |
| `limit` | 1–100; defaults to 50 |
| `offset` | Zero or greater; defaults to 0 |

Pagination totals are returned in `meta`:

```json
{"total": 42, "limit": 20, "offset": 0}
```

### `GET /api/v1/leads/{lead_id}` — requires `X-API-Key`

Returns a single lead with customer and factor data, or HTTP 404 if it does not
exist.

### `PATCH /api/v1/leads/{lead_id}` — requires `X-API-Key`

Accepts qualification fields such as `consent`, `service_requirement`, `budget`,
`timeline`, `urgency`, `purchase_intent`, `decision_role`, and `message`.
Explicit `null` values clear nullable fields and trigger rescoring.

## Notification endpoints

- `GET /api/v1/notifications?unread_only=true&limit=50` lists notifications
  and requires `X-API-Key`.
- `PATCH /api/v1/notifications/{notification_id}/read` marks one as read and
  requires `X-API-Key`.

The website's public `POST /api/v1/leads` endpoint does not require the key.
CRM and notification requests must send the secret in the `X-API-Key` header.
If `ADMIN_API_KEY` is unset, these protected endpoints return HTTP 503; an
absent or incorrect key returns HTTP 401.

## Response envelope

Successful responses use:

```json
{
  "success": true,
  "message": "Leads retrieved successfully",
  "data": [],
  "meta": {"total": 0, "limit": 50, "offset": 0}
}
```

HTTP and request-validation errors use `success: false`, a human-readable
`message`, `data: null`, and optional validation details in `meta`.

## Configuration and security

`CORS_ORIGINS` is a comma-separated allowlist of frontend origins. The contact
page's `sales-ai-api-base-url` meta tag selects the backend URL and should end
with `/api/v1`.

Generate a secret with `python -c "import secrets; print(secrets.token_urlsafe(32))"`
and set it as `ADMIN_API_KEY` in the backend environment. Restart the backend
after changing the environment variable. Never put this value in frontend code
or a browser request.

The shared key is server-to-server authentication only; it does not identify
individual users or provide roles. The public lead-submission endpoint has no
rate limiting; add deployment-level abuse controls before production.
