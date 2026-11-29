"""Seçilen ürünün şablonu: yazılan en ve boyda üç görünüş, açık projeye yapıştırılacak DWG.

Üst görünüş: boy x en, ortada etiket (örnek proje biçimi: E_LABEL, 300 yükseklik, 90°, orta hizalı).
Yan görünüş: boy x kalınlık, dolgu taralı. Hadvesiz sadeleştirme.
Ön görünüş: gerçek DWG'si olan üründe gerçek kesit; yoksa "şematik" damgalı en x kalınlık dikdörtgeni.
PDF'ten çıkarılan çizim şablona girmez (mühendis: baz alınamaz). Asıl çizim dosyalarına ve açık çizime yazmaz.
Yalnız standart kütüphane: DWG'yi kurulu AutoCAD'in başsız konsolu üretir.
"""
import ctypes
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import motor

KOK = motor.KOK
CEVRILMIS = KOK / "uretilen" / "cevrilmis"
PROFIL_DOSYA = KOK / "uretilen" / "profiller.json"
FORMAT_TANIM = KOK / "uretilen" / "format_tanim.dwg"  # _calisma/format_kur.py: AS-BUILD formatının nesnesiz, kişi bilgisiz tanımları
OLCULU = motor.OLCULU
DOLGU = ("E_TASYUNU", "E_PIR-PUR", "E_PIR")
# Format (AS-BUILD): katman: (renk, kalınlık mm, çizgi)
# AS-BUILD formatından (kaynak/as_build_format.dxf okundu)
SABIT_KATMAN = {"E_LABEL": (2, 0.20, "Continuous"), "E_DIMAN": (30, 0.20, "Continuous"), "E_TASYUNU": (52, None, "BATTING"),
                "E_PIR-PUR": (60, 0.30, "Continuous"), "E_MEMBRAN": (50, 0.30, "Continuous")}
BOSLUK = 900        # görünüşler arası mm
ETIKET_Y = 300      # örnek projedeki etiket yüksekliği
ETIKET_MIN = 40
KARAKTER = 0.75     # Arial büyük harfte bir karakterin yüksekliğe oranı (üretilen çizimden ölçüldü, sığdırma için)
OLCU_PAY = 600      # ölçü çizgisinin nesneye uzaklığı; E_PANEL'de yazı 500
OLCU_ARA = 900      # alt alta iki ölçü arası
EN_BUYUK = 100000
_uretim = threading.Lock()


def _mm(deger, ad, varsayilan=None, en_cok=EN_BUYUK):
    """Boş → varsayılan. '1000', '1.000,5' kabul edilmez diye açık kural: nokta da virgül de ondalıktır."""
    if deger in (None, ""):
        return varsayilan
    try:
        v = float(str(deger).strip().replace(",", "."))
    except ValueError:
        raise ValueError(f"{ad} sayı olmalı: {deger}") from None
    if not math.isfinite(v) or v <= 0 or v > en_cok:
        raise ValueError(f"{ad} 0'dan büyük ve en çok {en_cok} mm olmalı")
    return round(v, 2)


def _ad(metin):
    a = re.sub(r"\s+", " ", str(metin or "")).strip()
    if len(a) > 60:
        raise ValueError("İsim en çok 60 karakter olabilir")
    if any(ord(c) < 32 for c in a):
        raise ValueError("İsimde kontrol karakteri olamaz")
    return a


def profiller():
    return json.loads(PROFIL_DOSYA.read_text(encoding="utf-8")) if PROFIL_DOSYA.exists() else {}


def _urun(depo, c):
    if not all(a in c for a in motor.AGAC):
        return None, None
    u = next(iter(motor.uygun_urunler(depo, c)), None)
    if not u:
        return None, None
    t = next((x for x in u["tipler"] if "tip" in c and motor.ayni(x["ad"], c["tip"])), None)
    if not t and len(u["tipler"]) == 1:
        t = u["tipler"][0]
    return u, t


def etiket_onerisi(u):
    """Mühendis: baş kısaltma dolguya göre değişir, sondaki numara örnek. Kişi isim alanından değiştirir."""
    e = (u.get("autocad") or {}).get("etiket")
    if e and "<dolgu>" in e:
        e = e.replace("<dolgu>", "PIR" if "PIR" in u["urun"] else "PANEL")
    if not e:
        e = "TRAPEZ" if u["kategori"] == "Trapezler" else "PANEL"
    return f"{e} - 1"


def _katmanlar(u):
    ks = (u.get("autocad") or {}).get("katmanlar") or []
    ana = next((k for k in ks if k["ad"] not in DOLGU), ks[0] if ks else None)
    dolgu = next((k for k in ks if k["ad"] in DOLGU), None)
    return ana, dolgu


def _profil_sec(depo, c, kal, en, ty=None, pir=None):
    """Yalnız birebir eşleşen, tek kesitli gerçek DWG; kalınlık ve en seçimle aynıysa. Kombi'de taş yünü / PIR dağılımı da aynı olmalı."""
    tablo = profiller()
    for b in motor.eslestir(depo, c)["birebir"]:
        p = tablo.get(b["id"])
        if not p or depo.cizim[b["id"]].get("pdften"):
            continue
        k = p["kutu"]
        if kal is not None and abs(p["kalinlik"] - kal) > 0.01:
            continue
        if abs(p["en"] - en) > 0.01:
            continue
        if ty is not None and (p.get("ty") is None or abs(p["ty"] - ty) > 0.01 or abs(p.get("pir", -1) - pir) > 0.01):
            continue
        return {"id": b["id"], "kutu": k, "tum": p["tum"], "baslik": depo.cizim[b["id"]]["baslik"], "yon": p.get("yon")}
    return None


def _dikdortgen(x0, y0, x1, y1, kat):
    return {"t": "poli", "kat": kat, "n": [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]}


