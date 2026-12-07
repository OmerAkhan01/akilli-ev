"""Bildirim kutusu (arayüzdeki zil): listele, okundu işaretle."""
from fastapi import APIRouter

from core.database import get_db

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("")
def list_notifications(limit: int = 40):
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM notifications ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        unread = conn.execute("SELECT COUNT(*) AS n FROM notifications WHERE is_read=0").fetchone()["n"]
    return {"unread": unread, "items": [dict(r) for r in rows]}


@router.post("/read")
def mark_all_read():
    with get_db() as conn:
        conn.execute("UPDATE notifications SET is_read=1")
    return {"ok": True}
