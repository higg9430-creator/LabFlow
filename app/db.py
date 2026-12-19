from pathlib import Path
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import sessionmaker
from app.core.config import DATABASE_URL
from app.models import Base

_connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=_connect_args, echo=False, future=True)

if DATABASE_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

def init_db() -> list[str]:
    """创建数据表，并执行可重复运行的轻量结构升级。"""
    if DATABASE_URL.startswith("sqlite") and not DATABASE_URL.endswith(":memory:"):
        db_path = DATABASE_URL.replace("sqlite:///", "", 1)
        Path(db_path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(bind=engine)
    return upgrade_legacy_schema()


def upgrade_legacy_schema() -> list[str]:
    """把早期版本数据库升级到当前结构，返回本次执行的迁移名称。

    V0.1 的 borrow_requests 没有独立 purpose 列，用途曾临时写入 review_note。
    对仍处于 pending 的旧记录可无损恢复用途；已被审批意见覆盖的历史记录无法还原，
    仅补列并保留原审批备注。新数据库已经是目标结构，因此本函数不会做任何修改。
    """
    applied: list[str] = []
    inspector = inspect(engine)
    if "borrow_requests" not in inspector.get_table_names():
        return applied
    columns = {column["name"] for column in inspector.get_columns("borrow_requests")}
    if "purpose" not in columns:
        with engine.begin() as connection:
            connection.execute(text("ALTER TABLE borrow_requests ADD COLUMN purpose TEXT"))
            connection.execute(text(
                "UPDATE borrow_requests SET purpose = review_note, review_note = NULL "
                "WHERE status = 'pending' AND review_note IS NOT NULL"
            ))
        applied.append("001_add_borrow_purpose")
    return applied

def get_session():
    """供脚本或后续 FastAPI 依赖注入使用的会话生成器。"""
    with SessionLocal() as session:
        yield session
