"""Modül: Ayarlar — konum (hava durumu ve deprem için), alarm eşiği, yükselme süresi."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from core import settings

router = APIRouter(prefix="/settings", tags=["settings"])


class SettingsUpdate(BaseModel):
    city: str = None
    home_lat: float = None
    home_lon: float = None
    quake_min_mag: float = None
    escalation_wait: int = None


@router.get("")
def read_settings():
    return {"values": settings.all_settings(),
            "cities": [{"name": n, "lat": a, "lon": b} for n, a, b in settings.CITIES]}


@router.post("")
def update_settings(u: SettingsUpdate):
    if u.city is not None:
        match = [c for c in settings.CITIES if c[0] == u.city]
        if match:                                  # listeden şehir: koordinatlar otomatik
            settings.put("city", match[0][0]); settings.put("home_lat", match[0][1]); settings.put("home_lon", match[0][2])
        else:
            settings.put("city", u.city)
    if u.home_lat is not None:
        if not -90 <= u.home_lat <= 90: raise HTTPException(400, "Enlem -90..90 olmalı")
        settings.put("home_lat", u.home_lat)
    if u.home_lon is not None:
        if not -180 <= u.home_lon <= 180: raise HTTPException(400, "Boylam -180..180 olmalı")
        settings.put("home_lon", u.home_lon)
    if u.quake_min_mag is not None:
        if not 2 <= u.quake_min_mag <= 9: raise HTTPException(400, "Deprem eşiği 2-9 arası olmalı")
        settings.put("quake_min_mag", u.quake_min_mag)
    if u.escalation_wait is not None:
        if not 10 <= u.escalation_wait <= 3600: raise HTTPException(400, "Süre 10-3600 sn olmalı")
        settings.put("escalation_wait", u.escalation_wait)
    if u.city is not None or u.home_lat is not None or u.home_lon is not None:
        try:   # konum değişti: hava verisini hemen yenile
            import threading
            from modules.sensors import fetch_and_store
            threading.Thread(target=fetch_and_store, daemon=True).start()
        except Exception:
            pass
    return {"ok": True, "values": settings.all_settings()}