def _etiket(ad, en, boy):
    """Panel ortasında, boya sığacak kadar. Boy enden kısaysa yatay yazılır."""
    if not ad:
        return None
    dikey = boy >= en
    yer = (boy if dikey else en) * 0.92
    h = max(ETIKET_MIN, min(ETIKET_Y, yer / (KARAKTER * len(ad)), (en if dikey else boy) * 0.6))
    return {"t": "yazi", "kat": "E_LABEL", "x": en / 2, "y": boy / 2, "h": round(h, 1), "aci": 90 if dikey else 0, "metin": ad, "gen": round(boy if dikey else en, 1)}


def plan(depo, c, ad="", en=None, boy=None, kal=None, cizim_id=None, egim=None, egim_birim="yuzde", kal_ty=None, kal_pir=None,
         egim_yon="sag", dolgu_olcek=None):
    """Ekrana ve üretime giden tek kaynak. mod: panel | dosya | yok."""
    u, t = _urun(depo, c)
    if u and u["kategori"] in OLCULU:
        return _panel_plan(depo, c, u, t, ad, en, boy, kal, egim, egim_birim, kal_ty, kal_pir, egim_yon, dolgu_olcek)
    return _dosya_plan(depo, c, cizim_id)


def _egim(deger, birim):
    """(açı radyan, yüzde). Projede eğim % yazılıyor (%5 = 2,862°); karışmasın diye birim açıkça seçilir."""
    if deger in (None, ""):
        return 0.0, 0.0
    try:
        v = float(str(deger).strip().replace(",", "."))
    except ValueError:
        raise ValueError(f"Eğim sayı olmalı: {deger}") from None
    if birim == "derece":
        if not math.isfinite(v) or not 0 <= v < 45:
            raise ValueError("Eğim 0 ile 45° arasında olmalı")
        a = math.radians(v)
    else:
        if not math.isfinite(v) or not 0 <= v <= 100:
            raise ValueError("Eğim %0 ile %100 arasında olmalı")
        a = math.atan(v / 100)
    return a, math.tan(a) * 100


def _bantlar(u, t, kal_v, ty, pir, kombi, trapez, ana):
    """Panelin katmanları alttan üste, kalınlık yönünde mm. Mühendis: Kombi'de hadve aşağı (trapez sac altta, membran üstte), diğerlerinde yukarı.
    Kalınlık hadvenin geniş düz yüzünden ölçülür; hadve ona eklenir (100 mm panel + 35 hadve = 135)."""
    h = float((t or {}).get("hadve_y") or 0)
    if trapez:
        return [{"tur": "hadve", "y0": 0, "y1": h or kal_v, "kat": ana}], h or kal_v, None
    if kombi:
        b = [{"tur": "hadve", "y0": 0, "y1": h, "kat": ana}, {"tur": "tasyunu", "y0": h, "y1": h + ty, "kat": "E_TASYUNU"},
             {"tur": "pir", "y0": h + ty, "y1": h + ty + pir, "kat": "E_PIR-PUR"}]
        return b, h + ty + pir, (h, h + ty + pir)
    dolgu = "E_PIR-PUR" if "PIR" in u["urun"] or "Poliüretan" in u["urun"] else "E_TASYUNU"
    b = [{"tur": "pir" if dolgu == "E_PIR-PUR" else "tasyunu", "y0": 0, "y1": kal_v, "kat": dolgu}]
    if h:
        b.append({"tur": "hadve", "y0": kal_v, "y1": kal_v + h, "kat": ana})
    return b, kal_v + h, (0, kal_v)


def _govde(kat, bantlar, T, uzun, cevir, ad, dk=1.0):
    """Bir görünüşün gövdesi: dış çerçeve, bant sınırları, dolgu gösterimi (AS-BUILD / proje: taş yünü BATTING orta çizgi, PIR HONEY tarama).
    (s, d): s panel boyunca 0..uzun, d kalınlık yönünde 0..T; cevir dünyaya çevirir."""
    n = [{"t": "poli", "kat": kat, "n": [cevir(0, 0), cevir(uzun, 0), cevir(uzun, T), cevir(0, T)], "ad": ad}]
    for b in bantlar[1:]:
        n.append({"t": "cizgi", "kat": kat, "a": cevir(0, b["y0"]), "b": cevir(uzun, b["y0"])})
    for b in bantlar:
        kal = b["y1"] - b["y0"]
        if b["tur"] == "tasyunu":
            n.append({"t": "cizgi", "kat": "E_TASYUNU", "a": cevir(0, (b["y0"] + b["y1"]) / 2), "b": cevir(uzun, (b["y0"] + b["y1"]) / 2), "olcek": round(kal / 21 * dk, 3)})
        elif b["tur"] == "pir":
            # AS-BUILD: HONEY, açı −60, nesnede %45 şeffaflık. Ölçek metrik (acadiso) desene göre; formattaki 367,5 inç tabanlı.
            n.append({"t": "tarama", "kat": "E_PIR-PUR", "desen": "HONEY", "olcek": round(max(kal, 5) / 12.5 * dk, 3), "aci": -60, "seffaflik": 45,
                      "n": [cevir(0, b["y0"]), cevir(uzun, b["y0"]), cevir(uzun, b["y1"]), cevir(0, b["y1"])]})
    return n


GORUNUS = {"ust": "Üst görünüş", "yan": "Yan görünüş", "on": "Ön görünüş"}
OLCU_YAZI = 500     # formattaki E_PANEL yazı yüksekliği
OLCU_REF = 10000    # bu boyda (mm) ve üstünde ölçü formattaki boyda


def olcu_olcegi(boyut):
    """İstek: küçük işte sayılar ve oklar büyük kalıyordu. Ölçü yazısı / ok / aralık panel boyutuyla orantılı, 0,1 ile 1 arası."""
    return round(min(1.0, max(0.1, boyut / OLCU_REF)), 4)


