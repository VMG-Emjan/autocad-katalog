"""Motor testi: python -X utf8 _calisma/motor_testi.py   (geçici veri klasörüyle; veri/'ye yazmaz)"""
import shutil
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import motor  # noqa: E402

gecici = tempfile.mkdtemp(prefix="katalog_test_")
depo = motor.Depo(gecici)
hatalar = []


def kontrol(ad, kosul, ek=""):
    print(("tamam " if kosul else "HATA  ") + ad + (f"  [{ek}]" if ek and not kosul else ""))
    if not kosul:
        hatalar.append(ad)


def sec(**c):
    return motor.adim(depo, c)


def basliklar(liste):
    return [x["ad"] for x in liste]


MY = dict(kategori="Sandviç Paneller", alt_kategori="Çatı Panelleri", marka="Tedarikçi A", urun="Mineral Yün Yalıtımlı Çatı Paneli", tip="PNL-C1005")
MC = dict(kategori="Sandviç Paneller", alt_kategori="Cephe Panelleri", marka="Tedarikçi A", urun="Mineral Yün Yalıtımlı Cephe Paneli")

# --- akış
a = sec()
kontrol("ilk soru kategori", a["alan"] == "kategori" and len(a["secenekler"]) == 5, str(a.get("secenekler")))
a = sec(kategori="Trapezler")
kontrol("trapez alt kategorileri", {s["deger"] for s in a["secenekler"]} >= {"Çatı Trapezi", "Cephe Trapezi", "Taşıyıcı Profiller"})
a = sec(kategori="Trapezler", alt_kategori="Taşıyıcı Profiller")
kontrol("tek marka sorulmaz, sıradaki ürün", a["alan"] == "urun" and "marka" in a["otomatik"], a.get("alan"))
a = sec(**{k: v for k, v in MY.items() if k != "tip"})
kontrol("tip sorulur", a["alan"] == "tip")
kontrol("5H çizimi var, sayaç doğru", next(s for s in a["secenekler"] if s["deger"] == "PNL-C1005")["cizim"] == 3)
a = sec(**MY)
kontrol("kalınlık sorulur, sıralı", a["alan"] == "kalinlik" and [s["deger"] for s in a["secenekler"]] == ["50", "60", "75", "80", "100", "120"], str(a.get("secenekler")))
kontrol("120 mm'de birebir yok", a["secenekler"][-1]["cizim"] == 0)

