"""
Modül: Afet ve acil durum.

ÖNEMLİ: Bu uygulama sertifikalı duman/gaz/su dedektörlerinin YERİNİ TUTMAZ. Dedektör
sinyalini (Home Assistant üzerinden) işler, aileyi bilgilendirir ve cihazlara komut verir.

Tasarım desenleri:
- Observer : alarm "alert.created" olayı yayınlar; cihaz otomasyonu ve bildirim abone olur.
- Chain of Responsibility : yükselme zinciri — sıradaki kişi alarmı onaylamazsa bir sonrakine geçer.
- Strategy : tipe göre alarm davranışı (ALERT_PROFILES) ve bildirim kanalları.

Tatbikat (is_test=1): bildirim gider ama cihazlara dokunulmaz, yükselme kısa sürer.
"""
import math
import threading
import time
from datetime import datetime, timedelta
from typing import List, Optional

import requests
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from core import config, events, notifications, settings
from core.database import get_db
from core.devices import change_device_state

router = APIRouter(prefix="/emergency", tags=["emergency"])

# Alarm tipine göre: başlık, ne yapılır (cihaz otomasyonu), güvenlik önerisi
ALERT_PROFILES = {
    "fire": {
        "title": "YANGIN ALARMI", "level": "critical",
        "actions": {"light": "on", "climate": "off", "fan": "off", "plug": "off", "robot": "off"},
        "advice": "Evi hemen terk edin, asansör kullanmayın, kapıları kapatın. Dışarıdan 112'yi arayın.",
    },
    "gas": {
        "title": "GAZ KAÇAĞI ŞÜPHESİ", "level": "critical",
        "actions": {},  # kıvılcım riski: elektrik anahtarlarına DOKUNULMAZ
        "advice": "Elektrik düğmelerine, çakmak ve telefona evin içinde dokunmayın. Pencereleri açın, "
                  "evden çıkın, dışarıdan 187 (doğalgaz acil) ve 112'yi arayın.",
    },
    "water": {
        "title": "SU BASKINI / SIZINTI", "level": "warning",
        "actions": {"plug": "off"},
        "advice": "Ana su vanasını kapatın, ıslak yerlerdeki elektrikli aletlere dokunmayın.",
    },
    "earthquake": {
        "title": "DEPREM UYARISI", "level": "critical",
        "actions": {"light": "on", "robot": "off"},
        "advice": "Çök-Kapan-Tutun. Sallantı bitince doğalgazı kapatın, açık alana çıkın, toplanma noktasına gidin.",
    },
    "sos": {
        "title": "ACİL YARDIM ÇAĞRISI", "level": "critical",
        "actions": {},
        "advice": "Aile üyesi yardım istedi. Önce arayıp ulaşmayı deneyin; ulaşamazsanız 112'yi arayın.",
    },
}

EMERGENCY_NUMBERS = [
    {"name": "Acil Çağrı", "number": "112", "note": "Ambulans, itfaiye, polis, jandarma"},
    {"name": "İtfaiye", "number": "110", "note": "Yangın"},
    {"name": "Polis", "number": "155", "note": ""},
    {"name": "Jandarma", "number": "156", "note": ""},
    {"name": "Orman Yangını", "number": "177", "note": ""},
    {"name": "Zehir Danışma", "number": "114", "note": ""},
    {"name": "Doğalgaz Acil", "number": "187", "note": "Gaz kokusu / kaçak"},
]


class TriggerReq(BaseModel):
    type: str
    test: bool = False
    message: Optional[str] = None
    source: Optional[str] = "manual"


class ContactReq(BaseModel):
    name: str
    phone: Optional[str] = None
    email: Optional[str] = None
    relation: Optional[str] = None
    priority: int = 1


# ------------------------------------------------------------------ alarm oluşturma

def create_alert(alert_type: str, test: bool = False, message: str = None, source: str = "manual") -> dict:
    if alert_type not in ALERT_PROFILES:
        raise HTTPException(400, "Bilinmeyen alarm tipi: " + alert_type)
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO alerts (type, message, status, is_test, source, created_at) VALUES (?,?,?,?,?,?)",
            (alert_type, message, "active", 1 if test else 0, source, datetime.now().isoformat()),
        )
        alert_id = cur.lastrowid
    alert = {"id": alert_id, "type": alert_type, "is_test": test, "message": message, "source": source}
    events.publish("alert.created", alert)   # Observer: aboneler tepki verir
    return alert


# ------------------------------------------------------------------ aboneler (Observer)

def _on_alert_devices(event_type, alert):
    """Cihaz otomasyonu: alarm tipine göre cihazlara komut. Tatbikatta çalışmaz."""
    if alert.get("is_test"):
        return
    actions = ALERT_PROFILES[alert["type"]]["actions"]
    if not actions:
        return
    with get_db() as conn:
        rows = conn.execute("SELECT id, type FROM devices").fetchall()
    for r in rows:
        want = actions.get(r["type"])
        if want:
            try:
                change_device_state(r["id"], want, source="emergency")
            except Exception as e:
                print("[emergency] cihaz komutu hatası", e)


