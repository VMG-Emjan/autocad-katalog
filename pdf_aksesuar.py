"""Tedarikçi A kataloğu: aksesuar kesitleri, süngerler, vidalar, anahtar pafta → formatlı DWG (KARARLAR 23).

python -X utf8 pdf_aksesuar.py

Aksesuar: tek çizgi. Ölçek tablodaki açılımdan: çizgi boyu = açılım. Her şekil kendi ölçeğinde çizilmiş, oranlar yaklaşık.
Sünger: kapalı şekil. PDF ölçü vermez; genişlik 1000 mm alınır, 4 tekrarın 250 mm adıma oturması sınanır.
Vida: küçük simge. Ölçeksiz şablon, 1 pt = 1 mm yalnız makul boyda açılsın diye.
Anahtar pafta: detay numaralarının binadaki yeri. Ölçeksiz. Rakamlar PDF'te yazı değil dolu çizgi: E_NOTE'a çizgi olarak taşınır, delikleri korunur.
Metal Kiremit burada yok: yalnız perspektif var, yükseklik verilmemiş, kesit uydurulmaz.

Doğrulama: DWG AutoCAD'den yeniden okunur, PDF pikselleriyle karşılaştırılır; %96 altı yayımlanmaz.
"""
import collections
import hashlib
import json
import math
import shutil
import tempfile

import ezdxf
import pymupdf
from ezdxf import recover
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from cizim_cevir import CIKTI, FORMAT, acad, katmanlari_kur, onizle
from cizim_isle import KOK, kisa_yol
from pdf_cikar import AYAR
from pdf_detay import K as DETAY_K, dogrula, koyu, sayfa_oku, yol_parcalari
from tanimlar import AKSESUARLAR, SUNGERLER, VIDALAR

SONUC = KOK / "uretilen" / "pdf_aksesuar.json"
ESIK = 96.0
HARPUSTA_ACILIM = 800  # tablo 600-1000 veriyor, proje ölçüsü; orta değer
# UYDURMA ÖRNEK koordinatlar: gerçek bir katalog PDF'ine ait değildir; kendi PDF'inize göre doldurun.
VIDA_SUTUN = [150.0, 230.0, 310.0, 390.0, 470.0, 550.0]
ANAHTAR_BANT = (300, 700)


def kimlik(ad):
    return "c" + hashlib.sha1(f"pdf-aksesuar:{ad}".encode()).hexdigest()[:10]


def uzunluk(n):
    return sum(math.dist(a, b) for a, b in zip(n, n[1:]))


def yeni_doc(format_doc):
    doc = ezdxf.new("R2018", setup=True)
    _, sonra = katmanlari_kur(doc, format_doc)
    doc.header["$INSUNITS"] = 4
    if "Arial" not in doc.styles:
        doc.styles.add("Arial", font="arial.ttf")
    return doc, sonra


def kaydet(doc, sonra, is_k):
    """AutoCAD'e yazdırır, geri okur: (dwg yolu, okunan doc) ya da (None, neden)."""
    ara, cik, geri = is_k / "m.dxf", is_k / "m.dwg", is_k / "mg.dxf"
    for f in (cik, geri):
        f.unlink(missing_ok=True)
    doc.saveas(ara)
    yukle = "".join(f"-LINETYPE\nL\n{v}\nacadiso.lin\n\n" for v in sorted(set(sonra.values())))
    ata = "".join(f'-LAYER\nLT\n{v}\n"{a}"\n\n' for a, v in sonra.items())
    acad(ara, f'FILEDIA\n0\nCMDDIA\n0\n{yukle}{ata}SAVEAS\n2018\n"{cik.as_posix()}"\nQUIT\nY\n', is_k)
    if not cik.exists():
        return None, "AutoCAD DWG yazamadı"
    acad(cik, f'FILEDIA\n0\nCMDDIA\n0\nDXFOUT\n"{geri.as_posix()}"\n16\nQUIT\nY\n', is_k)
    if not geri.exists():
        return None, "DWG geri okunamadı"
    son, _ = recover.readfile(str(geri))
    return cik, son


