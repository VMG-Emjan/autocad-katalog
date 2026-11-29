"""Tedarikçi A kataloğu PDF'indeki 52 mimari detayı formatlı DWG'ye çevirir (KARARLAR 22).

python -X utf8 pdf_detay.py                  hepsi
python -X utf8 pdf_detay.py 1 12 19          yalnız bu detay numaraları

PDF her sayfada "Ölçeksizdir" der: çizim ölçüsüzdür, yalnız şablon olarak kullanılır. Yazılar gerçek yazı olarak taşınır.
Katman ayrımı şekilden (kaba): ok ucu ve kılavuz çizgi E_NOTE, dalgalı döngü E_TASYUNU, küçük altıgen E_PIR-PUR, koyu dolu kalın şekil E_AKSESUAR BYL., kalan E_BLOK.
Doğrulama: DWG yeniden okunur, PDF sayfasının çizgileriyle piksel olarak karşılaştırılır; %96 altı yayımlanmaz.
"""
import collections
import hashlib
import io
import json
import math
import re
import shutil
import sys
import tempfile

import ezdxf
import pymupdf
from ezdxf import recover
from ezdxf.path import make_path
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from cizim_cevir import CIKTI, FORMAT, acad, katmanlari_kur, onizle
from cizim_isle import KOK, kisa_yol
from pdf_cikar import AYAR

SONUC = KOK / "uretilen" / "pdf_detay.json"
# UYDURMA ÖRNEK koordinatlar: gerçek bir katalog PDF'ine ait değildir; kendi PDF'inize göre doldurun.
ILK, SON = 10, 12
BANT = (150, 740)
K = 5.0  # mm/pt: yalnız AutoCAD'de makul boyda açılsın diye; ölçü değildir
KAPSAMA_ESIK = 96.0
GRUP = [("Çatı Paneli Detayları", [1, 2]), ("Cephe Paneli Detayları", [3])]
KATEGORI = "Mimari Detaylar"


def grup_adi(no):
    return next(a for a, l in GRUP if no in l)


def yol_parcalari(x):
    """Şeklin alt yolları: [(noktalar, kapalı)]; eğriler kırık çizgiye çevrilir."""
    cik, on, son = [], [], None

    def bit():
        nonlocal on
        if len(on) >= 2:
            cik.append(on)
        on = []

    for i in x["items"]:
        if i[0] == "re":
            bit()
            r = i[1]
            cik.append([(r.x0, r.y0), (r.x1, r.y0), (r.x1, r.y1), (r.x0, r.y1), (r.x0, r.y0)])
            son = None
            continue
        if i[0] == "qu":
            bit()
            q = i[1]
            cik.append([(q.ul.x, q.ul.y), (q.ur.x, q.ur.y), (q.lr.x, q.lr.y), (q.ll.x, q.ll.y), (q.ul.x, q.ul.y)])
            son = None
            continue
        a = (i[1].x, i[1].y)
        if son is None or math.dist(son, a) > 0.01:
            bit()
            on = [a]
        if i[0] == "l":
            on.append((i[2].x, i[2].y))
            son = on[-1]
        elif i[0] == "c":
            p0, p1, p2, p3 = i[1], i[2], i[3], i[4]
            for k in range(1, 9):
                t = k / 8
                u = 1 - t
                on.append((u**3 * p0.x + 3 * u * u * t * p1.x + 3 * u * t * t * p2.x + t**3 * p3.x, u**3 * p0.y + 3 * u * u * t * p1.y + 3 * u * t * t * p2.y + t**3 * p3.y))
            son = on[-1]
    bit()
    return cik


def koyu(r):
    return bool(r) and max(r) < 0.35


def sayfa_oku(p, bant=BANT):
    """Bant içindeki şekiller ve yazılar."""
    yazi = []
    for b in p.get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            for s in l["spans"]:
                t = s["text"].replace("\x03", "").strip()
                x0, y0, x1, y1 = s["bbox"]
                if t and bant[0] < y0 and y1 < bant[1]:
                    yazi.append({"t": t, "kok": s["origin"], "boy": s["size"], "dir": l["dir"], "kutu": (x0, y0, x1, y1)})
    sekil = []
    for x in p.get_drawings():
        q = x["rect"]
        if q.y0 < bant[0] or q.y1 > bant[1] or q.x1 > 620 or q.x0 < 4:
            continue
        renk = x.get("fill") if x["type"] == "f" else x.get("color")
        if renk and min(renk) > 0.85:  # açık gri arka plan, sarı
            continue
        sekil.append(x)
    return sekil, yazi


