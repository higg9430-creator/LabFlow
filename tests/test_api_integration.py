"""API 集成测试：权限、认证、设备、借用、库存、日志与页面。"""
from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from app.db import SessionLocal
from app.models import BorrowRequest, OperationLog, User

ADMIN = ("admin", "Admin@12345")
STUDENT_A = ("student01", "Student@123")
STUDENT_B = ("student02", "Student@123")


def login(client, account=ADMIN):
    response = client.post("/api/auth/login", json={"username": account[0], "password": account[1]})
    assert response.status_code == 200, response.text
    return response.json()


def create_future_borrow(client, *, equipment_id=1, quantity=1, days=10, purpose="API 测试用途"):
    start = datetime.now().replace(microsecond=0) + timedelta(days=days)
    end = start + timedelta(hours=2)
    return client.post("/api/borrows", json={
        "equipment_id": equipment_id,
        "quantity": quantity,
        "start_at": start.isoformat(),
        "end_at": end.isoformat(),
        "purpose": purpose,
    })

def test_health_docs_and_openapi(client):
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    docs = client.get("/docs")
    assert docs.status_code == 200
    assert "swagger-ui" in docs.text.lower()
    schema = client.get("/openapi.json").json()
    paths = schema["paths"]
    for path in [
        "/api/auth/register", "/api/equipment", "/api/equipment/{equipment_id}",
        "/api/borrows", "/api/borrows/{request_id}/cancel", "/api/borrows/{request_id}/return",
        "/api/consumables/{consumable_id}/in", "/api/inventory/transactions", "/api/logs",
    ]:
        assert path in paths
    assert "patch" in paths["/api/equipment/{equipment_id}"]


def test_api_requires_login(client):
    client.post("/api/auth/logout")
    response = client.get("/api/equipment")
    assert response.status_code == 401
    assert response.json()["code"] == "authentication_error"

def test_register_login_me_logout_and_password_hash(client):
    response = client.post("/api/auth/register", json={
        "username": "new_student", "full_name": "新注册同学", "password": "StrongPass123",
    })
    assert response.status_code == 201
    assert response.json()["user"]["role"] == "student"
    with SessionLocal() as session:
        user = session.query(User).filter_by(username="new_student").one()
        assert user.password_hash.startswith("pbkdf2_sha256$")
        assert "StrongPass123" not in user.password_hash
    wrong = client.post("/api/auth/login", json={"username": "new_student", "password": "wrong-pass"})
    assert wrong.status_code == 401
    login(client, ("new_student", "StrongPass123"))
    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["full_name"] == "新注册同学"
    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/auth/me").status_code == 401


def test_register_duplicate_and_validation(client):
    duplicate = client.post("/api/auth/register", json={
        "username": "student01", "full_name": "重复账号", "password": "StrongPass123",
    })
    assert duplicate.status_code == 409
    whitespace = client.post("/api/auth/register", json={
        "username": "bad name", "full_name": "非法用户名", "password": "StrongPass123",
    })
    assert whitespace.status_code == 400
    short_password = client.post("/api/auth/register", json={
        "username": "shortpass", "full_name": "短密码", "password": "1234567",
    })
    assert short_password.status_code == 422


def test_admin_dashboard_aggregates(client):
    assert login(client)["user"]["role"] == "admin"
    data = client.get("/api/dashboard").json()
    assert data["equipment_count"] == 3
    assert data["pending_count"] == 1
    assert data["approved_count"] == 1
    assert data["borrowed_count"] == 1
    assert data["overdue_count"] == 1
    assert data["consumable_count"] == 3
    assert data["low_stock_count"] == 1
    assert float(data["total_fine"]) == 10.0
    assert data["my_request_count"] == 0


def test_student_dashboard_is_scoped_to_self(client):
    assert login(client, STUDENT_A)["user"]["role"] == "student"
    data = client.get("/api/dashboard").json()
    assert data["equipment_count"] == 3
    assert data["my_request_count"] == 3
    assert data["my_pending_count"] == 1
    assert data["my_approved_count"] == 0
    assert data["my_borrowed_count"] == 0
    assert data["my_overdue_count"] == 0
    assert float(data["my_total_fine"]) == 10.0
    assert data["pending_count"] == 0
    assert data["borrowed_count"] == 0


