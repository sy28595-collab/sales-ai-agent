import logging

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models.crm import Notification
from backend.schemas import APIResponse, NotificationRead
from backend.security import require_admin_api_key

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get(
    "",
    response_model=APIResponse[list[NotificationRead]],
    dependencies=[Depends(require_admin_api_key)],
)
def list_notifications(
    unread_only: bool = False,
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
) -> APIResponse[list[NotificationRead]]:
    statement = select(Notification)
    if unread_only:
        statement = statement.where(Notification.is_read.is_(False))
    statement = statement.order_by(Notification.created_at.desc(), Notification.id.desc()).limit(limit)
    notifications = list(db.scalars(statement).all())
    return APIResponse[list[NotificationRead]](
        success=True,
        message="Notifications retrieved successfully",
        data=notifications,
        meta={"limit": limit, "returned": len(notifications)},
    )


@router.patch(
    "/{notification_id}/read",
    response_model=APIResponse[NotificationRead],
    dependencies=[Depends(require_admin_api_key)],
)
def mark_notification_read(
    notification_id: int, db: Session = Depends(get_db)
) -> APIResponse[NotificationRead]:
    notification = db.get(Notification, notification_id)
    if notification is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found"
        )
    notification.is_read = True
    db.commit()
    db.refresh(notification)
    logger.info("Notification marked read id=%s", notification.id)
    return APIResponse[NotificationRead](
        success=True,
        message="Notification marked as read",
        data=notification,
    )
