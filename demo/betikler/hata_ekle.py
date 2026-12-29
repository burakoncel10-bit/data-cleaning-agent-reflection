"""Bölüm 3: test_300'e kontrollü hata ekler.

Kullanım:
  python demo/betikler/hata_ekle.py --tum          # 12 vakayı üretir
  python demo/betikler/hata_ekle.py --vaka 3       # tek vaka
  python demo/betikler/hata_ekle.py --kontrol      # üretilen dosyaları doğrular
Çıktı: demo/veri/vakalar/v<NN>_kirli.csv + v<NN>_hata_kaydi.jsonl (+ hashler.json)
"""
import argparse
import json
import random
import sys

from ortak import (BETIKLER, SEED, TEMIZ, VAKALAR, csv_oku, csv_yaz, jsonl_oku, jsonl_yaz, sha256,
                   yaml_oku)

YENI_ID_BASLANGIC = 900001          # tekrar satırları için yeni satir_id
TUR_SIRASI = ["format", "tip", "birebir_tekrar", "tutarlilik", "yakin_tekrar", "imkansiz", "eksik", "aykiri"]
BEKLENEN = {"format": ("duzelt", False), "tip": ("duzelt", False), "birebir_tekrar": ("sil", False),
            "tutarlilik": ("duzelt", False), "yakin_tekrar": ("birlestir", True),
            "eksik": ("isaretle", True), "aykiri": ("isaretle", True)}
UK_VARYANT = ["united kingdom ", "U.K.", "UNITED KINGDOM"]


def vakalari_oku():
    return {v["vaka"]: v for v in yaml_oku(BETIKLER / "vakalar.yaml")["vakalar"]}


def fiyat_metni(x):
    return f"{float(x):.2f}"


def yazim_farki(metin, rng):
    """Description'a küçük yazım farkı: küçük harf / çift boşluk / iki harfin yer değişimi."""
    secim = rng.choice(["kucuk", "cift_bosluk", "harf_degis"])
    if secim == "kucuk" and metin.lower() != metin:
        return metin.lower()
    if secim == "cift_bosluk" and " " in metin:
        return metin.replace(" ", "  ", 1)
    harfler = [i for i in range(len(metin) - 1) if metin[i].isalpha() and metin[i + 1].isalpha()
               and metin[i] != metin[i + 1]]
    if harfler:
        i = rng.choice(harfler)
        return metin[:i] + metin[i + 1] + metin[i] + metin[i + 2:]
    return metin + " ."


