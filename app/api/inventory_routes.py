"""耗材资料、出入库与流水接口。"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import admin_user, current_user
from app.db import get_session
from app.models import User
from app.schemas.api import (
    ConsumableIn,
    ConsumableOut,
    ConsumableUpdate,
    MessageOut,
    StockChangeIn,
    TransactionOut,
)
from app.services import consumable_service

router = APIRouter(tags=["耗材库存"])


@router.get("/consumables", response_model=list[ConsumableOut], summary="筛选耗材库存")
def list_consumables(
    q: str = Query(default="", max_length=100),
    low_stock: bool = False,
    include_inactive: bool = False,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    include = include_inactive and user.role == "admin"
    return consumable_service.list_consumables(
        session, q=q, low_stock=low_stock, include_inactive=include
    )


@router.post("/consumables", response_model=ConsumableOut, status_code=201, summary="新增耗材（管理员）")
def create_consumable(
    payload: ConsumableIn,
    actor: User = Depends(admin_user),
    session: Session = Depends(get_session),
):
    return consumable_service.create_consumable(session, actor, payload.model_dump())


@router.patch("/consumables/{consumable_id}", response_model=ConsumableOut, summary="修改耗材资料（管理员）")
def update_consumable(
    consumable_id: int,
    payload: ConsumableUpdate,
    actor: User = Depends(admin_user),
    session: Session = Depends(get_session),
):
    return consumable_service.update_consumable(
        session, actor, consumable_id, payload.model_dump(exclude_unset=True)
    )


@router.delete("/consumables/{consumable_id}", response_model=MessageOut, summary="停用耗材（管理员）")
def deactivate_consumable(
    consumable_id: int,
    actor: User = Depends(admin_user),
    session: Session = Depends(get_session),
):
    consumable_service.set_consumable_active(session, actor, consumable_id, False)
    return {"message": "耗材已停用，历史库存流水仍然保留"}


@router.post("/consumables/{consumable_id}/in", response_model=TransactionOut, summary="耗材入库（管理员）")
def stock_in(
    consumable_id: int,
    payload: StockChangeIn,
    actor: User = Depends(admin_user),
    session: Session = Depends(get_session),
):
    return consumable_service.change_stock(
        session, actor, consumable_id, payload.quantity, "IN", payload.remark
    )


@router.post("/consumables/{consumable_id}/out", response_model=TransactionOut, summary="耗材出库（管理员）")
def stock_out(
    consumable_id: int,
    payload: StockChangeIn,
    actor: User = Depends(admin_user),
    session: Session = Depends(get_session),
):
    return consumable_service.change_stock(
        session, actor, consumable_id, payload.quantity, "OUT", payload.remark
    )


@router.get("/inventory/transactions", response_model=list[TransactionOut], summary="库存流水（管理员）")
def inventory_transactions(
    consumable_id: int | None = Query(default=None, gt=0),
    transaction_type: str = Query(default="", max_length=10),
    limit: int = Query(default=200, ge=1, le=500),
    actor: User = Depends(admin_user),
    session: Session = Depends(get_session),
):
    return consumable_service.list_transactions(
        session, actor, consumable_id=consumable_id,
        transaction_type=transaction_type, limit=limit,
    )
