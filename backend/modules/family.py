"""
Modül: Aile merkezi — üyeler, durum ("iyiyim / yardım lazım"), sohbet, görev + alışveriş
listesi, ortak takvim. Henüz giriş (auth) yok: arayüzde "ben kimim" seçilir; giriş
eklenince üyeler gerçek hesaplara bağlanır (Supabase Auth).
"""
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from core import events, notifications
from core.database import get_db

router = APIRouter(prefix="/family", tags=["family"])


def _now():
    return datetime.now().isoformat()


class Member(BaseModel):
    name: str
    role: str = "parent"          # parent / child


class StatusReq(BaseModel):
    status: str                   # safe / help


class Msg(BaseModel):
    member_id: Optional[int] = None
    author: str
    body: str


class Item(BaseModel):
    kind: str                     # task / shopping
    title: str
    assignee: Optional[str] = None


class Ev(BaseModel):
    title: str
    starts_on: str                # YYYY-MM-DD
    starts_at: Optional[str] = None
    note: Optional[str] = None


# ---- üyeler ve durum
@router.get("/members")
def members():
    with get_db() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM family_members ORDER BY id").fetchall()]


@router.post("/members")
def add_member(m: Member):
    if not m.name.strip():
        raise HTTPException(400, "İsim gerekli")
    with get_db() as conn:
        cur = conn.execute("INSERT INTO family_members (name, role) VALUES (?, ?)",
                           (m.name.strip(), m.role if m.role in ("parent", "child") else "parent"))
        return dict(conn.execute("SELECT * FROM family_members WHERE id=?", (cur.lastrowid,)).fetchone())


@router.delete("/members/{mid}")
def del_member(mid: int):
    with get_db() as conn:
        conn.execute("DELETE FROM family_members WHERE id=?", (mid,))
    return {"ok": True}


@router.post("/members/{mid}/status")
def set_status(mid: int, req: StatusReq):
    if req.status not in ("safe", "help"):
        raise HTTPException(400, "status: safe veya help")
    with get_db() as conn:
        m = conn.execute("SELECT * FROM family_members WHERE id=?", (mid,)).fetchone()
        if not m:
            raise HTTPException(404, "Üye bulunamadı")
        conn.execute("UPDATE family_members SET status=?, status_at=? WHERE id=?", (req.status, _now(), mid))
        text = "{} iyi olduğunu bildirdi".format(m["name"]) if req.status == "safe" else "{} YARDIM istiyor".format(m["name"])
        conn.execute("INSERT INTO family_messages (member_id, author, body, kind, created_at) VALUES (?,?,?,?,?)",
                     (mid, "Sistem", text, "system", _now()))
    if req.status == "help":
        from modules.emergency import create_alert   # geç içe aktarma: döngüsel bağımlılığı önler
        create_alert("sos", False, text, source="family")
    else:
        notifications.notify("Aile durumu", text, "info")
    events.publish("family.status", {"member_id": mid, "status": req.status})
    return {"ok": True}


# ---- sohbet
@router.get("/messages")
def messages(limit: int = 60):
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM family_messages ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in reversed(rows)]


@router.post("/messages")
def send_message(m: Msg):
    if not m.body.strip():
        raise HTTPException(400, "Mesaj boş")
    with get_db() as conn:
        cur = conn.execute("INSERT INTO family_messages (member_id, author, body, kind, created_at) VALUES (?,?,?,?,?)",
                           (m.member_id, m.author, m.body.strip(), "chat", _now()))
        row = dict(conn.execute("SELECT * FROM family_messages WHERE id=?", (cur.lastrowid,)).fetchone())
    events.publish("family.message", {"author": m.author})
    return row


# ---- görevler ve alışveriş
@router.get("/items")
def items(kind: Optional[str] = None):
    with get_db() as conn:
        if kind:
            rows = conn.execute("SELECT * FROM family_items WHERE kind=? ORDER BY done, id DESC", (kind,)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM family_items ORDER BY done, id DESC").fetchall()
    return [dict(r) for r in rows]


@router.post("/items")
def add_item(i: Item):
    if i.kind not in ("task", "shopping") or not i.title.strip():
        raise HTTPException(400, "Geçersiz kayıt")
    with get_db() as conn:
        cur = conn.execute("INSERT INTO family_items (kind, title, assignee, done, created_at) VALUES (?,?,?,0,?)",
                           (i.kind, i.title.strip(), i.assignee, _now()))
        return dict(conn.execute("SELECT * FROM family_items WHERE id=?", (cur.lastrowid,)).fetchone())


@router.post("/items/{iid}/toggle")
def toggle_item(iid: int):
    with get_db() as conn:
        conn.execute("UPDATE family_items SET done = 1 - done WHERE id=?", (iid,))
    return {"ok": True}


@router.delete("/items/{iid}")
def del_item(iid: int):
    with get_db() as conn:
        conn.execute("DELETE FROM family_items WHERE id=?", (iid,))
    return {"ok": True}


# ---- ortak takvim
@router.get("/events")
def list_events():
    today = datetime.now().date().isoformat()
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM family_events WHERE starts_on >= ? ORDER BY starts_on, starts_at LIMIT 50",
                            (today,)).fetchall()
    return [dict(r) for r in rows]


@router.post("/events")
def add_event(e: Ev):
    if not e.title.strip():
        raise HTTPException(400, "Başlık gerekli")
    with get_db() as conn:
        cur = conn.execute("INSERT INTO family_events (title, starts_on, starts_at, note) VALUES (?,?,?,?)",
                           (e.title.strip(), e.starts_on, e.starts_at, e.note))
        return dict(conn.execute("SELECT * FROM family_events WHERE id=?", (cur.lastrowid,)).fetchone())


@router.delete("/events/{eid}")
def del_event(eid: int):
    with get_db() as conn:
        conn.execute("DELETE FROM family_events WHERE id=?", (eid,))
    return {"ok": True}
