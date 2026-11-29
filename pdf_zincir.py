"""Kancalı profiller (Kaset, LMB): ön kesiti banttaki ince kapalı alanlardan çıkarır (KARARLAR 20).

python -X utf8 pdf_zincir.py          ölç + geçenleri DWG yap, uretilen/pdften.json'a ekle
python -X utf8 pdf_zincir.py --olc    yalnız ölç

Bu profiller aynı x'te birden çok çizgi taşır, alt zarf çalışmaz. PDF'te ön yüz, sacı çizen ince kapalı alanlardan kurulu:
ön banda tam sığan alanlar alınır, derinlik yönündeki şeritler atılır, parçalar tek kapalı çizgide birleştirilir; eski not: her biri kapalı çizgi olarak yazılır.
Sınama: genişlik, yükseklik (Kaset'te PDF'in hadve çizgisi), genişlik boyunca kapsama. Doğruluk: gerçek KST-6014 ile uzaklık.
"""
import argparse
import collections
import hashlib
import json
import math
import shutil
import tempfile

import ezdxf
import numpy as np
import pymupdf
from ezdxf import recover
from ezdxf.path import make_path
from PIL import Image, ImageDraw, ImageFilter

from cizim_cevir import CIKTI, FORMAT, acad, katmanlari_kur, onizle
from cizim_isle import KOK, kisa_yol, nfc
from pdf_cikar import AYAR, SONUC, duzlestir, olcu_kutusu

TP, CE = "Taşıyıcı Profiller", "Cephe Trapezi"
KAS, LMB = "Kaset Sistem Profili", "LMB Serisi"
KAPSAMA_ESIK = 0.80
# ad, sayfa, şekil bandı, faydalı, hadve (None: yok), hadve çizgileri y, dolgu rengi, alt, ürün, tip
# UYDURMA ÖRNEK koordinatlar: gerçek bir katalog PDF'ine ait değildir; kendi PDF'inize göre doldurun.
URUNLER = [
    ("KST-6010", 8, (50, 400, 280, 530), 600, 100, (480.0, 500.0), (.79, .68, 0), TP, KAS, "KST-6010"),
    ("LMB-102", 9, (80, 680, 250, 780), 300, None, None, (.14, .12, .13), CE, LMB, "LMB-102"),
]
KALIBRE = ("KST-6014", 8, (50, 200, 280, 340), 600, 140, (270.0, 296.0), (.79, .68, 0), "Kaset Çizim.dwg")


def halka(x):
    """Şeklin köşeleri, sırayla."""
    n, on = [], None
    for s in duzlestir(x):
        for q in ((s[0], s[1]), (s[2], s[3])):
            if on is None or math.dist(on, q) > 1e-4:
                n.append(q)
            on = q
    return n