def _on_alert_notify(event_type, alert):
    prof = ALERT_PROFILES[alert["type"]]
    prefix = "[TATBİKAT] " if alert.get("is_test") else ""
    body = (alert.get("message") + "\n" if alert.get("message") else "") + prof["advice"]
    notifications.notify(prefix + prof["title"], body, prof["level"], alert_id=alert["id"])
    with get_db() as conn:
        conn.execute(
            "INSERT INTO family_messages (author, body, kind, created_at) VALUES (?,?,?,?)",
            ("Sistem", prefix + prof["title"], "system", datetime.now().isoformat()),
        )


def _on_alert_escalate(event_type, alert):
    threading.Thread(target=_run_chain, args=(alert,), daemon=True).start()


events.subscribe("alert.created", _on_alert_devices)
events.subscribe("alert.created", _on_alert_notify)
events.subscribe("alert.created", _on_alert_escalate)


# ------------------------------------------------------------------ yükselme zinciri (Chain of Responsibility)

def _alert_status(alert_id: int) -> str:
    with get_db() as conn:
        r = conn.execute("SELECT status FROM alerts WHERE id=?", (alert_id,)).fetchone()
        return r["status"] if r else "resolved"


class ContactHandler:
    """Zincirin bir halkası: bir kişiyi bilgilendirir, süre dolunca (onaylanmadıysa) sonrakine geçer."""

    def __init__(self, contact: dict, wait: int, nxt: "ContactHandler" = None):
        self.contact, self.wait, self.next = contact, wait, nxt

    def handle(self, alert: dict):
        if _alert_status(alert["id"]) != "active":
            return  # onaylandı/çözüldü -> zincir durur
        prof = ALERT_PROFILES[alert["type"]]
        c = self.contact
        notifications.notify(
            "{}Yükselme: {} bilgilendirildi".format("[TATBİKAT] " if alert.get("is_test") else "", c["name"]),
            "{}. {}".format(prof["title"], "Tel: " + c["phone"] if c.get("phone") else ""),
            "warning", alert_id=alert["id"], email=c.get("email"),
        )
        waited = 0
        while waited < self.wait:
            time.sleep(1); waited += 1
            if _alert_status(alert["id"]) != "active":
                return
        if self.next:
            self.next.handle(alert)
        else:
            notifications.notify("Alarm hâlâ yanıtsız", prof["title"] + " — kimse onaylamadı. 112'yi arayın.",
                                 "critical", alert_id=alert["id"])


def _run_chain(alert: dict):
    with get_db() as conn:
        contacts = [dict(r) for r in conn.execute(
            "SELECT * FROM emergency_contacts ORDER BY priority, id").fetchall()]
    if not contacts:
        return
    wait = 8 if alert.get("is_test") else int(settings.get("escalation_wait"))
    head = None
    for c in reversed(contacts):
        head = ContactHandler(c, wait, head)
    head.handle(alert)


# ------------------------------------------------------------------ endpoint'ler

@router.post("/trigger")
def trigger(req: TriggerReq):
    """Alarm başlatır. test=true -> tatbikat (cihazlara dokunmaz)."""
    return create_alert(req.type, req.test, req.message, req.source or "manual")


@router.get("/alerts")
def list_alerts(active: int = 0, limit: int = 30):
    with get_db() as conn:
        q = "SELECT * FROM alerts " + ("WHERE status='active' " if active else "") + "ORDER BY id DESC LIMIT ?"
        rows = conn.execute(q, (limit,)).fetchall()
    out = []
    for r in rows:
        d = dict(r); prof = ALERT_PROFILES.get(d["type"], {})
        d["title"] = prof.get("title", d["type"]); d["advice"] = prof.get("advice", "")
        d["level"] = prof.get("level", "warning")
        out.append(d)
    return out


@router.post("/alerts/{alert_id}/ack")
def ack(alert_id: int):
    with get_db() as conn:
        conn.execute("UPDATE alerts SET status='acknowledged' WHERE id=? AND status='active'", (alert_id,))
    notifications.notify("Alarm onaylandı", "Biri alarmı gördü ve ilgileniyor.", "info", alert_id=alert_id)
    return {"ok": True}


@router.post("/alerts/{alert_id}/resolve")
def resolve(alert_id: int):
    with get_db() as conn:
        conn.execute("UPDATE alerts SET status='resolved', resolved_at=? WHERE id=?",
                     (datetime.now().isoformat(), alert_id))
    notifications.notify("Alarm kapatıldı", "Durum çözüldü olarak işaretlendi.", "info", alert_id=alert_id)
    return {"ok": True}


@router.get("/numbers")
def numbers():
    return EMERGENCY_NUMBERS


@router.get("/contacts")
def list_contacts():
    with get_db() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM emergency_contacts ORDER BY priority, id").fetchall()]


@router.post("/contacts")
def add_contact(c: ContactReq):
    if not c.name.strip():
        raise HTTPException(400, "İsim gerekli")
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO emergency_contacts (name, phone, email, relation, priority) VALUES (?,?,?,?,?)",
            (c.name.strip(), c.phone, c.email, c.relation, c.priority))
        return dict(conn.execute("SELECT * FROM emergency_contacts WHERE id=?", (cur.lastrowid,)).fetchone())


