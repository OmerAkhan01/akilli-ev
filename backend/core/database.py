"""
Veritabanı katmanı — TÜM veritabanı erişimi buradan geçer.

Şu an: yerel SQLite (kurulum gerektirmez, anında çalışır).
Sonra: Supabase/PostgreSQL'e geçmek için yalnızca bu dosyayı değiştir;
modüllerin geri kalanı get_db() ve init_db() kullanmaya devam eder.
"""

import sqlite3
from contextlib import contextmanager
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "akilliev.db"


@contextmanager
def get_db():
    """Bir veritabanı bağlantısı açar, iş bitince otomatik kapatır/kaydeder."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    """
    Tüm tabloları oluşturur. Her modül kendi tablosunu buraya ekler.
    Uygulama açılışında bir kez çağrılır (main.py içinde).
    """
    with get_db() as conn:
        conn.executescript(
            """
            -- Çekirdek: cihazlar
            CREATE TABLE IF NOT EXISTS devices (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                name         TEXT NOT NULL,
                type         TEXT NOT NULL,         -- light, plug, climate, fan, robot
                state        TEXT NOT NULL DEFAULT 'off',
                room         TEXT,
                ha_entity_id TEXT                   -- Home Assistant kimliği (ileride)
            );

            -- Çekirdek: cihaz durum geçmişi
            CREATE TABLE IF NOT EXISTS device_logs (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                device_id  INTEGER NOT NULL,
                new_state  TEXT NOT NULL,
                source     TEXT NOT NULL,            -- manual / rule
                changed_at TEXT NOT NULL,
                FOREIGN KEY (device_id) REFERENCES devices(id)
            );

            -- Modül: sensör ölçümleri
            CREATE TABLE IF NOT EXISTS sensor_readings (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                sensor_type TEXT NOT NULL,           -- temperature, humidity, air_quality
                value       REAL NOT NULL,
                unit        TEXT,
                recorded_at TEXT NOT NULL
            );

            -- Modül: otomasyon kuralları
            CREATE TABLE IF NOT EXISTS rules (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                sensor_type      TEXT NOT NULL,
                operator         TEXT NOT NULL,       -- >, <, =
                threshold        REAL NOT NULL,
                target_device_id INTEGER NOT NULL,
                action           TEXT NOT NULL,       -- on / off
                enabled          INTEGER NOT NULL DEFAULT 1
            );

            -- Modül: hatırlatmalar
            CREATE TABLE IF NOT EXISTS reminders (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                title       TEXT NOT NULL,            -- "Balıklara yem ver"
                schedule    TEXT NOT NULL,            -- "daily 09:00" gibi
                last_done   TEXT,
                enabled     INTEGER NOT NULL DEFAULT 1
            );

            -- Ayarlar / entegrasyon yapılandırması (anahtar-değer)
            CREATE TABLE IF NOT EXISTS app_config (
                key   TEXT PRIMARY KEY,
                value TEXT
            );

            -- Modül: ebeveyn kontrolü — çocuklar
            CREATE TABLE IF NOT EXISTS children (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                name            TEXT NOT NULL,
                device_name     TEXT,                 -- "Ahmet'in telefonu"
                daily_limit_min INTEGER NOT NULL DEFAULT 180
            );

            -- Modül: ebeveyn kontrolü — uygulama kullanımı
            -- (gerçek kaynak: Family Link / Ekran Süresi; demo'da örnek veri)
            CREATE TABLE IF NOT EXISTS app_usage (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                child_id   INTEGER NOT NULL,
                app_name   TEXT NOT NULL,
                category   TEXT,                       -- oyun, sosyal, eğitim, video
                minutes    INTEGER NOT NULL,
                used_on    TEXT NOT NULL,              -- YYYY-MM-DD
                FOREIGN KEY (child_id) REFERENCES children(id)
            );

            -- Modül: bütçe — harcamalar (elle veya fiş okumadan)
            CREATE TABLE IF NOT EXISTS expenses (
                id       INTEGER PRIMARY KEY AUTOINCREMENT,
                title    TEXT NOT NULL,
                amount   REAL NOT NULL,
                category TEXT NOT NULL DEFAULT 'diğer',
                spent_on TEXT NOT NULL,                -- YYYY-MM-DD
                source   TEXT NOT NULL DEFAULT 'manual' -- manual / receipt
            );

            -- Olay günlüğü (Observer olayları)
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                type TEXT NOT NULL, payload TEXT, created_at TEXT NOT NULL
            );

            -- Bildirimler (arayüzdeki zil)
            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL, body TEXT, level TEXT NOT NULL DEFAULT 'info',  -- info/warning/critical
                alert_id INTEGER, created_at TEXT NOT NULL, is_read INTEGER NOT NULL DEFAULT 0
            );

            -- Acil durum: alarmlar
            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                type TEXT NOT NULL,                  -- fire / water / gas / earthquake / sos
                message TEXT,
                status TEXT NOT NULL DEFAULT 'active', -- active / acknowledged / resolved
                is_test INTEGER NOT NULL DEFAULT 0,  -- 1 = tatbikat (cihazlara dokunmaz)
                source TEXT NOT NULL DEFAULT 'manual',
                created_at TEXT NOT NULL, resolved_at TEXT
            );

            -- Acil durum: kişiler (yükselme zinciri sırası = priority)
            CREATE TABLE IF NOT EXISTS emergency_contacts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL, phone TEXT, email TEXT, relation TEXT,
                priority INTEGER NOT NULL DEFAULT 1
            );

            -- Görülmüş depremler (aynı depremi tekrar alarm yapmamak için)
            CREATE TABLE IF NOT EXISTS quake_seen (id TEXT PRIMARY KEY);

            -- Aile merkezi
            CREATE TABLE IF NOT EXISTS family_members (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'parent',  -- parent / child
                status TEXT NOT NULL DEFAULT 'unknown',                   -- unknown / safe / help
                status_at TEXT
            );
            CREATE TABLE IF NOT EXISTS family_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                member_id INTEGER, author TEXT NOT NULL, body TEXT NOT NULL,
                kind TEXT NOT NULL DEFAULT 'chat', created_at TEXT NOT NULL  -- chat / system
            );
            CREATE TABLE IF NOT EXISTS family_items (   -- görev ve alışveriş listesi
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                kind TEXT NOT NULL,                      -- task / shopping
                title TEXT NOT NULL, assignee TEXT, done INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS family_events (  -- ortak takvim
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL, starts_on TEXT NOT NULL, starts_at TEXT, note TEXT
            );
            """
        )
        _seed_devices(conn)
        _seed_reminders(conn)
        _seed_children(conn)


def _seed_devices(conn):
    """İlk çalıştırmada örnek cihazları ekler (tablo boşsa)."""
    count = conn.execute("SELECT COUNT(*) AS n FROM devices").fetchone()["n"]
    if count == 0:
        seed = [
            ("Salon Lambası", "light", "on", "Salon"),
            ("Mutfak Prizi", "plug", "off", "Mutfak"),
            ("Yatak Odası Klima", "climate", "off", "Yatak Odası"),
            ("Salon Fanı", "fan", "off", "Salon"),
            ("Robot Süpürge", "robot", "off", "Salon"),
        ]
        conn.executemany(
            "INSERT INTO devices (name, type, state, room) VALUES (?, ?, ?, ?)",
            seed,
        )


def _seed_reminders(conn):
    """İlk çalıştırmada örnek hatırlatmaları ekler (tablo boşsa)."""
    count = conn.execute("SELECT COUNT(*) AS n FROM reminders").fetchone()["n"]
    if count == 0:
        seed = [
            ("Balıklara yem ver", "daily 09:00"),
            ("Çiçekleri sula", "daily 08:00"),
            ("Çöpü çıkar", "daily 20:00"),
        ]
        conn.executemany(
            "INSERT INTO reminders (title, schedule) VALUES (?, ?)", seed
        )


def _seed_children(conn):
    """
    İlk çalıştırmada örnek çocuk + kullanım verisi ekler (tablo boşsa).
    NOT: Bu örnek (demo) veridir. Gerçek üründe bu veri Google Family Link
    veya Apple Ekran Süresi'nden, çocuğun bilgisi dahilinde çekilir.
    """
    from datetime import date
    count = conn.execute("SELECT COUNT(*) AS n FROM children").fetchone()["n"]
    if count > 0:
        return

    today = date.today().isoformat()
    children = [
        ("Ahmet", "Ahmet'in telefonu", 180),
        ("Elif", "Elif'in tableti", 150),
    ]
    conn.executemany(
        "INSERT INTO children (name, device_name, daily_limit_min) VALUES (?, ?, ?)",
        children,
    )
    # Örnek günlük kullanım (dakika)
    usage = [
        (1, "YouTube", "video", 65, today),
        (1, "Minecraft", "oyun", 48, today),
        (1, "WhatsApp", "sosyal", 22, today),
        (1, "Khan Academy", "eğitim", 18, today),
        (2, "TikTok", "sosyal", 54, today),
        (2, "Roblox", "oyun", 40, today),
        (2, "YouTube Kids", "video", 25, today),
        (2, "Duolingo", "eğitim", 15, today),
    ]
    conn.executemany(
        "INSERT INTO app_usage (child_id, app_name, category, minutes, used_on) "
        "VALUES (?, ?, ?, ?, ?)",
        usage,
    )