def cikar(d, sayfa, kutu, faydali, hadve, cizgi, renk):
    p = d[sayfa - 1]
    r = pymupdf.Rect(kutu)
    c = p.get_drawings()
    o = olcu_kutusu(c, r)
    if not o:
        return {"hata": "ölçü çizgisi bulunamadı"}
    xs, xg, ys = o
    k = faydali / (xg - xs)

    def bu_renk(x):
        return x["type"] in ("f", "fs") and all(abs(a - b) < 0.03 for a, b in zip(x.get("fill") or (9, 9, 9), renk))

    aday = [x for x in c if bu_renk(x) and x["rect"].y1 <= ys + 0.5 and x["rect"].x0 >= xs - 14 and x["rect"].x0 <= xg + 14]
    if not aday:
        return {"hata": "şekil bulunamadı"}
    alt = max(x["rect"].y1 for x in aday if x["rect"].x1 <= xg + 14 and max(x["rect"].width, x["rect"].height) > 1)
    yuk_pt = (cizgi[1] - cizgi[0]) if cizgi else 0.32 * faydali / k
    ust = alt - yuk_pt * 1.12
    sec = []
    for x in aday:
        q = x["rect"]
        kav = any(i[0] == "c" for i in x["items"])
        if q.y0 < ust or q.y1 > alt + 0.6 or q.x1 > xg + 14:
            continue
        if max(q.width, q.height) < 1.2 or len(x["items"]) < 4:  # ok ucu, nokta
            continue
        if kav and max(q.width, q.height) < 6:  # rakam
            continue
        # derinlik şeridi: hem geniş hem yüksek, köşegen ince alan
        if q.width > 2.5 and q.height > 2.5 and len(x["items"]) < 20 and 0.5 < q.height / q.width < 2:
            continue
        sec.append(x)
    if not sec:
        return {"hata": "ön kesit alanı yok"}
    polis = [[((a - xs) * k, (alt - b) * k) for a, b in halka(x)] for x in sec]
    xl = [q[0] for n in polis for q in n]
    yl = [q[1] for n in polis for q in n]
    # kapsama: faydalı genişliğin ne kadarının üstünde ön kesit var
    dolu = [False] * int(faydali)
    for n in polis:
        a, b = int(max(0, min(q[0] for q in n))), int(min(faydali - 1, max(q[0] for q in n)))
        for i in range(a, b + 1):
            dolu[i] = True
    # iki uç da tam yüksekliğe ulaşmalı: kancası eksik kesit burada yakalanır (KST-6010 sağ kanca)
    y_en = max(yl) - min(yl)
    bant = 0.12 * faydali
    ucl = [q[1] - min(yl) for q in [p_ for n in polis for p_ in n] if q[0] <= min(xl) + bant]
    ucr = [q[1] - min(yl) for q in [p_ for n in polis for p_ in n] if q[0] >= max(xl) - bant]
    return {"uc_sol": max(ucl) / y_en if ucl and y_en else 0, "uc_sag": max(ucr) / y_en if ucr and y_en else 0, "polis": polis, "olcek": k, "genislik": max(xl) - min(xl), "x_sol": min(xl), "x_sag": max(xl), "yukseklik": max(yl) - min(yl), "kapsama": sum(dolu) / len(dolu), "parca": len(polis),
            "pt": {"xs": xs, "alt": alt, "olcek": k}, "cizgi_mm": (cizgi[1] - cizgi[0]) * k if cizgi else None}


# LMB'nin sağındaki 32 mm ölçüsünün alt çizgisi (y, pt)
LP_OLCU = {"LMB-102": 760.0}


def eksen(n):
    """Kapalı ince alanın uzun ekseni: (uzunluk, kalınlık, y-aşağı açı)."""
    mx, my = sum(q[0] for q in n) / len(n), sum(q[1] for q in n) / len(n)
    a = sum((q[0] - mx) ** 2 for q in n)
    b = sum((q[1] - my) ** 2 for q in n)
    c = sum((q[0] - mx) * (q[1] - my) for q in n)
    t = 0.5 * math.atan2(2 * c, a - b)
    u = [(q[0] - mx) * math.cos(t) + (q[1] - my) * math.sin(t) for q in n]
    v = [-(q[0] - mx) * math.sin(t) + (q[1] - my) * math.cos(t) for q in n]
    return max(u) - min(u), max(v) - min(v), math.degrees(t) % 180


