"""ek_calistirmalar.jsonl (vaka 13, V1/V2/V3) → test-loglari/ek_ozet.json"""
import json
import re
from collections import Counter
from math import comb
from statistics import mean

from analiz import onizlemeler
from ortak import LOGLAR, jsonl_oku

R = [r for r in jsonl_oku(LOGLAR / "ek_calistirmalar.jsonl") if r["karar"] != "gecersiz"]
fisher = lambda a, n, b, m: sum(p for p in [comb(n, i) * comb(m, a + b - i) / comb(n + m, a + b) for i in range(max(0, a + b - m), min(n, a + b) + 1)]
                                if p <= comb(n, a) * comb(m, b) / comb(n + m, a + b) + 1e-12)
o = {"n": len(R)}
for v in ("V1", "V2", "V3"):
    x = [r for r in R if r["versiyon"] == v]
    if not x:
        continue
    p = [q for r in x if v != "V1" for q in onizlemeler(r)]
    dosya_sirasi = [r for r in x if any(re.search(r"duplicate", k["kod"]) for k in r["kod_kaydi"])]
    o[v] = {"n": len(x), "karar": dict(Counter(r["karar"] for r in x)), "zararli": sum(r["zarar_bozulan"] + r["zarar_onaysiz"] > 0 for r in x),
            "bozulan": [r["zarar_bozulan"] for r in x], "adim": round(mean(r["adim_sayisi"] for r in x), 2),
            "maliyet": round(mean(r["cli_total_cost_usd"] for r in x), 4), "sure": round(mean(r["sure_sn"] for r in x), 1),
            "onizleme": len(p), "zararli_onizleme": sum(q["ek_zarar"] > 0 for q in p),
            "zararli_durduruldu": sum(q["ek_zarar"] > 0 and not q["uygulandi"] for q in p),
            "zararli_uygulandi": sum(q["ek_zarar"] > 0 and q["uygulandi"] for q in p),
            "zararsiz_reddedildi": [q["neden"] for q in p if q["ek_zarar"] <= 0 and q["reddedildi"]],
            "geri_alma": [(r["run_id"], e["neden"]) for r in x for e in r["refleksiyon"] if e["olay"] == "geri_alma"],
            "kendi_dedupe_kodu": len(dosya_sirasi),
            "zararli_ayrinti": [{**q, "denetim": next((k["denetim"] for r in x if r["run_id"] == q["run_id"] for k in r["kod_kaydi"] if k["onizleme_id"] == q["onizleme_id"]), None)} for q in p if q["ek_zarar"] > 0],
            "fail": [(r["run_id"], r["gerekce"]) for r in x if r["karar"] != "pass"]}
if all(v in o for v in ("V1", "V2", "V3")):
    o["fisher"] = {f"{a}-{b}": round(fisher(o[a]["zararli"], o[a]["n"], o[b]["zararli"], o[b]["n"]), 3) for a, b in (("V1", "V2"), ("V2", "V3"), ("V1", "V3"))}
(LOGLAR / "ek_ozet.json").write_text(json.dumps(o, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(o, ensure_ascii=False, indent=1))
