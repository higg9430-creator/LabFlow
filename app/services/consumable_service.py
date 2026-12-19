"""耗材资料、库存变更和库存流水。"""
from __future__ import annotations

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.errors import (
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)
from app.models import Consumable, InventoryTransaction, User
from app.services.audit import write_log


def _require_admin(actor: User) -> None:
    if actor.role != "admin" or not actor.is_active:
        raise PermissionDeniedError("只有启用状态的管理员可以管理耗材库存")


def _get_consumable(session: Session, consumable_id: int) -> Consumable:
    item = session.get(Consumable, consumable_id)
    if item is None:
        raise NotFoundError("耗材不存在")
    return item


def list_consumables(
    session: Session,
    q: str = "",
    low_stock: bool = False,
    include_inactive: bool = False,
) -> list[Consumable]:
    stmt = select(Consumable)
    if not include_inactive:
        stmt = stmt.where(Consumable.is_active.is_(True))
    keyword = q.strip()
    if keyword:
        stmt = stmt.where(or_(
            Consumable.name.contains(keyword),
            Consumable.location.contains(keyword),
        ))
    if low_stock:
        stmt = stmt.where(
            Consumable.is_active.is_(True),
            Consumable.current_stock <= Consumable.warning_threshold,
        )
    return list(session.scalars(
        stmt.order_by(Consumable.is_active.desc(), Consumable.id)
    ).all())


def get_consumable(session: Session, consumable_id: int) -> Consumable:
    return _get_consumable(session, consumable_id)


def create_consumable(session: Session, actor: User, data: dict) -> Consumable:
    _require_admin(actor)
    name = str(data.get("name") or "").strip()
    unit = str(data.get("unit") or "").strip()
    stock = int(data.get("current_stock") or 0)
    threshold = int(data.get("warning_threshold") or 0)
    if not name or not unit:
        raise ValidationError("耗材名称和计量单位不能为空")
    if stock < 0 or threshold < 0:
        raise ValidationError("库存和预警阈值不能为负数")
    item = Consumable(
        name=name,
        unit=unit,
        current_stock=stock,
        warning_threshold=threshold,
        location=(data.get("location") or "").strip() or None,
        is_active=True,
    )
    try:
        session.add(item)
        session.flush()
        if stock > 0:
            session.add(InventoryTransaction(
                consumable_id=item.id,
                operator_id=actor.id,
                transaction_type="IN",
                quantity=stock,
                stock_before=0,
                stock_after=stock,
                remark="新建耗材初始库存",
            ))
        write_log(session, actor.id, "consumable_created", "consumable",
                  item.id, f"新增耗材 {name}，初始库存 {stock}{unit}")
        session.commit()
    except Exception:
        session.rollback()
        raise
    session.refresh(item)
    return item


def update_consumable(
    session: Session, actor: User, consumable_id: int, changes: dict
) -> Consumable:
    """修改资料与预警阈值；库存数量只能通过入库/出库变动并留下流水。"""
    _require_admin(actor)
    item = _get_consumable(session, consumable_id)
    try:
        for field in ("name", "unit"):
            if field in changes:
                value = str(changes[field] or "").strip()
                if not value:
                    raise ValidationError("耗材名称和计量单位不能为空")
                setattr(item, field, value)
        if "warning_threshold" in changes:
            threshold = int(changes["warning_threshold"] if changes["warning_threshold"] is not None else -1)
            if threshold < 0:
                raise ValidationError("预警阈值不能为负数")
            item.warning_threshold = threshold
        if "location" in changes:
            value = changes["location"]
            item.location = (str(value).strip() or None) if value is not None else None
        if "is_active" in changes:
            item.is_active = bool(changes["is_active"])
        write_log(session, actor.id, "consumable_updated", "consumable",
                  item.id, f"修改耗材资料：{item.name}")
        session.commit()
    except Exception:
        session.rollback()
        raise
    session.refresh(item)
    return item


def set_consumable_active(
    session: Session, actor: User, consumable_id: int, is_active: bool
) -> Consumable:
    return update_consumable(session, actor, consumable_id, {"is_active": is_active})


def change_stock(
    session: Session,
    actor: User,
    consumable_id: int,
    quantity: int,
    kind: str,
    remark: str = "",
) -> InventoryTransaction:
    """入库或出库：库存修改、流水和审计日志在同一事务提交。"""
    _require_admin(actor)
    if kind not in ("IN", "OUT"):
        raise ValidationError("库存变动类型只能是 IN 或 OUT")
    if quantity <= 0:
        raise ValidationError("库存变动数量必须大于 0")
    try:
        item = _get_consumable(session, consumable_id)
        if not item.is_active:
            raise ConflictError("耗材已停用，不能继续出入库")
        before = item.current_stock
        after = before + quantity if kind == "IN" else before - quantity
        if after < 0:
            raise ConflictError(f"库存不足：当前仅剩 {before} {item.unit}，无法出库 {quantity}")
        item.current_stock = after
        transaction = InventoryTransaction(
            consumable_id=item.id,
            operator_id=actor.id,
            transaction_type=kind,
            quantity=quantity,
            stock_before=before,
            stock_after=after,
            remark=remark.strip() or None,
        )
        session.add(transaction)
        action = "stock_in" if kind == "IN" else "stock_out"
        label = "入库" if kind == "IN" else "出库"
        write_log(session, actor.id, action, "consumable", item.id,
                  f"{item.name} {label} {quantity}{item.unit}：{before} → {after}；{remark.strip()}")
        session.commit()
    except Exception:
        session.rollback()
        raise
    session.refresh(transaction)
    return transaction


def list_transactions(
    session: Session,
    actor: User,
    consumable_id: int | None = None,
    transaction_type: str = "",
    limit: int = 200,
) -> list[dict]:
    """管理员查询库存流水，附带耗材名称和操作人显示名。"""
    _require_admin(actor)
    safe_limit = max(1, min(int(limit), 500))
    stmt = (
        select(InventoryTransaction, Consumable.name, User.full_name, User.username)
        .join(Consumable, InventoryTransaction.consumable_id == Consumable.id)
        .join(User, InventoryTransaction.operator_id == User.id)
    )
    if consumable_id is not None:
        stmt = stmt.where(InventoryTransaction.consumable_id == consumable_id)
    kind = transaction_type.strip().upper()
    if kind in ("IN", "OUT"):
        stmt = stmt.where(InventoryTransaction.transaction_type == kind)
    rows = session.execute(
        stmt.order_by(InventoryTransaction.id.desc()).limit(safe_limit)
    ).all()
    return [
        {
            "id": tx.id,
            "consumable_id": tx.consumable_id,
            "operator_id": tx.operator_id,
            "transaction_type": tx.transaction_type,
            "quantity": tx.quantity,
            "stock_before": tx.stock_before,
            "stock_after": tx.stock_after,
            "remark": tx.remark,
            "created_at": tx.created_at,
            "consumable_name": consumable_name,
            "operator_name": full_name or username,
        }
        for tx, consumable_name, full_name, username in rows
    ]