def kat_sec(x, oklar, yazi):
    q, ty = x["rect"], x["type"]
    w, h = q.width, q.height
    parca = yol_parcalari(x)
    oge = sum(len(n) - 1 for n in parca)
    dolu = ty in ("f", "fs") and koyu(x.get("fill"))
    kapali = all(math.dist(n[0], n[-1]) < 0.05 for n in parca) if parca else False
    if dolu and max(w, h) < 7 and oge <= 5:
        return "E_NOTE"  # ok ucu
    if dolu and max(w, h) >= 3:
        return "E_AKSESUAR BYL."  # koyu dolu şekil: sac profil
    if kapali and oge in (5, 6) and max(w, h) < 9 and not ("re" in {i[0] for i in x["items"]}):
        return "E_PIR-PUR"  # petek
    egri = "c" in {i[0] for i in x["items"]}
    if oge >= 9 and max(w, h) < (80 if egri else 45) and min(w, h) > 2:
        return "E_TASYUNU"  # dalgalı döngü; eğrili olanlar büyük olabilir (Detay 1)
    if {i[0] for i in x["items"]} == {"c"} and max(w, h) < 45:
        return "E_TASYUNU"
    if ty == "s" and oge <= 2:  # kılavuz: bir ucu ok ucunda ya da yazının yanında
        for n in parca:
            for u in (n[0], n[-1]):
                if any(math.dist(u, o) < 3 for o in oklar):
                    return "E_NOTE"
                if any(a - 8 <= u[0] <= c + 8 and b - 2 <= u[1] <= e + 2 for a, b, c, e in yazi):
                    return "E_NOTE"
    return "E_BLOK"


def duzenle(doc, sekil, yazi):
    m = doc.modelspace()
    say = collections.Counter()
    oklar = [((x["rect"].x0 + x["rect"].x1) / 2, (x["rect"].y0 + x["rect"].y1) / 2) for x in sekil if x["type"] in ("f", "fs") and koyu(x.get("fill")) and max(x["rect"].width, x["rect"].height) < 7]
    kutular = [y["kutu"] for y in yazi]
    T = lambda q: (q[0] * K, -q[1] * K)
    for x in sekil:
        kat = kat_sec(x, oklar, kutular)
        dolu = x["type"] in ("f", "fs") and koyu(x.get("fill"))
        at = {"layer": kat}
        if (x.get("dashes") or "").strip() not in ("", "[] 0"):
            at["linetype"] = "DASHED"
        for n in yol_parcalari(x):
            n2 = [T(q) for q in n]
            # dolu şekil PDF'te kapanış parçası olmadan da kapalıdır (Detay 28'de siyah daire boş kalıyordu)
            kap = (math.dist(n[0], n[-1]) < 0.05 and len(n) > 3) or (dolu and len(n) >= 3)
            if kap and math.dist(n[0], n[-1]) < 0.05:
                n2 = n2[:-1]
            m.add_lwpolyline(n2, close=kap, dxfattribs=at)
            say[kat] += 1
            if dolu and kap and len(n2) >= 3:
                h = m.add_hatch(dxfattribs={"layer": kat})
                h.paths.add_polyline_path(n2, is_closed=True)
                h.set_solid_fill()
                say[kat] += 1
    for y in yazi:
        aci = math.degrees(math.atan2(-y["dir"][1], y["dir"][0]))
        kok = T(y["kok"])
        m.add_text(y["t"], height=y["boy"] * K * 0.72, rotation=aci, dxfattribs={"layer": "E_YAZI", "insert": kok, "style": "Arial"})
        say["E_YAZI"] += 1
    return say


def dogrula(p, son, bant=BANT):
    """PDF çizgileri (yazı hariç) DWG'de var mı: PDF koyu piksellerinin yüzde kaçı DWG çizgisine 2,5 px'ten yakın."""
    Z = 2.0
    r = pymupdf.Rect(30, bant[0], 600, bant[1])
    sekil, yazi = sayfa_oku(p, bant)
    px = p.get_pixmap(matrix=pymupdf.Matrix(Z, Z), clip=r, alpha=False, colorspace=pymupdf.csGRAY)
    pdf = Image.frombytes("L", (px.width, px.height), px.samples)
    pdf = pdf.point(lambda v: 255 if v < 170 else 0)
    d0 = ImageDraw.Draw(pdf)
    for y in yazi:  # yazıyı karşılaştırma dışında tut
        a, b, c, e = y["kutu"]
        d0.rectangle([(a - r.x0 - 1) * Z, (b - r.y0 - 1) * Z, (c - r.x0 + 1) * Z, (e - r.y0 + 1) * Z], fill=0)
    cz = Image.new("L", pdf.size, 0)
    D = ImageDraw.Draw(cz)
    yer = lambda q: ((q[0] / K - r.x0) * Z, (-q[1] / K - r.y0) * Z)
    adet = 0
    for e in son.modelspace():
        t = e.dxftype()
        if t == "LWPOLYLINE":
            n = [yer((a, b)) for a, b in e.get_points("xy")]
            if e.closed:
                n.append(n[0])
            D.line(n, fill=255, width=2)
            adet += 1
        elif t == "HATCH":
            for pth in e.paths:
                if hasattr(pth, "vertices"):
                    D.polygon([yer((v[0], v[1])) for v in pth.vertices], fill=255)
    genis = cz.filter(ImageFilter.MaxFilter(5))
    toplam = sum(1 for v in pdf.getdata() if v)
    kacan = ImageChops.darker(pdf, ImageChops.invert(genis))
    kac = sum(1 for v in kacan.getdata() if v)
    return (100 * (toplam - kac) / toplam if toplam else 0), adet


