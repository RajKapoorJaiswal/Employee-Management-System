import calendar
import json
import os
import secrets
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from sqlalchemy.orm import Session

from app.config import BACKEND_ROOT, get_settings
from app.models.auth import Permission, User, UserPermission
from app.models.attendance import AttendanceCorrection, AttendanceRecord, OfficeLocation
from app.models.engagement import (
    Announcement, KnowledgeArticle, Meeting, TrainingEnrollment, TrainingProgram,
)
from app.models.leave import LeaveApplication, LeaveBalance, LeaveType
from app.models.lifecycle import (
    ApprovalRequest, DemoSeedMeta, OffboardingRecord, OnboardingRecord,
)
from app.models.operations import (
    Candidate, JobOpening, PerformanceReview, Project, Task,
)
from app.models.organization import (
    Department, Employee, ManagerDepartmentAssignment, ManagerProfile, Team,
)
from app.models.payroll import (
    PaymentRecord, PayrollPeriod, PayrollRecord, Payslip, SalaryStructure,
)
from app.security import generate_random_password, hash_password, utc_now
from app.services.audit import log_audit
from app.services.constants import (
    DEFAULT_DEPARTMENTS, DEFAULT_LEAVE_TYPES, INITIAL_GEOFENCE_RADIUS_METERS,
    INITIAL_OFFICE_ADDRESS, INITIAL_OFFICE_NAME, PERMISSION_CATALOG,
)
from app.services.payroll_calc import calculate_payroll_row, split_annual_ctc

CREDS_FILE = BACKEND_ROOT / ".demo_credentials.local.json"


def ensure_core_reference_data(db: Session) -> None:
    """Idempotently seed non-demo system reference data (permissions, leave types, office record)."""
    existing_perms = {p.code for p in db.query(Permission.code).all()}
    for code, name, category, desc in PERMISSION_CATALOG:
        if code not in existing_perms:
            db.add(Permission(code=code, name=name, category=category, description=desc))

    existing_lt = {t.code for t in db.query(LeaveType.code).all()}
    for code, name, ent, is_paid, req_doc, desc in DEFAULT_LEAVE_TYPES:
        if code not in existing_lt:
            db.add(LeaveType(
                code=code, name=name, annual_entitlement=ent,
                is_paid=is_paid, requires_document=req_doc, description=desc,
            ))

    if db.query(OfficeLocation).count() == 0:
        db.add(OfficeLocation(
            name=INITIAL_OFFICE_NAME,
            address=INITIAL_OFFICE_ADDRESS,
            city="Bengaluru",
            state="Karnataka",
            country="India",
            latitude=None,
            longitude=None,
            radius_meters=INITIAL_GEOFENCE_RADIUS_METERS,
            max_accuracy_meters=200,
            geofence_enabled=True,
            is_verified=False,
        ))
    db.commit()


def ensure_admin_account(db: Session) -> tuple[User, str | None]:
    """Ensure the primary Admin account exists without duplicating or overwriting its password."""
    settings = get_settings()
    admin_email = settings.DEFAULT_ADMIN_EMAIL.strip().lower()
    existing = db.query(User).filter(User.email == admin_email).first()
    if existing:
        return existing, None

    dev_pwd = "Admin@1234" if settings.ENVIRONMENT.lower() == "development" else generate_random_password(14)
    admin = User(
        email=admin_email,
        full_name=settings.DEFAULT_ADMIN_NAME,
        password_hash=hash_password(dev_pwd),
        role="ADMIN",
        designation="Administrator",
        is_active=True,
        is_demo=False,
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)
    return admin, dev_pwd


