"""
Modül 5: Bütçe + fiş okuma (OCR).

- Harcama ekleme (elle veya fiş fotoğrafından), listeleme, silme
- Aylık özet: kategoriye göre toplam (su/elektrik/doğalgaz/market...)
- /budget/scan: fiş fotoğrafını okur, tutar/tarih/kategori önerir (kaydetmez;
  kullanıcı arayüzde onaylar). OCR için Tesseract gerekir (opsiyonel):
    Mac:  brew install tesseract tesseract-lang
          pip3 install pytesseract pillow
  Kurulu değilse elle giriş her zaman çalışır.
"""

import base64
import io
import re
from datetime import date, datetime
from typing import List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from core.database import get_db

router = APIRouter(prefix="/budget", tags=["budget"])

CATEGORIES = ["market", "elektrik", "su", "doğalgaz", "internet", "yemek", "ulaşım", "sağlık", "diğer"]

# Fişte geçen kelimelere göre kategori tahmini
_KEYWORDS = {
    "elektrik": ["elektrik", "enerjisa", "bedaş", "kwh"],
    "su": ["iski", "su idare", "su faturası", "m3 su"],
    "doğalgaz": ["igdaş", "doğalgaz", "dogalgaz", "bogaz"],
    "internet": ["turkcell", "vodafone", "türk telekom", "superonline", "internet"],
    "market": ["market", "migros", "bim", "a101", "şok", "carrefour", "manav", "kasap", "bakkal"],
    "yemek": ["restoran", "cafe", "kafe", "lokanta", "yemeksepeti", "döner", "pizza"],
    "ulaşım": ["akaryakıt", "benzin", "opet", "shell", "petrol", "otopark"],
    "sağlık": ["eczane", "hastane", "klinik"],
}


class NewExpense(BaseModel):
    title: str
    amount: float
    category: Optional[str] = "diğer"
    spent_on: Optional[str] = None      # YYYY-MM-DD
    source: Optional[str] = "manual"    # manual / receipt


class ScanRequest(BaseModel):
    image_base64: str                   # data:image/..;base64,... veya düz base64


# ---------------- Fiş metni ayrıştırma (OCR'dan bağımsız, test edilebilir) ----------------

def _to_float(s: str) -> Optional[float]:
    s = s.replace(" ", "")
    # 1.234,56 -> 1234.56 ; 125,50 -> 125.50
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _norm(t: str) -> str:
    """Türkçe i/ı/İ farkını yok sayarak küçük harfe çevirir."""
    return t.replace("İ", "i").replace("I", "i").replace("ı", "i").lower()


def parse_receipt(text: str) -> dict:
    """Fiş metninden toplam tutar, tarih, mağaza ve kategori çıkarır."""
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    low = _norm(text)

    # Toplam: önce "TOPLAM/GENEL TOPLAM/ÖDENECEK" içeren satırlardaki en büyük tutar
    money = re.compile(r"(\d{1,3}(?:[.\s]\d{3})*[,.]\d{2}|\d+[,.]\d{2})")
    total = None
    for l in lines:
        if re.search(r"toplam|ödenecek|odenecek|tutar|genel", l, re.I):
            vals = [_to_float(m) for m in money.findall(l)]
            vals = [v for v in vals if v is not None]
            if vals:
                total = max(vals) if total is None else max(total, max(vals))
    if total is None:  # yedek: fişteki en büyük tutar
        vals = [_to_float(m) for m in money.findall(text)]
        vals = [v for v in vals if v is not None]
        total = max(vals) if vals else None

    # Tarih: 25.11.2026 / 25/11/2026 / 25-11-26
    spent_on = None
    m = re.search(r"(\d{1,2})[./-](\d{1,2})[./-](\d{2,4})", text)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if y < 100:
            y += 2000
        try:
            spent_on = date(y, mo, d).isoformat()
        except ValueError:
            pass

    category = "diğer"
    for cat, words in _KEYWORDS.items():
        if any(_norm(w) in low for w in words):
            category = cat
            break

    merchant = lines[0][:60] if lines else ""
    return {"merchant": merchant, "total": total,
            "spent_on": spent_on or date.today().isoformat(), "category": category}


