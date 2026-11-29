"""Bütünlük denetimi: python -X utf8 _calisma/katalog_denetim.py   (yalnız okur; DWG kopyası geçici klasörde açılır)

Katalog: kimlik tekil mi, önizleme var mı, seçim yolu boş mu, asıl dosya hâlâ aynı mı.
Üretilen her DWG: AutoCAD konsolu açabiliyor mu, nesne sayısı, birim mm mi, formatın dışında katman var mı, Türkçe yazı bozuk mu.
"""
import collections
import hashlib
import json
import logging
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

logging.disable(logging.WARNING)
KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))
sys.dont_write_bytecode = True
from ezdxf import recover  # noqa: E402
from cizim_isle import ACCORE, CIZIM_KOK, kisa_yol  # noqa: E402

k = json.loads((KOK / "uretilen" / "katalog.json").read_text(encoding="utf-8"))
C = k["cizimler"]
sorun = []
kim = collections.Counter(c["id"] for c in C)
sorun += [f"Çift kimlik: {a}" for a, n in kim.items() if n > 1]
for c in C:
    i = c["id"]
    tamam = (c.get("cevrim") or {}).get("durum") == "tamam"
    if not (KOK / "onizleme" / "png" / f"{i}.png").exists() and not (KOK / "onizleme" / "png" / f"{i}_f.png").exists() and not c.get("hata"):
        sorun.append(f"Önizleme yok: {c['ad']}")
    if tamam and not (KOK / "uretilen" / "cevrilmis" / f"{i}.dwg").exists():
        sorun.append(f"Formatlı DWG yok: {c['ad']}")
    if tamam and not (KOK / "onizleme" / "svg" / f"{i}_f.svg").exists():
        sorun.append(f"Formatlı önizleme yok: {c['ad']}")
    for r in c["kayitlar"]:
        if not all(r.get(a) for a in ("kategori", "alt_kategori", "marka", "urun")):
            sorun.append(f"Eksik seçim: {c['ad']}")
print(f"katalog: {len(C)} çizim, {sum(1 for c in C if c.get('pdften'))} PDF kaynaklı, {sum(1 for c in C if (c.get('cevrim') or {}).get('durum') == 'tamam')} formatlı, sorun listesi {k['sorunlar']}")

env = {x["yol"]: x["md5"] for x in json.loads((KOK / "uretilen" / "envanter.json").read_text(encoding="utf-8"))}
fark = 0
for p in CIZIM_KOK.rglob("*"):
    if p.is_file() and p.suffix.lower() in (".dwg", ".dxf"):
        fark += env.get(unicodedata.normalize("NFC", p.relative_to(CIZIM_KOK).as_posix())) != hashlib.md5(p.read_bytes()).hexdigest()
print(f"asıl dosya: {len(env)}, değişen {fark}")
if fark:
    sorun.append(f"{fark} asıl dosya değişmiş")

IZINLI = {"0", "Defpoints", "A_ANNO_DIM_EXT_H"}
is_k = kisa_yol(tempfile.gettempdir()) / "autocad_katalog" / "denetim"
is_k.mkdir(parents=True, exist_ok=True)
hedefler = [c for c in C if (c.get("cevrim") or {}).get("durum") == "tamam"]


def bak(c):
    i = c["id"]
    d, g, s = is_k / f"{i}.dwg", is_k / f"{i}.dxf", is_k / f"{i}.scr"
    g.unlink(missing_ok=True)
    shutil.copy2(KOK / "uretilen" / "cevrilmis" / f"{i}.dwg", d)
    s.write_text(f'FILEDIA\n0\nCMDDIA\n0\nDXFOUT\n"{g.as_posix()}"\n16\nQUIT\nY\n', encoding="ascii")
    try:
        r = subprocess.run([str(ACCORE), "/i", str(d), "/s", str(s), "/l", "en-US"], capture_output=True, timeout=240, cwd=str(is_k), stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return c, "zaman aşımı", {}
    if not g.exists():
        return c, f"AutoCAD açamadı (kod {r.returncode})", {}
    doc, _ = recover.readfile(str(g))
    m = doc.modelspace()
    say = collections.Counter(e.dxf.layer for e in m)
    n = []
    if not len(m):
        n.append("boş")
    if doc.header.get("$INSUNITS") != 4:
        n.append(f"birim {doc.header.get('$INSUNITS')}")
    yabanci = [a for a in say if not a.startswith("E_") and a not in IZINLI]
    if yabanci:
        n.append(f"format dışı katman {yabanci[:4]}")
    yazilar = [e.dxf.text for e in m.query("TEXT")]
    if any("?" in t or "�" in t for t in yazilar if c.get("pdften", {}) and c["pdften"].get("detay")):
        n.append("bozuk yazı")
    for a, beklenen in (c["cevrim"].get("dagilim") or {}).items():
        if a not in doc.layers:
            n.append(f"{a} katmanı yok")
    g.unlink(missing_ok=True)
    d.unlink(missing_ok=True)
    s.unlink(missing_ok=True)
    return c, "; ".join(n), {"nesne": len(m), "tr": sum(1 for t in yazilar if any(h in t for h in "ÇĞİÖŞÜçğıöşü"))}


with ThreadPoolExecutor(4) as h:
    sonuc = list(h.map(bak, hedefler))
kotu = [(c["ad"], n) for c, n, _ in sonuc if n]
print(f"DWG: {len(sonuc)} açıldı, sorunlu {len(kotu)}, toplam nesne {sum(o.get('nesne', 0) for _, _, o in sonuc)}, Türkçe karakterli yazı {sum(o.get('tr', 0) for _, _, o in sonuc)}")
for a, n in kotu[:30]:
    print("  ", a[:60], "→", n[:140])
    sorun.append(f"{a}: {n}")
shutil.rmtree(is_k, ignore_errors=True)
print("SONUÇ:", "TEMİZ" if not sorun else f"{len(sorun)} sorun")
for s_ in sorun[:30]:
    print("  ", s_[:170])
sys.exit(1 if sorun else 0)
