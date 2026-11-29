"""Tedarikçi A kataloğu PDF'inden çizimi olmayan panellerin kesitini çıkarır (KARARLAR 19).

python -X utf8 pdf_panel.py          ölç + geçenleri DWG yap, uretilen/pdften.json'a ekle
python -X utf8 pdf_panel.py --olc    yalnız ölç

Panelin ön yüzündeki dolgu PDF'te ayrı bir çokgen; üst ve alt yüz ondan okunur (sacın iç yüzü).
Ölçek: faydalı genişlik ölçü çizgisi. Kalınlık PDF'te sayı değil (h): çizildiği gibi bırakılır, ölçü yazısı X, şirket paftalarındaki gibi.
Sınama: genişlik; hadve ve tekrar adımı (çatı); yüzey düzgünlüğü ya da dalga adımı (cephe). Doğruluk: gerçek DWG'lerle karşılaştırma.
"""
import argparse
import collections
import hashlib
import json
import shutil
import tempfile

import ezdxf
import pymupdf
from ezdxf import recover

from cizim_cevir import CIKTI, FORMAT, acad, katmanlari_kur, onizle
from cizim_isle import KOK, kisa_yol
from pdf_cikar import AYAR, SONUC, duzlestir, gercek_cizgi, karsilastir, sadelestir, tekrar, y_nerede
from tanimlar import SP, TEDARIKCI, TEDARIKCI_URUNLER, autocad_kurali

ADIM = 0.05  # pt
HADVE_YUZDE, HADVE_MM, ADIM_YUZDE, TEKRAR_ESIK = 4.0, 1.5, 1.5, 0.90
CC, CE, SO = "Çatı Panelleri", "Cephe Panelleri", "Soğuk Oda Panelleri"
TY_C, PIR_C, FB = "Mineral Yün Yalıtımlı Çatı Paneli", "Poliüretan/PIR Yalıtımlı Çatı Paneli", "Fibro Panel"
PIR_D, SIN, AKU, SOG = "Poliüretan/PIR Yalıtımlı Cephe Paneli", "Mineral Yün Yalıtımlı Sinüs Cephe Paneli", "Mineral Yün Yalıtımlı Akustik Cephe Paneli", "Soğuk Depo Paneli"

# ad, sayfa, çokgen (x0, y0), ölçü y, faydalı, hadve, adım, nervür yönü, alt, ürün, tip, desen
# UYDURMA ÖRNEK koordinatlar: gerçek bir katalog PDF'ine ait değildir; kendi PDF'inize göre doldurun.
PANELLER = [
    ("PIR Çatı PNL-C1003", 6, (100, 200), 260, 1000, 35, 500, "ust", CC, PIR_C, "PNL-C1003", None),
    ("PIR Cephe PNL-D1000 gizli vidalı", 7, (100, 200), 250, 1000, None, None, None, CE, PIR_D, "PNL-D1000", "Trapez"),
]
# Gerçek DWG'si olanlar: yöntemin doğruluğu
KALIBRE = [
    ("Mineral Yün PNL-C1005", 5, (100, 200), 260, 1000, 35, "ust", "TY 100 ÇATI Panels.dwg"),
]


def tekrar_ic(nokta, faydali):
    """Tekrar sınaması, kenet bölgesi dışında: uçtaki kenet boşluğu katsayıyı düşürüyor, eşik değişmez."""
    a, b = 0.03 * faydali, 0.95 * faydali
    n = sorted(nokta)
    # köşeleri kırpmak ilk köşeden önceki aralığı boş bırakıp sıfır saydırıyordu: aralık boyunca yeniden örneklenir
    ic = [(q - a, y_nerede(n, q + 0.01)) for q in [a + i * 2 for i in range(int((b - a) / 2) + 1)]]
    return tekrar([p for p in ic if p[1] is not None], b - a)


def cokgen(cizim, xy):
    al = [x for x in cizim if x["type"] in ("f", "fs") and abs(x["rect"].x0 - xy[0]) < 1.5 and abs(x["rect"].y0 - xy[1]) < 1.5 and x["rect"].width > 150 and len(x["items"]) > 20]
    return max(al, key=lambda x: x["rect"].width) if al else None


