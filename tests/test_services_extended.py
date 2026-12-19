"""服务层扩展测试：认证、设备、耗材库存与分角色统计。"""
from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from app.core.errors import (
    AuthenticationError,
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)
from app.db import upgrade_legacy_schema
from app.models import (
    Base,
    BorrowRequest,
    Consumable,
    Equipment,
    InventoryTransaction,
    OperationLog,
    User,
)
from app.security import hash_password
from app.services import (
    auth_service,
    borrow_service,
    consumable_service,
    equipment_service,
)
from app.services.dashboard_service import get_dashboard


@pytest.fixture()
def env(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'service-test.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    with Session() as session:
        admin = User(username="boss", password_hash="x", full_name="管理员", role="admin")
        student = User(username="alice", password_hash="x", full_name="学生甲", role="student")
        other = User(username="bob", password_hash="x", full_name="学生乙", role="student")
        equipment = Equipment(
            name="示波器", asset_code="EQ-001", category="测量",
            total_quantity=3, available_quantity=3,
        )
        consumable = Consumable(
            name="手套", unit="盒", current_stock=10, warning_threshold=3,
        )
        session.add_all([admin, student, other, equipment, consumable])
        session.commit()
        yield session, admin, student, other, equipment, consumable
    engine.dispose()


def count(session, model):
    return int(session.scalar(select(func.count()).select_from(model)) or 0)


def test_register_student_hashes_password_and_logs(env):
    session, *_ = env
    user = auth_service.register_student(session, "  newuser  ", " 新同学 ", "Passw0rd!")
    assert user.username == "newuser"
    assert user.full_name == "新同学"
    assert user.role == "student"
    assert user.password_hash != "Passw0rd!"
    assert user.password_hash.startswith("pbkdf2_sha256$")
    assert count(session, OperationLog) == 1
    assert session.scalars(select(OperationLog)).one().action == "user_registered"


def test_register_rejects_duplicate_and_invalid_input(env):
    session, *_ = env
    for username, full_name, password in [
        ("boss", "重复", "Passw0rd!"),
        ("ab", "太短", "Passw0rd!"),
        ("bad name", "有空格", "Passw0rd!"),
        ("valid1", "   ", "Passw0rd!"),
        ("valid2", "有效姓名", "short"),
    ]:
        with pytest.raises((ConflictError, ValidationError)):
            auth_service.register_student(session, username, full_name, password)
    assert count(session, User) == 3


def test_authenticate_checks_password_and_active_state(env):
    session, admin, student, *_ = env
    student.password_hash = hash_password("CorrectPass1")
    session.commit()
    assert auth_service.authenticate(session, "alice", "CorrectPass1").id == student.id
    with pytest.raises(AuthenticationError):
        auth_service.authenticate(session, "alice", "wrong-pass")
    with pytest.raises(AuthenticationError):
        auth_service.authenticate(session, "missing", "CorrectPass1")
    student.is_active = False
    session.commit()
    with pytest.raises(AuthenticationError):
        auth_service.authenticate(session, "alice", "CorrectPass1")


def test_equipment_create_normalizes_and_logs(env):
    session, admin, student, other, equipment, consumable = env
    created = equipment_service.create_equipment(session, admin, {
        "name": " 信号发生器 ", "asset_code": " eq-002 ", "category": "测量",
        "location": " A101 ", "description": "", "total_quantity": 5,
    })
    assert created.asset_code == "EQ-002"
    assert created.name == "信号发生器"
    assert created.available_quantity == 5
    assert created.description is None
    assert any(log.action == "equipment_created" for log in session.scalars(select(OperationLog)))
    with pytest.raises(ConflictError):
        equipment_service.create_equipment(session, admin, {
            "name": "重复", "asset_code": "EQ-002", "total_quantity": 1,
        })
    with pytest.raises(PermissionDeniedError):
        equipment_service.create_equipment(session, student, {
            "name": "越权", "asset_code": "EQ-X", "total_quantity": 1,
        })


def test_equipment_filters(env):
    session, admin, student, other, equipment, consumable = env
    microscope = equipment_service.create_equipment(session, admin, {
        "name": "便携显微镜", "asset_code": "EQ-010", "category": "光学", "total_quantity": 1,
    })
    inactive = equipment_service.create_equipment(session, admin, {
        "name": "停用显微镜", "asset_code": "EQ-011", "category": "光学", "total_quantity": 2,
    })
    equipment_service.set_equipment_active(session, admin, inactive.id, False)
    assert {item.id for item in equipment_service.list_equipment(session, q="示波器")} == {equipment.id}
    assert {item.id for item in equipment_service.list_equipment(session, category="光学")} == {microscope.id}
    assert {item.id for item in equipment_service.list_equipment(session, category="光学", include_inactive=True)} == {microscope.id, inactive.id}
    assert inactive.id not in {item.id for item in equipment_service.list_equipment(session)}
    equipment.available_quantity = 0
    session.commit()
    assert {item.id for item in equipment_service.list_equipment(session, only_available=True)} == {microscope.id}


def test_equipment_quantity_update_respects_borrowed(env):
    session, admin, student, other, equipment, consumable = env
    start = datetime(2031, 1, 1, 9)
    borrowed = borrow_service.create_borrow_request(session, student, equipment.id, 2, start, start + timedelta(hours=1))
    borrow_service.approve_borrow_request(session, admin, borrowed.id)
    borrow_service.mark_borrowed(session, admin, borrowed.id)
    assert equipment.available_quantity == 1
    with pytest.raises(ConflictError):
        equipment_service.update_equipment(session, admin, equipment.id, {"total_quantity": 1})
    session.refresh(equipment)
    assert equipment.total_quantity == 3
    changed = equipment_service.update_equipment(session, admin, equipment.id, {"total_quantity": 5})
    assert changed.total_quantity == 5
    assert changed.available_quantity == 3
    assert equipment_service.update_equipment(session, admin, equipment.id, {"total_quantity": 2}).available_quantity == 0


def test_equipment_update_duplicate_and_deactivate_rules(env):
    session, admin, student, other, equipment, consumable = env
    second = equipment_service.create_equipment(session, admin, {
        "name": "第二台", "asset_code": "EQ-002", "total_quantity": 1,
    })
    with pytest.raises(ConflictError):
        equipment_service.update_equipment(session, admin, second.id, {"asset_code": "eq-001"})
    start = datetime(2031, 2, 1, 9)
    req = borrow_service.create_borrow_request(session, student, equipment.id, 1, start, start + timedelta(hours=1))
    with pytest.raises(ConflictError):
        equipment_service.set_equipment_active(session, admin, equipment.id, False)
    borrow_service.reject_borrow_request(session, admin, req.id, "测试驳回")
    disabled = equipment_service.set_equipment_active(session, admin, equipment.id, False)
    assert disabled.is_active is False
    assert equipment_service.get_equipment(session, equipment.id).is_active is False
    with pytest.raises(NotFoundError):
        equipment_service.get_equipment(session, 99999)
    assert equipment_service.set_equipment_active(session, admin, equipment.id, True).is_active is True


def test_create_consumable_with_initial_stock_creates_flow(env):
    session, admin, student, other, equipment, consumable = env
    created = consumable_service.create_consumable(session, admin, {
        "name": " 无尘纸 ", "unit": " 包 ", "current_stock": 7,
        "warning_threshold": 2, "location": " 柜子A ",
    })
    assert created.name == "无尘纸"
    assert created.unit == "包"
    assert created.location == "柜子A"
    flows = consumable_service.list_transactions(session, admin, consumable_id=created.id)
    assert len(flows) == 1
    assert flows[0]["transaction_type"] == "IN"
    assert flows[0]["stock_before"] == 0 and flows[0]["stock_after"] == 7
    assert flows[0]["operator_name"] == "管理员"
    with pytest.raises(PermissionDeniedError):
        consumable_service.create_consumable(session, student, {
            "name": "越权", "unit": "个", "current_stock": 1, "warning_threshold": 1,
        })


def test_stock_in_out_tracks_before_after(env):
    session, admin, student, other, equipment, consumable = env
    inbound = consumable_service.change_stock(session, admin, consumable.id, 5, "IN", "采购")
    assert (inbound.stock_before, inbound.stock_after) == (10, 15)
    outbound = consumable_service.change_stock(session, admin, consumable.id, 12, "OUT", "领用")
    assert (outbound.stock_before, outbound.stock_after) == (15, 3)
    session.refresh(consumable)
    assert consumable.current_stock == 3
    rows = consumable_service.list_transactions(session, admin, consumable_id=consumable.id)
    assert [row["transaction_type"] for row in rows] == ["OUT", "IN"]
    assert rows[0]["remark"] == "领用"
    assert session.scalar(select(func.count(InventoryTransaction.id))) == 2


def test_stock_out_insufficient_rolls_back_everything(env):
    session, admin, student, other, equipment, consumable = env
    before_logs = count(session, OperationLog)
    with pytest.raises(ConflictError):
        consumable_service.change_stock(session, admin, consumable.id, 11, "OUT", "超额")
    session.refresh(consumable)
    assert consumable.current_stock == 10
    assert count(session, InventoryTransaction) == 0
    assert count(session, OperationLog) == before_logs
    with pytest.raises(ValidationError):
        consumable_service.change_stock(session, admin, consumable.id, 0, "IN")
    with pytest.raises(ValidationError):
        consumable_service.change_stock(session, admin, consumable.id, 1, "MOVE")
    with pytest.raises(PermissionDeniedError):
        consumable_service.change_stock(session, student, consumable.id, 1, "IN")
    with pytest.raises(NotFoundError):
        consumable_service.change_stock(session, admin, 99999, 1, "IN")


def test_update_consumable_does_not_change_stock_directly(env):
    session, admin, student, other, equipment, consumable = env
    updated = consumable_service.update_consumable(session, admin, consumable.id, {
        "name": "丁腈手套", "unit": "双", "warning_threshold": 12,
        "current_stock": 999, "location": "新位置",
    })
    assert updated.current_stock == 10
    assert updated.warning_threshold == 12
    assert updated.name == "丁腈手套"
    with pytest.raises(ValidationError):
        consumable_service.update_consumable(session, admin, consumable.id, {"warning_threshold": -1})
    with pytest.raises(ValidationError):
        consumable_service.update_consumable(session, admin, consumable.id, {"name": "   "})
    low = consumable_service.list_consumables(session, low_stock=True)
    assert [item.id for item in low] == [consumable.id]
    disabled = consumable_service.set_consumable_active(session, admin, consumable.id, False)
    assert disabled.is_active is False
    with pytest.raises(ConflictError):
        consumable_service.change_stock(session, admin, consumable.id, 1, "IN")


def test_dashboard_admin_global_and_student_own(env):
    session, admin, student, other, equipment, consumable = env
    now = datetime.now()
    # 三条学生记录：待审批、已超期借用、已归还并有 10 元罚金。
    req1 = BorrowRequest(user_id=student.id, equipment_id=equipment.id, quantity=1,
                         start_at=now + timedelta(days=1), end_at=now + timedelta(days=2), status="pending")
    req2 = BorrowRequest(user_id=student.id, equipment_id=equipment.id, quantity=1,
                         start_at=now - timedelta(days=2), end_at=now - timedelta(days=1), status="borrowed")
    req3 = BorrowRequest(user_id=other.id, equipment_id=equipment.id, quantity=1,
                         start_at=now - timedelta(days=4), end_at=now - timedelta(days=3),
                         status="returned", overdue_days=2, fine_amount=Decimal("10.00"))
    session.add_all([req1, req2, req3])
    session.commit()
    admin_data = get_dashboard(session, admin)
    assert admin_data["equipment_count"] == 1
    assert admin_data["pending_count"] == 1
    assert admin_data["borrowed_count"] == 1
    assert admin_data["overdue_count"] == 1
    assert admin_data["consumable_count"] == 1
    assert admin_data["low_stock_count"] == 0
    assert admin_data["total_fine"] == Decimal("10.00")
    student_data = get_dashboard(session, student)
    assert student_data["my_request_count"] == 2
    assert student_data["my_pending_count"] == 1
    assert student_data["my_borrowed_count"] == 1
    assert student_data["my_overdue_count"] == 1
    assert student_data["my_total_fine"] == Decimal("0.00")
    assert student_data.get("pending_count", 0) == 0
    assert student_data.get("total_fine", Decimal("0.00")) == Decimal("0.00")


def test_legacy_schema_upgrade_helper_is_idempotent_on_new_database():
    assert upgrade_legacy_schema() == []
