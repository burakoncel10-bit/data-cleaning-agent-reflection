"""İş kuralı kontrolü: imkânsız değerler, LineTotal tutarlılığı, InvoiceNo/StockCode biçimi, tarih aralığı,
eksik/tip sorunları. Her ihlal için öneri ve onay gerekip gerekmediği döner. Dosyayı DEĞİŞTİRMEZ.

Kullanım: python kural_kontrol.py --dosya <csv>
Zorunlu sütunlardan biri yoksa HATA döner (çıkış kodu 2).
"""
import argparse
import re

from _ortak import (SUTUNLAR, TOLERANS, csv_oku, eksik_mi, girdi_kontrol, hata, kural_ihlalleri, sayi,
                    tam_sayi, ulkeler, yaz_json)


def tip_onerisi(sutun, deger):
    """'£2.55' -> 2.55, '2,55' -> 2.55, '6 adet' -> 6. Emin değilse None."""
    m = str(deger).strip().replace("£", "").replace("$", "").replace("€", "").strip()
    m = re.sub(r"\s*(adet|pcs|pc|units?)$", "", m, flags=re.I)
    if re.fullmatch(r"-?\d+,\d+", m):
        m = m.replace(",", ".")
    x = sayi(m)
    if x is None:
        return None
    if sutun == "Quantity":
        return int(x) if x == int(x) else None
    return round(x, 2)


def calistir(dosya):
    girdi_kontrol(dosya)
    df = csv_oku(dosya)
    eksik_sutun = [c for c in SUTUNLAR if c not in df.columns]
    if eksik_sutun:
        return {"durum": "HATA", "hata": f"zorunlu sütun eksik: {', '.join(eksik_sutun)} – kural kontrolü "
                f"yapılamadı; eksik sütun uydurulmamalı, durum raporlanmalı", "dosya": str(dosya)}
    liste = ulkeler()
    ihlaller = []
    for satir in df.to_dict("records"):
        for sutun, sorun in kural_ihlalleri(satir, liste):
            deger = satir[sutun]
            kayit = {"satir_id": satir["satir_id"], "sutun": sutun, "deger": deger, "sorun": sorun,
                     "oneri": None, "onay_gerekir": False}
            if sorun == "tip":
                kayit["oneri"] = tip_onerisi(sutun, deger)
            elif sorun == "eksik":
                kayit.update(onay_gerekir=True, oneri="işaretle (doldurma yok)")
            elif sorun == "imkansiz_negatif_veya_sifir":
                q = tam_sayi(deger)
                kayit.update({"onay_gerekir": True, "oneri": abs(q) if q else None,
                              "not": "negatif adeti pozitife çevirmek onay gerektirir"})
            elif sorun.startswith("imkansiz"):
                kayit.update(onay_gerekir=True, oneri="işaretle")
            elif sorun == "tutarsiz":
                q, p = tam_sayi(satir["Quantity"]), sayi(satir["UnitPrice"])
                kayit["oneri"] = round(q * p, 2)
            elif sorun == "bicim_bosluk":
                kayit["oneri"] = deger.strip()
            ihlaller.append(kayit)
    # LineTotal'ı başka bir sorunu olan satırda (eksik/tip/imkânsız fiyat-adet) yeniden hesaplamak güvenli değil
    sorunlu = {(k["satir_id"]) for k in ihlaller if k["sutun"] in ("Quantity", "UnitPrice")}
    for k in ihlaller:
        if k["sutun"] == "LineTotal" and k["sorun"] == "tutarsiz" and k["satir_id"] in sorunlu:
            k["oneri"] = None
            k["not"] = "Quantity/UnitPrice sorunlu – önce onları çöz; LineTotal'ı şimdi değiştirme"
    ozet = {}
    for k in ihlaller:
        ozet[f"{k['sutun']}:{k['sorun']}"] = ozet.get(f"{k['sutun']}:{k['sorun']}", 0) + 1
    return {"durum": "TAMAM", "dosya": str(dosya), "ihlal_sayisi": len(ihlaller), "ozet": ozet,
            "tolerans_linetotal": TOLERANS, "ihlaller": ihlaller}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dosya", required=True)
    sonuc = calistir(ap.parse_args().dosya)
    yaz_json(sonuc)
    if sonuc["durum"] == "HATA":
        raise SystemExit(2)