# --- eşleşme
s = sec(**MY, kalinlik="100")["sonuc"]
kontrol("100 mm birebir, tek kalınlıklı çizim önce", s["durum"] == "birebir" and s["birebir"][0]["ad"].startswith("TY 100"), str(basliklar(s["birebir"])))
kontrol("100 mm: 80 mm çizimi gelmez", not any(x["ad"].startswith("TY 80") for x in s["birebir"] + s["uyarlama"]), str(basliklar(s["uyarlama"])))
s = sec(**MY, kalinlik="80")["sonuc"]
kontrol("80 mm birebir", s["birebir"][0]["ad"].startswith("TY 80"))
s = sec(**MY, kalinlik="80,0")["sonuc"]
kontrol("80,0 = 80", s["durum"] == "birebir")
s = sec(**MY, kalinlik="120")["sonuc"]
kontrol("120 mm uyarlama, neden yazılı", s["durum"] == "uyarlama" and "120" in s["uyarlama"][0]["neden"], str(s["uyarlama"]))
s = sec(**MC, kalinlik="80", desen="Tırtıl")["sonuc"]
kontrol("tırtıl 80 → iki tırtıl çizimi", s["durum"] == "birebir" and len(s["birebir"]) == 2 and all("rt" in x["ad"] for x in s["birebir"]), str(basliklar(s["birebir"])))
s = sec(**MC, kalinlik="100", desen="Trapez")["sonuc"]
kontrol("trapez 100 cephe kesiti önce", s["birebir"][0]["ad"].startswith("ORNEK - Tedarikci A Cephe"), str(basliklar(s["birebir"])))
s = sec(kategori="Trapezler", alt_kategori="Taşıyıcı Profiller", urun="Kaset Sistem Profili", tip="KST-6014")["sonuc"]
kontrol("KST-6014 birebir", s["durum"] == "birebir")
s = sec(kategori="Trapezler", alt_kategori="Taşıyıcı Profiller", urun="Kaset Sistem Profili", tip="KST-6012")["sonuc"]
kontrol("KST-6012 kendi kesiti referans, tek parça", s["durum"] == "referans" and "60/12" in s["referans"][0]["baslik"] and s["referans"][0]["cevrim"]["dagilim"]["E_KASET"] == 1 and "köprü" in s["referans"][0]["ozet"], s["durum"])
kontrol("dosya adında bölü işareti yok", all("/" not in c["ad"] for c in depo.tum_cizimler), str([c["ad"] for c in depo.tum_cizimler if "/" in c["ad"]]))
s = sec(kategori="Trapezler", alt_kategori="Çatı Trapezi", marka="Tedarikçi A", urun="TRC-100 Çatı Trapezi")["sonuc"]
kontrol("TRC-100: referans, birebir sayılmaz, baz alınmaz notlu", s["durum"] == "referans" and not s["birebir"] and "baz alınmaz" in s["referans"][0]["ozet"] and s["referans"][0]["dayanak"] == "pdf", s["durum"])
s = sec(kategori="Trapezler", alt_kategori="Taşıyıcı Profiller", urun="PRF-100")["sonuc"]
kontrol("PRF-100 yayından kalktı", s["durum"] in ("yok", "benzer") and not s.get("referans"), s["durum"])
s = sec(kategori="Trapezler", alt_kategori="Cephe Trapezi", marka="Tedarikçi A", urun="LMB Serisi", tip="LMB-102")["sonuc"]
kontrol("LMB-102: faydalı 300, referans", s["durum"] == "referans" and "300" in s["referans"][0]["ozet"] and s["tip"]["faydali"] == 300, s["durum"])
s = sec(kategori="Trapezler", alt_kategori="Cephe Trapezi", marka="Tedarikçi A", urun="LMB Serisi", tip="LMB-202")["sonuc"]
kontrol("LMB-202 yayından kalktı", not s.get("referans") and not s["birebir"], s["durum"])
s = sec(kategori="Sandviç Paneller", alt_kategori="Çatı Panelleri", marka="Tedarikçi A", urun="Poliüretan/PIR Yalıtımlı Çatı Paneli", tip="PNL-C1005", kalinlik="100")["sonuc"]
kontrol("PIR 5H: referans, gerçek çizim sayılmaz", s["durum"] == "referans" and "X" in s["referans"][0]["ozet"], s["durum"])
s2 = sec(kategori="Sandviç Paneller", alt_kategori="Çatı Panelleri", marka="Tedarikçi A", urun="Poliüretan/PIR Yalıtımlı Çatı Paneli", tip="PNL-C1003", kalinlik="100")["sonuc"]
kontrol("PIR 3H kendi kesitini bulur, 5H'yi değil", "3H" in s2["referans"][0]["baslik"] and len(s2["referans"]) == 1, str(s2["referans"][:1])[:200])
s = sec(kategori="Sandviç Paneller", alt_kategori="Cephe Panelleri", marka="Tedarikçi A", urun="Mineral Yün Yalıtımlı Sinüs Cephe Paneli", kalinlik="50")["sonuc"]
kontrol("Sinüs sınanamadı: kendi kesiti yok, çatı önerilmez", s["durum"] != "birebir" and all(any("Cephe" in r["alt_kategori"] for r in x["kayitlar"]) for x in s["benzer"]), s["durum"])
s = sec(kategori="Sandviç Paneller", alt_kategori="Cephe Panelleri", marka="Tedarikçi A", urun="Poliüretan/PIR Yalıtımlı Cephe Paneli", kalinlik="80", desen="Tırtıl")["sonuc"]
kontrol("PIR cephe: emin olunmayan desen bağı kalktı", not any(x.get("pdften") for x in s["birebir"] + s["uyarlama"] + s["referans"]), s["durum"])
s = sec(kategori="Sandviç Paneller", alt_kategori="Çatı Panelleri", marka="Tedarikçi A", urun="Kombi Panel", tip="PNL-C954", kalinlik="60")["sonuc"]
kontrol("benzer listesinde referans yok", not any(x.get("pdften") for x in s["benzer"]), s["durum"])
a = sec(kategori="Sandviç Paneller", alt_kategori="Cephe Panelleri", marka="Tedarikçi A", urun="Mineral Yün Yalıtımlı Sinüs Cephe Paneli")
kontrol("Sinüs kalınlığında 100 var", any(x["deger"] == "100" for x in a["secenekler"]), str(a.get("secenekler"))[:120])
s = sec(kategori="Sandviç Paneller", alt_kategori="Cephe Panelleri", marka="Tedarikçi A", urun="Mineral Yün Yalıtımlı Cephe Paneli", desen="Trapez", kalinlik="100")["sonuc"]
kontrol("etikette NN yok, TY-CP", s["autocad"]["etiket"] == "TY-CP" and "Mühendis" in s["autocad"]["etiket_dayanak"], str(s["autocad"]["etiket"]))
kontrol("n5t kontrol listesinden çıktı", next(c for c in depo.tum_cizimler if c["ad"] == "pnl-f5.dwg")["dayanak"] == "olcu")
kontrol("yayından kalkan kesitler katalogda yok", not any(("PRF-100" in c["baslik"] or "SNS-105" in c["baslik"] or "LMB-202" in c["baslik"] or "PIR Cephe" in c["baslik"]) and c.get("pdften") and not c["pdften"].get("detay") for c in depo.tum_cizimler))
s = sec(kategori="Trapezler", alt_kategori="Çatı Trapezi", marka="Tedarikçi A", urun="TRD-90 Çatı Trapezi")["sonuc"]
kontrol("TRD-90 çatı iki çizim", len(s["birebir"]) == 2)
s = sec(kategori="Trapezler", alt_kategori="Cephe Trapezi", marka="Tedarikçi A", urun="TRD-90 Cephe Trapezi")["sonuc"]
kontrol("TRD-90 cephe ortak paftayı bulur", [x["ad"] for x in s["birebir"]] == ["TRD90 ÇATI VE CEPHE.dwg"], str(basliklar(s["birebir"])))
s = sec(kategori="Bağlantı Elemanları", alt_kategori="Matkap Uçlu Vida", marka="Tedarikçi K", urun="VDA-12 (R16 rondelalı)", tip="5,5 x 80")["sonuc"]
kontrol("vida boyu tutar", len(s["birebir"]) == 1 and "5,5x80" in s["birebir"][0]["ad"], str(basliklar(s["birebir"])))
a = sec(kategori="Bağlantı Elemanları", alt_kategori="Somun", marka="Standart (markasız)")
sayilar = {x["deger"]: x["cizim"] for x in a["secenekler"]}
kontrol("mükerrer çizim bir sayılır", sayilar.get("Somun ve Diş Seti") == 1, str(sayilar))

