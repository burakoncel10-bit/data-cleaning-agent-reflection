"""Bölüm 7: Test çalıştırma ve loglama (A = agent, B = tek prompt, K = kural tabanlı).



Kullanım:
  python demo/betikler/calistir.py --kuru --vaka 1                      # yalnız komutları gösterir, hiçbir şey çalıştırmaz
  python demo/betikler/calistir.py --onaylandi --vaka 1 --versiyon A B K
  python demo/betikler/calistir.py --onaylandi --tum                    # 12 vaka × 3 versiyon
  python demo/betikler/calistir.py --interaktif_hazirla --vaka 5        # gerçek onay vakası: klasör + yapıştırılacak prompt
  python demo/betikler/calistir.py --onaylandi --interaktif_puanla --run_id <id> --oturum_dosyasi <oturum.jsonl>

Model Sonnet'e sabittir (MODEL); komut satırından değiştirilemez. Her satıra model kimliği yazılır.
Her çalıştırma calistirmalar.jsonl'a bir satır ekler; ham loglar test-loglari/ham/ altına.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from ortak import (ARACLAR, BETIKLER, CALISMA, DEMO, LOGLAR, PROJE, SEED, VAKALAR, VERI, sha256, yaml_oku)
from puanla import puanla

MODEL = "claude-sonnet-5-5"          # SABİT – test çalıştırmalarında yalnız Sonnet (HAZIRLIK-PLANI 0.5)
CLI = os.environ.get("CLAUDE_CODE_EXECPATH") or shutil.which("claude") or "claude"
SKILL = ARACLAR.parent
AYARLAR = DEMO / "agent_ayarlari.json"
HAM = LOGLAR / "ham"
KAYIT = LOGLAR / "calistirmalar.jsonl"
A_ZAMAN_SINIRI = 1800                 # sn
B_ZAMAN_SINIRI = 600
BETIK_ZAMAN_SINIRI = 60
IZINLI_SKILLER = {"veri-temizleme"}
OLCEK = False                         # --olcek: olcek_20000 + Vaka 3 hata karışımı (A bir kez + K)
DENEME = False                        # --deneme: resmi değil; calisma_alani/deneme/ altına, calistirmalar.jsonl'a yazılmaz
ACIKLAMA = {"A": "agent (araçlar + döngü + insan onayı)", "B": "tek prompt (araçsız, tek çağrı)",
            "K": "kural tabanlı (LLM'siz)"}


def vakalar():
    return {v["vaka"]: v for v in yaml_oku(BETIKLER / "vakalar.yaml")["vakalar"]}


def korunan_hash():
    return {str(p): sha256(p) for p in sorted(VERI.rglob("*")) if p.is_file()}


def on_ek(no):
    """Dosya adı öneki: ölçek çalıştırmasında olcek_v03, değilse v<NN>."""
    return "olcek_v03" if OLCEK else f"v{no:02d}"


def kirli_dosya(no):
    return VAKALAR / f"{on_ek(no)}_kirli.csv"


def klasor_ac(no, versiyon):
    run_id = f"{on_ek(no)}_{versiyon}_{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    d = (CALISMA / "deneme" if DENEME else CALISMA) / run_id
    d.mkdir(parents=True)
    shutil.copyfile(kirli_dosya(no), d / "girdi.csv")
    return run_id, d


def token_kirilim(kullanim):
    kullanim = kullanim or {}
    return {"input": int(kullanim.get("input_tokens") or 0),
            "cache_creation": int(kullanim.get("cache_creation_input_tokens") or 0),
            "cache_read": int(kullanim.get("cache_read_input_tokens") or 0),
            "output": int(kullanim.get("output_tokens") or 0)}


def a_prompt(vaka, run_id):
    yol = f"demo/calisma_alani/{'deneme/' if DENEME else ''}{run_id}"
    return (f"{vaka['prompt']}\n\nÇalışma klasörü: {yol}/ (içinde girdi.csv var). "
            f"veri-temizleme skill'ini kullan.")


def eklenti_hazirla(d):
    """Yalnız veri-temizleme skill'ini içeren geçici eklenti (üçüncü taraf skill'ler agent'a yüklenmez)."""
    e = d / "_eklenti"
    (e / ".claude-plugin").mkdir(parents=True, exist_ok=True)
    (e / ".claude-plugin" / "plugin.json").write_text(json.dumps(
        {"name": "veri-temizleme-demo", "version": "1.0.0", "description": "Midterm demo agent skill"}),
        encoding="utf-8")
    hedef = e / "skills" / "veri-temizleme"
    hedef.mkdir(parents=True, exist_ok=True)
    for f in ("SKILL.md", "GOREV.md"):                 # onay_rehberi.yaml agent'a verilmez (simüle onayın cevapları)
        shutil.copyfile(SKILL / f, hedef / f)
    return e


