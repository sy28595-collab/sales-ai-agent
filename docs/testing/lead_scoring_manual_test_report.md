# Lead Scoring, Qualification, and Notifications — Manual API Test Report

**Date:** 2026-12-10  
**Environment:** Local FastAPI server over HTTP, Windows, isolated temporary SQLite database  
**Result:** 26/26 manual checks passed; 0 failed

## Test cases

| # | Test case | Result |
|---:|---|---|
| 1 | `GET /` health response | PASS — HTTP 200 |
| 2 | `GET /docs` Swagger UI | PASS — HTTP 200 |
| 3 | `GET /openapi.json` exposes lead and notification routes | PASS — HTTP 200 |
| 4 | `GET /leads?limit=0` rejects invalid pagination | PASS — HTTP 422 |
| 5 | `POST /leads` rejects an unsupported source | PASS — HTTP 422 |
| 6 | Score 0; Disqualified | PASS — factor points `[0, 0, 0, 0, 0]` |
| 7 | Score 20; Disqualified | PASS — factor points `[20, 0, 0, 0, 0]` |
| 8 | Score 40; Nurture | PASS — factor points `[20, 0, 20, 0, 0]` |
| 9 | Score 60; Warm | PASS — factor points `[20, 0, 20, 20, 0]` |
| 10 | Score 80; Hot | PASS — factor points `[20, 0, 20, 20, 20]` |
| 11 | Score 100; Hot with valid email | PASS — factor points `[20, 20, 20, 20, 20]` |
| 12 | Invalid email and phone | PASS — contact factor receives 0 points |
| 13 | Valid phone | PASS — contact factor receives 20 points |
| 14 | Hot lead without consent | PASS — remains `new`, not `qualified` |
| 15 | `GET /leads` list and pagination | PASS — HTTP 200; created records returned |
| 16 | `GET /leads/{id}` detail and persisted factors | PASS — HTTP 200 |
| 17 | `GET /leads/{missing_id}` | PASS — HTTP 404 |
| 18 | `PATCH /leads/{id}` recalculates Warm to Hot | PASS — score changes from 60 to 80 |
| 19 | Updating an already-Hot lead | PASS — no repeat notification |
| 20 | Duplicate submission with matching email | PASS — customer reused; duplicate flagged and not qualified |
| 21 | `GET /notifications` | PASS — alerts correspond to newly Hot leads |
| 22 | Unread notification filter and limit | PASS — HTTP 200; filter and limit applied |
| 23 | `PATCH /notifications/{id}/read` | PASS — read state persists |
| 24 | `PATCH /notifications/{missing_id}/read` | PASS — HTTP 404 |
| 25 | Granting consent to an existing Hot lead | PASS — status becomes `qualified`; no duplicate alert |
| 26 | Restart API and read existing SQLite data | PASS — lead, five factors, five notifications, and read state persisted |

With binary 20-point factors, attainable scores advance in 20-point increments. The tested Nurture and Warm examples are 40 and 60 respectively; scores 30 and 50 are not reachable under the current rules.

## Historical API response evidence

The following response excerpts came from the original manual run before the
versioned contract and API-key protection were added. They are historical and
do not represent the current public `POST /api/v1/leads` response. The current
POST returns only an id; detailed fields are available from the authenticated
CRM `GET /api/v1/leads/{lead_id}` endpoint.

Full-score lead, from an authenticated CRM detail response:

```json
{
  "score": 100,
  "category": "Hot",
  "score_factors": [
    {"factor": "requirement_clarity", "points": 20, "max_points": 20},
    {"factor": "valid_contact", "points": 20, "max_points": 20},
    {"factor": "budget_fit", "points": 20, "max_points": 20},
    {"factor": "timeline", "points": 20, "max_points": 20},
    {"factor": "purchase_intent", "points": 20, "max_points": 20}
  ]
}
```

Duplicate lead, from an authenticated CRM detail response:

```json
{
  "is_duplicate": true,
  "duplicate_of_id": 10,
  "status": "new"
}
```

After restarting the API against the same temporary database, `GET /leads/6` returned HTTP 200 with score 100, category `Hot`, and five persisted factors. `GET /notifications` returned five rows; four remained unread after one was marked read.

## Issues and scope

The initial manual duplicate test exposed that the API bypassed the CRM duplicate service. Lead creation now uses that service and returns `is_duplicate` and `duplicate_of_id`; the retest passed.

No failing cases or blocking issues remain. Invalid contact values are accepted but receive 0 contact points. A Hot lead without consent still generates the configured Hot-category in-app alert, while remaining unqualified. Notifications are in-app only.

The test server and isolated temporary SQLite database were stopped and removed after testing. No screenshots were captured; the API responses above are the verification evidence.

## CRM contract integration follow-up

The original live HTTP checks predate the versioned API contract. The current
routes are under `/api/v1`; the follow-up integration checks exercise those
routes and the common response envelope.

**Validation:** `python -m pytest -q` — 54 passed, 0 failed.

| Follow-up check | Result |
|---|---|
| Flat website form payload at `POST /api/v1/leads` | PASS — maps contact/service fields and returns `success`, `message`, `data`, and `meta` |
| CRM search, category/source filters, duplicate exclusion, sorting and pagination at `GET /api/v1/leads` | PASS — filtered result and `total`/`limit`/`offset` metadata verified |
| Invalid pipeline filter and missing lead errors | PASS — HTTP 422/404 with the common error envelope |
| Disqualified category pipeline mapping | PASS — status remains `disqualified`; pipeline stage is valid `lost` |
| CORS preflight | PASS — configured local origin allowed; unconfigured origin rejected |
| Clearing a scoring input through PATCH | PASS — score and category are recalculated |
| Manual score override and advanced pipeline stage | PASS — rescoring preserves the manual score/category and `won` stage |
| API timestamps, validation envelope, Swagger/OpenAPI | PASS — UTC timezone marker and versioned routes verified |
| CRM/notification API key protection | PASS — missing/wrong keys denied; lead submission remains public; missing server key returns 503 |

Public flat-form submission returns only the new record id:

```json
{
  "success": true,
  "message": "Lead created successfully",
  "data": {"id": 1},
  "meta": null
}
```

The authenticated CRM detail endpoint then returned score `40`, category
`Nurture`, status `new`, and pipeline stage `new` for that synthetic submission.

No pending test failures. The original 26-check manual run remains historical
evidence; the new contract, CRM query, CORS, and pipeline behavior were verified
by the current automated integration suite.

Remaining gaps: the public submission route has no rate limiting or spam
protection; AI/NLP analysis, email or WhatsApp follow-up, and customer CRUD HTTP
endpoints are not implemented. These are product/deployment follow-ups, not
known failing tests.