@pytest.mark.parametrize(
    "method,path,body",
    [
        ("get", "/api/logs", None),
        ("get", "/api/inventory/transactions", None),
        ("post", "/api/equipment", {"name": "越权设备", "asset_code": "NO-ADMIN", "total_quantity": 1}),
        ("patch", "/api/equipment/1", {"name": "越权修改"}),
        ("delete", "/api/equipment/1", None),
        ("post", "/api/consumables", {"name": "越权耗材", "unit": "盒", "current_stock": 1}),
        ("post", "/api/consumables/1/in", {"quantity": 1}),
        ("post", "/api/borrows/1/approve", {"note": "越权审批"}),
        ("post", "/api/borrows/1/reject", {"reason": "越权驳回"}),
        ("post", "/api/borrows/1/checkout", None),
    ],
)
def test_student_cannot_call_admin_endpoints(client, method, path, body):
    login(client, STUDENT_A)
    kwargs = {} if body is None else {"json": body}
    response = getattr(client, method)(path, **kwargs)
    assert response.status_code == 403
    assert response.json()["code"] == "permission_denied"


def test_equipment_crud_filters_and_permissions(client):
    login(client)
    created = client.post("/api/equipment", json={
        "name": "  逻辑分析仪  ", "asset_code": " lab-eq-009 ", "category": "测量仪器",
        "location": "A楼 203", "total_quantity": 4, "description": "API 新增设备",
    })
    assert created.status_code == 201
    item = created.json()
    assert item["name"] == "逻辑分析仪"
    assert item["asset_code"] == "LAB-EQ-009"
    assert item["available_quantity"] == 4
    duplicate = client.post("/api/equipment", json={
        "name": "重复编号", "asset_code": "LAB-EQ-009", "total_quantity": 1,
    })
    assert duplicate.status_code == 409
    filtered = client.get("/api/equipment", params={"q": "分析仪", "category": "测量仪器", "only_available": True}).json()
    assert [row["id"] for row in filtered] == [item["id"]]
    updated = client.patch(f"/api/equipment/{item['id']}", json={
        "location": "A楼 205", "total_quantity": 6, "description": "已编辑",
    })
    assert updated.status_code == 200
    assert updated.json()["total_quantity"] == 6
    assert updated.json()["available_quantity"] == 6
    removed = client.delete(f"/api/equipment/{item['id']}")
    assert removed.status_code == 200
    assert item["id"] not in [row["id"] for row in client.get("/api/equipment").json()]
    inactive_list = client.get("/api/equipment", params={"include_inactive": True}).json()
    assert next(row for row in inactive_list if row["id"] == item["id"])["is_active"] is False
    reactivated = client.patch(f"/api/equipment/{item['id']}", json={"is_active": True})
    assert reactivated.json()["is_active"] is True


def test_equipment_with_active_borrow_cannot_be_disabled(client):
    login(client)
    response = client.delete("/api/equipment/1")
    assert response.status_code == 409
    assert "暂不能停用" in response.json()["detail"]


def test_full_borrow_workflow_over_http_keeps_purpose(client):
    login(client, STUDENT_A)
    before = next(row for row in client.get("/api/equipment").json() if row["id"] == 1)
    now = datetime.now().replace(microsecond=0)
    created = client.post("/api/borrows", json={
        "equipment_id": 1, "quantity": 1,
        "start_at": (now - timedelta(minutes=5)).isoformat(),
        "end_at": (now + timedelta(hours=8)).isoformat(),
        "purpose": "API 全流程：保留用途标记",
    })
    assert created.status_code == 201
    request_id = created.json()["id"]
    assert created.json()["purpose"] == "API 全流程：保留用途标记"
    assert created.json()["review_note"] is None
    login(client)
    approved = client.post(f"/api/borrows/{request_id}/approve", json={"note": "同意，请按时归还"})
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"
    assert approved.json()["purpose"] == "API 全流程：保留用途标记"
    assert approved.json()["review_note"] == "同意，请按时归还"
    assert approved.json()["reviewer_id"] == 1
    checked_out = client.post(f"/api/borrows/{request_id}/checkout")
    assert checked_out.status_code == 200
    assert checked_out.json()["status"] == "borrowed"
    after_checkout = next(row for row in client.get("/api/equipment").json() if row["id"] == 1)
    assert after_checkout["available_quantity"] == before["available_quantity"] - 1
    login(client, STUDENT_A)
    returned = client.post(f"/api/borrows/{request_id}/return")
    assert returned.status_code == 200
    assert returned.json()["status"] == "returned"
    assert returned.json()["purpose"] == "API 全流程：保留用途标记"
    assert float(returned.json()["fine_amount"]) == 0.0
    after_return = next(row for row in client.get("/api/equipment").json() if row["id"] == 1)
    assert after_return["available_quantity"] == before["available_quantity"]


