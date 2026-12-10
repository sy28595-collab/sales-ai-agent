# API Integration Contract
**Project:** AI Lead Generation & Qualification Agent  
**Version:** 1.0 – Updated Draft  
**Status:** Pending Team Approval

---

## 1. Purpose

This document defines the common API communication structure between the frontend, backend, AI Assistant, Lead Management System and CRM Dashboard.

All developers must follow this contract to ensure consistent API integration, database compatibility and smooth communication between modules.

No developer should independently change shared API endpoints, request formats, response structures or database field names without prior coordination and approval.

## 2. Technology Stack

| Component | Technology |
|---|---|
| Frontend | HTML, CSS, JavaScript |
| Backend | Python, FastAPI |
| AI Integration | Gemini API |
| Database | SQLite |
| API Testing | Swagger / Postman |
| Deployment | Render / Vercel |

## 3. API Base URL

Local development:

`http://127.0.0.1:8000`

Common API prefix:

`/api/v1`

All API endpoints must use this prefix.

---

## 4. Common API Response Format

All API endpoints should follow a consistent response structure.

### Success Response

```json
{
  "success": true,
  "message": "Operation completed successfully",
  "data": {},
  "error": null
}
```

### Error Response

```json
{
  "success": false,
  "message": "Request failed",
  "data": null,
  "error": {
    "code": "VALIDATION_ERROR",
    "details": "Invalid input provided"
  }
}
```

Use appropriate HTTP status codes:

- 200 – Successful request
- 201 – Resource created
- 400 – Invalid request
- 404 – Resource not found
- 409 – Duplicate or conflicting resource
- 422 – Validation error
- 500 – Internal server error

---

## 5. API Endpoints

### 5.1 Lead Capture – Saksham / Yeshna

**Create Lead**

`POST /api/v1/leads`

Purpose:
- Receive website enquiry form submissions.
- Validate customer information.
- Check consent.
- Identify duplicate customer information.
- Create or update lead records according to approved duplicate-handling rules.

**Get All Leads**

`GET /api/v1/leads`

Purpose:
- Retrieve leads for the CRM dashboard.
- Support pagination, search and filtering.

Proposed query parameters:
- `page`
- `limit`
- `search`
- `category`
- `status`
- `pipeline_stage`
- `assigned_to`

**Get Lead Details**

`GET /api/v1/leads/{lead_id}`

Purpose:
- Retrieve complete information about an individual lead.

---

### 5.2 AI Sales Assistant – Papiya

**Start Conversation**

`POST /api/v1/conversations`

Purpose:
- Create a new conversation.
- Generate a unique session ID.
- Associate the conversation with a customer when available.

**Send Message**

`POST /api/v1/conversations/{session_id}/messages`

Purpose:
- Receive customer messages.
- Process messages through the Gemini-powered AI assistant.
- Return the assistant's response.
- Maintain conversation context.

**Get Conversation History**

`GET /api/v1/conversations/{session_id}/messages`

Purpose:
- Retrieve previous messages.
- Maintain conversation continuity.

The AI assistant must not invent company services, pricing or business commitments.

---

### 5.3 Lead Extraction – Amisha

**Extract Lead Information**

`POST /api/v1/leads/extract`

Purpose:
- Extract structured information from conversation data.
- Identify customer requirements.
- Identify service interest.
- Extract budget and timeline.
- Identify urgency, decision-making role and purchase intent.
- Validate extracted information.
- Identify missing information and duplicate records.

Extraction and validation must follow the existing database structure.

---

### 5.4 Lead Scoring and Qualification – Kamlesh

**Calculate Lead Score**

`POST /api/v1/leads/{lead_id}/score`

Purpose:
- Calculate lead score.
- Return factor-wise scoring details.
- Classify the lead.
- Update the corresponding lead record.

The backend must calculate and validate scores. The frontend must not submit a trusted final score.

**Proposed Five-Factor Scoring System**

| Factor | Maximum Score |
|---|---:|
| Requirement Clarity | 20 |
| Valid Contact | 20 |
| Budget Fit | 20 |
| Timeline | 20 |
| Purchase Intent | 20 |
| **Total** | **100** |

**Proposed Lead Classification**

| Category | Score |
|---|---:|
| Hot | 80–100 |
| Warm | 50–79 |
| Nurture | 30–49 |
| Disqualified | 0–29 |

Qualification must consider:
- Lead score.
- Customer consent.
- Duplicate status.
- Contact validation.

These scoring factors and thresholds must be approved by the team before being treated as final business rules.

**Important:** Lead category and pipeline stage are separate fields.

Lead categories:
- Hot
- Warm
- Nurture
- Disqualified

Pipeline stages must follow the database-defined values:
- new
- contacted
- qualified
- proposal
- negotiation
- won
- lost

Do not use `Disqualified` as a pipeline stage unless the database schema is formally updated and approved.

---

### 5.5 Notifications – Kamlesh

**Get Notifications**

`GET /api/v1/notifications`

Purpose:
- Retrieve in-app notifications.
- Display alerts for newly created Hot leads.
- Support unread notification tracking.

