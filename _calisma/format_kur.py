"""AS-BUILD formatından şablonların başladığı tanım dosyası: python -X utf8 _calisma/format_kur.py → uretilen/format_tanim.dwg

Mühendis: çizim gösteriminde ana kaynak AS-BUILD formatı (katmanlar, çizgi tipleri, ölçü stili, taramalar).
Format bir lejant paftası; içinde antet ve adı kişi adı olan bir ölçü stili var. Bunlar tanım dosyasına girmez:
- boş çizime format "-INSERT *" ile alınır (başlık alanları ve yerleşimler gelmez), bütün nesneler silinir;
- E_PANEL geçerli ölçü stili yapılıp kullanılmayan ölçü stilleri, bloklar, antet katmanı temizlenir.
Kalan: katmanlar (renk, kalınlık, çizgi tipi, şeffaflık), BATTING çizgi tipi, E_PANEL ölçü stili, yazı stilleri.
Kaynak DWG kişi adı içerdiği için kaynak/ altında durur ve depoya girmez.
"""
import ctypes
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
AYAR = json.loads((KOK / "ayar.json").read_text(encoding="utf-8"))
KAYNAK = Path(AYAR.get("as_build_format") or KOK / "kaynak" / "AS-BUILD FORMAT.dwg")
KOPYA = KOK / "kaynak" / "as_build_format.dwg"
HEDEF = KOK / "uretilen" / "format_tanim.dwg"
IZINLI_OLCU = {"Standard", "E_PANEL", "Annotative"}


def kisa(p):
    b = ctypes.create_unicode_buffer(600)
    ctypes.windll.kernel32.GetShortPathNameW(str(p), b, 600)
    return Path(b.value)


def konsol(girdi, betik, k):
    (k / "is.scr").write_text(betik, encoding="cp1254")
    subprocess.run([AYAR["accoreconsole"], "/i", str(girdi), "/s", str(k / "is.scr"), "/l", "en-US"], capture_output=True, timeout=240, cwd=str(k), stdin=subprocess.DEVNULL)


if KAYNAK.is_file():
    shutil.copy2(KAYNAK, KOPYA)
if not KOPYA.is_file():
    sys.exit(f"Format dosyası yok: {KAYNAK}")
k = kisa(tempfile.gettempdir()) / "autocad_katalog" / "format"
shutil.rmtree(k, ignore_errors=True)
k.mkdir(parents=True)
shutil.copy2(KOPYA, k / "f.dwg")
(k / "bos.dxf").write_text("0\nSECTION\n2\nENTITIES\n0\nENDSEC\n0\nEOF\n", encoding="ascii")
cikti = k / "t.dwg"
konsol(k / "bos.dxf", "\n".join([
    '(setvar "CMDECHO" 0)', '(setvar "FILEDIA" 0)', '(setvar "INSUNITS" 4)', '(setvar "MEASUREMENT" 1)',
    f'(command "_.-INSERT" "*{(k / "f.dwg").as_posix()}" "0,0" "1" "0")',
    '(if (setq s (ssget "_X")) (command "_.ERASE" s ""))',
    '(setvar "CLAYER" "0")',
    '(command "_.-DIMSTYLE" "_R" "E_PANEL")',
    *['(command "_.-PURGE" "_B" "*" "_N")', '(command "_.-PURGE" "_D" "*" "_N")'] * 3,
    '(command "_.-PURGE" "_LA" "E_ANTET,A_ANNO_DIM_EXT_H" "_N")',
    f'(command "_.SAVEAS" "2018" "{cikti.as_posix()}")', "_.QUIT", "_Y", ""]), k)
if not cikti.is_file():
    sys.exit("Tanım dosyası üretilemedi")

# Denetim: nesne yok, izinsiz ölçü stili yok, gereken katmanlar var. Adlar yalnız izinli kümedeyse yazılır.
konsol(cikti, f'(setvar "FILEDIA" 0)\n(command "_.DXFOUT" "{(k / "t.dxf").as_posix()}" "_V" "2018" "16")\n_.QUIT\n_Y\n', k)
from ezdxf import recover  # noqa: E402  (yalnız geliştirme denetimi)
doc, _ = recover.readfile(str(k / "t.dxf"))
olcu = {s.dxf.name for s in doc.dimstyles}
katman = {l.dxf.name for l in doc.layers}
nesne = len(doc.modelspace()) + sum(len(l) for l in doc.layouts if l.name != "Model")
bloklar = [b.name for b in doc.blocks if not b.name.startswith(("*", "_"))]
gerekli = {"E_ÇATI PANELİ", "E_CEPHE PANELİ", "E_LABEL", "E_DIMAN", "E_TASYUNU", "E_PIR-PUR", "E_MEMBRAN", "E_DUSUM", "E_HATCH", "E_TRAPEZ"}
hata = []
if nesne:
    hata.append(f"{nesne} nesne kaldı")
if olcu - IZINLI_OLCU:
    hata.append(f"izinsiz ölçü stili kaldı ({len(olcu - IZINLI_OLCU)} adet)")
if bloklar:
    hata.append(f"{len(bloklar)} blok kaldı")
if gerekli - katman:
    hata.append(f"eksik katman: {sorted(gerekli - katman)}")
if {"E_ANTET", "A_ANNO_DIM_EXT_H"} & katman:
    hata.append("antet katmanı kaldı")
e = doc.dimstyles.get("E_PANEL")
print("ölçü stilleri:", sorted(olcu & IZINLI_OLCU), "| katman:", len(katman), "| nesne:", nesne)
print("E_PANEL:", {a: e.dxf.get(a) for a in ("dimtxt", "dimasz", "dimgap", "dimexo", "dimexe", "dimdec", "dimtad")})
h = doc.layers.get("E_HATCH")
print("E_HATCH şeffaflık:", round(h.transparency, 2) if h is not None else None)
if hata:
    sys.exit("SORUN: " + "; ".join(hata))
shutil.copy2(cikti, HEDEF)
shutil.rmtree(k, ignore_errors=True)
print("tamam:", HEDEF.relative_to(KOK), round(HEDEF.stat().st_size / 1024), "KB")
