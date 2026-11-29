"""Şablon sınaması: python -X utf8 _calisma/sablon_testi.py [--pano]
Üretilen DWG gerçek AutoCAD konsolundan DXF'e döner, ezdxf ile geri ölçülür; beklenen değer plandan değil, verilen sayılardan gelir.
--pano: panoyu kullanır, ayrı ve görünmez bir AutoCAD başlatıp yapıştırır (açık AutoCAD'e dokunmaz; önceden açık olana bağlanırsa durur). Pano içeriği silinir.
"""
import json
import math
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))
sys.dont_write_bytecode = True
import motor  # noqa: E402
import sablon  # noqa: E402

from ezdxf import recover  # noqa: E402

hata = []
TY_CEPHE = {"kategori": "Sandviç Paneller", "alt_kategori": "Cephe Panelleri", "marka": "Tedarikçi A", "urun": "Mineral Yün Yalıtımlı Cephe Paneli", "tip": "PNL-D1000 TY", "kalinlik": "100", "desen": None}
PIR_CATI = {"kategori": "Sandviç Paneller", "alt_kategori": "Çatı Panelleri", "marka": "Tedarikçi A", "urun": "Poliüretan/PIR Yalıtımlı Çatı Paneli", "tip": "PNL-C1005", "kalinlik": "80"}


def yap(ad, kosul, ayrinti=""):
    print(("  tamam " if kosul else "  HATA  ") + ad + (f" | {ayrinti}" if ayrinti and not kosul else ""))
    if not kosul:
        hata.append(ad)


veri = Path(tempfile.mkdtemp(prefix="sablon_test"))
depo = motor.Depo(veri)
desenler = motor.uygun_urunler(depo, {a: TY_CEPHE[a] for a in motor.AGAC})[0]["desenler"]
print("TY cephe desenleri:", desenler)
TY_CEPHE = {k: v for k, v in TY_CEPHE.items() if v is not None}
if desenler:
    TY_CEPHE["desen"] = next(d for d in desenler if any(depo.cizim[b["id"]]["id"] == "c2d507d3f3b" for b in motor.eslestir(depo, {**TY_CEPHE, "desen": d})["birebir"]))


def kutular(p, kat):
    return [n for n in p["nesneler"] if n["t"] == "poli" and n["kat"] == kat]


print("Plan:")
p = sablon.plan(depo, TY_CEPHE, "TY-CP - 7", "", "2500")
yap("panel modu", p["mod"] == "panel")
yap("boy 2500, en ürünün faydalısı 1000", p["boy"] == 2500 and p["en"] == 1000, f"{p['boy']} {p['en']}")
yap("gerçek kesit seçildi", p["profil"] == "c2d507d3f3b", str(p["profil"]))
yap("etiket yazılan isim", any(n.get("metin") == "TY-CP - 7" for n in p["nesneler"]))
p2 = sablon.plan(depo, TY_CEPHE, "A", "", "4000")
yap("boy değişince üst dikdörtgen uzar", kutular(p2, "E_CEPHE PANELİ")[0]["n"][2] == [1000, 4000], str(kutular(p2, "E_CEPHE PANELİ")[0]["n"]))
yap("boy değişince yan dikdörtgen de uzar", kutular(p2, "E_CEPHE PANELİ")[1]["n"][2] == [2000, 4000], str(kutular(p2, "E_CEPHE PANELİ")[1]["n"]))
p3 = sablon.plan(depo, {**TY_CEPHE, "kalinlik": "80"}, "A", "", "1000")
yap("kalınlığın gerçek kesiti yoksa katman kesiti", p3["profil"] is None and len(kutular(p3, "E_CEPHE PANELİ")) == 3 and any("kesit dosyası yok" in u for u in p3["uyarilar"]))
p4 = sablon.plan(depo, TY_CEPHE, "A", "685", "1000")
yap("en değişince gerçek kesit kullanılmaz", p4["profil"] is None and p4["en"] == 685)
p5 = sablon.plan(depo, PIR_CATI, "", "", "")
yap("PIR: PDF kesiti değil şematik", p5["profil"] is None and p5["dolgu"] == "E_PIR-PUR" and p5["ad"] == "PIR-ÇP - 1", str((p5["profil"], p5["dolgu"], p5["ad"])))
yap("boş boy: 1000 ve uyarı", p5["boy"] == 1000 and any("Boy girilmedi" in u for u in p5["uyarilar"]))
for deger in ("abc", "-5", "0", "1e9", "nan"):
    try:
        sablon.plan(depo, TY_CEPHE, "A", "", deger)
        yap(f"geçersiz boy reddedilir: {deger}", False)
    except ValueError:
        yap(f"geçersiz boy reddedilir: {deger}", True)
try:
    sablon.plan(depo, TY_CEPHE, "x" * 61, "", "1000")
    yap("uzun isim reddedilir", False)
except ValueError:
    yap("uzun isim reddedilir", True)
kisa = sablon.plan(depo, TY_CEPHE, "CEPHE PANELİ UZUN ETİKET - 12", "", "1000")
et = next(n for n in kisa["nesneler"] if n.get("kat") == "E_LABEL")
yap("kısa panelde etiket sığar", et["h"] * sablon.KARAKTER * len(et["metin"]) <= 1000 and et["h"] < 300, str(et["h"]))
pdfler = [c for c in depo.cizimler if c.get("pdften") and c["kayitlar"][0]["kategori"] not in sablon.OLCULU]
c = pdfler[0]["kayitlar"][0]
y = sablon.plan(depo, {a: c[a] for a in motor.AGAC}, cizim_id=pdfler[0]["id"])
yap("PDF'ten çıkan çizim kopyalanmaz", y["mod"] == "yok", str(y))
gercek = next(c for c in depo.cizimler if not c.get("pdften") and c["kayitlar"][0]["kategori"] not in sablon.OLCULU and c["ad"].lower().endswith(".dwg"))
r = gercek["kayitlar"][0]
y = sablon.plan(depo, {a: r[a] for a in motor.AGAC}, cizim_id=gercek["id"])
yap("ölçüsüz gerçek çizim olduğu gibi", y["mod"] == "dosya" and y["id"] == gercek["id"], str(y))

