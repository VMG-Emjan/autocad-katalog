"""Tedarikçi A kataloğu PDF'inin mimari detay sayfalarını çıkarır → uretilen/tedarikci_pdf.json

python -X utf8 tedarikci_pdf.py
PDF kopyalanmaz: ayar.json → tedarikci_pdf yolundan okunur, ekrandan sayfa bağlantısıyla açılır.
Detay başlığı ve ürün eşleşmesi sayfanın yazısından gelir; yazısında ürün geçmeyen sayfa hiçbir ürüne bağlanmaz.
"""
import json
import re
from pathlib import Path

import pymupdf

KOK = Path(__file__).resolve().parent
ANAHTARLAR = ("KOMBİ", "FİBRO", "PRF-100", "KASET", "TRAPEZ", "ÇATI PANELİ", "CEPHE PANELİ", "MEMBRAN")
ILK, SON = 1, 9999  # mimari detaylar bölümü: kendi kataloğunuzun sayfa aralığını girin


def main():
    yol = json.loads((KOK / "ayar.json").read_text(encoding="utf-8"))["tedarikci_pdf"]
    d = pymupdf.open(yol)
    liste = []
    for i in range(ILK - 1, SON):
        satirlar = [s.strip() for s in d[i].get_text().splitlines() if s.strip()]
        temiz = [s for s in satirlar if "Detaylarda" not in s and "example.com" not in s and not s.isdigit() and not s.startswith("•")]
        baslik = next((s for s in temiz if "DETAY" in s and s != "MİMARİ DETAYLAR" and s != "MİMARI DETAYLAR"), None)
        if not baslik:
            continue
        metin = " ".join(satirlar).replace("i̇", "i").upper()
        liste.append({"sayfa": i + 1, "baslik": re.sub(r"^\d+(\.\d+)*\s*", "", baslik), "anahtar": [a for a in ANAHTARLAR if a in metin]})
    (KOK / "uretilen" / "tedarikci_pdf.json").write_text(json.dumps({"sayfa_sayisi": len(d), "detaylar": liste}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(len(liste), "detay sayfası;", sum(1 for x in liste if not x["anahtar"]), "tanesinde ürün adı geçmiyor")


if __name__ == "__main__":
    main()
