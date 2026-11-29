"""Paftaları parçalara ayırır: python -X utf8 _calisma/parca_kur.py [çizim_id ...] → uretilen/parcalar.json, uretilen/parca/*.dwg, onizleme/parca/*.png

İstek: paftada hangi kesit / detay isteniyorsa yalnız onu kopyalamak.
Yöntem: çizimin (formatlıysa formatlı, değilse özgün) kopyası DXF'e çevrilir; model alanındaki nesneler yakınlıklarına göre gruplanır.
- Çerçeve (çizim alanının kenarına dayanan büyük nesneler) ve çerçeve şeridindeki küçük işaretler (bölge harfleri) parça olmaz.
- Antet parça olmaz: içinde antet sözcükleri (TARİH, ÇİZEN, DRAWN, ÖLÇEK ...) geçen grup atılır; antette kişi adı olabilir, yazdırılmaz.
- Yalnız yazıdan oluşan küçük grup (başlık) en yakın çizime katılır.
En az iki parçası olan çizim için her parça kendi DWG'si olarak yazılır (-WBLOCK; taban noktası parçanın sol alt köşesi).
Asıl dosyalara yazılmaz; çalışma kopyası geçici klasörde.
"""
import ctypes
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path

from ezdxf import bbox, recover
from ezdxf.addons.drawing import Frontend, RenderContext, layout
from ezdxf.addons.drawing import pymupdf as pm
from ezdxf.addons.drawing.config import BackgroundPolicy, ColorPolicy, Configuration

KOK = Path(__file__).resolve().parent.parent
AYAR = json.loads((KOK / "ayar.json").read_text(encoding="utf-8"))
CIZIM_KOK = KOK / AYAR["cizim_kok"]
CEVRILMIS = KOK / "uretilen" / "cevrilmis"
PARCA_DWG = KOK / "uretilen" / "parca"
PARCA_PNG = KOK / "onizleme" / "parca"
CIKTI = KOK / "uretilen" / "parcalar.json"
ANTET = re.compile(r"TAR[İI]H|\bDATE\b|[ÇC][İI]ZEN|DRAWN|KONTROL|CHECK|ONAY|APPROV|[ÖO]L[ÇC]EK|SCALE|REV[İI]ZYON|REVISION|PAFTA|SHEET|[ÇC][İI]Z[İI]M NO|DWG NO|DESIGN|PROJE NO|M[ÜU][ŞS]TER[İI]|CLIENT", re.I)
LOGO = re.compile(r"ROOF\s*&\s*FACADE|FACADE SYSTEMS|CEPHE S[İI]STEMLER[İI]", re.I)
BOLUNUR = {"Paftalı teknik resim", "Uygulama detayları", "Sistem detayı"}
EN_AZ_NESNE = 5          # bundan küçük grup (tek ölçü, tek blok) ayrı parça olmaz; tüm çizim kopyasında yine var
EN_AZ_BOY = 0.03         # parçanın büyük kenarı, çizim alanının büyük kenarının en az bu kadarı
CIZIM = ("LWPOLYLINE", "POLYLINE", "HATCH", "ARC", "CIRCLE", "SPLINE", "INSERT", "ELLIPSE", "SOLID")
BASLIK = re.compile(r"DETAY|KES[İI]T|B[İI]RLE[ŞS][İI]M|G[ÖO]R[ÜU]N[ÜU][ŞS]|PANEL|PROF[İI]L|DETAIL|SECTION", re.I)


def kisa(p):
    b = ctypes.create_unicode_buffer(600)
    ctypes.windll.kernel32.GetShortPathNameW(str(p), b, 600)
    return Path(b.value)


def konsol(girdi, betik, k, sure=240):
    (k / "is.scr").write_text(betik, encoding="cp1254")
    subprocess.run([AYAR["accoreconsole"], "/i", str(girdi), "/s", str(k / "is.scr"), "/l", "en-US"], capture_output=True, timeout=sure, cwd=str(k), stdin=subprocess.DEVNULL)


