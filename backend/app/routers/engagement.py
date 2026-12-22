from datetime import date, datetime
from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user, has_permission, require_admin
from app.models.auth import User
from app.models.engagement import (
    Announcement, KnowledgeArticle, Meeting, Notification, TrainingEnrollment, TrainingProgram,
)
from app.models.organization import Department, Employee, Team
from app.security import decode_access_token

router = APIRouter(prefix="/api/engagement", tags=["Training, Announcements & Meetings"])


class TrainingPayload(BaseModel):
    title: str
    description: str | None = None
    trainer_name: str | None = None
    department_id: int | None = None
    team_id: int | None = None
    start_date: date | None = None
    end_date: date | None = None
    status: str = "SCHEDULED"


class EnrollPayload(BaseModel):
    employee_id: int


class AnnouncementPayload(BaseModel):
    title: str
    description: str
    category: str = "COMPANY"
    audience_scope: str = "ALL"
    department_id: int | None = None
    team_id: int | None = None
    publish_date: date
    expiry_date: date | None = None
    is_active: bool = True


class MeetingPayload(BaseModel):
    title: str
    description: str | None = None
    agenda: str | None = None
    department_id: int | None = None
    team_id: int | None = None
    scheduled_at: datetime
    end_time: datetime | None = None
    duration_minutes: int = 30
    meeting_type: str = "ONLINE"  # ONLINE, OFFLINE, HYBRID
    meeting_url: str | None = None
    location: str | None = None
    participant_ids: str | None = None
    status: str = "SCHEDULED"


class KnowledgePayload(BaseModel):
    title: str
    category: str = "Policy"
    content: str