def _dondur(nesneler, merkez, derece):
    """Nesneleri merkez çevresinde saat yönünün tersine döndürür (gerçek kesit dosyası dahil: yerleştirme noktası ve açısı)."""
    a = math.radians(derece)
    c, s = math.cos(a), math.sin(a)

    def d(q):
        x, y = q[0] - merkez[0], q[1] - merkez[1]
        return [round(merkez[0] + x * c - y * s, 4), round(merkez[1] + x * s + y * c, 4)]
    for x in nesneler:
        if x["t"] in ("poli", "tarama") and x.get("n"):
            x["n"] = [d(q) for q in x["n"]]
        elif x["t"] == "cizgi":
            x["a"], x["b"] = d(x["a"]), d(x["b"])
        elif x["t"] == "kesit":
            x["x"], x["y"] = d([x["x"], x["y"]])
            x["aci"] = round(x.get("aci", 0) + derece, 4)
            t = x["tum"]
            # önizleme: görüntü dönmemiş boyuyla, yeni merkezinde, toplam açıyla çizilir
            x["resim"] = {"w": round(t[2] - t[0], 2), "h": round(t[3] - t[1], 2), "m": d([(t[0] + t[2]) / 2, (t[1] + t[3]) / 2])}
            kose = [d(q) for q in ([t[0], t[1]], [t[2], t[1]], [t[2], t[3]], [t[0], t[3]])]
            x["tum"] = [min(q[0] for q in kose), min(q[1] for q in kose), max(q[0] for q in kose), max(q[1] for q in kose)]
            x["egim"] = round(derece, 4)  # önizleme görüntüyü bu açıyla döndürür


def _gorunus(n, g):
    """Henüz görünüşü yazılmamış nesneleri bu görünüşe yazar (nesneler görünüş sırasıyla eklenir)."""
    for x in n:
        x.setdefault("g", g)


def tek_gorunus(p, g):
    """İstek: şablonun da parçası kopyalanabilsin. Yalnız o görünüşün nesneleri; yapıştırınca sol alt köşesi tıklanan noktaya gelir."""
    if g not in GORUNUS:
        raise ValueError("Görünüş üst, yan ya da ön olmalı")
    n = [x for x in p["nesneler"] if x.get("g") == g]
    if not n:
        raise ValueError(f"Bu şablonda {GORUNUS[g].lower()} yok (kalınlık bilinmiyor olabilir)")
    return {**p, "nesneler": n, "ad": f"{p['ad']} · {GORUNUS[g]}", "taban_sol_alt": True}


def en_bilgisi(u, t):
    """İstek: En alanının bilgi kutusu. Ürünün tiplerindeki faydalı genişlik (şablonun varsayılanı) ve ürün föyünün
    teknik tablosunda yazan değerler; föy farklı yazıyorsa (LMB: föy 296, mühendis kararıyla 300) ikisi de görünür."""
    foy = None
    for r in ((u.get("site") or {}).get("teknik") or []):
        if "genişlik" in r[0].lower() and r[1:]:
            foy = {"baslik": r[0].rstrip("*").strip(), "degerler": [x for x in r[1:] if x]}
            break
    return {"urun": u["urun"], "tipler": [{"ad": x["ad"], "faydali": x["faydali"], "secili": x is t} for x in u["tipler"]],
            "foy": foy, "foy_url": (u.get("site") or {}).get("url"), "varsayilan": (t or {}).get("faydali") or 1000}


