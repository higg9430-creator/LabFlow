"""工作台统计接口。"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.db import get_session
from app.models import User
from app.schemas.api import DashboardOut
from app.services.dashboard_service import get_dashboard

router = APIRouter(prefix="/dashboard", tags=["统计看板"])


@router.get("", response_model=DashboardOut, summary="当前角色可见的统计")
def dashboard(user: User = Depends(current_user), session: Session = Depends(get_session)):
    return get_dashboard(session, user)
