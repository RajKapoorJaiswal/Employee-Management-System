import uuid
from pathlib import Path
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.dependencies import get_current_user
from app.models.auth import User
from app.models.engagement import Message
from app.security import decode_access_token

router = APIRouter(prefix="/api/messages", tags=["Internal Messaging"])

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
VIDEO_EXTS = {".mp4", ".webm", ".mov"}
PDF_EXTS = {".pdf"}
DOC_EXTS = {".doc", ".docx", ".txt", ".csv", ".xlsx"}
ALLOWED_EXTS = IMAGE_EXTS | VIDEO_EXTS | PDF_EXTS | DOC_EXTS
MAX_BYTES = 25 * 1024 * 1024  # 25 MB


def _classify_ext(ext: str) -> str:
    if ext in IMAGE_EXTS:
        return "IMAGE"
    if ext in VIDEO_EXTS:
        return "VIDEO"
    if ext in PDF_EXTS:
        return "PDF"
    return "DOCUMENT"


class SendMessagePayload(BaseModel):
    receiver_user_id: int
    body: str = Field(min_length=1, max_length=4000)


class _ConnectionManager:
    def __init__(self):
        self.active: dict[int, list[WebSocket]] = {}

    async def connect(self, user_id: int, ws: WebSocket):
        await ws.accept()
        self.active.setdefault(user_id, []).append(ws)

    def disconnect(self, user_id: int, ws: WebSocket):
        if user_id in self.active and ws in self.active[user_id]:
            self.active[user_id].remove(ws)
            if not self.active[user_id]:
                del self.active[user_id]

    async def push(self, user_id: int, payload: dict):
        for ws in list(self.active.get(user_id, [])):
            try:
                await ws.send_json(payload)
            except Exception:
                self.disconnect(user_id, ws)


ws_manager = _ConnectionManager()


def _serialize_msg(m: Message, current_user_id: int, sender_name: str) -> dict:
    return {
        "id": m.id,
        "sender_user_id": m.sender_user_id,
        "receiver_user_id": m.receiver_user_id,
        "sender_name": sender_name,
        "is_mine": m.sender_user_id == current_user_id,
        "body": m.body,
        "attachment_name": m.attachment_name,
        "attachment_type": m.attachment_type,
        "attachment_mime": m.attachment_mime,
        "attachment_size": m.attachment_size,
        "attachment_url": f"/api/messages/attachments/{m.id}" if m.attachment_stored else None,
        "is_read": m.is_read,
        "created_at": m.created_at.isoformat() if m.created_at else None,
    }


