"""
Modül: Ebeveyn kontrolü (Sprint 3-4).

Çocukların ekran süresi ve uygulama kullanımını gösterir, günlük sınır
koydurur. ŞEFFAF kontrol: çocuğun bilgisi dahilinde, gizli izleme yoktur.

Gerçek veri kaynağı: Google Family Link ve Apple Ekran Süresi. Bu platformlar
resmi, çocuğun da gördüğü ebeveyn kontrol sistemleridir. Demo'da bu veri
örnek (seed) olarak gelir; gerçek üründe ilgili API'ler üstüne oturulur.

Mesajlaşma içeriği, gezilen siteler gibi gizli izleme BU MODÜLÜN KAPSAMINDA
DEĞİLDİR ve eklenmez — bu bir casus yazılım değil, sağlıklı ekran-süresi aracıdır.
"""

from datetime import date

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from core.database import get_db

router = APIRouter(prefix="/parental", tags=["parental"])


class LimitChange(BaseModel):
    daily_limit_min: int


@router.get("/children")
def list_children():
    """
    Her çocuğu bugünkü toplam ekran süresi, sınırı ve uygulama dökümüyle döndürür.
    """
    today = date.today().isoformat()
    with get_db() as conn:
        kids = conn.execute("SELECT * FROM children ORDER BY id").fetchall()
        result = []
        for k in kids:
            apps = conn.execute(
                "SELECT app_name, category, minutes FROM app_usage "
                "WHERE child_id = ? AND used_on = ? ORDER BY minutes DESC",
                (k["id"], today),
            ).fetchall()
            used = sum(a["minutes"] for a in apps)
            result.append({
                "id": k["id"],
                "name": k["name"],
                "device_name": k["device_name"],
                "daily_limit_min": k["daily_limit_min"],
                "used_min": used,
                "over_limit": used > k["daily_limit_min"],
                "apps": [dict(a) for a in apps],
            })
        return result


@router.post("/children/{child_id}/limit")
def set_limit(child_id: int, change: LimitChange):
    """Bir çocuğun günlük ekran süresi sınırını değiştirir."""
    if change.daily_limit_min < 0:
        raise HTTPException(400, "Sınır negatif olamaz")
    with get_db() as conn:
        exists = conn.execute(
            "SELECT 1 FROM children WHERE id = ?", (child_id,)
        ).fetchone()
        if not exists:
            raise HTTPException(404, "Çocuk bulunamadı")
        conn.execute(
            "UPDATE children SET daily_limit_min = ? WHERE id = ?",
            (change.daily_limit_min, child_id),
        )
    return {"ok": True, "daily_limit_min": change.daily_limit_min}


@router.get("/summary")
def summary():
    """Tüm çocukların kısa özeti (panoda rozet için)."""
    data = list_children()
    return {
        "child_count": len(data),
        "over_limit_count": sum(1 for c in data if c["over_limit"]),
    }
