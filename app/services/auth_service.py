"""注册、登录校验与当前用户查询。"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import (
    AuthenticationError,
    ConflictError,
    ValidationError,
)
from app.models import User
from app.security import hash_password, verify_password
from app.services.audit import write_log


def get_user_by_id(session: Session, user_id: int) -> User | None:
    return session.get(User, user_id)


def register_student(
    session: Session, username: str, full_name: str, password: str
) -> User:
    """注册普通学生账号；客户端永远不能自行指定管理员角色。"""
    clean_username = username.strip()
    clean_name = full_name.strip()
    if len(clean_username) < 3:
        raise ValidationError("用户名至少需要 3 个非空白字符")
    if any(char.isspace() for char in clean_username):
        raise ValidationError("用户名不能包含空白字符")
    if not clean_name:
        raise ValidationError("姓名不能为空")
    if len(password) < 8:
        raise ValidationError("密码至少需要 8 位")
    exists = session.scalar(select(User.id).where(User.username == clean_username))
    if exists is not None:
        raise ConflictError("用户名已存在，请更换用户名")
    user = User(
        username=clean_username,
        password_hash=hash_password(password),
        full_name=clean_name,
        role="student",
        is_active=True,
    )
    try:
        session.add(user)
        session.flush()
        write_log(session, user.id, "user_registered", "user", user.id,
                  f"注册学生账号：{clean_username}")
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise ConflictError("用户名已存在，请更换用户名") from exc
    except Exception:
        session.rollback()
        raise
    session.refresh(user)
    return user


def authenticate(session: Session, username: str, password: str) -> User:
    """校验账号状态与密码哈希；错误提示不泄露用户名是否存在。"""
    user = session.scalar(select(User).where(User.username == username.strip()))
    if user is None or not user.is_active or not verify_password(password, user.password_hash):
        raise AuthenticationError("用户名或密码错误")
    return user