# Mühendis tercihi: başlık yok; ölçü yalnız boy (üst görünüş) ve kalınlık (yan görünüş)
yazilar = [n["metin"] for n in p3["nesneler"] if n["t"] == "yazi"]
yap("şablonda başlık yazısı yok, yalnız etiket", yazilar == ["A"], str(yazilar))
olcu = sorted(round(math.hypot(n["p2"][0] - n["p1"][0], n["p2"][1] - n["p1"][1]), 2) for n in p3["nesneler"] if n["t"] in ("olcu", "olcu_h"))
yap("şematikte ölçüler yalnız kalınlık ve boy", olcu == [80, 1000], str(olcu))
ust = [n for n in p3["nesneler"] if n["t"] == "olcu" and n["p1"][1] == n["p2"][1] and n["p1"][0] == 0]
yap("üst görünüşün en ölçüsü yok", not ust, str(ust))
kat_ = {n["kat"] for n in p5["nesneler"] if n.get("kat")}
yap("şablon dolgu katmanını kullanır, E_YAZI kullanmaz", "E_PIR-PUR" in kat_ and "E_YAZI" not in kat_, str(kat_))
kalsiz = sablon.plan(depo, {**TY_CEPHE, "kalinlik": "abc"}, "A", "", "1000")
lsp = sablon.betik(kalsiz, veri)
yap("kalınlıksız şablon dolgu katmanı açmaz", kalsiz["kalinlik"] is None and "E_TASYUNU" not in lsp and "E_CEPHE PANELİ" in lsp, str(kalsiz["kalinlik"]))
y = sablon.cizim_plan(depo, gercek["id"])
yap("katalogdan: gösterilen gerçek çizim olduğu gibi", y["mod"] == "dosya" and y["id"] == gercek["id"], str(y))
y = sablon.cizim_plan(depo, pdfler[0]["id"])
yap("katalogdan: PDF'ten çıkan kopyalanmaz", y["mod"] == "yok", str(y))
panel_dwg = next(c for c in depo.cizimler if c["id"] == "c59202368cd")
y = sablon.cizim_plan(depo, panel_dwg["id"])
yap("katalogdan: panel çizimi de kendisi kopyalanır", y["mod"] == "dosya" and y["id"] == "c59202368cd", str(y))
try:
    sablon.cizim_plan(depo, "cXXXXXXXXXX")
    yap("katalogdan: bilinmeyen çizim reddedilir", False)
except ValueError:
    yap("katalogdan: bilinmeyen çizim reddedilir", True)

print("Eğim (mühendis: çatı %5, sipariş boyu kesitteki eğik boy, yuvarlama yok):")
# Proje sayıları: planda yatay izdüşüm 10976,29 / 9987,52; kesitte eğik 10990 / 10000; çizgiler 2,862° (atan 0,05)
e1 = sablon.plan(depo, PIR_CATI, "A", "", "10976.29", egim="5")
yap("10976,29 + %5 → sipariş boyu 10990", abs(e1["boy"] - 10990) < 0.05 and e1["yatay"] == 10976.29, str(e1["boy"]))
e2 = sablon.plan(depo, PIR_CATI, "A", "", "9987.52", egim="2,8624", egim_birim="derece")
yap("9987,52 + 2,8624° → 10000", abs(e2["boy"] - 10000) < 0.05, str(e2["boy"]))
yap("derece ve yüzde aynı eğimi verir", abs(e2["egim_yuzde"] - 5) < 0.001, str(e2["egim_yuzde"]))
yap("eğimsiz çatıda boy = yatay", sablon.plan(depo, PIR_CATI, "A", "", "5000")["boy"] == 5000)
ce = sablon.plan(depo, TY_CEPHE, "A", "", "3000", egim="5")
yap("cephede eğim yok sayılır", not ce["egimli"] and ce["boy"] == 3000, str((ce["egimli"], ce["boy"])))
for deger, birim in (("-1", "yuzde"), ("101", "yuzde"), ("50", "derece"), ("x", "yuzde")):
    try:
        sablon.plan(depo, PIR_CATI, "A", "", "1000", egim=deger, egim_birim=birim)
        yap(f"geçersiz eğim reddedilir: {deger}{birim}", False)
    except ValueError:
        yap(f"geçersiz eğim reddedilir: {deger}{birim}", True)
ust = kutular(e1, "E_ÇATI PANELİ")[0]["n"]
yap("eğimli: üst görünüş yatay mesafeyle (plandaki gibi)", ust[2] == [1000, 10976.29], str(ust))
yan_k = kutular(e1, "E_ÇATI PANELİ")[1]["n"]
aci = math.degrees(math.atan2(yan_k[1][1] - yan_k[0][1], yan_k[1][0] - yan_k[0][0]))
yap("eğimli: yan görünüş gerçek boyla, 2,862° eğik", abs(math.dist(yan_k[0], yan_k[1]) - 10990) < 0.05 and abs(aci - (90 - 2.8624)) < 0.01, f"{math.dist(yan_k[0], yan_k[1])} {aci}")
yap("eğimli: yan görünüşte boy ölçüsü panele paralel 10990", any(n["t"] == "olcu_h" and abs(math.dist(n["p1"], n["p2"]) - 10990) < 0.05 for n in e1["nesneler"]))