def _ocr(image_bytes: bytes) -> str:
    try:
        import pytesseract
        from PIL import Image
    except ImportError:
        raise HTTPException(
            501,
            "Fiş okuma için OCR kurulu değil. Kurulum: brew install tesseract tesseract-lang "
            "&& pip3 install pytesseract pillow. Şimdilik harcamayı elle ekleyebilirsin.",
        )
    img = Image.open(io.BytesIO(image_bytes))
    try:
        return pytesseract.image_to_string(img, lang="tur+eng")
    except pytesseract.TesseractError:
        return pytesseract.image_to_string(img)   # Türkçe dil paketi yoksa
    except pytesseract.TesseractNotFoundError:
        raise HTTPException(501, "Tesseract programı bulunamadı: brew install tesseract tesseract-lang")


# ---------------- Endpoint'ler ----------------

@router.get("/categories")
def categories():
    return CATEGORIES


@router.post("/scan")
def scan_receipt(req: ScanRequest):
    """Fiş fotoğrafını okur; öneri döndürür (kaydetmez)."""
    data = req.image_base64.split(",", 1)[-1]
    try:
        raw = base64.b64decode(data)
    except Exception:
        raise HTTPException(400, "Görsel okunamadı (base64 hatalı)")
    text = _ocr(raw)
    parsed = parse_receipt(text)
    parsed["raw_text"] = text
    return parsed


@router.get("/expenses")
def list_expenses(month: Optional[str] = None, limit: int = 100):
    """Harcamalar. month=YYYY-MM verilirse o ay."""
    with get_db() as conn:
        if month:
            rows = conn.execute(
                "SELECT * FROM expenses WHERE spent_on LIKE ? ORDER BY spent_on DESC, id DESC LIMIT ?",
                (month + "%", limit)).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM expenses ORDER BY spent_on DESC, id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]


@router.post("/expenses")
def add_expense(e: NewExpense):
    if e.amount <= 0:
        raise HTTPException(400, "Tutar sıfırdan büyük olmalı")
    cat = e.category if e.category in CATEGORIES else "diğer"
    spent = e.spent_on or date.today().isoformat()
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO expenses (title, amount, category, spent_on, source) VALUES (?,?,?,?,?)",
            (e.title, e.amount, cat, spent, e.source or "manual"))
        row = conn.execute("SELECT * FROM expenses WHERE id=?", (cur.lastrowid,)).fetchone()
        return dict(row)


@router.delete("/expenses/{expense_id}")
def delete_expense(expense_id: int):
    with get_db() as conn:
        conn.execute("DELETE FROM expenses WHERE id=?", (expense_id,))
    return {"ok": True}


@router.get("/summary")
def summary(month: Optional[str] = None):
    """Aylık toplam + kategori dağılımı + önceki aya göre değişim."""
    month = month or date.today().strftime("%Y-%m")
    y, m = int(month[:4]), int(month[5:7])
    prev = f"{y-1}-12" if m == 1 else f"{y}-{m-1:02d}"
    with get_db() as conn:
        def total(mo):
            return conn.execute("SELECT COALESCE(SUM(amount),0) AS t FROM expenses WHERE spent_on LIKE ?",
                                (mo + "%",)).fetchone()["t"]
        cats = conn.execute(
            "SELECT category, ROUND(SUM(amount),2) AS total, COUNT(*) AS n FROM expenses "
            "WHERE spent_on LIKE ? GROUP BY category ORDER BY total DESC", (month + "%",)).fetchall()
        cur_t, prev_t = total(month), total(prev)
    return {
        "month": month, "total": round(cur_t, 2), "previous_total": round(prev_t, 2),
        "change_pct": round((cur_t - prev_t) / prev_t * 100, 1) if prev_t else None,
        "by_category": [dict(c) for c in cats],
    }
