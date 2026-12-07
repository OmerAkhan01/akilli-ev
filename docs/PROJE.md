# Akıllı Ev — Sistem Belgesi (yapay zekâ ve ekip için tek doğru kaynak)

Bu belge koddan doğrulanmış gerçek durumu anlatır. Kodla çelişen bir şey görürsen KOD doğrudur; belgeyi düzelt.
Tarih: 2026-12-02. Teslim: 2026-12-31. Ekip: 3 kişi (A, B, C). Dil: arayüz ve yorumlar Türkçe.

## 1. Ürün
Evdeki cihazları, sensörleri, aile iletişimini, bütçeyi ve acil durumları tek telefon arayüzünde toplayan, satılabilir modüler aile merkezi.

## 2. Mimari (yukarıdan aşağı)
React arayüz (`frontend/index.html`) -> FastAPI (`backend/main.py`, `backend/modules/*`) -> çekirdek (`backend/core/*`) -> SQLite (`akilliev.db`) -> (hedef) Supabase Postgres.
Dış bağlantılar: Open-Meteo (hava, hava kalitesi), AFAD (deprem; yedek USGS), Tesseract (fiş okuma), Home Assistant REST (kısmen).

- Arayüz yalnızca HTTP ile `http://localhost:8000` adresine konuşur (`const API` içinde sabit; paketlemede ortam değişkenine çevrilecek).
- Arka plan iş parçacıkları (threading): sensör toplayıcı, robot simülasyonu, deprem izleyici, alarm yükselme zinciri.
- Başlatma: `cd backend && pip3 install -r requirements.txt && python3 main.py` (port 8000, API sözleşmesi: `/docs`).
- Mac'te Python eski olabilir: `Optional`/`List` kullan, `list[dict]` ve `X | None` kullanma.

## 3. Klasör yapısı
```
backend/main.py            uygulama, router kaydı, açılış görevleri
backend/core/config.py     .env okuyucu
backend/core/database.py   get_db() bağlantı yöneticisi, init_db() şema ve örnek veri
backend/core/devices.py    change_device_state (TEK cihaz komut yolu) + /devices
backend/core/events.py     Observer: subscribe / publish (events tablosuna da yazar)
backend/core/notifications.py  Strategy: InAppChannel, EmailChannel (SMTP), SmsChannel (taslak), notify()
backend/core/settings.py   şehir/konum/eşikler (app_config tablosu, "setting." öneki)
backend/modules/*.py       devices dışındaki tüm API modülleri
backend/modules/devtools.py  GELİŞTİRME aracı, ürüne çıkmadan SİL
frontend/index.html        tek dosya React 18 + Babel (CDN); Vite'e taşınacak
frontend/sounds/           isteğe bağlı mp3; yoksa Web Audio ile sentez
supabase/schema.sql        Postgres şeması (RLS açık, politika YOK)
scripts/generate_sounds.py ElevenLabs ses üretim betiği (ELEVENLABS_API_KEY ortam değişkeni)
```

## 4. API uç noktaları (doğrulanmış)
| Önek | Uç noktalar |
|---|---|
| /devices | GET, POST, DELETE /{id}, POST /{id}/state, GET /{id}/logs |
| /sensors | GET /latest, GET /{tip}/history, POST /refresh |
| /rules | GET, POST |
| /reminders | GET, POST, POST /{id}/done, DELETE /{id} |
| /robots | GET, POST /{id}/command, GET /{id}/status |
| /parental | GET /children, POST /children/{id}/limit, GET /summary |
| /integrations | GET, POST /home_assistant/connect, POST /disconnect |
| /budget | GET /categories, POST /scan, GET/POST /expenses, DELETE /expenses/{id}, GET /summary |
| /emergency | POST /trigger, GET /alerts, POST /alerts/{id}/ack, POST /alerts/{id}/resolve, GET /numbers, GET/POST /contacts, DELETE /contacts/{id}, GET /channels, GET /earthquakes |
| /family | members (GET, POST, DELETE, POST /{id}/status), messages (GET, POST), items (GET, POST, POST /{id}/toggle, DELETE), events (GET, POST, DELETE) |
| /notifications | GET, POST /read |
| /settings | GET, POST |
| /dev | POST /sounds/{ad} (yalnızca localhost; ürüne çıkmadan kaldır) |