def olcu(cizim, r, y_ol):
    """Çokgenin altındaki faydalı ölçü çizgisi ve iki yan çizgisi: (x sol, x sağ)."""
    cizgi = [i for x in cizim if x["type"] == "s" for i in x["items"] if i[0] == "l"]
    if y_ol is None:  # bu sayfada ölçü çizgisi başka parçalarla karışık: çokgenin hemen altındaki en uzun çizgi
        al = [i for i in cizgi if abs(i[1].y - i[2].y) < 0.05 and r.y1 < i[1].y < r.y1 + 70 and abs(i[2].x - i[1].x) > r.width * 0.75]
    else:
        al = [i for i in cizgi if abs(i[1].y - i[2].y) < 0.05 and abs(i[1].y - y_ol) < 1.5 and abs(i[2].x - i[1].x) > r.width * 0.6]
    if not al:
        return None
    u = max(al, key=lambda i: abs(i[2].x - i[1].x))
    y = u[1].y
    a, b = sorted((u[1].x, u[2].x))
    dus = [i for i in cizgi if abs(i[1].x - i[2].x) < 0.05 and min(i[1].y, i[2].y) - 1 <= y <= max(i[1].y, i[2].y) + 1]
    sol = [i[1].x for i in dus if abs(i[1].x - a) < 7]
    sag = [i[1].x for i in dus if abs(i[1].x - b) < 7]
    return (min(sol, key=lambda v: abs(v - a)) if sol else a, min(sag, key=lambda v: abs(v - b)) if sag else b)


def zincirler(seg, x0, x1):
    """Her x'te çokgenin üstü ve altı."""
    n = int((x1 - x0) / ADIM) + 1
    ust, alt = [None] * n, [None] * n
    for a, b, c, d in seg:
        if a > c:
            a, b, c, d = c, d, a, b
        for i in range(max(0, int((a - x0) / ADIM)), min(n - 1, int((c - x0) / ADIM) + 1) + 1):
            x = x0 + i * ADIM
            if a - 1e-6 <= x <= c + 1e-6:
                ys = (b, d) if c - a < 1e-6 else (b + (d - b) * (x - a) / (c - a),)
                for y in ys:
                    ust[i] = y if ust[i] is None else min(ust[i], y)
                    alt[i] = y if alt[i] is None else max(alt[i], y)
    return [(x0 + i * ADIM, y) for i, y in enumerate(ust) if y is not None], [(x0 + i * ADIM, y) for i, y in enumerate(alt) if y is not None]


def mod(zincir):
    """En çok geçen y: düz yüzey seviyesi."""
    say = collections.Counter(round(y, 1) for _, y in zincir)
    return say.most_common(1)[0][0]


def halka_sade(halka, tol):
    """Kapalı halka: başı sonu aynı nokta olunca Douglas-Peucker iki noktaya düşüyor; en uzak noktadan ikiye bölünür."""
    bas = halka[0]
    i = max(range(len(halka)), key=lambda j: (halka[j][0] - bas[0]) ** 2 + (halka[j][1] - bas[1]) ** 2)
    a, b = sadelestir(halka[: i + 1], tol), sadelestir(halka[i:] + [bas], tol)
    return a[:-1] + b[:-1]


def _kesis(a, b, c, d):
    """İki doğru parçasının kesişim noktası; değmeler sayılmaz."""
    def o(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    o1, o2, o3, o4 = o(a, b, c), o(a, b, d), o(c, d, a), o(c, d, b)
    if o1 * o2 >= 0 or o3 * o4 >= 0:
        return None
    t = o3 / (o3 - o4)
    return (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))


def kesisimler(h):
    n, say = len(h), []
    for i in range(n):
        for j in range(i + 2, n):
            if (j + 1) % n == i:
                continue
            q = _kesis(h[i], h[(i + 1) % n], h[j], h[(j + 1) % n])
            if q:
                say.append((i, j, q))
    return say


def alan(h):
    return abs(sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(h, h[1:] + h[:1]))) / 2


