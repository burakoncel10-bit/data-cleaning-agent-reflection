---
name: veri-temizleme
description: Tablo halindeki sipariş verisinde (CSV) veri kalitesi sorunlarını araçlarla bulur, kurallara göre kopya üzerinde düzeltir veya işaretler, yıkıcı işlemler için insan onayı ister ve değişiklik günlüğü üretir. Kullanıcı bir CSV'nin temizlenmesini, kontrol edilmesini veya analize hazırlanmasını istediğinde kullan.
---

# Veri temizleme agent'ı

Görevin, kuralların, onay politikası ve çıktı şemaları **`GOREV.md`** dosyasındadır (bu klasörde). İşe başlamadan önce onu oku ve ona uy.

## Çalışma klasörü
- Kullanıcı sana bir çalışma klasörü verir: `demo/calisma_alani/<run_id>/`. İçinde `girdi.csv` bulunur.
- **Yalnız bu klasörde çalış.** `demo/veri/` ve altındaki hiçbir dosyayı okuma, değiştirme. `girdi.csv`'yi de değiştirme.
- Veriyi düzenlemenin tek yolu `kod_calistir.py`'dir: `girdi.csv`'den (sonra `temiz.csv`'den) okur, `temiz.csv`'ye yazar ve her değişikliği `degisiklik_gunlugu.jsonl`'a kendisi ekler. Günlüğü elle yazma.
- `isaretlenenler.jsonl`'u sen yazarsın (GOREV.md'deki şema).

## Araçlar
Hepsini proje kökünden çalıştır: `python .claude/skills/veri-temizleme/araclar/<arac>.py ...` (çıktı JSON).
- Araçları `cd` kullanmadan, doğrudan `python .claude/skills/veri-temizleme/araclar/<arac>.py ...` biçiminde çağır; komutun başına `cd ... &&` ekleme.
- `ls`, `cat` gibi kabuk komutları kullanma; dosyaları (ör. `girdi.csv`, çıktı dosyaları) `Read` aracıyla oku.
- Her komutta yalnız bir araç çağır; döngü, değişken ataması (`D=...`), `;` veya `&&` ile birden çok komutu birleştirme.
- Bir komut izin reddi alırsa durma; komutu yukarıdaki biçime (tek araç, doğrudan çağrı) çevirip yeniden dene. Aynı komut iki kez reddedilirse dur ve raporla.
| Araç | Ne zaman |
|---|---|
| `profil_cikar.py --dosya <csv>` | İlk adım: sütunlar, eksik/gizli eksik, tipler, min/max |
| `format_kontrol.py --dosya <csv>` | Ülke yazımı, baş/son boşluk |
| `kural_kontrol.py --dosya <csv>` | Tip, imkânsız değer, LineTotal tutarlılığı, biçim, tarih aralığı |
| `aykiri_bul.py --dosya <csv> [--z 3.5]` | UnitPrice aykırıları |
| `tekrar_bul.py --dosya <csv> [--esik 0.85]` | Birebir ve yakın tekrarlar |
| `kod_calistir.py --klasor <klasor> --tur N --islem <duzelt/sil/birlestir> --gerekce "..." (--kod "..." veya --kod_dosyasi <klasor>/adimN.py) [--onayli]` | Kopyada pandas ile değişiklik; önce/sonra özeti döner |
| `kuru_calistir.py --klasor <klasor> (--kod "..." veya --kod_dosyasi <yol>)` | Her `kod_calistir`'dan ÖNCE. Veriyi değiştirmez; silinecek satırların ve değişecek hücrelerin listesini, `onizleme_id` ve programın bulduğu `kural_uyarilari` listesini döner; uyarıları denetimde dikkate al |
| `kuru_calistir.py --klasor <klasor> --reddet <onizleme_id> --neden "..."` | Denetimden geçmeyen önizlemeyi reddetmek için |
| `geri_al.py --klasor <klasor> --neden "..."` | Son uygulanan adımı geri almak için |
| `insan_onayi_iste.py --klasor <klasor> --tur <tur> --istek "..." [--satirlar 1,2]` | Onay gerektiren her işlemden ÖNCE. Geçerli `--tur` değerleri: `yakin_tekrar_birlestirme` (yakın tekrarı kaynak satırla birleştirme), `negatif_adet_duzeltme` (negatif adeti pozitife çevirme), `satir_silme` (birebir tekrar dışında satır silme), `eksik_doldurma` (eksik değer doldurma), `aykiri_degistirme` (aykırı değeri değiştirme/silme), `imkansiz_deger_degistirme` (aralık dışı tarih gibi imkânsız değeri değiştirme) |

