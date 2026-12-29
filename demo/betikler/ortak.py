"""Betiklerin ortak yolları ve yardımcıları. İş kuralları skill araçlarındaki _ortak.py'den gelir (tek kaynak)."""
import hashlib
import json
import sys
from pathlib import Path

PROJE = Path(__file__).resolve().parents[2]
ARACLAR = PROJE / ".claude" / "skills" / "veri-temizleme" / "araclar"
sys.path.insert(0, str(ARACLAR))

from _ortak import *  # noqa: E402,F401,F403
from _ortak import csv_oku, csv_yaz  # noqa: E402,F401

DEMO = PROJE / "demo"
VERI = DEMO / "veri"
TEMIZ = VERI / "temiz"
VAKALAR = VERI / "vakalar"
BETIKLER = DEMO / "betikler"
CALISMA = DEMO / "calisma_alani"
LOGLAR = PROJE / "test-loglari"
SEED = 42


def sha256(yol):
    return hashlib.sha256(Path(yol).read_bytes()).hexdigest()


def jsonl_oku(yol):
    yol = Path(yol)
    if not yol.is_file():
        return []
    return [json.loads(s) for s in yol.read_text(encoding="utf-8").splitlines() if s.strip()]


def jsonl_yaz(kayitlar, yol):
    with open(yol, "w", encoding="utf-8", newline="\n") as f:
        for k in kayitlar:
            f.write(json.dumps(k, ensure_ascii=False) + "\n")


def yaml_oku(yol):
    import yaml
    return yaml.safe_load(Path(yol).read_text(encoding="utf-8"))