print("Katmanlar, kalınlık, yön (mühendis: Kombi'de hadve aşağı, diğerlerinde yukarı; kalınlıklar serbest):")
KOMBI = {"kategori": "Sandviç Paneller", "alt_kategori": "Çatı Panelleri", "marka": "Tedarikçi A", "urun": "Kombi Panel", "tip": "PNL-C1005", "kalinlik": "100"}
TY_CATI = {"kategori": "Sandviç Paneller", "alt_kategori": "Çatı Panelleri", "marka": "Tedarikçi A", "urun": "Mineral Yün Yalıtımlı Çatı Paneli", "tip": "PNL-C1005", "kalinlik": "100"}
k1 = sablon.plan(depo, KOMBI, "A", "", "1000", kal_ty="125", kal_pir="25")
yap("Kombi 125 + 25: kalınlık 150, toplam 185 (projeyle aynı)", k1["kalinlik"] == 150 and k1["toplam"] == 185, str((k1["kalinlik"], k1["toplam"])))
cz = [n for n in k1["nesneler"] if n["t"] == "cizgi" and n["kat"] == "E_KOMBİPANEL"]
yap("Kombi bant sınırları alttan 35 ve 160'ta (hadve altta)", sorted(round(c["a"][0] - (1000 + sablon.BOSLUK), 1) for c in cz if c["a"][1] == 0) == [35.0, 160.0], str([c["a"] for c in cz]))
yap("Kombi gerçek kesit dosyası 125+25'te kullanılmaz", k1["profil"] is None)
k0 = sablon.plan(depo, KOMBI, "A", "", "1000")
yap("Kombi'de değer girilmezse yalnız üst görünüş ve uyarı (mühendis: değer girilsin)", k0["gorunusler"] == ["ust"] and k0["kalinlik"] is None and any("taş yünü ve PIR" in u for u in k0["uyarilar"]), str((k0["gorunusler"], k0["kalinlik"])))
k2 = sablon.plan(depo, KOMBI, "A", "", "1000", kal_ty="75", kal_pir="25")
try:
    sablon.plan(depo, KOMBI, "A", "", "1000", kal_ty="0", kal_pir="25")
    yap("Kombi'de taş yünü 0'ın altına düşemez", False)
except ValueError:
    yap("Kombi'de taş yünü 0'ın altına düşemez", True)
yap("kalınlık serbest: TY çatı 120", sablon.plan(depo, TY_CATI, "A", "", "1000", kal="120")["kalinlik"] == 120)
kes = lambda p: next((n for n in p["nesneler"] if n["t"] == "kesit"), None)
t100 = kes(sablon.plan(depo, TY_CATI, "A", "", "1000"))
yap("TY çatı 100: dosyada hadve aşağı, 180° çevrilir", t100 and t100["id"] == "c59202368cd" and t100["don"], str(t100))
t80 = kes(sablon.plan(depo, {**TY_CATI, "kalinlik": "80"}, "A", "", "1000"))
yap("TY çatı 80: dosyada hadve zaten yukarı, çevrilmez", t80 and t80["id"] == "c8629335b73" and not t80["don"], str(t80))
kb = kes(k2)
yap("Kombi 80 + 20 gerçek kesit dağılımı tutmazsa 75 + 25'lik dosya kullanılmaz", kes(sablon.plan(depo, KOMBI, "A", "", "1000", kal_ty="80", kal_pir="20")) is None)
yap("Kombi 100: dosyada hadve aşağı, çevrilmez", kb and kb["id"] == "ceabd512359" and not kb["don"], str(kb))

print("Düşüm (mühendis: dörtgen ve yuvarlak; çerçeve E_DUSUM, tarama ayrı E_HATCH):")
m1 = sablon.dusum_plan("dortgen", "1000", "2200")
yap("dörtgen 1000 x 2200: alan 2,2 m²", m1["alan"] == 2.2 and m1["nesneler"][0]["kat"] == "E_DUSUM" and m1["nesneler"][1]["kat"] == "E_HATCH", str(m1["alan"]))
m2 = sablon.dusum_plan("yuvarlak", cap="600")
yap("yuvarlak Ø600: alan π·0,6²/4", abs(m2["alan"] - math.pi * 0.36 / 4) < 1e-4 and m2["nesneler"][0]["t"] == "daire", str(m2["alan"]))
for kw in ({"sekil": "ucgen", "en": "1"}, {"sekil": "dortgen", "en": "1000"}, {"sekil": "yuvarlak", "cap": "600", "desen": "KOTU"}, {"sekil": "yuvarlak", "cap": "600", "seffaflik": "95"}):
    try:
        sablon.dusum_plan(**kw)
        yap(f"geçersiz dusum reddedilir: {kw}", False)
    except ValueError:
        yap(f"geçersiz dusum reddedilir: {kw}", True)

print("Şablonun tek görünüşü (istek: Projeye aktarımda da parça):")
tg = sablon.plan(depo, TY_CATI, "A", "", "2500")
yap("şablonda üç görünüş etiketli", tg["gorunusler"] == ["ust", "yan", "on"] and all(x.get("g") in ("ust", "yan", "on") for x in tg["nesneler"]), str(tg["gorunusler"]))
yan_p = sablon.tek_gorunus(tg, "yan")
yap("yalnız yan görünüş: etiket ve üst dikdörtgen yok", all(x["g"] == "yan" for x in yan_p["nesneler"]) and not [x for x in yan_p["nesneler"] if x.get("kat") == "E_LABEL"], str(len(yan_p["nesneler"])))
yap("kalınlıksız şablonda yalnız üst görünüş", sablon.plan(depo, {**TY_CATI, "kalinlik": "x"}, "A", "", "1000")["gorunusler"] == ["ust"])
try:
    sablon.tek_gorunus(tg, "arka")
    yap("bilinmeyen görünüş reddedilir", False)