def seed_demo_data(db: Session, actor: User | None = None) -> dict:
    """Idempotently seed rich Bengaluru demo data for Rajevo Private Limited."""
    ensure_core_reference_data(db)
    admin, new_admin_pwd = ensure_admin_account(db)
    all_perms = {p.code: p for p in db.query(Permission).all()}
    today = date.today()

    generated_creds: dict = {}
    if CREDS_FILE.exists():
        try:
            generated_creds = json.loads(CREDS_FILE.read_text(encoding="utf-8"))
        except Exception:
            generated_creds = {}
    generated_creds.setdefault("note", "Local development credentials only. Git-ignored. Never use in production.")
    if new_admin_pwd:
        generated_creds["admin"] = {"email": admin.email, "password": new_admin_pwd}
    else:
        generated_creds.setdefault("admin", {"email": admin.email, "password": "(existing password preserved)"})

    # 1. Departments
    dept_map: dict[str, Department] = {}
    for code, name, desc in DEFAULT_DEPARTMENTS:
        dept = db.query(Department).filter(Department.code == code).first()
        if not dept:
            dept = Department(code=code, name=name, description=desc, is_active=True, is_demo=True)
            db.add(dept)
            db.flush()
        dept_map[code] = dept

    # 2. Five Managers (including requested dev account manager@rajevo.local)
    manager_specs = [
        {
            "email": "manager@rajevo.local",
            "full_name": "Rajesh Verma",
            "designation": "IT Department Manager",
            "dept": "FSD",
            "is_tl": False,
            "tl_resp": None,
            "code": "RJ-MGR-000",
            "fixed_dev_pwd": "manager@1234",
            "perms": [
                "employees.view", "employees.edit", "employees.documents",
                "teams.manage", "teams.assign_employees", "teams.assign_leaders",
                "attendance.view", "attendance.manage", "attendance.correct", "attendance.gps_view",
                "leave.view", "leave.approve", "salary.view", "payroll.view",
                "requests.salary_revision", "requests.incentive", "requests.overtime",
                "tasks.create", "tasks.assign", "projects.create",
                "announcements.publish", "training.create", "reports.view", "recruitment.request",
            ],
        },
        {
            "email": "arjun.mehta@rajevo.in",
            "full_name": "Arjun Mehta",
            "designation": "Engineering Manager",
            "dept": "FSD",
            "is_tl": False,
            "tl_resp": None,
            "code": "RJ-MGR-001",
            "perms": [
                "employees.view", "employees.edit", "employees.documents",
                "teams.manage", "teams.assign_employees", "teams.assign_leaders",
                "attendance.view", "attendance.manage", "attendance.correct", "attendance.gps_view",
                "leave.view", "leave.approve", "salary.view", "payroll.view",
                "requests.salary_revision", "requests.incentive", "requests.overtime",
                "tasks.create", "tasks.assign", "projects.create",
                "announcements.publish", "training.create", "reports.view", "recruitment.request",
            ],
        },
        {
            "email": "priya.nair@rajevo.in",
            "full_name": "Priya Nair",
            "designation": "Team Leader — Frontend & UI",
            "dept": "FED",
            "is_tl": True,
            "tl_resp": "Leads Frontend Squad sprint planning, code reviews and UI quality",
            "code": "RJ-MGR-002",
            "perms": [
                "employees.view", "attendance.view", "leave.view",
                "tasks.create", "tasks.assign", "training.create",
            ],
        },
        {
            "email": "rohan.kulkarni@rajevo.in",
            "full_name": "Rohan Kulkarni",
            "designation": "Cloud & DevOps Manager",
            "dept": "DEVOPS",
            "is_tl": False,
            "tl_resp": None,
            "code": "RJ-MGR-003",
            "perms": [
                "employees.view", "employees.edit", "attendance.view", "attendance.correct",
                "leave.view", "leave.approve", "tasks.create", "tasks.assign",
                "projects.create", "reports.view", "requests.overtime",
            ],
        },
        {
            "email": "sneha.reddy@rajevo.in",
            "full_name": "Sneha Reddy",
            "designation": "Team Leader — QA & HR Ops",
            "dept": "QA",
            "is_tl": True,
            "tl_resp": "Leads Automation Testing quality gates and onboarding coordination",
            "code": "RJ-MGR-004",
            "perms": [
                "employees.view", "attendance.view", "leave.view",
                "tasks.create", "tasks.assign", "announcements.publish",
            ],
        },
    ]

    mgr_users: dict[str, User] = {}
    mgr_creds = generated_creds.get("managers", {})
    for spec in manager_specs:
        u = db.query(User).filter(User.email == spec["email"]).first()
        if not u:
            pwd = spec.get("fixed_dev_pwd") or generate_random_password(12)
            u = User(
                email=spec["email"],
                full_name=spec["full_name"],
                password_hash=hash_password(pwd),
                role="MANAGER",
                designation=spec["designation"],
                phone="+91-98450-10000",
                is_active=True,
                is_demo=True,
            )
            db.add(u)
            db.flush()
            mgr_creds[spec["email"]] = {"name": spec["full_name"], "designation": spec["designation"], "password": pwd}
            db.add(ManagerProfile(
                user_id=u.id,
                manager_code=spec["code"],
                department_id=dept_map[spec["dept"]].id,
                is_team_leader=spec["is_tl"],
                team_leader_responsibilities=spec["tl_resp"],
                is_demo=True,
            ))
            db.add(ManagerDepartmentAssignment(manager_user_id=u.id, department_id=dept_map[spec["dept"]].id))
            dept_map[spec["dept"]].head_manager_id = u.id
            for p_code in spec["perms"]:
                if p_code in all_perms:
                    db.add(UserPermission(user_id=u.id, permission_id=all_perms[p_code].id, granted=True, granted_by_id=admin.id))
        mgr_users[spec["email"]] = u
    generated_creds["managers"] = mgr_creds

    # 3. Teams (9 teams)
    team_specs = [
        ("T-FSD-A", "Core Platform Squad", "FSD", "arjun.mehta@rajevo.in", None),
        ("T-FSD-B", "PeopleHub Engineering", "FSD", "arjun.mehta@rajevo.in", None),
        ("T-FED-A", "UI Design Systems", "FED", "priya.nair@rajevo.in", "priya.nair@rajevo.in"),
        ("T-BED-A", "API & Data Services", "BED", "arjun.mehta@rajevo.in", None),
        ("T-DEVOPS", "Platform Reliability", "DEVOPS", "rohan.kulkarni@rajevo.in", None),
        ("T-CLOUD", "Cloud Architecture", "CLOUD", "rohan.kulkarni@rajevo.in", None),
        ("T-QA-A", "Automation QA Guild", "QA", "sneha.reddy@rajevo.in", "sneha.reddy@rajevo.in"),
        ("T-HR-A", "People Operations", "HR", "sneha.reddy@rajevo.in", None),
        ("T-FIN-A", "Finance & Payroll", "FIN", "arjun.mehta@rajevo.in", None),
    ]
    team_map: dict[str, Team] = {}
    for code, name, dept_code, mgr_email, tl_email in team_specs:
        t = db.query(Team).filter(Team.code == code).first()
        if not t:
            t = Team(
                code=code, name=name, department_id=dept_map[dept_code].id,
                manager_user_id=mgr_users[mgr_email].id,
                team_leader_user_id=mgr_users[tl_email].id if tl_email else None,
                is_active=True, is_demo=True,
            )
            db.add(t)
            db.flush()
        team_map[code] = t

    # 4. 24 fictional employees (Bengaluru, Karnataka, India)
    emp_specs = [
        ("RJ-EMP-1001", "Aarav Sharma", "Senior Full Stack Engineer", "FSD", "T-FSD-A", 1650000, "React, FastAPI, MySQL, Python"),
        ("RJ-EMP-1002", "Ananya Iyer", "Full Stack Engineer", "FSD", "T-FSD-A", 1200000, "JavaScript, React, Node, SQL"),
        ("RJ-EMP-1003", "Vikram Rao", "Full Stack Developer", "FSD", "T-FSD-B", 1100000, "Python, FastAPI, Tailwind"),
        ("RJ-EMP-1004", "Divya Menon", "Software Engineer", "FSD", "T-FSD-B", 950000, "React, REST APIs, Git"),
        ("RJ-EMP-1005", "Karthik Hegde", "Lead Frontend Engineer", "FED", "T-FED-A", 1500000, "React, TypeScript, Tailwind CSS"),
        ("RJ-EMP-1006", "Meera Krishnan", "Frontend Developer", "FED", "T-FED-A", 920000, "React, Vite, CSS, Accessibility"),
        ("RJ-EMP-1007", "Siddharth Jain", "UI Engineer", "FED", "T-FED-A", 880000, "JavaScript, Figma, Design Systems"),
        ("RJ-EMP-1008", "Neha Deshmukh", "Senior Backend Engineer", "BED", "T-BED-A", 1580000, "Python, FastAPI, SQLAlchemy, MySQL"),
        ("RJ-EMP-1009", "Rahul Verma", "Backend Engineer", "BED", "T-BED-A", 1150000, "Python, MySQL, Redis"),
        ("RJ-EMP-1010", "Pooja Shetty", "API Developer", "BED", "T-BED-A", 980000, "FastAPI, Pydantic, Security"),
        ("RJ-EMP-1011", "Aditya Joshi", "DevOps Engineer", "DEVOPS", "T-DEVOPS", 1320000, "Linux, CI/CD, GitHub Actions"),
        ("RJ-EMP-1012", "Kavya Murthy", "Site Reliability Engineer", "DEVOPS", "T-DEVOPS", 1420000, "Monitoring, Prometheus, Python"),
        ("RJ-EMP-1013", "Nikhil Bhat", "Cloud Engineer", "CLOUD", "T-CLOUD", 1380000, "Cloud Networking, IAM, Security"),
        ("RJ-EMP-1014", "Shruti Patil", "Associate Cloud Engineer", "CLOUD", "T-CLOUD", 860000, "Linux, Terraform, Cloud Basics"),
        ("RJ-EMP-1015", "Manish Tiwari", "Senior QA Engineer", "QA", "T-QA-A", 1120000, "Pytest, Selenium, API Testing"),
        ("RJ-EMP-1016", "Ritu Agarwal", "Automation Test Engineer", "QA", "T-QA-A", 890000, "Playwright, Vitest, QA"),
        ("RJ-EMP-1017", "Deepak Gowda", "QA Analyst", "QA", "T-QA-A", 720000, "Manual Testing, Regression"),
        ("RJ-EMP-1018", "Swati Kapoor", "HR Executive", "HR", "T-HR-A", 760000, "Onboarding, Employee Relations"),
        ("RJ-EMP-1019", "Kiran Kumar", "Talent Operations Specialist", "HR", "T-HR-A", 680000, "HR Ops, Policy, Compliance"),
        ("RJ-EMP-1020", "Varun Sundaram", "Senior Finance Analyst", "FIN", "T-FIN-A", 1250000, "Payroll, Compliance, Excel"),
        ("RJ-EMP-1021", "Ishita Bose", "Accounts Executive", "FIN", "T-FIN-A", 690000, "Accounting, GST, Reconciliations"),
        ("RJ-EMP-1022", "Pranav Kamath", "Junior Developer", "FSD", "T-FSD-B", 650000, "JavaScript, HTML, CSS"),
        ("RJ-EMP-1023", "Tanvi Kulkarni", "Frontend Intern", "FED", "T-FED-A", 420000, "React, Tailwind"),
        ("RJ-EMP-1024", "Suresh Babu", "Sales Executive", "SALES", "T-HR-A", 780000, "B2B Sales, CRM"),
    ]

    is_dev = get_settings().ENVIRONMENT.lower() == "development"
    default_kiosk_pin = (os.environ.get("DEMO_KIOSK_PIN") or f"{secrets.randbelow(900000) + 100000}") if is_dev else None
    emp_list: list[Employee] = []
    for idx, (code, name, desig, d_code, t_code, ctc, skills) in enumerate(emp_specs):
        email = f"{name.lower().replace(' ', '.')}@rajevo.in"
        emp = db.query(Employee).filter(Employee.employee_id == code).first()
        if not emp:
            team = team_map[t_code]
            emp_status = "ONBOARDING" if idx == 22 else ("OFFBOARDING" if idx == 23 else "ACTIVE")
            emp = Employee(
                employee_id=code,
                full_name=name,
                company_email=email,
                phone=f"+91-98451-{10000 + idx}",
                date_of_birth=date(1992 + (idx % 8), ((idx % 12) + 1), min(28, 5 + idx)),
                joining_date=today - timedelta(days=30 * (idx % 18 + 1)),
                designation=desig,
                employment_type="INTERN" if "Intern" in desig else "FULL_TIME",
                department_id=dept_map[d_code].id,
                team_id=team.id,
                reporting_manager_id=team.manager_user_id,
                team_leader_user_id=team.team_leader_user_id,
                employment_status=emp_status,
                work_location="Bengaluru, Karnataka, India",
                probation_status="CONFIRMED" if idx < 18 else "PROBATION",
                skills=skills,
                annual_ctc=ctc,
                monthly_gross=round(ctc / 12.0, 2),
                kiosk_pin_hash=hash_password(default_kiosk_pin) if default_kiosk_pin else None,
                is_active=True,
                is_demo=True,
            )
            db.add(emp)
            db.flush()
            parts = split_annual_ctc(ctc)
            db.add(SalaryStructure(
                employee_id=emp.id, effective_date=emp.joining_date,
                annual_ctc=parts["annual_ctc"], basic_monthly=parts["basic_monthly"],
                hra_monthly=parts["hra_monthly"], special_allowance=parts["special_allowance"],
                other_allowance=0, pf_deduction=parts["pf_deduction"],
                professional_tax=parts["professional_tax"], other_deduction=0,
                is_current=True, is_demo=True, created_by_id=admin.id,
            ))
        emp_list.append(emp)
    if default_kiosk_pin:
        generated_creds["demo_kiosk_pin"] = default_kiosk_pin


    # 5. Leave balances & sample applications
    leave_types = db.query(LeaveType).all()
    for emp in emp_list:
        for lt in leave_types:
            exists = db.query(LeaveBalance).filter(
                LeaveBalance.employee_id == emp.id, LeaveBalance.leave_type_id == lt.id, LeaveBalance.year == today.year
            ).first()
            if not exists:
                db.add(LeaveBalance(
                    employee_id=emp.id, leave_type_id=lt.id, year=today.year,
                    entitled_days=float(lt.annual_entitlement), used_days=2.0 if lt.code == "CASUAL" else 0.0,
                    pending_days=0.0, is_demo=True,
                ))
    if db.query(LeaveApplication).filter(LeaveApplication.is_demo == True).count() == 0 and leave_types:
        lt_annual = next((t for t in leave_types if t.code == "ANNUAL"), leave_types[0])
        lt_sick = next((t for t in leave_types if t.code == "SICK"), leave_types[0])
        db.add(LeaveApplication(
            employee_id=emp_list[1].id, leave_type_id=lt_annual.id,
            start_date=today + timedelta(days=3), end_date=today + timedelta(days=4),
            days_count=2.0, reason="Family event in Mysuru", status="PENDING", applied_by_id=admin.id, is_demo=True,
        ))
        db.add(LeaveApplication(
            employee_id=emp_list[5].id, leave_type_id=lt_sick.id,
            start_date=today, end_date=today,
            days_count=1.0, reason="Fever and rest advised", status="APPROVED",
            applied_by_id=admin.id, reviewed_by_id=admin.id, is_demo=True,
        ))
        db.add(LeaveApplication(
            employee_id=emp_list[8].id, leave_type_id=lt_annual.id,
            start_date=today + timedelta(days=7), end_date=today + timedelta(days=9),
            days_count=3.0, reason="Personal travel", status="PENDING", applied_by_id=admin.id, is_demo=True,
        ))

    # 6. Attendance history (clearly marked DEMO_GPS, is_demo=True)
    if db.query(AttendanceRecord).filter(AttendanceRecord.is_demo == True).count() == 0:
        for d_offset in range(0, 7):
            att_date = today - timedelta(days=d_offset)
            for idx, emp in enumerate(emp_list[:18]):
                status = "PRESENT"
                if idx == 5 and d_offset == 0:
                    continue
                if idx % 7 == 0 and d_offset % 2 == 0:
                    status = "LATE"
                db.add(AttendanceRecord(
                    employee_id=emp.id,
                    attendance_date=att_date,
                    check_in_at=datetime.combine(att_date, datetime.min.time(), tzinfo=timezone.utc) + timedelta(hours=4, minutes=10 if status == "LATE" else 0),
                    check_out_at=datetime.combine(att_date, datetime.min.time(), tzinfo=timezone.utc) + timedelta(hours=13),
                    working_hours=8.5 if status == "PRESENT" else 8.0,
                    status=status,
                    source="DEMO_GPS",
                    is_gps_verified=False,
                    notes="Demo attendance record (not live GPS verified)",
                    is_demo=True,
                ))
        db.add(AttendanceCorrection(
            employee_id=emp_list[2].id, attendance_date=today - timedelta(days=2),
            requested_status="PRESENT", reason="GPS signal weak near entrance (demo request)",
            status="PENDING", requested_by_id=admin.id, is_demo=True,
        ))

    # 7. Payroll periods (2 approved + 1 calculated)
    if db.query(PayrollPeriod).filter(PayrollPeriod.is_demo == True).count() == 0:
        for offset in (2, 1, 0):
            m = today.month - offset
            y = today.year
            while m <= 0:
                m += 12
                y -= 1
            last_day = calendar.monthrange(y, m)[1]
            p = PayrollPeriod(
                year=y, month=m, label=f"{calendar.month_name[m]} {y}",
                start_date=date(y, m, 1), end_date=date(y, m, last_day),
                status="APPROVED" if offset > 0 else "CALCULATED", is_demo=True,
            )
            db.add(p)
            db.flush()
            tg = td = tn = 0.0
            for emp in emp_list[:20]:
                ss = db.query(SalaryStructure).filter(SalaryStructure.employee_id == emp.id, SalaryStructure.is_current == True).first()
                if not ss:
                    continue
                calc = calculate_payroll_row(
                    float(ss.basic_monthly), float(ss.hra_monthly), float(ss.special_allowance),
                    0.0, float(ss.pf_deduction), float(ss.professional_tax), 0.0,
                )
                rec = PayrollRecord(
                    period_id=p.id, employee_id=emp.id, **calc,
                    payment_status="PAID" if offset == 2 else "PENDING", is_demo=True,
                )
                db.add(rec)
                db.flush()
                tg += calc["gross_salary"]
                td += calc["total_deductions"]
                tn += calc["net_salary"]
                if offset > 0:
                    db.add(Payslip(payroll_record_id=rec.id, payslip_number=f"RJ-PS-{y}{m:02d}-{emp.id:04d}", is_demo=True))
                if offset == 2:
                    db.add(PaymentRecord(
                        payroll_record_id=rec.id, amount_inr=calc["net_salary"],
                        reference_number=f"DEMO-UTR-{y}{m:02d}-{emp.id:04d}",
                        paid_on=date(y, m, last_day), recorded_by_id=admin.id, is_demo=True,
                    ))
            p.total_gross = round(tg, 2)
            p.total_deductions = round(td, 2)
            p.total_net = round(tn, 2)

    # 8. Projects, Tasks & Performance
    if db.query(Project).filter(Project.is_demo == True).count() == 0:
        p1 = Project(code="RJ-PRJ-001", name="Rajevo PeopleHub v1", department_id=dept_map["FSD"].id, team_id=team_map["T-FSD-B"].id, project_manager_id=mgr_users["arjun.mehta@rajevo.in"].id, start_date=today - timedelta(days=45), end_date=today + timedelta(days=45), status="ACTIVE", progress=72, is_demo=True)
        p2 = Project(code="RJ-PRJ-002", name="Design System Refresh", department_id=dept_map["FED"].id, team_id=team_map["T-FED-A"].id, project_manager_id=mgr_users["priya.nair@rajevo.in"].id, start_date=today - timedelta(days=20), end_date=today + timedelta(days=30), status="ACTIVE", progress=55, is_demo=True)
        p3 = Project(code="RJ-PRJ-003", name="CI/CD Automation Pipeline", department_id=dept_map["DEVOPS"].id, team_id=team_map["T-DEVOPS"].id, project_manager_id=mgr_users["rohan.kulkarni@rajevo.in"].id, start_date=today - timedelta(days=30), end_date=today + timedelta(days=15), status="ACTIVE", progress=84, is_demo=True)
        db.add_all([p1, p2, p3])
        db.flush()
        db.add_all([
            Task(project_id=p1.id, title="Verify GPS attendance radius tests", assigned_employee_id=emp_list[0].id, assigned_team_id=team_map["T-FSD-B"].id, priority="HIGH", deadline=today + timedelta(days=5), status="IN_PROGRESS", progress=60, created_by_id=admin.id, is_demo=True),
            Task(project_id=p1.id, title="Finalize payroll CSV export", assigned_employee_id=emp_list[2].id, assigned_team_id=team_map["T-FSD-B"].id, priority="MEDIUM", deadline=today - timedelta(days=2), status="IN_PROGRESS", progress=40, created_by_id=admin.id, is_demo=True),
            Task(project_id=p2.id, title="Audit responsive tables at 360px", assigned_employee_id=emp_list[5].id, assigned_team_id=team_map["T-FED-A"].id, priority="HIGH", deadline=today + timedelta(days=3), status="TODO", progress=0, created_by_id=admin.id, is_demo=True),
            Task(project_id=p3.id, title="Add automated pytest coverage", assigned_employee_id=emp_list[14].id, assigned_team_id=team_map["T-QA-A"].id, priority="MEDIUM", deadline=today + timedelta(days=10), status="DONE", progress=100, created_by_id=admin.id, is_demo=True),
        ])
        db.add(PerformanceReview(
            employee_id=emp_list[0].id, review_period="Q4 2026",
            goals="Deliver modular FastAPI APIs and mentor junior engineers",
            achievements="Completed PeopleHub core architecture",
            manager_feedback="Consistent delivery and strong code quality",
            rating=None, status="DRAFT", reviewer_user_id=mgr_users["arjun.mehta@rajevo.in"].id, is_demo=True,
        ))

    # 9. Training, Announcements, Meetings, Knowledge Base
    if db.query(TrainingProgram).filter(TrainingProgram.is_demo == True).count() == 0:
        tr_titles = [
            ("React and FastAPI", "Modern full-stack web architecture", "Arjun Mehta", "FSD"),
            ("Python Development", "Clean Python 3.13 patterns and testing", "Neha Deshmukh", "BED"),
            ("Docker and Kubernetes", "Container fundamentals and orchestration", "Rohan Kulkarni", "DEVOPS"),
            ("AWS Fundamentals", "Core cloud concepts and IAM security", "Nikhil Bhat", "CLOUD"),
            ("Automation Testing", "End-to-end API and UI test suites", "Sneha Reddy", "QA"),
        ]
        for title, desc, trainer, d_code in tr_titles:
            tr = TrainingProgram(
                title=title, description=desc, trainer_name=trainer,
                department_id=dept_map[d_code].id, start_date=today + timedelta(days=10),
                end_date=today + timedelta(days=20), status="SCHEDULED", is_demo=True, created_by_id=admin.id,
            )
            db.add(tr)
            db.flush()
            db.add(TrainingEnrollment(program_id=tr.id, employee_id=emp_list[0].id, is_demo=True))

    if db.query(Announcement).filter(Announcement.is_demo == True).count() == 0:
        db.add_all([
            Announcement(title="Welcome to Rajevo PeopleHub", description="Our unified Employee Management System for Rajevo Private Limited (Bengaluru) is now live for internal testing.", category="COMPANY", audience_scope="ALL", publish_date=today, is_active=True, published_by_id=admin.id, is_demo=True),
            Announcement(title="Attendance Geofence Notice", description="Initial development office geofence is set to 1,000 metres around BTM 2nd Stage. Please verify GPS permissions on the attendance kiosk.", category="POLICY", audience_scope="ALL", publish_date=today, is_active=True, published_by_id=admin.id, is_demo=True),
            Announcement(title="Upcoming Full-Stack Training", description="React and FastAPI workshop begins next week for Engineering teams.", category="TRAINING", audience_scope="DEPARTMENT", department_id=dept_map["FSD"].id, publish_date=today, is_active=True, published_by_id=admin.id, is_demo=True),
        ])

    if db.query(Meeting).filter(Meeting.is_demo == True).count() == 0:
        db.add_all([
            Meeting(title="Weekly Engineering Sync", description="Sprint review and blocker check", department_id=dept_map["FSD"].id, scheduled_at=utc_now() + timedelta(days=2), duration_minutes=45, location="Bengaluru Office — Boardroom", organized_by_id=admin.id, is_demo=True),
            Meeting(title="Monthly HR & Payroll Review", description="Review pending leave and payroll approvals", department_id=dept_map["FIN"].id, scheduled_at=utc_now() + timedelta(days=5), duration_minutes=60, location="Bengaluru Office — Conf B", organized_by_id=admin.id, is_demo=True),
        ])

    if db.query(KnowledgeArticle).filter(KnowledgeArticle.is_demo == True).count() == 0:
        db.add(KnowledgeArticle(title="Leave Policy Overview — Bengaluru Office", category="Policy", content="Annual Leave: 18 days/year, Sick Leave: 12 days/year, Casual Leave: 8 days/year. Submit leave requests in advance for manager/admin review.", created_by_id=admin.id, is_demo=True))

    # 10. Recruitment, Onboarding, Offboarding & Sample Manager Request
    if db.query(JobOpening).filter(JobOpening.is_demo == True).count() == 0:
        job = JobOpening(code="RJ-JOB-001", title="Senior React & FastAPI Engineer", department_id=dept_map["FSD"].id, required_skills="React, Vite, FastAPI, MySQL", openings_count=2, status="OPEN", created_by_id=admin.id, is_demo=True)
        db.add(job)
        db.flush()
        db.add_all([
            Candidate(job_opening_id=job.id, full_name="Gaurav Menon", email="gaurav.menon@example.in", phone="+91-99001-22334", stage="INTERVIEW", expected_ctc=1800000, is_demo=True),
            Candidate(job_opening_id=job.id, full_name="Nandini Rao", email="nandini.rao@example.in", phone="+91-99001-55667", stage="SELECTED", expected_ctc=1650000, is_demo=True),
        ])

    if db.query(OnboardingRecord).filter(OnboardingRecord.is_demo == True).count() == 0:
        db.add(OnboardingRecord(employee_id=emp_list[22].id, full_name=emp_list[22].full_name, email=emp_list[22].company_email, joining_date=today, department_id=dept_map["FED"].id, offer_status="ACCEPTED", documents_verified=True, account_provisioned=False, status="IN_PROGRESS", is_demo=True))

    if db.query(OffboardingRecord).filter(OffboardingRecord.is_demo == True).count() == 0:
        db.add(OffboardingRecord(employee_id=emp_list[23].id, resignation_date=today - timedelta(days=10), last_working_date=today + timedelta(days=20), notice_period_days=30, assets_returned=False, access_revoked=False, final_settlement_status="PENDING", status="IN_PROGRESS", is_demo=True))

    if db.query(ApprovalRequest).filter(ApprovalRequest.is_demo == True).count() == 0:
        db.add(ApprovalRequest(
            request_type="SALARY_REVISION",
            employee_id=emp_list[0].id,
            requested_by_id=mgr_users["arjun.mehta@rajevo.in"].id,
            title="Salary Revision Recommendation — Aarav Sharma",
            details="Strong delivery across PeopleHub backend and mentoring junior devs. Recommending 10% revision.",
            status="PENDING",
            is_demo=True,
        ))

    meta = db.query(DemoSeedMeta).first()
    if not meta:
        meta = DemoSeedMeta()
        db.add(meta)
    meta.last_seeded_at = utc_now()
    meta.seeded_by_id = actor.id if actor else admin.id
    meta.notes = "Idempotent demo seed completed for Rajevo Private Limited (Bengaluru)."

    log_audit(db, "SEED_DEMO_DATA", "DemoData", None, actor.id if actor else admin.id, actor.email if actor else admin.email, "Seeded/verified demo data")
    db.commit()

    CREDS_FILE.write_text(json.dumps(generated_creds, indent=2), encoding="utf-8")
    return get_demo_status(db)