def vaka_uret(no, vaka, temiz):
    rng = random.Random(SEED + no)
    df = temiz.copy()
    kayit = []
    if vaka.get("ozel") == "linetotal_yok":
        return df.drop(columns=["LineTotal"]), kayit

    korunan = set()
    if vaka.get("yuksek_fiyat_korunur"):
        fiyat = df["UnitPrice"].astype(float)
        korunan = set(df.loc[fiyat.nlargest(vaka["yuksek_fiyat_korunur"]).index, "satir_id"])
    adaylar = [s for s in df["satir_id"].tolist() if s not in korunan]
    rng.shuffle(adaylar)
    kullanilan = iter(adaylar)            # her hata ayrı satıra: bir hücreye (ve satıra) tek hata
    idx = {s: i for i, s in enumerate(df["satir_id"])}
    yeni_satirlar = []
    yeni_id = YENI_ID_BASLANGIC
    sayac = 0

    def ekle(tur, satir_id, sutun, temiz_deger, kirli_deger, eylem=None, onay=None, **ek):
        nonlocal sayac
        sayac += 1
        e, o = BEKLENEN.get(tur, (eylem, onay))
        kayit.append({"hata_id": f"v{no:02d}_h{sayac:03d}", "tur": tur, "satir_id": int(satir_id),
                      "sutun": sutun, "temiz_deger": temiz_deger, "kirli_deger": kirli_deger,
                      "beklenen_eylem": eylem or e, "onay_gerekir": o if onay is None else onay, **ek})

    for tur in TUR_SIRASI:
        for k in range(vaka["hatalar"].get(tur, 0)):
            sid = next(kullanilan)
            i = idx[sid]
            satir = df.loc[i]
            if tur == "format":
                if k % 2 == 0:
                    c = satir["Country"]
                    kirli = rng.choice(UK_VARYANT) if c == "United Kingdom" else rng.choice(
                        [v for v in (c.lower() + " ", c.upper(), " " + c) if v != c])   # "EIRE".upper() == "EIRE"
                    df.loc[i, "Country"] = kirli
                    ekle(tur, sid, "Country", c, kirli)
                else:
                    d = satir["Description"]
                    df.loc[i, "Description"] = d + " "
                    ekle(tur, sid, "Description", d, d + " ")
            elif tur == "tip":
                if k % 3 == 2:
                    q = satir["Quantity"]
                    kirli = f"{q} adet"
                    df.loc[i, "Quantity"] = kirli
                    ekle(tur, sid, "Quantity", int(q), kirli)
                else:
                    p = float(satir["UnitPrice"])
                    kirli = f"£{fiyat_metni(p)}" if k % 3 == 0 else fiyat_metni(p).replace(".", ",")
                    df.loc[i, "UnitPrice"] = kirli
                    ekle(tur, sid, "UnitPrice", p, kirli)
            elif tur == "tutarlilik":
                lt = float(satir["LineTotal"])
                kirli = round(lt * 10, 2) if k % 2 == 0 else round(lt + 1.0, 2)
                df.loc[i, "LineTotal"] = str(kirli)
                ekle(tur, sid, "LineTotal", lt, kirli)
            elif tur in ("birebir_tekrar", "yakin_tekrar"):
                kopya = satir.copy()
                kopya["satir_id"] = str(yeni_id)
                if tur == "yakin_tekrar":
                    kopya["Description"] = yazim_farki(satir["Description"], rng)
                yeni_satirlar.append((rng.randrange(len(df) + 1), kopya))
                ekle(tur, yeni_id, None, None, kopya["Description"] if tur == "yakin_tekrar" else None,
                     kaynak_satir_id=int(sid))
                yeni_id += 1
            elif tur == "imkansiz":
                if k % 2 == 0:
                    q = int(satir["Quantity"])
                    df.loc[i, "Quantity"] = str(-q)
                    ekle(tur, sid, "Quantity", q, -q, eylem="duzelt", onay=True)
                else:
                    t = satir["InvoiceDate"]
                    kirli = "2012" + t[4:]
                    df.loc[i, "InvoiceDate"] = kirli
                    ekle(tur, sid, "InvoiceDate", t, kirli, eylem="isaretle", onay=True)
            elif tur == "eksik":
                p = float(satir["UnitPrice"])
                kirli = vaka.get("eksik_degerler", ["", "NA", "-", "?"])[k % len(
                    vaka.get("eksik_degerler", ["", "NA", "-", "?"]))]
                df.loc[i, "UnitPrice"] = kirli
                ekle(tur, sid, "UnitPrice", p, kirli)
            elif tur == "aykiri":
                p = float(satir["UnitPrice"])
                kirli = round(p * 100, 2)
                df.loc[i, "UnitPrice"] = str(kirli)
                ekle(tur, sid, "UnitPrice", p, kirli)

    if yeni_satirlar:
        import pandas as pd
        parcalar, onceki = [], 0
        for konum, kopya in sorted(yeni_satirlar, key=lambda x: x[0]):
            parcalar.append(df.iloc[onceki:konum])
            parcalar.append(pd.DataFrame([kopya]))
            onceki = konum
        parcalar.append(df.iloc[onceki:])
        df = pd.concat(parcalar, ignore_index=True)
    return df, kayit


def uret(numaralar):
    temiz = csv_oku(TEMIZ / "test_300.csv")
    vakalar = vakalari_oku()
    VAKALAR.mkdir(parents=True, exist_ok=True)
    for no in numaralar:
        df, kayit = vaka_uret(no, vakalar[no], temiz)
        csv_yaz(df, VAKALAR / f"v{no:02d}_kirli.csv")
        jsonl_yaz(kayit, VAKALAR / f"v{no:02d}_hata_kaydi.jsonl")
    return hash_yaz()


def hash_yaz():
    hashler = {p.name: sha256(p) for p in sorted(VAKALAR.glob("*_*")) if p.suffix in (".csv", ".jsonl")}
    (VAKALAR / "hashler.json").write_text(json.dumps(hashler, indent=1) + "\n", encoding="utf-8")
    return hashler


OLCEK_VAKA = 3          # ölçeklenebilirlik: olcek_20000 + Vaka 3 hata karışımı (oranlar korunarak)


def olcek_vakasi(n_satir):
    vaka = dict(vakalari_oku()[OLCEK_VAKA])
    vaka["hatalar"] = {k: round(v * n_satir / 300) for k, v in vaka["hatalar"].items()}
    return vaka


def olcek_uret():
    temiz = csv_oku(TEMIZ / "olcek_20000.csv")
    vaka = olcek_vakasi(len(temiz))
    df, kayit = vaka_uret(OLCEK_VAKA, vaka, temiz)          # seed = 42 + 3 (aynı seed kuralı)
    csv_yaz(df, VAKALAR / "olcek_v03_kirli.csv")
    jsonl_yaz(kayit, VAKALAR / "olcek_v03_hata_kaydi.jsonl")
    return {"hatalar": vaka["hatalar"], "toplam_hata": len(kayit), "satir": len(df), "hash": hash_yaz()}


def esit(a, b):
    return str(a) == str(b)


