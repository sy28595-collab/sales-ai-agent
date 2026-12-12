from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.services import lead_management

router = APIRouter(prefix="/api/v1", tags=["CRM"])


@router.get("/leads")
def get_leads(
    status: str | None = None,
    category: str | None = None,
    source: str | None = None,
    pipeline_stage: str | None = None,
    assigned_to: str | None = None,
    search: str | None = None,
    page: int | None = Query(None, ge=1),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db)
):
    from fastapi import HTTPException

    try:
        leads, total = lead_management.list_leads(
            db=db,
            status=status,
            category=category,
            source=source,
            pipeline_stage=pipeline_stage,
            assigned_to=assigned_to,
            search=search,
            include_duplicates=False,
            limit=limit,
            offset=offset,
            page=page
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

    return {
        "total": total,
        "page": page if page is not None else (offset // limit) + 1,
        "limit": limit,
        "leads": [
            lead_management.lead_to_dict(lead)
            for lead in leads
        ]
    }


@router.post("/leads")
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
        return lead_management.lead_to_dict(lead)

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

@router.get("/leads/{lead_id}")
def get_crm_lead(
    lead_id: int,
    db: Session = Depends(get_db)
):
    from fastapi import HTTPException

    try:
        lead = lead_management.get_lead_details(
            db=db,
            lead_id=lead_id
        )
        if not lead:
            raise HTTPException(
                status_code=404,
                detail="Lead not found"
            )
        return lead

    except HTTPException:
        raise

    except (ValueError, LookupError):
        raise HTTPException(
            status_code=404,
            detail="Lead not found"
        )

@router.patch("/leads/{lead_id}/status")
def update_crm_lead_status(
    lead_id: int,
    data: dict,
    db: Session = Depends(get_db)
):
    from fastapi import HTTPException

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
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

@router.post("/leads/{lead_id}/assign")
def assign_crm_lead(
    lead_id: int,
    data: dict,
    db: Session = Depends(get_db)
):
    from fastapi import HTTPException

    try:
        lead = lead_management.assign_lead(
            db=db,
            lead_id=lead_id,
            assigned_to=data.get("assigned_to"),
            assigned_by=data.get("assigned_by"),
            reason=data.get("reason")
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

    return lead_management.lead_to_dict(lead)

@router.post("/leads/{lead_id}/notes")
def add_crm_lead_note(
    lead_id: int,
    data: dict,
    db: Session = Depends(get_db)
):
    from fastapi import HTTPException

    try:
        note = lead_management.add_note(
            db=db,
            lead_id=lead_id,
            content=data.get("content"),
            author=data.get("author")
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

    return lead_management.note_to_dict(note)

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