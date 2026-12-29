"""V2: kodu veriyi DEĞİŞTİRMEDEN çalıştırır; tam değişiklik listesini ve önizleme kimliğini döndürür.

  python kuru_calistir.py --klasor <run_dir> (--kod "..." | --kod_dosyasi <yol>)
  python kuru_calistir.py --klasor <run_dir> --reddet <onizleme_id> --neden "..."
"""
import argparse
import json
import os
import shutil
from datetime import datetime
from pathlib import Path

from _ortak import csv_oku, guvenli_mi, hata, yaz_json
from kod_calistir import calistir, durum_kimligi, refleksiyon_acik

LISTE_SINIRI = 80


def kaydet(klasor, kayit):
    kayit["zaman"] = datetime.now().isoformat(timespec="seconds")
    with open(klasor / "refleksiyon.jsonl", "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(kayit, ensure_ascii=False) + "\n")


def program_denetimi(once, silinen_idler):
    """V3 (ek deney): her silinecek satır için geride kalan birebir ikizi bulur; küçük satir_id siliniyorsa uyarır."""
    veri = once.apply(tuple, axis=1)
    kalan = {}
    for sid, v in veri.items():
        if sid not in silinen_idler:
            kalan.setdefault(v, sid)
    out = []
    for sid in silinen_idler:
        ikiz = kalan.get(veri[sid])
        if ikiz is None:
            out.append({"satir_id": sid, "uyari": "geride birebir aynı satır kalmıyor (birebir tekrar silme değil)"})
        elif int(ikiz) > int(sid):
            out.append({"satir_id": sid, "kalan_ikiz": ikiz, "uyari": "küçük satir_id siliniyor, büyük satir_id kalıyor"})
    return out


def onizle(klasor, kod):
    kaynak = klasor / "temiz.csv" if (klasor / "temiz.csv").is_file() else klasor / "girdi.csv"
    oid = durum_kimligi(klasor, kod)
    d = klasor / "onizleme" / oid
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    shutil.copyfile(kaynak, d / "girdi.csv")
    s = calistir(d, kod, 1, "onizleme", "onizleme", onizleme=True)
    if s["durum"] != "TAMAM":
        kaydet(klasor, {"olay": "onizleme_hatasi", "onizleme_id": oid, "hata": s.get("hata")})
        return s
    g = d / "degisiklik_gunlugu.jsonl"
    kayitlar = [json.loads(x) for x in g.read_text(encoding="utf-8").splitlines()] if g.is_file() else []
    once = csv_oku(kaynak).set_index("satir_id")
    silinen = [{"satir_id": k["satir_id"], **once.loc[k["satir_id"]].to_dict()} for k in kayitlar if k["islem"] == "sil"]
    hucre = [{x: k[x] for x in ("satir_id", "sutun", "eski", "yeni")} for k in kayitlar if k["islem"] != "sil"]
    kaydet(klasor, {"olay": "onizleme", "onizleme_id": oid, "silinecek": len(silinen), "degisecek": len(hucre)})
    ek = {}
    if os.environ.get("PROGRAM_DENETIMI") == "1":
        uyari = program_denetimi(once, [k["satir_id"] for k in silinen])
        ek = {"kural_uyarisi_sayisi": len(uyari), "kural_uyarilari": uyari[:LISTE_SINIRI]}
        kaydet(klasor, {"olay": "program_denetimi", "onizleme_id": oid, "uyari": len(uyari)})
    return {"durum": "ONIZLEME", **ek, "onizleme_id": oid, "veri_degismedi": True,
            "silinecek_satir_sayisi": len(silinen), "degisecek_hucre_sayisi": len(hucre),
            "ozet": s["ozet"], "uyarilar": s["uyarilar"], "silinecek_satirlar": silinen[:LISTE_SINIRI],
            "degisecek_hucreler": hucre[:LISTE_SINIRI],
            "liste_kesildi": max(len(silinen), len(hucre)) > LISTE_SINIRI, "kod_ciktisi": s["kod_ciktisi"]}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--klasor", required=True)
    ap.add_argument("--kod")
    ap.add_argument("--kod_dosyasi")
    ap.add_argument("--reddet")
    ap.add_argument("--neden")
    a = ap.parse_args()
    if not refleksiyon_acik():
        hata("bu araç bu sürümde kapalı")
    klasor = Path(a.klasor).resolve()
    ok, neden = guvenli_mi(klasor / "x", yazma=True)
    if not ok or not klasor.is_dir():
        hata(neden or "klasör yok")
    if a.reddet:
        if not a.neden or not (klasor / "onizleme" / a.reddet).is_dir():
            hata("geçerli --reddet <onizleme_id> ve --neden gerekli")
        kaydet(klasor, {"olay": "red", "onizleme_id": a.reddet, "neden": a.neden})
        yaz_json({"durum": "REDDEDILDI", "onizleme_id": a.reddet, "veri_degismedi": True})
        raise SystemExit(0)
    kod = a.kod
    if a.kod_dosyasi:
        ok, neden = guvenli_mi(a.kod_dosyasi)
        if not ok or not Path(a.kod_dosyasi).is_file():
            hata(neden or "kod dosyası yok")
        kod = Path(a.kod_dosyasi).read_text(encoding="utf-8")
    if not kod:
        hata("--kod veya --kod_dosyasi gerekli")
    s = onizle(klasor, kod)
    yaz_json(s)
    if s["durum"] != "ONIZLEME":
        raise SystemExit(1)
