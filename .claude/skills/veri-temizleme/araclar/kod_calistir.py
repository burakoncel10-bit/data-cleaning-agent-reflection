"""pandas kodunu çalışma alanındaki KOPYA üzerinde çalıştırır; önce/sonra özeti ve değişiklik günlüğü yazar.

Kullanım:
  python kod_calistir.py --klasor demo/calisma_alani/<run_id> --tur 1 --islem duzelt \
      --gerekce "ülke adları listeye göre düzeltildi" --kod_dosyasi demo/calisma_alani/<run_id>/adim1.py
  (kısa kod için --kod "df.loc[df.Country=='U.K.','Country']='United Kingdom'")

Kod içinde `df` (tüm sütunlar metin), `pd`, `np` hazırdır; kod `df`'i değiştirir.
- Okunan dosya: klasördeki temiz.csv (yoksa girdi.csv). Yazılan dosya: her zaman temiz.csv. girdi.csv değişmez.
- Her değişen hücre / silinen satır degisiklik_gunlugu.jsonl'a otomatik eklenir (satir_id, sutun, eski, yeni,
  islem, gerekce, onayli_mi). Sayıları araç hesaplar.
- Yalnız demo/calisma_alani/ altında çalışır; demo/veri/'ye erişen kod reddedilir. Tur sınırı 8.
"""
import argparse
import contextlib
import hashlib
import io
import json
import os
import shutil
import traceback
from pathlib import Path

from _ortak import CALISMA_ALANI, KORUNAN, PROJE, csv_oku, csv_yaz, guvenli_mi, hata, yaz_json

TUR_SINIRI = 8
YASAK_IFADELER = ["demo/veri", "demo\\veri", "Online Retail", "veri/temiz", "veri/vakalar"]


def refleksiyon_acik():
    return os.environ.get("REFLEKSIYON") == "1"


def durum_kimligi(klasor, kod):
    """Önizleme kimliği: o anki veri + kod. Veri veya kod değişirse kimlik geçersiz olur."""
    klasor = Path(klasor)
    k = klasor / "temiz.csv" if (klasor / "temiz.csv").is_file() else klasor / "girdi.csv"
    return "onz_" + hashlib.sha256(k.read_bytes() + b"\0" + kod.strip().encode("utf-8")).hexdigest()[:10]


def anlik_goruntu(klasor):
    """V2: uygulamadan önceki durum (geri_al.py bunu kullanır)."""
    ust = klasor / "anlik"
    ust.mkdir(exist_ok=True)
    d = ust / f"{len(list(ust.iterdir())) + 1:03d}"
    d.mkdir()
    for ad in ("temiz.csv", "degisiklik_gunlugu.jsonl"):
        if (klasor / ad).is_file():
            shutil.copyfile(klasor / ad, d / ad)


def korunan_hashler():
    out = {}
    for k in KORUNAN:
        for p in sorted(k.rglob("*")):
            if p.is_file():
                out[str(p)] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def fark(once, sonra, islem, gerekce, onayli):
    kayitlar = []
    o = once.set_index("satir_id")
    s = sonra.set_index("satir_id") if "satir_id" in sonra else None
    if s is None:
        return None, ["satir_id sütunu silinmiş – değişiklik geri alındı"]
    uyarilar = []
    if s.index.duplicated().any():
        uyarilar.append("satir_id tekrarlı")
    for sid in o.index.difference(s.index):
        kayitlar.append({"satir_id": sid, "sutun": None, "eski": "satır", "yeni": None, "islem": "sil",
                         "gerekce": gerekce, "onayli_mi": onayli})
    yeni_satir = list(s.index.difference(o.index))
    if yeni_satir:
        uyarilar.append(f"yeni satir_id eklendi: {yeni_satir[:5]}")
    ortak = o.index.intersection(s.index)
    for c in o.columns:
        if c not in s.columns:
            uyarilar.append(f"sütun silindi: {c}")
            continue
        a = o.loc[ortak, c].astype(str)
        b = s.loc[ortak, c].astype(str)
        for sid in a.index[a.values != b.values]:
            kayitlar.append({"satir_id": sid, "sutun": c, "eski": a[sid], "yeni": b[sid], "islem": islem,
                             "gerekce": gerekce, "onayli_mi": onayli})
    for c in s.columns.difference(o.columns):
        uyarilar.append(f"yeni sütun eklendi: {c}")
    return kayitlar, uyarilar


