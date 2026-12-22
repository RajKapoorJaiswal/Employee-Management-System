from datetime import date, datetime
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import (
    get_current_user, get_manager_team_ids, get_scoped_employee_ids, has_permission, require_admin,
)
from app.models.auth import User
from app.models.lifecycle import OnboardingRecord
from app.models.operations import (
    Candidate, JobOpening, PerformanceReview, Project, Task, TaskComment,
)
from app.models.organization import Department, Employee, Team
from app.services.audit import log_audit

router = APIRouter(prefix="/api/operations", tags=["Recruitment, Projects, Tasks & Performance"])


class JobPayload(BaseModel):
    code: str
    title: str
    department_id: int | None = None
    description: str | None = None
    required_skills: str | None = None
    openings_count: int = 1
    status: str = "OPEN"


class CandidatePayload(BaseModel):
    job_opening_id: int
    full_name: str
    email: str
    phone: str | None = None
    stage: str = "APPLIED"
    expected_ctc: float | None = None
    interview_feedback: str | None = None


class CandidateStagePayload(BaseModel):
    stage: str
    interview_feedback: str | None = None


class ProjectPayload(BaseModel):
    code: str
    name: str
    description: str | None = None
    department_id: int | None = None
    team_id: int | None = None
    project_manager_id: int | None = None
    start_date: date | None = None
    end_date: date | None = None
    status: str = "ACTIVE"
    progress: int = 0


class TaskPayload(BaseModel):
    project_id: int | None = None
    title: str
    description: str | None = None
    assigned_employee_id: int | None = None
    assigned_to_manager_id: int | None = None
    assigned_team_id: int | None = None
    priority: str = "MEDIUM"
    start_date: date | None = None
    deadline: date | None = None
    status: str = "TODO"
    progress: int = 0


class TaskReviewPayload(BaseModel):
    decision: str  # APPROVED / REJECTED
    comment: str | None = None


class TaskSubmitPayload(BaseModel):
    comment: str | None = None


class TaskCommentPayload(BaseModel):
    comment: str


class PerformanceReviewPayload(BaseModel):
    employee_id: int
    review_period: str
    goals: str | None = None
    objectives: str | None = None
    achievements: str | None = None
    skill_development: str | None = None
    manager_feedback: str | None = None
    rating: int | None = None
    status: str = "DRAFT"


