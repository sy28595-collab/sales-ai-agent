from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from backend.database import get_db
from backend.models.customer import Customer
from backend.models.lead import Lead
from backend.schemas import LeadCreate, LeadRead, LeadUpdate
from backend.services.lead_scoring import apply_score, calculate_score

router = APIRouter(prefix="/leads", tags=["leads"])


@router.post("", response_model=LeadRead, status_code=status.HTTP_201_CREATED)
def create_lead(payload: LeadCreate, db: Session = Depends(get_db)) -> Lead:
    customer = Customer(**payload.customer.model_dump())
    lead_data = payload.model_dump(exclude={"customer"})
    lead = Lead(customer=customer, **lead_data)
    db.add(lead)
    db.flush()
    apply_score(db, lead, calculate_score(lead))
    db.commit()
    db.refresh(lead)
    return lead


@router.get("", response_model=list[LeadRead])
def list_leads(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[Lead]:
    statement = (
        select(Lead)
        .options(selectinload(Lead.customer), selectinload(Lead.score_factors))
        .order_by(Lead.created_at.desc(), Lead.id.desc())
        .offset(offset)
        .limit(limit)
    )
    return list(db.scalars(statement).all())


@router.get("/{lead_id}", response_model=LeadRead)
def get_lead(lead_id: int, db: Session = Depends(get_db)) -> Lead:
    statement = (
        select(Lead)
        .options(selectinload(Lead.customer), selectinload(Lead.score_factors))
        .where(Lead.id == lead_id)
    )
    lead = db.scalar(statement)
    if lead is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found")
    return lead


@router.patch("/{lead_id}", response_model=LeadRead)
def update_lead(lead_id: int, payload: LeadUpdate, db: Session = Depends(get_db)) -> Lead:
    lead = db.scalar(
        select(Lead)
        .options(selectinload(Lead.customer), selectinload(Lead.score_factors))
        .where(Lead.id == lead_id)
    )
    if lead is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found")

    previously_hot = lead.category == "hot"
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(lead, field, value)
    apply_score(
        db,
        lead,
        calculate_score(lead),
        previously_hot=previously_hot,
    )
    db.commit()
    db.refresh(lead)
    return lead
