from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.schemas import APIResponse
from backend.services.lead_extraction import (
    GeminiConfigurationError,
    LeadExtractionError,
    extract_lead,
)
from backend.services.lead_management import create_lead, lead_to_dict
from backend.services.lead_scoring import apply_score, calculate_score
from backend.services.missing_information import detect_missing_information
from backend.services.validation import validate_lead

router = APIRouter(prefix="/leads", tags=["Lead Extraction"])


class LeadExtractionRequest(BaseModel):
    conversation: str = Field(min_length=1, max_length=10000)
    consent: bool = False

    @field_validator("conversation")
    @classmethod
    def strip_conversation(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Conversation cannot be empty.")
        return value


@router.post("/extract", response_model=APIResponse[dict], status_code=201)
def extract_and_save_lead(
    request: LeadExtractionRequest,
    db: Session = Depends(get_db),
) -> APIResponse[dict]:
    try:
        extraction = extract_lead(request.conversation)
        lead_data = extraction["lead"]
        validation_errors = validate_lead(lead_data)
        missing_info = detect_missing_information(lead_data)

        if validation_errors:
            raise HTTPException(
                status_code=422,
                detail={
                    "message": "Extracted lead contains invalid contact information.",
                    "validation_errors": validation_errors,
                    "missing_information": missing_info,
                },
            )

        database_data = {
            "name": lead_data.get("name"),
            "email": lead_data.get("email"),
            "phone": lead_data.get("phone"),
            "company": lead_data.get("company"),
            "business_type": lead_data.get("business_type"),
            "source": "chat",
            "consent": request.consent,
            "service_requirement": lead_data.get("requirement"),
            "budget": lead_data.get("budget"),
            "timeline": lead_data.get("timeline"),
            "urgency": lead_data.get("urgency"),
            "purchase_intent": lead_data.get("purchase_intent"),
            "decision_role": lead_data.get("decision_role"),
            "message": request.conversation,
            "missing_fields": missing_info["missing_fields"],
        }

        lead = create_lead(
            db,
            database_data,
            created_by="lead_extraction",
        )
        apply_score(db, lead, calculate_score(lead))
        db.commit()
        db.refresh(lead)

        return APIResponse(
            success=True,
            message="Lead extracted and saved successfully.",
            data={
                "lead": lead_to_dict(lead),
                "extraction": lead_data,
                "missing_information": missing_info,
                "duplicate_check": {
                    "duplicate": lead.is_duplicate,
                    "duplicate_of_id": lead.duplicate_of_id,
                },
            },
        )

    except GeminiConfigurationError as exc:
        raise HTTPException(
            status_code=503,
            detail="Gemini API is not configured.",
        ) from exc
    except LeadExtractionError as exc:
        raise HTTPException(
            status_code=502,
            detail="Lead extraction service failed.",
        ) from exc
    except HTTPException:
        db.rollback()
        raise
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Lead processing failed.",
        ) from exc
