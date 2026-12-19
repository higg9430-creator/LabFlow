"""按角色汇总工作台统计。"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import BorrowRequest, Consumable, Equipment, User


def _count(session: Session, stmt) -> int:
    return int(session.scalar(stmt) or 0)


def get_dashboard(session: Session, user: User) -> dict:
    """管理员看全局运行数据，学生只看本人的申请、借出与罚金。"""
    now = datetime.now()
    data: dict = {}
    data["equipment_count"] = _count(
        session, select(func.count(Equipment.id)).where(Equipment.is_active.is_(True))
    )
    data["consumable_count"] = _count(
        session, select(func.count(Consumable.id)).where(Consumable.is_active.is_(True))
    )
    data["low_stock_count"] = _count(
        session,
        select(func.count(Consumable.id)).where(
            Consumable.is_active.is_(True),
            Consumable.current_stock <= Consumable.warning_threshold,
        ),
    )
    data["my_request_count"] = _count(
        session, select(func.count(BorrowRequest.id)).where(BorrowRequest.user_id == user.id)
    )
    for key, status in (
        ("my_pending_count", "pending"),
        ("my_approved_count", "approved"),
        ("my_borrowed_count", "borrowed"),
    ):
        data[key] = _count(
            session,
            select(func.count(BorrowRequest.id)).where(
                BorrowRequest.user_id == user.id,
                BorrowRequest.status == status,
            ),
        )
    data["my_overdue_count"] = _count(
        session,
        select(func.count(BorrowRequest.id)).where(
            BorrowRequest.user_id == user.id,
            BorrowRequest.status == "borrowed",
            BorrowRequest.end_at < now,
        ),
    )
    my_fine = session.scalar(
        select(func.coalesce(func.sum(BorrowRequest.fine_amount), 0)).where(
            BorrowRequest.user_id == user.id
        )
    )
    data["my_total_fine"] = Decimal(str(my_fine or 0)).quantize(Decimal("0.01"))

    if user.role == "admin":
        for key, status in (
            ("pending_count", "pending"),
            ("approved_count", "approved"),
            ("borrowed_count", "borrowed"),
        ):
            data[key] = _count(
                session,
                select(func.count(BorrowRequest.id)).where(BorrowRequest.status == status),
            )
        data["overdue_count"] = _count(
            session,
            select(func.count(BorrowRequest.id)).where(
                BorrowRequest.status == "borrowed",
                BorrowRequest.end_at < now,
            ),
        )
        total_fine = session.scalar(
            select(func.coalesce(func.sum(BorrowRequest.fine_amount), 0))
        )
        data["total_fine"] = Decimal(str(total_fine or 0)).quantize(Decimal("0.01"))
    return data