def cikar(d, sayfa, xy, y_ol, faydali, yon):
    p = d[sayfa - 1]
    cizim = p.get_drawings()
    x = cokgen(cizim, xy)
    if x is None:
        return {"hata": "çokgen bulunamadı"}
    r = x["rect"]
    o = olcu(cizim, r, y_ol)
    if not o:
        return {"hata": "ölçü çizgisi bulunamadı"}
    xs, xg = o
    k = faydali / (xg - xs)
    seg = duzlestir(x)
    ust, alt = zincirler(seg, r.x0, r.x1)
    mm = lambda z: [((a - xs) * k, (r.y1 - b) * k) for a, b in z]
    ust_mm, alt_mm = mm(ust), mm(alt)
    icerde = lambda z: [q for q in z if 0.04 * faydali <= q[0] <= 0.96 * faydali]  # kenet bölgesi hariç
    du, da = mod(icerde(ust_mm)), mod(icerde(alt_mm))
    sonuc = {"olcek": k, "kalinlik": du - da, "duz_alt": da, "genislik": max(q[0] for q in ust_mm) - min(q[0] for q in ust_mm), "ust": sadelestir(ust_mm, 0.15), "alt": sadelestir(alt_mm, 0.15),
             "pt": {"xs": xs, "y1": r.y1, "olcek": k, "kutu": tuple(r)}, "parca": len(x["items"])}
    if yon == "ust":
        sonuc["hadve_olcum"] = max(q[1] for q in icerde(ust_mm)) - du
        sonuc["tekrar"] = tekrar_ic(sonuc["ust"], faydali)
    elif yon == "alt":
        sonuc["hadve_olcum"] = da - min(q[1] for q in icerde(alt_mm))
        sonuc["tekrar"] = tekrar_ic(sonuc["alt"], faydali)
    elif yon == "dalga":
        sonuc["hadve_olcum"] = max(q[1] for q in icerde(ust_mm)) - min(q[1] for q in icerde(ust_mm))
        sonuc["tekrar"] = tekrar_ic(sonuc["ust"], faydali)
    else:
        ic_u, ic_a = icerde(ust_mm), icerde(alt_mm)
        sonuc["duzgunluk"] = {"ust_mm": max(q[1] for q in ic_u) - min(q[1] for q in ic_u), "alt_mm": max(q[1] for q in ic_a) - min(q[1] for q in ic_a)}
    # DWG için tek kapalı sınır (perspektif yok, çokgenin kendisi)
    halka, on = [], None
    for i in x["items"]:
        if i[0] == "l":
            for q in (i[1], i[2]):
                t = ((q.x - xs) * k, (r.y1 - q.y) * k)
                if t != on:
                    halka.append(t)
                on = t
        elif i[0] == "c":
            for a0, b0, c0, e0 in duzlestir({"items": [i]}):
                t = ((c0 - xs) * k, (r.y1 - e0) * k)
                if t != on:
                    halka.append(t)
                on = t
    sonuc["halka"] = halka_sade(halka, 0.1)  # PDF'teki kesit çizgisi; alt yüzde dalgalı ve düz çizgi kesişir, çizgi olarak sorun değil
    if len(sonuc["halka"]) < 12:
        return {"hata": "kesit sınırı çözülemedi"}
    # tarama sınırı ayrı: üst ve alt zarf, x'e göre tek değerli olduğu için kendini kesmez
    sonuc["sinir"] = sonuc["ust"] + list(reversed(sonuc["alt"]))
    sonuc["sinir_kesisim"] = len(kesisimler(sonuc["sinir"]))
    a_s, beklenen = alan(sonuc["sinir"]), (du - da) * sonuc["genislik"]
    sonuc["sinir_alan_orani"] = a_s / beklenen if beklenen > 0 else 0
    return sonuc


def sinav(u, s):
    """Yayın sınaması: (geçti, neden listesi)."""
    ad, _, _, _, fay, had, adim, yon, *_ = u
    n = []
    if s["sinir_kesisim"]:
        n.append(f"tarama sınırı {s['sinir_kesisim']} yerde kesişiyor")
    if not 0.85 <= s["sinir_alan_orani"] <= 1.6:  # nervürlerle büyür, kalınlık × genişlikten çok sapmamalı
        n.append(f"kesit alanı beklenenin {s['sinir_alan_orani']:.2f} katı")
    if not 0.98 <= s["genislik"] / fay <= 1.12:
        n.append(f"genişlik {s['genislik']:.0f} mm, faydalı {fay}")
    if had:
        if abs(s["hadve_olcum"] - had) > max(HADVE_MM, had * HADVE_YUZDE / 100):
            n.append(f"hadve {s['hadve_olcum']:.1f}, Tedarikçi A {had}")
        if s["tekrar"]["katsayi"] < TEKRAR_ESIK or abs(s["tekrar"]["kayma_mm"] - adim) / adim * 100 > ADIM_YUZDE:
            n.append(f"tekrar {s['tekrar']}, beklenen adım {adim}")
    elif yon == "dalga":
        n.append("PDF'te hadve ve dalga adımı yok, sınanamadı")  # genişlik tek başına yetmez: KARARLAR 18
    else:
        if s["duzgunluk"]["ust_mm"] > 15 or s["duzgunluk"]["alt_mm"] > 15:
            n.append(f"yüzey düz değil {s['duzgunluk']}")
    if not 20 < s["kalinlik"] < 160:
        n.append(f"çizilmiş kalınlık {s['kalinlik']:.0f} mm")
    return not n, n


