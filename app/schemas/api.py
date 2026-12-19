"""Pydantic 2 请求与响应模型。

输入模型负责类型、长度、范围校验；输出模型使用 ``from_attributes`` 直接读取
SQLAlchemy 对象，避免把 ORM 内部状态返回给浏览器。
"""
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class MessageOut(BaseModel):
    message: str


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=128)


class RegisterIn(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    full_name: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=8, max_length=128)


class UserOut(ORMModel):
    id: int
    username: str
    full_name: str | None
    role: str
    is_active: bool
    created_at: datetime


class AuthOut(BaseModel):
    message: str
    user: UserOut


class EquipmentIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    asset_code: str = Field(min_length=1, max_length=60)
    category: str | None = Field(default=None, max_length=60)
    location: str | None = Field(default=None, max_length=100)
    total_quantity: int = Field(gt=0, le=1_000_000)
    description: str | None = Field(default=None, max_length=500)


class EquipmentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    asset_code: str | None = Field(default=None, min_length=1, max_length=60)
    category: str | None = Field(default=None, max_length=60)
    location: str | None = Field(default=None, max_length=100)
    total_quantity: int | None = Field(default=None, gt=0, le=1_000_000)
    description: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None


class EquipmentOut(ORMModel):
    id: int
    name: str
    asset_code: str
    category: str | None
    location: str | None
    total_quantity: int
    available_quantity: int
    description: str | None
    is_active: bool
    created_at: datetime


class BorrowIn(BaseModel):
    equipment_id: int = Field(gt=0)
    quantity: int = Field(gt=0, le=1_000_000)
    start_at: datetime
    end_at: datetime
    purpose: str = Field(default="", max_length=200)


class BorrowOut(ORMModel):
    id: int
    user_id: int
    equipment_id: int
    quantity: int
    start_at: datetime
    end_at: datetime
    purpose: str | None
    status: str
    reviewer_id: int | None
    reviewed_at: datetime | None
    review_note: str | None
    returned_at: datetime | None
    overdue_days: int
    fine_amount: Decimal
    created_at: datetime
    applicant_name: str | None = None
    equipment_name: str | None = None


class ReviewIn(BaseModel):
    note: str = Field(default="", max_length=500)


class RejectIn(BaseModel):
    reason: str = Field(min_length=1, max_length=500)


class ConsumableIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    unit: str = Field(min_length=1, max_length=20)
    current_stock: int = Field(default=0, ge=0, le=1_000_000_000)
    warning_threshold: int = Field(default=0, ge=0, le=1_000_000_000)
    location: str | None = Field(default=None, max_length=100)


class ConsumableUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    unit: str | None = Field(default=None, min_length=1, max_length=20)
    warning_threshold: int | None = Field(default=None, ge=0, le=1_000_000_000)
    location: str | None = Field(default=None, max_length=100)
    is_active: bool | None = None


class ConsumableOut(ORMModel):
    id: int
    name: str
    unit: str
    current_stock: int
    warning_threshold: int
    location: str | None
    is_active: bool
    created_at: datetime


class StockChangeIn(BaseModel):
    quantity: int = Field(gt=0, le=1_000_000_000)
    remark: str = Field(default="", max_length=200)


class TransactionOut(ORMModel):
    id: int
    consumable_id: int
    operator_id: int
    transaction_type: str
    quantity: int
    stock_before: int
    stock_after: int
    remark: str | None
    created_at: datetime
    consumable_name: str | None = None
    operator_name: str | None = None


class LogOut(ORMModel):
    id: int
    user_id: int | None
    action: str
    target_type: str | None
    target_id: int | None
    detail: str | None
    created_at: datetime
    operator_name: str | None = None


class DashboardOut(BaseModel):
    equipment_count: int = 0
    pending_count: int = 0
    approved_count: int = 0
    borrowed_count: int = 0
    overdue_count: int = 0
    consumable_count: int = 0
    low_stock_count: int = 0
    total_fine: Decimal = Decimal("0.00")
    my_request_count: int = 0
    my_pending_count: int = 0
    my_approved_count: int = 0
    my_borrowed_count: int = 0
    my_overdue_count: int = 0
    my_total_fine: Decimal = Decimal("0.00")
