"""Profil: sütun tipleri, eksik oranı (gizli eksik dahil), benzersiz sayısı, min/max, örnek değerler.

Kullanım: python profil_cikar.py --dosya <csv>
"""
import argparse

from _ortak import GIZLI_EKSIK, SAYISAL, csv_oku, eksik_mi, girdi_kontrol, sayi, yaz_json


def calistir(dosya):
    girdi_kontrol(dosya)
    df = csv_oku(dosya)
    sutunlar = {}
    for c in df.columns:
        s = df[c]
        eksik = s[s.map(eksik_mi)]
        gizli = eksik[eksik.str.strip() != ""].str.strip().value_counts().to_dict()
        bilgi = {"eksik_sayisi": int(len(eksik)), "eksik_orani": round(len(eksik) / max(len(df), 1), 4),
                 "gizli_eksik_degerleri": gizli, "bos_metin": int((s.str.strip() == "").sum()),
                 "benzersiz": int(s.nunique()), "ornek": s.drop_duplicates().head(5).tolist()}
        sayilar = s.map(sayi)
        sayisal_oran = float(sayilar.notna().sum()) / max(len(s) - len(eksik), 1)
        if c in SAYISAL or sayisal_oran > 0.95:
            gecerli = sayilar.dropna()
            bilgi.update({"tip_tahmini": "sayisal", "sayiya_cevrilemeyen": int(
                len(s) - len(eksik) - len(gecerli)),
                "cevrilemeyen_ornek": s[sayilar.isna() & ~s.map(eksik_mi)].head(5).tolist()})
            if len(gecerli):
                bilgi.update({"min": float(gecerli.min()), "max": float(gecerli.max()),
                              "medyan": float(gecerli.median()), "negatif_sayisi": int((gecerli < 0).sum())})
        else:
            bilgi["tip_tahmini"] = "metin"
            bilgi["bas_son_bosluklu"] = int((s != s.str.strip()).sum())
        sutunlar[c] = bilgi
    return {"durum": "TAMAM", "dosya": str(dosya), "satir": int(len(df)), "sutun": list(df.columns),
            "satir_id_benzersiz": bool("satir_id" in df and df["satir_id"].is_unique),
            "gizli_eksik_tanimi": sorted(GIZLI_EKSIK), "sutunlar": sutunlar}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dosya", required=True)
    yaz_json(calistir(ap.parse_args().dosya))