def asil(yol):
    for bicim in ("NFC", "NFD"):
        p = CIZIM_KOK / unicodedata.normalize(bicim, yol)
        if p.is_file():
            return p
    for p in CIZIM_KOK.rglob("*"):
        if p.is_file() and unicodedata.normalize("NFC", p.relative_to(CIZIM_KOK).as_posix()) == yol:
            return p
    raise FileNotFoundError(yol)


def metin(e):
    try:
        return e.plain_text() if e.dxftype() == "MTEXT" else (e.dxf.get("text") or "")
    except Exception:
        return ""


def grupla(kutular, bosluk):
    """Kutuları bosluk kadar büyütüp değenleri birleştirir (ızgara ile, union-find)."""
    ana = list(range(len(kutular)))

    def kok(i):
        while ana[i] != i:
            ana[i] = ana[ana[i]]
            i = ana[i]
        return i
    hucre = max(bosluk * 4, 1e-6)
    izgara = {}
    for i, (x0, y0, x1, y1) in enumerate(kutular):
        for gx in range(int(math.floor((x0 - bosluk) / hucre)), int(math.floor((x1 + bosluk) / hucre)) + 1):
            for gy in range(int(math.floor((y0 - bosluk) / hucre)), int(math.floor((y1 + bosluk) / hucre)) + 1):
                izgara.setdefault((gx, gy), []).append(i)
    for liste in izgara.values():
        for a in range(len(liste)):
            i = liste[a]
            xi0, yi0, xi1, yi1 = kutular[i]
            for j in liste[a + 1:]:
                xj0, yj0, xj1, yj1 = kutular[j]
                if xi0 - bosluk <= xj1 and xj0 <= xi1 + bosluk and yi0 - bosluk <= yj1 and yj0 <= yi1 + bosluk:
                    ri, rj = kok(i), kok(j)
                    if ri != rj:
                        ana[ri] = rj
    gruplar = {}
    for i in range(len(kutular)):
        gruplar.setdefault(kok(i), []).append(i)
    return list(gruplar.values())


def birlesik(kutular, idx):
    return [min(kutular[i][0] for i in idx), min(kutular[i][1] for i in idx), max(kutular[i][2] for i in idx), max(kutular[i][3] for i in idx)]