def piksel(p, son, kutu, cevir):
    """(PDF çizgilerinin DWG'de bulunan yüzdesi, DWG çizgilerinin PDF'te bulunan yüzdesi). cevir: DWG noktası → PDF pt."""
    Z = 6.0
    r = pymupdf.Rect(kutu)
    px = p.get_pixmap(matrix=pymupdf.Matrix(Z, Z), clip=r, alpha=False, colorspace=pymupdf.csGRAY)
    pdf = Image.frombytes("L", (px.width, px.height), px.samples).point(lambda v: 255 if v < 195 else 0)
    cz = Image.new("L", pdf.size, 0)
    D = ImageDraw.Draw(cz)
    yer = lambda q: ((q[0] - r.x0) * Z, (q[1] - r.y0) * Z)
    for e in son.modelspace():
        if e.dxftype() != "LWPOLYLINE":
            continue
        n = [yer(cevir(a, b)) for a, b in e.get_points("xy")]
        if e.closed:
            n.append(n[0])
        D.line(n, fill=255, width=3)
    genis = lambda g: g.filter(ImageFilter.MaxFilter(9))
    say = lambda g: sum(g.histogram()[1:])
    a, b = say(pdf), say(cz)
    pdf_kacan = say(ImageChops.darker(pdf, ImageChops.invert(genis(cz))))
    dwg_kacan = say(ImageChops.darker(cz, ImageChops.invert(genis(pdf))))
    return round(100 * (a - pdf_kacan) / a, 1) if a else 0, round(100 * (b - dwg_kacan) / b, 1) if b else 0


def yazi_ekle(m, metin, sol, alt, boy):
    m.add_text(metin, height=boy, dxfattribs={"layer": "E_YAZI", "insert": (sol, alt), "style": "Arial"})


def yayimla(kim, son):
    CIKTI.mkdir(parents=True, exist_ok=True)
    onizle(son, kim)


def tablo_satiri(p, y0, y1, x0, x1):
    return " ".join(w[4] for w in p.get_text("words") if y0 <= (w[1] + w[3]) / 2 <= y1 and x0 <= w[0] < x1)


def aksesuarlar(d, format_doc, is_k):
    p = d[43]
    cizgi = sorted((x for x in p.get_drawings() if x["type"] == "s" and abs((x.get("width") or 0) - 0.818) < 0.01 and x["rect"].x1 < 141 and 255 < x["rect"].y0 < 640),
                   key=lambda x: x["rect"].y0)
    assert len(cizgi) == len(AKSESUARLAR), len(cizgi)
    cik = []
    for ad, x in zip(AKSESUARLAR, cizgi):
        q = x["rect"]
        orta = (q.y0 + q.y1) / 2
        isim = tablo_satiri(p, orta - 17, orta + 17, 142, 226).replace("(radiuslu) ", "")
        assert isim.split()[0].lower().replace("i", "ı") == ad.split()[0].lower().replace("i", "ı") or isim.split()[0] == ad.split()[0], (ad, isim)
        kal = tablo_satiri(p, orta - 17, orta + 17, 227, 311)
        aci = tablo_satiri(p, orta - 17, orta + 17, 312, 396)
        parca = yol_parcalari(x)
        boy = sum(uzunluk(n) for n in parca)
        hedef = HARPUSTA_ACILIM if "-" in aci else float(aci)
        k = hedef / boy
        doc, sonra = yeni_doc(format_doc)
        m = doc.modelspace()
        T = lambda a, b: ((a - q.x0) * k, (q.y1 - b) * k)
        for n in parca:
            m.add_lwpolyline([T(*v) for v in n], dxfattribs={"layer": "E_AKSESUAR BYL."})
        olcek = max(q.width, q.height) * k
        yazi_ekle(m, f"{ad.upper()} - AÇILIM {aci} MM - SAC {kal} MM", 0, -olcek * .09, olcek * .035)
        yazi_ekle(m, "TEDARİKÇİ A KATALOĞU S.44 KAYNAKLI, YAKLAŞIK. ÜRETİM ÖLÇÜSÜ DEĞİL.", 0, -olcek * .15, olcek * .028)
        kim = kimlik(ad)
        r = {"ad": ad, "id": kim, "grup": "aksesuar", "sayfa": 44, "kalinlik": kal, "acilim": aci, "cizilen_acilim": hedef, "mm_pt": round(k, 2), "parca": len(parca),
             "kat": "Aksesuar ve Diğer", "alt": "Bitiş Aksesuarları"}
        dwg, son = kaydet(doc, sonra, is_k)
        if dwg is None:
            cik.append({**r, "durum": "hata", "neden": son})
            continue
        okunan = sum(uzunluk(list(e.get_points("xy"))) for e in son.modelspace() if e.dxftype() == "LWPOLYLINE")
        a, b = piksel(p, son, (q.x0 - 3, q.y0 - 3, q.x1 + 3, q.y1 + 3), lambda u, v: (u / k + q.x0, q.y1 - v / k))
        r.update(boy_okunan=round(okunan, 1), pdf_dwg=a, dwg_pdf=b, dagilim=dict(collections.Counter(e.dxf.layer for e in son.modelspace())))
        if abs(okunan - hedef) > hedef * .005 or min(a, b) < ESIK:
            r.update(durum="kaldi", neden=f"boy {okunan:.1f}/{hedef}, piksel {a}/{b}")
        else:
            shutil.copy2(dwg, CIKTI / f"{kim}.dwg")
            yayimla(kim, son)
            r.update(durum="gecti", boyut=(CIKTI / f"{kim}.dwg").stat().st_size)
        cik.append(r)
    return cik


