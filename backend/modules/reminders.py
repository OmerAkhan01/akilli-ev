"""
Modül: Hatırlatmalar (Sprint 2).

Zaman bazlı hatırlatmalar: "Balıklara yem ver", "Çiçekleri sula".
Her hatırlatmanın bir programı var ("daily 09:00"). O saat geçtiyse ve
bugün henüz "yapıldı" işaretlenmediyse hatırlatma "zamanı geldi" (due) olur.
Kullanıcı "Yaptım" deyince son yapılma zamanı kaydedilir.

Not: Bildirim göndermek (telefona/tarayıcıya) için ayrı bir bildirim servisi
gerekir; demo'da "due" durumunu arayüzde göstererek aynı işi görüyoruz.
"""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter
from pydantic import BaseModel

from core.database import get_db

router = APIRouter(prefix="/reminders", tags=["reminders"])


class Reminder(BaseModel):
    title: str          # "Balıklara yem ver"
    schedule: str       # "daily 09:00"


def _is_due(schedule: str, last_done: Optional[str]) -> bool:
    """
    Bir hatırlatmanın şu an 'zamanı geldi' mi olduğunu hesaplar.
    schedule formatı: "daily HH:MM".
    """
    try:
        parts = schedule.split()
        if parts[0] != "daily":
            return False
        hh, mm = map(int, parts[1].split(":"))
    except (ValueError, IndexError):
        return False

    now = datetime.now()
    scheduled_today = now.replace(hour=hh, minute=mm, second=0, microsecond=0)

    # Henüz saat gelmediyse: zamanı değil
    if now < scheduled_today:
        return False

    # Bugün zaten yapıldıysa: zamanı değil
    if last_done:
        try:
            done = datetime.fromisoformat(last_done)
            if done.date() == now.date() and done >= scheduled_today:
                return False
        except ValueError:
            pass

    return True


@router.get("")
def list_reminders():
    """Tüm hatırlatmaları döndürür; her birinde 'due' (zamanı geldi) bilgisi var."""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM reminders WHERE enabled = 1 ORDER BY id"
        ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            d["due"] = _is_due(r["schedule"], r["last_done"])
            result.append(d)
        return result


@router.post("")
def create_reminder(reminder: Reminder):
    """Yeni bir hatırlatma ekler."""
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO reminders (title, schedule) VALUES (?, ?)",
            (reminder.title, reminder.schedule),
        )
        return {"id": cur.lastrowid, **reminder.model_dump()}


@router.post("/{reminder_id}/done")
def mark_done(reminder_id: int):
    """Kullanıcı hatırlatmayı 'yaptım' olarak işaretler."""
    with get_db() as conn:
        conn.execute(
            "UPDATE reminders SET last_done = ? WHERE id = ?",
            (datetime.now().isoformat(), reminder_id),
        )
    return {"ok": True}


@router.delete("/{reminder_id}")
def delete_reminder(reminder_id: int):
    """Bir hatırlatmayı siler (pasife alır)."""
    with get_db() as conn:
        conn.execute(
            "UPDATE reminders SET enabled = 0 WHERE id = ?", (reminder_id,)
        )
    return {"ok": True}