@router.delete("/contacts/{cid}")
def delete_contact(cid: int):
    with get_db() as conn:
        conn.execute("DELETE FROM emergency_contacts WHERE id=?", (cid,))
    return {"ok": True}


@router.get("/channels")
def channels():
    """Hangi bildirim kanalları açık (e-posta için .env'de SMTP ayarı gerekir)."""
    return notifications.channel_status()


# ------------------------------------------------------------------ deprem (gerçek veri)

def _km(lat1, lon1, lat2, lon2):
    p = math.pi / 180
    a = 0.5 - math.cos((lat2 - lat1) * p) / 2 + math.cos(lat1 * p) * math.cos(lat2 * p) * (1 - math.cos((lon2 - lon1) * p)) / 2
    return 12742 * math.asin(math.sqrt(a))


def parse_afad(data, lat, lon, radius_km) -> list:
    out = []
    for q in data if isinstance(data, list) else []:
        try:
            qlat, qlon = float(q.get("latitude")), float(q.get("longitude"))
            mag = float(q.get("magnitude"))
        except (TypeError, ValueError):
            continue
        d = _km(lat, lon, qlat, qlon)
        if d <= radius_km:
            out.append({"id": "afad-" + str(q.get("eventID") or q.get("date")), "time": q.get("date"),
                        "magnitude": mag, "place": q.get("location") or "", "distance_km": round(d),
                        "depth_km": q.get("depth"), "source": "AFAD"})
    return out


def parse_usgs(data, lat, lon, radius_km) -> list:
    out = []
    for f in (data or {}).get("features", []):
        try:
            p, (qlon, qlat, depth) = f["properties"], f["geometry"]["coordinates"][:3]
            t = datetime.utcfromtimestamp(p["time"] / 1000) + timedelta(hours=3)
            mag = float(p["mag"])
        except (KeyError, TypeError, ValueError):
            continue
        d = _km(lat, lon, qlat, qlon)
        if d <= radius_km:
            out.append({"id": "usgs-" + str(f.get("id")), "time": t.strftime("%Y-%m-%d %H:%M:%S"),
                        "magnitude": mag, "place": p.get("place") or "", "distance_km": round(d),
                        "depth_km": depth, "source": "USGS"})
    return out


def fetch_quakes(radius_km=400, minmag=2.5) -> dict:
    from core.settings import home
    HOME_LAT, HOME_LON = home()
    end = datetime.utcnow() + timedelta(hours=3)
    start = end - timedelta(days=3)
    try:  # 1) AFAD (Türkiye resmi kaynağı)
        r = requests.get("https://deprem.afad.gov.tr/apiv2/event/filter", timeout=10, params={
            "start": start.strftime("%Y-%m-%d %H:%M:%S"), "end": end.strftime("%Y-%m-%d %H:%M:%S"),
            "minmag": minmag, "orderby": "timedesc", "limit": 500})
        rows = parse_afad(r.json(), HOME_LAT, HOME_LON, radius_km)
        if rows:
            return {"source": "AFAD", "quakes": rows[:25]}
    except Exception as e:
        print("[deprem] AFAD alınamadı:", e)
    try:  # 2) yedek: USGS
        r = requests.get("https://earthquake.usgs.gov/fdsnws/event/1/query", timeout=10, params={
            "format": "geojson", "latitude": HOME_LAT, "longitude": HOME_LON, "maxradiuskm": radius_km,
            "minmagnitude": minmag, "orderby": "time", "limit": 25,
            "starttime": (datetime.utcnow() - timedelta(days=3)).strftime("%Y-%m-%d")})
        return {"source": "USGS", "quakes": parse_usgs(r.json(), HOME_LAT, HOME_LON, radius_km)[:25]}
    except Exception as e:
        return {"source": None, "quakes": [], "error": "Deprem verisi alınamadı: " + str(e)}


@router.get("/earthquakes")
def earthquakes():
    return fetch_quakes()


def _quake_watch_loop():
    time.sleep(20)
    first = True
    while True:
        try:
            min_alert = float(settings.get("quake_min_mag"))
            for q in fetch_quakes(radius_km=300, minmag=min_alert).get("quakes", []):
                with get_db() as conn:
                    seen = conn.execute("SELECT 1 FROM quake_seen WHERE id=?", (q["id"],)).fetchone()
                    if not seen:
                        conn.execute("INSERT INTO quake_seen (id) VALUES (?)", (q["id"],))
                if not seen and not first:   # ilk turda sadece eski depremleri "görüldü" say (sahte alarm olmasın)
                    create_alert("earthquake", False,
                                 "M{} · {} · {} km uzakta ({})".format(q["magnitude"], q["place"], q["distance_km"], q["source"]),
                                 source="quake_feed")
        except Exception as e:
            print("[deprem] izleme hatası", e)
        first = False
        time.sleep(300)


def start_quake_watch():
    threading.Thread(target=_quake_watch_loop, daemon=True).start()
