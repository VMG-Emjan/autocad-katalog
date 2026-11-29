"""Tedarikçi A kataloğu PDF'inden çizimi olmayan trapezlerin kesitini çıkarır (KARARLAR 18).

python -X utf8 pdf_cikar.py            ölç + geçenleri DWG yap
python -X utf8 pdf_cikar.py --olc      yalnız ölç, dosya üretme

Yöntem: PDF'te profil perspektif çizilmiş, ön yüzü gerçek ölçekte. Derinlik çizgileri yukarı gittiği için şeklin alt zarfı ön kesittir.
Ölçek: ölçü çizgisinin iki yan çizgisi arası = Tedarikçi A'nın faydalı genişliği. Sınama: zarftan ölçülen hadve ↔ Tedarikçi A'nın hadve değeri.
Doğruluk: DWG'si olan TRC-105, TRC-90, TRC-94 aynı yolla çıkarılıp gerçek çizimle karşılaştırılır.
Çıkan yalnız sac çizgisidir: katalogdan kalınlık okunmaz, ölçüsü çizim kadar güvenilirdir; üretim ölçüsü olarak kullanılmaz.
"""
import argparse
import collections
import hashlib
import json
import logging
import math
import tempfile

import ezdxf
import pymupdf
from ezdxf import bbox, recover

from cizim_cevir import CIKTI, FORMAT, acad, katmanlari_kur, onizle
from cizim_isle import KOK, kisa_yol, nfc
from tanimlar import TEDARIKCI, TR

logging.disable(logging.WARNING)
AYAR = json.loads((KOK / "ayar.json").read_text(encoding="utf-8"))
SONUC = KOK / "uretilen" / "pdften.json"
ADIM = 0.02  # pt, zarf örnekleme
TOLERANS = 0.03  # pt, sadeleştirme
HADVE_YUZDE = 4.0  # sınama eşiği
HADVE_MM = 1.5  # küçük hadvede yüzde yanıltır: bu kadar fark da kabul
TEKRAR_ESIK = 0.90  # profil kendini en az bu katsayıyla tekrar etmeli
ADIM_YUZDE = 1.5  # tekrar adımı ile PDF ölçüsünden okunan adım farkı
# PDF ölçülerinden gözle okunan tekrar adımı (mm): zarftan bağımsız sınama
# Şekli ölçü çizgisinden farklı ölçekte çizilmiş ürünler: hadve, PDF'in kendi hadve yan çizgileriyle (y, pt) sınanır; fark çizgi kalınlığı kadar olabilir
# UYDURMA ÖRNEK koordinatlar: gerçek bir katalog PDF'ine ait değildir; kendi PDF'inize göre doldurun.
HADVE_CIZGI = {"PRF-100": (100.0, 120.0)}
ADIM_MM = {"TRC-100": 480, "PRF-100": 260}

CATI, CEP = "Çatı Trapezi", "Cephe Trapezi"
# ad, sayfa, şekil bandı (pt), alt kategori, ürün, tip, faydalı, hadve
URUNLER = [
    ("TRC-100", 5, (50, 200, 280, 300), CATI, "TRC-100 Çatı Trapezi", "TRC-100", 970, 55),
    ("PRF-100", 6, (50, 200, 280, 300), "Taşıyıcı Profiller", "PRF-100", "PRF-100", 780, 100),
]
# Gerçek DWG'si olanlar: yöntemin doğruluğunu ölçmek için, yayımlanmaz
KALIBRE = [
    ("TRC-105", 4, (50, 200, 280, 300), 814, 55, "trc105.dwg"),
]


def duzlestir(x):
    """Şekil yolunu doğru parçalarına çevirir; eğriyi 10 parçaya böler."""
    seg = []
    for i in x["items"]:
        if i[0] == "l":
            seg.append((i[1].x, i[1].y, i[2].x, i[2].y))
        elif i[0] == "c":
            p0, p1, p2, p3 = i[1], i[2], i[3], i[4]
            on = (p0.x, p0.y)
            for k in range(1, 11):
                t = k / 10
                u = 1 - t
                n = (u**3 * p0.x + 3 * u * u * t * p1.x + 3 * u * t * t * p2.x + t**3 * p3.x, u**3 * p0.y + 3 * u * u * t * p1.y + 3 * u * t * t * p2.y + t**3 * p3.y)
                seg.append((*on, *n))
                on = n
    return seg


