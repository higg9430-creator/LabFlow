"""LabFlow 三个核心业务模块。

约定：
1. 借用时间采用左闭右开区间 [start_at, end_at)。
2. pending、approved、borrowed 状态会占用设备时间容量。
3. equipment.total_quantity 表示设备总量；available_quantity 表示当前未实际借出的数量。
4. 审批通过只预留时间段；办理借出时才扣减 available_quantity；归还时恢复。
5. 服务函数自行提交事务，失败时回滚并抛出明确的业务异常。
"""
from __future__ import annotations

from datetime import datetime, date
from decimal import Decimal, ROUND_HALF_UP
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.models import BorrowRequest, Equipment, OperationLog, User
from app.core.errors import (
    BusinessError,
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)
from app.services.audit import write_log

ACTIVE_STATUSES = ("pending", "approved", "borrowed")
DAILY_FINE = Decimal("5.00")


def list_borrow_requests(
    session: Session, actor: User, status: str = ""
) -> list[BorrowRequest]:
    """管理员看全部记录，学生只能看到自己的记录，可按状态筛选。"""
    stmt = select(BorrowRequest)
    if actor.role != "admin":
        stmt = stmt.where(BorrowRequest.user_id == actor.id)
    allowed = {"pending", "approved", "rejected", "borrowed", "returned", "cancelled"}
    if status in allowed:
        stmt = stmt.where(BorrowRequest.status == status)
    return list(session.scalars(stmt.order_by(BorrowRequest.id.desc())).all())


def _log(session: Session, user_id: int, action: str, target_type: str,
         target_id: int, detail: str = "") -> None:
    write_log(session, user_id, action, target_type, target_id, detail)


def _check_admin(actor: User) -> None:
    if actor.role != "admin" or not actor.is_active:
        raise PermissionDeniedError("只有启用状态的管理员可以执行此操作")


def _get_equipment(session: Session, equipment_id: int) -> Equipment:
    equipment = session.get(Equipment, equipment_id)
    if equipment is None:
        raise NotFoundError("设备不存在")
    if not equipment.is_active:
        raise ValidationError("设备已停用，暂不可借")
    return equipment


def _overlapping_reserved_quantity(
    session: Session, equipment_id: int, start_at: datetime,
    end_at: datetime, exclude_request_id: int | None = None
) -> int:
    """计算同设备、时间重叠且处于占用状态的申请数量总和。"""
    stmt = select(func.coalesce(func.sum(BorrowRequest.quantity), 0)).where(
        BorrowRequest.equipment_id == equipment_id,
        BorrowRequest.status.in_(ACTIVE_STATUSES),
        BorrowRequest.start_at < end_at,
        BorrowRequest.end_at > start_at,
    )
    if exclude_request_id is not None:
        stmt = stmt.where(BorrowRequest.id != exclude_request_id)
    return int(session.scalar(stmt) or 0)


def has_time_conflict(
    session: Session, equipment_id: int, start_at: datetime,
    end_at: datetime, quantity: int = 1,
    exclude_request_id: int | None = None
) -> bool:
    """判断重叠申请数量加本次申请是否超过设备总量。"""
    equipment = _get_equipment(session, equipment_id)
    reserved = _overlapping_reserved_quantity(
        session, equipment_id, start_at, end_at, exclude_request_id
    )
    return reserved + quantity > equipment.total_quantity


def create_borrow_request(
    session: Session, applicant: User, equipment_id: int, quantity: int,
    start_at: datetime, end_at: datetime, purpose: str = ""
) -> BorrowRequest:
    """核心模块一：校验并创建待审批借用申请。"""
    try:
        if not applicant.is_active:
            raise PermissionDeniedError("账号已停用")
        if applicant.role != "student":
            raise PermissionDeniedError("只有普通用户可以提交借用申请")
        if quantity <= 0:
            raise ValidationError("申请数量必须大于 0")
        if start_at >= end_at:
            raise ValidationError("借用开始时间必须早于结束时间")
        equipment = _get_equipment(session, equipment_id)
        if quantity > equipment.total_quantity:
            raise ValidationError("申请数量超过设备总数量")
        if has_time_conflict(session, equipment_id, start_at, end_at, quantity):
            raise ConflictError("该时间段设备可用数量不足，存在借用冲突")

        request = BorrowRequest(
            user_id=applicant.id, equipment_id=equipment.id, quantity=quantity,
            start_at=start_at, end_at=end_at, status="pending",
            purpose=(purpose.strip() or None),
            review_note=None,
            overdue_days=0, fine_amount=Decimal("0.00")
        )
        session.add(request)
        session.flush()
        _log(session, applicant.id, "borrow_request_created",
             "borrow_request", request.id, f"提交设备 {equipment.asset_code} 借用申请")
        session.commit()
        session.refresh(request)
        return request
    except Exception:
        session.rollback()
        raise


