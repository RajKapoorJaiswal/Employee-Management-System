from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.database import get_db
from app.main import app
from app.routers import attendance as attendance_router


def _make_client():
    mock_db = MagicMock()

    def _override_db():
        yield mock_db

    app.dependency_overrides[get_db] = _override_db
    return TestClient(app), mock_db


def _cleanup():
    app.dependency_overrides.clear()


def test_enable_kiosk_endpoints_defaults_to_false(monkeypatch):
    monkeypatch.delenv("ENABLE_KIOSK_ENDPOINTS", raising=False)
    settings = Settings(_env_file=None)
    assert settings.ENABLE_KIOSK_ENDPOINTS is False


def test_kiosk_endpoints_disabled_by_default(monkeypatch):
    monkeypatch.setattr(
        attendance_router,
        "get_settings",
        lambda: SimpleNamespace(ENABLE_KIOSK_ENDPOINTS=False, ENVIRONMENT="development"),
    )
    client, mock_db = _make_client()
    try:
        r_status = client.get("/api/attendance/kiosk/status")
        assert r_status.status_code == 404
        assert r_status.json() == {"detail": "Not found"}

        payload = {
            "employee_id": "RAJEVO-DEVOPS-0001",
            "pin": "1234",
            "latitude": 12.9166,
            "longitude": 77.6101,
            "accuracy_meters": 15,
        }
        r_in = client.post("/api/attendance/kiosk/check-in", json=payload)
        assert r_in.status_code == 404
        assert r_in.json() == {"detail": "Not found"}

        r_out = client.post("/api/attendance/kiosk/check-out", json=payload)
        assert r_out.status_code == 404
        assert r_out.json() == {"detail": "Not found"}

        # Ensure DB was never queried or mutated for check-in/check-out
        mock_db.query.assert_not_called()
        mock_db.commit.assert_not_called()
    finally:
        _cleanup()


def test_kiosk_endpoints_blocked_in_production_even_when_flag_true(monkeypatch):
    monkeypatch.setattr(
        attendance_router,
        "get_settings",
        lambda: SimpleNamespace(ENABLE_KIOSK_ENDPOINTS=True, ENVIRONMENT="production"),
    )
    client, mock_db = _make_client()
    try:
        assert client.get("/api/attendance/kiosk/status").status_code == 404
        mock_db.query.assert_not_called()
    finally:
        _cleanup()


def test_kiosk_status_allowed_only_when_enabled_in_development(monkeypatch):
    monkeypatch.setattr(
        attendance_router,
        "get_settings",
        lambda: SimpleNamespace(ENABLE_KIOSK_ENDPOINTS=True, ENVIRONMENT="development"),
    )
    fake_office = SimpleNamespace(
        address="Bengaluru, Karnataka, India",
        geofence_enabled=True,
        radius_meters=1000,
        latitude=12.9166,
        longitude=77.6101,
    )
    monkeypatch.setattr(attendance_router, "_get_or_create_office", lambda _db: fake_office)

    client, _ = _make_client()
    try:
        resp = client.get("/api/attendance/kiosk/status")
        assert resp.status_code == 200
        body = resp.json()
        assert body["company"] == "Rajevo Private Limited"
        assert body["coordinates_configured"] is True
    finally:
        _cleanup()


def test_set_kiosk_pin_requires_admin_auth():
    client, _ = _make_client()
    try:
        resp = client.post("/api/employees/1/kiosk-pin", json={"pin": "567890"})
        assert resp.status_code == 401
    finally:
        _cleanup()
