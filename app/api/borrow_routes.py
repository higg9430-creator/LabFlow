"""借用申请、审批、借出与归还接口。"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import admin_user, current_user
from app.db import get_session
from app.models import User
from app.schemas.api import BorrowIn, BorrowOut, RejectIn, ReviewIn
from app.services import borrow_service

router = APIRouter(prefix="/borrows", tags=["借用流转"])


@router.get("", response_model=list[BorrowOut], summary="查看借用记录（学生仅本人）")
def list_borrows(
    status: str = Query(default="", max_length=20),
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    return borrow_service.list_borrow_requests(session, user, status)


@router.post("", response_model=BorrowOut, status_code=201, summary="提交借用申请")
def create_borrow(
    payload: BorrowIn,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    return borrow_service.create_borrow_request(
        session, user, payload.equipment_id, payload.quantity,
        payload.start_at, payload.end_at, payload.purpose,
    )


@router.post("/{request_id}/cancel", response_model=BorrowOut, summary="取消待审批申请")
def cancel_borrow(
    request_id: int,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    return borrow_service.cancel_borrow_request(session, user, request_id)


@router.post("/{request_id}/approve", response_model=BorrowOut, summary="审批通过（管理员）")
def approve(
    request_id: int,
    payload: ReviewIn,
    actor: User = Depends(admin_user),
    session: Session = Depends(get_session),
):
    return borrow_service.approve_borrow_request(session, actor, request_id, payload.note)


@router.post("/{request_id}/reject", response_model=BorrowOut, summary="驳回申请（管理员）")
def reject(
    request_id: int,
    payload: RejectIn,
    actor: User = Depends(admin_user),
    session: Session = Depends(get_session),
):
    return borrow_service.reject_borrow_request(session, actor, request_id, payload.reason)


@router.post("/{request_id}/checkout", response_model=BorrowOut, summary="办理实际借出（管理员）")
def checkout(
    request_id: int,
    actor: User = Depends(admin_user),
    session: Session = Depends(get_session),
):
    return borrow_service.mark_borrowed(session, actor, request_id)


@router.post("/{request_id}/return", response_model=BorrowOut, summary="归还设备（本人或管理员）")
def return_borrow(
    request_id: int,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    return borrow_service.return_equipment(session, user, request_id)
