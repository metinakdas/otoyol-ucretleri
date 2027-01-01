"""Panelin ücret hesabı ve araması (panel/hesap.js, panel/harita.js): tests/*_test.js dosyalarını Node ile çalıştırır."""

import os
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

KOK = Path(__file__).resolve().parent.parent
PARCA = max(1, min(4, os.cpu_count() or 1))  # hesap_test.js bütün gişe çiftlerini dener: işlemlere bölünür


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js kurulu değil")
def test_aktarici_adres_bulma():
    """Aktarıcı, KGM'nin DNS'i yanıt vermediğinde adresi yine bulur (tetikleyici/vekil/adres.js)."""
    sonuc = _calistir("vekil_adres_test.mjs")
    assert sonuc.returncode == 0, sonuc.stderr or sonuc.stdout


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js kurulu değil")
def test_zamanlayici_nobetcisi():
    """Radar durunca ya da başlatılamayınca zamanlayıcı Telegram'a yazar (tetikleyici/worker.js)."""
    sonuc = _calistir("nobetci_test.mjs")
    assert sonuc.returncode == 0, sonuc.stderr or sonuc.stdout


def _calistir(dosya: str, *ek: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["node", str(KOK / "tests" / dosya), str(KOK), *ek],
        capture_output=True, text=True, encoding="utf-8", timeout=300,
    )


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js kurulu değil")
@pytest.mark.parametrize("dosya, parca", [("hesap_test.js", PARCA), ("arama_test.js", 1), ("gecmis_test.js", 1)])
def test_panel_betikleri(dosya, parca):
    ekler = [(f"{i}/{parca}",) for i in range(parca)] if parca > 1 else [()]
    with ThreadPoolExecutor(parca) as havuz:
        sonuclar = list(havuz.map(lambda ek: _calistir(dosya, *ek), ekler))
    for ek, sonuc in zip(ekler, sonuclar):
        assert sonuc.returncode == 0, f"{dosya} {' '.join(ek)}: {sonuc.stderr or sonuc.stdout}"