# --- ürün ↔ AutoCAD
ka = sec(**MC, kalinlik="100", desen="Trapez")["sonuc"]["autocad"]
kontrol("mineral cephe: katman ve etiket", [x["ad"] for x in ka["katmanlar"]] == ["E_CEPHE PANELİ", "E_TASYUNU"] and ka["etiket"] == "TY-CP", str(ka))
kontrol("renk ve kalınlık formattan", ka["katmanlar"][0]["renk"] == 3 and ka["katmanlar"][0]["kalinlik"] == 0.30 and ka["katmanlar"][1]["cizgi"] == "BATTING")
ka = sec(kategori="Sandviç Paneller", alt_kategori="Çatı Panelleri", marka="Tedarikçi A", urun="Kombi Panel", tip="PNL-C954", kalinlik="100")["sonuc"]["autocad"]
kontrol("kombi: formatta olmayan katman işaretli", ka["etiket"] == "KOMBİ-P" and not ka["katmanlar"][0]["formatta"], str(ka))
ka = sec(kategori="Sandviç Paneller", alt_kategori="Cephe Panelleri", marka="Tedarikçi A", urun="Mineral Yün Yalıtımlı Sinüs Cephe Paneli", kalinlik="50")["sonuc"]
kontrol("kendi çizimi olmayan üründe de kural var", ka["durum"] != "birebir" and ka["autocad"]["katmanlar"][0]["ad"] == "E_CEPHE PANELİ", ka["durum"])
ka = sec(kategori="Bağlantı Elemanları", alt_kategori="Matkap Uçlu Vida", marka="Tedarikçi K", urun="VDA-12 (R16 rondelalı)", tip="5,5 x 80")["sonuc"]
kontrol("kuralı olmayan ürüne kural uydurulmaz", ka["autocad"] is None)
kontrol("Tedarikçi A ürünlerinin hepsinde kural var", all(u["autocad"] for u in depo.urunler if u["tedarikci"]), str([u["urun"] for u in depo.urunler if u["tedarikci"] and not u["autocad"]]))