except ValueError:
    yap("bilinmeyen görünüş reddedilir", True)

print("Ölçü ölçeği ve ön görünüşte eğim (revize):")
yap("ölçü ölçeği: 1000 mm → 0,1; 5000 → 0,5; 10976 → 1", (sablon.olcu_olcegi(1000), sablon.olcu_olcegi(5000), sablon.olcu_olcegi(10976)) == (0.1, 0.5, 1.0))
k1000 = sablon.plan(depo, TY_CATI, "A", "", "1000")
yap("1000'lik panelde ölçü yazısı 50 (formatta 500)", k1000["olcu_olcek"] == 0.1 and k1000["olcu_yazi"] == 50, str((k1000["olcu_olcek"], k1000["olcu_yazi"])))
e25 = sablon.plan(depo, PIR_CATI, "A", "", "1000", egim="25", egim_birim="derece")
on = [x for x in e25["nesneler"] if x["g"] == "on" and x["t"] == "poli"]
aci_on = math.degrees(math.atan2(on[0]["n"][1][1] - on[0]["n"][0][1], on[0]["n"][1][0] - on[0]["n"][0][0])) if on else None
yap("eğim 25°: ön görünüş de 25° döner", on and abs(aci_on - 25) < 0.01, str(aci_on))
yap("eğim 25°: tek ön görünüş kopyası dönmüş kalır", all(x in sablon.tek_gorunus(e25, "on")["nesneler"] for x in on))
t5 = next(x for x in sablon.plan(depo, TY_CATI, "A", "", "1000", egim="5")["nesneler"] if x["t"] == "kesit")
yap("eğim %5: gerçek kesit dosyası 180° + 2,862° ile yerleşir", abs(t5["aci"] - (180 + 2.8624)) < 0.001 and t5.get("resim"), str(t5.get("aci")))

print("Mühendis 2. tur: eğim yönü ve dolgu deseni ölçeği:")
sol = sablon.plan(depo, PIR_CATI, "A", "", "10976.29", egim="5", egim_yon="sol")
yk = kutular(sol, "E_ÇATI PANELİ")[1]["n"]
ac_sol = math.degrees(math.atan2(yk[1][1] - yk[0][1], yk[1][0] - yk[0][0]))
yap("sola yükselen: yan görünüş diğer tarafa eğik (90 + 2,862°), boy aynı", abs(ac_sol - (90 + 2.8624)) < 0.01 and abs(sol["boy"] - 10990) < 0.05, str(ac_sol))
on_s = [x for x in sol["nesneler"] if x["g"] == "on" and x["t"] == "poli"][0]["n"]
yap("sola yükselen: ön görünüş −2,862° döner", abs(math.degrees(math.atan2(on_s[1][1] - on_s[0][1], on_s[1][0] - on_s[0][0])) + 2.8624) < 0.01)
try:
    sablon.plan(depo, PIR_CATI, "A", "", "1000", egim="5", egim_yon="yukari")
    yap("bilinmeyen eğim yönü reddedilir", False)
except ValueError:
    yap("bilinmeyen eğim yönü reddedilir", True)
ty2 = sablon.plan(depo, TY_CATI, "A", "", "1000", dolgu_olcek="2")
bt = [x for x in ty2["nesneler"] if x["t"] == "cizgi" and x["kat"] == "E_TASYUNU"]
yap("dolgu deseni ölçeği 2: taş yünü çizgi ölçeği iki katı", bt and all(abs(x["olcek"] - round(100 / 21 * 2, 3)) < 0.001 for x in bt), str([x["olcek"] for x in bt]))
pr2 = sablon.plan(depo, PIR_CATI, "A", "", "1000", dolgu_olcek="0,5")
hn = [x for x in pr2["nesneler"] if x["t"] == "tarama" and x["desen"] == "HONEY"]
yap("dolgu deseni ölçeği 0,5: PIR HONEY ölçeği yarısı", hn and all(abs(x["olcek"] - round(80 / 12.5 * 0.5, 3)) < 0.001 for x in hn), str([x["olcek"] for x in hn]))

print("Pafta parçaları (istek: paftadan yalnız istenen kesit / detay):")
pk = sablon.parcalar("c39a7c4e561") or {}
adlar = [x["ad"] for x in pk.get("parcalar", [])]
yap("örnek paftada birden çok parça var", len(adlar) >= 4, str(adlar))
yap("adlı detaylar ayrı parça", "ÇATI BİRLEŞİM DETAYI" in adlar and "GİZLİ VİDALI BİRLEŞİM DETAYI" in adlar, str(adlar))
pp = sablon.parca_plan(depo, "c39a7c4e561", pk["parcalar"][0]["no"])
yap("parça planı dosya modunda, kendi DWG'siyle", pp["mod"] == "dosya" and Path(pp["dosya_yolu"]).is_file(), str(pp))
for no in ("999", "x"):
    try:
        sablon.parca_plan(depo, "c39a7c4e561", no)
        yap(f"olmayan parça reddedilir: {no}", False)
    except ValueError:
        yap(f"olmayan parça reddedilir: {no}", True)
yap("tek parçalı çizimde parça yok", sablon.parcalar("c2d507d3f3b") is None)