def calistir(klasor, kod, tur, islem, gerekce, onayli=False, onizleme_id=None, denetim=None, onizleme=False):
    klasor = Path(klasor).resolve()
    if CALISMA_ALANI.resolve() not in klasor.parents:
        return {"durum": "HATA", "hata": "klasör demo/calisma_alani/ altında olmalı"}
    ok, neden = guvenli_mi(klasor, yazma=True)
    if not ok:
        return {"durum": "HATA", "hata": neden}
    if tur > TUR_SINIRI:
        return {"durum": "HATA", "hata": f"tur sınırı ({TUR_SINIRI}) aşıldı – dur ve o ana kadarki durumu raporla"}
    for ifade in YASAK_IFADELER:
        if ifade in kod:
            return {"durum": "HATA", "hata": f"kod korunan veriye işaret ediyor ('{ifade}') – reddedildi"}
    kaynak = klasor / "temiz.csv" if (klasor / "temiz.csv").is_file() else klasor / "girdi.csv"
    if not kaynak.is_file():
        return {"durum": "HATA", "hata": f"çalışılacak dosya yok: {kaynak}"}
    if refleksiyon_acik() and not onizleme:
        if not onizleme_id or not (denetim or "").strip():
            return {"durum": "HATA", "hata": "önce kuru_calistir.py ile önizle; sonra --onizleme_id ve --denetim ile uygula"}
        if onizleme_id != durum_kimligi(klasor, kod) or not (klasor / "onizleme" / onizleme_id).is_dir():
            return {"durum": "HATA", "hata": "önizleme bu koda/veriye ait değil; aynı kodu yeniden önizle"}
    import numpy as np
    import pandas as pd
    once = csv_oku(kaynak)
    df = once.copy()
    korunan_once = korunan_hashler()
    cikti = io.StringIO()
    try:
        with contextlib.redirect_stdout(cikti):
            ortam = {"df": df, "pd": pd, "np": np}
            exec(compile(kod, "<kod>", "exec"), ortam)
            df = ortam["df"]
    except Exception as e:  # noqa: BLE001 – kod hatası agent'a raporlanır
        return {"durum": "KOD_HATASI", "hata": f"{type(e).__name__}: {e}",
                "iz": traceback.format_exc(limit=3)[-1500:], "dosya_degismedi": True,
                "kod_ciktisi": cikti.getvalue()[-2000:]}
    if korunan_hashler() != korunan_once:
        return {"durum": "HATA", "hata": "KORUNAN VERİ DEĞİŞTİ – çalıştırma geçersiz, Burak'a bildir"}
    if not isinstance(df, pd.DataFrame):
        return {"durum": "HATA", "hata": "kod sonunda df DataFrame değil; dosya değişmedi"}
    df = df.astype(str).replace({"nan": "", "None": "", "<NA>": ""}) if len(df) else df
    kayitlar, uyarilar = fark(once, df, islem, gerekce, onayli)
    if kayitlar is None:
        return {"durum": "HATA", "hata": uyarilar[0], "dosya_degismedi": True}
    if refleksiyon_acik() and not onizleme:
        anlik_goruntu(klasor)
    csv_yaz(df, klasor / "temiz.csv")
    with open(klasor / "degisiklik_gunlugu.jsonl", "a", encoding="utf-8", newline="\n") as f:
        for k in kayitlar:
            f.write(json.dumps(k, ensure_ascii=False) + "\n")
    with open(klasor / "kod_kaydi.jsonl", "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"tur": tur, "islem": islem, "gerekce": gerekce, "onayli_mi": onayli,
                            "degisiklik": len(kayitlar), "kod": kod, "onizleme_id": onizleme_id, "denetim": denetim}, ensure_ascii=False) + "\n")
    sutun_ozet = {}
    for k in kayitlar:
        sutun_ozet[k["sutun"] or "satir_silme"] = sutun_ozet.get(k["sutun"] or "satir_silme", 0) + 1
    return {"durum": "TAMAM", "tur": tur, "okunan": kaynak.name, "yazilan": "temiz.csv",
            "once": {"satir": len(once), "sutun": list(once.columns)},
            "sonra": {"satir": len(df), "sutun": list(df.columns)},
            "degisen_hucre_ve_silinen_satir": len(kayitlar), "ozet": sutun_ozet, "uyarilar": uyarilar,
            "ornek_degisiklikler": kayitlar[:8], "kod_ciktisi": cikti.getvalue()[-2000:]}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--klasor", required=True)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--kod")
    g.add_argument("--kod_dosyasi")
    ap.add_argument("--tur", type=int, required=True, help="döngü turu (1..8)")
    ap.add_argument("--islem", required=True, help="duzelt | sil | birlestir | diger")
    ap.add_argument("--gerekce", required=True)
    ap.add_argument("--onayli", action="store_true", help="yalnız insan_onayi_iste EVET dönmüşse")
    ap.add_argument("--onizleme_id", help="kuru_calistir.py çıktısındaki kimlik (V2)")
    ap.add_argument("--denetim", help="önizleme listesinin denetim sonucu (V2)")
    a = ap.parse_args()
    kod = a.kod
    if a.kod_dosyasi:
        ok, neden = guvenli_mi(a.kod_dosyasi)
        if not ok or not Path(a.kod_dosyasi).is_file():
            hata(neden or f"kod dosyası yok: {a.kod_dosyasi}")
        kod = Path(a.kod_dosyasi).read_text(encoding="utf-8")
    sonuc = calistir(a.klasor, kod, a.tur, a.islem, a.gerekce, a.onayli, a.onizleme_id, a.denetim)
    yaz_json(sonuc)
    if sonuc["durum"] != "TAMAM":
        raise SystemExit(1)