def cikar_lp(d, ad, sayfa, kutu, faydali, renk):
    """LMB: her çizgi parçası ince bir alan. Ön banttakiler alınır; derinlik yönündekiler (135°) ve ok uçları (kalın) atılır."""
    p = d[sayfa - 1]
    r = pymupdf.Rect(kutu)
    c = p.get_drawings()
    o = olcu_kutusu(c, r)
    if not o:
        return {"hata": "ölçü çizgisi bulunamadı"}
    xs, xg, ys = o
    k = faydali / (xg - xs)
    aday = [x for x in c if x["type"] in ("f", "fs") and all(abs(a - b) < 0.03 for a, b in zip(x.get("fill") or (9, 9, 9), renk)) and x["rect"].y1 <= ys - 2 and x["rect"].x0 >= xs - 6 and x["rect"].x1 <= xg + 12]
    if not aday:
        return {"hata": "şekil bulunamadı"}
    temiz = []
    for x in aday:
        n = halka(x)
        if len(n) < 3:
            continue
        uz, ka, ac = eksen(n)
        if uz < 0.7 or (ka > 0.6 and len(x["items"]) <= 3):  # nokta, yuvarlak uç, ok ucu
            continue
        if abs(ac - 135) < 8 and ka < 0.6:  # derinlik çizgisi
            continue
        if len(x["items"]) <= 2:
            continue
        temiz.append((x, n))
    if not temiz:
        return {"hata": "ön kesit alanı yok"}
    alt = max(x["rect"].y1 for x, _ in temiz if x["rect"].y1 < ys - 8)  # ara ölçülerin oku değil
    ust = alt - 19  # arka profil bunun çok üstünde
    sec = [n for x, n in temiz if x["rect"].y0 >= ust and x["rect"].y1 <= alt + 0.3]
    if not sec:
        return {"hata": "ön kesit alanı yok"}
    ham = [[((a - xs) * k, (alt - b) * k) for a, b in n] for n in sec]
    xl, yl = [q[0] for n in ham for q in n], [q[1] for n in ham for q in n]
    dolu = [False] * int(faydali)
    for n in ham:
        a, b = int(max(0, min(q[0] for q in n))), int(min(faydali - 1, max(q[0] for q in n)))
        for i in range(a, b + 1):
            dolu[i] = True
    # sağ bölgenin yüksekliği PDF'te 32 mm etiketli; çizim ölçeği farklıysa yükseklik ona oturtulur
    sag = [q[1] for n in ham for q in n if q[0] >= faydali * 0.82]
    sag_mm = max(sag) - min(sag)
    alt_cizgi = LP_OLCU[ad]
    sag_alt_pt = alt - min(sag) / k
    c_y = 32 / sag_mm if sag_mm else 1
    polis = [[(a, b * c_y) for a, b in n] for n in ham]
    return {"polis": polis, "ham": ham, "olcek": k, "genislik": max(xl) - min(xl), "x_sol": min(xl), "x_sag": max(xl), "yukseklik": (max(yl) - min(yl)) * c_y, "kapsama": sum(dolu) / len(dolu), "parca": len(polis),
            "pt": {"xs": xs, "alt": alt, "olcek": k}, "cizgi_mm": None, "uc_sol": 1, "uc_sag": 1, "sag_mm": sag_mm, "carpan_y": c_y, "cizgi_farki_pt": abs(sag_alt_pt - alt_cizgi)}


BIRLESME_COZUNURLUK = 6.0  # piksel/mm
BIRLESME_KAPAT = 1.0  # mm: küçük aralık genişlet + daralt ile kapanır
BIRLESME_KOPRU = 25.0  # mm: bundan büyük boşluk köprülenmez, kesit yayımlanmaz. Köprü PDF'te olmayan çizgidir, nota yazılır
KOPRU_KALINLIK = 1.2  # mm


def _bilesen(on):
    """Dolu piksel kümesinin 4 komşulu bileşen sayısı. Çapraz değme bağlı sayılmaz: sınır orada ikiye bölünür."""
    kalan, say = set(on), 0
    while kalan:
        say += 1
        yig = [kalan.pop()]
        while yig:
            x, y = yig.pop()
            for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if q in kalan:
                    kalan.remove(q)
                    yig.append(q)
    return say


def _dis_kontur(on):
    """Dolu piksellerin en uzun sınır döngüsü (köşe noktaları, sırayla)."""
    kenar = collections.defaultdict(list)
    for x, y in on:
        if (x, y - 1) not in on:
            kenar[(x, y)].append((x + 1, y))
        if (x + 1, y) not in on:
            kenar[(x + 1, y)].append((x + 1, y + 1))
        if (x, y + 1) not in on:
            kenar[(x + 1, y + 1)].append((x, y + 1))
        if (x - 1, y) not in on:
            kenar[(x, y + 1)].append((x, y))
    en = []
    while kenar:
        bas = next(iter(kenar))
        n, on_nokta, onceki = [bas], bas, None
        while True:
            liste = kenar[on_nokta]
            if len(liste) > 1 and onceki is not None:  # çapraz değen köşe: sağa dön, ilmek bölünmesin
                dx, dy = on_nokta[0] - onceki[0], on_nokta[1] - onceki[1]
                liste.sort(key=lambda q: (q[0] - on_nokta[0]) * -dy + (q[1] - on_nokta[1]) * dx, reverse=True)
            son = liste.pop(0)
            if not liste:
                del kenar[on_nokta]
            onceki, on_nokta = on_nokta, son
            if son == bas:
                break
            n.append(son)
        if len(n) > len(en):
            en = n
    return en


