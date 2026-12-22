import json
from datetime import date
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import (
    get_current_user, get_manager_department_ids, get_manager_team_ids, require_admin,
)
from app.models.auth import User
from app.models.engagement import CompanyRule, CompanyRuleCategory, RuleAcknowledgement
from app.models.organization import Department, Team
from app.security import utc_now
from app.services.audit import log_audit

router = APIRouter(prefix="/api/rules", tags=["Company Rules"])


def _parse_ids(raw: str | None) -> list[int]:
    if not raw:
        return []
    try:
        return [int(x) for x in json.loads(raw) if str(x).isdigit()]
    except Exception:
        return []


def _resolve_target_managers(db: Session, r: CompanyRule) -> set[int]:
    all_mgrs = [u.id for u in db.query(User).filter(User.role == "MANAGER", User.is_active == True).all()]
    if (r.audience_scope or "ALL_MANAGERS").upper() == "ALL_MANAGERS":
        return set(all_mgrs)
    targets = set(_parse_ids(r.target_manager_ids))
    t_depts = set(_parse_ids(r.target_department_ids))
    t_teams = set(_parse_ids(r.target_team_ids))
    for mid in all_mgrs:
        u = db.query(User).filter(User.id == mid).first()
        if not u:
            continue
        if t_depts and (get_manager_department_ids(db, u) & t_depts):
            targets.add(mid)
        if t_teams and (get_manager_team_ids(db, u) & t_teams):
            targets.add(mid)
    return targets


def _can_view_rule(db: Session, user: User, r: CompanyRule) -> bool:
    if user.role == "ADMIN":
        return True
    if r.status != "PUBLISHED":
        return False
    return user.id in _resolve_target_managers(db, r)


class RulePayload(BaseModel):
    title: str = Field(min_length=2, max_length=180)
    category: str = Field(min_length=2, max_length=120)
    description: str = Field(min_length=2)
    effective_date: date | None = None
    review_date: date | None = None
    status: str = "PUBLISHED"  # DRAFT, PUBLISHED, ARCHIVED
    audience_scope: str = "ALL_MANAGERS"  # ALL_MANAGERS, TARGETED
    target_manager_ids: list[int] = []
    target_department_ids: list[int] = []
    target_team_ids: list[int] = []
    requires_acknowledgement: bool = False