# --- RECRUITMENT ---
@router.get("/jobs")
def list_jobs(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    dept_map = {d.id: d.name for d in db.query(Department).all()}
    rows = db.query(JobOpening).order_by(JobOpening.created_at.desc()).all()
    return [
        {
            "id": j.id, "code": j.code, "title": j.title, "department_id": j.department_id,
            "department_name": dept_map.get(j.department_id), "description": j.description,
            "required_skills": j.required_skills, "openings_count": j.openings_count,
            "status": j.status, "candidates_count": db.query(Candidate).filter(Candidate.job_opening_id == j.id).count(),
            "is_demo": j.is_demo,
        }
        for j in rows
    ]


@router.post("/jobs", status_code=201)
def create_job(payload: JobPayload, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    code = payload.code.strip().upper()
    if db.query(JobOpening).filter(JobOpening.code == code).first():
        raise HTTPException(status_code=400, detail="Job code already exists")
    j = JobOpening(**payload.model_dump(exclude={"code"}), code=code, created_by_id=admin.id)
    db.add(j)
    db.commit()
    db.refresh(j)
    return {"id": j.id, "code": j.code}


@router.get("/candidates")
def list_candidates(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    job_map = {j.id: j.title for j in db.query(JobOpening).all()}
    rows = db.query(Candidate).order_by(Candidate.created_at.desc()).all()
    return [
        {
            "id": c.id, "job_opening_id": c.job_opening_id, "job_title": job_map.get(c.job_opening_id),
            "full_name": c.full_name, "email": c.email, "phone": c.phone, "stage": c.stage,
            "expected_ctc": float(c.expected_ctc) if c.expected_ctc else None,
            "interview_feedback": c.interview_feedback, "is_demo": c.is_demo,
        }
        for c in rows
    ]


@router.post("/candidates", status_code=201)
def create_candidate(payload: CandidatePayload, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    c = Candidate(**payload.model_dump())
    db.add(c)
    db.commit()
    db.refresh(c)
    return {"id": c.id}


@router.post("/candidates/{candidate_id}/stage")
def update_candidate_stage(candidate_id: int, payload: CandidateStagePayload, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    c = db.query(Candidate).filter(Candidate.id == candidate_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Candidate not found")
    c.stage = payload.stage.upper()
    if payload.interview_feedback is not None:
        c.interview_feedback = payload.interview_feedback
    if c.stage == "ONBOARDING":
        existing_ob = db.query(OnboardingRecord).filter(OnboardingRecord.candidate_id == c.id).first()
        if not existing_ob:
            job = db.query(JobOpening).filter(JobOpening.id == c.job_opening_id).first()
            db.add(OnboardingRecord(
                candidate_id=c.id, full_name=c.full_name, email=c.email,
                joining_date=date.today(), department_id=job.department_id if job else None,
                offer_status="OFFERED", status="IN_PROGRESS",
            ))
    log_audit(db, "UPDATE_CANDIDATE_STAGE", "Candidate", str(c.id), admin.id, admin.email, c.stage)
    db.commit()
    return {"message": f"Candidate moved to {c.stage}"}


# --- PROJECTS ---
@router.get("/projects")
def list_projects(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    dept_map = {d.id: d.name for d in db.query(Department).all()}
    team_map = {t.id: t.name for t in db.query(Team).all()}
    user_map = {u.id: u.full_name for u in db.query(User).all()}
    rows = db.query(Project).order_by(Project.created_at.desc()).all()
    return [
        {
            "id": p.id, "code": p.code, "name": p.name, "description": p.description,
            "department_id": p.department_id, "department_name": dept_map.get(p.department_id),
            "team_id": p.team_id, "team_name": team_map.get(p.team_id),
            "project_manager_name": user_map.get(p.project_manager_id),
            "start_date": p.start_date.isoformat() if p.start_date else None,
            "end_date": p.end_date.isoformat() if p.end_date else None,
            "status": p.status, "progress": p.progress,
            "tasks_count": db.query(Task).filter(Task.project_id == p.id).count(),
            "is_demo": p.is_demo,
        }
        for p in rows
    ]


@router.post("/projects", status_code=201)
def create_project(payload: ProjectPayload, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role == "MANAGER" and not has_permission(db, user, "projects.create"):
        raise HTTPException(status_code=403, detail="Permission denied: projects.create")
    code = payload.code.strip().upper()
    if db.query(Project).filter(Project.code == code).first():
        raise HTTPException(status_code=400, detail="Project code already exists")
    p = Project(**payload.model_dump(exclude={"code"}), code=code)
    db.add(p)
    db.commit()
    db.refresh(p)
    return {"id": p.id, "code": p.code}


# --- TASKS ---
import uuid
from pathlib import Path
from zoneinfo import ZoneInfo
from fastapi import File, UploadFile
from fastapi.responses import FileResponse
from app.config import get_settings
from app.models.engagement import Notification
from app.models.operations import TaskActivityLog, TaskAttachment, TaskEmployeeAssignment

_IST = ZoneInfo("Asia/Kolkata")
_TASK_ATT_EXTS = {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".jpg", ".jpeg", ".png"}


def _ist_today() -> date:
    return datetime.now(_IST).date()


def _next_task_code(db: Session) -> str:
    last = db.query(Task.id).order_by(Task.id.desc()).first()
    seq = (last[0] if last else 0) + 1
    code = f"RAJEVO-TASK-{seq:04d}"
    while db.query(Task).filter(Task.task_code == code).first():
        seq += 1
        code = f"RAJEVO-TASK-{seq:04d}"
    return code


def _task_deadline_flag(t: Task, today: date) -> str:
    if t.status in ("DONE", "COMPLETED", "APPROVED"):
        if t.deadline and t.completed_at and t.completed_at.date() > t.deadline:
            return "COMPLETED_LATE"
        return "COMPLETED_ON_TIME"
    if not t.deadline or t.status == "CANCELLED":
        return "NO_DEADLINE"
    if t.deadline < today:
        return "OVERDUE"
    if t.deadline == today:
        return "DUE_TODAY"
    if (t.deadline - today).days <= 3:
        return "DUE_SOON"
    return "ON_TRACK"


def _log_task_activity(db: Session, task_id: int, actor_id: int | None, action: str, details: str | None = None) -> None:
    db.add(TaskActivityLog(task_id=task_id, actor_user_id=actor_id, action=action, details=details))


def _notify_task_user(db: Session, user_id: int | None, title: str, message: str) -> None:
    if not user_id:
        return
    exists = db.query(Notification).filter(Notification.user_id == user_id, Notification.title == title).first()
    if not exists:
        db.add(Notification(user_id=user_id, title=title, message=message[:240], link="/manager/tasks"))


def _ensure_task_access(db: Session, user: User, t: Task) -> None:
    if user.role == "ADMIN":
        return
    scoped = get_scoped_employee_ids(db, user)
    team_ids = get_manager_team_ids(db, user)
    if (
        t.assigned_to_manager_id == user.id
        or (t.assigned_team_id and t.assigned_team_id in team_ids)
        or (t.assigned_employee_id and t.assigned_employee_id in scoped)
        or t.created_by_id == user.id
    ):
        return
    raise HTTPException(status_code=403, detail="You are not authorized to access this task")


class AssignEmployeesPayload(BaseModel):
    employee_ids: list[int]
    responsibility: str | None = None
    internal_deadline: date | None = None


class ProgressUpdatePayload(BaseModel):
    progress: int
    status: str | None = None
    note: str | None = None


class ExtendDeadlinePayload(BaseModel):
    new_deadline: date
    reason: str


@router.get("/tasks/stats")
def get_task_stats(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(Task).all()
    if user.role == "MANAGER":
        scoped = get_scoped_employee_ids(db, user)
        team_ids = get_manager_team_ids(db, user)
        rows = [
            t for t in rows
            if t.assigned_to_manager_id == user.id
            or (t.assigned_team_id and t.assigned_team_id in team_ids)
            or (t.assigned_employee_id and t.assigned_employee_id in scoped)
            or t.created_by_id == user.id
        ]
    today = _ist_today()
    flags = [_task_deadline_flag(t, today) for t in rows]
    return {
        "total": len(rows),
        "not_started": sum(1 for t in rows if t.status in ("TODO", "DRAFT", "ASSIGNED")),
        "in_progress": sum(1 for t in rows if t.status in ("IN_PROGRESS", "ACKNOWLEDGED", "BLOCKED")),
        "submitted": sum(1 for t in rows if t.status in ("REVIEW", "SUBMITTED_FOR_REVIEW")),
        "revision_requested": sum(1 for t in rows if t.status == "REVISION_REQUESTED"),
        "completed": sum(1 for t in rows if t.status in ("DONE", "APPROVED", "COMPLETED")),
        "rejected": sum(1 for t in rows if t.status == "REJECTED"),
        "overdue": sum(1 for f in flags if f == "OVERDUE"),
        "due_today": sum(1 for f in flags if f == "DUE_TODAY"),
        "due_soon": sum(1 for f in flags if f == "DUE_SOON"),
    }


@router.get("/tasks")
def list_tasks(project_id: int | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(Task)
    if project_id:
        q = q.filter(Task.project_id == project_id)
    rows = q.order_by(Task.created_at.desc()).all()
    if user.role == "MANAGER":
        scoped = get_scoped_employee_ids(db, user)
        team_ids = get_manager_team_ids(db, user)
        rows = [
            t for t in rows
            if (t.assigned_to_manager_id == user.id)
            or (t.assigned_team_id in team_ids)
            or (t.assigned_employee_id in scoped)
            or (t.created_by_id == user.id)
        ]
    emp_map = {e.id: e.full_name for e in db.query(Employee).all()}
    proj_map = {p.id: p.name for p in db.query(Project).all()}
    user_map = {u.id: u.full_name for u in db.query(User).all()}
    team_map = {t.id: t.name for t in db.query(Team).all()}
    today = _ist_today()
    return [
        {
            "id": t.id, "task_code": t.task_code or f"RAJEVO-TASK-{t.id:04d}",
            "project_id": t.project_id, "project_name": proj_map.get(t.project_id),
            "title": t.title, "description": t.description, "category": t.category,
            "instructions": t.instructions, "deliverables": t.deliverables,
            "assigned_employee_id": t.assigned_employee_id,
            "assigned_employee_name": emp_map.get(t.assigned_employee_id, "Unassigned"),
            "assigned_to_manager_id": t.assigned_to_manager_id,
            "assigned_to_manager_name": user_map.get(t.assigned_to_manager_id),
            "assigned_team_id": t.assigned_team_id,
            "assigned_team_name": team_map.get(t.assigned_team_id),
            "priority": t.priority,
            "start_date": t.start_date.isoformat() if t.start_date else None,
            "deadline": t.deadline.isoformat() if t.deadline else None,
            "original_deadline": t.original_deadline.isoformat() if t.original_deadline else None,
            "deadline_flag": _task_deadline_flag(t, today),
            "is_overdue": _task_deadline_flag(t, today) == "OVERDUE",
            "status": t.status, "progress": t.progress, "is_demo": t.is_demo,
            "assigned_count": db.query(TaskEmployeeAssignment).filter(TaskEmployeeAssignment.task_id == t.id).count(),
            "attachments_count": db.query(TaskAttachment).filter(TaskAttachment.task_id == t.id).count(),
        }
        for t in rows
    ]


@router.get("/tasks/{task_id}/details")
def get_task_details(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t = db.query(Task).filter(Task.id == task_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Task not found")
    _ensure_task_access(db, user, t)
    user_map = {u.id: u.full_name for u in db.query(User).all()}
    team_map = {tm.id: tm.name for tm in db.query(Team).all()}
    emp_map = {e.id: e for e in db.query(Employee).all()}
    today = _ist_today()

    assigns = db.query(TaskEmployeeAssignment).filter(TaskEmployeeAssignment.task_id == t.id).order_by(TaskEmployeeAssignment.id.asc()).all()
    comments = db.query(TaskComment).filter(TaskComment.task_id == t.id).order_by(TaskComment.created_at.desc()).all()
    atts = db.query(TaskAttachment).filter(TaskAttachment.task_id == t.id).order_by(TaskAttachment.created_at.desc()).all()
    logs = db.query(TaskActivityLog).filter(TaskActivityLog.task_id == t.id).order_by(TaskActivityLog.created_at.desc()).all()

    return {
        "task": {
            "id": t.id, "task_code": t.task_code or f"RAJEVO-TASK-{t.id:04d}",
            "title": t.title, "description": t.description, "category": t.category,
            "instructions": t.instructions, "deliverables": t.deliverables,
            "estimated_effort": t.estimated_effort,
            "priority": t.priority, "status": t.status, "progress": t.progress,
            "assigned_to_manager_id": t.assigned_to_manager_id,
            "assigned_to_manager_name": user_map.get(t.assigned_to_manager_id),
            "assigned_team_id": t.assigned_team_id,
            "assigned_team_name": team_map.get(t.assigned_team_id),
            "assigned_employee_name": emp_map[t.assigned_employee_id].full_name if t.assigned_employee_id in emp_map else None,
            "start_date": t.start_date.isoformat() if t.start_date else None,
            "deadline": t.deadline.isoformat() if t.deadline else None,
            "original_deadline": t.original_deadline.isoformat() if t.original_deadline else None,
            "deadline_flag": _task_deadline_flag(t, today),
            "created_by_name": user_map.get(t.created_by_id, "Admin"),
            "approved_by_name": user_map.get(t.approved_by_id),
            "approved_at": t.approved_at.isoformat() if t.approved_at else None,
        },
        "assignments": [
            {
                "id": a.id, "employee_id": a.employee_id,
                "employee_code": a.employee_code_snapshot, "employee_name": a.employee_name_snapshot,
                "responsibility": a.responsibility,
                "internal_deadline": a.internal_deadline.isoformat() if a.internal_deadline else None,
                "work_status": a.work_status, "progress": a.progress,
                "completion_notes": a.completion_notes,
            }
            for a in assigns
        ],
        "comments": [
            {"id": c.id, "author_name": user_map.get(c.author_user_id, "User"), "comment": c.comment, "created_at": c.created_at.isoformat()}
            for c in comments
        ],
        "attachments": [
            {"id": f.id, "original_name": f.original_name, "size_bytes": f.size_bytes, "uploaded_by_name": user_map.get(f.uploaded_by_id, "User"), "created_at": f.created_at.isoformat()}
            for f in atts
        ],
        "activity": [
            {"id": l.id, "actor_name": user_map.get(l.actor_user_id, "System"), "action": l.action, "details": l.details, "created_at": l.created_at.isoformat()}
            for l in logs
        ],
    }


@router.post("/tasks", status_code=201)
def create_task(payload: TaskPayload, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role == "MANAGER" and not has_permission(db, user, "tasks.create"):
        raise HTTPException(status_code=403, detail="Permission denied: tasks.create")
    if payload.assigned_to_manager_id and payload.assigned_team_id:
        team = db.query(Team).filter(Team.id == payload.assigned_team_id).first()
        if not team:
            raise HTTPException(status_code=404, detail="Selected team not found")
        if team.manager_user_id != payload.assigned_to_manager_id and team.team_leader_user_id != payload.assigned_to_manager_id:
            raise HTTPException(status_code=400, detail="Selected team is not managed by the selected Manager")
    code = _next_task_code(db)
    t = Task(**payload.model_dump(), task_code=code, original_deadline=payload.deadline, created_by_id=user.id)
    db.add(t)
    db.flush()
    if payload.assigned_employee_id:
        emp = db.query(Employee).filter(Employee.id == payload.assigned_employee_id).first()
        if emp:
            db.add(TaskEmployeeAssignment(
                task_id=t.id, employee_id=emp.id,
                employee_code_snapshot=emp.employee_id, employee_name_snapshot=emp.full_name,
                assigned_by_id=user.id,
            ))
    _log_task_activity(db, t.id, user.id, "TASK_CREATED", f"Created {code}: {t.title}")
    _notify_task_user(db, t.assigned_to_manager_id, f"New Task Assigned: {code}", f"{t.title} (Priority: {t.priority})")
    log_audit(db, "TASK_CREATED", "Task", str(t.id), user.id, user.email, f"{code} - {t.title}")
    db.commit()
    db.refresh(t)
    return {"id": t.id, "task_code": t.task_code}


@router.put("/tasks/{task_id}")
def update_task(task_id: int, payload: TaskPayload, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t = db.query(Task).filter(Task.id == task_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Task not found")
    _ensure_task_access(db, user, t)
    updates = payload.model_dump(exclude_unset=True)
    if user.role != "ADMIN":
        updates.pop("deadline", None)
        updates.pop("assigned_to_manager_id", None)
        if updates.get("status") in ("APPROVED", "DONE", "COMPLETED"):
            raise HTTPException(status_code=403, detail="Only Admin can approve/complete tasks. Submit for review instead.")
    for k, v in updates.items():
        setattr(t, k, v)
    if t.status in ("DONE", "COMPLETED", "APPROVED"):
        t.progress = 100
        t.completed_at = t.completed_at or datetime.now(_IST)
    _log_task_activity(db, t.id, user.id, "TASK_UPDATED", f"Status={t.status}, Progress={t.progress}%")
    log_audit(db, "TASK_UPDATED", "Task", str(t.id), user.id, user.email, f"status={t.status}")
    db.commit()
    return {"message": "Task updated"}


@router.post("/tasks/{task_id}/progress")
def update_task_progress(task_id: int, payload: ProgressUpdatePayload, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t = db.query(Task).filter(Task.id == task_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Task not found")
    _ensure_task_access(db, user, t)
    if not (0 <= payload.progress <= 100):
        raise HTTPException(status_code=400, detail="Progress must be between 0 and 100")
    prev = t.progress
    t.progress = payload.progress
    if payload.status and user.role == "ADMIN":
        t.status = payload.status.upper()
    elif payload.status and payload.status.upper() in ("ACKNOWLEDGED", "IN_PROGRESS", "BLOCKED"):
        t.status = payload.status.upper()
    _log_task_activity(db, t.id, user.id, "PROGRESS_UPDATED", f"{prev}% -> {t.progress}% {payload.note or ''}".strip())
    if payload.note:
        db.add(TaskComment(task_id=t.id, author_user_id=user.id, comment=f"[Progress {t.progress}%] {payload.note.strip()}"))
    db.commit()
    return {"progress": t.progress, "status": t.status}


@router.post("/tasks/{task_id}/assign-employees", status_code=201)
def assign_employees_to_task(task_id: int, payload: AssignEmployeesPayload, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t = db.query(Task).filter(Task.id == task_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Task not found")
    _ensure_task_access(db, user, t)
    scoped = get_scoped_employee_ids(db, user) if user.role == "MANAGER" else None
    added = 0
    for eid in sorted(set(payload.employee_ids)):
        emp = db.query(Employee).filter(Employee.id == eid).first()
        if not emp or not emp.is_active:
            raise HTTPException(status_code=400, detail=f"Employee #{eid} is inactive or does not exist")
        if scoped is not None and emp.id not in scoped:
            raise HTTPException(status_code=403, detail=f"Employee {emp.full_name} is outside your authorized team scope")
        if db.query(TaskEmployeeAssignment).filter(TaskEmployeeAssignment.task_id == t.id, TaskEmployeeAssignment.employee_id == emp.id).first():
            continue
        db.add(TaskEmployeeAssignment(
            task_id=t.id, employee_id=emp.id,
            employee_code_snapshot=emp.employee_id, employee_name_snapshot=emp.full_name,
            assigned_by_id=user.id, responsibility=payload.responsibility,
            internal_deadline=payload.internal_deadline,
        ))
        added += 1
    if added:
        _log_task_activity(db, t.id, user.id, "EMPLOYEES_ASSIGNED", f"Assigned {added} employee(s)")
        db.commit()
    return {"added": added, "message": f"Assigned {added} eligible employee(s) to task"}


@router.post("/tasks/{task_id}/extend-deadline")
def extend_task_deadline(task_id: int, payload: ExtendDeadlinePayload, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    t = db.query(Task).filter(Task.id == task_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Task not found")
    old_dl = t.deadline
    if not t.original_deadline:
        t.original_deadline = old_dl
    t.deadline = payload.new_deadline
    _log_task_activity(db, t.id, admin.id, "DEADLINE_EXTENDED", f"{old_dl} -> {payload.new_deadline} ({payload.reason})")
    _notify_task_user(db, t.assigned_to_manager_id, f"Deadline Updated: {t.task_code}", f"New deadline: {payload.new_deadline}. Reason: {payload.reason}")
    log_audit(db, "TASK_DEADLINE_EXTENDED", "Task", str(t.id), admin.id, admin.email, f"{old_dl} -> {payload.new_deadline}")
    db.commit()
    return {"message": "Deadline extended", "original_deadline": t.original_deadline.isoformat() if t.original_deadline else None, "deadline": t.deadline.isoformat()}


@router.post("/tasks/{task_id}/submit-review")
def submit_task_for_review(task_id: int, payload: TaskSubmitPayload, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t = db.query(Task).filter(Task.id == task_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Task not found")
    _ensure_task_access(db, user, t)
    t.status = "REVIEW"
    t.progress = 100
    if payload.comment:
        db.add(TaskComment(task_id=t.id, author_user_id=user.id, comment=f"[Submitted for review] {payload.comment.strip()}"))
    _log_task_activity(db, t.id, user.id, "SUBMITTED_FOR_REVIEW", payload.comment or "Work submitted for Admin review")
    log_audit(db, "TASK_SUBMITTED_FOR_REVIEW", "Task", str(t.id), user.id, user.email, t.title)
    db.commit()
    return {"message": "Task submitted for Admin review", "status": "REVIEW"}


@router.post("/tasks/{task_id}/review")
def review_task(task_id: int, payload: TaskReviewPayload, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    t = db.query(Task).filter(Task.id == task_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Task not found")
    decision = payload.decision.upper()
    if decision not in ("APPROVED", "REJECTED", "REVISION_REQUESTED"):
        raise HTTPException(status_code=400, detail="Decision must be APPROVED, REJECTED, or REVISION_REQUESTED")
    if decision == "APPROVED":
        t.status = "DONE"
        t.progress = 100
        t.completed_at = datetime.now(_IST)
        t.approved_by_id = admin.id
        t.approved_at = datetime.now(_IST)
    elif decision == "REVISION_REQUESTED":
        t.status = "REVISION_REQUESTED"
    else:
        t.status = "REJECTED"
    if payload.comment:
        db.add(TaskComment(task_id=t.id, author_user_id=admin.id, comment=f"[Admin {decision}] {payload.comment.strip()}"))
    _log_task_activity(db, t.id, admin.id, f"ADMIN_{decision}", payload.comment or decision)
    _notify_task_user(db, t.assigned_to_manager_id, f"Task {decision}: {t.task_code}", payload.comment or t.title)
    log_audit(db, f"TASK_REVIEW_{decision}", "Task", str(t.id), admin.id, admin.email, t.title)
    db.commit()
    return {"message": f"Task {decision.lower()}", "status": t.status}


@router.post("/tasks/{task_id}/attachments", status_code=201)
async def upload_task_attachment(task_id: int, file: UploadFile = File(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t = db.query(Task).filter(Task.id == task_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Task not found")
    _ensure_task_access(db, user, t)
    ext = Path(file.filename or "").suffix.lower()
    if ext not in _TASK_ATT_EXTS:
        raise HTTPException(status_code=400, detail="Unsupported file type")
    data = await file.read()
    if len(data) == 0 or len(data) > 15 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File must be between 1 byte and 15 MB")
    att_dir = get_settings().upload_path / "task_attachments"
    att_dir.mkdir(parents=True, exist_ok=True)
    stored = f"task_{t.id}_{uuid.uuid4().hex[:10]}{ext}"
    (att_dir / stored).write_bytes(data)
    att = TaskAttachment(
        task_id=t.id, original_name=Path(file.filename or stored).name,
        stored_name=stored, mime_type=file.content_type, size_bytes=len(data), uploaded_by_id=user.id,
    )
    db.add(att)
    _log_task_activity(db, t.id, user.id, "ATTACHMENT_UPLOADED", att.original_name)
    db.commit()
    db.refresh(att)
    return {"id": att.id, "original_name": att.original_name}


@router.get("/tasks/{task_id}/attachments/{att_id}")
def download_task_attachment(task_id: int, att_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t = db.query(Task).filter(Task.id == task_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Task not found")
    _ensure_task_access(db, user, t)
    att = db.query(TaskAttachment).filter(TaskAttachment.id == att_id, TaskAttachment.task_id == t.id).first()
    if not att:
        raise HTTPException(status_code=404, detail="Attachment not found")
    path = get_settings().upload_path / "task_attachments" / Path(att.stored_name).name
    if not path.exists():
        raise HTTPException(status_code=404, detail="File missing on server")
    return FileResponse(str(path), filename=att.original_name)


@router.get("/tasks/{task_id}/comments")
def list_task_comments(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t = db.query(Task).filter(Task.id == task_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Task not found")
    _ensure_task_access(db, user, t)
    rows = db.query(TaskComment).filter(TaskComment.task_id == task_id).order_by(TaskComment.created_at.desc()).all()
    user_map = {u.id: u.full_name for u in db.query(User).all()}
    return [
        {"id": c.id, "author_name": user_map.get(c.author_user_id, "User"), "comment": c.comment, "created_at": c.created_at.isoformat()}
        for c in rows
    ]


@router.post("/tasks/{task_id}/comments", status_code=201)
def add_task_comment(task_id: int, payload: TaskCommentPayload, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t = db.query(Task).filter(Task.id == task_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Task not found")
    _ensure_task_access(db, user, t)
    db.add(TaskComment(task_id=task_id, author_user_id=user.id, comment=payload.comment.strip()))
    _log_task_activity(db, task_id, user.id, "COMMENT_ADDED", payload.comment.strip()[:120])
    db.commit()
    return {"message": "Comment added"}


# --- PERFORMANCE ---
@router.get("/performance")
def list_performance(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(PerformanceReview)
    if user.role == "MANAGER":
        scoped = get_scoped_employee_ids(db, user)
        if not scoped:
            return []
        q = q.filter(PerformanceReview.employee_id.in_(scoped))
    rows = q.order_by(PerformanceReview.created_at.desc()).all()
    emp_map = {e.id: e.full_name for e in db.query(Employee).all()}
    user_map = {u.id: u.full_name for u in db.query(User).all()}
    return [
        {
            "id": r.id, "employee_id": r.employee_id, "employee_name": emp_map.get(r.employee_id, "Unknown"),
            "review_period": r.review_period, "goals": r.goals, "objectives": r.objectives,
            "achievements": r.achievements, "skill_development": r.skill_development,
            "manager_feedback": r.manager_feedback, "rating": r.rating, "status": r.status,
            "reviewer_name": user_map.get(r.reviewer_user_id), "is_demo": r.is_demo,
        }
        for r in rows
    ]


@router.post("/performance", status_code=201)
def create_performance(payload: PerformanceReviewPayload, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role == "MANAGER" and payload.employee_id not in get_scoped_employee_ids(db, user):
        raise HTTPException(status_code=403, detail="Employee is outside your scope")
    r = PerformanceReview(**payload.model_dump(), reviewer_user_id=user.id)
    db.add(r)
    db.commit()
    db.refresh(r)
    return {"id": r.id}
