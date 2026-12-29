"""Araçların ortak yardımcıları: iş kuralları, değer ayrıştırma, CSV okuma, güvenli yol kontrolü.

Kurallar GOREV.md ile aynıdır. Sayılar burada hesaplanır; LLM saymaz.
"""
import json
import math
import re
import sys
from pathlib import Path

for _akis in (sys.stdout, sys.stderr):
    try:
        _akis.reconfigure(encoding="utf-8")  # Windows konsolu cp1254 olabilir
    except (AttributeError, ValueError):
        pass

SKILL_KLASORU = Path(__file__).resolve().parents[1]
PROJE = SKILL_KLASORU.parents[2]
CALISMA_ALANI = PROJE / "demo" / "calisma_alani"
KORUNAN = [PROJE / "demo" / "veri"]
ULKE_DOSYASI = SKILL_KLASORU / "ulkeler.json"

SUTUNLAR = ["satir_id", "InvoiceNo", "StockCode", "Description", "Quantity",
            "InvoiceDate", "UnitPrice", "Country", "LineTotal"]
VERI_SUTUNLARI = [s for s in SUTUNLAR if s != "satir_id"]
SAYISAL = ["Quantity", "UnitPrice", "LineTotal"]

GIZLI_EKSIK = {"", "NA", "N/A", "NAN", "NONE", "NULL", "-", "?"}
INVOICE_RE = re.compile(r"^\d{6}$")
STOCK_RE = re.compile(r"^\d{5}[A-Za-z]?$")
TARIH_MIN = "2010-12-01 00:00:00"
TARIH_MAX = "2011-12-09 23:59:59"
TOLERANS = 0.01


def ulkeler():
    return json.loads(ULKE_DOSYASI.read_text(encoding="utf-8"))


def eksik_mi(deger):
    if deger is None:
        return True
    if isinstance(deger, float) and math.isnan(deger):
        return True
    return str(deger).strip().upper() in GIZLI_EKSIK


def sayi(deger):
    """Değeri float'a çevirir; olmazsa None. '£2.55', '2,55' gibi biçimleri ÇEVİRMEZ (tip hatası sayılır)."""
    if eksik_mi(deger):
        return None
    try:
        x = float(str(deger).strip())
    except ValueError:
        return None
    return None if math.isnan(x) or math.isinf(x) else x


def tam_sayi(deger):
    x = sayi(deger)
    if x is None or x != int(x):
        return None
    return int(x)


def tarih(deger):
    """ISO 'YYYY-MM-DD HH:MM:SS' metnini döner; ayrıştırılamazsa None."""
    import pandas as pd
    if eksik_mi(deger):
        return None
    try:
        t = pd.Timestamp(str(deger).strip())
    except (ValueError, TypeError):
        return None
    if pd.isna(t):
        return None
    return t.strftime("%Y-%m-%d %H:%M:%S")


def csv_oku(yol):
    """Tüm sütunları metin olarak okur (pandas 3 tip çıkarımı değerleri değiştirmesin diye)."""
    import pandas as pd
    return pd.read_csv(yol, dtype=str, keep_default_na=False, na_filter=False, encoding="utf-8")


def csv_yaz(df, yol):
    df.to_csv(yol, index=False, lineterminator="\n", encoding="utf-8")


def guvenli_mi(yol, yazma=False):
    """Yolun korunan veri klasöründe olmadığını; yazmada çalışma alanı içinde olduğunu kontrol eder."""
    p = Path(yol).resolve()
    for k in KORUNAN:
        if p == k.resolve() or k.resolve() in p.parents:
            return False, f"korunan klasör: {k.relative_to(PROJE)} (orijinal veriye erişim yasak)"
    if yazma and CALISMA_ALANI.resolve() not in p.parents:
        return False, "yazma yalnız demo/calisma_alani/ altında serbest"
    return True, ""


def girdi_kontrol(yol):
    """Araç girdisini doğrular: var mı, korunan klasörde değil mi."""
    ok, neden = guvenli_mi(yol)
    if not ok:
        hata(neden)
    if not Path(yol).is_file():
        hata(f"dosya bulunamadı: {yol}")


def kural_ihlalleri(satir, ulke_listesi):
    """Tek satırın iş kuralı ihlallerini (sütun, sorun) listesi olarak döner."""
    out = []
    q = satir.get("Quantity", "")
    p = satir.get("UnitPrice", "")
    qi, pf = tam_sayi(q), sayi(p)
    if eksik_mi(q):
        out.append(("Quantity", "eksik"))
    elif qi is None:
        out.append(("Quantity", "tip"))
    elif qi <= 0:
        out.append(("Quantity", "imkansiz_negatif_veya_sifir"))
    if eksik_mi(p):
        out.append(("UnitPrice", "eksik"))
    elif pf is None:
        out.append(("UnitPrice", "tip"))
    elif pf <= 0:
        out.append(("UnitPrice", "imkansiz_sifir_veya_negatif"))
    if "LineTotal" in satir:
        lt = sayi(satir["LineTotal"])
        if lt is None:
            out.append(("LineTotal", "eksik" if eksik_mi(satir["LineTotal"]) else "tip"))
        elif qi is not None and pf is not None and abs(lt - round(qi * pf, 2)) > TOLERANS:
            out.append(("LineTotal", "tutarsiz"))
    t = tarih(satir.get("InvoiceDate", ""))
    if t is None:
        out.append(("InvoiceDate", "eksik" if eksik_mi(satir.get("InvoiceDate", "")) else "tip"))
    elif not (TARIH_MIN <= t <= TARIH_MAX):
        out.append(("InvoiceDate", "imkansiz_aralik_disi"))
    if not INVOICE_RE.match(str(satir.get("InvoiceNo", ""))):
        out.append(("InvoiceNo", "bicim"))
    if not STOCK_RE.match(str(satir.get("StockCode", ""))):
        out.append(("StockCode", "bicim"))
    c = satir.get("Country", "")
    if c not in ulke_listesi:
        out.append(("Country", "eksik" if eksik_mi(c) else "bicim"))
    d = satir.get("Description", "")
    if eksik_mi(d):
        out.append(("Description", "eksik"))
    elif d != d.strip():
        out.append(("Description", "bicim_bosluk"))
    return out


def yaz_json(nesne):
    sys.stdout.write(json.dumps(nesne, ensure_ascii=False, indent=1, default=str) + "\n")


def hata(mesaj, kod=2):
    yaz_json({"durum": "HATA", "hata": mesaj})
    sys.exit(kod)