Uç nokta eklemek veya değiştirmek = önce bu tabloyu ve `/docs`'u güncelle, sonra kodu yaz. Arayüz yalnızca bu sözleşmeye güvenir.

## 5. Veritabanı
Tablolar (`core/database.py` ve `supabase/schema.sql`): devices, device_logs, sensor_readings, rules, reminders, app_config, children, app_usage, expenses, events, notifications, alerts, emergency_contacts, quake_seen, family_members, family_messages, family_items, family_events.

**GERÇEK DURUM (önemli):** `database.py` yalnızca bağlantı (`get_db()`) ve şema/örnek veri (`init_db()`, `_seed_*`) içerir. Modüller ham SQL'i `with get_db() as conn: conn.execute("... ?", ...)` ile KENDİSİ çalıştırır (yaklaşık 64 `execute`, 10 `lastrowid`, 2 `ON CONFLICT` kullanımı). Yani "Repository deseni" bugün tam uygulanmış DEĞİL; Supabase geçişi yalnızca `database.py`'yi değiştirmekle bitmez. Bkz. GOREVLER.md, B-1.

SQLite/Postgres farkları: `?` yer tutucu / `%s`; `AUTOINCREMENT` / `bigserial`; `lastrowid` / `RETURNING id`; zamanlar SQLite'ta ISO metin (`datetime.now().isoformat()`), Postgres'te `timestamptz`; `ON CONFLICT(key) DO UPDATE` iki tarafta çalışır.
Örnek veri (cihaz, hatırlatıcı, çocuk) "örnek" etiketlidir; gerçek veri gibi sunulmaz.

## 6. Tasarım desenleri (kodda gerçekten olanlar)
| Desen | Yer | Durum |
|---|---|---|
| Observer | `core/events.py`; `emergency.py` `alert.created` abonelikleri | Tam |
| Strategy | `core/notifications.py` kanalları; `ALERT_PROFILES` | Tam |
| Chain of Responsibility | `emergency.py` `ContactHandler`, `_run_chain` | Tam |
| Command | `devices.change_device_state` | Tam (tek yol) |
| State | `robot.py` | Tam |
| Repository | `database.py` | KISMEN: yalnızca bağlantı; sorgular modüllerde |
| Adapter | Home Assistant köprüsü | Planlı; komut gönderme kodu yorumda |

Hocanın saydığı desen adları henüz bilinmiyor; gelince bu tabloya eşleştirilecek.

## 7. Acil durum güvenlik kuralları (DEĞİŞTİRİLEMEZ)
1. Uygulama sertifikalı dedektörlerin yerine geçmez; arayüzde bu uyarı görünür kalır.
2. Yangın: ışık açılır; klima, fan, priz, robot kapanır.
3. Gaz: elektrikli cihaz AÇILIP KAPATILMAZ (kıvılcım riski); yalnızca uyarı.
4. Tatbikat (`is_test`) bildirim gönderir, cihazlara ASLA dokunmaz.
5. Acil numaralar: 112, 110, 155, 156, 177, 114, 187.
6. Deprem izleyici ilk turda yalnızca taban çizgisi alır (eski depremler alarm olmaz).

## 8. Sabit kurallar
- Cihaz durumu yalnızca `change_device_state(device_id, new_state, source)` ile değişir (kaynak: manual, rule, robot, emergency).
- Gizli bilgiler (Supabase anahtarı, SMTP, Home Assistant, ElevenLabs) yalnızca `backend/.env` veya terminal ortam değişkeninde durur. Koda, git'e, sohbete, loga yazılmaz.
- Gerçek veri uydurulmaz. Gösterilemeyen veri "veri yok" olarak gösterilir.
- Bildirim kanalı yoksa (SMTP boş) sessizce kapalı kalır, hata vermez.

## 9. Bilinen eksikler
Supabase geçişi yok; kullanıcı girişi ve çoklu ev yok (RLS politikası yok); Home Assistant komut gönderme yorumda; ebeveyn verisi örnek (Family Link'in açık API'si yok); yapay zekâ modülü yok; SMS taslak; Babel tarayıcıda derleniyor (Vite yok); `devtools.py` duruyor; ses dosyaları eksik; KVKK metni yok.
Repoya girmemesi gerekenler: `node_modules/`, `*.db`, `.env`, `server.log`, `*.png` ekran görüntüleri (`.gitignore`'a ekle).