def cancel_borrow_request(
    session: Session, actor: User, request_id: int
) -> BorrowRequest:
    """申请人取消尚未审批的申请；取消后不再占用该时间段的容量。"""
    try:
        request = session.get(BorrowRequest, request_id)
        if request is None:
            raise NotFoundError("借用申请不存在")
        if not actor.is_active:
            raise PermissionDeniedError("账号已停用")
        if actor.role != "admin" and actor.id != request.user_id:
            raise PermissionDeniedError("只能取消自己的借用申请")
        if request.status != "pending":
            raise ConflictError("只有待审批申请可以取消")
        request.status = "cancelled"
        _log(session, actor.id, "borrow_request_cancelled",
             "borrow_request", request.id, "申请人取消待审批申请")
        session.commit()
        session.refresh(request)
        return request
    except Exception:
        session.rollback()
        raise


def approve_borrow_request(
    session: Session, actor: User, request_id: int, review_note: str = ""
) -> BorrowRequest:
    """核心模块二：管理员审批，并在审批瞬间再次检查时间容量。"""
    try:
        _check_admin(actor)
        request = session.get(BorrowRequest, request_id)
        if request is None:
            raise NotFoundError("借用申请不存在")
        if request.status != "pending":
            raise ConflictError("只有待审批申请可以审批")
        equipment = _get_equipment(session, request.equipment_id)

        if has_time_conflict(
            session, request.equipment_id, request.start_at, request.end_at,
            request.quantity, exclude_request_id=request.id
        ):
            raise ConflictError("审批复核失败：该时间段设备容量已被其他申请占用")

        request.status = "approved"
        request.reviewer_id = actor.id
        request.reviewed_at = datetime.now()
        request.review_note = review_note.strip() or "审批通过"
        _log(session, actor.id, "borrow_request_approved",
             "borrow_request", request.id, f"审批通过：{equipment.asset_code}")
        session.commit()
        session.refresh(request)
        return request
    except Exception:
        session.rollback()
        raise


def reject_borrow_request(
    session: Session, actor: User, request_id: int, reason: str
) -> BorrowRequest:
    """管理员驳回申请；必须填写原因，且仅能处理 pending。"""
    try:
        _check_admin(actor)
        request = session.get(BorrowRequest, request_id)
        if request is None:
            raise NotFoundError("借用申请不存在")
        if request.status != "pending":
            raise ConflictError("只有待审批申请可以驳回")
        if not reason or not reason.strip():
            raise ValidationError("驳回原因不能为空")
        request.status = "rejected"
        request.reviewer_id = actor.id
        request.reviewed_at = datetime.now()
        request.review_note = reason.strip()
        _log(session, actor.id, "borrow_request_rejected",
             "borrow_request", request.id, reason.strip())
        session.commit()
        session.refresh(request)
        return request
    except Exception:
        session.rollback()
        raise


def mark_borrowed(
    session: Session, actor: User, request_id: int
) -> BorrowRequest:
    """审批通过后实际办理借出，扣减可用数量。"""
    try:
        _check_admin(actor)
        request = session.get(BorrowRequest, request_id)
        if request is None:
            raise NotFoundError("借用申请不存在")
        if request.status != "approved":
            raise ConflictError("只有审批通过的申请可以办理借出")
        equipment = _get_equipment(session, request.equipment_id)
        if equipment.available_quantity < request.quantity:
            raise ConflictError("设备当前可用数量不足，无法办理借出")
        equipment.available_quantity -= request.quantity
        request.status = "borrowed"
        _log(session, actor.id, "equipment_checked_out",
             "borrow_request", request.id, f"借出数量：{request.quantity}")
        session.commit()
        session.refresh(request)
        return request
    except Exception:
        session.rollback()
        raise


def calculate_overdue(returned_at: datetime, due_at: datetime) -> tuple[int, Decimal]:
    """按自然日计算超期；未超期为 0，每日 5 元。"""
    overdue_days = max(0, (returned_at.date() - due_at.date()).days)
    fine = (DAILY_FINE * overdue_days).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return overdue_days, fine


def return_equipment(
    session: Session, actor: User, request_id: int,
    returned_at: datetime | None = None
) -> BorrowRequest:
    """核心模块三：归还校验、罚金计算、数量恢复和日志同事务提交。"""
    try:
        request = session.get(BorrowRequest, request_id)
        if request is None:
            raise NotFoundError("借用申请不存在")
        if not actor.is_active:
            raise PermissionDeniedError("账号已停用")
        if actor.role != "admin" and actor.id != request.user_id:
            raise PermissionDeniedError("只能归还自己的借用记录")
        if request.status != "borrowed":
            raise ConflictError("只有借出中的设备可以归还")

        equipment = session.get(Equipment, request.equipment_id)
        if equipment is None:
            raise NotFoundError("关联设备不存在")
        actual_return = returned_at or datetime.now()
        if actual_return < request.start_at:
            raise ValidationError("实际归还时间不能早于借用开始时间")

        overdue_days, fine_amount = calculate_overdue(actual_return, request.end_at)
        if equipment.available_quantity + request.quantity > equipment.total_quantity:
            raise ConflictError("归还后可用数量将超过设备总数量，请检查库存数据")

        equipment.available_quantity += request.quantity
        request.status = "returned"
        request.returned_at = actual_return
        request.overdue_days = overdue_days
        request.fine_amount = fine_amount
        _log(session, actor.id, "equipment_returned",
             "borrow_request", request.id,
             f"归还数量：{request.quantity}；超期：{overdue_days} 天；罚金：{fine_amount}")
        session.commit()
        session.refresh(request)
        return request
    except Exception:
        session.rollback()
        raise
