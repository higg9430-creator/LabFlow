"""管理员操作日志接口。"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import admin_user
from app.db import get_session
from app.models import User
from app.schemas.api import LogOut
from app.services.audit import list_logs

router = APIRouter(tags=["审计日志"])


@router.get("/logs", response_model=list[LogOut], summary="查询最近操作日志（管理员）")
def logs(
    action: str = Query(default="", max_length=80),
    limit: int = Query(default=200, ge=1, le=500),
    actor: User = Depends(admin_user),
    session: Session = Depends(get_session),
):
    rows = list_logs(session, action=action, limit=limit)
    return [
        {
            "id": row.id,
            "user_id": row.user_id,
            "action": row.action,
            "target_type": row.target_type,
            "target_id": row.target_id,
            "detail": row.detail,
            "created_at": row.created_at,
            "operator_name": row.user.full_name if row.user else None,
        }
        for row in rows
    ]