def _panel_plan(depo, c, u, t, ad, en, boy, kal, egim, egim_birim, kal_ty, kal_pir, egim_yon="sag", dolgu_olcek=None):
    uyari = []
    trapez = u["kategori"] == "Trapezler"
    cati = "Çatı" in u["alt_kategori"]
    ana, dolgu = _katmanlar(u)
    if not ana:
        return {"mod": "yok", "neden": "Bu ürün için format kuralı yok."}
    kat = ana["ad"]
    kombi = kat == "E_KOMBİPANEL" or "Kombi" in u["urun"]
    faydali = (t or {}).get("faydali")
    en_v = _mm(en, "En", faydali or 1000)
    yatay = _mm(boy, "Boy", 1000)
    if en in (None, "") and not faydali:
        uyari.append("Ürünün faydalı eni bilinmiyor, en 1000 mm alındı.")
    if boy in (None, ""):
        uyari.append("Boy girilmedi, 1000 mm alındı.")
    a, yuzde = _egim(egim, egim_birim) if cati else (0.0, 0.0)
    # Mühendis (2. tur): eğim yönü sağa / sola seçilsin. sag: sağa doğru yükselen (saat yönünün tersi), sol: sola doğru yükselen.
    if egim_yon not in ("sag", "sol"):
        raise ValueError("Eğim yönü sağa ya da sola olmalı")
    a_y = a if egim_yon == "sag" else -a
    # Mühendis (2. tur): dolgu deseninin sıklığı müşteriye göre değişir; çarpan (1 = projedeki ölçek)
    dk = _mm(dolgu_olcek, "Dolgu deseni ölçeği", 1.0, 20)
    # Mühendis: sipariş boyu kesitteki (eğik) boy, yuvarlama ve ek pay yok. Planda yatay izdüşüm görünür.
    L = round(yatay / math.cos(a), 2)
    secili_kal = _mm(c["kalinlik"], "Kalınlık", en_cok=1000) if "kalinlik" in c and motor._SAYI.match(str(c["kalinlik"])) else None
    # Mühendis: dolgu ve malzeme kalınlıkları için standart yok; her üründe serbest girilir, seçim yalnız varsayılan.
    kal_v = _mm(kal, "Kalınlık", secili_kal, 1000)
    if trapez and not kal_v and (t or {}).get("hadve_y"):
        kal_v = float(t["hadve_y"])
    ty = pir = None
    if kombi:
        # Mühendis (2. tur): Kombi'de taş yünü / PIR dağılımı için varsayılan yok, değer girilsin. Girilmeden yan ve ön görünüş çizilmez.
        ty, pir = _mm(kal_ty, "Taş yünü kalınlığı", None, 1000), _mm(kal_pir, "PIR kalınlığı", None, 1000)
        if ty and pir:
            kal_v = round(ty + pir, 2)
        else:
            kal_v = None
            uyari.append("Kombi panelde taş yünü ve PIR kalınlığını yaz (standart dağılım yok); yan ve ön görünüş ondan sonra çıkar.")
    ad_v = _ad(ad) or etiket_onerisi(u)
    # Ölçü ölçeği: formattaki E_PANEL (yazı 500) 10 m'lik panele göre; küçük işte yazı, ok ve ölçü aralıkları orantılı küçülür (en az 0,1)
    k_o = olcu_olcegi(max(en_v, yatay, L))
    OP, OA = OLCU_PAY * k_o, OLCU_ARA * k_o
    n = [_dikdortgen(0, 0, en_v, yatay, kat)]
    et = _etiket(ad_v, en_v, yatay)
    n.append(et)
    if et["h"] < ETIKET_Y:
        uyari.append(f"Etiket panele sığması için {et['h']:.0f} yüksekliğe küçültüldü (örnekte 300).")
    # Üst görünüş: planda olduğu gibi yatay mesafe. Mühendis tercihi: başlık yok, en ölçüsü yok.
    n.append({"t": "olcu", "p1": [0, 0], "p2": [0, yatay], "yer": [-OP, yatay / 2], "yon": "dikey"})
    _gorunus(n, "ust")  # her nesne hangi görünüşte: görünüşler ayrı ayrı da kopyalanabilir
    profil, T = None, None
    if kal_v:
        bantlar, T, yalitim = _bantlar(u, t, kal_v, ty, pir, kombi, trapez, kat)
        x0 = en_v + BOSLUK
        su, sd = (math.sin(a_y), math.cos(a_y)), (math.cos(a_y), -math.sin(a_y))  # panel boyunca ve kalınlık yönünde birim vektör

        def yan(s, d):
            return [round(x0 + s * su[0] + d * sd[0], 4), round(s * su[1] + d * sd[1], 4)]
        n += _govde(kat, bantlar, T, L, yan, "yan", dk)
        # Yan görünüş ölçüleri, görünüşün dışında (formatta ölçü yazısı 500): eğimliyse boy panele paralel (eğik boy = sipariş boyu;
        # yatay mesafe üst görünüşte zaten var). Kalınlık ve toplam yükseklik panele dik, ayrı ayrı, alt uçta alt alta.
        if a:
            n.append({"t": "olcu_h", "p1": yan(0, T), "p2": yan(L, T), "yer": yan(L / 2, T + OP + OLCU_YAZI * k_o)})  # yazı panele binmesin
        n.append({"t": "olcu_h", "p1": yan(0, 0), "p2": yan(0, T), "yer": yan(-OP, T / 2)})
        if yalitim and abs((yalitim[1] - yalitim[0]) - T) > 0.01:
            n.append({"t": "olcu_h", "p1": yan(0, yalitim[0]), "p2": yan(0, yalitim[1]), "yer": yan(-OP - OA, (yalitim[0] + yalitim[1]) / 2)})
        if kombi:  # membran üstte (proje: panel üst yüzünün 1,5 mm üstünde E_MEMBRAN çizgisi)
            n.append({"t": "cizgi", "kat": "E_MEMBRAN", "a": yan(0, T + 1.5), "b": yan(L, T + 1.5)})
        _gorunus(n, "yan")
        profil = _profil_sec(depo, c, kal_v, en_v, ty, pir) if not trapez else None
        y0 = max(yatay, max(q[1] for q in (yan(L, 0), yan(L, T)))) + BOSLUK
        if profil:
            k, tm = profil["kutu"], profil["tum"]
            istenen = "asagi" if kombi else "yukari"
            # Tedarikçi A'nın kendi dosyalarında yukarı bakan profil (c46c), aşağı bakanın (cf207) 180° döndürülmüş hali:
            # yalnız Y'de aynalamak bindirme kenarını yanlış tarafa geçirir.
            don = bool(profil.get("yon")) and profil["yon"] != istenen
            if don:  # 180°: (x, y) → (px − x, py − y); kesit kutusu yine ortalanır, alt kenarı y0'a oturur
                px, py = en_v / 2 + (k[0] + k[2]) / 2, y0 + k[3]
                kutu_tum = [px - tm[2], py - tm[3], px - tm[0], py - tm[1]]
            else:
                px, py = en_v / 2 - (k[0] + k[2]) / 2, y0 - k[1]
                kutu_tum = [tm[0] + px, tm[1] + py, tm[2] + px, tm[3] + py]
            n.append({"t": "kesit", "id": profil["id"], "x": round(px, 3), "y": round(py, 3), "don": don, "aci": 180 if don else 0, "tum": [round(v, 1) for v in kutu_tum]})
        else:
            n += _govde(kat, bantlar, T, en_v, lambda s, d: [round(s, 4), round(y0 + d, 4)], "on", dk)
            uyari.append("Ön görünüş hadvesiz katman kesiti: bu seçim için gerçek kesit dosyası yok; hadveli profil sonraki aşamada.")
        if a:  # istek: eğim kesitin tamamına; ön görünüş alt orta noktası çevresinde aynı açıyla döner
            _gorunus(n, "on")
            _dondur([x for x in n if x["g"] == "on"], (en_v / 2, y0), math.degrees(a_y))
    elif not kombi:
        uyari.append("Kalınlık bilinmiyor: yalnız üst görünüş çıkar. Kalınlık yazarsan yan ve ön görünüş de gelir.")
    _gorunus(n, "on")
    return {"mod": "panel", "olcu_olcek": k_o, "olcu_yazi": round(OLCU_YAZI * k_o, 2), "ad": ad_v, "gorunusler": [g for g in GORUNUS if any(x.get("g") == g for x in n)], "ad_oneri": etiket_onerisi(u), "en": en_v, "boy": L, "yatay": yatay, "kalinlik": kal_v,
            "toplam": T, "egimli": cati, "egim_yuzde": round(yuzde, 4), "egim_derece": round(math.degrees(a), 4), "egim_yon": egim_yon, "dolgu_olcek": dk,
            "kombi": kombi, "kal_ty": ty, "kal_pir": pir, "kalinlik_oneri": secili_kal,
            "en_oneri": faydali or 1000, "en_bilgi": en_bilgisi(u, t), "katman": kat, "dolgu": dolgu["ad"] if dolgu else None, "profil": profil["id"] if profil else None,
            "profil_ad": profil["baslik"] if profil else None, "nesneler": n, "uyarilar": uyari, "katmanlar": _katman_ayari(ana, dolgu)}


