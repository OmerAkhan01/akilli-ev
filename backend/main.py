"""
Akıllı Ev Sistemi — Backend giriş noktası.

Modüler yapı: her modül kendi dosyasında bir 'router' tanımlar,
burada hepsi tek uygulamaya bağlanır. Yeni modül eklemek =
modules/ altına dosya + aşağıya iki satır.

Çalıştırma:
    pip install -r requirements.txt
    python main.py
Test:  http://localhost:8000/docs
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from core.database import init_db
from core.devices import router as devices_router
from modules.sensors import router as sensors_router
from modules.rules import router as rules_router
from modules.reminders import router as reminders_router
from modules.robot import router as robot_router
from modules.parental import router as parental_router
from modules.integrations import router as integrations_router
from modules.budget import router as budget_router
from modules.devtools import router as devtools_router
from modules.emergency import router as emergency_router
from modules.family import router as family_router
from modules.notifications_api import router as notifications_router
from modules.settings import router as settings_router

app = FastAPI(title="Akıllı Ev Sistemi API")

# Frontend (farklı port) erişebilsin diye
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup():
    init_db()
    # Sprint 2: gerçek dış ortam verisini (Open-Meteo) periyodik çekmeye başla
    from modules.sensors import start_fetcher
    start_fetcher()
    # Sprint 3: robot davranış simülatörünü başlat
    from modules.robot import start_robot_sim
    start_robot_sim()
    # Acil durum: gerçek deprem verisini (AFAD / yedek USGS) izle
    from modules.emergency import start_quake_watch
    start_quake_watch()


@app.get("/")
def root():
    return {
        "mesaj": "Akıllı Ev API çalışıyor",
        "moduller": ["devices", "sensors", "rules", "reminders", "robots", "parental", "integrations", "budget", "emergency", "family", "notifications", "settings"],
        "test": "/docs",
    }


# --- Modülleri bağla (yeni modül buraya eklenir) ---
app.include_router(devices_router)     # Çekirdek
app.include_router(sensors_router)     # Sprint 2
app.include_router(rules_router)       # Sprint 2
app.include_router(reminders_router)   # Sprint 2
app.include_router(robot_router)       # Sprint 3
app.include_router(parental_router)    # Sprint 3-4 (ebeveyn)
app.include_router(integrations_router)  # Sprint 4 (cihaz bağlama)
app.include_router(budget_router)      # Sprint 4 (bütçe + fiş OCR)
app.include_router(emergency_router)  # Sprint 4 (afet / acil durum)
app.include_router(family_router)      # Sprint 4 (aile merkezi)
app.include_router(notifications_router)  # bildirim kutusu
app.include_router(settings_router)    # ayarlar
app.include_router(devtools_router)    # geliştirme aracı (ürüne çıkmadan kaldır)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
