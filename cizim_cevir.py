"""Tedarikçi A çizimlerini Kişi A'nın formatına çevirir: katman, renk, kalınlık. Geometriye dokunmaz.

python -X utf8 cizim_cevir.py [dosya adında geçen metin]
Çıktı: uretilen/cevrilmis/<id>.dwg · onizleme/{png,svg}/<id>_f.* · uretilen/cevirme_raporu.json
Asıl dosya okunmaz bile: cizim_isle.py'nin ürettiği DXF kopyasından çalışır. Her dosyada DWG'ye yazılan sonuç
yeniden okunup kaynakla karşılaştırılır (tür sayısı, koordinat izi); tutmazsa çizim yayımlanmaz.
Kararlar: KARARLAR.md 16.
"""
import collections
import json
import logging
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from ezdxf import bbox, recover
from ezdxf.addons.drawing import Frontend, RenderContext, layout as L
from ezdxf.addons.drawing.config import BackgroundPolicy, ColorPolicy, Configuration, LineweightPolicy
from ezdxf.addons.drawing.pymupdf import PyMuPdfBackend
from ezdxf.addons.drawing.svg import SVGBackend

from cizim_isle import ACCORE, CIZIM_KOK, ENVANTER, KOK, kisa_yol, nfc

logging.disable(logging.WARNING)
FORMAT = KOK / "kaynak" / "as_build_format.dxf"
CIKTI = KOK / "uretilen" / "cevrilmis"
RAPOR = KOK / "uretilen" / "cevirme_raporu.json"
EK_KATMAN = {"E_KOMBİPANEL": (6, -3, "Continuous"), "E_PIR": (61, -3, "HIDDEN"), "E_KASET": (70, -3, "Continuous"), "E_NEMSET": (15, -3, "Continuous")}  # formatta yok, KARARLAR 15 ve 24
CATI, CEPHE, TY = "E_ÇATI PANELİ", "E_CEPHE PANELİ", "E_TASYUNU"
ANTET_KAT = {"ANTET": "E_ANTET", "ANTET_YAZISI": "E_ANTET", "035": "E_ANTET", "07": "E_ANTET"}
IZ = "Tedarikci A Autocad Cizim/"

# ana: ana geometri katmanı (iki paftada [sol, sağ]). antet: bbox oranıyla bölgeler (x0, y0, x1, y1).
# renk: nesne rengi → katman. tarama: desen → katman. belirsiz: anlamı çizimden çıkmayan renkler, ana katmana gider ve raporlanır.
TANIM = {
    IZ + "trc105.dwg": {"ana": "E_TRAPEZ"},
    IZ + "TRC94.dwg": {"ana": "E_TRAPEZ"},
    IZ + "TRD90 ÇATI.dwg": {"ana": "E_TRAPEZ", "antet": [(0, 0, 1, 0.075), (0.855, 0, 1, 0.18)]},
    IZ + "TRD90 ÇATI VE CEPHE.dwg": {"ana": "E_TRAPEZ", "antet": [(0, 0, 1, 0.24)]},
    IZ + "ORNEK - TEDARIKCI A - TRC-90 Teknik Çizim.dwg": {"ana": "E_TRAPEZ", "antet": [(0, 0, 1, 0.235)]},
    IZ + "Kaset Çizim.dwg": {"ana": "E_KASET", "katman": {"GALVANİZLİ AKSESUAR": "E_KASET", "KST6014 KASET": "E_KASET"}},
    IZ + "TY 100 ÇATI Panels.dwg": {"ana": CATI, "tarama": {"MUDST": TY}},
    IZ + "TY 80 ÇATI Panels_120517.dwg": {"ana": CATI, "tarama": {"MUDST": TY}},
    IZ + "ORNEK - Tedarikci A Cephe TY Panel Kesit.dwg": {"ana": CEPHE},
    IZ + "tırtıl desen cephe.dwg": {"ana": CEPHE, "tarama": {"MUDST": TY}},
    IZ + "tırtıldesencephe.dwg": {"ana": CEPHE, "katman": ANTET_KAT, "renk": {44: TY}, "tarama": {"MUDST": TY}, "belirsiz": {1, 7, 142}, "antet": [(0.84, 0.81, 0.95, 0.96)]},
    IZ + "ORNEK - TEDARIKCI A - Çatı Cephe Panel Çizimi.dwg": {"ana": [CATI, CEPHE], "katman": ANTET_KAT, "renk": {44: TY}, "tarama": {"MUDST": TY}, "belirsiz": {1, 5, 7, 256}, "yontem": "lisp",
        "antet": [(0.216, 0.083, 0.432, 0.255), (0.734, 0.083, 0.95, 0.255), (0.388, 0.82, 0.432, 0.93), (0.906, 0.82, 0.95, 0.93)]},
    IZ + "Kombi 4H.DWG": {"ana": "E_KOMBİPANEL", "renk": {251: "E_MEMBRAN"}, "tarama": {"HONEY": "E_PIR", "GENERAL_DASH": TY}},
    IZ + "Kombi 5H.DWG": {"ana": "E_KOMBİPANEL", "ust_cizgi": "E_MEMBRAN"},
    IZ + "TRC105 + APVC.dwg": {"atla": "13 kaynak katmanı ve metre ölçekli geometri var (CER, DUVAR, 19 ...). Katmanların anlamı çizimden çıkmıyor; sistem detayı elle çevrilmeli."},
}


