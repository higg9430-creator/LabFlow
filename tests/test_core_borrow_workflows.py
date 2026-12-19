from datetime import datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models import Base, User, Equipment
from app.services.borrow_service import (
    create_borrow_request, approve_borrow_request, mark_borrowed,
    return_equipment, calculate_overdue, has_time_conflict, cancel_borrow_request,
    ConflictError, PermissionDeniedError, ValidationError,
)


@pytest.fixture()
def ctx(tmp_path):
    db = tmp_path / "test.db"
    engine = create_engine(f"sqlite:///{db}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    with Session() as s:
        admin = User(username="admin", password_hash="x", full_name="管理员", role="admin")
        student = User(username="student", password_hash="x", full_name="学生", role="student")
        other = User(username="other", password_hash="x", full_name="其他学生", role="student")
        equipment = Equipment(name="示波器", asset_code="EQ-001", total_quantity=2,
                              available_quantity=2, is_active=True)
        s.add_all([admin, student, other, equipment])
        s.commit()
        yield s, admin, student, other, equipment
    engine.dispose()


def times(day=1):
    start = datetime(2030, 1, day, 9, 0)
    return start, start + timedelta(hours=2)


def test_create_request_success(ctx):
    s, admin, student, other, eq = ctx
    start, end = times()
    req = create_borrow_request(s, student, eq.id, 1, start, end, "课程实验")
    assert req.status == "pending"
    assert req.quantity == 1
    assert req.purpose == "课程实验"
    assert req.review_note is None


def test_invalid_time_rejected(ctx):
    s, admin, student, other, eq = ctx
    start, end = times()
    with pytest.raises(ValidationError):
        create_borrow_request(s, student, eq.id, 1, end, start)


def test_overlap_within_capacity_allowed(ctx):
    s, admin, student, other, eq = ctx
    start, end = times()
    create_borrow_request(s, student, eq.id, 1, start, end)
    second = create_borrow_request(s, other, eq.id, 1, start, end)
    assert second.status == "pending"


def test_overlap_exceeding_capacity_rejected(ctx):
    s, admin, student, other, eq = ctx
    start, end = times()
    create_borrow_request(s, student, eq.id, 2, start, end)
    with pytest.raises(ConflictError):
        create_borrow_request(s, other, eq.id, 1, start, end)


def test_adjacent_periods_allowed(ctx):
    s, admin, student, other, eq = ctx
    start, end = times()
    create_borrow_request(s, student, eq.id, 2, start, end)
    next_start = end
    create_borrow_request(s, other, eq.id, 2, next_start, next_start + timedelta(hours=1))


def test_admin_approval_success(ctx):
    s, admin, student, other, eq = ctx
    start, end = times()
    req = create_borrow_request(s, student, eq.id, 1, start, end)
    approved = approve_borrow_request(s, admin, req.id, "同意")
    assert approved.status == "approved"
    assert approved.reviewer_id == admin.id


def test_student_cannot_approve(ctx):
    s, admin, student, other, eq = ctx
    start, end = times()
    req = create_borrow_request(s, student, eq.id, 1, start, end)
    with pytest.raises(PermissionDeniedError):
        approve_borrow_request(s, student, req.id)


def test_approval_rechecks_conflict(ctx):
    s, admin, student, other, eq = ctx
    start, end = times()
    req = create_borrow_request(s, student, eq.id, 1, start, end)
    # 模拟申请创建后，系统中出现另一条已批准的占用记录
    from app.models import BorrowRequest
    s.add(BorrowRequest(user_id=other.id, equipment_id=eq.id, quantity=2,
                        start_at=start, end_at=end, status="approved"))
    s.commit()
    with pytest.raises(ConflictError):
        approve_borrow_request(s, admin, req.id)


def test_double_approval_rejected(ctx):
    s, admin, student, other, eq = ctx
    start, end = times()
    req = create_borrow_request(s, student, eq.id, 1, start, end)
    approve_borrow_request(s, admin, req.id)
    with pytest.raises(ConflictError):
        approve_borrow_request(s, admin, req.id)


def test_checkout_decreases_available(ctx):
    s, admin, student, other, eq = ctx
    start, end = times()
    req = create_borrow_request(s, student, eq.id, 1, start, end)
    approve_borrow_request(s, admin, req.id)
    mark_borrowed(s, admin, req.id)
    assert eq.available_quantity == 1
    assert req.status == "borrowed"


def test_return_restores_quantity(ctx):
    s, admin, student, other, eq = ctx
    start, end = times()
    req = create_borrow_request(s, student, eq.id, 1, start, end)
    approve_borrow_request(s, admin, req.id)
    mark_borrowed(s, admin, req.id)
    returned = return_equipment(s, student, req.id, returned_at=end)
    assert returned.status == "returned"
    assert eq.available_quantity == 2


def test_overdue_fine_calculation():
    due = datetime(2030, 1, 3, 17, 0)
    returned = datetime(2030, 1, 5, 9, 0)
    days, fine = calculate_overdue(returned, due)
    assert days == 2
    assert fine == Decimal("10.00")


def test_on_time_return_has_no_fine():
    due = datetime(2030, 1, 3, 17, 0)
    returned = datetime(2030, 1, 3, 10, 0)
    days, fine = calculate_overdue(returned, due)
    assert days == 0
    assert fine == Decimal("0.00")


def test_other_student_cannot_return(ctx):
    s, admin, student, other, eq = ctx
    start, end = times()
    req = create_borrow_request(s, student, eq.id, 1, start, end)
    approve_borrow_request(s, admin, req.id)
    mark_borrowed(s, admin, req.id)
    with pytest.raises(PermissionDeniedError):
        return_equipment(s, other, req.id)


def test_cannot_return_twice(ctx):
    s, admin, student, other, eq = ctx
    start, end = times()
    req = create_borrow_request(s, student, eq.id, 1, start, end)
    approve_borrow_request(s, admin, req.id)
    mark_borrowed(s, admin, req.id)
    return_equipment(s, student, req.id, returned_at=end)
    with pytest.raises(ConflictError):
        return_equipment(s, student, req.id, returned_at=end)


def test_approval_preserves_purpose_and_writes_review_note(ctx):
    s, admin, student, other, eq = ctx
    start, end = times()
    req = create_borrow_request(s, student, eq.id, 1, start, end, " 示波器波形实验 ")
    assert req.purpose == "示波器波形实验"
    approved = approve_borrow_request(s, admin, req.id, "同意使用")
    assert approved.purpose == "示波器波形实验"
    assert approved.review_note == "同意使用"


def test_admin_cannot_submit_borrow_request(ctx):
    s, admin, student, other, eq = ctx
    start, end = times()
    with pytest.raises(PermissionDeniedError):
        create_borrow_request(s, admin, eq.id, 1, start, end, "管理员不能申请")


def test_cancel_pending_request_releases_capacity(ctx):
    s, admin, student, other, eq = ctx
    start, end = times()
    first = create_borrow_request(s, student, eq.id, 2, start, end, "先占满")
    with pytest.raises(ConflictError):
        create_borrow_request(s, other, eq.id, 1, start, end, "冲突")
    cancelled = cancel_borrow_request(s, student, first.id)
    assert cancelled.status == "cancelled"
    assert cancelled.purpose == "先占满"
    second = create_borrow_request(s, other, eq.id, 2, start, end, "取消后可用")
    assert second.status == "pending"


def test_only_owner_or_admin_can_cancel_and_only_pending(ctx):
    s, admin, student, other, eq = ctx
    start, end = times()
    req = create_borrow_request(s, student, eq.id, 1, start, end)
    with pytest.raises(PermissionDeniedError):
        cancel_borrow_request(s, other, req.id)
    approve_borrow_request(s, admin, req.id)
    with pytest.raises(ConflictError):
        cancel_borrow_request(s, student, req.id)


def test_return_time_before_borrow_start_rejected(ctx):
    s, admin, student, other, eq = ctx
    start, end = times()
    req = create_borrow_request(s, student, eq.id, 1, start, end)
    approve_borrow_request(s, admin, req.id)
    mark_borrowed(s, admin, req.id)
    with pytest.raises(ValidationError):
        return_equipment(s, student, req.id, returned_at=start - timedelta(minutes=1))
    s.refresh(req)
    assert req.status == "borrowed"
