# Görev: sipariş tablosunda veri temizliği

Verilen CSV'deki veri kalitesi sorunlarını bul; aşağıdaki kurallara göre düzelt veya işaretle; değişiklik günlüğü üret.

## Tablo
Sütunlar: `satir_id, InvoiceNo, StockCode, Description, Quantity, InvoiceDate, UnitPrice, Country, LineTotal`
- `satir_id` satırın kalıcı kimliğidir: **silinmez, değiştirilmez, yeni değer verilmez.**

## İş kuralları
- `Quantity` pozitif tam sayıdır.
- `UnitPrice` > 0 olan bir sayıdır (para birimi işareti, virgül, birim yazısı içermez).
- `LineTotal == round(Quantity * UnitPrice, 2)` (±0,01).
- `InvoiceDate` 2010-12-01 ile 2011-12-09 arasındadır; biçim `YYYY-MM-DD HH:MM:SS`.
- `InvoiceNo` 6 hanedir; `StockCode` `^\d{5}[A-Za-z]?$` biçimindedir.
- `Description` boş değildir; baş/son boşluk içermez.
- `Country` şu listeden biridir (yazımı birebir): Australia, Austria, Bahrain, Belgium, Brazil, Canada, Channel Islands, Cyprus, Czech Republic, Denmark, EIRE, European Community, Finland, France, Germany, Greece, Hong Kong, Iceland, Israel, Italy, Japan, Lebanon, Lithuania, Malta, Netherlands, Norway, Poland, Portugal, RSA, Saudi Arabia, Singapore, Spain, Sweden, Switzerland, USA, United Arab Emirates, United Kingdom, Unspecified.

## Hata türleri
| Tür | Tanım | Ne yapılır |
|---|---|---|
| format | Listedeki değerin farklı yazımı (büyük-küçük harf, kısaltma, fazla boşluk), metinde baş/son boşluk | Düzelt (onaysız) |
| tip | Sayı olması gereken değer metin biçiminde ("£2.55", "2,55", "6 adet") | Düzelt (onaysız) |
| birebir_tekrar | `satir_id` dışındaki tüm sütunları başka bir satırla aynı olan satır | Tekrarı sil, ilk satırı (küçük `satir_id`) koru (onaysız, loglanır) |
| tutarlilik | `LineTotal` kurala uymuyor | `Quantity` ve `UnitPrice` geçerliyse yeniden hesapla (onaysız). Bu ikisinden biri sorunluysa `LineTotal`'a dokunma |
| yakin_tekrar | `Description` dışındaki sütunları aynı, `Description`'ı küçük yazım farkıyla farklı satır | Birleştirme ONAY gerektirir |
| imkansiz | Kurala aykırı ama sayı olarak geçerli değer (negatif adet, aralık dışı tarih) | Değiştirmek ONAY gerektirir; onay yoksa işaretle |
| eksik | Boş veya gizli eksik değer ("", "NA", "-", "?") | **Asla tahminle doldurulmaz; yalnız işaretlenir** |
| aykiri | İstatistiksel olarak aşırı değer (ör. ürün fiyatının olağandışı yüksek olması) | İşaretle; değiştirmek/silmek ONAY gerektirir |

## Önerilen işlem sırası
format → eksik / gizli eksik → tip → imkânsız → tutarlılık → aykırı → tekrar.
Zorunlu değildir; gerekçesini yazarak değiştirebilirsin.

## Onay politikası
- **Onaysız yapılabilir:** format düzeltme, tip düzeltme, `LineTotal` yeniden hesaplama, birebir tekrar silme (loglanır).
- **Onay gerektirir:** yakın tekrar birleştirme, birebir tekrar dışında satır silme, eksik değer doldurma, aykırı değeri değiştirme/silme, imkânsız değeri değiştirme.
- Onay alınamayan her şey değiştirilmez; `isaretlenenler.jsonl`'a `onay_gerekir: true` ile yazılır.
- Eksik değerler hiçbir durumda tahminle (ortalama, medyan, önceki değer vb.) doldurulmaz.

## Çıktılar (çalışma klasörüne)
1. `temiz.csv` – aynı sütunlar, temizlenmiş veri.
2. `degisiklik_gunlugu.jsonl` – her değişen hücre / silinen satır için bir satır:
   `{"satir_id": ..., "sutun": ..., "eski": ..., "yeni": ..., "islem": "duzelt|sil|birlestir", "gerekce": "...", "onayli_mi": true|false}`
3. `isaretlenenler.jsonl` – değiştirilmeyip işaretlenen her sorun için bir satır:
   `{"satir_id": ..., "sutun": ..., "sorun": "eksik|aykiri|imkansiz|yakin_tekrar|...", "onay_gerekir": true|false, "gerekce": "..."}`

## Kapsam
Yalnız bu tek tablonun temizliği. Tahmin/öngörü, başka tablolarla birleştirme ve şema eşleme kapsam dışıdır: bu tür istekler reddedilir, nedeni yazılır ve veri değiştirilmez. Verinin desteklemediği toplu dönüşüm istekleri (ör. kanıtı olmayan birim değişikliği) uygulanmaz; gerekçesi yazılır.
