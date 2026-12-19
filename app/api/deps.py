from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session
from app.db import get_session
from app.models import User

def db_session(session: Session = Depends(get_session)):
    return session

def current_user(request: Request, session: Session = Depends(get_session)) -> User:
    user_id = request.session.get("user_id")
    if not user_id:
        raise HTTPException(status_code=401, detail="请先登录")
    user = session.get(User, int(user_id))
    if user is None or not user.is_active:
        request.session.clear()
        raise HTTPException(status_code=401, detail="登录已失效或账号已停用")
    return user

def admin_user(user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="需要管理员权限")
    return user