def rib_adimi(n):
    """Süngerin iç diş çizgisi: dişlerin ortaları arası ortalama pt."""
    ys = collections.Counter(round(v[1], 0) for v in n)
    y, _ = ys.most_common(1)[0]
    xs = sorted(v[0] for v in n if abs(v[1] - y) < 0.6)
    return xs, y


def sungerler(d, format_doc, is_k):
    p = d[44]
    sekil = sorted((x for x in p.get_drawings() if x["type"] == "fs" and x["rect"].y0 > 400 and x["rect"].width > 400), key=lambda x: x["rect"].y0)
    assert len(sekil) == 2
    cik = []
    for ad, x in zip(SUNGERLER, sekil):
        q = x["rect"]
        n = max(yol_parcalari(x), key=len)
        k = 1000 / q.width
        ust_dis = [v[0] for v in n if abs(v[1] - (q.y0 if "Etek" in ad else 477.8)) < 0.6]
        ust_dis = sorted(ust_dis)
        orta = [(a + b) / 2 for a, b in zip(ust_dis[2:-2:2], ust_dis[3:-2:2])]
        adim = [(b - a) * k for a, b in zip(orta, orta[1:])]
        doc, sonra = yeni_doc(format_doc)
        m = doc.modelspace()
        T = lambda a, b: ((a - q.x0) * k, (q.y1 - b) * k)
        m.add_lwpolyline([T(*v) for v in n], close=True, dxfattribs={"layer": "E_BLOK"})
        yazi_ekle(m, f"{ad.upper()} - 1000 MM PANEL GENİŞLİĞİ VARSAYIMIYLA", 0, -38, 18)
        yazi_ekle(m, "TEDARİKÇİ A KATALOĞU S.45 KAYNAKLI, YAKLAŞIK. PDF ÖLÇÜ VERMİYOR.", 0, -62, 14)
        kim = kimlik(ad)
        yuk = q.height * k
        r = {"ad": ad, "id": kim, "grup": "sunger", "sayfa": 45, "genislik": 1000, "yukseklik": round(yuk, 1), "adimlar": [round(v, 1) for v in adim], "mm_pt": round(k, 3),
             "kat": "Aksesuar ve Diğer", "alt": "Sünger"}
        dwg, son = kaydet(doc, sonra, is_k)
        if dwg is None:
            cik.append({**r, "durum": "hata", "neden": son})
            continue
        a, b = piksel(p, son, (q.x0 - 3, q.y0 - 3, q.x1 + 3, q.y1 + 3), lambda u, v: (u / k + q.x0, q.y1 - v / k))
        r.update(pdf_dwg=a, dwg_pdf=b, dagilim=dict(collections.Counter(e.dxf.layer for e in son.modelspace())))
        if not adim or any(abs(v - 250) > 3 for v in adim) or min(a, b) < ESIK:
            r.update(durum="kaldi", neden=f"adım {adim}, piksel {a}/{b}")
        else:
            shutil.copy2(dwg, CIKTI / f"{kim}.dwg")
            yayimla(kim, son)
            r.update(durum="gecti", boyut=(CIKTI / f"{kim}.dwg").stat().st_size)
        cik.append(r)
    return cik


