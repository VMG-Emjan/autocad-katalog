"""Ölçü testi: python -X utf8 _calisma/olcu_testi.py   (mühendis 1.3; yalnız okur, sonucu uretilen/olcu_testi.json'a yazar)

PDF'ten çıkan her yayındaki kesitin DWG'si AutoCAD'den DXF'e çevrilip yeniden okunur; beklenen ölçüyle karşılaştırılır:
  faydalı: yatay ölçü nesnesi iki ucu (kodla konur, tek başına kanıt değil) + çizginin toplam genişliği + tekrar adımı.
  hadve: trapez ve Kaset'te çizgi yüksekliği (Tedarikçi A değerine oturtuldu; ham PDF ölçümü ayrıca yazılır, asıl bilgi odur).
         panelde toplam yükseklik eksi X'in üstü: çizimden ölçülür, oturtulmaz.
  tarama: panelde dolgu taraması var mı.
  aksesuar: toplam çizgi boyu = açılım (ölçek buradan, kendini doğrular; yalnız DWG'nin bozulmadığını gösterir). sünger: genişlik 1000, adım 250.
Beklenen değerler Tedarikçi A'nın bildirdiği değerlerdir, üretim doğruluğu kanıtı değildir: PDF teknik çizim değil.
"""
import json
import logging
import math
import sys
import tempfile
from pathlib import Path

logging.disable(logging.WARNING)
KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))
sys.dont_write_bytecode = True
from ezdxf import recover  # noqa: E402
from cizim_cevir import CIKTI, acad  # noqa: E402
from cizim_isle import kisa_yol  # noqa: E402
from tanimlar import PDF_YAYINDA_DEGIL  # noqa: E402

ESIK_FAYDALI, ESIK_HADVE, ESIK_ACILIM, ESIK_GENISLIK = 0.5, 1.0, 1.0, 6.0  # mm
is_k = kisa_yol(tempfile.gettempdir()) / "autocad_katalog"


def oku(kimlik):
    gir, cik = is_k / "olc.dwg", is_k / "olc.dxf"
    gir.write_bytes((CIKTI / f"{kimlik}.dwg").read_bytes())
    cik.unlink(missing_ok=True)
    acad(gir, f'FILEDIA\n0\nCMDDIA\n0\nDXFOUT\n"{cik.as_posix()}"\n16\nQUIT\nY\n', is_k)
    doc, _ = recover.readfile(str(cik))
    return doc


def olculer(doc):
    yatay, dusey = [], []
    for e in doc.modelspace().query("DIMENSION"):
        a, b = e.dxf.defpoint2, e.dxf.defpoint3
        (dusey if abs(e.dxf.get("angle", 0) - 90) < 1 else yatay).append(round(math.dist((a.x, 0), (b.x, 0)) if abs(e.dxf.get("angle", 0) - 90) >= 1 else abs(a.y - b.y), 2))
    return yatay, dusey


def cizgiler(doc, atla=("E_DIMAN", "E_YAZI")):
    return [(e.dxf.layer, list(e.get_points("xy"))) for e in doc.modelspace().query("LWPOLYLINE") if e.dxf.layer not in atla]


def panel_hadve(doc):
    """Panelin düşey ölçüsü X kalınlığıdır. X altta duruyorsa hadve üstünde kalan, dalganın üstünde duruyorsa altında kalan."""
    e = next(e for e in doc.modelspace().query("DIMENSION") if abs(e.dxf.get("angle", 0) - 90) < 1)
    x_alt, x_ust = sorted((e.dxf.defpoint2.y, e.dxf.defpoint3.y))
    ys = [q[1] for _, n in cizgiler(doc) for q in n]
    return round(float(x_alt - min(ys) if x_alt - min(ys) > 5 else max(ys) - x_ust), 1)


