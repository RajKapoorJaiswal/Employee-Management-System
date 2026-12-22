from datetime import date
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import (
    get_current_user, get_manager_department_ids, get_manager_team_ids,
    get_scoped_employee_ids, has_permission, require_admin,
)
from app.models.auth import User
from app.models.lifecycle import DepartmentHeadHistory
from app.models.organization import (
    Department, Employee, EmployeeCategory, Team, TeamManagerAssignment, TeamMembership,
)
from app.services.audit import log_audit

router = APIRouter(prefix="/api/organization", tags=["Organization"])


class DepartmentPayload(BaseModel):
    code: str
    name: str
    description: str | None = None
    head_manager_id: int | None = None
    is_active: bool = True


class TeamPayload(BaseModel):
    code: str
    name: str
    description: str | None = None
    department_id: int
    manager_user_id: int | None = None
    team_leader_user_id: int | None = None
    is_active: bool = True


class TeamAssignEmployeePayload(BaseModel):
    employee_id: int
    transfer: bool = False
    role_in_team: str = "Member"


@router.get("/departments")
def list_departments(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(Department)
    if user.role == "MANAGER":
        dept_ids = get_manager_department_ids(db, user)
        if not dept_ids:
            return []
        q = q.filter(Department.id.in_(dept_ids))
    depts = q.order_by(Department.name.asc()).all()
    user_map = {u.id: u.full_name for u in db.query(User).all()}
    return [
        {
            "id": d.id,
            "code": d.code,
            "name": d.name,
            "description": d.description,
            "head_manager_id": d.head_manager_id,
            "head_manager_name": user_map.get(d.head_manager_id),
            "is_active": d.is_active,
            "teams_count": db.query(Team).filter(Team.department_id == d.id).count(),
            "managers_count": len({
                t.manager_user_id for t in db.query(Team).filter(Team.department_id == d.id).all() if t.manager_user_id
            } | ({d.head_manager_id} if d.head_manager_id else set())),
            "employees_count": db.query(Employee).filter(Employee.department_id == d.id).count(),
            "active_employees_count": db.query(Employee).filter(Employee.department_id == d.id, Employee.is_active == True).count(),
            "inactive_employees_count": db.query(Employee).filter(Employee.department_id == d.id, Employee.is_active == False).count(),
            "is_demo": d.is_demo,
        }
        for d in depts
    ]


@router.get("/departments/{dept_id}/details")
def get_department_details(dept_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role == "MANAGER" and dept_id not in get_manager_department_ids(db, user):
        raise HTTPException(status_code=403, detail="Department is outside your authorized scope")
    dept = db.query(Department).filter(Department.id == dept_id).first()
    if not dept:
        raise HTTPException(status_code=404, detail="Department not found")
    user_map = {u.id: u.full_name for u in db.query(User).all()}
    cat_map = {c.id: c.name for c in db.query(EmployeeCategory).all()}
    teams = db.query(Team).filter(Team.department_id == dept.id).all()
    team_map = {t.id: t.name for t in teams}
    emps = db.query(Employee).filter(Employee.department_id == dept.id).order_by(Employee.full_name.asc()).all()
    return {
        "department": {
            "id": dept.id, "code": dept.code, "name": dept.name, "description": dept.description,
            "head_manager_id": dept.head_manager_id, "head_manager_name": user_map.get(dept.head_manager_id),
            "is_active": dept.is_active,
        },
        "stats": {
            "total_employees": len(emps),
            "active_employees": sum(1 for e in emps if e.is_active),
            "inactive_employees": sum(1 for e in emps if not e.is_active),
            "teams_count": len(teams),
        },
        "teams": [
            {"id": t.id, "code": t.code, "name": t.name, "manager_name": user_map.get(t.manager_user_id), "members_count": sum(1 for e in emps if e.team_id == t.id and e.is_active)}
            for t in teams
        ],
        "employees": [
            {
                "id": e.id, "employee_id": e.employee_id, "full_name": e.full_name,
                "designation": e.designation, "category_name": cat_map.get(e.category_id),
                "team_name": team_map.get(e.team_id), "reporting_manager_name": user_map.get(e.reporting_manager_id),
                "joining_date": e.joining_date.isoformat() if e.joining_date else None,
                "employment_status": e.employment_status, "is_active": e.is_active,
            }
            for e in emps
        ],
    }


@router.post("/departments", status_code=201)
def create_department(payload: DepartmentPayload, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    code = payload.code.strip().upper()
    if db.query(Department).filter((Department.code == code) | (Department.name == payload.name.strip())).first():
        raise HTTPException(status_code=400, detail="Department code or name already exists")
    dept = Department(
        code=code, name=payload.name.strip(), description=payload.description,
        head_manager_id=payload.head_manager_id, is_active=payload.is_active,
    )
    db.add(dept)
    db.flush()
    log_audit(db, "CREATE_DEPARTMENT", "Department", str(dept.id), admin.id, admin.email, dept.name)
    db.commit()
    db.refresh(dept)
    return {"id": dept.id, "code": dept.code, "name": dept.name}


@router.put("/departments/{dept_id}")
def update_department(dept_id: int, payload: DepartmentPayload, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    dept = db.query(Department).filter(Department.id == dept_id).first()
    if not dept:
        raise HTTPException(status_code=404, detail="Department not found")
    dept.code = payload.code.strip().upper()
    dept.name = payload.name.strip()
    dept.description = payload.description
    dept.head_manager_id = payload.head_manager_id
    dept.is_active = payload.is_active
    log_audit(db, "UPDATE_DEPARTMENT", "Department", str(dept.id), admin.id, admin.email, dept.name)
    db.commit()
    return {"message": "Department updated"}


class ReplaceHeadPayload(BaseModel):
    new_manager_id: int
    reason: str | None = None


@router.post("/departments/{dept_id}/replace-head")
def replace_department_head(dept_id: int, payload: ReplaceHeadPayload, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    dept = db.query(Department).filter(Department.id == dept_id).first()
    if not dept:
        raise HTTPException(status_code=404, detail="Department not found")
    new_mgr = db.query(User).filter(User.id == payload.new_manager_id, User.role == "MANAGER").first()
    if not new_mgr:
        raise HTTPException(status_code=404, detail="Selected Manager not found")
    prev_id = dept.head_manager_id
    dept.head_manager_id = new_mgr.id
    db.add(DepartmentHeadHistory(
        department_id=dept.id,
        previous_manager_id=prev_id,
        new_manager_id=new_mgr.id,
        changed_by_id=admin.id,
        reason=payload.reason or "Department Head replaced by Admin",
    ))
    log_audit(db, "REPLACE_DEPARTMENT_HEAD", "Department", str(dept.id), admin.id, admin.email, f"{dept.name} -> {new_mgr.full_name}")
    db.commit()
    return {"message": f"Department Head for {dept.name} updated to {new_mgr.full_name}"}


@router.get("/departments/{dept_id}/head-history")
def get_department_head_history(dept_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.query(DepartmentHeadHistory).filter(DepartmentHeadHistory.department_id == dept_id).order_by(DepartmentHeadHistory.created_at.desc()).all()
    umap = {u.id: u.full_name for u in db.query(User).all()}
    return [
        {
            "id": r.id,
            "previous_manager_name": umap.get(r.previous_manager_id) or "Unassigned",
            "new_manager_name": umap.get(r.new_manager_id) or "Unassigned",
            "changed_by_name": umap.get(r.changed_by_id) or "Admin",
            "reason": r.reason,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@router.delete("/departments/{dept_id}")
def delete_department(dept_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    dept = db.query(Department).filter(Department.id == dept_id).first()
    if not dept:
        raise HTTPException(status_code=404, detail="Department not found")
    if db.query(Team).filter(Team.department_id == dept_id).count() > 0:
        raise HTTPException(status_code=400, detail="Cannot delete department with existing teams")
    if db.query(Employee).filter(Employee.department_id == dept_id).count() > 0:
        raise HTTPException(status_code=400, detail="Cannot delete department with assigned employees")
    name = dept.name
    db.delete(dept)
    log_audit(db, "DELETE_DEPARTMENT", "Department", str(dept_id), admin.id, admin.email, name)
    db.commit()
    return {"message": f"Department '{name}' deleted"}


@router.get("/teams")
def list_teams(department_id: int | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(Team)
    if user.role == "MANAGER":
        t_ids = get_manager_team_ids(db, user)
        if not t_ids:
            return []
        q = q.filter(Team.id.in_(t_ids))
    if department_id:
        q = q.filter(Team.department_id == department_id)
    teams = q.order_by(Team.name.asc()).all()
    dept_map = {d.id: d.name for d in db.query(Department).all()}
    user_map = {u.id: u.full_name for u in db.query(User).all()}
    return [
        {
            "id": t.id,
            "code": t.code,
            "name": t.name,
            "description": t.description,
            "department_id": t.department_id,
            "department_name": dept_map.get(t.department_id),
            "manager_user_id": t.manager_user_id,
            "manager_name": user_map.get(t.manager_user_id),
            "team_leader_user_id": t.team_leader_user_id,
            "team_leader_name": user_map.get(t.team_leader_user_id),
            "members_count": db.query(Employee).filter(Employee.team_id == t.id, Employee.is_active == True).count(),
            "is_active": t.is_active,
            "is_demo": t.is_demo,
        }
        for t in teams
    ]


@router.post("/teams", status_code=201)
def create_team(payload: TeamPayload, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    if not db.query(Department).filter(Department.id == payload.department_id).first():
        raise HTTPException(status_code=400, detail="Department does not exist")
    code = payload.code.strip().upper()
    if db.query(Team).filter(Team.code == code).first():
        raise HTTPException(status_code=400, detail="Team code already exists")
    team = Team(
        code=code, name=payload.name.strip(), description=payload.description,
        department_id=payload.department_id,
        manager_user_id=payload.manager_user_id or (user.id if user.role == "MANAGER" else None),
        team_leader_user_id=payload.team_leader_user_id,
        is_active=payload.is_active,
    )
    db.add(team)
    db.flush()
    log_audit(db, "CREATE_TEAM", "Team", str(team.id), user.id, user.email, team.name)
    db.commit()
    db.refresh(team)
    return {"id": team.id, "code": team.code, "name": team.name}


@router.put("/teams/{team_id}")
def update_team(team_id: int, payload: TeamPayload, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    team = db.query(Team).filter(Team.id == team_id).first()
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")
    team.code = payload.code.strip().upper()
    team.name = payload.name.strip()
    team.description = payload.description
    team.department_id = payload.department_id
    team.manager_user_id = payload.manager_user_id
    if user.role == "ADMIN" or has_permission(db, user, "teams.assign_leaders"):
        team.team_leader_user_id = payload.team_leader_user_id
    team.is_active = payload.is_active
    log_audit(db, "UPDATE_TEAM", "Team", str(team.id), user.id, user.email, team.name)
    db.commit()
    return {"message": "Team updated"}


class TeamManagerPayload(BaseModel):
    manager_user_id: int
    role_type: str = "ADDITIONAL"  # PRIMARY / ADDITIONAL
    can_edit_team: bool = False
    can_manage_members: bool = False
    can_view_attendance: bool = True
    can_assign_tasks: bool = False


@router.get("/teams/{team_id}/details")
def get_team_details(team_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    team = db.query(Team).filter(Team.id == team_id).first()
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")
    assigned_rows = db.query(TeamManagerAssignment).filter(TeamManagerAssignment.team_id == team.id).all()
    assigned_mgr_ids = {a.manager_user_id for a in assigned_rows}
    if team.manager_user_id:
        assigned_mgr_ids.add(team.manager_user_id)
    if user.role == "MANAGER" and user.id not in assigned_mgr_ids:
        raise HTTPException(status_code=403, detail="You are not authorized to view this team's details")

    users = {u.id: u for u in db.query(User).all()}
    dept = db.query(Department).filter(Department.id == team.department_id).first()
    cat_map = {c.id: c.name for c in db.query(EmployeeCategory).all()}
    members = db.query(Employee).filter(Employee.team_id == team.id).order_by(Employee.full_name.asc()).all()

    return {
        "team": {
            "id": team.id, "code": team.code, "name": team.name, "description": team.description,
            "department_id": team.department_id, "department_name": dept.name if dept else None,
            "primary_manager_id": team.manager_user_id,
            "primary_manager_name": users[team.manager_user_id].full_name if team.manager_user_id in users else None,
            "is_active": team.is_active,
        },
        "managers": [
            {
                "id": a.id, "manager_user_id": a.manager_user_id,
                "full_name": users[a.manager_user_id].full_name if a.manager_user_id in users else "Unknown",
                "email": users[a.manager_user_id].email if a.manager_user_id in users else "",
                "role_type": a.role_type,
                "can_edit_team": a.can_edit_team,
                "can_manage_members": a.can_manage_members,
                "can_view_attendance": a.can_view_attendance,
                "can_assign_tasks": a.can_assign_tasks,
            }
            for a in assigned_rows
        ],
        "members": [
            {
                "id": e.id, "employee_id": e.employee_id, "full_name": e.full_name,
                "designation": e.designation, "category_name": cat_map.get(e.category_id),
                "joining_date": e.joining_date.isoformat() if e.joining_date else None,
                "employment_status": e.employment_status, "is_active": e.is_active,
            }
            for e in members
        ],
    }


@router.post("/teams/{team_id}/managers", status_code=201)
def assign_team_manager(team_id: int, payload: TeamManagerPayload, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    team = db.query(Team).filter(Team.id == team_id).first()
    mgr = db.query(User).filter(User.id == payload.manager_user_id, User.role == "MANAGER").first()
    if not team or not mgr:
        raise HTTPException(status_code=404, detail="Team or Manager not found")
    role_t = payload.role_type.upper()
    if role_t == "PRIMARY":
        db.query(TeamManagerAssignment).filter(TeamManagerAssignment.team_id == team.id, TeamManagerAssignment.role_type == "PRIMARY").update({"role_type": "ADDITIONAL"})
        team.manager_user_id = mgr.id
    existing = db.query(TeamManagerAssignment).filter(TeamManagerAssignment.team_id == team.id, TeamManagerAssignment.manager_user_id == mgr.id).first()
    if existing:
        existing.role_type = role_t
        existing.can_edit_team = payload.can_edit_team
        existing.can_manage_members = payload.can_manage_members
        existing.can_view_attendance = payload.can_view_attendance
        existing.can_assign_tasks = payload.can_assign_tasks
    else:
        db.add(TeamManagerAssignment(
            team_id=team.id, manager_user_id=mgr.id, role_type=role_t,
            can_edit_team=payload.can_edit_team, can_manage_members=payload.can_manage_members,
            can_view_attendance=payload.can_view_attendance, can_assign_tasks=payload.can_assign_tasks,
            assigned_by_id=admin.id,
        ))
    log_audit(db, "ASSIGN_TEAM_MANAGER", "Team", str(team.id), admin.id, admin.email, f"{mgr.full_name} ({role_t})")
    db.commit()
    return {"message": f"{mgr.full_name} assigned to {team.name} as {role_t}"}


@router.delete("/teams/{team_id}/managers/{manager_user_id}")
def remove_team_manager(team_id: int, manager_user_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rec = db.query(TeamManagerAssignment).filter(TeamManagerAssignment.team_id == team_id, TeamManagerAssignment.manager_user_id == manager_user_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Team manager assignment not found")
    if rec.role_type == "PRIMARY":
        raise HTTPException(status_code=400, detail="Assign a new PRIMARY Manager before removing the current owner")
    db.delete(rec)
    log_audit(db, "REMOVE_TEAM_MANAGER", "Team", str(team_id), admin.id, admin.email, f"Removed manager #{manager_user_id}")
    db.commit()
    return {"message": "Additional Manager removed from team"}


def _can_manage_team_members(db: Session, user: User, team: Team) -> bool:
    if user.role == "ADMIN":
        return True
    if team.manager_user_id == user.id:
        return True
    assign = (
        db.query(TeamManagerAssignment)
        .filter(
            TeamManagerAssignment.team_id == team.id,
            TeamManagerAssignment.manager_user_id == user.id,
        )
        .first()
    )
    return bool(assign and (assign.role_type == "PRIMARY" or assign.can_manage_members))


@router.get("/teams/{team_id}/eligible-employees")
def list_eligible_employees(
    team_id: int,
    search: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Paginated backend search for adding employees to a team.
    Shows availability and current team/Manager without loading the entire DB into the browser.
    """
    team = db.query(Team).filter(Team.id == team_id).first()
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")
    if not _can_manage_team_members(db, user, team):
        raise HTTPException(status_code=403, detail="You are not authorized to add members to this team")

    q = (
        db.query(Employee)
        .outerjoin(Department, Department.id == Employee.department_id)
        .outerjoin(EmployeeCategory, EmployeeCategory.id == Employee.category_id)
        .filter(Employee.is_active == True, Employee.employment_status.notin_(["INACTIVE", "EXITED", "RESIGNED", "TERMINATED"]))
    )
    if user.role == "MANAGER":
        allowed_depts = get_manager_department_ids(db, user)
        if not allowed_depts:
            return {"items": [], "total": 0, "page": page, "page_size": page_size}
        q = q.filter(Employee.department_id.in_(allowed_depts))

    term = search.strip()
    if term:
        like = f"%{term}%"
        q = q.filter(
            or_(
                Employee.employee_id.ilike(like),
                Employee.full_name.ilike(like),
                Employee.designation.ilike(like),
                Department.name.ilike(like),
                EmployeeCategory.name.ilike(like),
            )
        )

    total = q.count()
    emps = q.order_by(Employee.full_name.asc()).offset((page - 1) * page_size).limit(page_size).all()

    dept_map = {d.id: d.name for d in db.query(Department).all()}
    cat_map = {c.id: c.name for c in db.query(EmployeeCategory).all()}
    team_map = {t.id: t for t in db.query(Team).all()}
    user_map = {u.id: u.full_name for u in db.query(User).all()}

    items = []
    for e in emps:
        cur_team = team_map.get(e.team_id) if e.team_id else None
        if e.team_id == team.id:
            availability = "IN_THIS_TEAM"
        elif e.team_id is not None:
            availability = "ALREADY_ASSIGNED"
        else:
            availability = "AVAILABLE"
        items.append({
            "id": e.id,
            "employee_id": e.employee_id,
            "full_name": e.full_name,
            "designation": e.designation,
            "department_id": e.department_id,
            "department_name": dept_map.get(e.department_id),
            "category_name": cat_map.get(e.category_id),
            "current_team_id": e.team_id,
            "current_team_name": cur_team.name if cur_team else None,
            "current_manager_name": user_map.get(cur_team.manager_user_id) if cur_team else user_map.get(e.reporting_manager_id),
            "availability": availability,
        })

    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.post("/teams/{team_id}/assign-employee")
def assign_employee_to_team(
    team_id: int,
    payload: TeamAssignEmployeePayload,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Strict one-active-team rule: an employee can belong to only ONE active team at a time."""
    team = db.query(Team).filter(Team.id == team_id).first()
    emp = db.query(Employee).filter(Employee.id == payload.employee_id).first()
    if not team or not emp:
        raise HTTPException(status_code=404, detail="Team or employee not found")
    if not _can_manage_team_members(db, user, team):
        raise HTTPException(status_code=403, detail="You are not authorized to add members to this team")
    if not emp.is_active or emp.employment_status in ("INACTIVE", "EXITED", "RESIGNED", "TERMINATED"):
        raise HTTPException(status_code=400, detail="Inactive or exited employees cannot be assigned to a team")

    # Manager cannot steal an employee from another Manager's team or another department
    if user.role == "MANAGER":
        if emp.department_id and emp.department_id not in get_manager_department_ids(db, user):
            raise HTTPException(status_code=403, detail="Employee belongs to another department outside your scope")
        if emp.team_id and emp.team_id != team.id:
            old_t = db.query(Team).filter(Team.id == emp.team_id).first()
            old_mgr_name = None
            if old_t and old_t.manager_user_id:
                om = db.query(User).filter(User.id == old_t.manager_user_id).first()
                old_mgr_name = om.full_name if om else None
            raise HTTPException(
                status_code=400,
                detail=(
                    f"{emp.full_name} is already assigned to '{old_t.name if old_t else 'another team'}'"
                    + (f" (Manager: {old_mgr_name})" if old_mgr_name else "")
                    + ". Only Admin can transfer employees between different teams."
                ),
            )

    if emp.team_id == team.id:
        raise HTTPException(status_code=400, detail=f"{emp.full_name} is already a member of {team.name}")

    active_other = (
        db.query(TeamMembership)
        .filter(
            TeamMembership.employee_id == emp.id,
            TeamMembership.is_active == True,
            TeamMembership.team_id != team.id,
        )
        .first()
    )
    existing_team_id = emp.team_id or (active_other.team_id if active_other else None)
    prev_team = db.query(Team).filter(Team.id == existing_team_id).first() if existing_team_id else None
    prev_manager_id = prev_team.manager_user_id if prev_team else emp.reporting_manager_id

    if existing_team_id and existing_team_id != team.id and not payload.transfer:
        prev_mgr = db.query(User).filter(User.id == prev_manager_id).first() if prev_manager_id else None
        raise HTTPException(
            status_code=400,
            detail=(
                f"{emp.full_name} is already assigned to team '{prev_team.name if prev_team else f'#{existing_team_id}'}'"
                + (f" managed by {prev_mgr.full_name}" if prev_mgr else "")
                + ". An employee can belong to only one active team at a time. Confirm transfer to move them."
            ),
        )

    today = date.today()
    # Close any previous active membership rows to preserve complete history
    old_memberships = (
        db.query(TeamMembership)
        .filter(TeamMembership.employee_id == emp.id, TeamMembership.is_active == True, TeamMembership.team_id != team.id)
        .all()
    )
    for om in old_memberships:
        om.is_active = False
        om.left_at = today
        om.previous_manager_id = prev_manager_id
        om.new_manager_id = team.manager_user_id
        om.changed_by_id = user.id

    existing_row = (
        db.query(TeamMembership)
        .filter(TeamMembership.team_id == team.id, TeamMembership.employee_id == emp.id)
        .first()
    )
    if existing_row:
        existing_row.is_active = True
        existing_row.left_at = None
        existing_row.joined_at = today
        existing_row.role_in_team = payload.role_in_team
        existing_row.previous_manager_id = prev_manager_id
        existing_row.new_manager_id = team.manager_user_id
        existing_row.changed_by_id = user.id
    else:
        db.add(
            TeamMembership(
                team_id=team.id,
                employee_id=emp.id,
                role_in_team=payload.role_in_team,
                joined_at=today,
                is_active=True,
                previous_manager_id=prev_manager_id,
                new_manager_id=team.manager_user_id,
                changed_by_id=user.id,
            )
        )

    emp.team_id = team.id
    emp.department_id = team.department_id
    emp.reporting_manager_id = team.manager_user_id
    emp.team_leader_user_id = team.team_leader_user_id

    action = "TRANSFER_EMPLOYEE" if prev_team else "ASSIGN_EMPLOYEE_TO_TEAM"
    detail = (
        f"Transferred {emp.employee_id} from {prev_team.name} to {team.name}"
        if prev_team
        else f"Assigned {emp.employee_id} to team {team.name}"
    )
    log_audit(db, action, "Employee", str(emp.id), user.id, user.email, detail)
    db.commit()
    return {
        "message": f"{emp.full_name} {'transferred' if prev_team else 'assigned'} to {team.name}",
        "transferred": bool(prev_team),
        "previous_team": prev_team.name if prev_team else None,
        "new_team": team.name,
    }


@router.delete("/teams/{team_id}/members/{employee_id}")
def remove_employee_from_team(
    team_id: int,
    employee_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    team = db.query(Team).filter(Team.id == team_id).first()
    emp = db.query(Employee).filter(Employee.id == employee_id).first()
    if not team or not emp:
        raise HTTPException(status_code=404, detail="Team or employee not found")
    if not _can_manage_team_members(db, user, team):
        raise HTTPException(status_code=403, detail="You are not authorized to remove members from this team")
    if emp.team_id != team.id:
        raise HTTPException(status_code=400, detail="Employee is not currently in this team")

    today = date.today()
    tm = (
        db.query(TeamMembership)
        .filter(TeamMembership.team_id == team.id, TeamMembership.employee_id == emp.id, TeamMembership.is_active == True)
        .first()
    )
    if tm:
        tm.is_active = False
        tm.left_at = today
        tm.previous_manager_id = team.manager_user_id
        tm.changed_by_id = user.id

    emp.team_id = None
    emp.team_leader_user_id = None
    log_audit(db, "REMOVE_EMPLOYEE_FROM_TEAM", "Employee", str(emp.id), user.id, user.email, f"Removed {emp.employee_id} from {team.name}")
    db.commit()
    return {"message": f"{emp.full_name} removed from {team.name}. History preserved."}


@router.get("/teams/{team_id}/history")
def get_team_membership_history(
    team_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    team = db.query(Team).filter(Team.id == team_id).first()
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")
    if user.role == "MANAGER" and team.id not in get_manager_team_ids(db, user):
        raise HTTPException(status_code=403, detail="Team is outside your authorized scope")
    rows = (
        db.query(TeamMembership)
        .filter(TeamMembership.team_id == team.id)
        .order_by(TeamMembership.is_active.desc(), TeamMembership.id.desc())
        .all()
    )
    emp_map = {e.id: e for e in db.query(Employee).all()}
    user_map = {u.id: u.full_name for u in db.query(User).all()}
    return [
        {
            "id": r.id,
            "employee_id": r.employee_id,
            "employee_code": emp_map[r.employee_id].employee_id if r.employee_id in emp_map else "",
            "employee_name": emp_map[r.employee_id].full_name if r.employee_id in emp_map else "Unknown",
            "role_in_team": r.role_in_team,
            "joined_at": r.joined_at.isoformat() if r.joined_at else None,
            "left_at": r.left_at.isoformat() if r.left_at else None,
            "previous_manager_name": user_map.get(r.previous_manager_id),
            "new_manager_name": user_map.get(r.new_manager_id),
            "changed_by_name": user_map.get(r.changed_by_id),
            "is_active": r.is_active,
        }
        for r in rows
    ]


@router.get("/hierarchy")
def org_hierarchy(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    admins = db.query(User).filter(User.role == "ADMIN", User.is_active == True).all()
    depts = db.query(Department).order_by(Department.name.asc()).all()
    teams = db.query(Team).all()
    emps = db.query(Employee).filter(Employee.is_active == True).all()
    users = {u.id: u.full_name for u in db.query(User).all()}

    tree = []
    for d in depts:
        d_teams = [t for t in teams if t.department_id == d.id]
        team_nodes = []
        for t in d_teams:
            members = [
                {"id": e.id, "employee_id": e.employee_id, "full_name": e.full_name, "designation": e.designation}
                for e in emps if e.team_id == t.id
            ]
            team_nodes.append({
                "id": t.id,
                "name": t.name,
                "code": t.code,
                "manager_name": users.get(t.manager_user_id),
                "team_leader_name": users.get(t.team_leader_user_id),
                "members": members,
            })
        tree.append({
            "id": d.id,
            "name": d.name,
            "code": d.code,
            "head_manager_name": users.get(d.head_manager_id),
            "teams": team_nodes,
        })
    return {
        "company": "Rajevo Private Limited",
        "office": "Bengaluru, Karnataka, India",
        "admins": [{"id": a.id, "full_name": a.full_name, "email": a.email} for a in admins],
        "departments": tree,
    }
