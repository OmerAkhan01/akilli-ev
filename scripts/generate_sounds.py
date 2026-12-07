#!/usr/bin/env python3
"""
ElevenLabs "Sound Effects" ile arayüz seslerini üretir -> frontend/sounds/<ad>.mp3

Kullanım (proje klasöründe):
    export ELEVENLABS_API_KEY="..."        # anahtarı koda YAZMA, sadece terminale ver
    pip3 install requests
    python3 scripts/generate_sounds.py                 # eksik olanları üretir
    python3 scripts/generate_sounds.py --only fanOn    # sadece birini üretir
    python3 scripts/generate_sounds.py --only fanOn --force   # varsa üzerine yazar
    python3 scripts/generate_sounds.py --list          # sesleri listeler

Bir sesi beğenmezsen: aşağıda PROMPT'unu değiştir, --only ad --force ile yeniden üret.
Dosya yoksa arayüz otomatik olarak yerleşik sentez sesi kullanır.
Not: Her üretim ElevenLabs kredisi harcar (yaklaşık 17 kısa ses).
"""
import argparse, os, sys
from pathlib import Path

import requests

OUT = Path(__file__).resolve().parent.parent / "frontend" / "sounds"
URL = "https://api.elevenlabs.io/v1/sound-generation"

# ad: (prompt, süre_sn)  — süre 0.5 ile 30 arası olmalı
SOUNDS = {
    "tap":        ("Very short soft UI button tap, clean subtle click, modern smart home app", 0.5),
    "tab":        ("Soft gentle UI tab switch tick, light and airy, mobile app navigation", 0.5),
    "on":         ("Short pleasant two-note rising chime, device turning on, clean UI sound", 0.8),
    "off":        ("Short two-note falling chime, device turning off, clean soft UI sound", 0.8),
    "light":      ("Crisp physical wall light switch flick, single click, quiet room", 0.5),
    "plug":       ("Electrical plug socket relay clunk, short solid mechanical click", 0.6),
    "climate":    ("Soft air conditioner startup chime followed by gentle airy whoosh", 1.5),
    "fanOn":      ("Small household fan starting up, motor spinning up from slow to fast with rising air whoosh", 2.0),
    "fanOff":     ("Small household fan switching off, blades slowing down, air whoosh fading out", 2.0),
    "robotStart": ("Robot vacuum cleaner starting up, ascending cheerful electronic beeps then a soft motor whirr", 2.0),
    "robotPause": ("Two short polite electronic beeps from a robot vacuum, paused", 1.0),
    "robotHome":  ("Robot vacuum returning to dock, descending electronic beeps and a small servo motor sound", 2.0),
    "robotStop":  ("Robot vacuum stopping, low double electronic beep and a soft thud as motor cuts out", 1.2),
    "success":    ("Bright short success sound, three rising soft bell notes, positive UI confirmation", 1.0),
    "error":      ("Short low error buzz, two descending dull tones, gentle UI warning", 1.0),
    "delete":     ("Quick soft paper swoosh whoosh, item deleted UI sound", 0.6),
    "notify":     ("Gentle reminder notification bell, two soft chimes, warm home assistant tone", 2.0),
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", help="yalnızca bu sesleri üret")
    ap.add_argument("--force", action="store_true", help="var olan dosyanın üzerine yaz")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()

    if a.list:
        for n, (p, d) in SOUNDS.items():
            print(f"{n:11} {d:>4}s  {p}")
        return
    key = os.environ.get("ELEVENLABS_API_KEY")
    if not key:
        sys.exit('ELEVENLABS_API_KEY ayarlı değil. Önce:  export ELEVENLABS_API_KEY="..."')

    names = a.only or list(SOUNDS)
    bad = [n for n in names if n not in SOUNDS]
    if bad:
        sys.exit("Bilinmeyen ses: " + ", ".join(bad) + "  (liste için --list)")
    OUT.mkdir(parents=True, exist_ok=True)

    ok = fail = 0
    for n in names:
        f = OUT / f"{n}.mp3"
        if f.exists() and not a.force:
            print(f"- {n}: var, atlandı (yenilemek için --force)")
            continue
        prompt, dur = SOUNDS[n]
        try:
            r = requests.post(
                URL, headers={"xi-api-key": key, "Content-Type": "application/json"},
                json={"text": prompt, "duration_seconds": dur, "prompt_influence": 0.5}, timeout=60)
        except requests.RequestException as e:
            print(f"x {n}: bağlantı hatası: {e}"); fail += 1; continue
        if r.status_code == 200:
            f.write_bytes(r.content); print(f"+ {n}: {f.name} ({len(r.content)//1024} KB)"); ok += 1
        else:
            print(f"x {n}: HTTP {r.status_code} {r.text[:160]}"); fail += 1
            if r.status_code in (401, 403):
                sys.exit("Anahtar geçersiz ya da yetkisiz. Durduruldu.")
    print(f"\nBitti: {ok} üretildi, {fail} hata. Arayüzü Cmd+Shift+R ile yenile.")


if __name__ == "__main__":
    main()