def get_demo_status(db: Session) -> dict:
    meta = db.query(DemoSeedMeta).first()
    counts = {
        "managers": db.query(User).filter(User.role == "MANAGER", User.is_demo == True).count(),
        "departments": db.query(Department).filter(Department.is_demo == True).count(),
        "teams": db.query(Team).filter(Team.is_demo == True).count(),
        "employees": db.query(Employee).filter(Employee.is_demo == True).count(),
        "attendance_records": db.query(AttendanceRecord).filter(AttendanceRecord.is_demo == True).count(),
        "leave_applications": db.query(LeaveApplication).filter(LeaveApplication.is_demo == True).count(),
        "payroll_periods": db.query(PayrollPeriod).filter(PayrollPeriod.is_demo == True).count(),
        "projects": db.query(Project).filter(Project.is_demo == True).count(),
        "tasks": db.query(Task).filter(Task.is_demo == True).count(),
        "training_programs": db.query(TrainingProgram).filter(TrainingProgram.is_demo == True).count(),
        "announcements": db.query(Announcement).filter(Announcement.is_demo == True).count(),
        "candidates": db.query(Candidate).filter(Candidate.is_demo == True).count(),
    }
    return {
        "last_seeded_at": meta.last_seeded_at.isoformat() if meta and meta.last_seeded_at else None,
        "last_reset_at": meta.last_reset_at.isoformat() if meta and meta.last_reset_at else None,
        "demo_counts": counts,
        "real_employees_preserved": db.query(Employee).filter(Employee.is_demo == False).count(),
        "real_users_preserved": db.query(User).filter(User.is_demo == False).count(),
        "credentials_file": "backend/.demo_credentials.local.json" if CREDS_FILE.exists() else None,
        "consistency_ok": True,
    }