def bir(d, n, format_doc, is_k):
    p = d[n - 1]
    sp = [s for b in p.get_text("dict")["blocks"] for l in b.get("lines", []) for s in l["spans"] if s["text"].strip()]
    no = int(next(s["text"].strip() for s in sp if s["size"] > 25 and re.fullmatch(r"\d+", s["text"].strip())))
    baslik = " ".join(s["text"].strip() for s in sp if abs(s["size"] - 17) < 1)
    kimlik = "c" + hashlib.sha1(f"pdf-detay:{no}".encode()).hexdigest()[:10]
    sekil, yazi = sayfa_oku(p)
    doc = ezdxf.new("R2018", setup=True)
    _, sonra = katmanlari_kur(doc, format_doc)
    doc.header["$INSUNITS"] = 4
    if "Arial" not in doc.styles:
        doc.styles.add("Arial", font="arial.ttf")
    say = duzenle(doc, sekil, yazi)
    m = doc.modelspace()
    m.add_text(f"DETAY {no} - TEDARIKCI A KATALOGU S.{n} KAYNAKLI. OLCEKSIZDIR, SABLONDUR.", height=40, dxfattribs={"layer": "E_YAZI", "insert": (30 * K, -(BANT[1] + 6) * K)})
    say["E_YAZI"] += 1
    ara, cik, geri = is_k / "m.dxf", is_k / "m.dwg", is_k / "mg.dxf"
    for f in (cik, geri):
        f.unlink(missing_ok=True)
    doc.saveas(ara)
    yukle = "".join(f"-LINETYPE\nL\n{v}\nacadiso.lin\n\n" for v in sorted(set(sonra.values())))
    ata = "".join(f'-LAYER\nLT\n{v}\n"{a}"\n\n' for a, v in sonra.items())
    acad(ara, f'FILEDIA\n0\nCMDDIA\n0\n{yukle}{ata}SAVEAS\n2018\n"{cik.as_posix()}"\nQUIT\nY\n', is_k)
    r = {"no": no, "sayfa": n, "baslik": baslik, "id": kimlik, "grup": grup_adi(no), "dagilim": dict(say)}
    if not cik.exists():
        return {**r, "durum": "hata", "neden": "AutoCAD DWG yazamadı"}
    acad(cik, f'FILEDIA\n0\nCMDDIA\n0\nDXFOUT\n"{geri.as_posix()}"\n16\nQUIT\nY\n', is_k)
    if not geri.exists():
        return {**r, "durum": "hata", "neden": "DWG geri okunamadı"}
    son, _ = recover.readfile(str(geri))
    dagilim = collections.Counter(e.dxf.layer for e in son.modelspace())
    kapsama, adet = dogrula(p, son)
    r.update(kapsama=round(kapsama, 1), nesne=sum(dagilim.values()))
    if kapsama < KAPSAMA_ESIK or any(dagilim.get(a, 0) != v for a, v in say.items()):
        return {**r, "durum": "kaldi", "neden": f"PDF çizgilerinin %{kapsama:.1f}'i bulundu; katman {dict(dagilim)}"}
    CIKTI.mkdir(parents=True, exist_ok=True)
    shutil.copy2(cik, CIKTI / f"{kimlik}.dwg")
    onizle(son, kimlik)
    return {**r, "durum": "gecti", "boyut": (CIKTI / f"{kimlik}.dwg").stat().st_size}


def main():
    sec = {int(a) for a in sys.argv[1:]}
    d = pymupdf.open(AYAR["tedarikci_pdf"])
    is_k = kisa_yol(tempfile.gettempdir()) / "autocad_katalog"
    format_doc, _ = recover.readfile(str(FORMAT))
    eski = {x["no"]: x for x in json.loads(SONUC.read_text(encoding="utf-8"))} if SONUC.exists() else {}
    for n in range(ILK, SON + 1):
        no = n - ILK + 1
        if sec and no not in sec:
            continue
        r = bir(d, n, format_doc, is_k)
        eski[r["no"]] = r
        print(f"{r['durum']:6s} {r['no']:>2} s{n} {r['baslik'][:38]:38s} kapsama %{r.get('kapsama')} nesne {r.get('nesne')} {dict(sorted(r['dagilim'].items()))} {r.get('neden', '')[:70]}", flush=True)
    SONUC.write_text(json.dumps(sorted(eski.values(), key=lambda x: x["no"]), ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
