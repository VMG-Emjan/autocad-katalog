"""example.com ürün sayfalarından teknik tabloyu, broşür ve teknik görsel bağlantısını çeker → uretilen/tedarikci.json

python -X utf8 tedarikci_cek.py
Görsel / PDF indirilmez, yalnız bağlantısı tutulur. Ürün listesi tanimlar.TEDARIKCI_URUNLER'den gelir.
"""
import html
import json
import re
import urllib.request
from pathlib import Path

from tanimlar import TEDARIKCI_URUNLER

KOK = Path(__file__).resolve().parent
TABAN = "https://www.example.com"
BASLIK = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0) AutoCAD-Urun-Katalogu/1.0"}


def temiz(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def oku(sayfa):
    istek = urllib.request.Request(f"{TABAN}/tr/{sayfa}", headers=BASLIK)
    with urllib.request.urlopen(istek, timeout=30) as y:
        return y.read().decode("utf-8", errors="ignore")


def ayikla(h):
    tablo = []
    t = re.search(r"(?s)<table.*?</table>", h)  # ilk tablo teknik özellikler
    if t:
        for tr in re.findall(r"(?s)<tr.*?</tr>", t.group(0)):
            hucre = [temiz(c) for c in re.findall(r"(?s)<t[dh][^>]*>(.*?)</t[dh]>", tr)]
            if any(hucre):
                tablo.append(hucre)
    return {
        "teknik": tablo,
        "brosur": sorted(set(TABAN + x for x in re.findall(r"/files/[^\"']+\.pdf", h))),
        "gorsel": sorted(set(TABAN + x for x in re.findall(r"/images/[^\"']+", h))),
    }


def main():
    sonuc = {}
    for u in (x for x in TEDARIKCI_URUNLER if x["sayfa"]):  # yalnız PDF'te olanların site sayfası yok
        try:
            sonuc[u["sayfa"]] = {"url": f"{TABAN}/tr/{u['sayfa']}", **ayikla(oku(u["sayfa"]))}
            print("tamam", u["sayfa"], len(sonuc[u["sayfa"]]["teknik"]), "satır")
        except OSError as h:
            sonuc[u["sayfa"]] = {"url": f"{TABAN}/tr/{u['sayfa']}", "hata": str(h), "teknik": [], "brosur": [], "gorsel": []}
            print("HATA", u["sayfa"], h)
    (KOK / "uretilen").mkdir(exist_ok=True)
    (KOK / "uretilen" / "tedarikci.json").write_text(json.dumps(sonuc, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