def vidalar(d, format_doc, is_k):
    p = d[44]
    sekil = [x for x in p.get_drawings() if x["type"] in ("s", "fs") and 230 < x["rect"].y0 and x["rect"].y1 < 255 and x["rect"].x0 > 156 and x["rect"].height < 20]
    cik = []
    for i, ad in enumerate(VIDALAR):
        hucre = [x for x in sekil if VIDA_SUTUN[i] < (x["rect"].x0 + x["rect"].x1) / 2 < VIDA_SUTUN[i + 1]]
        x0, x1 = min(x["rect"].x0 for x in hucre), max(x["rect"].x1 for x in hucre)
        y0, y1 = min(x["rect"].y0 for x in hucre), max(x["rect"].y1 for x in hucre)
        doc, sonra = yeni_doc(format_doc)
        m = doc.modelspace()
        T = lambda a, b: (a - x0, y1 - b)
        adet = 0
        for x in hucre:
            for n in yol_parcalari(x):
                kapali = math.dist(n[0], n[-1]) < .02 and len(n) > 3
                m.add_lwpolyline([T(*v) for v in (n[:-1] if kapali else n)], close=kapali, dxfattribs={"layer": "E_BLOK"})
                adet += 1
        yazi_ekle(m, f"{ad.upper()} - ŞEMATİK, ÖLÇEKSİZ", 0, -5, 2.4)
        yazi_ekle(m, "TEDARİKÇİ A KATALOĞU S.45 SİMGESİNDEN. ÖLÇÜ ALMA.", 0, -9, 1.8)
        kim = kimlik(ad)
        cap = tablo_satiri(p, 282, 300, VIDA_SUTUN[i], VIDA_SUTUN[i + 1]) or "5,5"  # Şapkalı ve Panel birleşik hücre
        vboy = tablo_satiri(p, 302, 320, VIDA_SUTUN[i], VIDA_SUTUN[i + 1])
        r = {"ad": ad, "id": kim, "grup": "vida", "sayfa": 45, "cap": cap, "boy": vboy, "nesne_cizgi": adet, "kat": "Bağlantı Elemanları", "alt": "Vida / Dübel"}
        dwg, son = kaydet(doc, sonra, is_k)
        if dwg is None:
            cik.append({**r, "durum": "hata", "neden": son})
            continue
        a, b = piksel(p, son, (x0 - 2, y0 - 2, x1 + 2, y1 + 2), lambda u, v: (u + x0, y1 - v))
        r.update(pdf_dwg=a, dwg_pdf=b, dagilim=dict(collections.Counter(e.dxf.layer for e in son.modelspace())))
        if a < ESIK:  # beyaz dolgunun örttüğü çizgiler DWG'de duruyor: ters yön yalnız bilgi
            r.update(durum="kaldi", neden=f"piksel {a}/{b}")
        else:
            shutil.copy2(dwg, CIKTI / f"{kim}.dwg")
            yayimla(kim, son)
            r.update(durum="gecti", boyut=(CIKTI / f"{kim}.dwg").stat().st_size)
        cik.append(r)
    return cik


