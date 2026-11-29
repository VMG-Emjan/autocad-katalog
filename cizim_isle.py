"""Teknik Çizim klasörünü işler: DWG → DXF (AutoCAD konsolu, geçici kopyada) → yazı / ölçü okuma + önizleme.

python -X utf8 cizim_isle.py            değişen ya da yeni dosyaları işler (md5 ile)
python -X utf8 cizim_isle.py --hepsi    hepsini yeniden işler

Asıl dosyalara yazmaz: her çizim geçici klasöre ASCII adla kopyalanır (AutoCAD betiği Türkçe yolu okuyamaz).
Çıktı: uretilen/envanter.json · onizleme/png/<id>.png · onizleme/svg/<id>.svg
Kimlik (id) dosya içeriğinden değil yoldan gelir, dosya güncellenince kimliği değişmez.
"""
import argparse
import collections
import ctypes
import hashlib
import json
import logging
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

logging.disable(logging.WARNING)  # ezdxf DIMASSOC vb. uyarıları ekrana boğmasın

KOK = Path(__file__).resolve().parent
AYAR = json.loads((KOK / "ayar.json").read_text(encoding="utf-8"))
CIZIM_KOK = Path(AYAR["cizim_kok"])
ACCORE = Path(AYAR["accoreconsole"])
ENVANTER = KOK / "uretilen" / "envanter.json"
UZANTILAR = {".dwg", ".dxf"}


def nfc(s):
    return unicodedata.normalize("NFC", s)


def kisa_yol(p):
    """Türkçe harfli yolu 8.3 biçimine çevirir; AutoCAD betiği yalnız ASCII yolla çalışıyor."""
    tampon = ctypes.create_unicode_buffer(1024)
    n = ctypes.windll.kernel32.GetShortPathNameW(str(p), tampon, 1024)
    return Path(tampon.value) if n else Path(p)


def kimlik(goreli):
    return "c" + hashlib.sha1(nfc(goreli).encode("utf-8")).hexdigest()[:10]