def parcala(doc):
    ms = doc.modelspace()
    nes, kut = [], []
    for e in ms:
        if e.dxftype() in ("VIEWPORT", "ATTDEF"):
            continue
        try:
            k = bbox.extents([e], fast=True)
        except Exception:
            continue
        if not k.has_data:
            continue
        nes.append(e)
        kut.append((k.extmin.x, k.extmin.y, k.extmax.x, k.extmax.y))
    if len(nes) < 4:
        return []
    X0, Y0 = min(k[0] for k in kut), min(k[1] for k in kut)
    X1, Y1 = max(k[2] for k in kut), max(k[3] for k in kut)
    W, H = X1 - X0, Y1 - Y0
    if W <= 0 or H <= 0:
        return []
    # Formata çevrilmiş paftada çerçeve ve antet E_ANTET katmanında: doğrudan dışarıda.
    # Çerçeve: bir yönde çizim alanının çoğunu, öbür yönde en az üçte birini kaplayan dikdörtgen (yan yana birden çok pafta olabilir).
    cerceve = {i for i, k in enumerate(kut) if nes[i].dxf.layer == "E_ANTET" or
               ((k[3] - k[1]) > 0.8 * H and (k[2] - k[0]) > 0.3 * W) or ((k[2] - k[0]) > 0.8 * W and (k[3] - k[1]) > 0.3 * H)}
    secili = [i for i in range(len(nes)) if i not in cerceve]
    # Her paftada iç içe çerçeveler olur; bölge harfleri ikisinin arasında. Çizim alanı = her paftanın en içteki çerçevesi.
    buyuk = [kut[i] for i in cerceve if (kut[i][2] - kut[i][0]) > 0.3 * W and (kut[i][3] - kut[i][1]) > 0.3 * H]
    ic = [a for a in buyuk if not any(b is not a and b[0] >= a[0] and b[1] >= a[1] and b[2] <= a[2] and b[3] <= a[3] and b != a for b in buyuk)]
    if ic:
        pay = 0.002 * max(W, H)
        secili = [i for i in secili if any(kut[i][0] >= a[0] - pay and kut[i][1] >= a[1] - pay and kut[i][2] <= a[2] + pay and kut[i][3] <= a[3] + pay for a in ic)]
    if secili:
        X0, Y0 = min(kut[i][0] for i in secili), min(kut[i][1] for i in secili)
        X1, Y1 = max(kut[i][2] for i in secili), max(kut[i][3] for i in secili)
        W, H = max(X1 - X0, 1e-6), max(Y1 - Y0, 1e-6)
    bosluk = 0.012 * max(W, H)
    gruplar = [[secili[j] for j in g] for g in grupla([kut[i] for i in secili], bosluk)]
    serit = 0.03 * max(W, H)
    parca, yazilik = [], []
    for g in gruplar:
        k = birlesik(kut, g)
        yazi = [metin(nes[i]) for i in g if nes[i].dxftype() in ("TEXT", "MTEXT", "ATTRIB")]
        if any(ANTET.search(t) for t in yazi):
            continue  # antet
        alan = (k[2] - k[0]) * (k[3] - k[1])
        kenarda = k[0] - X0 < serit or X1 - k[2] < serit or k[1] - Y0 < serit or Y1 - k[3] < serit
        if kenarda and len(g) < 6 and alan < 0.002 * W * H:
            continue  # çerçeve şeridindeki bölge harfi / işaret
        if all(nes[i].dxftype() in ("TEXT", "MTEXT") for i in g):
            yazilik.append((g, k))
            continue
        if len(g) < 3 and alan < 0.0005 * W * H:
            continue
        if not any(nes[i].dxftype() in CIZIM for i in g):
            continue  # yalnız çizgi ve yazı: kalınlık / antet tablosu, kopyalanacak bir kesit değil
        parca.append({"idx": list(g), "kutu": k})
    parca = [p for p in parca if len(p["idx"]) >= EN_AZ_NESNE and max(p["kutu"][2] - p["kutu"][0], p["kutu"][3] - p["kutu"][1]) >= EN_AZ_BOY * max(W, H)]
    # Üretici logosu ("ÇATI VE CEPHE SİSTEMLERİ / ROOF & FACADE SYSTEMS") tek başına parça olmaz; logolu ama içinde kesit olan büyük grup kalır.
    parca = [p for p in parca if not (len(p["idx"]) < 60 and any(LOGO.search(metin(nes[i])) for i in p["idx"] if nes[i].dxftype() in ("TEXT", "MTEXT")))]
    for g, k in yazilik:  # başlık yazısı en yakın çizime
        if not parca:
            break
        mx, my = (k[0] + k[2]) / 2, (k[1] + k[3]) / 2
        en_yakin = min(parca, key=lambda p: math.dist((mx, my), (min(max(mx, p["kutu"][0]), p["kutu"][2]), min(max(my, p["kutu"][1]), p["kutu"][3]))))
        uz = math.dist((mx, my), (min(max(mx, en_yakin["kutu"][0]), en_yakin["kutu"][2]), min(max(my, en_yakin["kutu"][1]), en_yakin["kutu"][3])))
        if uz < 6 * bosluk:
            en_yakin["idx"] += g
            en_yakin["kutu"] = birlesik(kut, en_yakin["idx"])
    if len(parca) < 2:
        return []
    parca.sort(key=lambda p: (-round(p["kutu"][3] / (0.1 * H)), p["kutu"][0]))  # yukarıdan aşağı, soldan sağa
    # Ad için başlık yazısı: parçanın içinde ya da yakınında, katmanına bakılmaz (formatlı paftada başlıklar antet katmanında).
    # Antet sözcüğü geçen yazı ve kısa çağrı yazıları ("A-DETAY") ad olmaz.
    adaylar = []
    for i, e in enumerate(nes):
        if e.dxftype() in ("TEXT", "MTEXT"):
            t = re.sub(r"\s+", " ", re.sub(r"%%[UuOoKk]", "", metin(e))).strip()  # %%U: altı çizili yazı kodu
            if BASLIK.search(t) and not ANTET.search(t) and 10 <= len(t) < 70:
                h = e.dxf.get("char_height", 0) if e.dxftype() == "MTEXT" else e.dxf.get("height", 0)
                adaylar.append((h, t, ((kut[i][0] + kut[i][2]) / 2, (kut[i][1] + kut[i][3]) / 2)))
    sonuc, kullanilan = [], set()
    for no, p in enumerate(parca, 1):
        k = p["kutu"]
        yakin = [(h, t) for h, t, (mx, my) in adaylar if t not in kullanilan and k[0] - 6 * bosluk <= mx <= k[2] + 6 * bosluk and k[1] - 2 * bosluk <= my <= k[3] + 8 * bosluk]
        baslik = [t for h, t in sorted(yakin, key=lambda a: -a[0])]
        if baslik:
            kullanilan.add(baslik[0])
        sonuc.append({"no": no, "ad": re.sub(r"\s+", " ", baslik[0]) if baslik else f"Parça {no}", "kutu": [round(v, 3) for v in p["kutu"]],
                      "nesne": len(p["idx"]), "tutamak": [nes[i].dxf.handle for i in p["idx"]], "_nes": [nes[i] for i in p["idx"]]})
    return sonuc