@router.get("/contacts")
def list_contacts(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    contacts = (
        db.query(User)
        .filter(User.role.in_(["ADMIN", "MANAGER"]), User.is_active == True, User.id != user.id)
        .order_by(User.full_name.asc())
        .all()
    )
    out = []
    for c in contacts:
        unread = db.query(Message).filter(
            Message.sender_user_id == c.id,
            Message.receiver_user_id == user.id,
            Message.is_read == False,
        ).count()
        last = db.query(Message).filter(
            or_(
                and_(Message.sender_user_id == user.id, Message.receiver_user_id == c.id),
                and_(Message.sender_user_id == c.id, Message.receiver_user_id == user.id),
            )
        ).order_by(Message.created_at.desc()).first()
        preview = None
        if last:
            preview = last.body[:80] if last.body else (f"Attachment: {last.attachment_name}" if last.attachment_name else "")
        out.append({
            "id": c.id,
            "full_name": c.full_name,
            "email": c.email,
            "role": c.role,
            "designation": c.designation,
            "avatar_url": c.avatar_url,
            "online": c.id in ws_manager.active,
            "unread_count": unread,
            "last_message": preview,
            "last_message_at": last.created_at.isoformat() if last else None,
        })
    return out


@router.get("/unread-count")
def unread_count(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    cnt = db.query(Message).filter(Message.receiver_user_id == user.id, Message.is_read == False).count()
    return {"unread_count": cnt}


@router.get("/conversation/{other_user_id}")
def get_conversation(other_user_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    other = db.query(User).filter(User.id == other_user_id, User.is_active == True).first()
    if not other or other.role not in ("ADMIN", "MANAGER"):
        raise HTTPException(status_code=404, detail="Conversation user not found")

    db.query(Message).filter(
        Message.sender_user_id == other_user_id,
        Message.receiver_user_id == user.id,
        Message.is_read == False,
    ).update({"is_read": True})
    db.commit()

    rows = db.query(Message).filter(
        or_(
            and_(Message.sender_user_id == user.id, Message.receiver_user_id == other_user_id),
            and_(Message.sender_user_id == other_user_id, Message.receiver_user_id == user.id),
        )
    ).order_by(Message.created_at.asc()).limit(250).all()

    return [
        _serialize_msg(m, user.id, user.full_name if m.sender_user_id == user.id else other.full_name)
        for m in rows
    ]


@router.post("/send", status_code=201)
async def send_message(payload: SendMessagePayload, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    receiver = db.query(User).filter(User.id == payload.receiver_user_id, User.is_active == True).first()
    if not receiver or receiver.role not in ("ADMIN", "MANAGER"):
        raise HTTPException(status_code=404, detail="Recipient not found")
    msg = Message(sender_user_id=user.id, receiver_user_id=receiver.id, body=payload.body.strip(), is_read=False)
    db.add(msg)
    db.commit()
    db.refresh(msg)
    out = _serialize_msg(msg, user.id, user.full_name)
    await ws_manager.push(receiver.id, {"type": "new_message", "message": {**out, "is_mine": False}})
    return out


@router.post("/upload", status_code=201)
async def send_message_with_attachment(
    receiver_user_id: int = Form(...),
    body: str = Form(default=""),
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    receiver = db.query(User).filter(User.id == receiver_user_id, User.is_active == True).first()
    if not receiver or receiver.role not in ("ADMIN", "MANAGER"):
        raise HTTPException(status_code=404, detail="Recipient not found")
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing filename")
    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_EXTS:
        raise HTTPException(status_code=400, detail=f"File type {ext} not allowed. Supported: images, videos, PDF, DOC, TXT, CSV, XLSX.")
    raw = await file.read()
    if len(raw) > MAX_BYTES:
        raise HTTPException(status_code=400, detail="Attachment exceeds 25 MB limit")

    msg_dir = get_settings().upload_path / "messages"
    msg_dir.mkdir(parents=True, exist_ok=True)
    stored = f"{uuid.uuid4().hex}{ext}"
    (msg_dir / stored).write_bytes(raw)

    msg = Message(
        sender_user_id=user.id,
        receiver_user_id=receiver.id,
        body=body.strip() or f"Shared {file.filename}",
        attachment_name=Path(file.filename).name[:250],
        attachment_stored=stored,
        attachment_type=_classify_ext(ext),
        attachment_mime=file.content_type or "application/octet-stream",
        attachment_size=len(raw),
        is_read=False,
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)
    out = _serialize_msg(msg, user.id, user.full_name)
    await ws_manager.push(receiver.id, {"type": "new_message", "message": {**out, "is_mine": False}})
    return out


@router.get("/attachments/{message_id}")
def download_attachment(message_id: int, token: str | None = None, db: Session = Depends(get_db)):
    # Supports query ?token=... for inline <img>/<video>/<iframe> previews as well as Bearer auth
    if not token:
        raise HTTPException(status_code=401, detail="Authentication token required")
    payload = decode_access_token(token)
    if not payload or "sub" not in payload:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    uid = int(payload["sub"])
    msg = db.query(Message).filter(Message.id == message_id).first()
    if not msg or not msg.attachment_stored:
        raise HTTPException(status_code=404, detail="Attachment not found")
    if uid not in (msg.sender_user_id, msg.receiver_user_id):
        raise HTTPException(status_code=403, detail="Not authorized to access this private attachment")
    path = get_settings().upload_path / "messages" / Path(msg.attachment_stored).name
    if not path.exists():
        raise HTTPException(status_code=404, detail="Attachment file missing on server")
    return FileResponse(str(path), media_type=msg.attachment_mime, filename=msg.attachment_name)


@router.websocket("/ws")
async def messaging_websocket(websocket: WebSocket, token: str):
    payload = decode_access_token(token)
    if not payload or "sub" not in payload:
        await websocket.close(code=4401)
        return
    user_id = int(payload["sub"])
    await ws_manager.connect(user_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(user_id, websocket)