def reset_demo_data(db: Session, actor: User) -> dict:
    """Safely delete ONLY records marked is_demo=True. Never touches real records or Admin accounts."""
    for model in (
        ApprovalRequest, OffboardingRecord, OnboardingRecord,
        Candidate, JobOpening, KnowledgeArticle, Meeting, Announcement,
        TrainingEnrollment, TrainingProgram, PerformanceReview, Task, Project,
        PaymentRecord, Payslip, PayrollRecord, PayrollPeriod, SalaryStructure,
        LeaveApplication, LeaveBalance, AttendanceCorrection, AttendanceRecord,
        Employee, Team, ManagerProfile,
    ):
        db.query(model).filter(model.is_demo == True).delete(synchronize_session=False)

    # Remove demo department assignments linked to demo managers
    demo_mgr_ids = [u.id for u in db.query(User.id).filter(User.role == "MANAGER", User.is_demo == True).all()]
    if demo_mgr_ids:
        db.query(ManagerDepartmentAssignment).filter(ManagerDepartmentAssignment.manager_user_id.in_(demo_mgr_ids)).delete(synchronize_session=False)
        db.query(UserPermission).filter(UserPermission.user_id.in_(demo_mgr_ids)).delete(synchronize_session=False)
    db.query(User).filter(User.role == "MANAGER", User.is_demo == True).delete(synchronize_session=False)
    db.query(Department).filter(Department.is_demo == True).delete(synchronize_session=False)

    meta = db.query(DemoSeedMeta).first()
    if not meta:
        meta = DemoSeedMeta()
        db.add(meta)
    meta.last_reset_at = utc_now()
    log_audit(db, "RESET_DEMO_DATA", "DemoData", None, actor.id, actor.email, "Deleted only is_demo=True records")
    db.commit()
    return get_demo_status(db)