@router.get("/training")
def list_training(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    dept_map = {d.id: d.name for d in db.query(Department).all()}
    rows = db.query(TrainingProgram).order_by(TrainingProgram.created_at.desc()).all()
    return [
        {
            "id": p.id, "title": p.title, "description": p.description, "trainer_name": p.trainer_name,
            "department_id": p.department_id, "department_name": dept_map.get(p.department_id),
            "start_date": p.start_date.isoformat() if p.start_date else None,
            "end_date": p.end_date.isoformat() if p.end_date else None,
            "status": p.status,
            "enrolled_count": db.query(TrainingEnrollment).filter(TrainingEnrollment.program_id == p.id).count(),
            "is_demo": p.is_demo,
        }
        for p in rows
    ]


@router.post("/training", status_code=201)
def create_training(payload: TrainingPayload, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role == "MANAGER" and not has_permission(db, user, "training.create"):
        raise HTTPException(status_code=403, detail="Permission denied: training.create")
    p = TrainingProgram(**payload.model_dump(), created_by_id=user.id)
    db.add(p)
    db.commit()
    db.refresh(p)
    return {"id": p.id}


@router.post("/training/{program_id}/enroll", status_code=201)
def enroll_employee(program_id: int, payload: EnrollPayload, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    exists = db.query(TrainingEnrollment).filter(
        TrainingEnrollment.program_id == program_id, TrainingEnrollment.employee_id == payload.employee_id
    ).first()
    if exists:
        raise HTTPException(status_code=400, detail="Employee is already enrolled")
    db.add(TrainingEnrollment(program_id=program_id, employee_id=payload.employee_id))
    db.commit()
    return {"message": "Employee enrolled"}


@router.get("/announcements")
def list_announcements(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(Announcement).order_by(Announcement.publish_date.desc(), Announcement.id.desc()).all()
    user_map = {u.id: u.full_name for u in db.query(User).all()}
    return [
        {
            "id": a.id, "title": a.title, "description": a.description, "category": a.category,
            "audience_scope": a.audience_scope, "publish_date": a.publish_date.isoformat(),
            "expiry_date": a.expiry_date.isoformat() if a.expiry_date else None,
            "is_active": a.is_active, "published_by": user_map.get(a.published_by_id),
            "is_demo": a.is_demo,
        }
        for a in rows
    ]


@router.post("/announcements", status_code=201)
def create_announcement(payload: AnnouncementPayload, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role == "MANAGER" and not has_permission(db, user, "announcements.publish"):
        raise HTTPException(status_code=403, detail="Permission denied: announcements.publish")
    a = Announcement(**payload.model_dump(), published_by_id=user.id)
    db.add(a)
    db.commit()
    db.refresh(a)
    return {"id": a.id}


@router.delete("/announcements/{ann_id}")
def delete_announcement(ann_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    a = db.query(Announcement).filter(Announcement.id == ann_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Announcement not found")
    db.delete(a)
    db.commit()
    return {"message": "Announcement deleted"}


def _parse_participant_ids(raw: str | None) -> list[int]:
    if not raw:
        return []
    out = []
    for part in str(raw).replace("[", "").replace("]", "").split(","):
        p = part.strip()
        if p.isdigit():
            out.append(int(p))
    return sorted(set(out))


@router.get("/meetings/managers")
def search_invitable_managers(search: str = "", admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Searchable active Manager accounts for live meeting invitations (excludes non-Manager employees)."""
    dept_map = {d.id: d.name for d in db.query(Department).all()}
    mgrs = db.query(User).filter(User.role == "MANAGER", User.is_active == True).order_by(User.full_name.asc()).all()
    q = search.strip().lower()
    out = []
    for m in mgrs:
        dname = dept_map.get(m.manager_profile.department_id) if (m.manager_profile and m.manager_profile.department_id) else "General"
        if q and q not in f"{m.full_name} {m.email} {m.designation or ''} {dname}".lower():
            continue
        out.append({
            "id": m.id,
            "full_name": m.full_name,
            "email": m.email,
            "designation": m.designation or "Manager",
            "department_name": dname,
            "avatar_url": m.avatar_url,
        })
    return out


@router.get("/meetings")
def list_meetings(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(Meeting).order_by(Meeting.scheduled_at.desc()).all()
    if user.role == "MANAGER":
        rows = [
            m for m in rows
            if m.organized_by_id == user.id
            or not _parse_participant_ids(m.participant_ids)
            or user.id in _parse_participant_ids(m.participant_ids)
        ]
    team_map = {t.id: t.name for t in db.query(Team).all()}
    dept_map = {d.id: d.name for d in db.query(Department).all()}
    user_map = {u.id: u.full_name for u in db.query(User).all()}
    return [
        {
            "id": m.id, "title": m.title, "description": m.description, "agenda": m.agenda,
            "department_id": m.department_id, "department_name": dept_map.get(m.department_id),
            "team_id": m.team_id, "team_name": team_map.get(m.team_id),
            "scheduled_at": m.scheduled_at.isoformat(),
            "end_time": m.end_time.isoformat() if m.end_time else None,
            "duration_minutes": m.duration_minutes,
            "meeting_type": m.meeting_type,
            "meeting_url": m.meeting_url,
            "location": m.location,
            "status": m.status,
            "participant_ids": _parse_participant_ids(m.participant_ids),
            "invited_names": [user_map[uid] for uid in _parse_participant_ids(m.participant_ids) if uid in user_map],
            "organized_by_name": user_map.get(m.organized_by_id),
        }
        for m in rows
    ]


@router.post("/meetings", status_code=201)
def create_meeting(payload: MeetingPayload, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if payload.end_time and payload.end_time <= payload.scheduled_at:
        raise HTTPException(status_code=400, detail="End time must be after start time")
    if payload.meeting_url and not payload.meeting_url.startswith(("https://", "http://")):
        raise HTTPException(status_code=400, detail="Meeting URL must start with https:// or http://")

    selected_ids = _parse_participant_ids(payload.participant_ids)
    if selected_ids:
        valid_mgrs = db.query(User).filter(User.id.in_(selected_ids), User.role == "MANAGER", User.is_active == True).all()
        valid_ids = [u.id for u in valid_mgrs]
        if len(valid_ids) != len(selected_ids):
            raise HTTPException(status_code=400, detail="Only active Manager accounts can be invited to meetings")
        invitees = valid_mgrs
    else:
        valid_ids = []
        invitees = db.query(User).filter(User.role == "MANAGER", User.is_active == True, User.id != user.id).all()

    data = payload.model_dump()
    data["meeting_type"] = payload.meeting_type.upper()
    data["participant_ids"] = ",".join(str(i) for i in valid_ids) if valid_ids else None
    if data["status"].upper() == "INSTANT" or data["meeting_type"] == "INSTANT":
        data["status"] = "LIVE"
    m = Meeting(**data, organized_by_id=user.id)
    db.add(m)
    db.flush()

    label = "Live Meeting Now" if m.status == "LIVE" else "Meeting Invitation"
    for inv in invitees:
        if inv.id == user.id:
            continue
        db.add(Notification(
            user_id=inv.id,
            title=f"{label}: {m.title}",
            message=f"{'Started LIVE' if m.status == 'LIVE' else 'Scheduled'} by {user.full_name}. Click to join.",
            link=f"/manager/meetings?join={m.id}",
        ))
    db.commit()
    db.refresh(m)
    return {"id": m.id, "status": m.status, "invited_count": len(invitees), "invite_path": f"/manager/meetings?join={m.id}"}


@router.post("/meetings/{meeting_id}/join")
def join_meeting_check(meeting_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    m = db.query(Meeting).filter(Meeting.id == meeting_id).first()
    if not m:
        raise HTTPException(status_code=404, detail="Meeting not found")
    invited = _parse_participant_ids(m.participant_ids)
    if user.role == "MANAGER" and m.organized_by_id != user.id and invited and user.id not in invited:
        raise HTTPException(status_code=403, detail="You were not invited to this meeting")
    if m.status == "ENDED":
        raise HTTPException(status_code=400, detail="This meeting has ended.")
    if m.status == "CANCELLED":
        raise HTTPException(status_code=400, detail="This meeting has been cancelled.")
    return {"allowed": True, "meeting_id": m.id, "title": m.title, "status": m.status}


@router.put("/meetings/{meeting_id}")
def update_meeting(meeting_id: int, payload: MeetingPayload, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    m = db.query(Meeting).filter(Meeting.id == meeting_id).first()
    if not m:
        raise HTTPException(status_code=404, detail="Meeting not found")
    if user.role != "ADMIN" and m.organized_by_id != user.id:
        raise HTTPException(status_code=403, detail="Only the organizer or Admin can edit this meeting")
    if payload.meeting_url and not payload.meeting_url.startswith(("https://", "http://")):
        raise HTTPException(status_code=400, detail="Meeting URL must start with https:// or http://")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(m, k, v)
    db.commit()
    return {"message": "Meeting updated"}


@router.post("/meetings/{meeting_id}/cancel")
def cancel_meeting(meeting_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    m = db.query(Meeting).filter(Meeting.id == meeting_id).first()
    if not m:
        raise HTTPException(status_code=404, detail="Meeting not found")
    if user.role != "ADMIN" and m.organized_by_id != user.id:
        raise HTTPException(status_code=403, detail="Only the organizer or Admin can cancel this meeting")
    m.status = "CANCELLED"
    db.commit()
    return {"message": "Meeting cancelled"}


_meeting_rooms: dict[int, dict[int, WebSocket]] = {}


@router.post("/meetings/{meeting_id}/start")
def start_meeting(meeting_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    m = db.query(Meeting).filter(Meeting.id == meeting_id).first()
    if not m:
        raise HTTPException(status_code=404, detail="Meeting not found")
    if user.role != "ADMIN" and m.organized_by_id != user.id:
        raise HTTPException(status_code=403, detail="Only the host or Admin can start this meeting")
    m.status = "LIVE"
    db.commit()
    return {"message": "Meeting started", "status": "LIVE"}


@router.post("/meetings/{meeting_id}/end")
def end_meeting(meeting_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    m = db.query(Meeting).filter(Meeting.id == meeting_id).first()
    if not m:
        raise HTTPException(status_code=404, detail="Meeting not found")
    if user.role != "ADMIN" and m.organized_by_id != user.id:
        raise HTTPException(status_code=403, detail="Only the host or Admin can end this meeting")
    m.status = "ENDED"
    db.commit()
    return {"message": "Meeting ended", "status": "ENDED"}


@router.websocket("/meetings/{meeting_id}/ws")
async def meeting_signaling_ws(websocket: WebSocket, meeting_id: int, token: str):
    """WebRTC signaling relay (offer/answer/ice-candidate/join/leave) for in-app live meetings."""
    payload = decode_access_token(token)
    if not payload or "sub" not in payload:
        await websocket.close(code=4401)
        return
    uid = int(payload["sub"])
    await websocket.accept()
    room = _meeting_rooms.setdefault(meeting_id, {})
    room[uid] = websocket
    for peer_id, peer_ws in list(room.items()):
        if peer_id != uid:
            try:
                await peer_ws.send_json({"type": "peer_joined", "user_id": uid})
            except Exception:
                pass
    try:
        while True:
            data = await websocket.receive_json()
            target_id = data.get("target_user_id")
            if target_id and int(target_id) in room:
                await room[int(target_id)].send_json({**data, "from_user_id": uid})
            else:
                for peer_id, peer_ws in list(room.items()):
                    if peer_id != uid:
                        await peer_ws.send_json({**data, "from_user_id": uid})
    except WebSocketDisconnect:
        room.pop(uid, None)
        for peer_ws in list(room.values()):
            try:
                await peer_ws.send_json({"type": "peer_left", "user_id": uid})
            except Exception:
                pass


@router.get("/knowledge")
def list_knowledge(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(KnowledgeArticle).filter(KnowledgeArticle.is_active == True).order_by(KnowledgeArticle.created_at.desc()).all()
    return [{"id": k.id, "title": k.title, "category": k.category, "content": k.content} for k in rows]


@router.post("/knowledge", status_code=201)
def create_knowledge(payload: KnowledgePayload, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    k = KnowledgeArticle(**payload.model_dump(), created_by_id=admin.id)
    db.add(k)
    db.commit()
    db.refresh(k)
    return {"id": k.id}