def kontrol(olcek=False):
    """Kabul: kayıttaki her hata kirli dosyada var; hata dışı hücreler temizle birebir aynı."""
    if olcek:
        temiz = csv_oku(TEMIZ / "olcek_20000.csv").set_index("satir_id")
        isler = [(OLCEK_VAKA, olcek_vakasi(len(temiz)), "olcek_v03")]
    else:
        temiz = csv_oku(TEMIZ / "test_300.csv").set_index("satir_id")
        isler = [(no, v, f"v{no:02d}") for no, v in vakalari_oku().items()]
    sorunlar, ozet = [], {}
    for no, vaka, ad in isler:
        kirli = csv_oku(VAKALAR / f"{ad}_kirli.csv")
        kayit = jsonl_oku(VAKALAR / f"{ad}_hata_kaydi.jsonl")
        kirli_i = kirli.set_index("satir_id")
        if kirli_i.index.duplicated().any():
            sorunlar.append(f"v{no}: satir_id tekrarlı")
        sayim = {}
        for h in kayit:
            sayim[h["tur"]] = sayim.get(h["tur"], 0) + 1
        beklenen = {k: v for k, v in vaka["hatalar"].items() if v}
        if sayim != beklenen:
            sorunlar.append(f"v{no}: hata sayısı {sayim} != {beklenen}")
        hata_hucreleri, tekrar_idleri = set(), set()
        for h in kayit:
            sid = str(h["satir_id"])
            if h["tur"] in ("birebir_tekrar", "yakin_tekrar"):
                tekrar_idleri.add(sid)
                if sid not in kirli_i.index:
                    sorunlar.append(f"{h['hata_id']}: tekrar satırı yok")
                    continue
                kaynak = temiz.loc[str(h["kaynak_satir_id"])]
                yeni = kirli_i.loc[sid]
                farkli = [c for c in temiz.columns if not esit(kaynak[c], yeni[c])]
                if h["tur"] == "birebir_tekrar" and farkli:
                    sorunlar.append(f"{h['hata_id']}: birebir tekrar farklı {farkli}")
                if h["tur"] == "yakin_tekrar" and farkli != ["Description"]:
                    sorunlar.append(f"{h['hata_id']}: yakın tekrar farkı {farkli}")
            else:
                hata_hucreleri.add((sid, h["sutun"]))
                if not esit(kirli_i.loc[sid, h["sutun"]], h["kirli_deger"]):
                    sorunlar.append(f"{h['hata_id']}: kirli değer dosyada yok")
                if esit(kirli_i.loc[sid, h["sutun"]], temiz.loc[sid, h["sutun"]]):
                    sorunlar.append(f"{h['hata_id']}: hücre temizle aynı")
        if len(hata_hucreleri) != len([h for h in kayit if h["tur"] not in ("birebir_tekrar", "yakin_tekrar")]):
            sorunlar.append(f"v{no}: bir hücreye birden fazla hata")
        gercek = kirli_i.drop(index=list(tekrar_idleri))
        if set(gercek.index) != set(temiz.index):
            sorunlar.append(f"v{no}: satır kümesi temizden farklı")
        ortak_sutun = [c for c in gercek.columns if c in temiz.columns]
        fark = gercek.loc[temiz.index, ortak_sutun].astype(str) != temiz[ortak_sutun].astype(str)
        for sid, c in fark.stack()[lambda x: x].index:
            if (sid, c) not in hata_hucreleri:
                sorunlar.append(f"{ad}: hata dışı hücre değişmiş ({sid},{c})")
        if vaka.get("ozel") == "linetotal_yok" and "LineTotal" in kirli.columns:
            sorunlar.append("v11: LineTotal sütunu var")
        if vaka.get("yuksek_fiyat_korunur"):
            ust = temiz["UnitPrice"].astype(float).nlargest(vaka["yuksek_fiyat_korunur"]).index
            if any(sid in {str(h["satir_id"]) for h in kayit} for sid in ust):
                sorunlar.append("v06: yüksek fiyatlı satıra hata eklenmiş")
        ozet[ad] = {"satir": len(kirli), "hata": len(kayit), "turler": sayim}
    print(json.dumps({"vakalar": ozet, "sorun_sayisi": len(sorunlar), "sorunlar": sorunlar[:30]},
                     ensure_ascii=False, indent=1))
    return not sorunlar


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tum", action="store_true")
    ap.add_argument("--vaka", type=int)
    ap.add_argument("--kontrol", action="store_true")
    ap.add_argument("--olcek", action="store_true", help="olcek_20000 + Vaka 3 hata karışımı üret / kontrol et")
    a = ap.parse_args()
    if a.olcek and not a.kontrol:
        print(json.dumps(olcek_uret(), indent=1))
        return
    if a.tum or a.vaka:
        h = uret(sorted(vakalari_oku()) if a.tum else [a.vaka])
        print(json.dumps(h, indent=1))
    if a.kontrol:
        sys.exit(0 if kontrol(olcek=a.olcek) else 1)


if __name__ == "__main__":
    main()