d = json.loads((KOK / "uretilen" / "pdften.json").read_text(encoding="utf-8"))
a = json.loads((KOK / "uretilen" / "pdf_aksesuar.json").read_text(encoding="utf-8"))
sonuc, hata = [], 0
for p in d["urunler"]:
    if p.get("durum") != "gecti" or not p.get("id") or p["ad"] in PDF_YAYINDA_DEGIL:
        continue
    doc = oku(p["id"])
    yatay, dusey = olculer(doc)
    fay, had = p.get("faydali"), p.get("hadve")
    r = {"ad": p["ad"], "tur": p.get("tur") or "trapez", "faydali_beklenen": fay, "faydali_dwg": yatay[0] if yatay else None, "hadve_beklenen": had}
    n = []
    if not yatay or abs(yatay[0] - fay) > ESIK_FAYDALI:
        n.append(f"faydalı {yatay} / {fay}")
    panel = p.get("tur") == "panel"
    xs = [q[0] for _, m in cizgiler(doc) for q in m]
    r["genislik_dwg"] = round(float(max(xs) - min(xs)), 1)
    r["olcu_kaymasi"] = round(float(fay - max(xs)), 1)  # ölçü çizgisinin ucu kesitin sağ ucundan ne kadar dışarıda; PDF'te ölçü çizgisi kesite oturmuyor
    if fay and r["genislik_dwg"] < fay - ESIK_GENISLIK:  # bindirme payı yüzünden genişlik faydalıdan büyük olabilir, küçük olamaz
        n.append(f"genişlik {r['genislik_dwg']} < faydalı {fay}")
    if (p.get("tekrar") or {}).get("kayma_mm") and p.get("adim"):
        r["adim_beklenen"], r["adim_dwg"] = round(p["adim"]), p["tekrar"]["kayma_mm"]
        if abs(p["adim"] - p["tekrar"]["kayma_mm"]) > 3:
            n.append(f"adım {p['tekrar']['kayma_mm']} / {p['adim']}")
    if had:
        h = panel_hadve(doc) if panel else dusey[0]
        r["hadve_dwg"] = h
        r["hadve_ham_pdf"] = p.get("hadve_olcum")
        r["hadve_kaynak"] = "çizimden" if panel else "Tedarikçi A'ya oturtuldu"
        if h is None or abs(h - had) > ESIK_HADVE:
            n.append(f"hadve {h} / {had}")
    sayi = len(list(doc.modelspace().query("HATCH")))
    r["tarama"] = sayi
    if panel and not sayi:
        n.append("dolgu taraması yok")
    r["cizgi"] = len(cizgiler(doc))
    r["sorun"] = n
    hata += bool(n)
    sonuc.append(r)
for x in a:
    if x["durum"] != "gecti" or x["grup"] not in ("aksesuar", "sunger"):
        continue
    doc = oku(x["id"])
    C = cizgiler(doc)
    r = {"ad": x["ad"], "tur": x["grup"], "sorun": [], "cizgi": len(C)}
    if x["grup"] == "aksesuar":
        boy = sum(math.dist(p[:2], q[:2]) for _, m in C for p, q in zip(m, m[1:]))
        r.update(acilim_beklenen=x["cizilen_acilim"], acilim_dwg=round(boy, 1))
        if abs(boy - x["cizilen_acilim"]) > ESIK_ACILIM:
            r["sorun"].append(f"açılım {boy:.1f} / {x['cizilen_acilim']}")
    else:
        xs = [q[0] for _, m in C for q in m]
        gen = max(xs) - min(xs)
        r.update(faydali_beklenen=1000, faydali_dwg=round(gen, 1), adimlar=x["adimlar"], yukseklik_dwg=x["yukseklik"])
        if abs(gen - 1000) > ESIK_FAYDALI or any(abs(v - 250) > 3 for v in x["adimlar"]):
            r["sorun"].append(f"genişlik {gen:.1f}, adım {x['adimlar']}")
    hata += bool(r["sorun"])
    sonuc.append(r)
(KOK / "uretilen" / "olcu_testi.json").write_text(json.dumps(sonuc, ensure_ascii=False, indent=1), encoding="utf-8")
for r in sonuc:
    print(f"{'SORUN' if r['sorun'] else 'tamam':5s} {r['ad']:34s} " + " ".join(f"{a}={r[a]}" for a in ("faydali_beklenen", "genislik_dwg", "olcu_kaymasi", "adim_beklenen", "adim_dwg", "hadve_beklenen", "hadve_dwg", "hadve_ham_pdf", "hadve_kaynak", "acilim_beklenen", "acilim_dwg", "tarama", "cizgi") if r.get(a) is not None) + (" | " + "; ".join(r["sorun"]) if r["sorun"] else ""))
print(f"\nSONUÇ: {len(sonuc)} kesit, {hata} sorunlu")
sys.exit(1 if hata else 0)
