from __future__ import annotations
from datetime import datetime
from sqlalchemy import Boolean, CheckConstraint, DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .base import Base

class Consumable(Base):
    __tablename__ = "consumables"
    __table_args__ = (
        CheckConstraint("current_stock >= 0", name="ck_consumables_stock_nonnegative"),
        CheckConstraint("warning_threshold >= 0", name="ck_consumables_warning_nonnegative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    unit: Mapped[str] = mapped_column(String(20), nullable=False)
    current_stock: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    warning_threshold: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    location: Mapped[str | None] = mapped_column(String(100))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="1")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.current_timestamp())

    transactions: Mapped[list["InventoryTransaction"]] = relationship(back_populates="consumable")
