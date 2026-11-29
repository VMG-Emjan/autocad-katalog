"""Paketi ayrı klasöre açar, ek paketsiz (-S) başlatır, her çizimi gerçekten ister: python -X utf8 _calisma/paket_sina.py"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
ZIP = KOK / "AutoCAD-Urun-Katalogu.zip"
PORT = 8799
T = f"http://127.0.0.1:{PORT}"
hata = []
gecici = Path(tempfile.mkdtemp(prefix="katalog paket "))


def al(y):
    try:
        with urllib.request.urlopen(T + y, timeout=30) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as h:
        return h.code, h.read()


def yaz(y, g):
    q = urllib.request.Request(T + y, json.dumps(g).encode(), {"Content-Type": "application/json", "Origin": T})
    with urllib.request.urlopen(q, timeout=30) as r:
        return json.load(r)


try:
    with zipfile.ZipFile(ZIP) as z:
        print("bozuk:", z.testzip(), "| dosya:", len(z.namelist()))
        adlar = z.namelist()
        z.extractall(gecici)
    kok = gecici / "AutoCAD Urun Katalogu"
    # gizli içerik: kullanıcı yolu, kişi adı, sunucu adresi metin dosyalarında olmamalı
    desen = re.compile(os.environ.get("GIZLI_DESEN", r"<KULLANICI_ADI>|<SUNUCU_IP>|<PAYLASIM_YOLU>"))
    for p in kok.rglob("*"):
        if p.suffix.lower() in (".py", ".js", ".html", ".css", ".json", ".txt", ".bat", ".svg") and p.is_file():
            bul = desen.findall(p.read_text(encoding="utf-8", errors="ignore"))
            if bul:
                hata.append(f"metin taraması {p.relative_to(kok)}: {sorted(set(bul))}")
    for yasak in ("_yedek", "KARARLAR.md", "MUHENDIS_SORULARI.md", "tanimlar.py", "kaynak/", "_calisma", ".claude"):
        if any(yasak in a for a in adlar):
            hata.append(f"pakette olmaması gereken: {yasak}")
    s = subprocess.Popen([sys.executable, "-X", "utf8", "-S", "sunucu.py", "--port", str(PORT), "--kuru"], cwd=kok, stdout=subprocess.DEVNULL, stderr=open(gecici / "gunluk.txt", "w", encoding="utf-8"))
    for _ in range(40):
        try:
            if al("/")[0] == 200:
                break
        except Exception:
            time.sleep(.5)
    else:
        raise SystemExit("sunucu açılmadı: " + (gecici / "gunluk.txt").read_text(encoding="utf-8", errors="ignore")[:2000])
    try:
        k = json.loads(al("/api/katalog")[1])["cizimler"]
        print("çizim:", len(k))
        ozgun = format_ = 0
        for c in k:
            i = c["id"]
            d, v = al(f"/indir/{i}")
            if d != 200 or not (v.startswith(b"AC10") or (c["ad"].lower().endswith(".dxf") and b"SECTION" in v[:40])):
                hata.append(f"özgün dosya {c['ad']}: {d} {v[:60]!r}")
            else:
                ozgun += 1
            if c.get("cevrim") and c["cevrim"].get("durum") == "tamam":
                d, v = al(f"/indir/{i}?surum=format")
                if d != 200 or not v.startswith(b"AC10"):
                    hata.append(f"formatlı DWG {c['ad']}: {d}")
                else:
                    format_ += 1
            uzanti = "_f" if c.get("pdften") else ""
            for t in ("png", "svg"):
                d, _ = al(f"/onizleme/{t}/{i}{uzanti}.{t}")
                if d != 200:
                    hata.append(f"önizleme {t} {c['ad']}: {d}")
        print("DWG indirildi: özgün", ozgun, "formatlı", format_)
        d, v = al("/katalog.pdf")
        print("PDF:", d, round(len(v) / 1e6, 1), "MB")
        if d != 200 or not v.startswith(b"%PDF"):
            hata.append("PDF açılmadı")
        print("kapsam:", len(json.loads(al("/api/kapsam")[1])))
        a = yaz("/api/ac", {"id": k[0]["id"], "surum": "ozgun"})
        print("aç (kuru):", a.get("kuru"), a.get("kopya"))
        if not a.get("kuru"):
            hata.append("kuru çalışmadı")
        print("arayüz:", al("/app.js")[0], al("/stil.css")[0])
        s1 = yaz("/api/sablon", {"cevaplar": {"kategori": "Sandviç Paneller", "alt_kategori": "Çatı Panelleri", "marka": "Tedarikçi A", "urun": "Poliüretan/PIR Yalıtımlı Çatı Paneli", "tip": "PNL-C1005", "kalinlik": "80"}, "boy": "2500"})
        s2 = yaz("/api/panoya", {"cevaplar": {"kategori": "Sandviç Paneller", "alt_kategori": "Çatı Panelleri", "marka": "Tedarikçi A", "urun": "Poliüretan/PIR Yalıtımlı Çatı Paneli", "tip": "PNL-C1005", "kalinlik": "80"}, "boy": "2500"})
        d, v = al(s2["indir"])
        print("şablon (ek paketsiz):", s1["mod"], s1["boy"], d, v[:6])
        if s1["mod"] != "panel" or d != 200 or not v.startswith(b"AC10"):
            hata.append("şablon üretilemedi")
    finally:
        s.terminate()
        s.wait(10)
finally:
    shutil.rmtree(gecici, ignore_errors=True)
    shutil.rmtree(Path(tempfile.gettempdir()) / "autocad_katalog_kuru", ignore_errors=True)
print("SONUÇ:", "TEMİZ" if not hata else f"{len(hata)} SORUN")
for h in hata[:25]:
    print(" ", h)
sys.exit(1 if hata else 0)
