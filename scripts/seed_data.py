"""写入可重复使用的虚构演示数据。

仅当数据库尚无任何用户时写入整套演示数据，避免重复执行时插入重复记录，
也避免在已有真实使用数据的库上覆盖或追加演示业务记录。
"""
from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select

from app.db import SessionLocal, init_db
from app.models import (
    BorrowRequest,
    Consumable,
    Equipment,
    InventoryTransaction,
    OperationLog,
    User,
)
from app.security import hash_password


def seed() -> bool:
    """数据库为空时写入演示数据并返回 True；已有用户时跳过并返回 False。"""
    init_db()
    now = datetime.now().replace(microsecond=0)
    with SessionLocal() as session:
        try:
            user_count = int(session.scalar(select(func.count(User.id))) or 0)
            if user_count > 0:
                print("数据库已有用户，跳过演示数据初始化。")
                return False

            admin = User(
                username="admin",
                password_hash=hash_password("Admin@12345"),
                full_name="系统管理员",
                role="admin",
                is_active=True,
            )
            student_a = User(
                username="student01",
                password_hash=hash_password("Student@123"),
                full_name="演示用户甲",
                role="student",
                is_active=True,
            )
            student_b = User(
                username="student02",
                password_hash=hash_password("Student@123"),
                full_name="演示用户乙",
                role="student",
                is_active=True,
            )
            session.add_all([admin, student_a, student_b])
            session.flush()

            eq1 = Equipment(
                name="数字示波器", category="测量仪器", asset_code="LAB-EQ-001",
                location="A楼 201", total_quantity=5, available_quantity=4,
                description="双通道教学用示波器", is_active=True,
            )
            eq2 = Equipment(
                name="函数信号发生器", category="测量仪器", asset_code="LAB-EQ-002",
                location="A楼 202", total_quantity=3, available_quantity=3,
                description="实验教学用信号发生器", is_active=True,
            )
            eq3 = Equipment(
                name="便携式显微镜", category="光学设备", asset_code="LAB-EQ-003",
                location="B楼 105", total_quantity=2, available_quantity=2,
                description="基础观察实验设备", is_active=True,
            )
            session.add_all([eq1, eq2, eq3])

            c1 = Consumable(
                name="无尘擦拭纸", unit="包", current_stock=18, warning_threshold=10,
                location="耗材柜 A1", is_active=True,
            )
            c2 = Consumable(
                name="一次性手套", unit="盒", current_stock=6, warning_threshold=8,
                location="耗材柜 A2", is_active=True,
            )
            c3 = Consumable(
                name="导线套装", unit="套", current_stock=25, warning_threshold=5,
                location="耗材柜 B1", is_active=True,
            )
            session.add_all([c1, c2, c3])
            session.flush()

            session.add_all([
                InventoryTransaction(
                    consumable_id=c1.id, operator_id=admin.id, transaction_type="IN",
                    quantity=18, stock_before=0, stock_after=18, remark="初始化演示库存",
                ),
                InventoryTransaction(
                    consumable_id=c2.id, operator_id=admin.id, transaction_type="IN",
                    quantity=6, stock_before=0, stock_after=6, remark="初始化演示库存",
                ),
                InventoryTransaction(
                    consumable_id=c3.id, operator_id=admin.id, transaction_type="IN",
                    quantity=25, stock_before=0, stock_after=25, remark="初始化演示库存",
                ),
            ])

            # 五种典型状态各准备一条记录，另留一条已通过待借出和一条可归还的借用中记录。
            requests = [
                BorrowRequest(
                    user_id=student_a.id, equipment_id=eq1.id, quantity=1,
                    start_at=now + timedelta(days=1), end_at=now + timedelta(days=3),
                    purpose="课程实验：测量电路波形", status="pending",
                    overdue_days=0, fine_amount=Decimal("0.00"),
                ),
                BorrowRequest(
                    user_id=student_b.id, equipment_id=eq2.id, quantity=1,
                    start_at=now + timedelta(days=2), end_at=now + timedelta(days=4),
                    purpose="课程实验：信号源特性测试", status="approved",
                    reviewer_id=admin.id, reviewed_at=now,
                    review_note="用途符合要求，请按时办理借出",
                    overdue_days=0, fine_amount=Decimal("0.00"),
                ),
                BorrowRequest(
                    user_id=student_a.id, equipment_id=eq3.id, quantity=1,
                    start_at=now + timedelta(days=1), end_at=now + timedelta(days=2),
                    purpose="课程实验：细胞切片观察", status="rejected",
                    reviewer_id=admin.id, reviewed_at=now,
                    review_note="该时段设备维护，暂不外借",
                    overdue_days=0, fine_amount=Decimal("0.00"),
                ),
                BorrowRequest(
                    user_id=student_b.id, equipment_id=eq1.id, quantity=1,
                    start_at=now - timedelta(days=5), end_at=now - timedelta(days=1),
                    purpose="课堂演示：示波器测量", status="borrowed",
                    reviewer_id=admin.id, reviewed_at=now - timedelta(days=5),
                    review_note="请按期归还并妥善保管",
                    overdue_days=0, fine_amount=Decimal("0.00"),
                ),
                BorrowRequest(
                    user_id=student_a.id, equipment_id=eq2.id, quantity=1,
                    start_at=now - timedelta(days=8), end_at=now - timedelta(days=5),
                    purpose="实验课：信号发生器校准", status="returned",
                    reviewer_id=admin.id, reviewed_at=now - timedelta(days=8),
                    review_note="已完成归还",
                    returned_at=now - timedelta(days=3),
                    overdue_days=2, fine_amount=Decimal("10.00"),
                ),
            ]
            session.add_all(requests)
            session.flush()
            session.add(OperationLog(
                user_id=admin.id,
                action="seed_demo_data",
                target_type="system",
                detail="首次写入 LabFlow 虚构演示数据",
            ))
            session.commit()
            print("模拟数据写入完成：3 个演示账号、3 台设备、3 种耗材、5 条演示借用记录。")
            print("演示账号：admin / Admin@12345；student01 / Student@123；student02 / Student@123")
            return True
        except Exception:
            session.rollback()
            raise


if __name__ == "__main__":
    seed()
