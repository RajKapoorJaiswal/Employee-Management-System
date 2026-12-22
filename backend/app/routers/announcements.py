import json
import uuid
from datetime import date, datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.dependencies import (
    get_current_user, get_manager_department_ids, get_manager_team_ids, require_admin,
)
from app.models.auth import User
from app.models.engagement import Announcement, AnnouncementReadReceipt, Notification
from app.models.organization import Department, Team
from app.security import utc_now
from app.services.audit import log_audit

router = APIRouter(prefix="/api/announcements", tags=["Company Announcements"])

ALLOWED_ATT_EXTS = {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".jpg", ".jpeg", ".png"}


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def _parse_int_list(raw: str | None) -> list[int]:
    if not raw:
        return []
    try:
        vals = json.loads(raw)
        return [int(x) for x in vals if str(x).isdigit()]
    except Exception:
        return []


def _effective_status(a: Announcement, now: datetime) -> str:
    if a.status == "ARCHIVED" or not a.is_active:
        return "ARCHIVED"
    if a.status == "DRAFT":
        return "DRAFT"
    pub_at = _as_utc(a.publish_at)
    exp_at = _as_utc(a.expiry_at)
    if a.status == "SCHEDULED" and pub_at and pub_at > now:
        return "SCHEDULED"
    if exp_at and exp_at < now:
        return "EXPIRED"
    if a.expiry_date and a.expiry_date < now.date():
        return "EXPIRED"
    return "PUBLISHED"


def _resolve_target_manager_ids(db: Session, a: Announcement) -> set[int]:
    all_mgrs = [u.id for u in db.query(User).filter(User.role == "MANAGER", User.is_active == True).all()]
    scope = (a.audience_scope or "ALL").upper()
    if scope in ("ALL", "ALL_MANAGERS", "COMPANY"):
        return set(all_mgrs)

    target_mgrs: set[int] = set(_parse_int_list(a.target_manager_ids))
    t_depts = set(_parse_int_list(a.target_department_ids))
    t_teams = set(_parse_int_list(a.target_team_ids))
    if a.department_id:
        t_depts.add(a.department_id)
    if a.team_id:
        t_teams.add(a.team_id)

    if not t_depts and not t_teams and not target_mgrs:
        return set()

    for mid in all_mgrs:
        u = db.query(User).filter(User.id == mid).first()
        if not u:
            continue
        if t_depts and (get_manager_department_ids(db, u) & t_depts):
            target_mgrs.add(mid)
        if t_teams and (get_manager_team_ids(db, u) & t_teams):
            target_mgrs.add(mid)
    return target_mgrs


def _manager_can_view(db: Session, user: User, a: Announcement, now: datetime) -> bool:
    if user.role == "ADMIN":
        return True
    if _effective_status(a, now) != "PUBLISHED":
        return False
    return user.id in _resolve_target_manager_ids(db, a)


def _serialize(
    db: Session,
    a: Announcement,
    user: User,
    now: datetime,
    user_map: dict[int, str],
    read_map: dict[int, str],
) -> dict:
    eff = _effective_status(a, now)
    item = {
        "id": a.id,
        "title": a.title,
        "description": a.description,
        "category": a.category,
        "priority": a.priority,
        "status": eff,
        "audience_scope": a.audience_scope,
        "target_manager_ids": _parse_int_list(a.target_manager_ids),
        "target_department_ids": _parse_int_list(a.target_department_ids),
        "target_team_ids": _parse_int_list(a.target_team_ids),
        "publish_date": a.publish_date.isoformat(),
        "expiry_date": a.expiry_date.isoformat() if a.expiry_date else None,
        "publish_at": a.publish_at.isoformat() if a.publish_at else None,
        "expiry_at": a.expiry_at.isoformat() if a.expiry_at else None,
        "has_attachment": bool(a.attachment_stored),
        "attachment_name": a.attachment_name,
        "attachment_mime": a.attachment_mime,
        "attachment_size": a.attachment_size,
        "published_by": user_map.get(a.published_by_id, "Admin"),
        "is_read": a.id in read_map,
        "read_at": read_map.get(a.id),
        "created_at": a.created_at.isoformat() if a.created_at else None,
    }
    if user.role == "ADMIN":
        targets = _resolve_target_manager_ids(db, a)
        read_count = (
            db.query(AnnouncementReadReceipt)
            .filter(
                AnnouncementReadReceipt.announcement_id == a.id,
                AnnouncementReadReceipt.user_id.in_(targets) if targets else False,
            )
            .count()
            if targets
            else 0
        )
        item["target_count"] = len(targets)
        item["read_count"] = read_count
        item["unread_count"] = max(0, len(targets) - read_count)
    return item


