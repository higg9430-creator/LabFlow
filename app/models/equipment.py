from __future__ import annotations
from datetime import datetime
from sqlalchemy import Boolean, CheckConstraint, DateTime, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .base import Base

class Equipment(Base):
    __tablename__ = "equipment"
    __table_args__ = (
        CheckConstraint("total_quantity > 0", name="ck_equipment_total_positive"),
        CheckConstraint("available_quantity >= 0 AND available_quantity <= total_quantity",
                        name="ck_equipment_available_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    category: Mapped[str | None] = mapped_column(String(60))
    asset_code: Mapped[str] = mapped_column(String(60), unique=True, index=True, nullable=False)
    location: Mapped[str | None] = mapped_column(String(100))
    total_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    available_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="1")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.current_timestamp())

    borrow_requests: Mapped[list["BorrowRequest"]] = relationship(back_populates="equipment")
