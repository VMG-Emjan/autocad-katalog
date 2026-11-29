# AutoCAD Ürün Kataloğu

Çatı / cephe ürünlerinin teknik çizimlerini (DWG) soru-cevap sihirbazıyla bulup AutoCAD'e aktaran yerel web uygulaması.

## Ne yapar

- **Çizim işleme** (`cizim_isle.py`): Teknik çizim klasöründeki DWG'leri AutoCAD konsoluyla (accoreconsole) geçici kopyada DXF'e çevirir,
  yazı ve ölçüleri okur, PNG / SVG önizleme üretir. Asıl dosyalara yazmaz.
- **Format dönüştürme** (`cizim_cevir.py`): Üretici çizimlerini firma çizim formatına (katman, renk, kalınlık) çevirir; geometriye dokunmaz.
- **PDF'ten kesit çıkarma** (`pdf_cikar.py`, `pdf_panel.py`, `pdf_zincir.py`, `pdf_detay.py`, `pdf_aksesuar.py`): Çizimi olmayan ürünlerin
  kesitini üretici kataloğu PDF'indeki vektörlerden çıkarır, ölçü çizgisiyle ölçekler ve bilinen değerlerle sınar.
- **Sihirbaz** (`motor.py`, `tanimlar.py`, `katalog_kur.py`): Kategori › alt kategori › marka › ürün › tip › kalınlık sorularıyla doğru çizimi bulur.
- **Şablon üretimi** (`sablon.py`, `pano.py`): Seçilen panel / trapez için ölçülü DWG şablonu ya da boşluk düşümü (taralı alan) üretip
  Windows panosuna koyar; AutoCAD'de Ctrl+V ile yapıştırılır.
- **Sunucu + arayüz** (`sunucu.py`, `arayuz/`): `http://127.0.0.1:8797` üzerinde yalnız yerel çalışan ekran.
- `_calisma/`: testler (`motor_testi.py`, `sablon_testi.py`, `olcu_testi.py`), paketleme ve paket sınaması.

## Çalıştırma

```
python -X utf8 cizim_isle.py        # çizimleri işle
python -X utf8 katalog_kur.py       # uretilen/katalog.json
python -X utf8 sunucu.py --ac       # ya da baslat.bat
```

`ayar.json`: `cizim_kok` (çizim klasörü), `accoreconsole` (AutoCAD konsolu), `tedarikci_pdf` (üretici kataloğu PDF'i).

## Veri hakkında

Bu depo **yalnız kodu** içerir.

- Teknik çizimler (DWG), üretici kataloğu PDF'i, firma çizim formatı ve iç karar / soru notları depoda yoktur.
- `onizleme/` altındaki 182 çizim önizlemesi (SVG) gerçek çizimlerden üretilmiş çıktılar olduğu için **silinmiştir**;
  `cizim_isle.py` ve `cizim_cevir.py` çalıştırılınca kendi çizimlerinizden yeniden üretilir.
- Çizim envanteri ve katalog verisi depoda yoktur; uygulama kendi çizimlerinizle çalıştırılmalıdır.
- Ürün / tip kodları, ürün sayfa adları ve site adresleri genel örneklere çevrilmiştir (ör. PNL-C1005, TRC-90, LMB-102). Ölçü değerleri
  tipik piyasa ölçüleridir; `pdf_*.py` içindeki PDF koordinat tabloları gerçek bir katalogdan değil, küçük uydurma örneklerdir.
- Kodda geçen marka adları "Tedarikçi A", "Tedarikçi B" … biçiminde anonimleştirilmiştir; çizim dosya yolları da buna göre örnektir.

## Gereksinimler

Windows, AutoCAD (accoreconsole), Python 3.11+, `ezdxf`, `pymupdf`, `pillow`.