def olcu_kutusu(cizim, r):
    """En uzun yatay ölçü çizgisi ve iki yanındaki düşey çizgiler: (x sol, x sağ, y)."""
    cizgi = [i for x in cizim if x["type"] == "s" for i in x["items"] if i[0] == "l"]
    icinde = [i for i in cizgi if r.x0 - 10 <= min(i[1].x, i[2].x) and max(i[1].x, i[2].x) <= r.x1 + 10 and r.y0 <= min(i[1].y, i[2].y) and max(i[1].y, i[2].y) <= r.y1 + 12]
    yatay = [i for i in icinde if abs(i[1].y - i[2].y) < 0.05]
    if not yatay:
        return None
    uzun = max(yatay, key=lambda i: abs(i[2].x - i[1].x))
    y = uzun.__getitem__(1).y
    x0, x1 = sorted((uzun[1].x, uzun[2].x))
    dusey = [i for i in icinde if abs(i[1].x - i[2].x) < 0.05 and min(i[1].y, i[2].y) - 1 <= y <= max(i[1].y, i[2].y) + 1]
    sol = [i[1].x for i in dusey if abs(i[1].x - x0) < 7]
    sag = [i[1].x for i in dusey if abs(i[1].x - x1) < 7]
    if not sol or not sag:
        return None
    return min(sol, key=lambda v: abs(v - x0)), min(sag, key=lambda v: abs(v - x1)), y


def zarf(seg, x0, x1):
    """Her x'te en alttaki nokta (PDF'te y aşağı doğru artar)."""
    n = int((x1 - x0) / ADIM) + 1
    alt = [None] * n
    for a, b, c, d in seg:
        if a > c:
            a, b, c, d = c, d, a, b
        i0, i1 = max(0, int((a - x0) / ADIM)), min(n - 1, int((c - x0) / ADIM) + 1)
        for i in range(i0, i1 + 1):
            x = x0 + i * ADIM
            if a - 1e-6 <= x <= c + 1e-6:
                y = b if c - a < 1e-6 else b + (d - b) * (x - a) / (c - a)
                if c - a < 1e-6:
                    y = max(b, d)
                if alt[i] is None or y > alt[i]:
                    alt[i] = y
    return [(x0 + i * ADIM, y) for i, y in enumerate(alt) if y is not None]


def sadelestir(n, tol):
    """Douglas-Peucker."""
    if len(n) < 3:
        return n
    tut = [False] * len(n)
    tut[0] = tut[-1] = True
    yig = [(0, len(n) - 1)]
    while yig:
        a, b = yig.pop()
        ax, ay, bx, by = *n[a], *n[b]
        L = math.hypot(bx - ax, by - ay) or 1e-9
        en, ei = 0, None
        for i in range(a + 1, b):
            d = abs((bx - ax) * (ay - n[i][1]) - (ax - n[i][0]) * (by - ay)) / L
            if d > en:
                en, ei = d, i
        if en > tol and ei:
            tut[ei] = True
            yig += [(a, ei), (ei, b)]
    return [p for p, t in zip(n, tut) if t]


def cikar(d, sayfa, kutu, faydali, hadve):
    p = d[sayfa - 1]
    r = pymupdf.Rect(kutu)
    cizim = p.get_drawings()
    o = olcu_kutusu(cizim, r)
    if not o:
        return {"hata": "ölçü çizgisi bulunamadı"}
    xs, xg, ys = o
    olcek = faydali / (xg - xs)

    def sekilden(x):
        q = x["rect"]
        if not (q.y1 <= ys + 0.5 and q.y0 >= r.y0 - 2 and q.x0 >= r.x0 - 15 and q.x1 <= r.x1 + 30) or {i[0] for i in x["items"]} == {"re"}:
            return False
        if x["type"] == "s":
            return (x.get("width") or 0) >= 0.2
        return max(q.width, q.height) > 3  # rakam ve ok ucu değil

    # ölçü yan çizgileri ve hadve ölçüsü stroke kalınlığı 0,2'nin altında, şekil dışında kalır
    sekil = [x for x in cizim if sekilden(x)]
    if not sekil:
        return {"hata": "şekil bulunamadı"}
    seg = [s for x in sekil for s in duzlestir(x)]

    def aci(s):
        return math.degrees(math.atan2(s[3] - s[1], s[2] - s[0])) % 180

    def boy(s):
        return math.hypot(s[2] - s[0], s[3] - s[1])

    # Perspektif: derinlik çizgileri ön yüzün altına düşüp zarfı bozuyor (TRC-100'de sol kenarlar 45° çıktı). Önce onları at.
    derinlik = collections.Counter()
    for s in seg:
        if boy(s) > 8 and 100 < aci(s) < 170:
            derinlik[round(aci(s) / 2) * 2] += boy(s)
    yukseklik = max(max(s[1], s[3]) for s in seg) - min(min(s[1], s[3]) for s in seg)
    hadve_pt = (hadve if hadve else faydali * 0.1) / olcek
    perspektif = yukseklik > 2.2 * hadve_pt and bool(derinlik)
    if perspektif:
        t = derinlik.most_common(1)[0][0]
        seg = [s for s in seg if not (abs(aci(s) - t) < 5 and boy(s) > 2)]
    alt = max(max(s[1], s[3]) for s in seg if xs <= min(s[0], s[2]) <= xg)
    seg = [s for s in seg if max(s[1], s[3]) >= alt - hadve_pt * 1.1]  # arka profil ve yüzey çizgileri bandın üstünde kalır
    bas = min(min(s[0], s[2]) for s in seg)
    z = zarf(seg, bas, min(max(max(s[0], s[2]) for s in seg), xg + 0.12 * (xg - xs)))
    if not z:
        return {"hata": "zarf boş"}
    icerde = [y for x, y in z if xs <= x <= xg]
    ymax, ymin = max(icerde), min(icerde)
    nokta = [((x - xs) * olcek, (ymax - y) * olcek) for x, y in sadelestir(z, TOLERANS)]
    return {"nokta": nokta, "olcek": olcek, "hadve_olcum": (ymax - ymin) * olcek, "x_sol": min(q[0] for q in nokta), "x_sag": max(q[0] for q in nokta), "parca": len(nokta),
            "perspektif": perspektif, "tekrar": tekrar(nokta, faydali), "pt": {"xs": xs, "ymax": ymax, "olcek": olcek}}


