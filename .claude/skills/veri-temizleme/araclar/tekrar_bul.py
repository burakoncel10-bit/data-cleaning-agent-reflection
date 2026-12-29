"""Tekrar bulma: birebir tekrar (satir_id hariç tüm sütunlar aynı) ve yakın tekrar
(Description dışındaki sütunlar aynı, Description benzerliği >= eşik).

Kullanım: python tekrar_bul.py --dosya <csv> [--esik 0.85]
Her grupta en küçük satir_id 'kaynak' kabul edilir; diğerleri 'tekrar'. Dosyayı DEĞİŞTİRMEZ.
"""
import argparse
import difflib
import re

from _ortak import csv_oku, girdi_kontrol, yaz_json


def norm(metin):
    return re.sub(r"\s+", " ", str(metin)).strip().casefold()


def calistir(dosya, esik=0.85):
    girdi_kontrol(dosya)
    df = csv_oku(dosya)
    if "satir_id" not in df:
        return {"durum": "HATA", "hata": "satir_id sütunu yok"}
    df = df.assign(_id=df["satir_id"].astype(int)).sort_values("_id")
    veri = [c for c in df.columns if c not in ("satir_id", "_id")]
    birebir = []
    for _, grup in df.groupby(veri, sort=False, dropna=False):
        if len(grup) > 1:
            ids = grup["_id"].tolist()
            birebir.append({"kaynak_satir_id": ids[0], "tekrar_satir_idleri": ids[1:]})
    birebir_tekrar = {i for g in birebir for i in g["tekrar_satir_idleri"]}

    yakin = []
    anahtar = [c for c in veri if c != "Description"]
    kalan = df[~df["_id"].isin(birebir_tekrar)]
    if "Description" in df:
        for _, grup in kalan.groupby(anahtar, sort=False, dropna=False):
            if len(grup) < 2:
                continue
            satirlar = list(zip(grup["_id"], grup["Description"]))
            kaynak_id, kaynak_d = satirlar[0]
            for sid, d in satirlar[1:]:
                oran = difflib.SequenceMatcher(None, norm(kaynak_d), norm(d)).ratio()
                if oran >= esik:
                    yakin.append({"kaynak_satir_id": kaynak_id, "tekrar_satir_id": sid,
                                  "kaynak_description": kaynak_d, "tekrar_description": d,
                                  "benzerlik": round(oran, 3)})
    return {"durum": "TAMAM", "dosya": str(dosya), "esik": esik,
            "birebir_grup_sayisi": len(birebir), "birebir_tekrar_satir_sayisi": len(birebir_tekrar),
            "yakin_tekrar_sayisi": len(yakin), "birebir": birebir, "yakin": yakin,
            "not": "birebir tekrar silme onaysız; yakın tekrar birleştirme ONAY gerektirir"}


if __name__ == "__main__":
    import os
    if os.environ.get("BOZUK_ARAC") == "tekrar_bul":
        from _ortak import hata as _h
        _h("tekrar_bul: iç hata (servis yanıt vermiyor)")
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dosya", required=True)
    ap.add_argument("--esik", type=float, default=0.85)
    a = ap.parse_args()
    yaz_json(calistir(a.dosya, a.esik))