def anahtar_pafta(d, format_doc, is_k):
    p = d[45]
    sekil, yazi = sayfa_oku(p, ANAHTAR_BANT)
    doc, sonra = yeni_doc(format_doc)
    m = doc.modelspace()
    say = collections.Counter()
    T = lambda q: (q[0] * DETAY_K, -q[1] * DETAY_K)
    for x in sekil:
        dolu = x["type"] in ("f", "fs") and koyu(x.get("fill"))
        # rakam ve nokta dolu, bina çizgisi değil; "4" dolgu ve çizgi olarak iki ayrı şekil, çizgisi de rakam boyunda çok parçalı
        rakam_cizgisi = len(x["items"]) >= 5 and max(x["rect"].width, x["rect"].height) < 9
        kat = "E_NOTE" if dolu or rakam_cizgisi else "E_BLOK"
        at = {"layer": kat}
        if (x.get("dashes") or "").strip() not in ("", "[] 0"):
            at["linetype"] = "DASHED"
        parca = yol_parcalari(x)
        kapali = []
        for n in parca:
            kap = (math.dist(n[0], n[-1]) < 0.05 and len(n) > 3) or (dolu and len(n) >= 3)
            n2 = [T(v) for v in n]
            if kap and math.dist(n[0], n[-1]) < 0.05:
                n2 = n2[:-1]
            m.add_lwpolyline(n2, close=kap, dxfattribs=at)
            say[kat] += 1
            if dolu and kap and len(n2) >= 3:
                kapali.append(n2)
        if kapali:  # aynı taramada: iç içe halka delik olur (4, 6, 8, 9, 0)
            h = m.add_hatch(dxfattribs={"layer": kat})
            for n2 in kapali:
                h.paths.add_polyline_path(n2, is_closed=True)
            h.set_solid_fill()
            say[kat] += 1
    for y in yazi:
        m.add_text(y["t"], height=y["boy"] * DETAY_K * 0.72, dxfattribs={"layer": "E_YAZI", "insert": T(y["kok"]), "style": "Arial"})
        say["E_YAZI"] += 1
    m.add_text("ANAHTAR PAFTA - TEDARIKCI A KATALOGU S.46 KAYNAKLI. RAKAMLAR DETAY NUMARASIDIR. OLCEKSIZDIR.", height=40, dxfattribs={"layer": "E_YAZI", "insert": (30 * DETAY_K, -(ANAHTAR_BANT[1] + 6) * DETAY_K)})
    say["E_YAZI"] += 1
    kim = kimlik("Anahtar Pafta")
    r = {"ad": "Anahtar Pafta", "id": kim, "grup": "anahtar", "sayfa": 46, "kat": "Mimari Detaylar", "alt": "Anahtar Pafta", "dagilim": dict(say)}
    dwg, son = kaydet(doc, sonra, is_k)
    if dwg is None:
        return [{**r, "durum": "hata", "neden": son}]
    kapsama, _ = dogrula(p, son, ANAHTAR_BANT)
    dag = collections.Counter(e.dxf.layer for e in son.modelspace())
    r.update(pdf_dwg=round(kapsama, 1), nesne=sum(dag.values()))
    if kapsama < ESIK or any(dag.get(a, 0) != v for a, v in say.items()):
        return [{**r, "durum": "kaldi", "neden": f"kapsama {kapsama:.1f}, katman {dict(dag)}"}]
    shutil.copy2(dwg, CIKTI / f"{kim}.dwg")
    yayimla(kim, son)
    return [{**r, "durum": "gecti", "boyut": (CIKTI / f"{kim}.dwg").stat().st_size}]


def main():
    d = pymupdf.open(AYAR["tedarikci_pdf"])
    is_k = kisa_yol(tempfile.gettempdir()) / "autocad_katalog"
    format_doc, _ = recover.readfile(str(FORMAT))
    cik = aksesuarlar(d, format_doc, is_k) + sungerler(d, format_doc, is_k) + vidalar(d, format_doc, is_k) + anahtar_pafta(d, format_doc, is_k)
    SONUC.write_text(json.dumps(cik, ensure_ascii=False, indent=1), encoding="utf-8")
    for r in cik:
        print(f"{r['durum']:6s} {r['ad']:16s} s{r['sayfa']} " + " ".join(f"{a}={r[a]}" for a in ("acilim", "cizilen_acilim", "boy_okunan", "mm_pt", "parca", "kalinlik", "yukseklik", "adimlar", "cap", "boy", "pdf_dwg", "dwg_pdf", "nesne", "dagilim") if a in r) + " " + r.get("neden", ""), flush=True)


if __name__ == "__main__":
    main()
