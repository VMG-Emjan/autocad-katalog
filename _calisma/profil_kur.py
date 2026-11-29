"""Tek kesitli gerçek DWG'lerden en kesit (ön görünüş) tablosu: python -X utf8 _calisma/profil_kur.py → uretilen/profiller.json

Yalnız aşağıdaki liste: kendi gözümüzle tek kesit olduğunu gördüğümüz dosyalar. PDF'ten gelen kesit giremez (mühendis: baz alınamaz).
Pafta dosyaları (birden çok kesit, yazı, antet) giremez; çıkarılana kadar o ürün şematik ön görünüş alır.
Kutu: ölçü ve yazı hariç panel geometrisi. Şablon kesiti bu kutuya göre hizalar.
"""
import ctypes
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from ezdxf import bbox, recover

KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))
AYAR = json.loads((KOK / "ayar.json").read_text(encoding="utf-8"))
LISTE = sys.argv[1:] or json.loads((KOK / "_calisma" / "profil_listesi.json").read_text(encoding="utf-8"))
DISI = ("E_DIMAN", "E_ÖLÇÜ", "E_YAZI", "E_NOTE", "E_LABEL", "E_BLOK")


def kisa(p):
    b = ctypes.create_unicode_buffer(600)
    ctypes.windll.kernel32.GetShortPathNameW(str(p), b, 600)
    return Path(b.value)


is_k = kisa(tempfile.gettempdir()) / "autocad_katalog" / "profil"
is_k.mkdir(parents=True, exist_ok=True)
sonuc = {}
for i in LISTE:
    g = KOK / "uretilen" / "cevrilmis" / f"{i}.dwg"
    shutil.copy2(g, is_k / "k.dwg")
    (is_k / "k.dxf").unlink(missing_ok=True)
    (is_k / "c.scr").write_text(f'(setvar "FILEDIA" 0)\n(command "_.DXFOUT" "{(is_k / "k.dxf").as_posix()}" "_V" "2018" "16")\n_.QUIT\n_Y\n', encoding="cp1254")
    subprocess.run([AYAR["accoreconsole"], "/i", str(is_k / "k.dwg"), "/s", str(is_k / "c.scr"), "/l", "en-US"], capture_output=True, timeout=200, cwd=str(is_k), stdin=subprocess.DEVNULL)
    doc, _ = recover.readfile(str(is_k / "k.dxf"))
    ms = doc.modelspace()
    panel = [e for e in ms if e.dxf.layer not in DISI and e.dxftype() not in ("TEXT", "MTEXT", "DIMENSION", "INSERT")]
    kp, ka = bbox.extents(panel, fast=True), bbox.extents(ms, fast=True)
    sonuc[i] = {"kutu": [round(v, 2) for v in (kp.extmin.x, kp.extmin.y, kp.extmax.x, kp.extmax.y)],
                "tum": [round(v, 2) for v in (ka.extmin.x, ka.extmin.y, ka.extmax.x, ka.extmax.y)],
                "katmanlar": sorted({e.dxf.layer for e in ms}), "nesne": len(ms)}
    k = sonuc[i]["kutu"]
    print(i, "panel", round(k[2] - k[0]), "x", round(k[3] - k[1]), "| tüm", round(ka.size.x), "x", round(ka.size.y), "|", sonuc[i]["katmanlar"], sonuc[i]["nesne"])
shutil.rmtree(is_k, ignore_errors=True)
eski = json.loads((KOK / "uretilen" / "profiller.json").read_text(encoding="utf-8")) if (KOK / "uretilen" / "profiller.json").exists() else {}
for i, v in sonuc.items():  # kalınlık ve en elle girilir, ölçümle ezilmez
    v.update({a: eski[i][a] for a in ("kalinlik", "en", "yon", "ty", "pir") if a in eski.get(i, {})})
(KOK / "uretilen" / "profiller.json").write_text(json.dumps({**eski, **sonuc}, ensure_ascii=False, indent=1), encoding="utf-8")
