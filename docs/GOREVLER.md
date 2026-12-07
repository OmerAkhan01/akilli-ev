# Görev Dağılımı (2–31 Aralık 2026)

Önce `docs/PROJE.md` oku. Her kişi yalnızca kendi klasörlerinde değişiklik yapar; başkasının klasörüne ihtiyaç varsa o kişiye istek açılır.
Kapsam dondurulmuştur: yeni modül yok. Bir şey eklenecekse aynı büyüklükte bir şey çıkarılır.

## Yapay zekâya verilecek başlangıç komutu (kopyala)
> Bu repoda `docs/PROJE.md` ve `docs/GOREVLER.md` dosyalarını oku. Ben Kişi <A|B|C>'yim. Yalnızca benim klasörlerimde çalış. `PROJE.md` bölüm 7 ve 8 kuralları değişmez. Değişiklik yapmadan önce kısa bir plan yaz, sonra yap, sonra çalıştırıp doğrula. API sözleşmesini değiştirirsen `PROJE.md` bölüm 4'ü de güncelle. Gizli anahtarları koda veya sohbete yazma.

## Kişi A — API, arka uç, entegrasyonlar
Sahip olduğu yerler: `backend/modules/*` (database.py hariç), `core/events.py`, `core/notifications.py`, `core/devices.py`.
- A-1 Home Assistant kur (Docker veya sanal ortam), `integrations.py` bağlantısını doğrula. Bitti ölçütü: `/integrations/home_assistant/connect` gerçek bir HA'ya bağlanır.
- A-2 `devices.change_device_state` içindeki yorumlu HA bloğunu aç: `ha_entity_id` dolu cihaz için HA'ya komut gönder; HA hata verirse durum DEĞİŞMEZ ve 502 döner. HA yoksa simülasyon davranışı korunur. Bitti: gerçek bir lamba arayüzden açılıp kapanır, `device_logs` kaydı oluşur.
- A-3 Anlık bildirim (arayüzde 8 sn yoklama yerine SSE veya WebSocket) ve SMTP e-posta testi (`.env` ile).
- A-4 Yapay zekâ modülü, en küçük sürüm: `POST /ai/ask` ev durumunu (cihaz, sensör, aktif alarm) özetleyen metin döner. Cihaz KOMUTU vermez. Anahtar `.env`'de.
- A-5 `devtools.py` ve router kaydını sil (yayından önce).
Dokunmaz: `database.py`, `supabase/`, `frontend/`.

## Kişi B — Veritabanı, gerçek veri, kimlik
Sahip olduğu yerler: `backend/core/database.py`, `supabase/`, `core/settings.py`, gerçek veri doğrulaması.
- B-1 (İLK İŞ, hafta 1) Veritabanı katmanını gerçekten tek noktaya indir. Seçenek 1 (önerilen, süre kısıtlı): `get_db()` Postgres/Supabase için uyumluluk katmanı döndürsün (`?` -> `%s`, satırlar sözlük, `lastrowid` için `RETURNING id`, zaman metni). Seçenek 2 (daha temiz, daha uzun): modül başına repository sınıfları ve modüllerdeki SQL'in oraya taşınması (A ile birlikte, A'nın klasörüne dokunur; önce A'ya haber ver). Karar hafta 1'de verilir ve `PROJE.md` bölüm 5'e yazılır.
- B-2 Supabase projesini aç, `schema.sql` çalıştır, `.env`'e yaz (anahtarı sohbete/koda YAZMA). `DB_BACKEND=sqlite|supabase` ile geçiş yap; sqlite her zaman çalışır kalsın.
- B-3 Kimlik ve çoklu ev: her tabloya `home_id`, Supabase Auth ile giriş, RLS politikaları (şu an politika yok, RLS açık olduğu için hizmet anahtarı dışında erişim kapalıdır). Bitti: iki ayrı hesap birbirinin verisini göremez.
- B-4 Gerçek veri doğrulaması: Open-Meteo ve AFAD'ın gerçek yanıtı Mac'te/sunucuda çalışıyor mu, Tesseract kurulu fiş okuyor mu. Çalışmayan yerde "veri yok" gösterilir, uydurulmaz.
- B-5 Ebeveyn verisi: Family Link'in açık API'si yok. Uygulama içi süre girişi veya elle giriş; arayüzde "örnek" etiketi kalkana kadar örnek olarak işaretli.
- B-6 KVKK/aydınlatma metni ve veri silme uç noktası taslağı.
Dokunmaz: `frontend/`, modüllerin iş mantığı (B-1 seçenek 2 hariç, izinle).

## Kişi C — Arayüz, ses, görsel, paketleme
Sahip olduğu yerler: `frontend/`, `frontend/sounds/`, `scripts/`.
- C-1 Vite + React derlemesi (tarayıcıda Babel kalkar); `API` adresi ortam değişkeninden. Bitti: `npm run build` hatasız, konsolda uyarı yok.
- C-2 Capacitor ile Android/iOS paketi (telefonda açılır, backend adresi ayarlanabilir).
- C-3 Sesler: `generate_sounds.py` ile 17 ses, `frontend/sounds/<ad>.mp3`. Anahtar ortam değişkeninde. Dosya yoksa sentez yedeği zaten çalışır.
- C-4 Modül amblemleri ve görseller; yapay zekâ ekranı (A-4 `POST /ai/ask` hazır olunca).
- C-5 Telefon boyutu, erişilebilirlik, boş/hata durumları. Alarm banner'ı ve "sertifikalı dedektörün yerini tutmaz" uyarısı her zaman görünür.
- C-6 Referans uygulama görselleri geldiğinde tasarıma uygula.
Dokunmaz: `backend/`.

## Ortak
README güncellemesi, hoca desen eşleştirmesi (`PROJE.md` bölüm 6), son test günü.

## Tamamlandı tanımı (31 Aralık)
- Paketlenmiş uygulama telefonda açılır; backend tek komutla başlar.
- İki ayrı hesap birbirinin verisini görmez.
- Gerçek hava, deprem ve fiş verisi çalışır.
- Tatbikat ve gerçek alarm testi geçer; gazda cihaz açılıp kapanmaz.
- Konsolda hata yok; README ile kurulum 15 dakikada yapılır.
- `devtools.py` silinmiş, repoda anahtar/`.env`/`*.db` yok.
