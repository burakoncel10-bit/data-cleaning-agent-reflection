"""Biçim kontrolü: ülke adları (ülke listesine göre), baş/son boşluk, büyük-küçük harf.

Kullanım: python format_kontrol.py --dosya <csv>
Her bulgu için önerilen düzeltme döner; dosyayı DEĞİŞTİRMEZ.
"""
import argparse
import re

from _ortak import csv_oku, eksik_mi, girdi_kontrol, ulkeler, yaz_json

TAKMA_ADLAR = {"uk": "United Kingdom", "u.k.": "United Kingdom", "great britain": "United Kingdom",
               "england": "United Kingdom", "ireland": "EIRE", "usa": "USA", "u.s.a.": "USA"}
METIN_SUTUNLARI = ["InvoiceNo", "StockCode", "Description", "Country"]


def anahtar(metin):
    return re.sub(r"\s+", " ", str(metin)).strip().casefold()


def calistir(dosya):
    girdi_kontrol(dosya)
    df = csv_oku(dosya)
    liste = ulkeler()
    normal = {anahtar(u): u for u in liste}
    bulgular = []
    if "Country" in df:
        for sid, deger in zip(df["satir_id"], df["Country"]):
            if deger in liste or eksik_mi(deger):
                continue
            k = anahtar(deger)
            oneri = normal.get(k) or TAKMA_ADLAR.get(k) or normal.get(k.replace(".", ""))
            bulgular.append({"satir_id": sid, "sutun": "Country", "deger": deger,
                             "sorun": "ulke_bicimi", "oneri": oneri,
                             "not": None if oneri else "listede eşleşme yok – elle incele"})
    for c in METIN_SUTUNLARI:
        if c not in df or c == "Country":
            continue
        for sid, deger in zip(df["satir_id"], df[c]):
            if not eksik_mi(deger) and deger != deger.strip():
                bulgular.append({"satir_id": sid, "sutun": c, "deger": deger,
                                 "sorun": "bas_son_bosluk", "oneri": deger.strip()})
    ozet = {}
    for b in bulgular:
        ozet[f"{b['sutun']}:{b['sorun']}"] = ozet.get(f"{b['sutun']}:{b['sorun']}", 0) + 1
    return {"durum": "TAMAM", "dosya": str(dosya), "bulgu_sayisi": len(bulgular), "ozet": ozet,
            "bulgular": bulgular}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dosya", required=True)
    yaz_json(calistir(ap.parse_args().dosya))