def dwg(u, s, format_doc, is_k):
    ad, sayfa, _, _, fay, had, adim, yon, alt_k, urun, tip, desen = u
    kimlik = "c" + hashlib.sha1(("pdf:" + ad).encode("utf-8")).hexdigest()[:10]
    kural = autocad_kurali(alt_k, urun)
    kat = [k["ad"] for k in kural["katmanlar"]]
    doc = ezdxf.new("R2018", setup=True)
    _, sonra = katmanlari_kur(doc, format_doc)
    doc.header["$INSUNITS"] = 4
    m = doc.modelspace()
    panel, dolgu = kat[0], kat[1] if len(kat) > 1 else None
    m.add_lwpolyline(s["halka"], close=True, dxfattribs={"layer": panel})
    dagilim = {panel: 1}
    if dolgu:
        h = m.add_hatch(dxfattribs={"layer": dolgu})
        h.paths.add_polyline_path(s["sinir"], is_closed=True)
        if dolgu == "E_TASYUNU":
            h.set_pattern_fill("MUDST", scale=1)
        else:
            h.set_pattern_fill("HONEY", scale=2.5, angle=-60)
        dagilim[dolgu] = 1
    xler, yler = [p[0] for p in s["halka"]], [p[1] for p in s["halka"]]
    if "E_MEMBRAN" in kat:  # Fibro: üst yüz membran (Tedarikçi A kaplama bilgisi)
        m.add_line((min(xler), max(yler)), (max(xler), max(yler)), dxfattribs={"layer": "E_MEMBRAN"})
        dagilim["E_MEMBRAN"] = 1
    b = max(fay / 40, 8)
    st = doc.dimstyles.new("KATALOG")
    st.dxf.dimtxt, st.dxf.dimasz, st.dxf.dimexo, st.dxf.dimexe, st.dxf.dimgap, st.dxf.dimtad = b, b * 0.7, b * 0.4, b * 0.4, b * 0.3, 1
    st.dxf.dimdec, st.dxf.dimtih, st.dxf.dimtoh = 0, 0, 0
    y_a = min(yler)
    m.add_linear_dim(base=(0, y_a - b * 5), p1=(0, y_a), p2=(fay, y_a), dimstyle="KATALOG", dxfattribs={"layer": "E_DIMAN"}).render()
    # kalınlık: düz yüzler arası, ölçü yazısı X
    x_sag = max(xler) + b * 4
    da = s["duz_alt"]
    m.add_linear_dim(base=(x_sag, 0), p1=(max(xler), da), p2=(max(xler), da + s["kalinlik"]), angle=90, text="X", dimstyle="KATALOG", dxfattribs={"layer": "E_DIMAN"}).render()
    dagilim["E_DIMAN"] = 2
    m.add_text(f"{ad} - TEDARIKCI A KATALOGU S.{sayfa} KAYNAKLI, YAKLASIK KESIT. KALINLIK X (CIZIMDE {s['kalinlik']:.0f} MM). URETIM OLCUSU DEGILDIR.".replace("İ", "I").replace("ı", "i"), height=b,
               dxfattribs={"layer": "E_YAZI", "insert": (0, y_a - b * 9)})
    dagilim["E_YAZI"] = 1
    ara, cik, geri = is_k / "q.dxf", is_k / "q.dwg", is_k / "qg.dxf"
    for f in (cik, geri):
        f.unlink(missing_ok=True)
    doc.saveas(ara)
    yukle = "".join(f"-LINETYPE\nL\n{c}\nacadiso.lin\n\n" for c in sorted(set(sonra.values())))
    ata = "".join(f'-LAYER\nLT\n{c}\n"{a}"\n\n' for a, c in sonra.items())
    acad(ara, f'FILEDIA\n0\nCMDDIA\n0\n{yukle}{ata}SAVEAS\n2018\n"{cik.as_posix()}"\nQUIT\nY\n', is_k)
    if not cik.exists():
        return None, None, "AutoCAD DWG yazamadı"
    acad(cik, f'FILEDIA\n0\nCMDDIA\n0\nDXFOUT\n"{geri.as_posix()}"\n16\nQUIT\nY\n', is_k)
    if not geri.exists():
        return None, None, "DWG geri okunamadı"
    son, _ = recover.readfile(str(geri))
    say = collections.Counter(e.dxf.layer for e in son.modelspace())
    if any(say.get(a, 0) != n for a, n in dagilim.items()) or son.layers.get("E_TASYUNU").dxf.linetype != "BATTING":
        return None, None, f"Doğrulama tutmadı {dict(say)} / {dagilim}"
    CIKTI.mkdir(parents=True, exist_ok=True)
    shutil.copy2(cik, CIKTI / f"{kimlik}.dwg")
    onizle(son, kimlik)
    return kimlik, dagilim, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--olc", action="store_true")
    a = ap.parse_args()
    d = pymupdf.open(AYAR["tedarikci_pdf"])
    print("== DOĞRULUK: gerçek DWG'si olanlar")
    dogruluk = []
    for ad, sayfa, xy, y_ol, fay, had, yon, dosya in KALIBRE:
        s = cikar(d, sayfa, xy, y_ol, fay, yon)
        if "hata" in s:
            print(" ", ad, s["hata"])
            continue
        # kenet bölgesi dışı: uçtaki boşluk sıfır noktasını 40 mm kaydırıyordu
        zincir = [q for q in (s["alt"] if yon == "alt" else s["ust"]) if 0.03 * fay <= q[0] <= 0.95 * fay]
        gercek = gercek_cizgi(dosya)
        # bazı DWG'lerde panel ters çizilmiş (nervür aşağı): iki yön de denenir
        k = min((karsilastir(zincir, gercek, 170), karsilastir(zincir, [(a_, -b_) for a_, b_ in gercek], 170)), key=lambda t: t[0])
        dogruluk.append({"ad": ad, "ortalama_mm": round(k[0], 2), "yuzde95_mm": round(k[4], 2), "en_buyuk_mm": round(k[1], 2), "hadve_olcum": round(s.get("hadve_olcum", 0), 1), "hadve": had})
        print(f"  {ad}: ortalama {k[0]:.2f} mm, %95'i {k[4]:.2f}, en büyük {k[1]:.2f}; hadve {s.get('hadve_olcum', 0):.1f}/{had}, çizilmiş kalınlık {s['kalinlik']:.0f}, genişlik {s['genislik']:.0f}")
    print("== ÇIKARMA")
    kalin = {u["urun"]: u.get("kalinliklar", []) for u in TEDARIKCI_URUNLER}
    sonuc = []
    is_k = kisa_yol(tempfile.gettempdir()) / "autocad_katalog"
    format_doc, _ = recover.readfile(str(FORMAT))
    for u in PANELLER:
        ad, sayfa, xy, y_ol, fay, had, adim, yon, alt_k, urun, tip, desen = u
        s = cikar(d, sayfa, xy, y_ol, fay, yon)
        if "hata" in s:
            print(f"  YOK    {ad}: {s['hata']}")
            sonuc.append({"tur": "panel", "ad": ad, "durum": "hata", "neden": s["hata"], "sayfa": sayfa})
            continue
        gecti, neden = sinav(u, s)
        print(f"  {'GEÇTİ ' if gecti else 'KALDI '} {ad}: ölçek {s['olcek']:.2f}, genişlik {s['genislik']:.0f}, kalınlık {s['kalinlik']:.0f}, hadve {s.get('hadve_olcum', 0):.1f}/{had}, tekrar {s.get('tekrar')}, sınır kesişimi {s['sinir_kesisim']}, alan oranı {s['sinir_alan_orani']:.2f} {neden}")
        kay = {"tur": "panel", "ad": ad, "sayfa": sayfa, "kategori": SP, "alt": alt_k, "urun": urun, "tip": tip, "desen": desen, "faydali": fay, "hadve": had, "adim": adim, "kalinliklar": kalin.get(urun, []),
               "hadve_olcum": round(s.get("hadve_olcum", 0), 1), "kalinlik_cizim": round(s["kalinlik"]), "genislik": round(s["genislik"]), "olcek": round(s["olcek"], 3), "tekrar": s.get("tekrar"),
               "durum": "gecti" if gecti else "kaldi", "neden": "; ".join(neden), "pt": s["pt"], "halka": [[round(x, 2), round(y, 2)] for x, y in s["halka"]]}
        if gecti and not a.olc:
            kimlik, dagilim, h = dwg(u, s, format_doc, is_k)
            if h:
                kay.update(durum="hata", neden=h)
            else:
                kay.update(id=kimlik, dagilim=dagilim)
        sonuc.append(kay)
    json.dump({"dogruluk": dogruluk, "urunler": sonuc}, open(tempfile.gettempdir() + "/panel_olc.json", "w", encoding="utf-8"), ensure_ascii=False)
    if not a.olc:
        eski = json.loads(SONUC.read_text(encoding="utf-8")) if SONUC.exists() else {"dogruluk": [], "urunler": []}
        eski["urunler"] = [u for u in eski["urunler"] if u.get("tur") != "panel"] + sonuc
        eski["dogruluk_panel"] = dogruluk
        SONUC.write_text(json.dumps(eski, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
