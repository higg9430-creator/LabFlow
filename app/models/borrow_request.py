from __future__ import annotations
from datetime import datetime
from decimal import Decimal
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, Numeric, String, Text, func, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .base import Base

class BorrowRequest(Base):
    __tablename__ = "borrow_requests"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_borrow_quantity_positive"),
        CheckConstraint("start_at < end_at", name="ck_borrow_time_range"),
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'borrowed', 'returned', 'cancelled')",
            name="ck_borrow_status"
        ),
        CheckConstraint("overdue_days >= 0", name="ck_borrow_overdue_nonnegative"),
        CheckConstraint("fine_amount >= 0", name="ck_borrow_fine_nonnegative"),
        Index("ix_borrow_equipment_period", "equipment_id", "start_at", "end_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.id", ondelete="RESTRICT"), nullable=False, index=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    start_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    end_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    purpose: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending", index=True)
    reviewer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime)
    review_note: Mapped[str | None] = mapped_column(Text)
    returned_at: Mapped[datetime | None] = mapped_column(DateTime)
    overdue_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    fine_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("0.00"), server_default="0.00")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.current_timestamp())

    applicant: Mapped["User"] = relationship(back_populates="submitted_requests", foreign_keys=[user_id])
    reviewer: Mapped["User | None"] = relationship(back_populates="reviewed_requests", foreign_keys=[reviewer_id])
    equipment: Mapped["Equipment"] = relationship(back_populates="borrow_requests")

    @property
    def applicant_name(self) -> str | None:
        """供 API 输出申请人显示名，不把密码等敏感字段带出。"""
        if self.applicant is None:
            return None
        return self.applicant.full_name or self.applicant.username

    @property
    def equipment_name(self) -> str | None:
        return self.equipment.name if self.equipment is not None else None
