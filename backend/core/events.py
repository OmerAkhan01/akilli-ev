"""
Olay sistemi — OBSERVER (Yayın/Abone) tasarım deseni.

Bir modül olay YAYINLAR (publish), ilgilenen modüller ABONE olur (subscribe).
Yayınlayan, kimin dinlediğini bilmez -> modüller birbirine bağımlı olmaz.
Örn: "alert.created" olayını acil durum modülü yayınlar; cihaz otomasyonu,
bildirim servisi ve yükselme zinciri bağımsız olarak dinler.

Olaylar 'events' tablosuna da yazılır (denetim kaydı).
"""
import json
from collections import defaultdict
from datetime import datetime

from core.database import get_db

_subscribers = defaultdict(list)


def subscribe(event_type: str, handler):
    """handler(event_type, payload). '*' = tüm olaylar."""
    _subscribers[event_type].append(handler)


def publish(event_type: str, payload: dict = None):
    payload = payload or {}
    with get_db() as conn:
        conn.execute(
            "INSERT INTO events (type, payload, created_at) VALUES (?, ?, ?)",
            (event_type, json.dumps(payload, ensure_ascii=False), datetime.now().isoformat()),
        )
    for h in list(_subscribers.get(event_type, [])) + list(_subscribers.get("*", [])):
        try:
            h(event_type, payload)
        except Exception as e:  # bir abone hata verse de diğerleri çalışsın
            print("[events] abone hatası", event_type, e)