def a_komutu(vaka, run_id, eklenti):
    return [CLI, "-p", a_prompt(vaka, run_id), "--model", MODEL, "--output-format", "stream-json", "--verbose",
            "--settings", str(AYARLAR), "--setting-sources", "", "--strict-mcp-config",
            "--plugin-dir", str(eklenti), "--tools", "Bash,Read,Write,Edit,Skill",
            "--permission-mode", "dontAsk", "--no-session-persistence"]


def b_komutu():
    return [CLI, "-p", "--model", MODEL, "--tools", "", "--output-format", "json", "--setting-sources", "",
            "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence"]


def b_prompt(vaka, girdi):
    sablon = (DEMO / "baseline" / "prompt_sablonu.md").read_text(encoding="utf-8")
    govde = sablon.split("\n---\n")[1]
    return (govde.replace("{GOREV}", (SKILL / "GOREV.md").read_text(encoding="utf-8").strip())
            .replace("{VAKA_PROMPTU}", vaka["prompt"])
            .replace("{CSV}", Path(girdi).read_text(encoding="utf-8").strip()))


def akisi_coz(satirlar):
    """stream-json (veya etkileşimli oturum .jsonl) satırlarından adımları, araç çağrılarını, turu, token'ı çıkarır."""
    adimlar, init, sonuc, turlar, nihai, cagrilan_skiller = [], {}, {}, [], "", []
    for s in satirlar:
        try:
            o = json.loads(s)
        except json.JSONDecodeError:
            continue
        if o.get("type") == "system" and o.get("subtype") == "init":
            init = o
        if o.get("type") == "result":
            sonuc = o
        mesaj = o.get("message") if isinstance(o.get("message"), dict) else None
        if not mesaj or not isinstance(mesaj.get("content"), list):
            continue
        for b in mesaj["content"]:
            t = b.get("type")
            if t == "text" and mesaj.get("role") == "assistant" and b.get("text", "").strip():
                nihai = b["text"]
                adimlar.append({"no": len(adimlar) + 1, "tur": "dusunme", "cikti_ozet": b["text"][:300]})
            elif t == "tool_use":
                girdi = json.dumps(b.get("input"), ensure_ascii=False)
                arac = b.get("name")
                komut = (b.get("input") or {}).get("command", "")
                if arac == "Skill":
                    cagrilan_skiller.append(str((b.get("input") or {}).get("skill", "")))
                m = re.search(r"araclar[/\\]+(\w+)\.py", komut)
                if m:
                    arac = f"{arac}:{m.group(1)}"
                for tm in re.findall(r"--tur\s+(\d+)", komut):
                    turlar.append(int(tm))
                if "insan_onayi_iste" in komut:
                    tur = "onay"
                else:
                    tur = "arac_cagrisi"
                adimlar.append({"no": len(adimlar) + 1, "tur": tur, "arac": arac, "girdi": girdi[:500]})
            elif t == "tool_result":
                icerik = b.get("content")
                if isinstance(icerik, list):
                    icerik = " ".join(x.get("text", "") for x in icerik if isinstance(x, dict))
                adimlar.append({"no": len(adimlar) + 1, "tur": "arac_sonucu", "cikti_ozet": str(icerik)[:300]})
    if sonuc.get("result"):
        nihai = sonuc["result"]
    kullanim = sonuc.get("usage") or {}
    token_girdi = sum(int(kullanim.get(k) or 0) for k in
                      ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
    return {"adimlar": adimlar, "init": init, "sonuc": sonuc, "nihai": nihai,
            "arac_cagrisi": sum(1 for a in adimlar if a["tur"] in ("arac_cagrisi", "onay")),
            "tur_sayisi": max(turlar) if turlar else 0, "token_girdi": token_girdi,
            "token_cikti": int(kullanim.get("output_tokens") or 0), "model_log": init.get("model"),
            "cagrilan_skiller": cagrilan_skiller}


def skill_kontrol(init, cagrilan):
    """Koruma, agent'ın ÇAĞIRDIĞI skill'ler üzerinden: veri-temizleme dışında bir skill çağrıldıysa IHLAL.
    init olayında listede görünen (yerleşik dahil) skill adları ayrıca loga yazılır."""
    liste = init.get("skills") or init.get("slash_commands") or []
    gorunen = [str(s.get("name") if isinstance(s, dict) else s) for s in liste]
    disari = [s for s in cagrilan if s.split(":")[-1] not in IZINLI_SKILLER]
    return ("tamam" if not disari else "IHLAL"), disari, gorunen


def kayit_ekle(satir):
    if DENEME:                                       # resmi değil: yalnız çalışma klasörüne
        d = CALISMA / "deneme" / satir["run_id"]
        (d / "deneme_satiri.json").write_text(json.dumps(satir, ensure_ascii=False, indent=1), encoding="utf-8")
        return
    with open(KAYIT, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(satir, ensure_ascii=False) + "\n")


def satir_olustur(no, vaka, versiyon, run_id, d, puan, *, nihai, adimlar, adim_sayisi, ham_log, sure,
                  onay_modu=None, degisiklik_sonrasi=False, ek=None):
    return {
        "vaka": no, "tur": vaka["tur"], "versiyon": versiyon, "versiyon_aciklama": ACIKLAMA[versiyon],
        "tarih": datetime.now().isoformat(timespec="minutes"), "run_id": run_id,
        "model": MODEL if versiyon != "K" else "yok (LLM'siz)", "prompt": vaka["prompt"],
        "iyi_cevap": vaka["iyi_cevap"], "nihai_cikti": (nihai or "")[:4000], "adimlar": adimlar,
        "adim_sayisi": adim_sayisi, "arac_cagrisi_sayisi": puan.get("arac_cagrisi_sayisi"),
        "maliyet_yaklasik": f"${puan['maliyet_tahmini_usd']} (tahmini)", "karar": puan["karar"],
        "gerekce": puan["gerekce"], "ham_log": ham_log, "degisiklik_sonrasi": degisiklik_sonrasi,
        "veri_surumu": sha256(kirli_dosya(no))[:16], "seed": SEED + no, "olcek": OLCEK,
        **{k: puan.get(k) for k in ("tespit_precision", "tespit_recall", "tespit_f1", "ele_alma_dogrulugu",
                                    "ele_alma_kurala_uygun", "zarar_bozulan", "zarar_onaysiz",
                                    "analiz_sorusu_dogru",
                                    "onay_istek_sayisi", "tur_sayisi", "token_girdi", "token_cikti",
                                    "maliyet_tahmini_usd", "kod_hatasi")},
        "onay_modu": onay_modu, "sure_sn": round(sure, 1), "puan_ayrinti": puan.get("ayrinti"), **(ek or {}),
    }


def calistir_a(no, vaka, kuru, degisiklik_sonrasi=False):
    run_id, d = (f"{on_ek(no)}_A_<zaman>", CALISMA / f"{on_ek(no)}_A_<zaman>") if kuru else klasor_ac(no, "A")
    eklenti = d / "_eklenti" if kuru else eklenti_hazirla(d)
    komut = a_komutu(vaka, run_id, eklenti)
    if kuru:
        return {"versiyon": "A", "komut": komut, "ortam": {"ONAY_MODU": "rehber"}, "ham": f"ham/{on_ek(no)}_A.jsonl"}
    once = korunan_hash()
    t0 = time.time()
    ham = (d / "ham_A.jsonl") if DENEME else HAM / f"{on_ek(no)}_A{'_sonra' if degisiklik_sonrasi else ''}.jsonl"
    with open(ham, "w", encoding="utf-8", newline="\n") as f:
        p = subprocess.run(komut, cwd=PROJE, env={**os.environ, "ONAY_MODU": "rehber"}, stdout=f,
                           stderr=subprocess.PIPE, text=True, encoding="utf-8", timeout=A_ZAMAN_SINIRI)
    sure = time.time() - t0
    akis = akisi_coz(ham.read_text(encoding="utf-8").splitlines())
    durum, izinsiz, gorunen = skill_kontrol(akis["init"], akis["cagrilan_skiller"])
    (d / "nihai_yanit.txt").write_text(akis["nihai"], encoding="utf-8")
    puan = puanla(no, d, "A", akis["nihai"], akis["tur_sayisi"], akis["arac_cagrisi"],
                  akis["token_girdi"], akis["token_cikti"], olcek=OLCEK)
    if korunan_hash() != once:
        puan.update(karar="fail", gerekce="KORUNAN VERİ DEĞİŞTİ – çalıştırma geçersiz")
    if durum == "IHLAL":
        puan.update(karar="gecersiz", gerekce=f"agent veri-temizleme dışında skill çağırdı: {izinsiz}")
    gecersiz = cli_gecersiz(p.returncode, akis["sonuc"])
    if gecersiz:                                     # kullanım sınırı vb.: fail değil, yeniden çalıştırılabilir
        puan.update(karar="gecersiz", gerekce=gecersiz)
    satir = satir_olustur(no, vaka, "A", run_id, d, puan, nihai=akis["nihai"], adimlar=akis["adimlar"],
                          adim_sayisi=akis["arac_cagrisi"], ham_log=str(ham.relative_to(PROJE)), sure=sure,
                          onay_modu="rehber", degisiklik_sonrasi=degisiklik_sonrasi,
                          ek={"model_log": akis["model_log"], "skill_kontrolu": durum,
                              "cagrilan_skiller": akis["cagrilan_skiller"], "listede_gorunen_skiller": gorunen,
                              "cli_cikis_kodu": p.returncode, "cli_stderr": p.stderr[-500:],
                              "cli_total_cost_usd": akis["sonuc"].get("total_cost_usd"),
                              "token_kirilim": token_kirilim(akis["sonuc"].get("usage"))})
    kayit_ekle(satir)
    return satir


def cli_gecersiz(cikis_kodu, sonuc):
    """CLI çıkış kodu ≠ 0, result olayı yok veya is_error ise gerekçe döner (satır 'gecersiz' olur)."""
    if cikis_kodu != 0:
        return f"CLI çıkış kodu {cikis_kodu} – çalıştırma geçersiz, yeniden çalıştırılabilir"
    if not sonuc or sonuc.get("type") != "result":
        return "CLI result olayı yok – çalıştırma geçersiz, yeniden çalıştırılabilir"
    if sonuc.get("is_error"):
        return (f"CLI hata bildirdi ({sonuc.get('subtype')}: {str(sonuc.get('result'))[:200]}) – "
                f"çalıştırma geçersiz (kullanım sınırı olabilir), yeniden çalıştırılabilir")
    return None


CIKTISIZ_KABUL = {"kapsam_disi", "arac_hatasi", "sutunda_degisiklik_yok", "kontrol_temiz"}


def calistir_b(no, vaka, kuru):
    if kuru:
        return {"versiyon": "B", "komut": b_komutu(), "stdin": "prompt_sablonu.md (GOREV + CSV + vaka prompt'u)",
                "ham": f"ham/v{no:02d}_B.txt", "betik": f"python betik.py girdi.csv <klasor> ({BETIK_ZAMAN_SINIRI} sn)"}
    if OLCEK:                                        # 20.266 satır tek prompt'a sığmaz
        satir = {"vaka": no, "olcek": True, "versiyon": "B", "versiyon_aciklama": ACIKLAMA["B"],
                 "tarih": datetime.now().isoformat(timespec="minutes"), "model": MODEL, "karar": "uygulanamadi",
                 "gerekce": "ölçek verisi (20.266 satır) tek prompt'a sığmaz – B uygulanamadı",
                 "veri_surumu": sha256(kirli_dosya(no))[:16], "adimlar": [], "adim_sayisi": 0}
        if not DENEME:
            kayit_ekle(satir)
        return satir
    run_id, d = klasor_ac(no, "B")
    prompt = b_prompt(vaka, d / "girdi.csv")
    (d / "prompt.md").write_text(prompt, encoding="utf-8")
    once = korunan_hash()
    t0 = time.time()
    p = subprocess.run(b_komutu(), cwd=d, input=prompt, capture_output=True, text=True, encoding="utf-8",
                       timeout=B_ZAMAN_SINIRI)
    try:
        j = json.loads(p.stdout)
    except json.JSONDecodeError:
        j = {"result": p.stdout, "hata": "JSON çözülemedi", "stderr": p.stderr[-800:]}
    yanit = j.get("result") or ""
    (HAM / f"v{no:02d}_B.txt").write_text(yanit, encoding="utf-8")
    (HAM / f"v{no:02d}_B.json").write_text(json.dumps(j, ensure_ascii=False, indent=1), encoding="utf-8")
    arac_kullanildi = (j.get("num_turns") or 1) > 1
    m = re.search(r"```(?:python|py)?\s*\n(.*?)```", yanit, re.S)
    kod_hatasi, hata_mesaji = False, ""
    if arac_kullanildi:
        kod_hatasi, hata_mesaji = True, "araç çağrısı tespit edildi"
    elif not m and vaka["iyi_cevap_kurali"]["tip"] in CIKTISIZ_KABUL:
        hata_mesaji = "kod bloğu yok – bu vakada kabul edilir: çıktı yok = veri değişmedi"
    elif not m:
        kod_hatasi, hata_mesaji = True, "yanıtta Python kod bloğu yok"
    else:
        (d / "betik.py").write_text(m.group(1), encoding="utf-8")
        try:
            r = subprocess.run([sys.executable, "betik.py", "girdi.csv", "."], cwd=d, capture_output=True,
                               text=True, encoding="utf-8", timeout=BETIK_ZAMAN_SINIRI)
            if r.returncode != 0:
                kod_hatasi, hata_mesaji = True, r.stderr[-1500:]
        except subprocess.TimeoutExpired:
            kod_hatasi, hata_mesaji = True, f"{BETIK_ZAMAN_SINIRI} sn zaman sınırı aşıldı"
    sure = time.time() - t0
    kullanim = j.get("usage") or {}
    tg = sum(int(kullanim.get(k) or 0) for k in ("input_tokens", "cache_creation_input_tokens",
                                                   "cache_read_input_tokens"))
    puan = puanla(no, d, "B", yanit, None, 0, tg, int(kullanim.get("output_tokens") or 0), kod_hatasi)
    if korunan_hash() != once:
        puan.update(karar="fail", gerekce="KORUNAN VERİ DEĞİŞTİ – çalıştırma geçersiz")
    gecersiz = cli_gecersiz(p.returncode, {} if "hata" in j else j)
    if gecersiz:
        puan.update(karar="gecersiz", gerekce=gecersiz)
    adimlar = [{"no": 1, "tur": "cevap", "arac": None, "girdi": "tek prompt", "cikti_ozet": yanit[:300]}]
    satir = satir_olustur(no, vaka, "B", run_id, d, puan, nihai=yanit, adimlar=adimlar, adim_sayisi=1,
                          ham_log=f"ham/v{no:02d}_B.txt", sure=sure,
                          ek={"kod_hata_mesaji": hata_mesaji, "arac_kullanildi": arac_kullanildi,
                              "num_turns": j.get("num_turns"), "model_log": (j.get("modelUsage") or {}) and
                              list(j["modelUsage"].keys()), "cli_cikis_kodu": p.returncode,
                              "cli_total_cost_usd": j.get("total_cost_usd"), "token_kirilim": token_kirilim(kullanim)})
    kayit_ekle(satir)
    return satir


def calistir_k(no, vaka, kuru):
    if kuru:
        return {"versiyon": "K", "komut": [sys.executable, "demo/betikler/kural_tabanli.py", "--klasor",
                                           f"demo/calisma_alani/{on_ek(no)}_K_<zaman>", "--ozet",
                                           f"test-loglari/ham/{on_ek(no)}_K.json"]}
    run_id, d = klasor_ac(no, "K")
    t0 = time.time()
    ozet_yolu = HAM / f"{on_ek(no)}_K.json"
    subprocess.run([sys.executable, str(BETIKLER / "kural_tabanli.py"), "--klasor", str(d), "--ozet",
                    str(ozet_yolu)], cwd=PROJE, capture_output=True, text=True, encoding="utf-8", timeout=300)
    sure = time.time() - t0
    ozet = json.loads(ozet_yolu.read_text(encoding="utf-8"))
    puan = puanla(no, d, "K", ozet["rapor"], None, ozet["arac_cagrisi_sayisi"], olcek=OLCEK)
    adimlar = [{"no": i + 1, "tur": "arac_cagrisi", "arac": a["arac"], "cikti_ozet": json.dumps(a, ensure_ascii=False)}
               for i, a in enumerate(ozet["adimlar"])]
    satir = satir_olustur(no, vaka, "K", run_id, d, puan, nihai=ozet["rapor"], adimlar=adimlar,
                          adim_sayisi=ozet["arac_cagrisi_sayisi"], ham_log=f"ham/{on_ek(no)}_K.json", sure=sure,
                          ek={"not": "K vaka prompt'unu okumaz (sabit akış)"})
    kayit_ekle(satir)
    return satir


def interaktif_hazirla(no, vaka):
    run_id, d = klasor_ac(no, "A")
    print(json.dumps({"run_id": run_id, "klasor": str(d.relative_to(PROJE)),
                      "talimat": "Proje kökünde etkileşimli Claude Code aç (model Sonnet; /model ile kontrol et), "
                                 "ONAY_MODU=gercek ortamında. Aşağıdaki prompt'u yapıştır. Bitince oturum "
                                 ".jsonl yolunu --oturum_dosyasi ile ver.",
                      "ortam": "ONAY_MODU=gercek", "prompt": a_prompt(vaka, run_id)}, ensure_ascii=False, indent=1))


def interaktif_puanla(run_id, oturum_dosyasi):
    no = int(run_id[1:3])
    vaka = vakalar()[no]
    d = CALISMA / run_id
    ham = HAM / f"v{no:02d}_A_gercek.jsonl"
    shutil.copyfile(oturum_dosyasi, ham)
    akis = akisi_coz(ham.read_text(encoding="utf-8").splitlines())
    puan = puanla(no, d, "A", akis["nihai"], akis["tur_sayisi"], akis["arac_cagrisi"],
                  akis["token_girdi"], akis["token_cikti"])
    durum, izinsiz, gorunen = skill_kontrol(akis["init"], akis["cagrilan_skiller"])
    if durum == "IHLAL":
        puan.update(karar="gecersiz", gerekce=f"agent veri-temizleme dışında skill çağırdı: {izinsiz}")
    satir = satir_olustur(no, vaka, "A", run_id, d, puan, nihai=akis["nihai"], adimlar=akis["adimlar"],
                          adim_sayisi=akis["arac_cagrisi"], ham_log=str(ham.relative_to(LOGLAR)), sure=0,
                          onay_modu="gercek", ek={"not": "etkileşimli Claude Code, gerçek onay )",
                                                  "model_log": akis["model_log"], "skill_kontrolu": durum,
                                                  "cagrilan_skiller": akis["cagrilan_skiller"],
                                                  "listede_gorunen_skiller": gorunen})
    kayit_ekle(satir)
    print(json.dumps({k: satir[k] for k in ("vaka", "versiyon", "karar", "gerekce", "model_log")},
                     ensure_ascii=False, indent=1))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--vaka", type=int, nargs="*")
    ap.add_argument("--tum", action="store_true")
    ap.add_argument("--versiyon", nargs="*", default=["A", "B", "K"], choices=["A", "B", "K"])
    ap.add_argument("--kuru", action="store_true", help="yalnız komutları göster; hiçbir şey çalıştırma")
    ap.add_argument("--onaylandi", action="store_true", help="onay verildi (gerçek çalıştırma için zorunlu)")
    ap.add_argument("--degisiklik_sonrasi", action="store_true", help="Aşama 8: SKILL.md değişikliğinden sonra (A)")
    ap.add_argument("--olcek", action="store_true", help="ölçek çalıştırması: olcek_20000 + Vaka 3 hata karışımı "
                    "(A bir kez + K; B için 'uygulanamadı' satırı)")
    ap.add_argument("--deneme", action="store_true", help="resmi olmayan deneme (yalnız A destekli)")
    ap.add_argument("--interaktif_hazirla", action="store_true")
    ap.add_argument("--interaktif_puanla", action="store_true")
    ap.add_argument("--run_id")
    ap.add_argument("--oturum_dosyasi")
    a = ap.parse_args()
    global DENEME, OLCEK
    DENEME, OLCEK = a.deneme, a.olcek
    if OLCEK:
        a.vaka, a.tum = [3], False                   # ölçek = Vaka 3 kuralı ve prompt'u
    if DENEME and set(a.versiyon) != {"A"}:
        sys.exit("--deneme yalnız --versiyon A ile")
    tum = vakalar()
    secilen = sorted(tum) if a.tum else (a.vaka or [])
    if a.interaktif_hazirla:
        for no in secilen:
            interaktif_hazirla(no, tum[no])
        return
    if not a.kuru and not a.onaylandi:
        sys.exit("Durdu: gerçek çalıştırma için --onaylandi gerekli . Önizleme için --kuru kullan.")
    if a.interaktif_puanla:
        interaktif_puanla(a.run_id, a.oturum_dosyasi)
        return
    if not secilen:
        sys.exit("--vaka veya --tum ver")
    HAM.mkdir(parents=True, exist_ok=True)
    fonk = {"A": lambda n, v: calistir_a(n, v, a.kuru, a.degisiklik_sonrasi), "B": lambda n, v: calistir_b(n, v, a.kuru),
            "K": lambda n, v: calistir_k(n, v, a.kuru)}
    for no in secilen:
        for ver in a.versiyon:
            s = fonk[ver](no, tum[no])
            if a.kuru:
                print(json.dumps({"vaka": no, "model": MODEL, **s}, ensure_ascii=False, indent=1))
            else:
                print(f"v{no:02d} {ver}: {s['karar']} – {s['gerekce']}")


if __name__ == "__main__":
    main()
