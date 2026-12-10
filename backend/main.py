from contextlib import asynccontextmanager

from fastapi import FastAPI, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from backend.database import init_db
from backend.database.connection import get_db
from backend.schemas import LeadRequest

from backend.services.lead_extraction import (
    extract_lead,
    GeminiConfigurationError,
    LeadExtractionError,
)

from backend.services.validation import validate_lead
from backend.services.missing_information import detect_missing_information

from backend.services.lead_management import (
    find_duplicate_lead,
    create_lead,
    lead_to_dict,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Sales AI Agent",
    description="AI Lead Generation, Extraction and Qualification System",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/")
def home():
    return {
        "message": "Sales AI Agent API is running"
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy"
    }


@app.post("/api/v1/leads/extract")
def extract_and_save_lead(
    request: LeadRequest,
    db: Session = Depends(get_db),
):
    try:
        if not request.conversation or not request.conversation.strip():
            return JSONResponse(
                status_code=400,
                content={
                    "success": False,
                    "message": "Conversation cannot be empty",
                    "data": None,
                    "error": {
                        "code": "INVALID_INPUT",
                        "details": "Please provide a valid conversation."
                    }
                },
            )

        # Extract lead using Gemini
        result = extract_lead(request.conversation)
        lead_data = result["lead"]

        # Validate extracted information
        validation_errors = validate_lead(lead_data)
        missing_info = detect_missing_information(lead_data)

        if validation_errors:
            return JSONResponse(
                status_code=422,
                content={
                    "success": False,
                    "message": "Lead validation failed",
                    "data": {
                        "lead": lead_data,
                        "validation_errors": validation_errors,
                        "missing_information": missing_info,
                    },
                    "error": {
                        "code": "VALIDATION_ERROR",
                        "details": validation_errors,
                    },
                },
            )

        # Check duplicate in database
        duplicate_lead = find_duplicate_lead(
            db,
            email=lead_data.get("email"),
            phone=lead_data.get("phone"),
        )

        # Map extraction fields to database fields
        database_data = {
            "name": lead_data.get("name"),
            "email": lead_data.get("email"),
            "phone": lead_data.get("phone"),
            "company": lead_data.get("company"),
            "business_type": lead_data.get("business_type"),
            "source": "chat",
            "consent": False,
            "service_requirement": lead_data.get("requirement"),
            "budget": lead_data.get("budget"),
            "timeline": lead_data.get("timeline"),
            "urgency": lead_data.get("urgency"),
            "purchase_intent": lead_data.get("purchase_intent"),
            "decision_role": lead_data.get("decision_role"),
            "message": request.conversation,
            "missing_fields": missing_info.get("missing_fields", []),
        }

        # Save through Yeshna's database service
        saved_lead = create_lead(
            db,
            database_data,
            created_by="Amisha - Lead Extraction",
        )

        return {
            "success": True,
            "message": "Lead extracted and saved successfully",
            "data": {
                "lead": lead_to_dict(saved_lead),
                "extraction": lead_data,
                "duplicate_check": {
                    "duplicate": duplicate_lead is not None,
                    "duplicate_of_id": (
                        duplicate_lead.id if duplicate_lead else None
                    ),
                    "database_duplicate_flag": saved_lead.is_duplicate,
                },
                "missing_information": missing_info,
            },
            "error": None,
        }

    except GeminiConfigurationError as error:
        return JSONResponse(
            status_code=503,
            content={
                "success": False,
                "message": "Gemini API is not configured",
                "data": None,
                "error": {
                    "code": "GEMINI_CONFIGURATION_ERROR",
                    "details": str(error),
                },
            },
        )

    except LeadExtractionError as error:
        return JSONResponse(
            status_code=502,
            content={
                "success": False,
                "message": "Lead extraction failed",
                "data": None,
                "error": {
                    "code": "EXTRACTION_ERROR",
                    "details": str(error),
                },
            },
        )

    except Exception as error:
        db.rollback()

        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "message": "Lead processing failed",
                "data": None,
                "error": {
                    "code": "INTERNAL_SERVER_ERROR",
                    "details": str(error),
                },
            },
        )