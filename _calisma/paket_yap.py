"""Başkasına gönderilecek çalışır paket: python -X utf8 _calisma/paket_yap.py   → AutoCAD-Urun-Katalogu.zip

Yalnız çalıştırmak için gerekenler girer: sunucu, arayüz, katalog, çizimler, önizlemeler, Tedarikçi A PDF'i.
Girmez: yedekler, notlar (KARARLAR, mühendis listesi), geliştirme betikleri, format DXF'i, kullanıcı verisi (veri/), yayında olmayan kesitler.
ayar.json göreli yazılır: paket hangi klasöre açılırsa açılsın çalışır.
"""
import json
import unicodedata
import zipfile
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
UST = "AutoCAD Urun Katalogu"
CIKTI = KOK / "AutoCAD-Urun-Katalogu.zip"
AYAR = json.loads((KOK / "ayar.json").read_text(encoding="utf-8"))
CIZIM_KOK = KOK / AYAR["cizim_kok"]
PDF = KOK / AYAR["tedarikci_pdf"]

BENI_OKU = """AutoCAD Ürün Kataloğu
=====================

Seçim yaparak ürünün AutoCAD çizimini bulan uygulama. Bilgisayarında yerel çalışır, internete bir şey göndermez.

Açmak
1. Zip'i bir klasöre çıkar (zip içinden çalışmaz).
2. baslat.bat dosyasına çift tıkla. Tarayıcıda http://127.0.0.1:8797 açılır.
3. Kapatmak için siyah pencereyi kapat.

Gerekenler
- Windows ve Python 3 (python.org). Kurarken "Add Python to PATH" işaretli olmalı. Ek paket gerekmez.
- "AutoCAD'de aç" için AutoCAD kurulu olmalı. AutoCAD yoksa "DWG indir" ve önizleme yine çalışır.

Sonuçları okumak
- Çizim bulundu: gerçek DWG.
- Yalnız referans: katalog görselinden çıkarıldı. Teknik çizim değil, baz alınmaz, ölçü alınmaz.
- Ölçeksiz şablon: mimari detay, vida simgesi, anahtar pafta. Ölçü alınmaz.

"AutoCAD'de aç" asıl dosyayı değil, Belgeler\\AutoCAD Katalog Kopyaları altındaki kopyayı açar.
Elle yaptığın atamalar bu klasördeki veri\\ altında tutulur.
"""


def asil(yol):
    for bicim in ("NFC", "NFD"):
        p = CIZIM_KOK / unicodedata.normalize(bicim, yol)
        if p.is_file():
            return p
    for p in CIZIM_KOK.rglob("*"):
        if p.is_file() and unicodedata.normalize("NFC", p.relative_to(CIZIM_KOK).as_posix()) == yol:
            return p
    raise FileNotFoundError(yol)


k = json.loads((KOK / "uretilen" / "katalog.json").read_text(encoding="utf-8"))
kimlik = {c["id"] for c in k["cizimler"]}
with zipfile.ZipFile(CIKTI, "w", zipfile.ZIP_DEFLATED) as z:
    def ekle(p, ad):
        z.write(p, f"{UST}/{ad}")

    for ad in ("sunucu.py", "motor.py", "sablon.py", "pano.py", "baslat.bat"):
        ekle(KOK / ad, ad)
    for p in sorted((KOK / "arayuz").rglob("*")):
        if p.is_file():
            ekle(p, p.relative_to(KOK).as_posix())
    ekle(KOK / "uretilen" / "katalog.json", "uretilen/katalog.json")
    ekle(KOK / "uretilen" / "profiller.json", "uretilen/profiller.json")
    ekle(KOK / "uretilen" / "format_tanim.dwg", "uretilen/format_tanim.dwg")
    if (KOK / "uretilen" / "parcalar.json").exists():  # pafta parçaları (kesit / detay ayrı kopyalanır)
        ekle(KOK / "uretilen" / "parcalar.json", "uretilen/parcalar.json")
        for p in sorted((KOK / "uretilen" / "parca").glob("*.dwg")):
            ekle(p, f"uretilen/parca/{p.name}")
    for p in sorted((KOK / "uretilen" / "cevrilmis").glob("*.dwg")):
        if p.stem in kimlik:
            ekle(p, f"uretilen/cevrilmis/{p.name}")
    for p in sorted((KOK / "onizleme").rglob("*")):
        if p.is_file() and (p.stem.removesuffix("_f") in kimlik or (p.parent.name == "parca" and p.stem.rsplit("_", 1)[0] in kimlik)):
            ekle(p, p.relative_to(KOK).as_posix())
    for c in k["cizimler"]:
        if not c.get("pdften"):
            ekle(asil(c["yol"]), f"Cizimler/{c['yol']}")
    ekle(PDF, PDF.name)
    z.writestr(f"{UST}/ayar.json", json.dumps({"cizim_kok": "Cizimler", "tedarikci_pdf": PDF.name}, ensure_ascii=False, indent=1))
    z.writestr(f"{UST}/BENI_OKU.txt", BENI_OKU.encode("utf-8-sig"))
print(f"{CIKTI.name}: {CIKTI.stat().st_size / 1e6:.1f} MB")
