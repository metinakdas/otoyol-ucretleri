"""radar.yml'deki "Değişiklikleri kaydet" adımı. Adımın kendi betiği gerçek git ile, yalnızca geçici klasörde çalışır."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

KOK = Path(__file__).resolve().parent.parent
BASH = shutil.which("bash")
# Windows'ta PATH'teki ilk bash WSL'inki olabilir; o, geçici klasörleri ve git'i göremez
pytestmark = pytest.mark.skipif(not BASH or "system32" in BASH.lower() or "windowsapps" in BASH.lower(),
                                reason="bash kurulu değil")


def _betik() -> str:
    akis = yaml.safe_load((KOK / ".github" / "workflows" / "radar.yml").read_text(encoding="utf-8"))
    [adim] = [a for a in akis["jobs"]["radar"]["steps"] if a.get("id") == "kaydet"]
    return adim["run"]


@pytest.fixture
def depo(tmp_path):
    """Uzak depo (uzak.git), radarın klasörü (radar) ve aynı dala yazan ikinci bir kopya (diger)."""
    env = {**os.environ, "HOME": str(tmp_path), "GIT_CONFIG_GLOBAL": str(tmp_path / "gitconfig"), "GIT_CONFIG_NOSYSTEM": "1",
           "GITHUB_OUTPUT": str(tmp_path / "cikti")}
    (tmp_path / "gitconfig").write_text("[user]\nname = deneme\nemail = deneme@example.com\n[init]\ndefaultBranch = main\n",
                                        encoding="utf-8")
    (tmp_path / "cikti").write_text("", encoding="utf-8")

    def git(*a, nerede="radar"):
        return subprocess.run(["git", *a], cwd=tmp_path / nerede, env=env, check=True, capture_output=True,
                              text=True, encoding="utf-8").stdout.strip()

    git("init", "-q", "--bare", "uzak.git", nerede=".")
    git("clone", "-q", "uzak.git", "radar", nerede=".")
    (tmp_path / "radar" / "data").mkdir()
    (tmp_path / "radar" / "data" / "state.json").write_text("bir\n", encoding="utf-8")
    git("add", ".")
    git("commit", "-qm", "ilk")
    git("push", "-q", "-u", "origin", "HEAD:main")
    git("clone", "-q", "uzak.git", "diger", nerede=".")

    def calistir():
        # Beklemeler atlanır; GitHub adımı "bash -e" ile çalıştırır
        r = subprocess.run([BASH, "-e", "-c", "sleep() { :; }\n" + _betik()], cwd=tmp_path / "radar", env=env,
                           capture_output=True, text=True, encoding="utf-8")
        return r.returncode, r.stdout, (tmp_path / "cikti").read_text(encoding="utf-8").strip()

    return tmp_path, git, calistir


def _reddet(tmp_path, kez: int) -> None:
    """Uzak depo ilk `kez` gönderimi geri çevirir (ör. GitHub'da geçici arıza)."""
    kanca = tmp_path / "uzak.git" / "hooks" / "pre-receive"
    kanca.parent.mkdir(exist_ok=True)
    kanca.write_text(f"#!/bin/sh\necho x >> deneme\n[ $(wc -l < deneme) -gt {kez} ]\n", encoding="utf-8", newline="\n")
    kanca.chmod(0o755)


def _diger_yazar(tmp_path, git, dosya: str) -> None:
    (tmp_path / "diger" / dosya).write_text("başkasının yazdığı\n", encoding="utf-8")
    git("add", ".", nerede="diger")
    git("commit", "-qm", "diger", nerede="diger")
    git("push", "-q", nerede="diger")


def _radar_yazar(tmp_path) -> None:
    (tmp_path / "radar" / "data" / "state.json").write_text("iki\n", encoding="utf-8")


def test_degisiklik_yoksa_kayit_acilmaz(depo):
    _, git, calistir = depo
    kod, _, cikti = calistir()
    assert (kod, cikti) == (0, "changed=false") and git("rev-list", "--count", "origin/main") == "1"


def test_gecici_hatada_yeniden_denenir(depo):
    tmp_path, git, calistir = depo
    _diger_yazar(tmp_path, git, "README.md")       # bu arada dala başka bir kayıt geldi
    _reddet(tmp_path, 3)
    _radar_yazar(tmp_path)
    kod, _, cikti = calistir()
    assert (kod, cikti) == (0, "changed=true")
    assert git("show", "main:data/state.json", nerede="uzak.git") == "iki"
    assert git("show", "main:README.md", nerede="uzak.git") == "başkasının yazdığı"


@pytest.mark.parametrize("neden", ["red", "cakisma"])
def test_kaydedilemeyen_tur_basarili_gorunmez(depo, neden):
    tmp_path, git, calistir = depo
    if neden == "red":
        _reddet(tmp_path, 99)
    else:
        _diger_yazar(tmp_path, git, "data/state.json")
    _radar_yazar(tmp_path)
    kod, yazi, cikti = calistir()
    assert kod == 1 and cikti == "" and "::error::Veri GitHub'a kaydedilemedi" in yazi
    assert not (tmp_path / "radar" / ".git" / "rebase-merge").exists()