def marka_tanimlari():
    """Tedarikçi A dışı panel ve trapezler: dosya dosya çözülmedi, ürün kuralından kaba ayrım (KARARLAR 21). Detay paftaları ve bağlantı elemanları alınmaz."""
    from tanimlar import CIZIMLER, TEDARIKCI, autocad_kurali
    cik = {}
    for yol, c in CIZIMLER.items():
        r = c["kayitlar"][0]
        if r["marka"] == TEDARIKCI or c["tur"] == "Uygulama detayları" and "Tedarikçi I" not in yol or c.get("mukerrer"):
            continue
        kural = autocad_kurali(r["alt_kategori"], r["urun"])
        if not kural:
            continue
        kat = [k["ad"] for k in kural["katmanlar"]]
        t = {"ana": kat[0], "kaba": True, "tarama_hep": kat[1] if len(kat) > 1 else "E_HATCH"}
        if len(c["kayitlar"]) > 1:  # Tedarikçi I: üstte çatı, altta cephe
            t["ana_y"] = [autocad_kurali(q["alt_kategori"], q["urun"])["katmanlar"][0]["ad"] for q in c["kayitlar"]]
        cik[yol] = t
    return cik


def katmanlari_kur(doc, kaynak):
    """Formattaki E_ katmanları. Var olan katmanın ayarı formata göre düzeltilir.
    BATTING / HIDDEN burada tanımlanmaz: BATTING'i ezdxf ile kopyalamak açılmayan DWG üretti (KARARLAR 16); AutoCAD acadiso.lin'den yükler.
    Döndürür: katman adları, {katman: AutoCAD'in atayacağı çizgi tipi}."""
    hedef = {}
    for l in kaynak.layers:
        if l.dxf.name.startswith("E_"):
            hedef[l.dxf.name] = (abs(l.dxf.color), l.dxf.get("lineweight", -3), l.dxf.get("linetype", "Continuous"))
    hedef.update(EK_KATMAN)
    sonra = {}
    for ad, (renk, kalin, cizgi) in hedef.items():
        l = doc.layers.get(ad) if ad in doc.layers else doc.layers.add(ad)
        l.dxf.color, l.dxf.lineweight = renk, kalin
        if cizgi.lower() == "continuous" or cizgi in doc.linetypes:
            l.dxf.linetype = cizgi
        else:
            l.dxf.linetype = "Continuous"
            sonra[ad] = cizgi
    return set(hedef), sonra


def icinde(kutu, ana, bolge):
    if not kutu.has_data or any(math.isnan(v) for v in kutu.extmin.xy):
        return False
    g, y = ana.size.x, ana.size.y
    x0, y0, x1, y1 = bolge
    m = kutu.center
    return ana.extmin.x + x0 * g <= m.x <= ana.extmin.x + x1 * g and ana.extmin.y + y0 * y <= m.y <= ana.extmin.y + y1 * y