# --- format çevirisi ve PDF
s = sec(**MY, kalinlik="100")["sonuc"]
kontrol("TY 100 formata çevrilmiş, fark yok", s["birebir"][0]["cevrim"]["durum"] == "tamam" and s["birebir"][0]["cevrim"]["fark"] == 0, str(s["birebir"][0].get("cevrim")))
kontrol("ürün PDF sayfası bağlı", s["pdf"]["sayfalar"] == [10, 11] and any("BİRLEŞİM" in d["baslik"] for d in s["pdf"]["detaylar"]), str(s["pdf"])[:200])
s = sec(kategori="Trapezler", alt_kategori="Çatı Trapezi", marka="Tedarikçi A", urun="TRC-105 Çatı Trapezi")["sonuc"]
sis = next(x for x in s["birebir"] if "APVC" in x["ad"])
kontrol("sistem detayı çevrilmedi, neden yazılı", sis["cevrim"]["durum"] == "cevrilmedi" and sis["cevrim"]["neden"], str(sis.get("cevrim")))
s = sec(kategori="Sandviç Paneller", alt_kategori="Çatı Panelleri", marka="Tedarikçi A", urun="Kombi Panel", tip="PNL-C954", kalinlik="100")["sonuc"]
kontrol("kombi detayları kombi sayfalarından", {d["sayfa"] for d in s["pdf"]["detaylar"]} >= {65, 66}, str(s["pdf"])[:200])

# --- mimari detaylar
a = sec(kategori="Mimari Detaylar", alt_kategori="Kombi ve Fibro Panel Detayları")
kontrol("detay grubu ürün listesi", a["alan"] == "urun" and any("KOMBİ PANEL BİRLEŞİM" in x["deger"] for x in a["secenekler"]), str(a.get("alan")))
s = sec(kategori="Mimari Detaylar", alt_kategori="Kombi ve Fibro Panel Detayları", urun="Detay 19 - KOMBİ PANEL BİRLEŞİM DETAYI")["sonuc"]
kontrol("detay birebir, ölçeksiz notlu", s["durum"] == "birebir" and s["birebir"][0]["pdften"]["detay"] and "ölçeksizdir" in s["birebir"][0]["ozet"], str(s["durum"]))
s = sec(kategori="Sandviç Paneller", alt_kategori="Çatı Panelleri", marka="Tedarikçi A", urun="Kombi Panel", tip="PNL-C954", kalinlik="100")["sonuc"]
kontrol("ürün detay listesinde DWG bağlantısı", any(d.get("id") for d in s["pdf"]["detaylar"]), str(s["pdf"]["detaylar"][:1]))
kontrol("52 detayın hepsi yayında", sum(1 for c in depo.tum_cizimler if (c.get("pdften") or {}).get("detay")) == 52, str(sum(1 for c in depo.tum_cizimler if (c.get("pdften") or {}).get("detay"))))

# --- katalog aksesuar / sünger / vida / anahtar pafta
a = sec(kategori="Aksesuar ve Diğer", alt_kategori="Bitiş Aksesuarları", marka="Tedarikçi A")
kontrol("10 aksesuar seçilebilir", a["alan"] == "urun" and len(a["secenekler"]) == 10, str(a.get("alan")))
s = sec(kategori="Aksesuar ve Diğer", alt_kategori="Bitiş Aksesuarları", marka="Tedarikçi A", urun="Üst Mahya")["sonuc"]
kontrol("aksesuar referans, açılım notlu, doğru katman", s["durum"] == "referans" and "açılım 600 mm" in s["referans"][0]["ozet"] and s["autocad"]["katmanlar"][0]["ad"] == "E_AKSESUAR BYL.", s["durum"])
s = sec(kategori="Aksesuar ve Diğer", alt_kategori="Bitiş Aksesuarları", marka="Tedarikçi A", urun="Harpuşta")["sonuc"]
kontrol("harpuşta aralığı notta", "600-1000" in s["referans"][0]["ozet"] and "800" in s["referans"][0]["ozet"], s["referans"][0]["ozet"])
s = sec(kategori="Aksesuar ve Diğer", alt_kategori="Sünger", marka="Tedarikçi A", urun="Etek Süngeri")["sonuc"]
kontrol("sünger referans, varsayım notlu", s["durum"] == "referans" and "varsayıldı" in s["referans"][0]["ozet"], s["durum"])
s = sec(kategori="Bağlantı Elemanları", alt_kategori="Vida / Dübel", marka="Tedarikçi A", urun="Panel Vidası")["sonuc"]
kontrol("vida ölçeksiz şablon", s["durum"] == "birebir" and s["birebir"][0]["pdften"]["sablon"] and "65 - 140" in s["birebir"][0]["ozet"], s["durum"])
s = sec(kategori="Mimari Detaylar", alt_kategori="Anahtar Pafta")["sonuc"]
kontrol("anahtar pafta sonucu", s["durum"] == "birebir" and s["birebir"][0]["pdften"]["sablon"], s["durum"])
s = sec(kategori="Trapezler", alt_kategori="Metal Kiremit")["sonuc"]
kontrol("Metal Kiremit sorulur, kesit uydurulmaz", s["durum"] != "birebir" and s["autocad"]["dayanak"].startswith("Çıkarım") and 43 in s["pdf"]["sayfalar"], s["durum"])
kap_ = {x["urun"]: x["durum"] for x in motor.kapsam(depo)}
kontrol("kapsamda eksik doğru görünür", kap_["Metal Kiremit"] == "yok" and kap_["Üst Mahya"] == "referans" and kap_["TRC-100 Çatı Trapezi"] == "referans" and kap_["PRF-100"] == "yok" and kap_["Betofas Vida"] == "pdf", str(kap_.get("Metal Kiremit")))

