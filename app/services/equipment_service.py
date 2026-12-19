"""设备台账查询与管理。"""
from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import (
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)
from app.models import BorrowRequest, Equipment, User
from app.services.audit import write_log


def _require_admin(actor: User) -> None:
    if actor.role != "admin" or not actor.is_active:
        raise PermissionDeniedError("只有启用状态的管理员可以管理设备台账")


def _get_equipment(session: Session, equipment_id: int) -> Equipment:
    equipment = session.get(Equipment, equipment_id)
    if equipment is None:
        raise NotFoundError("设备不存在")
    return equipment


def list_equipment(
    session: Session,
    q: str = "",
    category: str = "",
    only_available: bool = False,
    include_inactive: bool = False,
) -> list[Equipment]:
    """按名称/资产编号、类别、可借状态筛选设备。"""
    stmt = select(Equipment)
    if not include_inactive:
        stmt = stmt.where(Equipment.is_active.is_(True))
    keyword = q.strip()
    if keyword:
        stmt = stmt.where(or_(
            Equipment.name.contains(keyword),
            Equipment.asset_code.contains(keyword),
            Equipment.description.contains(keyword),
        ))
    clean_category = category.strip()
    if clean_category:
        stmt = stmt.where(Equipment.category == clean_category)
    if only_available:
        stmt = stmt.where(
            Equipment.is_active.is_(True),
            Equipment.available_quantity > 0,
        )
    stmt = stmt.order_by(Equipment.is_active.desc(), Equipment.id.desc())
    return list(session.scalars(stmt).all())


def get_equipment(session: Session, equipment_id: int) -> Equipment:
    return _get_equipment(session, equipment_id)


def create_equipment(
    session: Session, actor: User, data: dict
) -> Equipment:
    _require_admin(actor)
    name = str(data.get("name") or "").strip()
    asset_code = str(data.get("asset_code") or "").strip().upper()
    total = int(data.get("total_quantity") or 0)
    if not name:
        raise ValidationError("设备名称不能为空")
    if not asset_code:
        raise ValidationError("资产编号不能为空")
    if total <= 0:
        raise ValidationError("设备总数量必须大于 0")
    duplicate = session.scalar(
        select(Equipment.id).where(Equipment.asset_code == asset_code)
    )
    if duplicate is not None:
        raise ConflictError("资产编号已存在")
    equipment = Equipment(
        name=name,
        asset_code=asset_code,
        category=(data.get("category") or "").strip() or None,
        location=(data.get("location") or "").strip() or None,
        description=(data.get("description") or "").strip() or None,
        total_quantity=total,
        available_quantity=total,
        is_active=True,
    )
    try:
        session.add(equipment)
        session.flush()
        write_log(session, actor.id, "equipment_created", "equipment",
                  equipment.id, f"新增设备 {asset_code}，总数 {total}")
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise ConflictError("资产编号已存在") from exc
    except Exception:
        session.rollback()
        raise
    session.refresh(equipment)
    return equipment


def _borrowed_quantity(session: Session, equipment_id: int) -> int:
    return int(session.scalar(
        select(func.coalesce(func.sum(BorrowRequest.quantity), 0)).where(
            BorrowRequest.equipment_id == equipment_id,
            BorrowRequest.status == "borrowed",
        )
    ) or 0)


def _active_request_count(session: Session, equipment_id: int) -> int:
    return int(session.scalar(
        select(func.count(BorrowRequest.id)).where(
            BorrowRequest.equipment_id == equipment_id,
            BorrowRequest.status.in_(("pending", "approved", "borrowed")),
        )
    ) or 0)


def update_equipment(
    session: Session, actor: User, equipment_id: int, changes: dict
) -> Equipment:
    """修改设备资料或总数量；总数量不能低于当前实际借出的数量。"""
    _require_admin(actor)
    equipment = _get_equipment(session, equipment_id)
    try:
        if "name" in changes:
            name = str(changes["name"] or "").strip()
            if not name:
                raise ValidationError("设备名称不能为空")
            equipment.name = name
        if "asset_code" in changes:
            code = str(changes["asset_code"] or "").strip().upper()
            if not code:
                raise ValidationError("资产编号不能为空")
            duplicate = session.scalar(
                select(Equipment.id).where(
                    Equipment.asset_code == code,
                    Equipment.id != equipment.id,
                )
            )
            if duplicate is not None:
                raise ConflictError("资产编号已存在")
            equipment.asset_code = code
        for field in ("category", "location", "description"):
            if field in changes:
                value = changes[field]
                setattr(equipment, field, (str(value).strip() or None) if value is not None else None)
        if "total_quantity" in changes:
            new_total = int(changes["total_quantity"] or 0)
            if new_total <= 0:
                raise ValidationError("设备总数量必须大于 0")
            borrowed = _borrowed_quantity(session, equipment.id)
            if new_total < borrowed:
                raise ConflictError(f"当前仍有 {borrowed} 台实际借出，总数量不能低于该数量")
            equipment.total_quantity = new_total
            equipment.available_quantity = new_total - borrowed
        if "is_active" in changes:
            new_active = bool(changes["is_active"])
            if not new_active and equipment.is_active:
                if _active_request_count(session, equipment.id) > 0:
                    raise ConflictError("该设备存在待审批、已预留或借出中的记录，暂不能停用")
            equipment.is_active = new_active
        write_log(session, actor.id, "equipment_updated", "equipment",
                  equipment.id, f"修改设备 {equipment.asset_code}")
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise ConflictError("资产编号已存在") from exc
    except Exception:
        session.rollback()
        raise
    session.refresh(equipment)
    return equipment


def set_equipment_active(
    session: Session, actor: User, equipment_id: int, is_active: bool
) -> Equipment:
    return update_equipment(session, actor, equipment_id, {"is_active": is_active})
