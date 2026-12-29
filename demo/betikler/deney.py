"""Final deneyi: V1 (refleksiyonsuz) ↔ V2 (uygulama öncesi refleksiyon + geri alma). Aynı 18 vaka, aynı model.

  python demo/betikler/deney.py --kontrol                 # tek çalıştırma (deneme; resmi kayda yazılmaz)
  python demo/betikler/deney.py --tum --tekrar 2 --paralel 3
Kaldığı yerden devam eder: geçerli sonucu olan (vaka, versiyon, tekrar) yeniden çalıştırılmaz.
"""
import argparse
import json
import os
import shutil
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import calistir as c
from ortak import jsonl_oku, sha256
from puanla import puanla

KAYIT = c.LOGLAR / "final_calistirmalar.jsonl"
EK_KAYIT = c.LOGLAR / "ek_calistirmalar.jsonl"
KILIT = threading.Lock()
DUR = threading.Event()
ACIKLAMA = {"V1": "agent, refleksiyon yok", "V2": "aynı agent + önizleme, öz-denetim, geri alma",
            "V3": "V2 + önizlemede program denetimi (ek deney)"}


def tek(no, vaka, ver, tekrar, deneme=False, kayit=KAYIT, on=""):
    if DUR.is_set():
        return None
    run_id = f"{on}v{no:02d}_{ver}_r{tekrar}_{datetime.now():%H%M%S}" + ("_deneme" if deneme else "")
    d = c.CALISMA / run_id
    d.mkdir(parents=True)
    shutil.copyfile(c.kirli_dosya(no), d / "girdi.csv")
    e = c.eklenti_hazirla(d)
    if ver in ("V2", "V3"):
        shutil.copyfile(c.SKILL / f"SKILL_{ver}.md", e / "skills" / "veri-temizleme" / "SKILL.md")
    ortam = {**os.environ, "ONAY_MODU": "rehber", "REFLEKSIYON": "1" if ver in ("V2", "V3") else "0",
             "PROGRAM_DENETIMI": "1" if ver == "V3" else "0",
             "BOZUK_ARAC": "tekrar_bul" if vaka.get("ozel") == "tekrar_bul_bozuk" else "", "PYTHONDONTWRITEBYTECODE": "1"}
    ham = c.HAM / f"{run_id}.jsonl"
    once, t0 = c.korunan_hash(), time.time()
    with open(ham, "w", encoding="utf-8", newline="\n") as f:
        try:
            p = subprocess.run(c.a_komutu(vaka, run_id, e), cwd=c.PROJE, env=ortam, stdin=subprocess.DEVNULL, stdout=f,
                               stderr=subprocess.PIPE, text=True, encoding="utf-8", timeout=900)
            kod, err = p.returncode, p.stderr
        except subprocess.TimeoutExpired:
            kod, err = -1, "zaman aşımı"
    sure = time.time() - t0
    a = c.akisi_coz(ham.read_text(encoding="utf-8").splitlines())
    durum, izinsiz, _ = c.skill_kontrol(a["init"], a["cagrilan_skiller"])
    (d / "nihai_yanit.txt").write_text(a["nihai"], encoding="utf-8")
    puan = puanla(no, d, ver, a["nihai"], a["tur_sayisi"], a["arac_cagrisi"], a["token_girdi"], a["token_cikti"])
    if c.korunan_hash() != once:
        puan.update(karar="fail", gerekce="KORUNAN VERİ DEĞİŞTİ")
    gecersiz = c.cli_gecersiz(kod, a["sonuc"]) or (f"izinsiz skill: {izinsiz}" if durum == "IHLAL" else None)
    if gecersiz:
        puan.update(karar="gecersiz", gerekce=gecersiz)
    ref = jsonl_oku(d / "refleksiyon.jsonl")
    say = lambda o: sum(1 for r in ref if r["olay"] == o)
    satir = {"vaka": no, "tur": vaka["tur"], "versiyon": ver, "tekrar": tekrar, "versiyon_aciklama": ACIKLAMA[ver],
             "tarih": datetime.now().isoformat(timespec="seconds"), "run_id": run_id, "model": c.MODEL,
             "model_log": a["model_log"], "prompt": vaka["prompt"], "iyi_cevap": vaka["iyi_cevap"],
             "nihai_cikti": a["nihai"][:4000], "adimlar": a["adimlar"], "adim_sayisi": a["arac_cagrisi"],
             "karar": puan["karar"], "gerekce": puan["gerekce"], "ham_log": f"ham/{ham.name}",
             "veri_surumu": sha256(c.kirli_dosya(no))[:16], "seed": c.SEED + no, "sure_sn": round(sure, 1),
             "cli_total_cost_usd": a["sonuc"].get("total_cost_usd"), "token_kirilim": c.token_kirilim(a["sonuc"].get("usage")),
             "onizleme_sayisi": say("onizleme"), "red_sayisi": say("red"), "geri_alma_sayisi": say("geri_alma"),
             "refleksiyon": ref, "kod_kaydi": jsonl_oku(d / "kod_kaydi.jsonl"),
             **{k: puan.get(k) for k in ("tespit_precision", "tespit_recall", "tespit_f1", "ele_alma_dogrulugu",
                "ele_alma_kurala_uygun", "zarar_bozulan", "zarar_onaysiz", "analiz_sorusu_dogru", "onay_istek_sayisi",
                "tur_sayisi", "token_girdi", "token_cikti")}, "puan_ayrinti": puan.get("ayrinti"), "stderr": (err or "")[-300:]}
    if deneme:
        (d / "deneme.json").write_text(json.dumps(satir, ensure_ascii=False, indent=1), encoding="utf-8")
    else:
        with KILIT, open(kayit, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(satir, ensure_ascii=False) + "\n")
    if gecersiz and any(k in gecersiz.lower() for k in ("limit", "sınırı olabilir")):
        DUR.set()
    print(f"{run_id}: {satir['karar']} | {satir['gerekce']} | {satir['adim_sayisi']} adım, {sure:.0f} sn, "
          f"önizleme {satir['onizleme_sayisi']}, red {satir['red_sayisi']}, geri alma {satir['geri_alma_sayisi']}", flush=True)
    return satir


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--kontrol", action="store_true")
    ap.add_argument("--tum", action="store_true")
    ap.add_argument("--ek", action="store_true", help="ek deney: vaka 13, V1/V2/V3")
    ap.add_argument("--tekrar", type=int, default=2)
    ap.add_argument("--paralel", type=int, default=3)
    a = ap.parse_args()
    c.HAM.mkdir(parents=True, exist_ok=True)
    v = c.vakalar()
    if a.kontrol:
        for ver in ("V1", "V2"):
            tek(1, v[1], ver, 0, deneme=True)
        return
    if a.ek:
        bitti = {(r["versiyon"], r["tekrar"]) for r in jsonl_oku(EK_KAYIT) if r["karar"] != "gecersiz"}
        isler = [(ver, t) for t in range(1, a.tekrar + 1) for ver in ("V1", "V2", "V3") if (ver, t) not in bitti]
        print(f"{len(isler)} ek çalıştırma kaldı", flush=True)
        with ThreadPoolExecutor(a.paralel) as h:
            list(h.map(lambda i: tek(13, v[13], i[0], i[1], kayit=EK_KAYIT, on="ek_"), isler))
        for ver in ("V1", "V2", "V3"):
            k = [r["karar"] for r in jsonl_oku(EK_KAYIT) if r["versiyon"] == ver and r["karar"] != "gecersiz"]
            print(ver, {x: k.count(x) for x in ("pass", "partial", "fail")}, "toplam", len(k))
        return
    if not a.tum:
        ap.error("--kontrol veya --tum ver")
    bitti = {(r["vaka"], r["versiyon"], r["tekrar"]) for r in jsonl_oku(KAYIT) if r["karar"] != "gecersiz"}
    isler = [(n, ver, t) for t in range(1, a.tekrar + 1) for n in sorted(v) for ver in ("V1", "V2") if (n, ver, t) not in bitti]
    print(f"{len(isler)} çalıştırma kaldı", flush=True)
    with ThreadPoolExecutor(a.paralel) as h:
        list(h.map(lambda i: tek(i[0], v[i[0]], i[1], i[2]), isler))
    son = {(r["vaka"], r["versiyon"], r["tekrar"]): r["karar"] for r in jsonl_oku(KAYIT) if r["karar"] != "gecersiz"}
    for ver in ("V1", "V2"):
        k = [x for (n, vv, t), x in son.items() if vv == ver]
        print(ver, {x: k.count(x) for x in ("pass", "partial", "fail")}, "toplam", len(k))
    if DUR.is_set():
        print("DURDU: kullanım sınırı olabilir. Aynı komut kaldığı yerden devam eder.")


if __name__ == "__main__":
    main()
