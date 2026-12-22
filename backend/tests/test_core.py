import pytest
from app.security import haversine_distance_meters, hash_password, verify_password
from app.services.payroll_calc import calculate_payroll_row, split_annual_ctc


def test_argon2_password_hashing():
    raw = "RajevoSecure!2026"
    hashed = hash_password(raw)
    assert hashed != raw
    assert hashed.startswith("$argon2")
    assert verify_password(raw, hashed) is True
    assert verify_password("wrong-password", hashed) is False


def test_haversine_distance_accuracy():
    # Bengaluru BTM ~0m identical point
    assert haversine_distance_meters(12.9166, 77.6101, 12.9166, 77.6101) == 0.0
    # Roughly 1.1km north (0.01 deg latitude ~= 1111m)
    dist = haversine_distance_meters(12.9166, 77.6101, 12.9266, 77.6101)
    assert 1050 < dist < 1160
    # Far outside 1000m radius
    far = haversine_distance_meters(12.9166, 77.6101, 13.0827, 80.2707)
    assert far > 250000


def test_inr_payroll_calculation():
    parts = split_annual_ctc(1200000)
    assert parts["monthly_gross"] == 100000.0
    assert parts["basic_monthly"] == 45000.0
    assert parts["hra_monthly"] == 18000.0
    assert parts["special_allowance"] == 37000.0
    assert parts["professional_tax"] == 200.0
    assert parts["pf_deduction"] == 1800.0

    row = calculate_payroll_row(
        basic=parts["basic_monthly"],
        hra=parts["hra_monthly"],
        special_allowance=parts["special_allowance"],
        other_allowance=0.0,
        pf_deduction=parts["pf_deduction"],
        professional_tax=parts["professional_tax"],
        other_deduction=0.0,
        incentives=5000.0,
        overtime_pay=1500.0,
    )
    assert row["gross_salary"] == 106500.0
    assert row["total_deductions"] == 2000.0
    assert row["net_salary"] == 104500.0
