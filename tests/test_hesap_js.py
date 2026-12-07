"""Panel ücret hesabının (panel/hesap.js) regresyon testi: tests/hesap_test.js'i Node ile çalıştırır."""

import shutil
import subprocess
from pathlib import Path

import pytest

KOK = Path(__file__).resolve().parent.parent


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js kurulu değil")
def test_hesap_rotalari():
    sonuc = subprocess.run(
        ["node", str(KOK / "tests" / "hesap_test.js"), str(KOK)],
        capture_output=True, text=True, encoding="utf-8", timeout=300,
    )
    assert sonuc.returncode == 0, sonuc.stderr or sonuc.stdout
