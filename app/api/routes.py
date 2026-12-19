"""API 路由聚合器：各资源路由只调用服务层，不直接拼 SQL。"""
from fastapi import APIRouter

from app.api.auth_routes import router as auth_router
from app.api.borrow_routes import router as borrow_router
from app.api.dashboard_routes import router as dashboard_router
from app.api.equipment_routes import router as equipment_router
from app.api.inventory_routes import router as inventory_router
from app.api.log_routes import router as log_router

api = APIRouter(prefix="/api")
api.include_router(auth_router)
api.include_router(dashboard_router)
api.include_router(equipment_router)
api.include_router(borrow_router)
api.include_router(inventory_router)
api.include_router(log_router)
