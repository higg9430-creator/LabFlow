from __future__ import annotations
from datetime import datetime
from sqlalchemy import Boolean, CheckConstraint, DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .base import Base

class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('student', 'admin')", name="ck_users_role"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    full_name: Mapped[str | None] = mapped_column(String(80))
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="student")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="1")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.current_timestamp())

    submitted_requests: Mapped[list["BorrowRequest"]] = relationship(
        back_populates="applicant", foreign_keys="BorrowRequest.user_id"
    )
    reviewed_requests: Mapped[list["BorrowRequest"]] = relationship(
        back_populates="reviewer", foreign_keys="BorrowRequest.reviewer_id"
    )
    inventory_transactions: Mapped[list["InventoryTransaction"]] = relationship(back_populates="operator")
    operation_logs: Mapped[list["OperationLog"]] = relationship(back_populates="user")
