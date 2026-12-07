"""
Çekirdek modül: Cihazlar.

Sistemin kalbi. Cihazları listeler ve TEK komut yolu ile durum değiştirir.
Hem arayüz butonları hem (ileride) kural motoru bu komut yolunu çağırır.
Home Assistant bağlanınca komut tam da set_device_state içinden gider.
"""

from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from core.database import get_db

router = APIRouter(prefix="/devices", tags=["devices"])


class Device(BaseModel):
    id: int
    name: str
    type: str
    state: str
    room: Optional[str] = None


class StateChange(BaseModel):
    state: str  # "on" veya "off"


class NewDevice(BaseModel):
    name: str
    type: str                       # light, plug, climate, fan, robot
    room: Optional[str] = None
    ha_entity_id: Optional[str] = None


def change_device_state(device_id: int, new_state: str, source: str = "manual") -> dict:
    """
    Cihaz durumunu değiştiren TEK fonksiyon. Her yerden (buton, kural, robot)
    burası çağrılır. Dönüş: güncel cihaz.
    """
    if new_state not in ("on", "off"):
        raise HTTPException(400, "state yalnızca 'on' veya 'off' olabilir")

    with get_db() as conn:
        device = conn.execute(
            "SELECT * FROM devices WHERE id = ?", (device_id,)
        ).fetchone()
        if device is None:
            raise HTTPException(404, "Cihaz bulunamadı")

        conn.execute(
            "UPDATE devices SET state = ? WHERE id = ?", (new_state, device_id)
        )
        conn.execute(
            "INSERT INTO device_logs (device_id, new_state, source, changed_at) "
            "VALUES (?, ?, ?, ?)",
            (device_id, new_state, source, datetime.now().isoformat()),
        )

        # --- Home Assistant'a geçişte burası açılır ---
        # if device["ha_entity_id"]:
        #     from modules.home_assistant import send_command
        #     send_command(device["ha_entity_id"], new_state)
        # ----------------------------------------------

        updated = conn.execute(
            "SELECT id, name, type, state, room FROM devices WHERE id = ?",
            (device_id,),
        ).fetchone()
        return dict(updated)


@router.get("", response_model=List[Device])
def list_devices():
    """Tüm cihazları döndürür."""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, name, type, state, room FROM devices ORDER BY id"
        ).fetchall()
        return [dict(r) for r in rows]


@router.post("", response_model=Device)
def create_device(dev: NewDevice):
    """Yeni bir cihaz ekler (manuel ya da bir entegrasyondan içe aktarma)."""
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO devices (name, type, state, room, ha_entity_id) "
            "VALUES (?, ?, 'off', ?, ?)",
            (dev.name, dev.type, dev.room, dev.ha_entity_id),
        )
        row = conn.execute(
            "SELECT id, name, type, state, room FROM devices WHERE id = ?",
            (cur.lastrowid,),
        ).fetchone()
        return dict(row)


@router.delete("/{device_id}")
def delete_device(device_id: int):
    """Bir cihazı siler."""
    with get_db() as conn:
        conn.execute("DELETE FROM devices WHERE id = ?", (device_id,))
        conn.execute("DELETE FROM device_logs WHERE device_id = ?", (device_id,))
    return {"ok": True}


@router.post("/{device_id}/state", response_model=Device)
def set_device_state(device_id: int, change: StateChange):
    """Bir cihazı açar/kapatır (elle kontrol)."""
    return change_device_state(device_id, change.state, source="manual")


@router.get("/{device_id}/logs")
def device_logs(device_id: int, limit: int = 20):
    """Bir cihazın son durum değişikliklerini döndürür."""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT new_state, source, changed_at FROM device_logs "
            "WHERE device_id = ? ORDER BY id DESC LIMIT ?",
            (device_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]