print("Referans proje:")
gercek_klasor = motor.REFERANS_PROJE
motor.REFERANS_PROJE = veri / "ref"
motor.REFERANS_PROJE.mkdir()
s = motor.sonuc(depo, TY_CEPHE)
yap("panelde referans proje yok görünür", s["referans_proje"] == {"ad": "Mineral Yün Yalıtımlı Cephe Paneli.dwg", "var": False}, str(s["referans_proje"]))
yap("adda / olan ürün dosya adına uyar", motor.referans_proje_adi("Poliüretan/PIR Yalıtımlı Çatı Paneli") == "Poliüretan-PIR Yalıtımlı Çatı Paneli.dwg")
kapsam = motor.kapsam(depo)
yap("eksik listede panel için Yok", any(x["urun"] == "Kombi Panel" and x["referans_proje"] is False for x in kapsam))
yap("eksik listede vida için sorulmaz", all(x["referans_proje"] is None for x in kapsam if x["kategori"] not in motor.OLCULU) and any(x["kategori"] not in motor.OLCULU for x in kapsam))
(motor.REFERANS_PROJE / "Kombi Panel.dwg").write_bytes(b"AC1032")
yap("klasöre konunca Var olur", any(x["urun"] == "Kombi Panel" and x["referans_proje"] is True for x in motor.kapsam(depo)))
motor.REFERANS_PROJE = gercek_klasor

print("Üretim (gerçek AutoCAD konsolu):")


def geri_oku(dwg):
    k = dwg.parent
    dxf = k / "geri.dxf"
    (k / "g.scr").write_text(f'(setvar "FILEDIA" 0)\n(command "_.DXFOUT" "{dxf.as_posix()}" "_V" "2018" "16")\n_.QUIT\n_Y\n', encoding="cp1254")
    subprocess.run([str(sablon.accore()), "/i", str(dwg), "/s", str(k / "g.scr"), "/l", "en-US"], capture_output=True, timeout=200, cwd=str(k), stdin=subprocess.DEVNULL)
    return recover.readfile(str(dxf))[0]


def dik(e):
    n = list(e.get_points("xy"))
    xs, ys = [q[0] for q in n], [q[1] for q in n]
    return (round(min(xs), 2), round(min(ys), 2), round(max(xs) - min(xs), 2), round(max(ys) - min(ys), 2))


def denetle(ad, c, isim, en, boy, kal, kat, dolgu, kesit, T=None):
    T = T or kal  # toplam yükseklik: kalınlık + hadve
    t0 = time.time()
    p = sablon.plan(depo, c, isim, str(en), str(boy))
    dwg, taban = sablon.uret(p)
    sure = time.time() - t0
    doc = geri_oku(dwg)
    ms = doc.modelspace()
    print(f" {ad}: {sure:.1f} sn, {len(ms)} nesne")
    yap(f"{ad}: mm birimi", doc.header.get("$INSUNITS") == 4, str(doc.header.get("$INSUNITS")))
    d = sorted(dik(e) for e in ms if e.dxftype() == "LWPOLYLINE" and e.dxf.layer == kat and e.closed and len(list(e.get_points("xy"))) == 4)
    yap(f"{ad}: üst görünüş {en}x{boy}", (0, 0, en, boy) in d, str(d))
    yap(f"{ad}: yan görünüş {T}x{boy}", (en + 900, 0, T, boy) in d, str(d))
    if not kesit:
        yap(f"{ad}: ön görünüş katman kesiti {en}x{T}", (0, boy + 900, en, T) in d, str(d))
    et = [e for e in ms if e.dxftype() == "MTEXT" and e.dxf.layer == "E_LABEL"]
    yap(f"{ad}: etiket metni", len(et) == 1 and isim in et[0].plain_text(), str([e.text for e in et]))
    if et:
        q = et[0].dxf.insert
        yap(f"{ad}: etiket panel ortasında, uzun kenar boyunca", abs(q.x - en / 2) < .01 and abs(q.y - boy / 2) < .01 and round(et[0].get_rotation()) == (90 if boy >= en else 0), f"{q} {et[0].get_rotation()}")
    # Şablonun kendi ölçüleri (gerçek kesitin içindeki ölçüler ön görünüşte, boy + 900'ün üstünde kalır)
    # get_measurement() hizalı ölçüde yatay izdüşümü veriyor (alt agent buldu, doğrulandı): DXF'teki gerçek değer okunur
    ol = sorted(round(e.dxf.get("actual_measurement", 0), 2) for e in ms if e.dxftype() == "DIMENSION" and e.dxf.layer == "E_DIMAN" and e.dxf.defpoint.y < boy + 899)
    yap(f"{ad}: ölçüler boy, toplam yükseklik ve kalınlık", ol == sorted({boy, kal, T}), str(ol))
    yap(f"{ad}: ölçü stili formattan (E_PANEL, yazı 500)", doc.dimstyles.get("E_PANEL") is not None and doc.dimstyles.get("E_PANEL").dxf.dimtxt == 500)
    yap(f"{ad}: formattan izinsiz ölçü stili gelmedi", {s.dxf.name for s in doc.dimstyles} <= {"Standard", "E_PANEL", "Annotative"}, f"{len(list(doc.dimstyles))} stil")
    # AS-BUILD / proje: taş yünü BATTING orta çizgi (ölçek ≈ bant / 21), PIR HONEY tarama (açı −60, %45 şeffaf)
    if dolgu == "E_TASYUNU":
        bt = [e for e in ms if e.dxftype() == "LINE" and e.dxf.layer == "E_TASYUNU" and e.dxf.start.y < boy + 899]
        yap(f"{ad}: yan görünüşte taş yünü BATTING çizgisi, ölçek kalınlık/21",
            len(bt) == 1 and abs(bt[0].dxf.get("ltscale", 1) - kal / 21) < 0.01 and doc.layers.get("E_TASYUNU").dxf.linetype == "BATTING",
            str([(e.dxf.layer, e.dxf.get("ltscale", 1)) for e in bt]))
        yap(f"{ad}: taş yününde tarama yok", not [e for e in ms if e.dxftype() == "HATCH" and e.dxf.layer == "E_TASYUNU"])
    else:
        ta = [e for e in ms if e.dxftype() == "HATCH" and e.dxf.layer == dolgu]
        yap(f"{ad}: yan görünüş {dolgu} HONEY, açı −60, %45 şeffaf", ta and all(e.dxf.pattern_name == "HONEY" and abs(e.dxf.pattern_angle % 360 - 300) < 0.1 and abs(e.transparency - 0.45) < 0.02 for e in ta),
            str([(e.dxf.layer, e.dxf.pattern_name, e.dxf.pattern_angle, round(e.transparency, 2)) for e in ms if e.dxftype() == "HATCH"]))
    yap(f"{ad}: tarama yabancı katmana düşmedi", all(e.dxf.layer.startswith("E_") for e in ms if e.dxftype() == "HATCH"), str({e.dxf.layer for e in ms if e.dxftype() == "HATCH"}))
    fazla = [e.plain_text() if e.dxftype() == "MTEXT" else e.dxf.text for e in ms if e.dxftype() in ("MTEXT", "TEXT") and e.dxf.layer != "E_LABEL" and e.dxf.insert.y < boy + 899]
    yap(f"{ad}: başlık ya da başka yazı yok", not fazla, str(fazla[:5]))
    kullanilan = {e.dxf.layer for e in ms} | {"0", "Defpoints"}
    bos = sorted(l.dxf.name for l in doc.layers if l.dxf.name not in kullanilan)
    yap(f"{ad}: projeye boş katman taşınmaz", not bos, str(bos[:8]))
    if not kesit:
        yap(f"{ad}: E_YAZI katmanı projeye taşınmaz", "E_YAZI" not in doc.layers)
        yap(f"{ad}: ön görünüşte ölçü yok", not [e for e in ms if e.dxftype() == "DIMENSION" and e.dxf.defpoint.y >= boy + 899])
    if kesit:
        t = sablon.profiller()[kesit]
        k = t["kutu"]
        dx, dy = en / 2 - (k[0] + k[2]) / 2, boy + 900 - k[1]
        par = [e for e in ms if e.dxftype() == "LWPOLYLINE" and dik(e)[1] >= boy + 400] + [e for e in ms if e.dxftype() == "LINE" and e.dxf.start.y >= boy + 400]
        yap(f"{ad}: gerçek kesit geldi", len(par) > 0, str(len(par)))
        yap(f"{ad}: kesit hizası", all(dik(e)[0] >= k[0] + dx - 1 for e in par if e.dxftype() == "LWPOLYLINE") and all(dik(e)[1] >= k[1] + dy - 1 for e in par if e.dxftype() == "LWPOLYLINE"))
    # _Open90 gibi adlar AutoCAD'in ölçü oku tanımı (kesitin kendi ölçülerinden gelir); içerik bloğu kalmamalı
    fazla = [b.name for b in doc.blocks if not b.name.startswith(("*", "_"))]
    yap(f"{ad}: içerik bloğu kalmadı", not fazla, str(fazla[:6]))
    return doc, dwg, p


