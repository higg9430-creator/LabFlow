"""操作日志与日志查询。"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import OperationLog


def write_log(
    session: Session,
    user_id: int | None,
    action: str,
    target_type: str | None = None,
    target_id: int | None = None,
    detail: str | None = None,
) -> OperationLog:
    """把审计记录加入当前事务，由调用方与业务修改一起提交。"""
    log = OperationLog(
        user_id=user_id,
        action=action,
        target_type=target_type,
        target_id=target_id,
        detail=detail or None,
    )
    session.add(log)
    return log


def list_logs(
    session: Session, action: str = "", limit: int = 200
) -> list[OperationLog]:
    """按时间倒序查询操作日志；查询条件全部在服务层构造。"""
    safe_limit = max(1, min(int(limit), 500))
    stmt = select(OperationLog).order_by(OperationLog.id.desc()).limit(safe_limit)
    keyword = action.strip()
    if keyword:
        stmt = stmt.where(OperationLog.action.contains(keyword))
    return list(session.scalars(stmt).all())
