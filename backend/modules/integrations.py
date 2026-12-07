"""
Modül: Bağlantılar / Entegrasyonlar (Sprint 4) — cihaz bağlama.

Home Connect (Bosch), Philips Hue, Tuya gibi markaların her biriyle tek tek
uğraşmak yerine, uygulama Home Assistant'a bağlanır — o zaten tüm bu markaları
destekler. Kullanıcı Home Assistant adresi + erişim anahtarını (token) girer,
cihazlar otomatik içe aktarılır.

Markasız cihazlar için manuel "Cihaz Ekle" de vardır (core/devices.py).
"""

import requests
from fastapi import APIRouter
from pydantic import BaseModel

from core.database import get_db

router = APIRouter(prefix="/integrations", tags=["integrations"])

# Desteklenen entegrasyonlar kataloğu (arayüzde kart olarak gösterilir).
# "direct": kendi bağlantı akışı var. "via_ha": Home Assistant üzerinden gelir.
CATALOG = [
    {"id": "home_assistant", "name": "Home Assistant", "kind": "direct",
     "desc": "Tüm markaları tek yerden bağlar (önerilen)"},
    {"id": "home_connect", "name": "Home Connect (Bosch / Siemens)", "kind": "via_ha",
     "desc": "Beyaz eşya — Home Assistant üzerinden"},
    {"id": "philips_hue", "name": "Philips Hue", "kind": "via_ha",
     "desc": "Akıllı aydınlatma — Home Assistant üzerinden"},
    {"id": "tuya", "name": "Tuya / Smart Life", "kind": "via_ha",
     "desc": "Priz, ampul, sensör — Home Assistant üzerinden"},
]

# HA entity tipini bizim cihaz tipimize eşle
_HA_TYPE_MAP = {
    "light": "light", "switch": "plug", "fan": "fan",
    "climate": "climate", "vacuum": "robot",
}


class HAConfig(BaseModel):
    base_url: str        # "http://localhost:8123"
    token: str           # Long-Lived Access Token


def _get_config(key: str):
    with get_db() as conn:
        row = conn.execute(
            "SELECT value FROM app_config WHERE key = ?", (key,)
        ).fetchone()
        return row["value"] if row else None


def _set_config(key: str, value: str):
    with get_db() as conn:
        conn.execute(
            "INSERT INTO app_config (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )


@router.get("")
def list_integrations():
    """Entegrasyon kataloğunu ve bağlı olup olmadıklarını döndürür."""
    ha_connected = bool(_get_config("ha_base_url"))
    result = []
    for item in CATALOG:
        c = dict(item)
        if item["id"] == "home_assistant":
            c["connected"] = ha_connected
        else:
            c["connected"] = ha_connected  # via_ha: HA bağlıysa erişilebilir
        result.append(c)
    return result


@router.post("/home_assistant/connect")
def connect_home_assistant(cfg: HAConfig):
    """
    Home Assistant'a bağlanır, cihazları içe aktarır.
    (Çalışması için kullanıcının bilgisayarında Home Assistant çalışıyor olmalı.)
    """
    base = cfg.base_url.rstrip("/")
    headers = {"Authorization": f"Bearer {cfg.token}"}
    try:
        r = requests.get(f"{base}/api/states", headers=headers, timeout=10)
        if r.status_code != 200:
            return {"ok": False, "error": f"Bağlantı reddedildi (HTTP {r.status_code}). Adres ve token doğru mu?"}
        states = r.json()
    except Exception as e:
        return {"ok": False, "error": f"Home Assistant'a ulaşılamadı: {e}"}

    _set_config("ha_base_url", base)
    _set_config("ha_token", cfg.token)

    imported = 0
    with get_db() as conn:
        for s in states:
            entity = s.get("entity_id", "")
            domain = entity.split(".")[0] if "." in entity else ""
            dtype = _HA_TYPE_MAP.get(domain)
            if not dtype:
                continue
            # Zaten içe aktarılmışsa atla
            exists = conn.execute(
                "SELECT 1 FROM devices WHERE ha_entity_id = ?", (entity,)
            ).fetchone()
            if exists:
                continue
            name = s.get("attributes", {}).get("friendly_name", entity)
            state = "on" if s.get("state") == "on" else "off"
            conn.execute(
                "INSERT INTO devices (name, type, state, room, ha_entity_id) "
                "VALUES (?, ?, ?, ?, ?)",
                (name, dtype, state, None, entity),
            )
            imported += 1

    return {"ok": True, "imported": imported, "total_entities": len(states)}


@router.post("/disconnect")
def disconnect():
    """Home Assistant bağlantısını kaldırır (içe aktarılan cihazlar kalır)."""
    with get_db() as conn:
        conn.execute("DELETE FROM app_config WHERE key IN ('ha_base_url', 'ha_token')")
    return {"ok": True}