# ---------- dusum ----------
# Mühendis: düşüm alanının ayrı tarama formatı var, diğer taramalardan gözle ayrılsın diye. AS-BUILD: çerçeve E_DUSUM (1, 0,30),
# tarama E_HATCH (2, 0,05, katmanda %30 şeffaflık, örnek ANSI31 ölçek 200). Şekiller şimdilik dörtgen ve yuvarlak.
DUSUM_DESEN = ("ANSI31", "ANSI32", "ANSI37", "NET", "DOTS", "SOLID")
DUSUM_KATMAN = {"E_DUSUM": [1, 0.30, "Continuous"], "E_HATCH": [2, 0.05, "Continuous"]}


def dusum_plan(sekil, en=None, yukseklik=None, cap=None, desen=None, olcek=None, seffaflik=None):
    if sekil not in ("dortgen", "yuvarlak"):
        raise ValueError("Şekil dörtgen ya da yuvarlak olmalı")
    desen = (desen or "ANSI31").upper()
    if desen not in DUSUM_DESEN:
        raise ValueError(f"Tarama deseni şunlardan biri olmalı: {', '.join(DUSUM_DESEN)}")
    olcek_v = _mm(olcek, "Tarama ölçeği", None, 10000)
    if seffaflik in (None, ""):
        sef = None  # katmandan (formatta %30)
    else:
        try:
            sef = int(float(str(seffaflik).replace(",", ".")))
        except ValueError:
            raise ValueError("Şeffaflık sayı olmalı") from None
        if not 0 <= sef <= 90:
            raise ValueError("Şeffaflık %0 ile %90 arasında olmalı")
    if sekil == "dortgen":
        e, y = _mm(en, "En", None), _mm(yukseklik, "Yükseklik", None)
        if not e or not y:
            raise ValueError("Dörtgen için en ve yükseklik yaz")
        kisa_kenar = min(e, y)
    else:
        d = _mm(cap, "Çap", None)
        if not d:
            raise ValueError("Yuvarlak için çap yaz")
        kisa_kenar = d
    # Ölçek boşsa otomatik: kısa kenar boyunca yaklaşık 12 çizgi (ANSI31 aralığı 3,175 × ölçek).
    # Formattaki 200 bir lejant örneği; küçük düşüm alanında çok seyrek kalıyor (600'lük dairede tek çizgi).
    otomatik = olcek_v is None
    if otomatik:
        olcek_v = round(max(1.0, kisa_kenar / 12 / 3.175), 1)
    tar = {"t": "tarama", "kat": "E_HATCH", "desen": desen, "olcek": olcek_v, "aci": 0, "seffaflik": sef}
    if sekil == "dortgen":
        kose = [[0, 0], [e, 0], [e, y], [0, y]]
        n = [{"t": "poli", "kat": "E_DUSUM", "n": kose}, {**tar, "n": kose}]
        alan, olcu = e * y / 1e6, f"{e:g} x {y:g} mm"
    else:
        r = d / 2  # gerçek daire; alan geometriden (π·d²/4), taramadan değil
        n = [{"t": "daire", "kat": "E_DUSUM", "m": [r, r], "r": r}, {**tar, "daire": {"m": [r, r], "r": r}}]
        alan, olcu = math.pi * d * d / 4 / 1e6, f"Ø {d:g} mm"
    return {"mod": "dusum", "ad": f"Düşüm {olcu}", "sekil": sekil, "alan": round(alan, 4), "olcu": olcu, "desen": desen, "olcek": olcek_v, "olcek_otomatik": otomatik,
            "seffaflik": sef, "nesneler": n, "uyarilar": [], "katmanlar": dict(DUSUM_KATMAN)}


def _katman_ayari(ana, dolgu):
    """{katman: [renk, kalınlık mm, çizgi]}: betik katmanı buna göre açar, önizleme rengi buradan alır."""
    r = {k: list(v) for k, v in SABIT_KATMAN.items()}
    for k in (ana, dolgu):
        if k:
            r[k["ad"]] = [k["renk"], k["kalinlik"], k.get("cizgi") or "Continuous"]
    return r


PARCA_DOSYA = KOK / "uretilen" / "parcalar.json"
PARCA_DWG = KOK / "uretilen" / "parca"


def parcalar(cizim_id=None):
    """_calisma/parca_kur.py: paftaların ayrı kopyalanabilen parçaları (kesit, detay). Antet ve çerçeve parça olmaz."""
    t = json.loads(PARCA_DOSYA.read_text(encoding="utf-8")) if PARCA_DOSYA.exists() else {}
    return t.get(cizim_id) if cizim_id else t


