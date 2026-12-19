"""LabFlow Web 应用入口：组装中间件、API、Jinja2 模板与静态资源。"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.routes import api
from app.core.config import APP_SECRET, APP_TITLE, SESSION_HTTPS_ONLY
from app.core.errors import BusinessError
from app.db import get_session, init_db
from app.services import auth_service

BASE_DIR = Path(__file__).resolve().parents[1]
UI_DIR = BASE_DIR / "ui"
templates = Jinja2Templates(directory=str(UI_DIR / "templates"))
logger = logging.getLogger("labflow")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    logger.info("LabFlow 已启动，数据库连接就绪")
    yield
    logger.info("LabFlow 已停止")


app = FastAPI(
    title=APP_TITLE,
    version="1.0.0",
    description="实验室设备借用与耗材库存管理系统 API",
    lifespan=lifespan,
)
app.add_middleware(
    SessionMiddleware,
    secret_key=APP_SECRET,
    same_site="lax",
    https_only=SESSION_HTTPS_ONLY,
)
app.mount("/static", StaticFiles(directory=str(UI_DIR / "static")), name="static")
app.include_router(api)


@app.exception_handler(BusinessError)
async def business_error_handler(request: Request, exc: BusinessError):
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.message, "code": exc.code},
    )


@app.exception_handler(StarletteHTTPException)
async def http_error_handler(request: Request, exc: StarletteHTTPException):
    """为框架级 401/403/404 也补充稳定的机器可读 code。"""
    codes = {
        401: "authentication_error",
        403: "permission_denied",
        404: "not_found",
        405: "method_not_allowed",
        409: "conflict",
    }
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail, "code": codes.get(exc.status_code, "http_error")},
        headers=getattr(exc, "headers", None),
    )


@app.get("/health", tags=["系统"], summary="健康检查")
def health():
    return {"status": "ok", "service": "LabFlow", "version": app.version}


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def home(request: Request, session: Session = Depends(get_session)):
    user_id = request.session.get("user_id")
    user = auth_service.get_user_by_id(session, int(user_id)) if user_id else None
    if user is None or not user.is_active:
        request.session.clear()
        return RedirectResponse("/login", status_code=303)
    return templates.TemplateResponse(
        request=request, name="dashboard.html", context={"user": user}
    )


@app.get("/login", response_class=HTMLResponse, include_in_schema=False)
def login_page(request: Request):
    if request.session.get("user_id"):
        return RedirectResponse("/", status_code=303)
    return templates.TemplateResponse(
        request=request, name="login.html", context={"page_mode": "login"}
    )


@app.get("/register", response_class=HTMLResponse, include_in_schema=False)
def register_page(request: Request):
    if request.session.get("user_id"):
        return RedirectResponse("/", status_code=303)
    return templates.TemplateResponse(
        request=request, name="register.html", context={"page_mode": "register"}
    )