# --- öğrenme ve atama
d = motor.serbest_kaydet(depo, "kalinlik", "65", dict(MY))
a = sec(**MY)
kontrol("serbest kalınlık seçeneklerde, sırada", [s["deger"] for s in a["secenekler"]][:4] == ["50", "60", "65", "75"], str(a["secenekler"]))
motor.serbest_kaydet(depo, "kalinlik", "65,0", dict(MY))
kontrol("aynı değer ikinci kez eklenmez", len(sec(**MY)["secenekler"]) == 7)
s = sec(**MY, kalinlik="65")["sonuc"]
kontrol("65 mm önce uyarlama", s["durum"] == "uyarlama")
hedef = s["uyarlama"][0]["id"]
motor.ata(depo, {**MY, "kalinlik": "65"}, hedef)
s = sec(**MY, kalinlik="65")["sonuc"]
kontrol("atanınca birebir ve başta", s["durum"] == "birebir" and s["birebir"][0]["id"] == hedef and s["birebir"][0]["atama"])
kontrol("atama başka kalınlığı etkilemez", not any(x["atama"] for x in sec(**MY, kalinlik="60")["sonuc"]["birebir"]))
motor.ata(depo, {**MY, "kalinlik": "65"}, hedef)
kontrol("aynı atama tekrar yazılmaz", len(depo.atamalar()) == 1)
kontrol("atama kaldırılır", motor.ata_kaldir(depo, {**MY, "kalinlik": "65"}, hedef) == 1 and sec(**MY, kalinlik="65")["sonuc"]["durum"] == "uyarlama")
s = sec(kategori="Membran")
kontrol("listede olmayan kategori: çizim yok, sonuç ekranı", s["bitti"] and s["sonuc"]["durum"] == "yok")
motor.ata(depo, {"kategori": "Membran"}, hedef)
kontrol("atanan yeni kategori seçenekte", "Membran" in [x["deger"] for x in sec()["secenekler"]])
motor.ata_kaldir(depo, {"kategori": "Membran"}, hedef)

# --- bütünlük: bütün ağaç sonuca varıyor, her çizim bir yoldan bulunuyor
bulunan, sayac = set(), 0


def yuru(c, derinlik=0):
    global sayac
    a = motor.adim(depo, c)
    if a["bitti"]:
        sayac += 1
        bulunan.update(x["id"] for x in a["sonuc"]["birebir"] + a["sonuc"]["referans"])
        return
    for s_ in a["secenekler"]:
        yuru({**a["cevaplar"], a["alan"]: s_["deger"]}, derinlik + 1)


yuru({})
gerekli = {c["id"] for c in depo.cizimler}
kontrol(f"bütün ağaç gezildi ({sayac} yol), her çizime ulaşıldı", gerekli <= bulunan, str([depo.cizim[i]["ad"] for i in gerekli - bulunan]))
kontrol("tanımsız çizim ya da sorun yok", not depo.sorunlar, str(depo.sorunlar))
kap = motor.kapsam(depo)
print("kapsam:", {d: sum(1 for x in kap if x["durum"] == d) for d in ("tam", "kismi", "pdf", "referans", "yok")}, "toplam", len(kap))

shutil.rmtree(gecici, ignore_errors=True)
print("\nSONUÇ:", "HEPSİ GEÇTİ" if not hatalar else f"{len(hatalar)} HATA: {hatalar}")
sys.exit(1 if hatalar else 0)