def _sadele(n, e):
    """Douglas-Peucker."""
    if len(n) < 3:
        return n
    a, b = n[0], n[-1]
    L = math.dist(a, b) or 1e-9
    en, i = 0, 0
    for j in range(1, len(n) - 1):
        u = abs((b[0] - a[0]) * (a[1] - n[j][1]) - (a[0] - n[j][0]) * (b[1] - a[1])) / L
        if u > en:
            en, i = u, j
    if en <= e:
        return [a, b]
    return _sadele(n[:i + 1], e)[:-1] + _sadele(n[i:], e)


def birlestir(pl):
    """Parçalı ince alanları tek kapalı çizgiye çevirir: raster üstünde kapatma (genişlet + daralt), dış sınır, sadeleştirme."""
    R = BIRLESME_COZUNURLUK
    x0, y0 = min(q[0] for n in pl for q in n), min(q[1] for n in pl for q in n)
    marj = int(BIRLESME_KAPAT * R) + 8
    W = int((max(q[0] for n in pl for q in n) - x0) * R) + 2 * marj
    H = int((max(q[1] for n in pl for q in n) - y0) * R) + 2 * marj
    im = Image.new("L", (W, H), 0)
    D = ImageDraw.Draw(im)
    for n in pl:
        yer = [((a - x0) * R + marj, (b - y0) * R + marj) for a, b in n]
        D.polygon(yer, fill=255, outline=255)
    # parçalar en kısa boşluklarla bağlanır (en küçük kapsayan ağaç)
    kok = list(range(len(pl)))

    def bul(i):
        while kok[i] != i:
            kok[i] = kok[kok[i]]
            i = kok[i]
        return i

    def yakin(a, b):
        return min((math.dist(p, q), p, q) for p in a for q in b)

    aday = sorted(((*yakin(pl[i], pl[j]), i, j) for i in range(len(pl)) for j in range(i + 1, len(pl))), key=lambda t: t[0])
    kopruler = []
    for g, p, q, i, j in aday:
        a, b = bul(i), bul(j)
        if a == b:
            continue
        kok[a] = b
        if g > BIRLESME_KOPRU:
            return None, f"parçalar arasında {g:.1f} mm boşluk var, sınır {BIRLESME_KOPRU} mm"
        D.line([((p[0] - x0) * R + marj, (p[1] - y0) * R + marj), ((q[0] - x0) * R + marj, (q[1] - y0) * R + marj)], fill=255, width=max(1, round(KOPRU_KALINLIK * R)))
        if g > BIRLESME_KAPAT:
            kopruler.append(round(g, 1))
    goster = lambda g: {(int(x), int(y)) for y, x in zip(*np.nonzero(np.asarray(g)))}
    kapat = None
    for d in range(0, int(BIRLESME_KAPAT * R / 2) + 2):
        g = im if d == 0 else im.filter(ImageFilter.MaxFilter(2 * d + 1)).filter(ImageFilter.MinFilter(2 * d + 1))
        on = goster(g)
        if _bilesen(on) == 1:
            kapat = d
            break
    if kapat is None:
        return None, f"köprülere rağmen birleşmedi ({_bilesen(goster(im))} parça)"
    kontur = _dis_kontur(on)
    k = [((a - marj) / R + x0, (b - marj) / R + y0) for a, b in kontur]
    i = max(range(len(k)), key=lambda j: math.dist(k[j], k[0]))
    sade = _sadele(k[:i + 1], 0.22)[:-1] + _sadele(k[i:] + [k[0]], 0.22)[:-1]
    seg = list(zip(sade, sade[1:] + sade[:1]))
    u = [uzaklik(q, seg) for n in pl for q in n]
    return sade, {"kopruler": sorted(kopruler, reverse=True), "kapatma_mm": round(2 * kapat / R, 2), "nokta": len(sade), "ilk_parca": len(pl), "ort_mm": round(sum(u) / len(u), 2), "en_cok_mm": round(max(u), 2)}


def gercek_kaset(ad):
    env = {k["ad"]: k for k in json.loads((KOK / "uretilen" / "envanter.json").read_text(encoding="utf-8"))}
    k = next(v for a, v in env.items() if nfc(a) == nfc(ad))
    is_k = kisa_yol(tempfile.gettempdir()) / "autocad_katalog"
    doc, _ = recover.readfile(str(is_k / f"{k['md5']}.dxf"))
    ins = doc.modelspace().query("INSERT").first
    seg = []
    for e in doc.blocks[ins.dxf.name]:
        try:
            pts = [(v.x, v.y) for v in make_path(e).flattening(0.2)]
        except Exception:
            continue
        seg += list(zip(pts, pts[1:]))
    return seg


