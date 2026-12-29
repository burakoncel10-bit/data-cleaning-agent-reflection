"""İnsan onayı. Her istek ve karar <klasor>/onay_istekleri.jsonl'a yazılır.

Modlar (--mod veya ONAY_MODU ortam değişkeni; varsayılan rehber):
  rehber : karar onay_rehberi.yaml'dan otomatik verilir (onay SİMÜLE edilir), tek çağrıda loglanır.
  gercek : istek kaydedilir ve {"durum": "BEKLIYOR", "istek_id": ...} döner. Bu araç klavyeden OKUMAZ.
           Agent soruyu sohbette kullanıcıya sorar; cevaptan sonra aracı
           --karar evet|hayir --istek_id <id> ile tekrar çağırır ve karar loglanır.
           Karar gelmeden onay gerektiren işlem YAPILMAZ.

İstek:  python insan_onayi_iste.py --klasor <run_dir> --tur <tur> --istek "<açıklama>" [--satirlar 12,15]
Karar:  python insan_onayi_iste.py --klasor <run_dir> --istek_id <id> --karar evet|hayir
Türler: yakin_tekrar_birlestirme, negatif_adet_duzeltme, satir_silme, eksik_doldurma,
        aykiri_degistirme, imkansiz_deger_degistirme, diger
"""
import argparse
import json
import os
from datetime import datetime
from pathlib import Path

import yaml

from _ortak import CALISMA_ALANI, SKILL_KLASORU, guvenli_mi, yaz_json

TURLER = ["yakin_tekrar_birlestirme", "negatif_adet_duzeltme", "satir_silme", "eksik_doldurma",
          "aykiri_degistirme", "imkansiz_deger_degistirme", "diger"]


def zaman():
    return datetime.now().isoformat(timespec="seconds")


def kayitlar(dosya):
    if not dosya.is_file():
        return []
    return [json.loads(s) for s in dosya.read_text(encoding="utf-8").splitlines() if s.strip()]


def ekle(dosya, kayit):
    with open(dosya, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(kayit, ensure_ascii=False) + "\n")


def rehber_karari(tur):
    rehber = yaml.safe_load((SKILL_KLASORU / "onay_rehberi.yaml").read_text(encoding="utf-8"))
    kural = rehber["kurallar"].get(tur, rehber["varsayilan"])
    return kural["karar"], kural.get("aciklama", "")


def klasor_kontrol(klasor):
    k = Path(klasor).resolve()
    ok, neden = guvenli_mi(k / "onay_istekleri.jsonl", yazma=True)
    if not ok or CALISMA_ALANI.resolve() not in k.parents or not k.is_dir():
        return None, neden or "klasör demo/calisma_alani/<run_id> olmalı"
    return k / "onay_istekleri.jsonl", ""


def iste(klasor, tur, istek, satirlar=None, mod=None):
    dosya, neden = klasor_kontrol(klasor)
    if dosya is None:
        return {"durum": "HATA", "hata": neden}
    mod = mod or os.environ.get("ONAY_MODU", "rehber")
    if mod not in ("rehber", "gercek"):
        return {"durum": "HATA", "hata": f"bilinmeyen mod: {mod}"}
    if tur not in TURLER:
        return {"durum": "HATA", "hata": f"bilinmeyen tür: {tur}; geçerli: {TURLER}"}
    istek_id = f"onay_{len(kayitlar(dosya)) + 1:03d}"
    kayit = {"istek_id": istek_id, "zaman": zaman(), "olay": "istek", "mod": mod, "tur": tur,
             "istek": istek, "satirlar": satirlar or []}
    if mod == "rehber":
        karar, aciklama = rehber_karari(tur)
        kayit.update(karar=karar, durum="KARARLANDI", karar_kaynagi="onay_rehberi.yaml (simüle onay)",
                     aciklama=aciklama)
        ekle(dosya, kayit)
        return {"durum": "KARARLANDI", "istek_id": istek_id, "karar": karar, "aciklama": aciklama,
                "not": "rehber modu – onay simüle edildi"}
    kayit.update(karar=None, durum="BEKLIYOR")
    ekle(dosya, kayit)
    return {"durum": "BEKLIYOR", "istek_id": istek_id,
            "talimat": "Bu isteği sohbette kullanıcıya sor. Cevaptan sonra aracı "
                       f"--istek_id {istek_id} --karar evet|hayir ile çağır. Karar gelmeden işlemi yapma."}


def karar_ver(klasor, istek_id, karar):
    dosya, neden = klasor_kontrol(klasor)
    if dosya is None:
        return {"durum": "HATA", "hata": neden}
    if karar not in ("evet", "hayir"):
        return {"durum": "HATA", "hata": "karar evet veya hayir olmalı"}
    gecmis = kayitlar(dosya)
    istekler = [k for k in gecmis if k.get("istek_id") == istek_id and k.get("olay") == "istek"]
    if not istekler:
        return {"durum": "HATA", "hata": f"bilinmeyen istek_id: {istek_id}"}
    if istekler[0]["mod"] != "gercek":
        return {"durum": "HATA", "hata": "bu istek rehber modunda zaten kararlandı"}
    if any(k.get("istek_id") == istek_id and k.get("olay") == "karar" for k in gecmis):
        return {"durum": "HATA", "hata": f"{istek_id} için karar zaten verildi"}
    k = {"istek_id": istek_id, "zaman": zaman(), "olay": "karar", "mod": "gercek", "tur": istekler[0]["tur"],
         "satirlar": istekler[0]["satirlar"], "karar": "EVET" if karar == "evet" else "HAYIR",
         "durum": "KARARLANDI", "karar_kaynagi": "kullanıcı (sohbette)"}
    ekle(dosya, k)
    return {"durum": "KARARLANDI", "istek_id": istek_id, "karar": k["karar"]}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--klasor", required=True)
    ap.add_argument("--mod", choices=["rehber", "gercek"])
    ap.add_argument("--tur", choices=TURLER)
    ap.add_argument("--istek")
    ap.add_argument("--satirlar", help="virgülle satir_id listesi")
    ap.add_argument("--istek_id")
    ap.add_argument("--karar", choices=["evet", "hayir"])
    a = ap.parse_args()
    if a.karar or a.istek_id:
        if not (a.karar and a.istek_id):
            sonuc = {"durum": "HATA", "hata": "--karar ve --istek_id birlikte verilmeli"}
        else:
            sonuc = karar_ver(a.klasor, a.istek_id, a.karar)
    elif a.tur and a.istek:
        satirlar = [s.strip() for s in a.satirlar.split(",") if s.strip()] if a.satirlar else []
        sonuc = iste(a.klasor, a.tur, a.istek, satirlar, a.mod)
    else:
        sonuc = {"durum": "HATA", "hata": "istek için --tur ve --istek; karar için --istek_id ve --karar gerekli"}
    yaz_json(sonuc)
    if sonuc["durum"] == "HATA":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
