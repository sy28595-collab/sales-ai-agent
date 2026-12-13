
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.services import lead_management
from backend.services.lead_scoring import calculate_score, apply_score
from backend.security import require_admin_api_key


router = APIRouter(
    prefix="/api/v1",
    tags=["CRM"],
    dependencies=[Depends(require_admin_api_key)]
)


@router.post("/crm/leads")
def create_crm_lead(
    data: dict,
    db: Session = Depends(get_db)
):
    try:
        lead = lead_management.create_lead(
            db=db,
            data=data,
            created_by="crm_dashboard"
        )

        result = calculate_score(lead)
        apply_score(db, lead, result)

        db.commit()
        db.refresh(lead)

        return lead_management.lead_to_dict(lead)

    except ValueError as error:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(error))


@router.patch("/leads/{lead_id}/status")
def update_crm_lead_status(
    lead_id: int,
    data: dict,
    db: Session = Depends(get_db)
):
    try:
        lead = lead_management.update_lead_status(
            db=db,
            lead_id=lead_id,
            status=data.get("status"),
            changed_by=data.get("changed_by"),
            reason=data.get("reason")
        )
        return lead_management.lead_to_dict(lead)

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.post("/leads/{lead_id}/assign")
def assign_crm_lead(
    lead_id: int,
    data: dict,
    db: Session = Depends(get_db)
):
    try:
        lead = lead_management.assign_lead(
            db=db,
            lead_id=lead_id,
            assigned_to=data.get("assigned_to"),
            assigned_by=data.get("assigned_by"),
            reason=data.get("reason")
        )
        return lead_management.lead_to_dict(lead)

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.post("/leads/{lead_id}/notes")
def add_crm_lead_note(
    lead_id: int,
    data: dict,
    db: Session = Depends(get_db)
):
    try:
        note = lead_management.add_note(
            db=db,
            lead_id=lead_id,
            content=data.get("content"),
            author=data.get("author")
        )
        return lead_management.note_to_dict(note)

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))



@router.get("/leads/{lead_id}")
def get_crm_lead_details(
    lead_id: int,
    db: Session = Depends(get_db)
):
    try:
        result = lead_management.get_lead_details(
            db=db,
            lead_id=lead_id
        )

        notes = lead_management.get_notes(
            db=db,
            lead_id=lead_id
        )

        result["notes"] = [
            lead_management.note_to_dict(note)
            for note in notes
        ]

        return result

    except ValueError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error)
        )


@router.get("/dashboard/summary")
def get_crm_dashboard_summary(
    db: Session = Depends(get_db)
):
    return lead_management.get_dashboard_summary(db)


@router.get("/dashboard/reports")
def get_crm_dashboard_reports(
    db: Session = Depends(get_db)
):
    return lead_management.get_dashboard_reports(db)
