from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.services import lead_management

router = APIRouter(prefix="/api/crm", tags=["CRM"])


@router.get("/leads")
def get_leads(
    status: str = None,
    category: str = None,
    source: str = None,
    search: str = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db)
):
    leads, total = lead_management.list_leads(
        db=db,
        status=status,
        category=category,
        source=source,
        search=search,
        limit=limit,
        offset=offset
    )
    return {
    "total": total,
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
    lead = lead_management.create_lead(
        db=db,
        data=data,
        created_by="crm_dashboard"
    )

    return lead_management.lead_to_dict(lead)