def test_conflict_cancel_releases_capacity_and_reject(client):
    login(client, STUDENT_A)
    first = create_future_borrow(client, equipment_id=1, quantity=5, days=400, purpose="占满容量")
    assert first.status_code == 201
    request_id = first.json()["id"]
    login(client, STUDENT_B)
    conflict = create_future_borrow(client, equipment_id=1, quantity=1, days=400, purpose="冲突申请")
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "conflict"
    assert "冲突" in conflict.json()["detail"]
    login(client, STUDENT_A)
    cancelled = client.post(f"/api/borrows/{request_id}/cancel")
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    assert cancelled.json()["purpose"] == "占满容量"
    login(client, STUDENT_B)
    retry = create_future_borrow(client, equipment_id=1, quantity=1, days=400, purpose="容量释放后申请")
    assert retry.status_code == 201
    second_id = retry.json()["id"]
    login(client)
    rejected = client.post(f"/api/borrows/{second_id}/reject", json={"reason": "设备维护，请改期"})
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "rejected"
    assert rejected.json()["review_note"] == "设备维护，请改期"
    assert rejected.json()["purpose"] == "容量释放后申请"
    blank = client.post(f"/api/borrows/{second_id}/reject", json={"reason": "   "})
    assert blank.status_code == 409


def test_borrow_validation_and_state_errors(client):
    login(client, STUDENT_A)
    zero = create_future_borrow(client, equipment_id=1, quantity=0, days=500)
    assert zero.status_code == 422
    now = datetime.now().replace(microsecond=0)
    backward = client.post("/api/borrows", json={
        "equipment_id": 1, "quantity": 1,
        "start_at": (now + timedelta(days=3)).isoformat(),
        "end_at": (now + timedelta(days=2)).isoformat(),
    })
    assert backward.status_code == 400
    login(client)
    admin_create = create_future_borrow(client, equipment_id=1, quantity=1, days=510)
    assert admin_create.status_code == 403
    assert client.post("/api/borrows/1/reject", json={"reason": ""}).status_code == 422
    assert client.post("/api/borrows/99999/checkout").status_code == 404


def test_student_borrow_list_only_contains_own_records(client):
    login(client, STUDENT_A)
    own = client.get("/api/borrows").json()
    assert own and all(row["user_id"] == 2 for row in own)
    login(client, STUDENT_B)
    others = client.get("/api/borrows").json()
    assert others and all(row["user_id"] == 3 for row in others)
    assert {row["id"] for row in own}.isdisjoint({row["id"] for row in others})
    login(client)
    assert len(client.get("/api/borrows").json()) == 5
    assert len(client.get("/api/borrows", params={"status": "returned"}).json()) == 1


def test_stock_flow_and_insufficient_stock_rollback(client):
    login(client)
    before = next(row for row in client.get("/api/consumables").json() if row["id"] == 1)
    tx_before = len(client.get("/api/inventory/transactions").json())
    inbound = client.post("/api/consumables/1/in", json={"quantity": 2, "remark": "测试入库"})
    assert inbound.status_code == 200
    assert inbound.json()["stock_before"] == before["current_stock"]
    assert inbound.json()["stock_after"] == before["current_stock"] + 2
    outbound = client.post("/api/consumables/1/out", json={"quantity": 3, "remark": "测试出库"})
    assert outbound.status_code == 200
    assert outbound.json()["stock_after"] == before["current_stock"] - 1
    insufficient = client.post("/api/consumables/1/out", json={"quantity": 99999, "remark": "非法出库"})
    assert insufficient.status_code == 409
    current = next(row for row in client.get("/api/consumables").json() if row["id"] == 1)
    assert current["current_stock"] == before["current_stock"] - 1
    transactions = client.get("/api/inventory/transactions").json()
    assert len(transactions) == tx_before + 2
    assert transactions[0]["transaction_type"] == "OUT"
    assert transactions[0]["consumable_name"] == before["name"]
    assert transactions[0]["operator_name"] == "系统管理员"
    logs = client.get("/api/logs", params={"action": "stock_"}).json()
    assert {row["action"] for row in logs} == {"stock_in", "stock_out"}


