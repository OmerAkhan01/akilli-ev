"""
Ayarlar: backend/.env dosyasını okur (python-dotenv gerekmez).
Anahtarlar (Supabase, SMTP vb.) KODA değil .env dosyasına yazılır; .env'i paylaşma/commit'leme.
"""
import os
from pathlib import Path

_ENV = Path(__file__).resolve().parent.parent / ".env"


def _load():
    if not _ENV.exists():
        return
    for line in _ENV.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load()


def get(key: str, default=None):
    return os.environ.get(key, default)