_, dwg1, _ = denetle("TY cephe gerçek kesit", TY_CEPHE, "TY-CP - 1", 1000, 2500, 100, "E_CEPHE PANELİ", "E_TASYUNU", "c2d507d3f3b")
denetle("TY cephe, başka boy", TY_CEPHE, "TY-CP - 2", 1000, 950, 100, "E_CEPHE PANELİ", "E_TASYUNU", "c2d507d3f3b")
denetle("PIR çatı katman kesiti", PIR_CATI, "PIR ÇATI PANELİ - İĞŞ", 1000, 10843.6, 80, "E_ÇATI PANELİ", "E_PIR-PUR", None, T=115)

print(" Eğimli PIR ve dusum (gerçek AutoCAD):")
pe = sablon.plan(depo, PIR_CATI, "A", "", "10976.29", egim="5")
de = geri_oku(sablon.uret(pe)[0])
ol = sorted(round(e.dxf.get("actual_measurement", 0), 2) for e in de.modelspace() if e.dxftype() == "DIMENSION")
yap("eğimli: ölçüler 10976,29 (plan) / 10990 (eğik) / 115 / 80", ol == [80.0, 115.0, 10976.29, 10990.0], str(ol))
yap("dusum: ölçek boşsa kısa kenara göre otomatik (≈12 çizgi)", sablon.dusum_plan("yuvarlak", cap="600")["olcek"] == round(600 / 12 / 3.175, 1) and sablon.dusum_plan("dortgen", "1000", "2200", olcek="80")["olcek"] == 80)
for ad, mp in (("dörtgen", sablon.dusum_plan("dortgen", "1000", "2200", olcek="200")), ("yuvarlak", sablon.dusum_plan("yuvarlak", cap="600", olcek="200", seffaflik="50"))):
    dm = geri_oku(sablon.uret(mp)[0])
    ms_ = dm.modelspace()
    cer = [e for e in ms_ if e.dxf.layer == "E_DUSUM"]
    tar = [e for e in ms_ if e.dxftype() == "HATCH"]
    yap(f"dusum {ad}: çerçeve E_DUSUM'da", len(cer) == 1 and cer[0].dxftype() == ("LWPOLYLINE" if ad == "dörtgen" else "CIRCLE"), str([e.dxftype() for e in cer]))
    if ad == "yuvarlak":
        yap("dusum yuvarlak: gerçek daire, yarıçap 300", abs(cer[0].dxf.radius - 300) < 0.01)
        yap("dusum yuvarlak: taramada nesne şeffaflığı %50", tar and abs(tar[0].transparency - 0.5) < 0.02, str(tar[0].transparency if tar else None))
    yap(f"dusum {ad}: tarama E_HATCH'te ANSI31 ölçek 200", len(tar) == 1 and tar[0].dxf.layer == "E_HATCH" and tar[0].dxf.pattern_name == "ANSI31" and abs(tar[0].dxf.pattern_scale - 200) < 0.01, str([(e.dxf.layer, e.dxf.pattern_name, e.dxf.pattern_scale) for e in tar]))
    h = dm.layers.get("E_HATCH")
    yap(f"dusum {ad}: E_HATCH katmanının %30 şeffaflığı formattan", h is not None and abs(h.transparency - 0.3) < 0.02)
    yap(f"dusum {ad}: boş katman yok", not [l.dxf.name for l in dm.layers if l.dxf.name not in {"0", "Defpoints", "E_DUSUM", "E_HATCH"}], str([l.dxf.name for l in dm.layers]))