def tekrar(nokta, faydali):
    """Profil düzenli mi: kendisiyle en iyi kayma korelasyonu (kayma, katsayı). Bozuk zarf düşük çıkar."""
    n = sorted(nokta)
    x = list(range(0, int(faydali), 2))
    y = []
    for q in x:
        v = y_nerede(n, q + 0.01)
        y.append(v if v is not None else 0.0)
    ort = sum(y) / len(y)
    y = [v - ort for v in y]
    en = (0, 0.0)
    for k in range(int(0.08 * len(y)), int(0.6 * len(y))):
        a, b = y[:-k], y[k:]
        pay = sum(p * q for p, q in zip(a, b))
        alt = math.sqrt(sum(p * p for p in a) * sum(q * q for q in b)) or 1
        if pay / alt > en[1]:
            en = (k * 2, pay / alt)
    return {"kayma_mm": en[0], "katsayi": round(en[1], 3)}


def gercek_cizgi(ad):
    """Gerçek DWG'nin ana kesit çok çizgisi: en geniş LWPOLYLINE (çerçeve değil), mm."""
    env = {k["ad"]: k for k in json.loads((KOK / "uretilen" / "envanter.json").read_text(encoding="utf-8"))}
    k = next(v for a, v in env.items() if nfc(a) == nfc(ad))
    is_k = kisa_yol(tempfile.gettempdir()) / "autocad_katalog"
    doc, _ = recover.readfile(str(is_k / f"{k['md5']}.dxf"))
    adaylar = [e for e in doc.modelspace().query("LWPOLYLINE") if bbox.extents([e], fast=True).size.y < 150]
    e = max(adaylar, key=lambda q: bbox.extents([q], fast=True).size.x)
    return [(p[0], p[1]) for p in e.get_points("xy")]


def y_nerede(cizgi, x):
    en = None
    for (a, b), (c, d) in zip(cizgi, cizgi[1:]):
        if a > c:
            a, b, c, d = c, d, a, b
        if a <= x <= c and c - a > 1e-6:
            y = b + (d - b) * (x - a) / (c - a)
            en = y if en is None else min(en, y)
    return en


