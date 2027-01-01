"""Nöbetçinin Telegram ayarlarını .env'den okuyup Cloudflare'e şifreli secret olarak kaydeder. Depo klasöründen:

    python tetikleyici/telegram_secret.py           kaydeder
    python tetikleyici/telegram_secret.py --dene    yalnızca değerler .env'de var mı diye bakar

Değerler ekrana yazılmaz, komut satırına konmaz; wrangler'a standart girdiden verilir."""

import shutil
import subprocess
import sys
from pathlib import Path

KLASOR = Path(__file__).resolve().parent
# Cloudflare'deki ad → .env'deki ad (uyarı teknik gruba gider; yoksa ana gruba)
SECRETLAR = {"TELEGRAM_BOT_TOKEN": ("TELEGRAM_BOT_TOKEN",),
             "TELEGRAM_CHAT_ID": ("TELEGRAM_TECH_CHAT_ID", "TELEGRAM_CHAT_ID")}


def main() -> None:
    env = {}
    for satir in (KLASOR.parent / ".env").read_text(encoding="utf-8-sig").splitlines():
        ad, esit, deger = satir.partition("=")
        if esit and not ad.lstrip().startswith("#"):
            env[ad.strip()] = deger.strip().strip("\"'")
    degerler = {}
    for hedef, adlar in SECRETLAR.items():
        kaynak = next((a for a in adlar if env.get(a)), None)
        if kaynak is None:
            sys.exit(f".env dosyasında {adlar[0]} yok ya da boş.")
        degerler[hedef] = env[kaynak]
        print(f"{hedef}: .env'de {kaynak} bulundu")
    if "--dene" in sys.argv:
        return
    npx = shutil.which("npx") or sys.exit("npx bulunamadı (Node.js kurulu değil).")
    for hedef, deger in degerler.items():
        r = subprocess.run([npx, "--yes", "wrangler@4.156.0", "secret", "put", hedef], cwd=KLASOR, input=deger.encode())
        if r.returncode:
            sys.exit(f"{hedef} kaydedilemedi.")
    print("Tamam: iki değer de Cloudflare'e kaydedildi.")


if __name__ == "__main__":
    main()