def sinifla(e, t, ana):
    """(katman, belirsiz_mi). Sıra: kaynak katman, ölçü, antet, yazı, tarama, renk, ana."""
    ty = e.dxftype()
    if e.dxf.layer in (t.get("katman") or {}):
        return t["katman"][e.dxf.layer], False
    if e.dxf.layer.startswith("E_"):
        return e.dxf.layer, False
    if ty == "DIMENSION":
        return "E_DIMAN", False
    if ty == "OLE2FRAME":
        return "E_ANTET", False  # gömülü logo
    k = bbox.extents([e], fast=True)
    if ty == "LWPOLYLINE" and k.has_data and k.size.y >= 0.95 * ana.size.y and k.size.x >= 0.45 * ana.size.x and ana.size.y > 300:
        return "E_ANTET", False  # pafta çerçevesi
    if any(icinde(k, ana, b) for b in t.get("antet") or []):
        return "E_ANTET", False
    if ty in ("TEXT", "MTEXT"):
        return "E_YAZI", False
    if ty == "HATCH":
        if t.get("kaba") and e.dxf.solid_fill and k.has_data and k.size.x < 0.1 * ana.size.x:
            return "E_ANTET", False  # logo; büyük düz dolgu panel gövdesidir (Tedarikçi E)
        return (t.get("tarama") or {}).get(e.dxf.pattern_name, t.get("tarama_hep", "E_HATCH")), False
    if t.get("kaba") and ty == "LINE" and k.has_data and (k.size.x >= 0.9 * ana.size.x and k.size.y < 1 or k.size.y >= 0.9 * ana.size.y and k.size.x < 1):
        return "E_ANTET", False  # pafta kenarı
    renk = e.dxf.get("color", 256)
    if renk in (t.get("renk") or {}):
        return t["renk"][renk], False
    a = t["ana"]
    if t.get("ana_y"):
        a = t["ana_y"][0] if (k.center.y if k.has_data else ana.center.y) > ana.center.y else t["ana_y"][1]
    if isinstance(a, list):
        a = a[0] if (k.center.x if k.has_data else ana.center.x) < ana.center.x else a[1]
    return a, renk in (t.get("belirsiz") or ())


def bylayer(e):
    e.dxf.color = 256
    for ad in ("true_color", "color_name"):
        if e.dxf.hasattr(ad):
            e.dxf.discard(ad)
    if e.dxf.hasattr("linetype"):
        e.dxf.linetype = "BYLAYER"
    if e.dxf.hasattr("lineweight"):
        e.dxf.lineweight = -1


def cevir_doc(doc, t, kaynak_format):
    hedef, sonra_cizgi = katmanlari_kur(doc, kaynak_format)
    msp = doc.modelspace()
    ana = bbox.extents(msp, fast=True)
    dagilim, belirsiz = collections.Counter(), collections.Counter()
    for e in msp:
        kat, b = sinifla(e, t, ana)
        if b:
            belirsiz[f"renk {e.dxf.get('color', 256)} {e.dxftype()}"] += 1
        e.dxf.layer = kat
        bylayer(e)
        dagilim[kat] += 1
    if t.get("ust_cizgi"):  # en üstteki uzun yatay çizgi: Kombi'de membran (Tedarikçi A kaplama bilgisi)
        cizgi = [e for e in msp if e.dxftype() == "LINE" and abs(e.dxf.end.x - e.dxf.start.x) > 0.8 * ana.size.x]
        ust = max(cizgi, key=lambda e: e.dxf.start.y)
        dagilim[ust.dxf.layer] -= 1
        ust.dxf.layer = t["ust_cizgi"]
        dagilim[t["ust_cizgi"]] += 1
    for b in doc.blocks:
        if b.name.startswith("*D"):  # ölçü içi: ölçünün katmanını izlesin
            for e in b:
                e.dxf.layer, e.dxf.color = "0", 0
        elif not b.is_any_layout:
            for e in b:
                e.dxf.layer = (t.get("katman") or {}).get(e.dxf.layer, "0")
                bylayer(e)
    for s in doc.dimstyles:  # ölçü renkleri katmandan gelsin
        for ad in ("dimclrd", "dimclre", "dimclrt"):
            s.dxf.set(ad, 0)
    kullanilan = {e.dxf.layer for l in doc.layouts for e in l} | {e.dxf.layer for b in doc.blocks for e in b}
    for l in list(doc.layers):
        ad = l.dxf.name
        if ad not in ("0", "Defpoints") and ad not in hedef and ad not in kullanilan:
            doc.layers.remove(ad)
    doc.header["$INSUNITS"] = 4  # format milimetre; kaynaklarda inç / metre yazıyor ama geometri zaten mm
    doc.header["$CLAYER"] = "0"
    return {k: v for k, v in dagilim.items() if v}, dict(belirsiz), sonra_cizgi


def iz(doc):
    """Geometri izi: tür sayısı ve yuvarlatılmış sınırlar. Katman ve renkten bağımsız."""
    say, kume = collections.Counter(), collections.Counter()
    for e in doc.modelspace():
        say[e.dxftype()] += 1
        k = bbox.extents([e], fast=True)
        if k.has_data and not any(math.isnan(v) or math.isinf(v) for v in (*k.extmin.xyz, *k.extmax.xyz)):
            kume[(e.dxftype(), *(round(v, 2) for v in (*k.extmin.xy, *k.extmax.xy)))] += 1
    return say, kume