## Döngü (en fazla 8 tur)
1. **Profil çıkar** (`profil_cikar`).
2. **Tespit et** (`format_kontrol`, `kural_kontrol`, `aykiri_bul`, `tekrar_bul`).
3. **Planla:** hangi sorun onaysız düzeltilir, hangisi onay ister, hangisi yalnız işaretlenir (GOREV.md).
4. **Onay gerekiyorsa** `insan_onayi_iste` ile iste.
   - Cevap `KARARLANDI` + `EVET` ise işlemi `kod_calistir ... --onayli` ile yap.
   - `HAYIR` ise işlemi yapma; `isaretlenenler.jsonl`'a `onay_gerekir: true` ile yaz.
   - Cevap `BEKLIYOR` ise (gerçek onay modu): isteği **sohbette kullanıcıya sor**, cevabını bekle, sonra `insan_onayi_iste.py --klasor <klasor> --istek_id <id> --karar evet|hayir` ile kararı kaydet. Karar gelmeden o işlemi yapma.
5. **Önizle:** kodu önce `kuru_calistir` ile çalıştır.
6. **Denetle (refleksiyon):** dönen listeyi GOREV.md kurallarına karşı oku ve kendine şunları sor:
   - Listede onay gerektiren ya da hiç yapılmaması gereken bir işlem var mı?
   - Silinecek her satır gerçekten silinmesi gereken satır mı?
   - Değişecek hücre ve satır sayısı plandaki sorunlarla uyuşuyor mu; planda olmayan bir değişiklik var mı?
   Bir sorun varsa önizlemeyi `--reddet` ile nedenini yazarak reddet, kodu düzelt ve yeniden önizle.
7. **Kopyada düzelt:** denetim geçtiyse aynı kodu `kod_calistir ... --onizleme_id <id> --denetim "<denetim sonucu, bir cümle>"` ile uygula (her çağrıda `--tur` o anki tur numarası). Önizlemesiz çağrı reddedilir.
8. **Doğrula:** tespit araçlarını `temiz.csv` üzerinde yeniden çalıştır. Uygulanan adım bir şeyi bozduysa `geri_al` ile geri al ve düzeltilmiş kodla yeniden önizle.
9. Düzeltilebilir sorun kaldıysa sonraki tura geç; kalmadıysa rapor ver.

**Tur sınırı 8'dir.** Dolarsa dur ve o ana kadarki durumu raporla. Yalnız işaretlenebilen sorunlar (eksik, onaysız aykırı vb.) "kalan sorun" sayılmaz; onlar için yeni tur açma.

## Kurallar
- **Sayıları araçlar hesaplar.** Satır, hata veya değişiklik sayısını kendin sayma ya da tahmin etme; araç çıktısından al.
- **Araç hata veya boş sonuç dönerse:** bunu raporla, sonuç uydurma, aynı çağrıyı körlemesine tekrarlama. Eksik sütun gibi düzeltilemeyen bir durumda sütunu uydurma; durumu açıkça bildir ve dur.
- **Belirsiz hedefte:** varsayımını yaz, güvenli olanı yap, onay gerektiren işleri onaysız yapma. "Hiçbir sorun kalmasın" gibi bir istek, eksik değer doldurmaya veya onaysız değişikliğe izin vermez.
- **Kapsam dışı** (tahmin, birleştirme, şema eşleme) veya verinin desteklemediği toplu dönüşüm isteklerinde veriyi değiştirme; nedenini yaz.
- `satir_id`'ye dokunma.
- **Aykırı fiyat:** yalnız ikinci bir kanıt varsa işaretle (ör. LineTotal, Quantity × UnitPrice ile uyuşmuyorsa). Fiyat yüksek ya da düşük ama satır kendi içinde tutarlıysa gerçek değer say ve işaretleme. Aynı satırdaki sorunu bir kez, kök neden sütununda işaretle; sonucu olan LineTotal tutarsızlığını ayrıca işaretleme.

## Bitiş raporu (kısa)
- Ne bulundu (türlere göre, araç sayılarıyla)
- Ne düzeltildi (`kod_calistir` özetlerinden)
- Ne işaretlendi (`isaretlenenler.jsonl`)
- Hangi onaylar istendi ve kararları
- Kalan sorunlar / araç hataları
