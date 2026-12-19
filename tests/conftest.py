"""pytest 全局隔离配置。

必须在导入 app.* 之前设置环境变量，让 API 集成测试使用系统临时目录中的独立
SQLite 数据库，绝不触碰项目 data/labflow.db。
"""
from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

TEST_DB_DIR = Path(tempfile.mkdtemp(prefix="labflow-pytest-"))
TEST_DB_PATH = TEST_DB_DIR / "api-test.db"
os.environ["LABFLOW_DATABASE_URL"] = "sqlite:///" + TEST_DB_PATH.as_posix()
os.environ["LABFLOW_SECRET"] = "pytest-only-secret-key"
os.environ["LABFLOW_HTTPS_ONLY"] = "0"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base  # noqa: E402
from scripts.seed_data import seed  # noqa: E402


@pytest.fixture()
def clean_database():
    """每个 API 测试拿到一套全新的六表结构与演示数据。"""
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    assert seed() is True
    yield


@pytest.fixture()
def client(clean_database):
    with TestClient(app) as test_client:
        yield test_client


def pytest_sessionfinish(session, exitstatus):
    engine.dispose()
    shutil.rmtree(TEST_DB_DIR, ignore_errors=True)