def kucuk_resim(doc, nesneler, hedef):
    b = pm.PyMuPdfBackend()
    Frontend(RenderContext(doc), b, config=Configuration(background_policy=BackgroundPolicy.BLACK, color_policy=ColorPolicy.COLOR)).draw_entities(nesneler)
    hedef.write_bytes(b.get_pixmap_bytes(layout.Page(90, 60, layout.Units.mm, margins=layout.Margins.all(2)), fmt="png",
                                          settings=layout.Settings(fit_page=True, min_stroke_width=0.1, fixed_stroke_width=0.12), dpi=110))


def main():
    k = json.loads((KOK / "uretilen" / "katalog.json").read_text(encoding="utf-8"))
    suz = set(sys.argv[1:])
    eski = json.loads(CIKTI.read_text(encoding="utf-8")) if CIKTI.exists() else {}
    PARCA_DWG.mkdir(parents=True, exist_ok=True)
    PARCA_PNG.mkdir(parents=True, exist_ok=True)
    gec = kisa(tempfile.gettempdir()) / "autocad_katalog" / "parca"
    for c in k["cizimler"]:
        if c.get("pdften") or c.get("mukerrer_id") or not c["ad"].lower().endswith(".dwg") or (suz and c["id"] not in suz):
            continue
        if c["tur"] not in BOLUNUR:  # tek kesitli profil dosyası: bölmek yalnız ölçü ve yazı kırıntısı üretiyor
            if eski.pop(c["id"], None):
                for eskip in list(PARCA_DWG.glob(f"{c['id']}_*.dwg")) + list(PARCA_PNG.glob(f"{c['id']}_*.png")):
                    eskip.unlink()
            continue
        formatli = (c.get("cevrim") or {}).get("durum") == "tamam"
        try:
            kaynak = CEVRILMIS / f"{c['id']}.dwg" if formatli else asil(c["yol"])
        except FileNotFoundError:
            print(c["id"], "dosya yok")
            continue
        shutil.rmtree(gec, ignore_errors=True)
        gec.mkdir(parents=True)
        shutil.copy2(kaynak, gec / "k.dwg")
        konsol(gec / "k.dwg", f'(setvar "FILEDIA" 0)\n(command "_.DXFOUT" "{(gec / "k.dxf").as_posix()}" "_V" "2018" "16")\n_.QUIT\n_Y\n', gec)
        if not (gec / "k.dxf").exists():
            print(c["id"], "DXF'e çevrilemedi")
            continue
        doc, _ = recover.readfile(str(gec / "k.dxf"))
        for st in doc.styles:
            st.dxf.font, st.dxf.bigfont = "arial.ttf", ""
        parcalar = parcala(doc)
        for eskip in PARCA_DWG.glob(f"{c['id']}_*.dwg"):
            eskip.unlink()
        for eskip in PARCA_PNG.glob(f"{c['id']}_*.png"):
            eskip.unlink()
        if not parcalar:
            eski.pop(c["id"], None)
            print(f"{c['id']} {c['tur'][:18]:18s} tek parça")
            continue
        sat = ['(setvar "CMDECHO" 0)', '(setvar "FILEDIA" 0)', '(setvar "OSMODE" 0)']
        for p in parcalar:
            hedef = gec / f"p{p['no']}.dwg"
            # Tutamaklar ayrı metin dosyasında: büyük paftada tek betik satırına sığmıyor, AutoCAD satırı okuyamayıp bekliyordu (zaman aşımı).
            # Dosyayı read-line ile okumak LISP yüklemek değil; SECURELOAD ayarına takılmaz.
            liste = gec / f"p{p['no']}.txt"
            liste.write_text("\n".join(p["tutamak"]) + "\n", encoding="ascii")
            x, y = p["kutu"][0], p["kutu"][1]
            sat.append(f'(setq ss (ssadd) f (open "{liste.as_posix()}" "r")) (while (setq h (read-line f)) (if (setq e (handent h)) (ssadd e ss))) (close f)')
            sat.append(f'(if (> (sslength ss) 0) (command "_.-WBLOCK" "{hedef.as_posix()}" "" "{x},{y}" ss ""))')
        try:
            konsol(gec / "k.dwg", "\n".join(sat) + "\n_.QUIT\n_Y\n", gec, sure=400)
        except subprocess.TimeoutExpired:
            print(f"{c['id']} parçalar yazılırken zaman aşımı, atlandı")
            eski.pop(c["id"], None)
            continue
        kayit = []
        for p in parcalar:
            dwg = gec / f"p{p['no']}.dwg"
            if not dwg.is_file():
                print(f"   parça {p['no']} yazılamadı")
                continue
            shutil.copy2(dwg, PARCA_DWG / f"{c['id']}_{p['no']}.dwg")
            kucuk_resim(doc, p["_nes"], PARCA_PNG / f"{c['id']}_{p['no']}.png")
            kayit.append({a: p[a] for a in ("no", "ad", "kutu", "nesne")})
        if len(kayit) < 2:  # parça yazılamadıysa (özgün Tedarikçi J detaylarında WBLOCK çalışmadı) tüm çizim kopyası yeter
            eski.pop(c["id"], None)
            for eskip in list(PARCA_DWG.glob(f"{c['id']}_*.dwg")) + list(PARCA_PNG.glob(f"{c['id']}_*.png")):
                eskip.unlink()
            print(f"{c['id']} {c['tur'][:18]:18s} parçalar yazılamadı, parçasız kaldı")
            CIKTI.write_text(json.dumps(eski, ensure_ascii=False, indent=1), encoding="utf-8")
            continue
        eski[c["id"]] = {"kaynak": "format" if formatli else "ozgun", "parcalar": kayit}
        print(f"{c['id']} {c['tur'][:18]:18s} {len(kayit)} parça: " + " | ".join(f"{p['ad'][:28]} ({p['nesne']})" for p in kayit))
        CIKTI.write_text(json.dumps(eski, ensure_ascii=False, indent=1), encoding="utf-8")
    shutil.rmtree(gec, ignore_errors=True)
    CIKTI.write_text(json.dumps(eski, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