def test_consumable_create_update_low_stock_and_deactivate(client):
    login(client)
    created = client.post("/api/consumables", json={
        "name": "移液器吸头", "unit": "盒", "current_stock": 5,
        "warning_threshold": 3, "location": "耗材柜 C1",
    })
    assert created.status_code == 201
    item_id = created.json()["id"]
    flow = client.get("/api/inventory/transactions", params={"consumable_id": item_id}).json()
    assert len(flow) == 1 and flow[0]["transaction_type"] == "IN" and flow[0]["stock_after"] == 5
    updated = client.patch(f"/api/consumables/{item_id}", json={
        "name": "无菌移液器吸头", "warning_threshold": 6, "location": "耗材柜 C2",
    })
    assert updated.status_code == 200
    assert updated.json()["current_stock"] == 5
    assert updated.json()["warning_threshold"] == 6
    low = client.get("/api/consumables", params={"low_stock": True}).json()
    assert {row["id"] for row in low} == {2, item_id}
    assert client.post(f"/api/consumables/{item_id}/out", json={"quantity": 5}).status_code == 200
    assert client.delete(f"/api/consumables/{item_id}").status_code == 200
    assert item_id not in [row["id"] for row in client.get("/api/consumables").json()]
    included = client.get("/api/consumables", params={"include_inactive": True}).json()
    assert next(row for row in included if row["id"] == item_id)["is_active"] is False
    disabled_flow = client.post(f"/api/consumables/{item_id}/in", json={"quantity": 1})
    assert disabled_flow.status_code == 409


def test_admin_logs_cover_key_actions_and_filter(client):
    login(client)
    client.post("/api/equipment", json={"name": "日志测试设备", "asset_code": "LAB-LOG-1", "total_quantity": 1})
    logs = client.get("/api/logs").json()
    assert logs and len(logs) <= 200
    assert any(row["action"] == "equipment_created" and row["operator_name"] == "系统管理员" for row in logs)
    assert any(row["action"] == "seed_demo_data" for row in logs)
    filtered = client.get("/api/logs", params={"action": "equipment_"}).json()
    assert filtered and all("equipment_" in row["action"] for row in filtered)
    assert client.get("/api/logs", params={"limit": 2}).json().__len__() == 2


def test_web_pages_use_jinja_templates_and_role_navigation(client):
    anonymous = client.get("/", follow_redirects=False)
    assert anonymous.status_code == 303
    assert anonymous.headers["location"] == "/login"
    login_page = client.get("/login")
    register_page = client.get("/register")
    assert login_page.status_code == 200 and "登录 LabFlow" in login_page.text
    assert register_page.status_code == 200 and "创建学生账号" in register_page.text
    assert "/static/css/app.css" in login_page.text
    assert "/static/js/auth.js" in login_page.text
    assert client.get("/static/css/app.css").status_code == 200
    assert client.get("/static/js/app.js").status_code == 200
    assert "async function equipment()" not in login_page.text
    login(client, STUDENT_A)
    home = client.get("/")
    assert home.status_code == 200
    assert 'data-role="student"' in home.text
    assert "我的借用" in home.text
    assert "设备台账管理" not in home.text
    assert 'data-view="logs"' not in home.text
    assert "/static/js/app.js" in home.text
    login(client)
    admin_home = client.get("/")
    assert 'data-role="admin"' in admin_home.text
    assert "设备台账管理" in admin_home.text
    assert 'data-view="transactions"' in admin_home.text
    assert 'data-view="logs"' in admin_home.text
    assert "系统管理员" in admin_home.text


def test_operation_logs_are_written_for_workflow(client):
    login(client, STUDENT_A)
    now = datetime.now().replace(microsecond=0)
    created = client.post("/api/borrows", json={
        "equipment_id": 2, "quantity": 1,
        "start_at": (now - timedelta(minutes=5)).isoformat(),
        "end_at": (now + timedelta(hours=8)).isoformat(),
        "purpose": "日志链路",
    })
    assert created.status_code == 201
    request_id = created.json()["id"]
    login(client)
    assert client.post(f"/api/borrows/{request_id}/approve", json={"note": "同意"}).status_code == 200
    assert client.post(f"/api/borrows/{request_id}/checkout").status_code == 200
    login(client, STUDENT_A)
    assert client.post(f"/api/borrows/{request_id}/return").status_code == 200
    with SessionLocal() as session:
        actions = [row.action for row in session.query(OperationLog).filter(
            OperationLog.target_type == "borrow_request",
            OperationLog.target_id == request_id,
        ).order_by(OperationLog.id).all()]
        stored = session.get(BorrowRequest, request_id)
        assert stored.purpose == "日志链路"
        assert stored.review_note == "同意"
        assert stored.status == "returned"
    assert actions == [
        "borrow_request_created", "borrow_request_approved",
        "equipment_checked_out", "equipment_returned",
    ]
