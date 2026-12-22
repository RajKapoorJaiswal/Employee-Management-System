from datetime import date, timedelta
from collections import Counter, defaultdict
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import (
    get_current_user, get_manager_department_ids, get_manager_team_ids,
    get_scoped_employee_ids, has_permission, require_admin,
)
from app.models.auth import User
from app.models.attendance import AttendanceCorrection, AttendanceRecord
from app.models.engagement import Announcement, Meeting, TrainingProgram
from app.models.leave import LeaveApplication
from app.models.lifecycle import ApprovalRequest, AuditLog
from app.models.operations import Project, Task
from app.models.organization import Department, Employee, Team
from app.models.payroll import PayrollPeriod, SalaryStructure

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("/admin")
def admin_dashboard(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    today = date.today()
    employees = db.query(Employee).all()
    emp_map = {e.id: e for e in employees}
    depts = db.query(Department).all()
    dept_map = {d.id: d.name for d in depts}
    teams = db.query(Team).all()
    team_map = {t.id: t.name for t in teams}
    managers_count = db.query(User).filter(User.role == "MANAGER").count()

    total_employees = len(employees)
    active_employees = sum(1 for e in employees if e.is_active and e.employment_status == "ACTIVE")
    inactive_employees = sum(1 for e in employees if not e.is_active or e.employment_status in ("INACTIVE", "EXITED"))
    onboarding_count = sum(1 for e in employees if e.employment_status == "ONBOARDING")
    offboarding_count = sum(1 for e in employees if e.employment_status == "OFFBOARDING")
    new_joiners = sum(1 for e in employees if e.joining_date and e.joining_date >= today - timedelta(days=30))

    today_att = db.query(AttendanceRecord).filter(AttendanceRecord.attendance_date == today).all()
    present_today = sum(1 for a in today_att if a.status in ("PRESENT", "LATE", "HALF_DAY"))
    late_today = sum(1 for a in today_att if a.status == "LATE")
    on_leave_today = db.query(LeaveApplication).filter(
        LeaveApplication.status == "APPROVED",
        LeaveApplication.start_date <= today,
        LeaveApplication.end_date >= today,
    ).count()
    absent_today = max(0, active_employees - present_today - on_leave_today) if active_employees else 0

    pending_leaves = db.query(LeaveApplication).filter(LeaveApplication.status == "PENDING").count()
    pending_corrections = db.query(AttendanceCorrection).filter(AttendanceCorrection.status == "PENDING").count()
    pending_approvals = db.query(ApprovalRequest).filter(ApprovalRequest.status == "PENDING").count()

    latest_period = db.query(PayrollPeriod).order_by(PayrollPeriod.year.desc(), PayrollPeriod.month.desc()).first()
    monthly_payroll = float(latest_period.total_net) if latest_period else 0.0
    pending_payroll_approvals = db.query(PayrollPeriod).filter(PayrollPeriod.status.in_(["DRAFT", "CALCULATED"])).count()

    # Charts
    dept_counts = Counter(dept_map.get(e.department_id, "Unassigned") for e in employees if e.is_active)
    desig_counts = Counter(e.designation for e in employees if e.is_active)
    team_counts = Counter(team_map.get(e.team_id, "Unassigned") for e in employees if e.is_active)

    # Attendance trend (last 7 days or recent 10 dates)
    att_rows = db.query(AttendanceRecord).filter(AttendanceRecord.attendance_date >= today - timedelta(days=30)).all()
    att_by_month = defaultdict(lambda: {"present": 0, "late": 0, "absent": 0})
    for a in att_rows:
        key = a.attendance_date.strftime("%d %b")
        if a.status == "PRESENT":
            att_by_month[key]["present"] += 1
        elif a.status == "LATE":
            att_by_month[key]["late"] += 1
        elif a.status == "ABSENT":
            att_by_month[key]["absent"] += 1
    attendance_trend = [
        {"label": k, **v} for k, v in sorted(att_by_month.items(), key=lambda x: x[0])[-14:]
    ]

    # Leave trend by month
    leave_rows = db.query(LeaveApplication).all()
    leave_by_month = defaultdict(int)
    for lv in leave_rows:
        leave_by_month[lv.start_date.strftime("%b %Y")] += 1
    leave_trend = [{"label": k, "count": v} for k, v in list(leave_by_month.items())[-6:]]

    # Payroll trend
    periods = db.query(PayrollPeriod).order_by(PayrollPeriod.year.asc(), PayrollPeriod.month.asc()).all()
    payroll_trend = [
        {"label": p.label, "gross": float(p.total_gross), "net": float(p.total_net)}
        for p in periods[-6:]
    ]

    # Joining trend
    join_by_month = defaultdict(lambda: {"joined": 0, "exited": 0})
    for e in employees:
        if e.joining_date:
            join_by_month[e.joining_date.strftime("%b %Y")]["joined"] += 1
        if e.exit_date:
            join_by_month[e.exit_date.strftime("%b %Y")]["exited"] += 1
    joining_trend = [{"label": k, **v} for k, v in list(join_by_month.items())[-6:]]

    # Project & Task progress
    projects = db.query(Project).all()
    tasks = db.query(Task).all()
    overdue_tasks = [
        {
            "id": t.id,
            "title": t.title,
            "deadline": t.deadline.isoformat() if t.deadline else None,
            "priority": t.priority,
            "status": t.status,
            "assignee": emp_map[t.assigned_employee_id].full_name if t.assigned_employee_id in emp_map else "Unassigned",
        }
        for t in tasks
        if t.deadline and t.deadline < today and t.status != "DONE"
    ][:8]

    project_progress = [
        {"name": p.name[:22], "progress": p.progress, "status": p.status}
        for p in projects[:8]
    ]

    # Recent activities (Audit logs)
    recent_logs = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(10).all()
    recent_activities = [
        {
            "id": l.id,
            "action": l.action,
            "entity_type": l.entity_type,
            "actor_email": l.actor_email,
            "details": l.details,
            "created_at": l.created_at.isoformat() if l.created_at else None,
        }
        for l in recent_logs
    ]

    # Upcoming announcements & meetings
    announcements = db.query(Announcement).filter(Announcement.is_active == True).order_by(Announcement.publish_date.desc()).limit(5).all()
    meetings = db.query(Meeting).order_by(Meeting.scheduled_at.asc()).limit(5).all()

    # Employees on leave today
    active_leaves = db.query(LeaveApplication).filter(
        LeaveApplication.status == "APPROVED",
        LeaveApplication.start_date <= today,
        LeaveApplication.end_date >= today,
    ).limit(8).all()
    employees_on_leave_list = [
        {
            "id": lv.id,
            "employee_name": emp_map[lv.employee_id].full_name if lv.employee_id in emp_map else "Unknown",
            "start_date": lv.start_date.isoformat(),
            "end_date": lv.end_date.isoformat(),
        }
        for lv in active_leaves
    ]

    # Upcoming birthdays & anniversaries (within 45 days)
    upcoming_events = []
    for e in employees:
        if not e.is_active:
            continue
        if e.date_of_birth:
            bday = e.date_of_birth.replace(year=today.year)
            if bday < today:
                bday = bday.replace(year=today.year + 1)
            if (bday - today).days <= 45:
                upcoming_events.append({"type": "Birthday", "employee_name": e.full_name, "date": bday.isoformat()})
        if e.joining_date and e.joining_date.year < today.year:
            ann = e.joining_date.replace(year=today.year)
            if ann < today:
                ann = ann.replace(year=today.year + 1)
            if (ann - today).days <= 45:
                years = ann.year - e.joining_date.year
                upcoming_events.append({"type": f"{years}Y Work Anniversary", "employee_name": e.full_name, "date": ann.isoformat()})
    upcoming_events.sort(key=lambda x: x["date"])

    teams_without_manager = sum(1 for t in teams if not t.manager_user_id)
    employees_without_team = sum(1 for e in employees if e.is_active and not e.team_id)
    unmarked_attendance_today = max(0, active_employees - len(today_att))

    return {
        "stats": {
            "total_employees": total_employees,
            "active_employees": active_employees,
            "inactive_employees": inactive_employees,
            "total_managers": managers_count,
            "total_departments": len(depts),
            "total_teams": len(teams),
            "teams_without_manager": teams_without_manager,
            "employees_without_team": employees_without_team,
            "unmarked_attendance_today": unmarked_attendance_today,
            "present_today": present_today,
            "absent_today": absent_today,
            "employees_on_leave": on_leave_today,
            "late_arrivals": late_today,
            "pending_leave_requests": pending_leaves,
            "pending_attendance_corrections": pending_corrections,
            "pending_manager_requests": pending_approvals,
            "monthly_payroll_amount": monthly_payroll,
            "pending_payroll_approvals": pending_payroll_approvals,
            "new_joiners": new_joiners,
            "onboarding_count": onboarding_count,
            "offboarding_count": offboarding_count,
        },
        "charts": {
            "department_headcount": [{"name": k, "value": v} for k, v in dept_counts.most_common()],
            "designation_headcount": [{"name": k, "value": v} for k, v in desig_counts.most_common(8)],
            "team_headcount": [{"name": k, "value": v} for k, v in team_counts.most_common(10)],
            "attendance_trend": attendance_trend,
            "leave_trend": leave_trend,
            "joining_trend": joining_trend,
            "payroll_trend": payroll_trend,
            "project_progress": project_progress,
        },
        "sections": {
            "recent_activities": recent_activities,
            "employees_on_leave": employees_on_leave_list,
            "overdue_tasks": overdue_tasks,
            "upcoming_events": upcoming_events[:8],
            "recent_announcements": [
                {"id": a.id, "title": a.title, "category": a.category, "publish_date": a.publish_date.isoformat()}
                for a in announcements
            ],
            "upcoming_meetings": [
                {"id": m.id, "title": m.title, "scheduled_at": m.scheduled_at.isoformat(), "location": m.location}
                for m in meetings
            ],
        },
    }


@router.get("/manager")
def manager_dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    today = date.today()
    emp_ids = get_scoped_employee_ids(db, user)
    dept_ids = get_manager_department_ids(db, user)
    team_ids = get_manager_team_ids(db, user)

    employees = db.query(Employee).filter(Employee.id.in_(emp_ids)).all() if emp_ids else []
    emp_map = {e.id: e for e in employees}

    today_att = (
        db.query(AttendanceRecord)
        .filter(AttendanceRecord.attendance_date == today, AttendanceRecord.employee_id.in_(emp_ids))
        .all()
        if emp_ids
        else []
    )
    present_today = sum(1 for a in today_att if a.status in ("PRESENT", "LATE", "HALF_DAY"))
    on_leave_today = (
        db.query(LeaveApplication)
        .filter(
            LeaveApplication.status == "APPROVED",
            LeaveApplication.start_date <= today,
            LeaveApplication.end_date >= today,
            LeaveApplication.employee_id.in_(emp_ids),
        )
        .count()
        if emp_ids
        else 0
    )
    active_count = sum(1 for e in employees if e.is_active)
    absent_today = max(0, active_count - present_today - on_leave_today) if active_count else 0

    pending_leaves = (
        db.query(LeaveApplication)
        .filter(LeaveApplication.status == "PENDING", LeaveApplication.employee_id.in_(emp_ids))
        .count()
        if emp_ids
        else 0
    )
    pending_corrections = (
        db.query(AttendanceCorrection)
        .filter(AttendanceCorrection.status == "PENDING", AttendanceCorrection.employee_id.in_(emp_ids))
        .count()
        if emp_ids
        else 0
    )

    tasks_q = db.query(Task)
    if emp_ids or team_ids:
        tasks = [
            t for t in tasks_q.all()
            if (t.assigned_employee_id in emp_ids) or (t.assigned_team_id in team_ids)
        ]
    else:
        tasks = []
    done_tasks = sum(1 for t in tasks if t.status == "DONE")
    overdue_tasks = [
        {
            "id": t.id,
            "title": t.title,
            "deadline": t.deadline.isoformat() if t.deadline else None,
            "priority": t.priority,
            "status": t.status,
            "assignee": emp_map[t.assigned_employee_id].full_name if t.assigned_employee_id in emp_map else "Team",
        }
        for t in tasks
        if t.deadline and t.deadline < today and t.status != "DONE"
    ]

    announcements = db.query(Announcement).filter(Announcement.is_active == True).order_by(Announcement.publish_date.desc()).limit(5).all()
    trainings = db.query(TrainingProgram).order_by(TrainingProgram.start_date.asc()).limit(5).all()
    my_requests = db.query(ApprovalRequest).filter(ApprovalRequest.requested_by_id == user.id).order_by(ApprovalRequest.created_at.desc()).limit(5).all()

    return {
        "stats": {
            "assigned_departments": len(dept_ids),
            "assigned_teams": len(team_ids),
            "assigned_employees": active_count,
            "present_today": present_today,
            "absent_today": absent_today,
            "unmarked_today": max(0, active_count - len(today_att)),
            "employees_on_leave": on_leave_today,
            "pending_leave_requests": pending_leaves,
            "pending_correction_requests": pending_corrections,
            "total_tasks": len(tasks),
            "completed_tasks": done_tasks,
            "overdue_tasks_count": len(overdue_tasks),
        },
        "sections": {
            "overdue_tasks": overdue_tasks[:6],
            "announcements": [
                {"id": a.id, "title": a.title, "category": a.category, "publish_date": a.publish_date.isoformat()}
                for a in announcements
            ],
            "upcoming_training": [
                {"id": tr.id, "title": tr.title, "trainer_name": tr.trainer_name, "start_date": tr.start_date.isoformat() if tr.start_date else None}
                for tr in trainings
            ],
            "recent_requests": [
                {"id": r.id, "title": r.title, "request_type": r.request_type, "status": r.status, "created_at": r.created_at.isoformat()}
                for r in my_requests
            ],
        },
    }


@router.get("/manager/compensation")
def manager_compensation_overview(
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Company-wide compensation overview restricted to Admin only."""

    emp_ids = get_scoped_employee_ids(db, user)
    if not emp_ids:
        return {
            "summary": {
                "total_employees": 0,
                "configured_count": 0,
                "total_annual_ctc": 0.0,
                "total_monthly_gross": 0.0,
                "total_monthly_employer_cost": 0.0,
                "avg_annual_ctc": None,
                "avg_monthly_gross": None,
            },
            "employees": [],
        }

    employees = db.query(Employee).filter(Employee.id.in_(emp_ids)).order_by(Employee.full_name.asc()).all()
    dept_map = {d.id: d.name for d in db.query(Department).all()}
    ss_map = {
        s.employee_id: s
        for s in db.query(SalaryStructure)
        .filter(SalaryStructure.employee_id.in_(emp_ids), SalaryStructure.is_current == True)
        .all()
    }

    total_annual_ctc = 0.0
    total_monthly_gross = 0.0
    total_monthly_employer_cost = 0.0
    configured_count = 0
    rows = []

    for emp in employees:
        ss = ss_map.get(emp.id)
        if ss:
            annual_ctc = float(ss.annual_ctc)
            basic = float(ss.basic_monthly)
            hra = float(ss.hra_monthly)
            special = float(ss.special_allowance)
            other_all = float(ss.other_allowance)
            pf_emp = float(ss.pf_deduction)
            pt = float(ss.professional_tax)
            other_ded = float(ss.other_deduction)
            monthly_gross = round(basic + hra + special + other_all, 2)
            total_ded = round(pf_emp + pt + other_ded, 2)
            take_home = round(max(0.0, monthly_gross - total_ded), 2)
            # Standard employer PF matching contribution as configured employer cost
            employer_cost = round(pf_emp, 2)
            status = "CONFIGURED"
            effective_date = ss.effective_date.isoformat() if ss.effective_date else None
            total_annual_ctc += annual_ctc
            total_monthly_gross += monthly_gross
            total_monthly_employer_cost += employer_cost
            configured_count += 1
        elif emp.annual_ctc is not None and float(emp.annual_ctc) > 0:
            annual_ctc = float(emp.annual_ctc)
            monthly_gross = float(emp.monthly_gross) if emp.monthly_gross is not None else None
            basic = hra = special = other_all = pf_emp = pt = other_ded = employer_cost = take_home = total_ded = None
            status = "CTC_ONLY"
            effective_date = None
            total_annual_ctc += annual_ctc
            if monthly_gross is not None:
                total_monthly_gross += monthly_gross
            configured_count += 1
        else:
            annual_ctc = monthly_gross = basic = hra = special = other_all = None
            pf_emp = pt = other_ded = employer_cost = take_home = total_ded = None
            status = "NOT_CONFIGURED"
            effective_date = None

        rows.append({
            "id": emp.id,
            "employee_id": emp.employee_id,
            "full_name": emp.full_name,
            "department_id": emp.department_id,
            "department_name": dept_map.get(emp.department_id, "Unassigned"),
            "designation": emp.designation,
            "annual_ctc": annual_ctc,
            "monthly_gross": monthly_gross,
            "basic_monthly": basic,
            "hra_monthly": hra,
            "allowances_monthly": round((special or 0.0) + (other_all or 0.0), 2) if special is not None else None,
            "employer_contributions": employer_cost,
            "pf_deduction": pf_emp,
            "professional_tax": pt,
            "other_deduction": other_ded,
            "total_deductions": total_ded,
            "estimated_take_home": take_home,
            "monthly_employer_cost": round(monthly_gross + (employer_cost or 0.0), 2) if monthly_gross is not None else None,
            "effective_date": effective_date,
            "compensation_status": status,
        })

    return {
        "summary": {
            "total_employees": len(employees),
            "configured_count": configured_count,
            "total_annual_ctc": round(total_annual_ctc, 2),
            "total_monthly_gross": round(total_monthly_gross, 2),
            "total_monthly_employer_cost": round(total_monthly_employer_cost, 2),
            "avg_annual_ctc": round(total_annual_ctc / configured_count, 2) if configured_count else None,
            "avg_monthly_gross": round(total_monthly_gross / configured_count, 2) if configured_count else None,
        },
        "employees": rows,
    }
