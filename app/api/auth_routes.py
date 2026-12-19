"""账号认证接口。"""
from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.db import get_session
from app.models import User
from app.schemas.api import AuthOut, LoginIn, MessageOut, RegisterIn, UserOut
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["账号认证"])


@router.post("/register", response_model=AuthOut, status_code=201, summary="注册学生账号")
def register(payload: RegisterIn, session: Session = Depends(get_session)):
    user = auth_service.register_student(
        session, payload.username, payload.full_name, payload.password
    )
    return {"message": "注册成功，请使用新账号登录", "user": user}


@router.post("/login", response_model=AuthOut, summary="登录并建立会话")
def login(payload: LoginIn, request: Request, session: Session = Depends(get_session)):
    user = auth_service.authenticate(session, payload.username, payload.password)
    request.session.clear()
    request.session["user_id"] = user.id
    return {"message": "登录成功", "user": user}


@router.post("/logout", response_model=MessageOut, summary="退出登录")
def logout(request: Request, user: User = Depends(current_user)):
    request.session.clear()
    return {"message": "已退出登录"}


@router.get("/me", response_model=UserOut, summary="当前登录用户")
def me(user: User = Depends(current_user)):
    return user
