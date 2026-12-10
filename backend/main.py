from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException

from backend.database import init_db
from backend.schemas import LeadRequest
from backend.services.lead_extraction import extract_lead


# Database initialization during application startup
@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


# FastAPI Application
app = FastAPI(
    title="Sales AI Agent",
    description="AI Lead Generation, Extraction and Qualification System",
    version="1.0.0",
    lifespan=lifespan
)


# Temporary storage for extracted leads
leads = []


# Home Route
@app.get("/")
def home():
    return {
        "message": "Sales AI Agent API is running"
    }


# Lead Extraction API
@app.post("/leads")
def create_lead(request: LeadRequest):
    try:
        result = extract_lead(request.conversation, leads)

        if result["status"] == "Valid New Lead":
            leads.append(result["lead"])

        return {
            "message": "Lead processing completed",
            "result": result
        }

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=str(error)
        )


# Get All Leads
@app.get("/leads")
def get_leads():
    return {
        "total_leads": len(leads),
        "leads": leads
    }


# Health Check
@app.get("/health")
def health_check():
    return {
        "status": "healthy"
    }