def uzaklik(p, seg):
    en = 1e18
    for a, b in seg:
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = dx * dx + dy * dy
        t = 0 if L == 0 else max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L))
        en = min(en, (p[0] - a[0] - t * dx) ** 2 + (p[1] - a[1] - t * dy) ** 2)
    return math.sqrt(en)


def kalibre_olc(s, seg):
    """Çıkarılan kesit noktalarının gerçek kesite uzaklığı. Gerçek çizim dönük olabilir: dört yön, iki ayna, kutu hizalı, küçük kaydırma."""
    orn = [q for n in s["polis"] for a, b in zip(n, n[1:]) for q in [(a[0] + (b[0] - a[0]) * t / 3, a[1] + (b[1] - a[1]) * t / 3) for t in range(3)]]
    x0, y0 = min(p[0] for p in orn), min(p[1] for p in orn)
    orn = [(p[0] - x0, p[1] - y0) for p in orn][::3]
    en = None
    donus = [lambda p: p, lambda p: (-p[1], p[0]), lambda p: (-p[0], -p[1]), lambda p: (p[1], -p[0])]
    for f in donus:
        for ayna in (False, True):
            g = (lambda p, f=f: (-f(p)[0], f(p)[1])) if ayna else f
            s2 = [(g(a), g(b)) for a, b in seg]
            ax, ay = min(min(a[0], b[0]) for a, b in s2), min(min(a[1], b[1]) for a, b in s2)
            s3 = [((a[0] - ax, a[1] - ay), (b[0] - ax, b[1] - ay)) for a, b in s2]
            for dx in range(-30, 31, 6):
                for dy in range(-6, 7, 3):
                    u = [uzaklik((p[0] + dx, p[1] + dy), s3) for p in orn[::6]]
                    o = sum(u) / len(u)
                    if en is None or o < en[0]:
                        en = (o, dx, dy, s3)
    u = sorted(uzaklik((p[0] + en[1], p[1] + en[2]), en[3]) for p in orn)
    return {"ortalama_mm": round(sum(u) / len(u), 2), "yuzde95_mm": round(u[int(len(u) * 0.95)], 2), "en_buyuk_mm": round(u[-1], 2), "nokta": len(u)}


def urun_kaset(u):
    return u[8] == KAS


def sinav(u, s):
    ad, _, _, fay, had, cizgi, *_ = u
    n = []
    if not 0.96 <= s["genislik"] / fay <= 1.3:
        n.append(f"genişlik {s['genislik']:.0f} mm, faydalı {fay}")
    if urun_kaset(u) and (s["uc_sol"] < 0.9 or s["uc_sag"] < 0.9):
        n.append(f"uçlar tam yüksekliğe ulaşmıyor: sol %{s['uc_sol'] * 100:.0f}, sağ %{s['uc_sag'] * 100:.0f}")
    if s["kapsama"] < KAPSAMA_ESIK:
        n.append(f"kapsama %{s['kapsama'] * 100:.0f}")
    if had and abs(s["yukseklik"] - s["cizgi_mm"]) > max(1.5, s["cizgi_mm"] * 0.05):
        n.append(f"yükseklik {s['yukseklik']:.1f}, PDF hadve çizgisi {s['cizgi_mm']:.1f}")
    if not had:  # LMB: Tedarikçi A'da hadve yok, PDF'te yalnız sağ kenarda 32 mm ölçüsü var
        if not 25 <= s["yukseklik"] <= 90:
            n.append(f"yükseklik {s['yukseklik']:.1f}")
        if s["cizgi_farki_pt"] > 0.8:
            n.append(f"sağ bölge PDF'in 32 mm çizgisinden {s['cizgi_farki_pt']:.1f} pt uzak")
        if abs(s["carpan_y"] - 1) > 0.25:
            n.append(f"yükseklik çarpanı {s['carpan_y']:.2f}")
    return not n, n


