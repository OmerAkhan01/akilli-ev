"""
Modül: Robot kontrolü (Sprint 3) — SİMÜLASYON.

Robot süpürge, zengin komutlu bir cihaz olarak modellenir (type='robot').
Gerçek robot donanımı olmadığı için davranışı simüle edilir: temizleme
ilerlemesi ve batarya zamanla değişir. Bu, sahte SENSÖR verisi değildir;
bir CİHAZIN kendi durumudur (donanım gelince gerçeğiyle değişir).

Gerçek robota geçiş: komutlar Home Assistant'ın vacuum servisine gönderilir,
durum oradan okunur; arayüz ve komut yapısı aynı kalır.
"""

import threading
import time

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from core.database import get_db
from core.devices import change_device_state

router = APIRouter(prefix="/robots", tags=["robots"])

ROBOT_COMMANDS = ("start", "pause", "stop", "return_home")

# Robotun simüle edilen iç durumu (robot_id -> durum)
# status: idle | cleaning | paused | returning | charging
_robot_state: dict[int, dict] = {}
_sim_running = False


class RobotCommand(BaseModel):
    command: str   # start, pause, stop, return_home


def _ensure_state(robot_id: int) -> dict:
    if robot_id not in _robot_state:
        _robot_state[robot_id] = {"status": "idle", "battery": 100, "progress": 0}
    return _robot_state[robot_id]


@router.get("")
def list_robots():
    """type='robot' cihazları, simüle durumlarıyla birlikte döndürür."""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, name, type, state, room FROM devices WHERE type = 'robot'"
        ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            d["sim"] = _ensure_state(r["id"])
            result.append(d)
        return result


@router.post("/{robot_id}/command")
def send_robot_command(robot_id: int, cmd: RobotCommand):
    """Robota komut gönderir ve simüle durumu günceller."""
    if cmd.command not in ROBOT_COMMANDS:
        raise HTTPException(400, f"Geçersiz komut. Geçerli: {ROBOT_COMMANDS}")

    st = _ensure_state(robot_id)

    if cmd.command == "start":
        st["status"] = "cleaning"
        change_device_state(robot_id, "on", source="manual")
    elif cmd.command == "pause":
        st["status"] = "paused"
    elif cmd.command == "stop":
        st["status"] = "idle"
        st["progress"] = 0
        change_device_state(robot_id, "off", source="manual")
    elif cmd.command == "return_home":
        st["status"] = "returning"

    # --- Gerçek robota geçişte burası açılır ---
    # from modules.home_assistant import call_vacuum_service
    # call_vacuum_service(robot_id, cmd.command)
    # -------------------------------------------

    return {"robot_id": robot_id, "command": cmd.command, "sim": st}


@router.get("/{robot_id}/status")
def robot_status(robot_id: int):
    """Robotun anlık simüle durumunu döndürür."""
    return _ensure_state(robot_id)


# --------------------------------------------------------------------------
# Simülatör — robotun davranışını zamanla ilerletir
# --------------------------------------------------------------------------

def _sim_loop(interval: float = 2.0):
    """Temizlerken ilerleme artar, batarya düşer; dönerken şarja geçer."""
    while _sim_running:
        for robot_id, st in _robot_state.items():
            if st["status"] == "cleaning":
                st["progress"] = min(100, st["progress"] + 5)
                st["battery"] = max(0, st["battery"] - 1)
                if st["progress"] >= 100 or st["battery"] <= 15:
                    st["status"] = "returning"      # iş bitti ya da batarya az
            elif st["status"] == "returning":
                st["status"] = "charging"
                st["progress"] = 0
                change_device_state(robot_id, "off", source="rule")
            elif st["status"] == "charging":
                st["battery"] = min(100, st["battery"] + 3)
                if st["battery"] >= 100:
                    st["status"] = "idle"
        time.sleep(interval)


def start_robot_sim():
    """Robot simülatörünü arka planda başlatır (main.py çağırır)."""
    global _sim_running
    if _sim_running:
        return
    _sim_running = True
    threading.Thread(target=_sim_loop, daemon=True).start()
