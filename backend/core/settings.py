"""Kullanıcı ayarları (app_config tablosunda 'setting.<anahtar>' olarak saklanır)."""
from core.database import get_db

DEFAULTS = {
    "city": "İstanbul",
    "home_lat": "41.0082",
    "home_lon": "28.9784",
    "quake_min_mag": "4.5",       # bu büyüklük ve üstü yakın deprem alarm olur
    "escalation_wait": "120",     # alarm onaylanmazsa sıradaki kişiye geçme süresi (sn)
}

CITIES = [
    ("İstanbul", 41.0082, 28.9784), ("Ankara", 39.9334, 32.8597), ("İzmir", 38.4237, 27.1428),
    ("Bursa", 40.1885, 29.0610), ("Antalya", 36.8969, 30.7133), ("Adana", 37.0000, 35.3213),
    ("Konya", 37.8746, 32.4932), ("Gaziantep", 37.0662, 37.3833), ("Kocaeli", 40.7654, 29.9408),
    ("Kayseri", 38.7312, 35.4787), ("Trabzon", 41.0027, 39.7168), ("Samsun", 41.2867, 36.3300),
    ("Eskişehir", 39.7767, 30.5206), ("Diyarbakır", 37.9144, 40.2306), ("Hatay", 36.2000, 36.1600),
    ("Van", 38.4891, 43.4089), ("Erzurum", 39.9055, 41.2658), ("Mersin", 36.8121, 34.6415),
    ("Denizli", 37.7765, 29.0864), ("Malatya", 38.3552, 38.3095),
]


def get(key: str) -> str:
    with get_db() as conn:
        r = conn.execute("SELECT value FROM app_config WHERE key=?", ("setting." + key,)).fetchone()
    return r["value"] if r and r["value"] not in (None, "") else DEFAULTS[key]


def put(key: str, value) -> None:
    with get_db() as conn:
        conn.execute("INSERT INTO app_config (key, value) VALUES (?, ?) "
                     "ON CONFLICT(key) DO UPDATE SET value = excluded.value", ("setting." + key, str(value)))


def all_settings() -> dict:
    return {k: get(k) for k in DEFAULTS}


def home():
    """(enlem, boylam) — Ayarlar'daki şehre göre."""
    try:
        return float(get("home_lat")), float(get("home_lon"))
    except ValueError:
        return float(DEFAULTS["home_lat"]), float(DEFAULTS["home_lon"])
