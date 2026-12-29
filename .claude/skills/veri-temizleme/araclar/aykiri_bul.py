"""İstatistiksel aykırı değer (UnitPrice). Önce ürün koduna göre (aynı StockCode en az 3 kez geçiyorsa,
grup medyanının 10 katı / onda biri), yoksa tüm dosyada log-ölçekte robust z (medyan + MAD).

Kullanım: python aykiri_bul.py --dosya <csv> [--z 3.5]
Aykırı değerler yalnız İŞARETLENİR; değiştirme/silme onay gerektirir. Dosyayı DEĞİŞTİRMEZ.
"""
import argparse
import math

from _ortak import csv_oku, girdi_kontrol, sayi, yaz_json


def calistir(dosya, z=3.5, kat=10.0):
    girdi_kontrol(dosya)
    df = csv_oku(dosya)
    if "UnitPrice" not in df:
        return {"durum": "HATA", "hata": "UnitPrice sütunu yok"}
    df = df.assign(_p=df["UnitPrice"].map(sayi))
    gecerli = df[df["_p"].notna() & (df["_p"] > 0)]
    if len(gecerli) < 5:
        return {"durum": "TAMAM", "aykiri_sayisi": 0, "aykirilar": [], "not": "yeterli geçerli fiyat yok"}
    loglar = gecerli["_p"].map(math.log)
    med = float(loglar.median())
    mad = float((loglar - med).abs().median()) or 1e-9
    aykirilar = []
    grup_medyan = gecerli.groupby("StockCode")["_p"].agg(["median", "count"]) if "StockCode" in df else None
    for sid, kod, p in zip(gecerli["satir_id"], gecerli.get("StockCode", [None] * len(gecerli)), gecerli["_p"]):
        neden = None
        if grup_medyan is not None and kod in grup_medyan.index and grup_medyan.loc[kod, "count"] >= 3:
            m = float(grup_medyan.loc[kod, "median"])
            if p >= kat * m or p <= m / kat:
                neden = f"ürün kodu medyanı {m:.2f}, değer {p:.2f}"
        if neden is None:
            rz = 0.6745 * (math.log(p) - med) / mad
            if abs(rz) > z:
                neden = f"log-ölçek robust z = {rz:.2f} (eşik {z})"
        if neden:
            aykirilar.append({"satir_id": sid, "sutun": "UnitPrice", "deger": p, "neden": neden,
                              "onay_gerekir": True, "oneri": "işaretle (değiştirme yok)"})
    return {"durum": "TAMAM", "dosya": str(dosya), "yontem": "urun_kodu_medyani + log_robust_z",
            "z_esigi": z, "genel_medyan": round(math.exp(med), 4), "aykiri_sayisi": len(aykirilar),
            "aykirilar": aykirilar}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dosya", required=True)
    ap.add_argument("--z", type=float, default=3.5)
    a = ap.parse_args()
    yaz_json(calistir(a.dosya, a.z))
