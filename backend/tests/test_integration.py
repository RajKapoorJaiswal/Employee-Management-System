import json
import os
import pytest
from pathlib import Path
from fastapi.testclient import TestClient

from app.main import app

CREDS_FILE = Path(__file__).resolve().parent.parent / ".demo_credentials.local.json"


def _load_creds():
    if not CREDS_FILE.exists():
        pytest.skip("Demo credentials file not generated yet (run seed after MySQL is configured)")
    return json.loads(CREDS_FILE.read_text(encoding="utf-8"))


def test_health_endpoint():
    client = TestClient(app)
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["company"] == "Rajevo Private Limited"
    assert body["database_name"] == "rajevo_peoplehub_v2_db"


def test_login_and_rbac_flow():
    creds = _load_creds()
    admin_info = creds.get("admin", {})
    if not admin_info.get("password") or admin_info["password"].startswith("("):
        pytest.skip("Admin password not stored in local demo file")

    client = TestClient(app)

    # 1. Invalid credentials rejected
    bad = client.post("/api/auth/login", json={"email": admin_info["email"], "password": "definitely-wrong-password"})
    assert bad.status_code == 401

    # 2. Admin login & redirect
    ok = client.post("/api/auth/login", json={"email": admin_info["email"], "password": admin_info["password"]})
    assert ok.status_code == 200
    data = ok.json()
    assert data["redirect_to"] == "/admin/dashboard"
    admin_headers = {"Authorization": f"Bearer {data['access_token']}"}

    # 3. Admin dashboard loads live DB counts
    dash = client.get("/api/dashboard/admin", headers=admin_headers)
    assert dash.status_code == 200
    assert dash.json()["stats"]["total_employees"] >= 20

    # 4. Manager login & strict Admin route blocking
    mgr_email, mgr_info = next(iter(creds.get("managers", {}).items()))
    mgr_login = client.post("/api/auth/login", json={"email": mgr_email, "password": mgr_info["password"]})
    assert mgr_login.status_code == 200
    mgr_data = mgr_login.json()
    assert mgr_data["redirect_to"] == "/manager/dashboard"
    mgr_headers = {"Authorization": f"Bearer {mgr_data['access_token']}"}

    # Manager cannot access Admin-only dashboard or demo endpoints
    assert client.get("/api/dashboard/admin", headers=mgr_headers).status_code == 403
    assert client.get("/api/demo/status", headers=mgr_headers).status_code == 403
    assert client.get("/api/managers", headers=mgr_headers).status_code == 403

    # Manager logout revokes token immediately
    assert client.post("/api/auth/logout", headers=mgr_headers).status_code == 200
    assert client.get("/api/auth/me", headers=mgr_headers).status_code == 401

    # Cleanup admin session
    client.post("/api/auth/logout", headers=admin_headers)
