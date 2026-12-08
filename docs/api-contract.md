# API Integration Contract
**Project:** AI Lead Generation & Qualification Agent  
**Version:** 0.1 – Draft  
**Status:** Pending Team Review

---

## 1. Purpose

This document defines the proposed API communication structure between the frontend, backend, AI assistant, lead management system, and CRM dashboard.

All developers should follow the agreed API request and response formats to ensure smooth integration.

**Important:** Endpoint paths and payloads in this draft must be reviewed by the respective module owners before implementation is considered final.

## 2. Technology Stack

| Component | Technology |
|---|---|
| Frontend | HTML, CSS, JavaScript |
| Backend | Python, FastAPI |
| AI Integration | Gemini API |
| Database | SQLite |
| API Testing | Postman |

## 3. API Base URL

Local development:

```text
http://127.0.0.1:8000
```

Proposed API prefix:

```text
/api/v1
```

## 4. Proposed API Endpoints

### 4.1 Lead Capture – Saksham / Yeshna

**Endpoint:**

```http
POST /api/v1/leads
```

Purpose:
- Receive website enquiry form submissions.
- Validate customer information and consent.
- Create or update the lead record.
- Return a confirmation response.

### 4.2 AI Sales Assistant – Papiya

**Start Conversation**

```http
POST /api/v1/conversations
```

Purpose:
- Start a new customer conversation.
- Create or retrieve a conversation session.

**Send Message**

```http
POST /api/v1/conversations/{session_id}/messages
```

Purpose:
- Receive a customer message.
- Process it through the AI assistant.
- Return the assistant's response.

### 4.3 Lead Extraction – Amisha

**Endpoint:**

```http
POST /api/v1/leads/extract
```

Purpose:
- Extract structured information from conversation data.
- Identify customer requirements, service interest, budget, timeline, urgency, decision role and intent.
- Validate extracted fields before saving.

### 4.4 Lead Scoring – Kamlesh

**Endpoint:**

```http
POST /api/v1/leads/{lead_id}/score
```

Purpose:
- Calculate lead score using documented scoring rules.
- Return factor-wise scores and reasons.
- Classify the lead into the configured category.

The backend must calculate and validate the score. The frontend must not submit a trusted final score.

Proposed example factors:

| Factor | Maximum Score |
|---|---:|
| Requirement Clarity | 20 |
| Valid Contact | 20 |
| Budget Fit | 20 |
| Timeline | 20 |
| Purchase Intent | 20 |
| **Total** | **100** |

Proposed classification thresholds:

| Category | Score |
|---|---:|
| Hot | 80–100 |
| Warm | 50–79 |
| Nurture | 30–49 |
| Disqualified | 0–29 |

These thresholds are configurable and subject to project approval.

### 4.5 Notifications – Kamlesh

**Endpoint:**

```http
GET /api/v1/notifications
```

Purpose:
- Retrieve in-app notifications.
- Display alerts for new high-priority leads.

### 4.6 CRM Dashboard – Pooja

**Get All Leads**

```http
GET /api/v1/leads