def parca_plan(depo, cizim_id, no):
    if cizim_id not in depo.cizim:
        raise ValueError("Bilinmeyen çizim")
    kayit = parcalar(cizim_id) or {}
    try:
        no = int(no)
    except (TypeError, ValueError):
        raise ValueError("Parça numarası sayı olmalı") from None
    p = next((x for x in kayit.get("parcalar", []) if x["no"] == no), None)
    yol = PARCA_DWG / f"{cizim_id}_{no}.dwg"
    if not p or not yol.is_file():
        raise ValueError("Bu çizimde böyle bir parça yok")
    return {"mod": "dosya", "id": cizim_id, "parca": no, "dosya_yolu": str(yol), "ad": f"{depo.cizim[cizim_id]['baslik']} · {p['ad']}",
            "uyarilar": [] if kayit.get("kaynak") == "format" else ["Parça çizimin özgün (formata çevrilmemiş) halinden alındı."]}


def cizim_plan(depo, cizim_id):
    """Katalogda açılan çizim: seçim yok, gösterilen dosya olduğu gibi. Kurallar aynı: PDF'ten çıkan kopyalanmaz."""
    if cizim_id not in depo.cizim:
        raise ValueError("Bilinmeyen çizim")
    return _dosya_plan(depo, {}, cizim_id)


def _dosya_plan(depo, c, cizim_id):
    """Ölçüsü sorulmayan ürün: gerçek DWG olduğu gibi. PDF'ten çıkarılan kopyalanmaz."""
    b = motor.eslestir(depo, c) if c else {"birebir": [], "uyarlama": [], "referans": []}
    adaylar = [x["id"] for x in b["birebir"] + b["uyarlama"]]
    if cizim_id and cizim_id in depo.cizim and (cizim_id in adaylar or not adaylar):
        secili = depo.cizim[cizim_id]
    else:
        secili = next((depo.cizim[i] for i in adaylar), None)
    if not secili:
        return {"mod": "yok", "neden": "Bu seçimin kopyalanacak gerçek çizimi yok."}
    if secili.get("pdften"):
        return {"mod": "yok", "neden": "Bu çizim katalog PDF'inden çıkarıldı. Teknik çizim sayılmadığı için projeye kopyalanmaz; görüntüleyip referans alabilirsin."}
    if not secili["ad"].lower().endswith(".dwg"):
        return {"mod": "yok", "neden": "Yalnız DWG kopyalanabilir, bu dosyayı AutoCAD'de aç."}
    return {"mod": "dosya", "id": secili["id"], "ad": secili["baslik"], "uyarilar": [] if (secili.get("cevrim") or {}).get("durum") == "tamam" else ["Bu çizim formata çevrilmedi, özgün haliyle kopyalanır."]}


# ---------- DWG üretimi (başsız AutoCAD konsolu) ----------

def accore():
    ayar = json.loads((KOK / "ayar.json").read_text(encoding="utf-8")).get("accoreconsole")
    if ayar and Path(ayar).is_file():
        return Path(ayar)
    for k in sorted(Path(os.environ.get("ProgramFiles", r"C:\Program Files"), "Autodesk").glob("AutoCAD */accoreconsole.exe"), reverse=True):
        return k
    raise FileNotFoundError("AutoCAD bulunamadı. Şablon üretmek için bu bilgisayarda AutoCAD kurulu olmalı.")


def _kisa(p):
    b = ctypes.create_unicode_buffer(600)
    return Path(b.value) if ctypes.windll.kernel32.GetShortPathNameW(str(p), b, 600) else Path(p)


def calisma_klasoru():
    """AutoCAD betiği Türkçe harfli yolda takılır; panonun gösterdiği dosya da burada durur."""
    k = _kisa(tempfile.gettempdir()) / "autocad_katalog" / "sablon"
    k.mkdir(parents=True, exist_ok=True)
    simdi = time.time()
    for p in k.iterdir():  # kişi yapıştırana kadar dosya durmalı; bir günden eskiler silinir
        if p.is_dir() and simdi - p.stat().st_mtime > 86400:
            shutil.rmtree(p, ignore_errors=True)
    return k


def _lsp_metin(s):
    """AutoLISP dizgesi. Katman adı gibi düz metin; kaçış yalnız \\ ve \"."""
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _mtext(metin):
    """Kod sayfasına bağlı kalmasın: ASCII dışı harf \\U+XXXX. Etiket Arial: proje stili txt.shx olsa da İ/ı bozulmaz."""
    t = metin.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")
    t = "".join(c if 32 <= ord(c) < 127 else f"\\U+{ord(c):04X}" for c in t)
    return "{\\fArial|b0|i0|c162|p34;" + t + "}"


def _sayi(v):
    return f"{v:.4f}".rstrip("0").rstrip(".")


def _poli(kat, koseler):
    kose = " ".join(f"(quote (10 {_sayi(a)} {_sayi(b)}))" for a, b in koseler)
    return f'(entmake (list (quote (0 . "LWPOLYLINE")) (quote (100 . "AcDbEntity")) (cons 8 {_lsp_metin(kat)}) (quote (100 . "AcDbPolyline")) (cons 90 {len(koseler)}) (cons 70 1) {kose}))'


