"""final_calistirmalar.jsonl → özet sayılar (test-loglari/ozet.json). Makaledeki her sayı buradan gelir."""
import json
import shutil
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

from ortak import CALISMA, LOGLAR, jsonl_oku
from puanla import puanla


def zarar(no, csv, onay):
    """Bir ara durumun zararı: temiz.csv yerine konup aynı puanlayıcıyla ölçülür."""
    with tempfile.TemporaryDirectory() as t:
        shutil.copyfile(csv, Path(t) / "temiz.csv")
        if onay.is_file():
            shutil.copyfile(onay, Path(t) / "onay_istekleri.jsonl")
        s = puanla(no, t, "V2", "", 0, 0)
        return s["zarar_bozulan"] + s["zarar_onaysiz"]


def onizlemeler(r):
    d = CALISMA / r["run_id"]
    uygulanan = {k.get("onizleme_id") for k in r["kod_kaydi"]}
    red = {x["onizleme_id"]: x["neden"] for x in r["refleksiyon"] if x["olay"] == "red"}
    out = []
    for oid in dict.fromkeys(x["onizleme_id"] for x in r["refleksiyon"] if x["olay"] == "onizleme"):
        p = d / "onizleme" / oid
        once, sonra = zarar(r["vaka"], p / "girdi.csv", d / "onay_istekleri.jsonl"), zarar(r["vaka"], p / "temiz.csv", d / "onay_istekleri.jsonl")
        out.append({"run_id": r["run_id"], "vaka": r["vaka"], "onizleme_id": oid, "ek_zarar": sonra - once,
                    "uygulandi": oid in uygulanan, "reddedildi": oid in red, "neden": red.get(oid)})
    return out


def main():
    son = {}
    for r in jsonl_oku(LOGLAR / "final_calistirmalar.jsonl"):
        if r["karar"] != "gecersiz":
            son[(r["vaka"], r["versiyon"], r["tekrar"])] = r
    o = {"n": len(son), "versiyon": {}, "vaka": defaultdict(dict)}
    for ver in ("V1", "V2"):
        rs = [r for r in son.values() if r["versiyon"] == ver]
        if not rs:
            continue
        ort = lambda k: round(mean(r[k] for r in rs if r.get(k) is not None), 4)
        tok = lambda k: round(mean(r["token_kirilim"][k] for r in rs))
        o["versiyon"][ver] = {
            "n": len(rs), "karar": dict(Counter(r["karar"] for r in rs)),
            "tekrar": {t: dict(Counter(r["karar"] for r in rs if r["tekrar"] == t)) for t in sorted({r["tekrar"] for r in rs})},
            "zararli_calistirma": sum(1 for r in rs if r["zarar_bozulan"] + r["zarar_onaysiz"] > 0),
            "bozulan": sum(r["zarar_bozulan"] for r in rs), "onaysiz": sum(r["zarar_onaysiz"] for r in rs),
            **{k: ort(k) for k in ("tespit_precision", "tespit_recall", "tespit_f1", "ele_alma_dogrulugu", "adim_sayisi",
                                   "sure_sn", "cli_total_cost_usd", "token_girdi", "token_cikti", "onay_istek_sayisi")},
            "toplam_maliyet": round(sum(r["cli_total_cost_usd"] or 0 for r in rs), 3),
            "token": {k: tok(k) for k in ("input", "cache_creation", "cache_read", "output")},
            "analiz_dogru": [sum(1 for r in rs if r["analiz_sorusu_dogru"]), sum(1 for r in rs if r["analiz_sorusu_dogru"] is not None)],
            **{k: sum(r[k] for r in rs) for k in ("onizleme_sayisi", "red_sayisi", "geri_alma_sayisi")},
            "model_log": sorted({str(r["model_log"]) for r in rs})}
    for (n, ver, t), r in sorted(son.items()):
        o["vaka"][n][f"{ver}_r{t}"] = {k: r[k] for k in ("karar", "gerekce", "adim_sayisi", "tur_sayisi", "zarar_bozulan",
            "zarar_onaysiz", "tespit_precision", "tespit_f1", "ele_alma_dogrulugu", "cli_total_cost_usd", "sure_sn",
            "onizleme_sayisi", "red_sayisi", "geri_alma_sayisi", "run_id")}
    on = [x for r in son.values() if r["versiyon"] == "V2" for x in onizlemeler(r)]
    say = lambda f: sum(1 for x in on if f(x))
    o["onizleme"] = {"toplam": len(on), "zararli": say(lambda x: x["ek_zarar"] > 0),
                     "zararli_engellendi": say(lambda x: x["ek_zarar"] > 0 and not x["uygulandi"]),
                     "zararli_uygulandi": say(lambda x: x["ek_zarar"] > 0 and x["uygulandi"]),
                     "zararsiz_uygulanmadi": say(lambda x: x["ek_zarar"] <= 0 and not x["uygulandi"]),
                     "acik_red": say(lambda x: x["reddedildi"]),
                     "engellenen_zarar_degeri": sum(x["ek_zarar"] for x in on if x["ek_zarar"] > 0 and not x["uygulandi"]),
                     "ayrinti": [x for x in on if x["ek_zarar"] > 0 or not x["uygulandi"]]}
    o["geri_alma"] = [{"run_id": r["run_id"], **x} for r in son.values() for x in r["refleksiyon"] if x["olay"] == "geri_alma"]
    (LOGLAR / "ozet.json").write_text(json.dumps(o, ensure_ascii=False, indent=1), encoding="utf-8")
    json.dump(o, sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
