"""
Geliştirme aracı: ses dosyası yükleme (yalnızca bu bilgisayardan, yalnızca bilinen ses adları).
Ses efektlerini frontend/sounds/<ad>.mp3 olarak kaydeder. Ürüne çıkmadan önce kaldırılır.
"""
import re
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request

router = APIRouter(prefix="/dev", tags=["dev"])
SOUND_DIR = Path(__file__).resolve().parent.parent.parent / "frontend" / "sounds"
ALLOWED = {"tap", "tab", "on", "off", "light", "plug", "climate", "fanOn", "fanOff", "robotStart",
           "robotPause", "robotHome", "robotStop", "success", "error", "delete", "notify"}


@router.post("/sounds/{name}")
async def upload_sound(name: str, request: Request):
    if request.client.host not in ("127.0.0.1", "::1", "localhost"):
        raise HTTPException(403, "Yalnızca yerel bilgisayardan")
    if name not in ALLOWED or not re.fullmatch(r"[A-Za-z0-9]+", name):
        raise HTTPException(400, "Bilinmeyen ses adı")
    data = await request.body()
    if not (1000 < len(data) < 2_000_000):
        raise HTTPException(400, "Dosya boyutu geçersiz")
    SOUND_DIR.mkdir(parents=True, exist_ok=True)
    (SOUND_DIR / f"{name}.mp3").write_bytes(data)
    return {"ok": True, "name": name, "bytes": len(data)}