def betik(p, klasor):
    """Plan → AutoCAD komutları. Çizimi kişi kaydetmez; bu DWG yalnız panoya gider."""
    sat = ['(setvar "CMDECHO" 0)', '(setvar "FILEDIA" 0)', '(setvar "CMDDIA" 0)', '(setvar "ATTREQ" 0)', '(setvar "OSMODE" 0)',
           '(setvar "INSUNITS" 4)', '(setvar "MEASUREMENT" 1)', '(setvar "HPASSOC" 0)', '(setvar "DIMASSOC" 1)',
           # tarama geçerli katmana düşsün: HPLAYER doluysa -HATCH taramayı o katmana koyuyor (format sonrası yabancı katman görüldü)
           '(setvar "HPLAYER" ".")']
    # Yalnız kullanılan katmanlar açılır: yapıştırınca projeye boş katman taşınmasın (kalınlık yoksa dolgu katmanı gibi)
    kullanilan = {n["kat"] for n in p["nesneler"] if n.get("kat")} | ({"E_DIMAN"} if any(n["t"] == "olcu" for n in p["nesneler"]) else set())
    kat = {a: v for a, v in p["katmanlar"].items() if a in kullanilan}
    # Mühendis: gösterimde ana kaynak AS-BUILD formatı. Tanımlar (katman, çizgi tipi, E_PANEL, yazı stili) formattan gelir;
    # formatta olmayan katman (E_KOMBİPANEL gibi) ürün kuralından açılır, formattaki katmanın ayarına dokunulmaz.
    if FORMAT_TANIM.is_file():
        shutil.copy2(FORMAT_TANIM, klasor / "format.dwg")
        sat.append(f'(command "_.-INSERT" "*{(klasor / "format.dwg").as_posix()}" "0,0" "1" "0")')
    for c in sorted({v[2] for v in kat.values() if v[2] != "Continuous"}):
        sat.append(f'(if (not (tblsearch "LTYPE" "{c}")) (command "_.-LINETYPE" "_L" "{c}" "acadiso.lin" ""))')
    for ad, (renk, kalin, cizgi) in kat.items():
        lw = f' "_LW" "{kalin:.2f}" ""' if kalin is not None else ""
        sat.append(f'(if (not (tblsearch "LAYER" {_lsp_metin(ad)})) (command "_.-LAYER" "_M" {_lsp_metin(ad)} "_C" "{renk}" ""{lw} "_LT" "{cizgi}" "" "_S" "0" ""))')
    sat.append('(setvar "CLAYER" "0")')
    if FORMAT_TANIM.is_file():
        sat.append('(command "_.-DIMSTYLE" "_R" "E_PANEL")')
    else:  # tanım dosyası yoksa formattaki E_PANEL değerleri elle (yazı 500, ok 75, eğik çizgi)
        sat += ['(setvar "DIMTXT" 500)', '(setvar "DIMASZ" 75)', '(setvar "DIMEXO" 50)', '(setvar "DIMEXE" 50)', '(setvar "DIMGAP" 75)',
                '(setvar "DIMDEC" 0)', '(setvar "DIMTAD" 1)', '(setvar "DIMTIH" 0)', '(setvar "DIMTOH" 0)', '(setvar "DIMSCALE" 1)',
                '(setvar "DIMBLK" "_Oblique")', '(command "_.-DIMSTYLE" "_S" "E_PANEL")']
    if p.get("olcu_olcek"):  # E_PANEL'in üstüne ölçek (ölçü nesnesinde saklanır, yapıştırınca korunur)
        sat.append(f'(setvar "DIMSCALE" {_sayi(p["olcu_olcek"])})')
    for n in p["nesneler"]:
        if n["t"] == "poli":
            sat.append(_poli(n["kat"], n["n"]))
        elif n["t"] == "yazi":
            aci = math.radians(n["aci"])
            gen = n["gen"] or 0
            sat.append(f'(entmake (list (quote (0 . "MTEXT")) (quote (100 . "AcDbEntity")) (cons 8 {_lsp_metin(n["kat"])}) (quote (100 . "AcDbMText")) (quote (10 {_sayi(n["x"])} {_sayi(n["y"])} 0)) (cons 40 {_sayi(n["h"])}) (cons 41 {_sayi(gen)}) (cons 71 5) (cons 1 {_lsp_metin(_mtext(n["metin"]))}) (quote (11 {math.cos(aci):.6f} {math.sin(aci):.6f} 0))))')
        elif n["t"] == "cizgi":
            (x1, y1), (x2, y2) = n["a"], n["b"]
            olcek = f' (cons 48 {_sayi(n["olcek"])})' if n.get("olcek") else ""
            sat.append(f'(entmake (list (quote (0 . "LINE")) (cons 8 {_lsp_metin(n["kat"])}){olcek} (quote (10 {_sayi(x1)} {_sayi(y1)} 0)) (quote (11 {_sayi(x2)} {_sayi(y2)} 0))))')
        elif n["t"] == "daire":
            sat.append(f'(entmake (list (quote (0 . "CIRCLE")) (cons 8 {_lsp_metin(n["kat"])}) (quote (10 {_sayi(n["m"][0])} {_sayi(n["m"][1])} 0)) (cons 40 {_sayi(n["r"])})))')
        elif n["t"] == "tarama":
            sat.append(f'(setvar "CLAYER" {_lsp_metin(n["kat"])})')
            if n.get("daire"):  # yuvarlak sınır: çokgen değil gerçek daire
                d = n["daire"]
                sat.append(f'(entmake (list (quote (0 . "CIRCLE")) (cons 8 {_lsp_metin(n["kat"])}) (quote (10 {_sayi(d["m"][0])} {_sayi(d["m"][1])} 0)) (cons 40 {_sayi(d["r"])})))')
            else:
                sat.append(_poli(n["kat"], n["n"]))
            if n["desen"] == "SOLID":  # SOLID ölçek ve açı sormaz
                sat.append('(setq k (entlast)) (command "_.-HATCH" "_P" "SOLID" "_S" k "" "") (entdel k)')
            else:
                sat.append(f'(setq k (entlast)) (command "_.-HATCH" "_P" "{n["desen"]}" "{_sayi(n["olcek"])}" "{_sayi(n.get("aci", 0))}" "_S" k "" "") (entdel k)')
            if n.get("seffaflik") is not None:  # nesne şeffaflığı; katmandaki şeffaflıktan bağımsız
                sat.append(f'(command "_.CHPROP" (entlast) "" "_TR" "{int(n["seffaflik"])}" "")')
            sat.append('(setvar "CLAYER" "0")')
        elif n["t"] in ("olcu", "olcu_h"):
            p1, p2, yer = (f'"{_sayi(q[0])},{_sayi(q[1])}"' for q in (n["p1"], n["p2"], n["yer"]))
            sat.append('(setvar "CLAYER" "E_DIMAN")')
            if n["t"] == "olcu_h":  # hizalı: eğik boy ve panele dik kalınlık
                sat.append(f'(command "_.DIMALIGNED" {p1} {p2} {yer})')
            else:
                yon = {"dikey": ' "_V"', "yatay": ' "_H"'}.get(n.get("yon"), "")
                sat.append(f'(command "_.DIMLINEAR" {p1} {p2}{yon} {yer})')
            sat.append('(setvar "CLAYER" "0")')
        elif n["t"] == "kesit":
            ad = f'k{n["id"]}.dwg'
            shutil.copy2(CEVRILMIS / f'{n["id"]}.dwg', klasor / ad)
            nokta = f'"{_sayi(n["x"])},{_sayi(n["y"])}"'
            sat.append(f'(command "_.-INSERT" "*{(klasor / ad).as_posix()}" {nokta} "1" "{_sayi(n.get("aci", 180 if n.get("don") else 0))}")')
    sat.append('(setvar "CLAYER" "0")')
    # Kesit dosyası formatın bütün katmanlarını getirir; kullanılmayan her şey geçici DWG'den temizlenir ki yapıştırınca projeye boş katman eklenmesin.
    # İç içe tanımlar için üç kez. Yalnız bu geçici dosyada çalışır; projeye dokunmaz.
    sat += ['(command "_.-PURGE" "_A" "*" "_N")'] * 3
    return "\n".join(sat)