def dxfe_cevir(kaynak, is_klasoru, md5):
    """DWG'nin geçici kopyasını DXF'e çevirir; önbellekte varsa yeniden çevirmez."""
    hedef = is_klasoru / f"{md5}.dxf"
    if hedef.exists() and hedef.stat().st_size:
        return hedef, None
    if kaynak.suffix.lower() == ".dxf":
        shutil.copy2(kaynak, hedef)
        return hedef, None
    kopya = is_klasoru / f"{md5}.dwg"
    shutil.copy2(kaynak, kopya)
    betik = is_klasoru / f"{md5}.scr"
    betik.write_text(f'FILEDIA\n0\nCMDDIA\n0\nDXFOUT\n"{hedef.as_posix()}"\n16\nQUIT\nY\n', encoding="ascii")
    try:
        r = subprocess.run([str(ACCORE), "/i", str(kopya), "/s", str(betik), "/l", "en-US"],
                           capture_output=True, timeout=240, cwd=str(is_klasoru), stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return None, "AutoCAD konsolu zaman aşımına uğradı"
    finally:
        kopya.unlink(missing_ok=True)
        betik.unlink(missing_ok=True)
    if hedef.exists() and hedef.stat().st_size:
        return hedef, None
    return None, "DXF üretilemedi: " + r.stdout.decode("utf-16-le", errors="ignore")[-200:]


def olcu_temizle(v):
    from ezdxf.tools.text import plain_mtext
    s = plain_mtext(str(v)).replace("<>", "").strip()
    try:
        return format(round(float(s), 2), "g").replace(".", ",") if s else ""
    except ValueError:
        return s


def oku(doc, yerlesim):
    """Yazılar, ölçüler, birim, sınır. INSERT'lerin içine 3 düzey iner."""
    yazi, olcu = [], collections.Counter()

    def gez(varliklar, derinlik=0):
        for e in varliklar:
            t = e.dxftype()
            try:
                if t == "TEXT" or t == "ATTRIB":
                    yazi.append(e.dxf.text)
                elif t == "MTEXT":
                    yazi.append(e.plain_text())
                elif t == "DIMENSION":
                    metin = e.dxf.get("text", "")
                    olc = e.dxf.get("actual_measurement", None)
                    d = metin if metin not in ("", "<>") else (round(olc, 2) if olc is not None else None)
                    if d is not None:
                        d = olcu_temizle(d)
                        if d:
                            olcu[d] += 1
                elif t == "INSERT":
                    for a in e.attribs:
                        yazi.append(a.dxf.text)
                    if derinlik < 3 and e.dxf.name in doc.blocks:
                        gez(doc.blocks[e.dxf.name], derinlik + 1)
            except Exception:
                continue  # bozuk tek varlık çizimi düşürmesin

    gez(yerlesim)
    temiz = []
    for t in yazi:
        t = re.sub(r"\s+", " ", str(t).replace("%%U", "").replace("%%u", "")).strip()
        if len(t) > 1 and t not in temiz and not t.isdigit():
            temiz.append(t)
    return temiz[:80], list(olcu)[:40]


def onizle(doc, yerlesim, kutu, kimlik_):
    from ezdxf.addons.drawing import Frontend, RenderContext, layout as L
    from ezdxf.addons.drawing.config import BackgroundPolicy, ColorPolicy, Configuration, LineweightPolicy
    from ezdxf.addons.drawing.pymupdf import PyMuPdfBackend
    from ezdxf.addons.drawing.svg import SVGBackend

    for st in doc.styles:  # SHX yok: bilinmeyen yazı tipleri kutucuk çıkıyor, hepsi Arial'a
        st.dxf.font = "arial.ttf"
        st.dxf.bigfont = ""
    ayar = Configuration(background_policy=BackgroundPolicy.WHITE, color_policy=ColorPolicy.MONOCHROME_LIGHT_BG,
                         lineweight_policy=LineweightPolicy.ABSOLUTE)
    gen, yuk = max(kutu.size.x, 1e-6), max(kutu.size.y, 1e-6)
    w, h = (300, max(60, 300 * yuk / gen)) if gen >= yuk else (max(60, 300 * gen / yuk), 300)
    sayfa = L.Page(w, h, L.Units.mm, margins=L.Margins.all(3))
    cizgi = L.Settings(fit_page=True, max_stroke_width=0.0012, min_stroke_width=0.0003, fixed_stroke_width=0.0005)

    svg = SVGBackend()
    Frontend(RenderContext(doc), svg, config=ayar).draw_layout(yerlesim)
    (KOK / "onizleme" / "svg" / f"{kimlik_}.svg").write_text(svg.get_string(sayfa, settings=cizgi), encoding="utf-8")
    png = PyMuPdfBackend()
    Frontend(RenderContext(doc), png, config=ayar).draw_layout(yerlesim)
    (KOK / "onizleme" / "png" / f"{kimlik_}.png").write_bytes(png.get_pixmap_bytes(sayfa, fmt="png", dpi=96, settings=cizgi))


def isle(dxf, goreli, kimlik_, md5, boyut):
    from ezdxf import bbox, recover
    k = {"id": kimlik_, "yol": goreli, "md5": md5, "boyut": boyut, "ad": Path(goreli).name}
    doc, _ = recover.readfile(str(dxf))
    yerlesim, k["kaynak_alan"] = doc.modelspace(), "model"
    if not len(yerlesim):  # bazı üretici dosyalarında çizim paftada
        en = max((l for l in doc.layouts if l.name != "Model"), key=len, default=None)
        if en is not None and len(en):
            yerlesim, k["kaynak_alan"] = en, "pafta:" + en.name
    kutu = bbox.extents(yerlesim, fast=True)
    if not kutu.has_data:
        k["hata"] = "çizim boş"
        return k
    k["varlik_sayisi"] = len(yerlesim)
    k["genislik"], k["yukseklik"] = round(kutu.size.x, 1), round(kutu.size.y, 1)
    k["birim"] = doc.header.get("$INSUNITS", 0)
    k["yazilar"], k["olculer"] = oku(doc, yerlesim)
    k["parmak_izi"] = hashlib.md5(json.dumps([k["varlik_sayisi"], k["genislik"], k["yukseklik"], k["yazilar"],
                                             k["olculer"]], ensure_ascii=False).encode()).hexdigest()[:12]
    try:
        onizle(doc, yerlesim, kutu, kimlik_)
    except Exception as hata:
        k["hata"] = "önizleme üretilemedi: " + repr(hata)[:160]
    return k


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hepsi", action="store_true")
    a = ap.parse_args()
    if not CIZIM_KOK.is_dir():
        sys.exit(f"Çizim klasörü yok: {CIZIM_KOK} (ayar.json → cizim_kok)")
    if not ACCORE.is_file():
        sys.exit(f"AutoCAD konsolu yok: {ACCORE} (ayar.json → accoreconsole)")
    for alt in ("uretilen", "onizleme/png", "onizleme/svg"):
        (KOK / alt).mkdir(parents=True, exist_ok=True)

    eski = {}
    if ENVANTER.exists() and not a.hepsi:
        eski = {k["id"]: k for k in json.loads(ENVANTER.read_text(encoding="utf-8"))}

    dosyalar = []
    for p in sorted(CIZIM_KOK.rglob("*")):
        if p.is_file() and p.suffix.lower() in UZANTILAR:
            goreli = nfc(p.relative_to(CIZIM_KOK).as_posix())
            dosyalar.append((p, goreli, kimlik(goreli), hashlib.md5(p.read_bytes()).hexdigest(), p.stat().st_size))

    is_klasoru = kisa_yol(tempfile.gettempdir()) / "autocad_katalog"
    is_klasoru.mkdir(exist_ok=True)
    yapilacak = [d for d in dosyalar if eski.get(d[2], {}).get("md5") != d[3]]
    print(f"{len(dosyalar)} dosya, {len(yapilacak)} işlenecek")

    with ThreadPoolExecutor(4) as havuz:
        ceviriler = list(havuz.map(lambda d: dxfe_cevir(d[0], is_klasoru, d[3]), yapilacak))

    sonuc = {k: v for k, v in eski.items() if k in {d[2] for d in dosyalar}}
    for d, (dxf, hata) in zip(yapilacak, ceviriler):
        p, goreli, kimlik_, md5, boyut = d
        if hata:
            sonuc[kimlik_] = {"id": kimlik_, "yol": goreli, "md5": md5, "boyut": boyut, "ad": p.name, "hata": hata}
        else:
            try:
                sonuc[kimlik_] = isle(dxf, goreli, kimlik_, md5, boyut)
            except Exception as h:
                sonuc[kimlik_] = {"id": kimlik_, "yol": goreli, "md5": md5, "boyut": boyut, "ad": p.name,
                                  "hata": repr(h)[:200]}
        print(kimlik_, goreli[-60:], sonuc[kimlik_].get("hata", "tamam"), flush=True)

    # silinen dosyanın önizlemesi kalmasın
    for tur, uz in (("png", ".png"), ("svg", ".svg")):
        for f in (KOK / "onizleme" / tur).glob("*" + uz):
            if f.stem not in sonuc:
                f.unlink()
    liste = sorted(sonuc.values(), key=lambda k: k["yol"])
    ENVANTER.write_text(json.dumps(liste, ensure_ascii=False, indent=1), encoding="utf-8")
    print("bitti:", len(liste), "çizim,", sum(1 for k in liste if k.get("hata")), "hatalı")


if __name__ == "__main__":
    main()