def _notify_recipients(db: Session, a: Announcement, now: datetime) -> None:
    if _effective_status(a, now) != "PUBLISHED":
        return
    recipients = _resolve_target_manager_ids(db, a)
    for uid in recipients:
        exists = db.query(Notification).filter(
            Notification.user_id == uid,
            Notification.title == f"Announcement: {a.title}",
        ).first()
        if not exists:
            db.add(Notification(
                user_id=uid,
                title=f"Announcement: {a.title}",
                message=f"[{a.priority}] {a.category}: {a.description[:140]}",
                link="/manager/announcements",
            ))


class AnnouncementCreatePayload(BaseModel):
    title: str = Field(min_length=2, max_length=180)
    description: str = Field(min_length=2)
    category: str = "GENERAL"
    priority: str = "NORMAL"
    status: str = "PUBLISHED"  # DRAFT, SCHEDULED, PUBLISHED
    audience_scope: str = "ALL"  # ALL, ALL_MANAGERS, TARGETED
    target_manager_ids: list[int] = []
    target_department_ids: list[int] = []
    target_team_ids: list[int] = []
    publish_date: date | None = None
    expiry_date: date | None = None
    publish_at: datetime | None = None
    expiry_at: datetime | None = None


@router.get("/options")
def get_announcement_options(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    mgrs = db.query(User).filter(User.role == "MANAGER", User.is_active == True).order_by(User.full_name.asc()).all()
    depts = db.query(Department).order_by(Department.name.asc()).all()
    teams = db.query(Team).order_by(Team.name.asc()).all()
    return {
        "managers": [{"id": m.id, "full_name": m.full_name, "email": m.email, "designation": m.designation} for m in mgrs],
        "departments": [{"id": d.id, "name": d.name} for d in depts],
        "teams": [{"id": t.id, "name": t.name, "department_id": t.department_id} for t in teams],
    }


@router.get("/unread-count")
def get_unread_count(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    now = utc_now()
    rows = db.query(Announcement).filter(Announcement.is_active == True).all()
    visible = [a for a in rows if _manager_can_view(db, user, a, now)] if user.role == "MANAGER" else []
    read_ids = {
        r.announcement_id
        for r in db.query(AnnouncementReadReceipt).filter(AnnouncementReadReceipt.user_id == user.id).all()
    }
    return {"unread_count": sum(1 for a in visible if a.id not in read_ids)}


@router.get("")
def list_announcements(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    now = utc_now()
    rows = db.query(Announcement).order_by(Announcement.created_at.desc(), Announcement.id.desc()).all()
    if user.role == "MANAGER":
        rows = [a for a in rows if _manager_can_view(db, user, a, now)]
    user_map = {u.id: u.full_name for u in db.query(User).all()}
    read_map = {
        r.announcement_id: r.read_at.isoformat() if r.read_at else None
        for r in db.query(AnnouncementReadReceipt).filter(AnnouncementReadReceipt.user_id == user.id).all()
    }
    return [_serialize(db, a, user, now, user_map, read_map) for a in rows]


@router.post("", status_code=201)
def create_announcement(
    payload: AnnouncementCreatePayload,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    now = utc_now()
    st = payload.status.upper()
    if st not in ("DRAFT", "SCHEDULED", "PUBLISHED"):
        raise HTTPException(status_code=400, detail="Invalid status. Use DRAFT, SCHEDULED, or PUBLISHED")
    a = Announcement(
        title=payload.title.strip(),
        description=payload.description.strip(),
        category=payload.category.upper(),
        priority=payload.priority.upper(),
        status=st,
        audience_scope=payload.audience_scope.upper(),
        target_manager_ids=json.dumps(sorted(set(payload.target_manager_ids))),
        target_department_ids=json.dumps(sorted(set(payload.target_department_ids))),
        target_team_ids=json.dumps(sorted(set(payload.target_team_ids))),
        publish_date=payload.publish_date or (payload.publish_at.date() if payload.publish_at else now.date()),
        expiry_date=payload.expiry_date or (payload.expiry_at.date() if payload.expiry_at else None),
        publish_at=payload.publish_at,
        expiry_at=payload.expiry_at,
        is_active=True,
        published_by_id=admin.id,
    )
    db.add(a)
    db.flush()
    _notify_recipients(db, a, now)
    log_audit(db, "CREATE_ANNOUNCEMENT", "Announcement", str(a.id), admin.id, admin.email, f"{a.title} ({st}, {a.audience_scope})")
    db.commit()
    db.refresh(a)
    return {"id": a.id, "status": _effective_status(a, now), "title": a.title}


@router.put("/{announcement_id}")
def update_announcement(
    announcement_id: int,
    payload: AnnouncementCreatePayload,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    a = db.query(Announcement).filter(Announcement.id == announcement_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Announcement not found")
    now = utc_now()
    a.title = payload.title.strip()
    a.description = payload.description.strip()
    a.category = payload.category.upper()
    a.priority = payload.priority.upper()
    a.status = payload.status.upper()
    a.audience_scope = payload.audience_scope.upper()
    a.target_manager_ids = json.dumps(sorted(set(payload.target_manager_ids)))
    a.target_department_ids = json.dumps(sorted(set(payload.target_department_ids)))
    a.target_team_ids = json.dumps(sorted(set(payload.target_team_ids)))
    if payload.publish_date:
        a.publish_date = payload.publish_date
    a.expiry_date = payload.expiry_date
    a.publish_at = payload.publish_at
    a.expiry_at = payload.expiry_at
    _notify_recipients(db, a, now)
    log_audit(db, "UPDATE_ANNOUNCEMENT", "Announcement", str(a.id), admin.id, admin.email, f"Updated {a.title} ({a.status})")
    db.commit()
    return {"message": "Announcement updated", "status": _effective_status(a, now)}


@router.post("/{announcement_id}/archive")
def archive_announcement(announcement_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    a = db.query(Announcement).filter(Announcement.id == announcement_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Announcement not found")
    a.status = "ARCHIVED"
    a.is_active = False
    log_audit(db, "ARCHIVE_ANNOUNCEMENT", "Announcement", str(a.id), admin.id, admin.email, a.title)
    db.commit()
    return {"message": "Announcement archived"}


@router.post("/{announcement_id}/read")
def mark_announcement_read(
    announcement_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    a = db.query(Announcement).filter(Announcement.id == announcement_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Announcement not found")
    if not _manager_can_view(db, user, a, utc_now()):
        raise HTTPException(status_code=403, detail="Announcement is outside your authorized audience")
    existing = db.query(AnnouncementReadReceipt).filter(
        AnnouncementReadReceipt.announcement_id == a.id,
        AnnouncementReadReceipt.user_id == user.id,
    ).first()
    if not existing:
        existing = AnnouncementReadReceipt(announcement_id=a.id, user_id=user.id, read_at=utc_now())
        db.add(existing)
        db.commit()
        db.refresh(existing)
    return {"read": True, "read_at": existing.read_at.isoformat() if existing.read_at else None}


@router.get("/{announcement_id}/receipts")
def get_announcement_receipts(
    announcement_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    a = db.query(Announcement).filter(Announcement.id == announcement_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Announcement not found")
    targets = _resolve_target_manager_ids(db, a)
    users = {u.id: u for u in db.query(User).filter(User.id.in_(targets)).all()} if targets else {}
    receipts = {
        r.user_id: r.read_at.isoformat() if r.read_at else None
        for r in db.query(AnnouncementReadReceipt).filter(AnnouncementReadReceipt.announcement_id == a.id).all()
    }
    read_list = []
    unread_list = []
    for uid, u in users.items():
        entry = {"id": uid, "full_name": u.full_name, "email": u.email, "designation": u.designation, "read_at": receipts.get(uid)}
        if uid in receipts:
            read_list.append(entry)
        else:
            unread_list.append(entry)
    return {"announcement_id": a.id, "title": a.title, "read": read_list, "unread": unread_list}


@router.post("/{announcement_id}/attachment")
async def upload_announcement_attachment(
    announcement_id: int,
    file: UploadFile = File(...),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    a = db.query(Announcement).filter(Announcement.id == announcement_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Announcement not found")
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_ATT_EXTS:
        raise HTTPException(status_code=400, detail="Unsupported file type. Allowed: PDF, DOC, DOCX, XLS, XLSX, JPG, JPEG, PNG")
    data = await file.read()
    if len(data) == 0 or len(data) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Attachment must be between 1 byte and 10 MB")
    att_dir = get_settings().upload_path / "announcement_attachments"
    att_dir.mkdir(parents=True, exist_ok=True)
    stored = f"ann_{a.id}_{uuid.uuid4().hex[:10]}{ext}"
    (att_dir / stored).write_bytes(data)
    a.attachment_name = Path(file.filename or stored).name
    a.attachment_stored = stored
    a.attachment_mime = file.content_type
    a.attachment_size = len(data)
    log_audit(db, "UPLOAD_ANNOUNCEMENT_ATTACHMENT", "Announcement", str(a.id), admin.id, admin.email, a.attachment_name)
    db.commit()
    return {"attachment_name": a.attachment_name, "attachment_size": a.attachment_size}


@router.get("/{announcement_id}/attachment")
def download_announcement_attachment(
    announcement_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    a = db.query(Announcement).filter(Announcement.id == announcement_id).first()
    if not a or not a.attachment_stored:
        raise HTTPException(status_code=404, detail="Attachment not found")
    if not _manager_can_view(db, user, a, utc_now()):
        raise HTTPException(status_code=403, detail="You are not authorized to access this attachment")
    path = get_settings().upload_path / "announcement_attachments" / Path(a.attachment_stored).name
    if not path.exists():
        raise HTTPException(status_code=404, detail="Attachment file missing on server")
    return FileResponse(str(path), filename=a.attachment_name or path.name)