def _konsol(girdi, metin, klasor, sure=180):
    (klasor / "is.scr").write_text(metin, encoding="cp1254")  # katman adında Türkçe harf var
    r = subprocess.run([str(accore()), "/i", str(girdi), "/s", str(klasor / "is.scr"), "/l", "en-US"], capture_output=True, timeout=sure, cwd=str(klasor), stdin=subprocess.DEVNULL)
    return r.stdout.decode("utf-16", "ignore")


def _tohum(klasor):
    """Boş DXF: AutoCAD açınca varsayılan tablolarıyla tamamlar. Paket dosyası taşımaya gerek kalmaz, içinde kişi bilgisi olmaz."""
    p = klasor / "tohum.dxf"
    p.write_text("0\nSECTION\n2\nENTITIES\n0\nENDSEC\n0\nEOF\n", encoding="ascii")
    return p


def uret(p):
    """Panel planından DWG. Döndürür: (dwg yolu, taban noktası)."""
    if p.get("mod") not in ("panel", "dusum"):
        raise ValueError("Bu seçim için şablon yok")
    with _uretim:
        klasor = calisma_klasoru() / f"s{int(time.time() * 1000)}"
        klasor.mkdir()
        dwg = klasor / "sablon.dwg"
        # Tek görünüşte taban noktası çizimin sol alt köşesi (yapıştırmada AutoCAD INSBASE'i kullanıyor, sınandı)
        taban = '\n(command "_.ZOOM" "_E")\n(setvar "INSBASE" (getvar "EXTMIN"))' if p.get("taban_sol_alt") else ""
        cikti = _konsol(_tohum(klasor), f'{betik(p, klasor)}{taban}\n(command "_.SAVEAS" "2018" "{dwg.as_posix()}")\n_.QUIT\n_Y\n', klasor)
        if not dwg.is_file():
            raise OSError("AutoCAD şablon dosyasını üretemedi. " + re.sub(r"\s+", " ", cikti)[-300:])
    return dwg, (0.0, 0.0, 0.0)


def dosya_hazirla(kaynak, derece=0.0):
    """Olduğu gibi kopyalanacak çizim: asıl dosyaya dokunmadan geçici kopya.
    Yapıştırmada AutoCAD temel noktayı panodaki kayıttan değil dosyanın INSBASE'inden alıyor (sınandı):
    uzak koordinattaki çizim tıklanan noktaya gelsin diye kopyada INSBASE sol alt köşeye yazılır."""
    with _uretim:
        klasor = calisma_klasoru() / f"d{int(time.time() * 1000)}"
        klasor.mkdir()
        dwg = klasor / "cizim.dwg"
        shutil.copy2(kaynak, dwg)
        dwg.chmod(0o666)
        tx = klasor / "alan.txt"
        # İstek: üstte eğim yazılıysa alttaki çizim / parça da o eğimle gelsin (saat yönünün tersine, sol alt köşe çevresinde)
        don = f'(command "_.ZOOM" "_E") (setq m (getvar "EXTMIN")) (command "_.ROTATE" (ssget "_X") "" m "{_sayi(derece)}")\n' if derece else ""
        _konsol(dwg, f'(setvar "CMDECHO" 0)\n(setvar "FILEDIA" 0)\n{don}(command "_.ZOOM" "_E")\n(setq f (open "{tx.as_posix()}" "w")) (prin1 (getvar "EXTMIN") f) (close f)\n(setvar "INSBASE" (getvar "EXTMIN"))\n(command "_.QSAVE")\n_.QUIT\n_Y\n', klasor)
        taban = (0.0, 0.0, 0.0)
        if tx.is_file():
            m = re.findall(r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?", tx.read_text(encoding="ascii", errors="ignore"))
            if len(m) >= 2:
                taban = (float(m[0]), float(m[1]), 0.0)
    return dwg, taban

