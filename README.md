# Sales AI Agent
### AI Lead Generation & Qualification Agent

An AI-powered system designed to capture, understand, validate, qualify, and manage potential customer leads through an intelligent sales assistant and CRM dashboard.

## Project Overview

The Sales AI Agent automates the lead generation and qualification process. It interacts with potential customers, collects relevant information, extracts structured lead details, evaluates lead quality, and stores qualified leads for further management.

## Technology Stack

| Component | Technology |
|---|---|
| Frontend | HTML, CSS, JavaScript |
| Backend | Python, FastAPI |
| AI Integration | Google Gemini API |
| Database | SQLite |
| API Testing | Postman |
| Version Control | Git & GitHub |
| Frontend Deployment | Vercel |
| Backend Deployment | Render |

## Project Structure

```text
sales-ai-agent/
├── frontend/
│   ├── assets/
│   ├── css/
│   ├── js/
│   └── index.html
├── backend/
│   ├── agent/
│   ├── database/
│   ├── models/
│   ├── routes/
│   ├── services/
│   └── main.py
├── tests/
├── docs/
├── .env.example
├── .gitignore
├── README.md
└── requirements.txt
```

## Team Responsibilities

| Member | Responsibility |
|---|---|
| Saksham | Website UI & Lead Enquiry Form |
| Papiya Dhar | AI Sales Assistant |
| Amisha | Lead Extraction & Data Validation |
| Kamlesh | Lead Scoring, Qualification & Notifications |
| Pooja | CRM Admin Dashboard & Reports |
| Yeshna | Database & Lead Management |
| Sandeep Yadav | Project Coordination & GitHub Management |

## Development Setup

### 1. Clone Repository

```bash
git clone https://github.com/sy28595-collab/sales-ai-agent.git
```

### 2. Open Project Folder

```bash
cd sales-ai-agent
```

### 3. Create Virtual Environment

```bash
python -m venv .venv
```

### 4. Activate Virtual Environment (Windows)

```powershell
.venv\Scripts\Activate.ps1
```

### 5. Install Dependencies

```bash
pip install -r requirements.txt
```

### 6. Configure Environment Variables

Create a `.env` file in the root directory and add:

```env
GEMINI_API_KEY=your_gemini_api_key_here
```

Never upload actual API keys or secrets to GitHub.

### 7. Run Backend

```bash
uvicorn backend.main:app --reload
```

Backend API documentation:

`http://127.0.0.1:8000/docs`

## GitHub Branch Strategy

Each developer must work only on their assigned branch.

| Member | Branch |
|---|---|
| Saksham | feature/website |
| Papiya Dhar | feature/ai-assistant |
| Amisha | feature/lead-extraction |
| Kamlesh | feature/lead-scoring |
| Pooja | feature/crm-dashboard |
| Yeshna | feature/database |

All changes must be submitted through Pull Requests for review before merging into `main`.

## Project Deadline

- First Functional Version: 11 December 2026
- Improvement Phase: 12–13 December 2026

## Important Guidelines

- Follow the assigned project requirements.
- Maintain clean and organized code.
- Test individual modules before integration.
- Never commit directly to `main`.
- Do not share API keys or sensitive credentials.
- Communicate blockers and progress with the team.

---

**Project:** Sales AI Agent  
**Repository:** https://github.com/sy28595-collab/sales-ai-agent