def dwg(u, s, format_doc, is_k):
    ad, sayfa, _, fay, had, cizgi, _, alt_k, urun, tip = u
    kimlik = "c" + hashlib.sha1(("pdf:" + ad).encode("utf-8")).hexdigest()[:10]
    kat = "E_KASET" if urun == KAS else "E_TRAPEZ"
    doc = ezdxf.new("R2018", setup=True)
    _, sonra = katmanlari_kur(doc, format_doc)
    doc.header["$INSUNITS"] = 4
    m = doc.modelspace()
    c = had / s["yukseklik"] if had else 1.0
    y0 = min(q[1] for n in s["polis"] for q in n)
    pl = [[(x, y0 + (y - y0) * c) for x, y in n] for n in s["polis"]]
    tek, bilgi = birlestir(pl)  # mühendis: parçalı kesit birleştirilmeli
    if tek is None:
        return None, None, bilgi
    if bilgi["en_cok_mm"] > 2.5:
        return None, None, f"birleşen çizgi aslından {bilgi['en_cok_mm']} mm uzak"
    print(f"    birleşti: {bilgi}")
    s["birlesme"] = bilgi
    if had:  # raster sınırı birkaç piksel ekler; yükseklik yine Tedarikçi A değerine oturur
        ya, yu = min(q[1] for q in tek), max(q[1] for q in tek)
        tek = [(x, y0 + (y - ya) * had / (yu - ya)) for x, y in tek]
    pl = [tek]
    m.add_lwpolyline(tek, close=True, dxfattribs={"layer": kat})
    b = max(fay / 40, 8)
    st = doc.dimstyles.new("KATALOG")
    st.dxf.dimtxt, st.dxf.dimasz, st.dxf.dimexo, st.dxf.dimexe, st.dxf.dimgap, st.dxf.dimtad = b, b * 0.7, b * 0.4, b * 0.4, b * 0.3, 1
    st.dxf.dimdec, st.dxf.dimtih, st.dxf.dimtoh = 0, 0, 0
    xl, yl = [q[0] for n in pl for q in n], [q[1] for n in pl for q in n]
    m.add_linear_dim(base=(0, min(yl) - b * 5), p1=(0, min(yl)), p2=(fay, min(yl)), dimstyle="KATALOG", dxfattribs={"layer": "E_DIMAN"}).render()
    if had:
        m.add_linear_dim(base=(max(xl) + b * 4, 0), p1=(max(xl), min(yl)), p2=(max(xl), max(yl)), angle=90, dimstyle="KATALOG", dxfattribs={"layer": "E_DIMAN"}).render()
    m.add_text(f"{ad} - TEDARIKCI A KATALOGU S.{sayfa} KAYNAKLI, YAKLASIK KESIT. URETIM OLCUSU DEGILDIR.", height=b, dxfattribs={"layer": "E_YAZI", "insert": (0, min(yl) - b * 9)})
    ara, cik, geri = is_k / "z.dxf", is_k / "z.dwg", is_k / "zg.dxf"
    for f in (cik, geri):
        f.unlink(missing_ok=True)
    doc.saveas(ara)
    yukle = "".join(f"-LINETYPE\nL\n{v}\nacadiso.lin\n\n" for v in sorted(set(sonra.values())))
    ata = "".join(f'-LAYER\nLT\n{v}\n"{a}"\n\n' for a, v in sonra.items())
    acad(ara, f'FILEDIA\n0\nCMDDIA\n0\n{yukle}{ata}SAVEAS\n2018\n"{cik.as_posix()}"\nQUIT\nY\n', is_k)
    if not cik.exists():
        return None, None, "AutoCAD DWG yazamadı"
    acad(cik, f'FILEDIA\n0\nCMDDIA\n0\nDXFOUT\n"{geri.as_posix()}"\n16\nQUIT\nY\n', is_k)
    if not geri.exists():
        return None, None, "DWG geri okunamadı"
    son, _ = recover.readfile(str(geri))
    if len(son.modelspace().query("LWPOLYLINE")) != len(pl):
        return None, None, "Doğrulama tutmadı"
    CIKTI.mkdir(parents=True, exist_ok=True)
    shutil.copy2(cik, CIKTI / f"{kimlik}.dwg")
    onizle(son, kimlik)
    return kimlik, {kat: len(pl), "E_DIMAN": 2 if had else 1, "E_YAZI": 1}, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--olc", action="store_true")
    a = ap.parse_args()
    d = pymupdf.open(AYAR["tedarikci_pdf"])
    ad, sayfa, kutu, fay, had, cizgi, renk, dosya = KALIBRE
    s = cikar(d, sayfa, kutu, fay, had, cizgi, renk)
    kal = None
    kayit = []
    if "hata" in s:
        print("KALİBRE", ad, s["hata"])
    else:
        kal = kalibre_olc(s, gercek_kaset(dosya))
        print(f"KALİBRE {ad}: genişlik {s['genislik']:.0f}, yükseklik {s['yukseklik']:.1f}/{s['cizgi_mm']:.1f}, parça {s['parca']}, kapsama %{s['kapsama'] * 100:.0f}, sapma {kal}")
        kayit.append({"ad": ad + " (kalibre)", "durum": "kalibre", "polis": s["polis"], "pt": s["pt"], "kutu": kutu, "sayfa": sayfa, "neden": "", "genislik": round(s["genislik"]), "yukseklik": round(s["yukseklik"], 1), "kapsama": round(s["kapsama"] * 100), "parca": s["parca"]})
    is_k = kisa_yol(tempfile.gettempdir()) / "autocad_katalog"
    format_doc, _ = recover.readfile(str(FORMAT))
    yayin = []
    for u in URUNLER:
        ad, sayfa, kutu, fay, had, cizgi, renk, alt_k, urun, tip = u
        s = cikar_lp(d, ad, sayfa, kutu, fay, renk) if urun == LMB else cikar(d, sayfa, kutu, fay, had, cizgi, renk)
        if "hata" in s:
            print(f"  YOK    {ad}: {s['hata']}")
            yayin.append({"tur": "ince", "ad": ad, "durum": "hata", "neden": s["hata"], "sayfa": sayfa})
            continue
        gecti, neden = sinav(u, s)
        print(f"  {'GEÇTİ ' if gecti else 'KALDI '} {ad}: ölçek {s['olcek']:.2f}, genişlik {s['genislik']:.0f} ({s['x_sol']:.0f}..{s['x_sag']:.0f}), yükseklik {s['yukseklik']:.1f}/{s['cizgi_mm']}, kapsama %{s['kapsama'] * 100:.0f}, uçlar %{s['uc_sol'] * 100:.0f}/%{s['uc_sag'] * 100:.0f}, parça {s['parca']}, y çarpanı {s.get('carpan_y')} çizgi farkı {s.get('cizgi_farki_pt')} {neden}")
        kay = {"tur": "ince", "ad": ad, "sayfa": sayfa, "kategori": "Trapezler", "alt": alt_k, "urun": urun, "tip": tip, "faydali": fay, "hadve": had, "hadve_oturt": bool(had), "hadve_olcum": round(s["yukseklik"], 1), "genislik": round(s["genislik"]),
               "yukseklik": round(s["yukseklik"], 1), "kapsama": round(s["kapsama"] * 100), "parca": s["parca"], "durum": "gecti" if gecti else "kaldi", "neden": "; ".join(neden), "pt": s["pt"], "kutu": kutu,
               "polis": [[[round(x, 2), round(y, 2)] for x, y in n] for n in s.get("ham", s["polis"])], "tekrar": None, "adim": None,
               "not": f"Faydalı 300 mm mühendis kararı (ölçü çizgisi ve site 296 diyor). Yükseklik PDF'in 32 mm ölçüsüne oturtuldu (çizimde {s['sag_mm']:.1f} mm)." if urun == LMB else None}
        if gecti and not a.olc:
            kimlik, dag, h = dwg(u, s, format_doc, is_k)
            if h:
                kay.update(durum="hata", neden=h)
            else:
                kay.update(id=kimlik, dagilim=dag, birlesme=s.get("birlesme"), parca=1)
        kayit.append(kay)
        yayin.append(kay)
    json.dump({"urunler": kayit}, open(tempfile.gettempdir() + "/ince_olc.json", "w", encoding="utf-8"), ensure_ascii=False)
    if not a.olc:
        eski = json.loads(SONUC.read_text(encoding="utf-8"))
        ad_kume = {x["ad"] for x in yayin}
        eski["urunler"] = [u for u in eski["urunler"] if u.get("tur") != "ince" and not (u.get("ad") in ad_kume and not u.get("id"))] + yayin
        eski["dogruluk_kaset"] = kal
        SONUC.write_text(json.dumps(eski, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