**Mark Notification as Read**

`PATCH /api/v1/notifications/{notification_id}/read`

Purpose:
- Update notification read status.

Notifications must be stored and retrieved through the database.

---

### 5.6 CRM Dashboard – Pooja

**Get Dashboard Summary**

`GET /api/v1/dashboard/summary`

Purpose:
- Retrieve total leads.
- Retrieve category-wise lead counts.
- Retrieve status-wise lead counts.
- Display dashboard statistics.

**Update Lead Status**

`PATCH /api/v1/leads/{lead_id}/status`

Purpose:
- Update lead status.
- Validate allowed status values.

**Assign Lead**

`POST /api/v1/leads/{lead_id}/assign`

Purpose:
- Assign a lead to a team member.

**Add Lead Notes**

`POST /api/v1/leads/{lead_id}/notes`

Purpose:
- Add internal notes to a lead.

**Reports**

`GET /api/v1/dashboard/reports`

Purpose:
- Retrieve lead reports and summary information.
- Support category-wise and status-wise reporting.

CRM functionality must use actual backend and database records. Hardcoded sample data must not be used in the final integrated dashboard.

---

## 6. Database Integration Rules

All modules must use the existing shared database architecture.

Mandatory rules:

1. Do not create duplicate database connection systems.
2. Reuse existing database models and services wherever applicable.
3. Follow existing field names and relationships.
4. Validate required fields before saving.
5. Maintain foreign key relationships.
6. Ensure lead and conversation data persist after application restart.
7. Follow the approved duplicate-handling logic.
8. Keep lead category and pipeline stage separate.

Any database schema change must be coordinated with Yeshna and approved before implementation.

---

## 7. Frontend and Backend Integration

1. Frontend modules must communicate with the backend through the defined API endpoints.
2. API URLs must be configurable for local and production environments.
3. CORS must allow the approved frontend origin.
4. Frontend must handle loading, success and error responses.
5. No hardcoded production data should be used.
6. Sensitive API keys must remain in backend environment variables.
7. The Gemini API key must never be exposed in frontend JavaScript.

---

## 8. Error Handling and Validation

Every module must implement appropriate validation and error handling.

Examples:
- Empty required fields.
- Invalid email addresses.
- Invalid phone numbers.
- Missing customer consent.
- Invalid lead IDs.
- Non-existent conversation sessions.
- Duplicate lead submissions.
- Database connection errors.
- AI API timeout or failure.

Errors must return a consistent response structure.

---

## 9. Testing and Integration Requirements

Every developer must perform individual module testing before submitting a Pull Request.

Mandatory testing:

1. API endpoint testing through Swagger or Postman.
2. Request and response format validation.
3. Database integration testing.
4. Invalid and missing input testing.
5. Error handling testing.
6. Regression testing for existing functionality.

### Integrated Testing

Before final integration, the following flows must be tested:

**Flow 1: Website Lead Capture**

Website Form → Lead API → Database → Lead Record

**Flow 2: AI Conversation**

Customer → AI Assistant → Gemini API → Conversation History → Database

**Flow 3: Lead Extraction and Scoring**

Conversation → Lead Extraction → Validation → Lead Scoring → Qualification → Database

**Flow 4: Notification**

Hot Lead → Notification Generation → Database → CRM Notification Display

**Flow 5: CRM Dashboard**

Database → Lead APIs → Search and Filters → Dashboard → Lead Management

All integrated flows must be tested before final deployment.

---

## 10. GitHub Development and PR Rules

All developers must follow these rules:

1. Work only on your assigned branch.
2. Before development, update your branch with the latest main branch.
3. Follow this API contract.
4. Coordinate before modifying shared files or APIs.
5. Do not overwrite another member's implementation.
6. Test changes before pushing.
7. Resolve merge conflicts before requesting PR approval.
8. Update the existing PR when making requested changes.
9. Share testing results and merge conflict status in the group.

### Commands to Update Your Assigned Branch

```bash
git switch main
git pull origin main
git switch YOUR-ASSIGNED-BRANCH
git merge main
git push origin YOUR-ASSIGNED-BRANCH
```

Replace `YOUR-ASSIGNED-BRANCH` with your actual branch name.

---

## 11. Module Responsibilities

| Member | Responsibility |
|---|---|
| Saksham | Main Website UI and Lead Capture |
| Papiya | AI Assistant UI, Gemini Integration and Conversations |
| Amisha | Lead Extraction and Validation |
| Kamlesh | Lead Scoring, Qualification and Notifications |
| Pooja | CRM Dashboard, Lead Management and Reports |
| Yeshna | Database Models, Database Management and Testing |
| Sandeep | Team Coordination, API Contract, Code Review and Integration |

---

## 12. Final Approval

This document serves as the common API integration reference for the project.

Any proposed changes to endpoints, payloads, database fields or business rules must be discussed and approved before implementation.

All module owners must review their respective sections and confirm compatibility.

**No module will be considered integration-ready until its implementation follows the approved API contract and passes the required tests.**