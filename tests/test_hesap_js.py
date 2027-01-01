"""Panelin ücret hesabı ve araması (panel/hesap.js, panel/harita.js): tests/*_test.js dosyalarını Node ile çalıştırır."""

import shutil
import subprocess
from pathlib import Path

import pytest

KOK = Path(__file__).resolve().parent.parent


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js kurulu değil")
@pytest.mark.parametrize("dosya", ["hesap_test.js", "arama_test.js", "gecmis_test.js"])
def test_panel_betikleri(dosya):
    sonuc = subprocess.run(
        ["node", str(KOK / "tests" / dosya), str(KOK)],
        capture_output=True, text=True, encoding="utf-8", timeout=300,
    )
    assert sonuc.returncode == 0, sonuc.stderr or sonuc.stdout