# Bozma sınaması: yanlış boy beklenirse denetim yakalamalı
d = sorted(dik(e) for e in geri_oku(dwg1).modelspace() if e.dxftype() == "LWPOLYLINE" and e.dxf.layer == "E_CEPHE PANELİ" and e.closed and len(list(e.get_points("xy"))) == 4)
yap("bozma: 2600 beklenince tutmaz", (0, 0, 1000, 2600) not in d and (0, 0, 1000, 2500) in d, str(d))
for g in ("ust", "yan", "on"):
    dg = geri_oku(sablon.uret(sablon.tek_gorunus(tg, g))[0])
    m = dg.modelspace()
    xs = [e for e in m if e.dxftype() == "LWPOLYLINE"]
    ib = dg.header.get("$INSBASE")
    en_kucuk = (min(min(q[0] for q in e.get_points("xy")) for e in xs), min(min(q[1] for q in e.get_points("xy")) for e in xs)) if xs else None
    yap(f"tek görünüş {g}: üretildi, etiket yalnız üstte", len(m) > 0 and (g == "ust") == any(e.dxf.layer == "E_LABEL" for e in m), str(len(m)))
    yap(f"tek görünüş {g}: taban noktası çizimin sol alt köşesinde", ib is not None and en_kucuk is not None and ib[0] <= en_kucuk[0] + 0.01 and ib[1] <= en_kucuk[1] + 0.01 and ib[0] > -5000, f"{ib} {en_kucuk}")

for x in pk.get("parcalar", []):
    if x["ad"] != "ÇATI BİRLEŞİM DETAYI":
        continue
    dwg, taban = sablon.dosya_hazirla(Path(sablon.parca_plan(depo, "c39a7c4e561", x["no"])["dosya_yolu"]))
    dp = geri_oku(dwg)
    msp = list(dp.modelspace())
    yap("parça DWG'si yalnız o parçanın nesneleri", len(msp) == x["nesne"], f"{len(msp)} / {x['nesne']}")
    yap("parçada antet / çerçeve yok", not [e for e in msp if e.dxf.layer == "E_ANTET"])
    # Taban AutoCAD'in kendi sınırı (EXTMIN); kayıttaki kutu ezdxf'in yaklaşık hesabı (yazıda birkaç mm farklı). Taban kutunun solunda / altında, en çok 10 mm.
    yap("parçanın sol alt köşesi taban noktası", 0 <= x["kutu"][0] - taban[0] < 10 and 0 <= x["kutu"][1] - taban[1] < 10, f"{taban} {x['kutu'][:2]}")
print(" Ölçek ve eğim (gerçek AutoCAD):")
d1 = geri_oku(sablon.uret(k1000)[0])
# Şablonun kendi ölçüleri (üst ve yan görünüş); ön görünüşteki gerçek kesit dosyası kendi ölçüleriyle olduğu gibi gelir
olc = [e for e in d1.modelspace() if e.dxftype() == "DIMENSION" and e.dxf.defpoint.y < 1000 + sablon.BOSLUK]
yap("1000'lik panelde şablon ölçülerinin DIMSCALE'i 0,1", len(olc) == 3 and all(abs(e.override().get("dimscale", 1) - 0.1) < 1e-6 for e in olc), str([e.override().get("dimscale") for e in olc]))
d2 = geri_oku(sablon.uret(sablon.tek_gorunus(e25, "on"))[0])
ps = [e for e in d2.modelspace() if e.dxftype() == "LWPOLYLINE"]
if ps:
    q = list(ps[0].get_points("xy"))
    ac = math.degrees(math.atan2(q[1][1] - q[0][1], q[1][0] - q[0][0]))
else:
    ac = None
yap("tek ön görünüş DWG'sinde panel 25° eğik", ac is not None and abs(ac - 25) < 0.05, str(ac))
p1 = next(x for x in pk["parcalar"] if x["no"] == 1)
dd, _ = sablon.dosya_hazirla(Path(sablon.parca_plan(depo, "c39a7c4e561", 1)["dosya_yolu"]), 2.8624)
uz = max(((e, math.dist(a_, b_)) for e in geri_oku(dd).modelspace() if e.dxftype() == "LWPOLYLINE" for a_, b_ in zip(list(e.get_points("xy")), list(e.get_points("xy"))[1:])), key=lambda t: t[1], default=(None, 0))
if uz[0] is not None:
    q = list(uz[0].get_points("xy"))
    i = max(range(len(q) - 1), key=lambda j: math.dist(q[j], q[j + 1]))
    ac = math.degrees(math.atan2(q[i + 1][1] - q[i][1], q[i + 1][0] - q[i][0])) % 180
yap("alt karttaki parça eğimle döndürülür (en uzun kenar 2,862°)", uz[0] is not None and min(abs(ac - 2.8624), abs(ac - 182.8624)) < 0.05, str(ac if uz[0] is not None else None))


