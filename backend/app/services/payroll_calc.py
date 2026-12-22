from decimal import Decimal, ROUND_HALF_UP


def _r(val: float | Decimal) -> float:
    return float(Decimal(str(val)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def split_annual_ctc(annual_ctc: float) -> dict:
    """Break down annual CTC into standard Indian monthly INR salary components."""
    monthly_gross = annual_ctc / 12.0
    basic = monthly_gross * 0.45
    hra = basic * 0.40
    special = monthly_gross - basic - hra
    pf = min(1800.0, basic * 0.12)
    pt = 200.0 if monthly_gross >= 15000 else 0.0
    return {
        "annual_ctc": _r(annual_ctc),
        "monthly_gross": _r(monthly_gross),
        "basic_monthly": _r(basic),
        "hra_monthly": _r(hra),
        "special_allowance": _r(special),
        "other_allowance": 0.0,
        "pf_deduction": _r(pf),
        "professional_tax": _r(pt),
        "other_deduction": 0.0,
    }


def calculate_payroll_row(
    basic: float,
    hra: float,
    special_allowance: float,
    other_allowance: float,
    pf_deduction: float,
    professional_tax: float,
    other_deduction: float,
    incentives: float = 0.0,
    overtime_pay: float = 0.0,
) -> dict:
    allowances = _r(special_allowance + other_allowance)
    gross = _r(basic + hra + allowances + incentives + overtime_pay)
    total_ded = _r(pf_deduction + professional_tax + other_deduction)
    net = _r(max(0.0, gross - total_ded))
    return {
        "basic": _r(basic),
        "hra": _r(hra),
        "allowances": allowances,
        "incentives": _r(incentives),
        "overtime_pay": _r(overtime_pay),
        "gross_salary": gross,
        "professional_tax": _r(professional_tax),
        "pf_deduction": _r(pf_deduction),
        "other_deductions": _r(other_deduction),
        "total_deductions": total_ded,
        "net_salary": net,
    }