class RuleCategoryPayload(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = None


@router.get("/categories")
def list_rule_categories(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(CompanyRuleCategory).filter(CompanyRuleCategory.is_active == True).order_by(CompanyRuleCategory.name.asc()).all()
    return [{"id": c.id, "name": c.name, "description": c.description} for c in rows]


@router.post("/categories", status_code=201)
def create_rule_category(payload: RuleCategoryPayload, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    name = payload.name.strip()
    if db.query(CompanyRuleCategory).filter(CompanyRuleCategory.name == name).first():
        raise HTTPException(status_code=400, detail="Rule category already exists")
    c = CompanyRuleCategory(name=name, description=payload.description)
    db.add(c)
    db.commit()
    db.refresh(c)
    return {"id": c.id, "name": c.name}


@router.get("/options")
def get_rule_options(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    mgrs = db.query(User).filter(User.role == "MANAGER", User.is_active == True).order_by(User.full_name.asc()).all()
    depts = db.query(Department).order_by(Department.name.asc()).all()
    teams = db.query(Team).order_by(Team.name.asc()).all()
    return {
        "managers": [{"id": m.id, "full_name": m.full_name, "email": m.email, "designation": m.designation} for m in mgrs],
        "departments": [{"id": d.id, "name": d.name} for d in depts],
        "teams": [{"id": t.id, "name": t.name} for t in teams],
    }


@router.get("")
def list_rules(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(CompanyRule).order_by(CompanyRule.updated_at.desc(), CompanyRule.id.desc()).all()
    if user.role == "MANAGER":
        rows = [r for r in rows if _can_view_rule(db, user, r)]
    my_acks = {
        a.rule_id: a.acknowledged_at.isoformat() if a.acknowledged_at else None
        for a in db.query(RuleAcknowledgement).filter(RuleAcknowledgement.user_id == user.id).all()
    }
    out = []
    for r in rows:
        item = {
            "id": r.id,
            "title": r.title,
            "category": r.category,
            "description": r.description,
            "effective_date": r.effective_date.isoformat() if r.effective_date else None,
            "review_date": r.review_date.isoformat() if r.review_date else None,
            "status": r.status,
            "audience_scope": r.audience_scope,
            "target_manager_ids": _parse_ids(r.target_manager_ids),
            "target_department_ids": _parse_ids(r.target_department_ids),
            "target_team_ids": _parse_ids(r.target_team_ids),
            "requires_acknowledgement": r.requires_acknowledgement,
            "is_acknowledged": r.id in my_acks,
            "acknowledged_at": my_acks.get(r.id),
            "updated_at": r.updated_at.isoformat() if r.updated_at else None,
        }
        if user.role == "ADMIN":
            targets = _resolve_target_managers(db, r)
            ack_count = (
                db.query(RuleAcknowledgement)
                .filter(
                    RuleAcknowledgement.rule_id == r.id,
                    RuleAcknowledgement.user_id.in_(targets) if targets else False,
                )
                .count()
                if targets
                else 0
            )
            item["target_count"] = len(targets)
            item["acknowledged_count"] = ack_count
        out.append(item)
    return out


@router.post("", status_code=201)
def create_rule(payload: RulePayload, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    r = CompanyRule(
        title=payload.title.strip(),
        category=payload.category.strip(),
        description=payload.description.strip(),
        effective_date=payload.effective_date,
        review_date=payload.review_date,
        status=payload.status.upper(),
        audience_scope=payload.audience_scope.upper(),
        target_manager_ids=json.dumps(sorted(set(payload.target_manager_ids))),
        target_department_ids=json.dumps(sorted(set(payload.target_department_ids))),
        target_team_ids=json.dumps(sorted(set(payload.target_team_ids))),
        requires_acknowledgement=payload.requires_acknowledgement,
        created_by_id=admin.id,
    )
    db.add(r)
    db.flush()
    log_audit(db, "CREATE_COMPANY_RULE", "CompanyRule", str(r.id), admin.id, admin.email, f"{r.title} ({r.status})")
    db.commit()
    db.refresh(r)
    return {"id": r.id, "title": r.title, "status": r.status}


@router.put("/{rule_id}")
def update_rule(rule_id: int, payload: RulePayload, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    r = db.query(CompanyRule).filter(CompanyRule.id == rule_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Company rule not found")
    r.title = payload.title.strip()
    r.category = payload.category.strip()
    r.description = payload.description.strip()
    r.effective_date = payload.effective_date
    r.review_date = payload.review_date
    r.status = payload.status.upper()
    r.audience_scope = payload.audience_scope.upper()
    r.target_manager_ids = json.dumps(sorted(set(payload.target_manager_ids)))
    r.target_department_ids = json.dumps(sorted(set(payload.target_department_ids)))
    r.target_team_ids = json.dumps(sorted(set(payload.target_team_ids)))
    r.requires_acknowledgement = payload.requires_acknowledgement
    log_audit(db, "UPDATE_COMPANY_RULE", "CompanyRule", str(r.id), admin.id, admin.email, f"{r.title} ({r.status})")
    db.commit()
    return {"message": "Company rule updated", "status": r.status}


@router.post("/{rule_id}/archive")
def archive_rule(rule_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    r = db.query(CompanyRule).filter(CompanyRule.id == rule_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Company rule not found")
    r.status = "ARCHIVED"
    log_audit(db, "ARCHIVE_COMPANY_RULE", "CompanyRule", str(r.id), admin.id, admin.email, r.title)
    db.commit()
    return {"message": "Rule archived"}


@router.post("/{rule_id}/acknowledge")
def acknowledge_rule(rule_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = db.query(CompanyRule).filter(CompanyRule.id == rule_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Company rule not found")
    if not _can_view_rule(db, user, r):
        raise HTTPException(status_code=403, detail="Rule is outside your authorized audience")
    existing = db.query(RuleAcknowledgement).filter(RuleAcknowledgement.rule_id == r.id, RuleAcknowledgement.user_id == user.id).first()
    if not existing:
        existing = RuleAcknowledgement(rule_id=r.id, user_id=user.id, acknowledged_at=utc_now())
        db.add(existing)
        log_audit(db, "ACKNOWLEDGE_RULE", "CompanyRule", str(r.id), user.id, user.email, r.title)
        db.commit()
        db.refresh(existing)
    return {"acknowledged": True, "acknowledged_at": existing.acknowledged_at.isoformat()}


@router.get("/{rule_id}/acknowledgements")
def get_rule_acknowledgements(rule_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    r = db.query(CompanyRule).filter(CompanyRule.id == rule_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Company rule not found")
    targets = _resolve_target_managers(db, r)
    users = {u.id: u for u in db.query(User).filter(User.id.in_(targets)).all()} if targets else {}
    acks = {
        a.user_id: a.acknowledged_at.isoformat() if a.acknowledged_at else None
        for a in db.query(RuleAcknowledgement).filter(RuleAcknowledgement.rule_id == r.id).all()
    }
    acked, pending = [], []
    for uid, u in users.items():
        row = {"id": uid, "full_name": u.full_name, "email": u.email, "designation": u.designation, "acknowledged_at": acks.get(uid)}
        (acked if uid in acks else pending).append(row)
    return {"rule_id": r.id, "title": r.title, "acknowledged": acked, "pending": pending}
