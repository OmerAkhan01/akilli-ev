"""
Modül: Sensör izleme (Sprint 2) — GERÇEK VERİ.

Dış ortam verisini (sıcaklık, nem, hava kalitesi) Open-Meteo'dan çeker.
Ücretsiz, API anahtarı gerektirmez. Şehir koordinatına göre gerçek değer verir.

Her çekişte veritabanına kaydedilir ve kural motoru (modules.rules) tetiklenir.

NOT — ev içi sensörler: Odanın kendi sıcaklığı/CO2'si gibi İÇ ORTAM verisi için
gerçek bir donanım sensörü gerekir. Donanım geldiğinde fetch_* fonksiyonları
Home Assistant'tan okuyacak şekilde değiştirilir; kayıt ve kural mantığı aynı kalır.
"""

import threading
import time
from datetime import datetime

from typing import Optional, List

import requests
from fastapi import APIRouter
from pydantic import BaseModel

from core.database import get_db

router = APIRouter(prefix="/sensors", tags=["sensors"])

# --------------------------------------------------------------------------
# KONUM — evin bulunduğu şehir. Buradan değiştir.
# (İstanbul varsayılan; kendi şehrinin koordinatını yazabilirsin)
# --------------------------------------------------------------------------
HOME_LAT = 41.0082
HOME_LON = 28.9784

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
AIR_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"

# Veriyi kaç saniyede bir tazeleyelim (hava yavaş değişir; 5 dk yeterli)
FETCH_INTERVAL = 300


class Reading(BaseModel):
    sensor_type: str
    value: float
    unit: Optional[str] = None


# --------------------------------------------------------------------------
# API uçları
# --------------------------------------------------------------------------

@router.get("/latest")
def latest_readings():
    """Her sensör tipinin en son değerini döndürür."""
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT sensor_type, value, unit, recorded_at
            FROM sensor_readings
            WHERE id IN (SELECT MAX(id) FROM sensor_readings GROUP BY sensor_type)
            """
        ).fetchall()
        return [dict(r) for r in rows]


@router.get("/{sensor_type}/history")
def sensor_history(sensor_type: str, limit: int = 50):
    """Bir sensörün geçmiş ölçümlerini döndürür (grafik için)."""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT value, unit, recorded_at FROM sensor_readings "
            "WHERE sensor_type = ? ORDER BY id DESC LIMIT ?",
            (sensor_type, limit),
        ).fetchall()
        return [dict(r) for r in rows]


@router.post("/refresh")
def refresh_now():
    """Veriyi hemen yeniden çeker (elle tetikleme / test için)."""
    data = fetch_and_store()
    return {"ok": True, "readings": data}


# --------------------------------------------------------------------------
# Veri çekme ve kaydetme
# --------------------------------------------------------------------------

def record_reading(sensor_type: str, value: float, unit: str = "") -> None:
    """Bir ölçümü kaydeder ve kural motorunu tetikler."""
    value = round(value, 1)
    with get_db() as conn:
        conn.execute(
            "INSERT INTO sensor_readings (sensor_type, value, unit, recorded_at) "
            "VALUES (?, ?, ?, ?)",
            (sensor_type, value, unit, datetime.now().isoformat()),
        )
    from modules.rules import evaluate_rules
    evaluate_rules(sensor_type, value)


def fetch_and_store() -> List[dict]:
    """
    Open-Meteo'dan gerçek sıcaklık, nem ve hava kalitesini çeker,
    veritabanına kaydeder. Dönüş: kaydedilen ölçümler.
    """
    stored = []
    from core.settings import home
    HOME_LAT, HOME_LON = home()   # Ayarlar'daki şehir
    try:
        # Sıcaklık + nem
        r = requests.get(
            FORECAST_URL,
            params={
                "latitude": HOME_LAT,
                "longitude": HOME_LON,
                "current": "temperature_2m,relative_humidity_2m",
            },
            timeout=10,
        )
        cur = r.json().get("current", {})
        if "temperature_2m" in cur:
            record_reading("temperature", cur["temperature_2m"], "°C")
            stored.append({"temperature": cur["temperature_2m"]})
        if "relative_humidity_2m" in cur:
            record_reading("humidity", cur["relative_humidity_2m"], "%")
            stored.append({"humidity": cur["relative_humidity_2m"]})

        # Hava kalitesi (Avrupa AQI indeksi)
        ra = requests.get(
            AIR_URL,
            params={
                "latitude": HOME_LAT,
                "longitude": HOME_LON,
                "current": "european_aqi,pm2_5",
            },
            timeout=10,
        )
        aq = ra.json().get("current", {})
        if "european_aqi" in aq and aq["european_aqi"] is not None:
            record_reading("air_quality", aq["european_aqi"], "AQI")
            stored.append({"air_quality": aq["european_aqi"]})
    except Exception as e:
        print(f"[sensors] veri çekilemedi: {e}")
    return stored


# --------------------------------------------------------------------------
# Arka plan tazeleyici
# --------------------------------------------------------------------------

_poller_running = False


def _poller_loop():
    while _poller_running:
        fetch_and_store()
        time.sleep(FETCH_INTERVAL)


def start_fetcher():
    """Gerçek veriyi periyodik çeken arka plan görevini başlatır."""
    global _poller_running
    if _poller_running:
        return
    _poller_running = True
    # Açılışta hemen bir kez çek, sonra periyodik devam et
    threading.Thread(target=_poller_loop, daemon=True).start()
