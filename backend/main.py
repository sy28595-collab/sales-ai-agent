from fastapi import FastAPI, HTTPException

from backend.schemas import LeadRequest
from backend.services.lead_extraction import extract_lead

app = FastAPI(
    title="AI Lead Generation Agent",
    description="Module 3 - Lead Extraction and Validation",
    version="1.0.0"
)

leads = []


@app.get("/")
def home():
    return {"message": "AI Lead Generation Agent is running"}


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
        raise HTTPException(status_code=500, detail=str(error))


@app.get("/leads")
def get_leads():
    return {
        "total_leads": len(leads),
        "leads": leads
    }


@app.get("/health")
def health_check():
    return {"status": "healthy"}