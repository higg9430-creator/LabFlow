"""设备台账接口。"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import admin_user, current_user
from app.db import get_session
from app.models import User
from app.schemas.api import EquipmentIn, EquipmentOut, EquipmentUpdate, MessageOut
from app.services import equipment_service

router = APIRouter(prefix="/equipment", tags=["设备台账"])


@router.get("", response_model=list[EquipmentOut], summary="筛选设备台账")
def list_equipment(
    q: str = Query(default="", max_length=100),
    category: str = Query(default="", max_length=60),
    only_available: bool = False,
    include_inactive: bool = False,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    include = include_inactive and user.role == "admin"
    return equipment_service.list_equipment(
        session, q=q, category=category,
        only_available=only_available, include_inactive=include,
    )


@router.get("/{equipment_id}", response_model=EquipmentOut, summary="设备详情")
def get_equipment(
    equipment_id: int,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    item = equipment_service.get_equipment(session, equipment_id)
    if not item.is_active and user.role != "admin":
        from app.core.errors import NotFoundError
        raise NotFoundError("设备不存在或已停用")
    return item


@router.post("", response_model=EquipmentOut, status_code=201, summary="新增设备（管理员）")
def create_equipment(
    payload: EquipmentIn,
    actor: User = Depends(admin_user),
    session: Session = Depends(get_session),
):
    return equipment_service.create_equipment(session, actor, payload.model_dump())


@router.patch("/{equipment_id}", response_model=EquipmentOut, summary="修改设备资料（管理员）")
def update_equipment(
    equipment_id: int,
    payload: EquipmentUpdate,
    actor: User = Depends(admin_user),
    session: Session = Depends(get_session),
):
    return equipment_service.update_equipment(
        session, actor, equipment_id, payload.model_dump(exclude_unset=True)
    )


@router.delete("/{equipment_id}", response_model=MessageOut, summary="停用设备（管理员，软删除）")
def deactivate_equipment(
    equipment_id: int,
    actor: User = Depends(admin_user),
    session: Session = Depends(get_session),
):
    equipment_service.set_equipment_active(session, actor, equipment_id, False)
    return {"message": "设备已停用，历史借用记录仍然保留"}
