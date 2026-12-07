# Akıllı Ev — aile merkezi

React arayüzü -> FastAPI backend -> veritabanı (şimdi SQLite, sonra Supabase) -> cihaz köprüsü (Home Assistant)

## Çalıştır
    cd backend
    pip3 install -r requirements.txt
    python3 main.py            # http://localhost:8000  (API testi: /docs)
Arayüz: `frontend/index.html` dosyasını Chrome'da aç (Cmd+Shift+R ile yenile).

## Modüller (backend/modules)
devices (core) · sensors · rules · reminders · robot · parental · budget (+fiş OCR) ·
integrations (Home Assistant) · **emergency** (afet/acil) · **family** (aile merkezi) · notifications

## Tasarım desenleri
| Desen | Nerede | Ne işe yarıyor |
|---|---|---|
| Observer | `core/events.py` | Alarm olayı yayınlanır; cihaz otomasyonu, bildirim, yükselme zinciri bağımsız dinler |
| Strategy | `core/notifications.py` | Bildirim kanalları (uygulama içi, e-posta, SMS) aynı arayüz; yenisi = yeni sınıf |
| Chain of Responsibility | `modules/emergency.py` (`ContactHandler`) | Kişi onaylamazsa alarm sıradaki kişiye geçer |
| Command | `core/devices.py` (`change_device_state`) | Tüm cihaz komutları tek yoldan; kaynak ve kayıt tutulur |
| State | `modules/robot.py` | Robot durum makinesi |
| Repository (kısmen) | `core/database.py` | Bağlantı ve şema tek dosyada; sorgular henüz modüllerde (bkz. docs/PROJE.md bölüm 5) |
| Adapter (sıradaki) | Home Assistant köprüsü | Farklı marka API'leri tek cihaz arayüzüne çevrilir |

## Acil durum güvenlik kuralları
- Uygulama sertifikalı dedektörlerin yerini TUTMAZ; dedektör sinyalini işler.
- Yangın: ışık açılır; klima, fan, priz, robot kapanır. Gaz: elektrik düğmelerine DOKUNULMAZ (kıvılcım riski), yalnızca uyarı.
- Tatbikat modu bildirim gönderir ama cihazlara dokunmaz.

## Ayarlar
`backend/.env.example` -> `backend/.env`. Supabase için `supabase/schema.sql` dosyasını SQL Editor'de çalıştır.

## Fiş okuma (OCR) kurulumu
    brew install tesseract tesseract-lang && pip3 install pytesseract pillow

## Sesler
`frontend/sounds/<ad>.mp3` varsa çalınır, yoksa kodla sentezlenen ses kullanılır.

## Ekip belgeleri
`docs/PROJE.md` (sistemin doğru anlatımı) ve `docs/GOREVLER.md` (A/B/C görevleri). Yapay zekâya önce bunları okut.