def pano_sina():
    import pythoncom
    import win32api
    import win32con
    import win32com.client as wc
    import win32process
    import ctypes
    import pano

    def dene(fn, sure=60):
        son = time.time() + sure
        while True:
            try:
                return fn()
            except pythoncom.com_error as h:
                if h.hresult not in (-2147418111, -2147417846, -2147417848) or time.time() > son:
                    raise
                time.sleep(.5)
            except AttributeError:
                if time.time() > son:
                    raise
                time.sleep(.5)

    def bekle(doc):
        son = time.time() + 40
        while time.time() < son:
            try:
                if doc.GetVariable("CMDACTIVE") == 0:
                    return
            except pythoncom.com_error:
                pass
            time.sleep(.3)

    def pidler():
        return {int(x) for x in subprocess.run(["powershell", "-NoProfile", "-Command", "(Get-Process acad -ErrorAction SilentlyContinue).Id"], capture_output=True, text=True).stdout.split()}

    print("Pano (ayrı AutoCAD):")
    onceki = pidler()
    pythoncom.CoInitialize()
    app = wc.DispatchEx("AutoCAD.Application.24")
    _, pid = win32process.GetWindowThreadProcessId(dene(lambda: app.HWND, 120))
    if pid in onceki:
        print("Açık AutoCAD'e bağlandı, dokunmadan çıkılıyor.")
        hata.append("pano sınaması çalışmadı")
        return
    try:
        dene(lambda: setattr(app, "Visible", False))
        p = sablon.plan(depo, TY_CEPHE, "TY-CP - 1", "1000", "2500")
        dwg, taban = sablon.uret(p)
        sayac = pano.kopyala(dwg, taban)
        yap("kopyadan sonra sayaç şablonu gösteriyor", pano.sayac() == sayac)
        hedef = dene(lambda: app.Documents.Add())
        time.sleep(2)
        lay = dene(lambda: hedef.Layers.Add("E_LABEL"))
        dene(lambda: setattr(lay, "Color", 5))
        dene(lambda: hedef.SendCommand("_.PASTECLIP 5000,3000\n"))
        bekle(hedef)
        time.sleep(1)
        ms = dene(lambda: hedef.ModelSpace)
        n1 = dene(lambda: ms.Count)
        yap("yapıştırıldı", n1 > 5, str(n1))
        kutu = []
        for i in range(n1):
            e = dene(lambda: ms.Item(i))
            if dene(lambda: e.ObjectName) == "AcDbPolyline" and dene(lambda: e.Layer) == "E_CEPHE PANELİ":
                a, b = dene(lambda: e.GetBoundingBox())
                kutu.append((round(a[0]), round(a[1]), round(b[0] - a[0]), round(b[1] - a[1])))
        yap("üst görünüş tıklanan noktada 1000x2500", (5000, 3000, 1000, 2500) in kutu, str(kutu))
        yap("yan görünüş hizalı 100x2500", (6900, 3000, 100, 2500) in kutu, str(kutu))
        yap("projenin katman ayarı ezilmedi", dene(lambda: hedef.Layers.Item("E_LABEL").Color) == 5)
        yap("yeni katman format renginde", dene(lambda: hedef.Layers.Item("E_CEPHE PANELİ").Color) == 3)
        dene(lambda: hedef.SendCommand("_.PASTECLIP 20000,3000\n"))
        bekle(hedef)
        time.sleep(1)
        n2 = dene(lambda: ms.Count)
        yap("ikinci yapıştırma da çalışır", n2 == n1 * 2, f"{n1} {n2}")
        yap("yapıştırmak panoyu değişmiş göstermez", pano.sayac() == sayac, f"{sayac} {pano.sayac()}")
        y = next(c for c in depo.cizimler if c["id"] == "c59202368cd")
        kay, tb = sablon.dosya_hazirla(sablon.CEVRILMIS / f"{y['id']}.dwg")
        pano.kopyala(kay, tb)
        d2 = dene(lambda: app.Documents.Add())
        time.sleep(2)
        dene(lambda: d2.SendCommand("_.PASTECLIP 0,0\n"))
        bekle(d2)
        time.sleep(1)
        ms2 = dene(lambda: d2.ModelSpace)
        yap("olduğu gibi kopya yapışır", dene(lambda: ms2.Count) > 0)
        en_kucuk = None
        for i in range(dene(lambda: ms2.Count)):
            e = dene(lambda: ms2.Item(i))
            if dene(lambda: e.ObjectName) != "AcDbPolyline":  # bazı nesneler (ölçü, tarama) kutu vermiyor; kesit çizgisi yeter
                continue
            a, _ = dene(lambda: e.GetBoundingBox())
            en_kucuk = (min(en_kucuk[0], a[0]), min(en_kucuk[1], a[1])) if en_kucuk else (a[0], a[1])
        # kesitin çizgileri tüm alanın (ölçü ve yazı dahil) sol altına göre: 166 sağda, 34 yukarıda
        t = sablon.profiller()["c59202368cd"]
        bek = (t["kutu"][0] - t["tum"][0], t["kutu"][1] - t["tum"][1])
        yap("sol alt köşe tıklanan noktada", abs(en_kucuk[0] - bek[0]) < 2 and abs(en_kucuk[1] - bek[1]) < 2, f"{en_kucuk} beklenen {bek}")
    finally:
        h = win32api.OpenProcess(win32con.PROCESS_TERMINATE, False, pid)
        win32api.TerminateProcess(h, 0)
        u = ctypes.WinDLL("user32")
        u.OpenClipboard.argtypes = [ctypes.c_void_p]
        once = pano.sayac()
        if u.OpenClipboard(None):
            u.EmptyClipboard()
            u.CloseClipboard()
        yap("pano başka işle değişince sayaç anlar", pano.sayac() != once)
        print("  önceki AutoCAD açık:", onceki <= pidler())


if "--pano" in sys.argv:
    pano_sina()
shutil.rmtree(veri, ignore_errors=True)
print("SONUÇ:", "HEPSİ GEÇTİ" if not hata else f"{len(hata)} HATA: {hata[:12]}")
sys.exit(1 if hata else 0)