def acad(girdi, betik_metni, is_k):
    betik = is_k / "islem.scr"
    betik.write_text(betik_metni, encoding="cp1254")  # katman adında Türkçe harf var (E_PIR, E_ÇATI ...)
    subprocess.run([str(ACCORE), "/i", str(girdi), "/s", str(betik), "/l", "en-US"], capture_output=True, timeout=280, cwd=str(is_k), stdin=subprocess.DEVNULL)


def lisp_yaz(doc, kaynak_katman, k, sonra_cizgi, is_k, dwg):
    """AEC / OLE nesnesi olan dosya ezdxf'ten geçince AutoCAD çöküyor: asıl DWG'nin kopyasında AutoCAD komutlarıyla çevirir."""
    girdi = next(p for p in CIZIM_KOK.rglob("*") if p.is_file() and nfc(p.relative_to(CIZIM_KOK).as_posix()) == k["yol"])
    kopya = is_k / "ara.dwg"
    shutil.copy2(girdi, kopya)
    sat = ['(setvar "CMDECHO" 0)', '(setvar "INSUNITS" 4)']
    for c in sorted(set(sonra_cizgi.values())):
        sat.append(f'(command "_.-LINETYPE" "_L" "{c}" "acadiso.lin" "")')
    for l in doc.layers:
        a = l.dxf.name
        if not a.startswith("E_"):
            continue
        cizgi = sonra_cizgi.get(a, l.dxf.get("linetype", "Continuous"))
        kalin = l.dxf.get("lineweight", -3)
        lw = f' "_LW" "{kalin / 100:.2f}" ""' if kalin >= 0 else ""
        sat.append(f'(command "_.-LAYER" "_M" "{a}" "_C" "{abs(l.dxf.color)}" ""{lw} "_LT" "{cizgi}" "" "_S" "0" "")')
    for e in doc.modelspace():
        sat.append(f'(if (setq e (handent "{e.dxf.handle}")) (command "_.CHPROP" e "" "_LA" "{e.dxf.layer}" "_C" "BYLAYER" "_LT" "BYLAYER" "_LW" "BYLAYER" ""))')
    if kaynak_katman:
        sat.append(f'(command "_.-PURGE" "_LA" "{",".join(sorted(kaynak_katman))}" "_N")')
    # komutlar betiğin içinde: LISP dosyası yüklemek AutoCAD'in SECURELOAD ayarına takılıyor, o ayar değiştirilmez
    govde = "\n".join(sat)
    acad(kopya, f'FILEDIA\n0\nCMDDIA\n0\n{govde}\nSAVEAS\n2018\n"{dwg.as_posix()}"\nQUIT\nY\n', is_k)
    kopya.unlink(missing_ok=True)


def onizle(doc, ad):
    for st in doc.styles:
        st.dxf.font, st.dxf.bigfont = "arial.ttf", ""
    msp = doc.modelspace()
    kutu = bbox.extents(msp, fast=True)
    ayar = Configuration(background_policy=BackgroundPolicy.BLACK, color_policy=ColorPolicy.COLOR, lineweight_policy=LineweightPolicy.ABSOLUTE)
    g, y = max(kutu.size.x, 1e-6), max(kutu.size.y, 1e-6)
    w, h = (300, max(60, 300 * y / g)) if g >= y else (max(60, 300 * g / y), 300)
    sayfa = L.Page(w, h, L.Units.mm, margins=L.Margins.all(3))
    cizgi = L.Settings(fit_page=True, max_stroke_width=0.0012, min_stroke_width=0.0003, fixed_stroke_width=0.0005)
    s = SVGBackend()
    Frontend(RenderContext(doc), s, config=ayar).draw_layout(msp)
    (KOK / "onizleme" / "svg" / f"{ad}_f.svg").write_text(s.get_string(sayfa, settings=cizgi), encoding="utf-8")
    p = PyMuPdfBackend()
    Frontend(RenderContext(doc), p, config=ayar).draw_layout(msp)
    (KOK / "onizleme" / "png" / f"{ad}_f.png").write_bytes(p.get_pixmap_bytes(sayfa, fmt="png", dpi=96, settings=cizgi))


