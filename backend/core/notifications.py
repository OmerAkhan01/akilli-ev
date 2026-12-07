"""
Bildirim servisi — STRATEGY tasarım deseni.

Her kanal (uygulama içi, e-posta, SMS, push) aynı arayüzü uygular: send(n).
Yeni kanal eklemek = yeni sınıf + CHANNELS listesine eklemek; geri kalan kod değişmez.

- InAppChannel : her zaman açık (notifications tablosuna yazar; arayüzdeki zil bunu gösterir)
- EmailChannel : backend/.env içinde SMTP_HOST, SMTP_USER, SMTP_PASS (ve SMTP_FROM) varsa açılır
- SmsChannel   : yer tutucu — ücretli sağlayıcı (Netgsm/Twilio) gerekir, henüz bağlı değil
- Web push     : sonraki adım (uygulama paketlenince)
"""
import smtplib
from datetime import datetime
from email.message import EmailMessage

from core import config
from core.database import get_db


class Channel:
    name = "base"

    def enabled(self) -> bool:
        return True

    def send(self, n: dict) -> bool:
        raise NotImplementedError


class InAppChannel(Channel):
    name = "in_app"

    def send(self, n):
        with get_db() as conn:
            conn.execute(
                "INSERT INTO notifications (title, body, level, alert_id, created_at, is_read) "
                "VALUES (?, ?, ?, ?, ?, 0)",
                (n["title"], n.get("body", ""), n.get("level", "info"), n.get("alert_id"),
                 datetime.now().isoformat()),
            )
        return True


class EmailChannel(Channel):
    name = "email"

    def enabled(self):
        return bool(config.get("SMTP_HOST") and config.get("SMTP_USER") and config.get("SMTP_PASS"))

    def send(self, n):
        to = n.get("email")
        if not to or not self.enabled():
            return False
        try:
            m = EmailMessage()
            m["Subject"] = n["title"]
            m["From"] = config.get("SMTP_FROM") or config.get("SMTP_USER")
            m["To"] = to
            m.set_content(n.get("body", ""))
            with smtplib.SMTP(config.get("SMTP_HOST"), int(config.get("SMTP_PORT", "587")), timeout=15) as s:
                s.starttls()
                s.login(config.get("SMTP_USER"), config.get("SMTP_PASS"))
                s.send_message(m)
            return True
        except Exception as e:
            print("[email] gönderilemedi:", e)
            return False


class SmsChannel(Channel):
    name = "sms"

    def enabled(self):
        return False  # sağlayıcı bağlanınca açılacak

    def send(self, n):
        return False


CHANNELS = [InAppChannel(), EmailChannel(), SmsChannel()]


def notify(title: str, body: str = "", level: str = "info", alert_id=None, email=None) -> list:
    """Tüm açık kanallardan gönderir. Dönüş: başarıyla giden kanal adları."""
    n = {"title": title, "body": body, "level": level, "alert_id": alert_id, "email": email}
    sent = []
    for ch in CHANNELS:
        if ch.enabled():
            try:
                if ch.send(n):
                    sent.append(ch.name)
            except Exception as e:
                print("[notify]", ch.name, e)
    return sent


def channel_status() -> list:
    return [{"channel": c.name, "enabled": c.enabled()} for c in CHANNELS]