def karsilastir(n, g, menzil=60):
    """Y yönünü ve x kaydırmayı en iyi tutturup (ters çizilmiş olabilir) ortalama ve en büyük sapma, mm."""
    gx0, gx1 = min(p[0] for p in g), max(p[0] for p in g)
    nx0, nx1 = min(p[0] for p in n), max(p[0] for p in n)
    gy0 = min(p[1] for p in g)
    g0 = [(p[0] - gx0, p[1] - gy0) for p in g]
    ny0 = min(p[1] for p in n)
    en = None
    genislik = min(gx1 - gx0, nx1 - nx0)
    for ayna in (False, True):
        n1 = [((nx1 - p[0]) if ayna else (p[0] - nx0), p[1] - ny0) for p in n]
        n1.sort()
        for kay in [k * 2 for k in range(-menzil // 2, menzil // 2 + 1)]:
            fark = []
            for i in range(0, int(genislik), 4):
                a, b = y_nerede(n1, i + 0.01), y_nerede(g0, i + kay + 0.01)
                if a is not None and b is not None:
                    fark.append(abs(a - b))
            if len(fark) > genislik / 8:
                ort = sum(fark) / len(fark)
                if en is None or ort < en[0]:
                    en = (ort, max(fark), kay, ayna, sorted(fark)[int(len(fark) * 0.95)])
    return en


def dwg_yaz(u, s, format_doc, is_k):
    ad, sayfa, _, alt, urun, tip, fay, had = u
    kimlik = "c" + hashlib.sha1(("pdf:" + ad).encode("utf-8")).hexdigest()[:10]
    doc = ezdxf.new("R2018", setup=True)
    hedef, sonra = katmanlari_kur(doc, format_doc)
    doc.header["$INSUNITS"] = 4
    m = doc.modelspace()
    kat = "E_PROFİL" if alt == "Taşıyıcı Profiller" else "E_TRAPEZ"
    m.add_lwpolyline(s["nokta"], dxfattribs={"layer": kat})
    h = max(fay / 40, 8)
    st = doc.dimstyles.new("KATALOG")
    st.dxf.dimtxt, st.dxf.dimasz, st.dxf.dimexo, st.dxf.dimexe, st.dxf.dimgap, st.dxf.dimtad = h, h * 0.7, h * 0.4, h * 0.4, h * 0.3, 1
    st.dxf.dimdec, st.dxf.dimtih, st.dxf.dimtoh = 0, 0, 0
    y_alt = min(p[1] for p in s["nokta"])
    m.add_linear_dim(base=(0, y_alt - h * 5), p1=(0, y_alt), p2=(fay, y_alt), dimstyle="KATALOG", dxfattribs={"layer": "E_DIMAN"}).render()
    if had:
        y_ust = max(p[1] for p in s["nokta"])
        x_y = min(p[0] for p in s["nokta"])
        m.add_linear_dim(base=(x_y - h * 4, 0), p1=(x_y, y_alt), p2=(x_y, y_ust), angle=90, dimstyle="KATALOG", dxfattribs={"layer": "E_DIMAN"}).render()
    m.add_text(f"{ad} - TEDARIKCI A KATALOGU S.{sayfa} KAYNAKLI, YAKLASIK KESIT. URETIM OLCUSU DEGILDIR.", height=h, dxfattribs={"layer": "E_YAZI", "insert": (0, y_alt - h * 9)})
    ara, dwg, geri = is_k / "p.dxf", is_k / "p.dwg", is_k / "pg.dxf"
    for f in (dwg, geri):
        f.unlink(missing_ok=True)
    doc.saveas(ara)
    yukle = "".join(f"-LINETYPE\nL\n{c}\nacadiso.lin\n\n" for c in sorted(set(sonra.values())))
    ata = "".join(f'-LAYER\nLT\n{c}\n"{a}"\n\n' for a, c in sonra.items())
    acad(ara, f'FILEDIA\n0\nCMDDIA\n0\n{yukle}{ata}SAVEAS\n2018\n"{dwg.as_posix()}"\nQUIT\nY\n', is_k)
    if not dwg.exists():
        return None, "AutoCAD DWG yazamadı"
    acad(dwg, f'FILEDIA\n0\nCMDDIA\n0\nDXFOUT\n"{geri.as_posix()}"\n16\nQUIT\nY\n', is_k)
    if not geri.exists():
        return None, "DWG geri okunamadı"
    son, _ = recover.readfile(str(geri))
    pl = son.modelspace().query("LWPOLYLINE").first
    if pl is None or pl.dxf.layer != kat or len(pl) != len(s["nokta"]) or son.layers.get("E_TASYUNU").dxf.linetype != "BATTING":
        return None, "Doğrulama tutmadı"
    CIKTI.mkdir(parents=True, exist_ok=True)
    import shutil
    shutil.copy2(dwg, CIKTI / f"{kimlik}.dwg")
    onizle(son, kimlik)
    return kimlik, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--olc", action="store_true")
    a = ap.parse_args()
    d = pymupdf.open(AYAR["tedarikci_pdf"])
    print("== DOĞRULUK: gerçek DWG'si olanlar")
    dogruluk = []
    for ad, sayfa, kutu, fay, had, dosya in KALIBRE:
        s = cikar(d, sayfa, kutu, fay, had)
        if "hata" in s:
            print(f"  {ad}: {s['hata']}")
            continue
        k = karsilastir(s["nokta"], gercek_cizgi(dosya))
        kay = {"ad": ad, "hadve_olcum": round(s["hadve_olcum"], 1), "hadve": had, "ortalama_mm": round(k[0], 2), "yuzde95_mm": round(k[4], 2), "en_buyuk_mm": round(k[1], 2)}
        dogruluk.append(kay)
        print(f"  {ad}: hadve {s['hadve_olcum']:.1f}/{had}, ortalama sapma {k[0]:.2f} mm, %95'i {k[4]:.2f} mm, en büyük {k[1]:.2f} mm, parça {s['parca']}, kaydırma {k[2]}, ayna {k[3]}")
    print("== ÇIKARMA")
    sonuc = []
    is_k = kisa_yol(tempfile.gettempdir()) / "autocad_katalog"
    format_doc, _ = recover.readfile(str(FORMAT))
    for u in URUNLER:
        ad, sayfa, kutu, alt, urun, tip, fay, had = u
        s = cikar(d, sayfa, kutu, fay, had)
        if "hata" in s:
            print(f"  YOK    {ad}: {s['hata']}")
            sonuc.append({"ad": ad, "durum": "hata", "neden": s["hata"], "sayfa": sayfa})
            continue
        fark = abs(s["hadve_olcum"] - had) / had * 100 if had else None
        adim = ADIM_MM.get(ad)
        adim_fark = abs(s["tekrar"]["kayma_mm"] - adim) / adim * 100 if adim else None
        # hadvesi ya da adımı bilinmeyen sınanamaz, geçmez
        hadve_tutar = fark is not None and (fark <= HADVE_YUZDE or abs(s["hadve_olcum"] - had) <= HADVE_MM)
        if ad in HADVE_CIZGI:
            a0, a1 = HADVE_CIZGI[ad]
            sekil_pt, cizgi_pt = s["hadve_olcum"] / s["olcek"], a1 - a0
            hadve_tutar = abs(sekil_pt - cizgi_pt) <= max(0.5, cizgi_pt * HADVE_YUZDE / 100)
        gecti = hadve_tutar and s["tekrar"]["katsayi"] >= TEKRAR_ESIK and adim_fark is not None and adim_fark <= ADIM_YUZDE
        if gecti:  # çizgi kalınlığı hadveyi şişiriyor: yükseklik Tedarikçi A'nın değerine oturtulur, genişlik ölçü çizgisinden gelir
            carpan = had / s["hadve_olcum"]
            s["nokta"] = [(x, y * carpan) for x, y in s["nokta"]]
        print(f"  {'GEÇTİ ' if gecti else 'KALDI '} {ad}: ölçek {s['olcek']:.2f} mm/pt, hadve {s['hadve_olcum']:.1f}/{had}, fark {fark if fark is None else round(fark, 1)}%, genişlik {s['x_sag'] - s['x_sol']:.0f} ({s['x_sol']:.0f}..{s['x_sag']:.0f}), parça {s['parca']}, perspektif {s['perspektif']}, tekrar {s['tekrar']}")
        kay = {"tekrar": s["tekrar"], "adim": adim, "adim_fark": None if adim_fark is None else round(adim_fark, 1), "pt": s["pt"], "kutu": kutu, "ad": ad, "sayfa": sayfa, "alt": alt, "urun": urun, "tip": tip, "faydali": fay, "hadve": had, "hadve_olcum": round(s["hadve_olcum"], 1), "olcek": round(s["olcek"], 3),
               "fark_yuzde": None if fark is None else round(fark, 1), "genislik": round(s["x_sag"] - s["x_sol"]), "parca": s["parca"], "durum": "gecti" if gecti else "kaldi",
               "nokta": [[round(x, 2), round(y, 2)] for x, y in s["nokta"]]}
        if gecti and not a.olc:
            kimlik, h = dwg_yaz(u, s, format_doc, is_k)
            if h:
                kay.update(durum="hata", neden=h)
            else:
                kay["id"] = kimlik
        sonuc.append(kay)
    if not a.olc:
        eski = json.loads(SONUC.read_text(encoding="utf-8")) if SONUC.exists() else {"urunler": []}
        panel = [u for u in eski["urunler"] if u.get("tur") in ("panel", "ince")]  # pdf_panel.py ve pdf_zincir.py kayıtları korunur
        SONUC.write_text(json.dumps({**eski, "dogruluk": dogruluk, "urunler": sonuc + panel}, ensure_ascii=False, indent=1), encoding="utf-8")
    json.dump({"dogruluk": dogruluk, "urunler": sonuc}, open(tempfile.gettempdir() + "/pdf_olc.json", "w", encoding="utf-8"), ensure_ascii=False)


if __name__ == "__main__":
    main()