def bir(k, t, kaynak_format, is_k):
    r = {"id": k["id"], "ad": k["ad"], "yol": k["yol"]}
    if t.get("atla"):
        return {**r, "durum": "cevrilmedi", "neden": t["atla"]}
    dxf = is_k / f"{k['md5']}.dxf"
    doc, _ = recover.readfile(str(dxf))
    once = iz(doc)
    kaynak_kat = {e.dxf.layer for e in doc.modelspace()} - {"0"}
    r["dagilim"], r["belirsiz"], sonra_cizgi = cevir_doc(doc, t, kaynak_format)
    dwg, geri = is_k / "sonuc.dwg", is_k / "geri.dxf"
    for f in (dwg, geri):
        f.unlink(missing_ok=True)
    yukle = "".join(f"-LINETYPE\nL\n{c}\nacadiso.lin\n\n" for c in sorted(set(sonra_cizgi.values())))
    ata = "".join(f'-LAYER\nLT\n{c}\n"{a}"\n\n' for a, c in sonra_cizgi.items())
    if t.get("yontem") == "lisp":
        lisp_yaz(doc, {a for a in kaynak_kat if not a.startswith("E_")}, k, sonra_cizgi, is_k, dwg)
    else:
        ara = is_k / "ara.dxf"
        doc.saveas(ara)
        acad(ara, f'FILEDIA\n0\nCMDDIA\n0\n{yukle}{ata}SAVEAS\n2018\n"{dwg.as_posix()}"\nQUIT\nY\n', is_k)
    if not dwg.exists() and t.get("yontem") != "lisp":  # ezdxf'ten geçince açılmayan dosya: asıl DWG kopyasında betikle
        lisp_yaz(doc, {a for a in kaynak_kat if not a.startswith("E_")}, k, sonra_cizgi, is_k, dwg)
        r["yontem"] = "betik"
    if not dwg.exists():
        return {**r, "durum": "hata", "neden": "AutoCAD DWG yazamadı"}
    acad(dwg, f'FILEDIA\n0\nCMDDIA\n0\nDXFOUT\n"{geri.as_posix()}"\n16\nQUIT\nY\n', is_k)
    if not geri.exists():
        return {**r, "durum": "hata", "neden": "Doğrulama için DWG geri okunamadı"}
    son, _ = recover.readfile(str(geri))
    sonra = iz(son)
    tur_ok = once[0] == sonra[0]
    fark = sum(((once[1] - sonra[1]) + (sonra[1] - once[1])).values())
    renkli = sum(1 for e in son.modelspace() if e.dxf.get("color", 256) != 256)
    izinli = set(r["dagilim"]) | {"0"}
    yanlis = sum(1 for e in son.modelspace() if e.dxf.layer not in izinli)
    r["dogrulama"] = {"tur_ayni": tur_ok, "koordinat_farki": fark, "nesne": sum(once[0].values()), "bylayer_olmayan": renkli, "yanlis_katman": yanlis,
                      "birim": son.header.get("$INSUNITS"), "katman_ayar": {a: [abs(son.layers.get(a).dxf.color), son.layers.get(a).dxf.lineweight, son.layers.get(a).dxf.linetype] for a in r["dagilim"]}}
    # koordinat izi, AutoCAD'in yuvarlamasından kaynaklı küçük farklara izin verir: %1 üstü hata
    cizgi_tut = all(son.layers.get(a).dxf.linetype == c for a, c in sonra_cizgi.items())
    r["dogrulama"]["cizgi_tipi_tuttu"] = cizgi_tut
    if not tur_ok or fark > max(2, 0.02 * sum(once[0].values())) or renkli or yanlis or not cizgi_tut:
        return {**r, "durum": "hata", "neden": "Doğrulama tutmadı; çizim yayımlanmadı"}
    CIKTI.mkdir(parents=True, exist_ok=True)
    shutil.copy2(dwg, CIKTI / f"{k['id']}.dwg")
    onizle(son, k["id"])
    return {**r, "durum": "tamam", "kaba": bool(t.get("kaba"))}


def main():
    suz = sys.argv[1] if len(sys.argv) > 1 else ""
    tanim = {nfc(a): v for a, v in {**TANIM, **marka_tanimlari()}.items()}
    env = {k["yol"]: k for k in json.loads(ENVANTER.read_text(encoding="utf-8"))}
    is_k = kisa_yol(tempfile.gettempdir()) / "autocad_katalog"
    kaynak_format, _ = recover.readfile(str(FORMAT))
    eski = json.loads(RAPOR.read_text(encoding="utf-8")) if RAPOR.exists() else {}
    for yol, t in tanim.items():
        if suz and suz not in yol:
            continue
        r = bir(env[yol], t, kaynak_format, is_k)
        eski[r["id"]] = r
        d = r.get("dogrulama") or {}
        print(f"{r['durum']:10s} {r['ad'][:42]:42s} nesne={d.get('nesne')} fark={d.get('koordinat_farki')} belirsiz={sum((r.get('belirsiz') or {}).values())} {r.get('dagilim', '')} {r.get('neden', '')[:70]}", flush=True)
    RAPOR.write_text(json.dumps(eski, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
