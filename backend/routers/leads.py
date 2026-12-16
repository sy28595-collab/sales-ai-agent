import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Security, status
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models.constants import LEAD_CATEGORIES, LEAD_SOURCES, LEAD_STATUSES, PIPELINE_STAGES
from backend.schemas import APIResponse, LeadCreate, LeadRead, LeadSubmissionRead, LeadUpdate
from backend.security import require_admin_api_key
from backend.services import lead_management
from backend.services.lead_scoring import apply_score, calculate_score


logger = logging.getLogger(__name__)

router = APIRouter(prefix="/leads", tags=["leads"])


@router.post(
    "",
    response_model=APIResponse[LeadSubmissionRead],
    status_code=status.HTTP_201_CREATED,
)
def create_lead(
    payload: LeadCreate, db: Session = Depends(get_db)
) -> APIResponse[LeadSubmissionRead]:
    lead_data = payload.customer.model_dump()
    lead_data.update(payload.model_dump(exclude={"customer"}))
    lead = lead_management.create_lead(db, lead_data)
    apply_score(db, lead, calculate_score(lead))
    db.commit()
    db.refresh(lead)
    logger.info(
        "Lead created id=%s score=%s category=%s duplicate=%s",
        lead.id,
        lead.score,
        lead.category,
        lead.is_duplicate,
    )
    return APIResponse[LeadSubmissionRead](
        success=True,
        message=(
            "We already have an enquiry with these contact details. Our team will review it and get in touch with you."
            if lead.is_duplicate else "Lead created successfully"
        ),
        data=LeadSubmissionRead(
            id=lead.id,
            is_duplicate=lead.is_duplicate,
            duplicate_of_id=lead.duplicate_of_id,
        ),
    )


@router.get(
    "",
    response_model=APIResponse[list[LeadRead]],
    dependencies=[Security(require_admin_api_key)],
)
def list_leads(
    lead_status: str | None = Query(default=None, alias="status"),
    category: str | None = None,
    source: str | None = None,
    pipeline_stage: str | None = None,
    assigned_to: str | None = None,
    search: str | None = Query(default=None, max_length=200),
    include_duplicates: bool = True,
    sort_by: Literal["created_at", "updated_at", "score"] = "created_at",
    descending: bool = True,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> APIResponse[list[LeadRead]]:

    filters = (
        (lead_status, LEAD_STATUSES, "status"),
        (category, LEAD_CATEGORIES, "category"),
        (source, LEAD_SOURCES, "source"),
        (pipeline_stage, PIPELINE_STAGES, "pipeline stage"),
    )
    for value, allowed_values, field_name in filters:
        if value is not None and value not in allowed_values:
            allowed = ", ".join(allowed_values)
            raise HTTPException(
                status_code=422,
                detail=f"Invalid {field_name} '{value}'. Allowed values: {allowed}",
            )
    try:
        leads, total = lead_management.list_leads(
            db,
            status=lead_status,
            category=category,
            source=source,
            pipeline_stage=pipeline_stage,
            assigned_to=assigned_to,
            search=search,
            include_duplicates=include_duplicates,
            sort_by=sort_by,
            descending=descending,
            limit=limit,
            offset=offset,
        )

        return APIResponse[list[LeadRead]](
            success=True,
            message="Leads retrieved successfully",
            data=leads,
            meta={"total": total, "limit": limit, "offset": offset},
        )

    except Exception:
        import logging
        logging.exception("ERROR IN GET /api/v1/leads")
        raise

@router.get(
    "/{lead_id}",
    response_model=APIResponse[LeadRead],
    dependencies=[Security(require_admin_api_key)],
)
def get_lead(
    lead_id: int, db: Session = Depends(get_db)
) -> APIResponse[LeadRead]:
    try:
        lead = lead_management.get_lead_details(db, lead_id)
    except lead_management.LeadNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Lead not found",
        ) from error

    return APIResponse[LeadRead](
        success=True,
        message="Lead retrieved successfully",
        data=lead,
    )


@router.patch(
    "/{lead_id}",
    response_model=APIResponse[LeadRead],
    dependencies=[Security(require_admin_api_key)],
)
def update_lead(
    lead_id: int, payload: LeadUpdate, db: Session = Depends(get_db)
) -> APIResponse[LeadRead]:
    lead = lead_management.get_lead(db, lead_id)
    if lead is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found")

    previously_hot = lead.category == "Hot"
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
    logger.info("Lead updated id=%s score=%s category=%s", lead.id, lead.score, lead.category)
    return APIResponse[LeadRead](
        success=True,
        message="Lead updated successfully",
        data=lead,
    )
