"""V2: son uygulanan kod_calistir adımını geri alır.  python geri_al.py --klasor <run_dir> --neden "..." """
import argparse
import shutil
from pathlib import Path

from _ortak import guvenli_mi, hata, yaz_json
from kod_calistir import refleksiyon_acik
from kuru_calistir import kaydet

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--klasor", required=True)
    ap.add_argument("--neden", required=True)
    a = ap.parse_args()
    if not refleksiyon_acik():
        hata("bu araç bu sürümde kapalı")
    klasor = Path(a.klasor).resolve()
    ok, neden = guvenli_mi(klasor / "x", yazma=True)
    if not ok:
        hata(neden)
    ust = klasor / "anlik"
    kalan = sorted(p for p in ust.iterdir() if not p.name.endswith("_geri")) if ust.is_dir() else []
    if not kalan:
        hata("geri alınacak adım yok")
    d = kalan[-1]
    for ad in ("temiz.csv", "degisiklik_gunlugu.jsonl"):
        if (d / ad).is_file():
            shutil.copyfile(d / ad, klasor / ad)
        elif ad == "temiz.csv":                 # ilk adım geri alınıyor: değiştirilmemiş girdiye dön
            shutil.copyfile(klasor / "girdi.csv", klasor / ad)
        else:
            (klasor / ad).write_text("", encoding="utf-8")
    d.rename(ust / (d.name + "_geri"))
    kaydet(klasor, {"olay": "geri_alma", "adim": d.name, "neden": a.neden})
    yaz_json({"durum": "GERI_ALINDI", "adim": d.name})
