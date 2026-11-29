"""Elle kurulan bilgi: Tedarikçi A ürün ağacı ve her çizimin hangi seçime karşılık geldiği.

Bir çizimin kaydı = seçim. `dayanak` o kaydın neye göre yapıldığını söyler (KARARLAR 5):
  yazi   çizimin içindeki yazıdan        olcu   çizimden ölçülerek
  ad     yalnız dosya adından            kontrol   çıkarım; çizimciye sorulmalı
"""

TR, SP, BE, DG = "Trapezler", "Sandviç Paneller", "Bağlantı Elemanları", "Aksesuar ve Diğer"
TEDARIKCI = "Tedarikçi A"
STD = "Standart (markasız)"

CAT_TY = [50, 60, 75, 80, 100, 120]


def _t(ad, faydali=None, hadve_y=None, hadve_n=None):
    return {"ad": ad, "faydali": faydali, "hadve_y": hadve_y, "hadve_n": hadve_n}


_S5, _S4 = _t("PNL-C1005", 1000, 35, 5), _t("PNL-C954", 950, 55, 4)

# Tedarikçi ürün ağacı: Kategori › Alt kategori › Ürün › Tip (örnek; ölçüler tipik piyasa ölçüleri, sayfa adları genel)
TEDARIKCI_URUNLER = [
    {"urun": "PRF-100", "alt": "Taşıyıcı Profiller", "kat": TR, "sayfa": "urun-01", "tipler": [_t("PRF-100", 780, 100)]},
    {"urun": "Kaset Sistem Profili", "alt": "Taşıyıcı Profiller", "kat": TR, "sayfa": "urun-02",
     "tipler": [_t("KST-6010", 600, 100), _t("KST-6012", 600, 120), _t("KST-6014", 600, 140), _t("KST-4008", 400, 80)]},
    {"urun": "TRC-105 Çatı Trapezi", "alt": "Çatı Trapezi", "kat": TR, "sayfa": "urun-03", "tipler": [_t("TRC-105", 814, 55)]},
    {"urun": "TRC-90 Çatı Trapezi", "alt": "Çatı Trapezi", "kat": TR, "sayfa": "urun-04", "tipler": [_t("TRC-90", 900, 55)]},
    {"urun": "TRD-90 Çatı Trapezi", "alt": "Çatı Trapezi", "kat": TR, "sayfa": "urun-05", "tipler": [_t("TRD-90", 900, 40)]},
    {"urun": "TRC-94 Çatı Trapezi", "alt": "Çatı Trapezi", "kat": TR, "sayfa": "urun-06", "tipler": [_t("TRC-94", 940, 40)]},
    {"urun": "TRC-100 Çatı Trapezi", "alt": "Çatı Trapezi", "kat": TR, "sayfa": "urun-07", "tipler": [_t("TRC-100", 972, 55)]},
    {"urun": "TRC-27 Çatı Trapezi", "alt": "Çatı Trapezi", "kat": TR, "sayfa": "urun-08", "tipler": [_t("TRC-27", 1000, 27)]},
    {"urun": "TRC-101 Çatı Trapezi", "alt": "Çatı Trapezi", "kat": TR, "sayfa": "urun-09", "tipler": [_t("TRC-101", 1015, 40)]},
    {"urun": "TRD-90 Cephe Trapezi", "alt": "Cephe Trapezi", "kat": TR, "sayfa": "urun-10", "tipler": [_t("TRD-90", 900, 40)]},
    {"urun": "TRD-99 Cephe Trapezi", "alt": "Cephe Trapezi", "kat": TR, "sayfa": "urun-11", "tipler": [_t("TRD-99", 990, 29)]},
    {"urun": "TRD-15 Parapet İç Kaplama", "alt": "Cephe Trapezi", "kat": TR, "sayfa": "urun-12", "tipler": [_t("TRD-15", 840, 15)]},
    {"urun": "LMB Serisi", "alt": "Cephe Trapezi", "kat": TR, "sayfa": "urun-13", "tipler": [_t("LMB-102", 300), _t("LMB-202", 300)]},
    {"urun": "SNS-90 Sinüs Cephe Trapezi", "alt": "Cephe Trapezi", "kat": TR, "sayfa": "urun-14",
     "tipler": [_t("SNS-90", 900, 39), _t("SNS-105", 1050, 25)]},
    {"urun": "Mineral Yün Yalıtımlı Çatı Paneli", "alt": "Çatı Panelleri", "kat": SP, "sayfa": "urun-15",
     "tipler": [_S5, _S4], "kalinliklar": CAT_TY},
    {"urun": "Kombi Panel", "alt": "Çatı Panelleri", "kat": SP, "sayfa": "urun-16",
     "tipler": [_S5, _S4], "kalinliklar": [60, 70, 75, 80, 100, 120]},
    {"urun": "Fibro Panel", "alt": "Çatı Panelleri", "kat": SP, "sayfa": "urun-17",
     "tipler": [_S5, _S4], "kalinliklar": [40, 50, 60, 70, 75, 80, 100]},
    {"urun": "Poliüretan/PIR Yalıtımlı Çatı Paneli", "alt": "Çatı Panelleri", "kat": SP, "sayfa": "urun-18",
     "tipler": [_t("PNL-C1003", 1000, 35, 3), _S5, _S4], "kalinliklar": [35, 40, 50, 60, 75, 80, 100, 120]},
    {"urun": "Mineral Yün Yalıtımlı Cephe Paneli", "alt": "Cephe Panelleri", "kat": SP, "sayfa": "urun-19",
     "tipler": [_t("PNL-D1000 TY", 1000)], "kalinliklar": CAT_TY, "desenler": ["Trapez", "Tırtıl"]},
    {"urun": "Poliüretan/PIR Yalıtımlı Cephe Paneli", "alt": "Cephe Panelleri", "kat": SP, "sayfa": "urun-20",
     "tipler": [_t("PNL-D1000", 1000)], "kalinliklar": [40, 50, 60, 75, 80, 100, 120], "desenler": ["Trapez", "Tırtıl"]},
    {"urun": "Mineral Yün Yalıtımlı Sinüs Cephe Paneli", "alt": "Cephe Panelleri", "kat": SP, "sayfa": "urun-21",
     "tipler": [_t("PNL-D1000 TY Sinüs", 1000)], "kalinliklar": [50, 60, 80, 100]},
    {"urun": "Mineral Yün Yalıtımlı Akustik Cephe Paneli", "alt": "Cephe Panelleri", "kat": SP, "sayfa": "urun-22",
     "tipler": [_t("PNL-D1000 G.V Akustik", 1000)], "kalinliklar": CAT_TY},
    {"urun": "Soğuk Depo Paneli", "alt": "Soğuk Oda Panelleri", "kat": SP, "sayfa": "urun-23",
     "tipler": [_t("PNL-K1000", 1000)], "kalinliklar": [60, 75, 80, 100]},
    # Sitede yok, yalnız katalog PDF'inde. Kesiti olmayan Metal Kiremit de listede: eksik olarak görünsün
    {"urun": "Metal Kiremit", "alt": "Metal Kiremit", "kat": TR, "sayfa": None, "tipler": [_t("Metal Kiremit", 1050)]},
]

# Mühendis (KARARLAR 24): emin olunmayan kesit yayımlanmaz. DWG'leri uretilen/cevrilmis altında durur, buradan çıkarınca geri gelir.
PDF_YAYINDA_DEGIL = {"PRF-100": "yükseklik PDF'te ölçü çizgisinden farklı ölçekte", "SNS-105": "yükseklik PDF'te ölçü çizgisinden farklı ölçekte", "LMB-202": "yükseklik çarpanı 1,11",
                     "PIR Cephe PNL-D1000 gizli vidalı": "PDF desen ayırmıyor", "PIR Cephe PNL-D1000 dıştan vidalı": "PDF desen ayırmıyor"}
AKSESUARLAR = ["Üst Mahya", "Alt Mahya", "Damlalık", "Dış Köşe Sacı", "İç Köşe Sacı", "Dere Etek Sacı", "Harpuşta", "Yarım Mahya", "Kalkan Duvar", "Eğrisel Mahya"]
SUNGERLER = ["Etek Süngeri", "Mahya Süngeri"]
VIDALAR = ["Trapez Vidası", "Çektirme Vidası", "Şapkalı Vida", "Panel Vidası", "Betofas Vida"]
TEDARIKCI_URUNLER += [{"urun": a, "alt": "Bitiş Aksesuarları", "kat": DG, "sayfa": None, "tipler": [_t(a)]} for a in AKSESUARLAR]
TEDARIKCI_URUNLER += [{"urun": a, "alt": "Sünger", "kat": DG, "sayfa": None, "tipler": [_t(a)]} for a in SUNGERLER]
TEDARIKCI_URUNLER += [{"urun": a, "alt": "Vida / Dübel", "kat": BE, "sayfa": None, "tipler": [_t(a)]} for a in VIDALAR]


def K(kat, alt, marka, urun, tip=None, kalinlik=None, desen=None, varyant=None):
    return {"kategori": kat, "alt_kategori": alt, "marka": marka, "urun": urun, "tip": tip,
            "kalinliklar": kalinlik or [], "desen": desen, "varyant": varyant}


def C(baslik, tur, dayanak, *kayitlar, ozet=None, mukerrer=None):
    return {"baslik": baslik, "tur": tur, "dayanak": dayanak, "ozet": ozet, "mukerrer": mukerrer, "kayitlar": list(kayitlar)}


KESIT, PAFTA, SISTEM, DETAY = "Profil kesiti", "Paftalı teknik resim", "Sistem detayı", "Uygulama detayları"
IZ = "Tedarikci A Autocad Cizim/"
_CC, _CK = "Çatı Panelleri", "Cephe Panelleri"
_MY_CAT, _MY_CEP = "Mineral Yün Yalıtımlı Çatı Paneli", "Mineral Yün Yalıtımlı Cephe Paneli"
_X = [50, 60, 75, 80, 100]  # paftadaki kalınlık tablosu

# Anahtar: Teknik Çizim klasörüne göre yol
CIZIMLER = {
    # ---------- Tedarikçi A ----------
    IZ + "trc105.dwg": C("TRC-105 profil kesiti ve perspektif", KESIT, "olcu",
                        K(TR, "Çatı Trapezi", TEDARIKCI, "TRC-105 Çatı Trapezi", "TRC-105"), ozet="Ölçü: 814,4 faydalı, 55 hadve."),
    IZ + "TRC105 + APVC.dwg": C("TRC-105 + PVC membran sistem detayı", SISTEM, "yazi",
                               K(TR, "Çatı Trapezi", TEDARIKCI, "TRC-105 Çatı Trapezi", "TRC-105"),
                               ozet="Trapez, buhar kesici, taşyünü, membran katmanları (Tedarikçi A 10.1.2.2.2)."),
    IZ + "ORNEK - TEDARIKCI A - TRC-90 Teknik Çizim.dwg": C("TRC-90 teknik çizim (PF-001)", PAFTA, "yazi",
                                                    K(TR, "Çatı Trapezi", TEDARIKCI, "TRC-90 Çatı Trapezi", "TRC-90")),
    IZ + "TRD90 ÇATI.dwg": C("TRD-90 çatı teknik çizim", PAFTA, "yazi", K(TR, "Çatı Trapezi", TEDARIKCI, "TRD-90 Çatı Trapezi", "TRD-90")),
    IZ + "TRD90 ÇATI VE CEPHE.dwg": C("TRD-90 çatı ve cephe paftaları (PF-009, PF-010)", PAFTA, "yazi",
                                     K(TR, "Çatı Trapezi", TEDARIKCI, "TRD-90 Çatı Trapezi", "TRD-90"),
                                     K(TR, "Cephe Trapezi", TEDARIKCI, "TRD-90 Cephe Trapezi", "TRD-90")),
    IZ + "TRC94.dwg": C("TRC-94 profil kesiti ve perspektif", KESIT, "olcu",
                        K(TR, "Çatı Trapezi", TEDARIKCI, "TRC-94 Çatı Trapezi", "TRC-94"), ozet="Ölçü: 940 faydalı, 40 hadve."),
    IZ + "Kaset Çizim.dwg": C("Kaset profil kesiti", KESIT, "olcu",
                              K(TR, "Taşıyıcı Profiller", TEDARIKCI, "Kaset Sistem Profili", "KST-6014"),
                              ozet="Dosyada tip yazmıyor. Ölçü: derinlik 139,7 mm, modül 600 mm, yani KST-6014."),
    IZ + "TY 100 ÇATI Panels.dwg": C("PNL-C1005 taşyünü çatı paneli, 100 mm", KESIT, "olcu",
                                           K(SP, _CC, TEDARIKCI, _MY_CAT, "PNL-C1005", [100]),
                                           ozet="Ölçü: sac yüzleri arası 100 mm, 35 mm hadve, 1000 faydalı."),
    IZ + "TY 80 ÇATI Panels_120517.dwg": C("PNL-C1005 taşyünü çatı paneli, 80 mm", KESIT, "olcu",
                                                 K(SP, _CC, TEDARIKCI, _MY_CAT, "PNL-C1005", [80]),
                                                 ozet="Ölçü: sac yüzleri arası 80 mm, 35 mm hadve, 1000 faydalı."),
    IZ + "ORNEK - TEDARIKCI A - Çatı Cephe Panel Çizimi.dwg": C("PNL-C1005 TY ve PNL-D1000 TY GV paftaları", PAFTA, "yazi",
                                                         K(SP, _CC, TEDARIKCI, _MY_CAT, "PNL-C1005", _X),
                                                         K(SP, _CK, TEDARIKCI, _MY_CEP, "PNL-D1000 TY", _X, "Trapez"),
                                                         ozet="Kalınlık ölçüsü X; paftadaki tablo 50, 60, 75, 80, 100 mm. 120 mm yok."),
    IZ + "ORNEK - Tedarikci A Cephe TY Panel Kesit.dwg": C("PNL-D1000 TY gizli vidalı cephe paneli, 100 mm", KESIT, "olcu",
                                                    K(SP, _CK, TEDARIKCI, _MY_CEP, "PNL-D1000 TY", [100], "Trapez"),
                                                    ozet="Ölçü: toplam 100 mm, 1040,5 açılım. Desen yüzeyden okundu."),
    IZ + "tırtıl desen cephe.dwg": C("PNL-D1000 TY tırtıl desen kesit", KESIT, "olcu",
                                     K(SP, _CK, TEDARIKCI, _MY_CEP, "PNL-D1000 TY", _X, "Tırtıl"),
                                     ozet="50 mm çizili, ölçü yazısı X: kalınlığı çizimci değiştirir."),
    IZ + "tırtıldesencephe.dwg": C("PNL-D1000 TY tırtıl desen pafta, gizli vida detayı", PAFTA, "yazi",
                                   K(SP, _CK, TEDARIKCI, _MY_CEP, "PNL-D1000 TY", _X, "Tırtıl"),
                                   ozet="Kalınlık ölçüsü X; paftadaki tablo 50, 60, 75, 80, 100 mm. 120 mm yok."),
    IZ + "Kombi 4H.DWG": C("Kombi PNL-C954, 80 + 20 mm", KESIT, "olcu",
                           K(SP, _CC, TEDARIKCI, "Kombi Panel", "PNL-C954", [100]),
                           ozet="Ölçü: 950 faydalı, 80 + 20 = 100 mm dolgu, 55 mm hadve. Katmanlar yazmıyor."),
    IZ + "Kombi 5H.DWG": C("Kombi PNL-C1005, 75 + 25 mm", KESIT, "olcu",
                                K(SP, _CC, TEDARIKCI, "Kombi Panel", "PNL-C1005", [100]),
                                ozet="Ölçü: 75 + 25 = 100 mm dolgu, 35 mm hadve. Ölçüsüz çizim, katmanlar yazmıyor."),

    # ---------- diğer üreticiler: trapez / deck ----------
    "Tedarikci B/70-915 DECK.dwg": C("Deck 70/915 kesit", KESIT, "olcu",
                                    K(TR, "Kompozit Döşeme (Deck)", "Tedarikçi B", "Deck", "70/915")),
    "Tedarikci B/Deck 50.980.dwg": C("Deck 50/980 teknik resim (P-03)", PAFTA, "yazi",
                                    K(TR, "Kompozit Döşeme (Deck)", "Tedarikçi B", "Deck", "50/980")),
    "Tedarikci C/52-992 DECK TRAPEZ.dwg": C("52/992 deck trapez kesit", KESIT, "olcu",
                                                    K(TR, "Kompozit Döşeme (Deck)", "Tedarikçi C", "Deck Trapez", "52/992")),
    "Tedarikci D/18-1000 Sinüs Trapez.dwg": C("Sinüs trapez 18/1000 kesit", KESIT, "olcu",
                                              K(TR, "Cephe Trapezi", "Tedarikçi D", "Sinüs Trapez", "18/1000")),

    # ---------- diğer üreticiler: panel ----------
    "Tedarikci E/GECME SISTEM CEPHE PANEL 40.dwg": C("Model E geçme sistem PIR cephe paneli 40/1000 (P-01)", PAFTA, "yazi",
                                                           K(SP, _CK, "Tedarikçi E", "Model E Geçme Sistem", "CPN-GS", [40])),
    "Tedarikci E/GIZLI VIDA CEPHE PANEL 50.dwg": C("Model E PUR/PIR gizli vidalı cephe paneli (P-02)", PAFTA, "yazi",
                                                            K(SP, _CK, "Tedarikçi E", "Model E Gizli Vida", "CPN-SF", [40, 50, 60, 80, 100]),
                                                            ozet="Paftada: kalınlıklar 40, 50, 60, 80, 100 mm."),
    "Tedarikci F/pnl-f5.dwg": C("Tedarikçi F 5 hadveli çatı paneli (n5t)", PAFTA, "olcu",
                             K(SP, _CC, "Tedarikçi F", "PNL-F5 Çatı Paneli", None, [100]),
                             ozet="Dosyada ürün adı yok. 1000 faydalı, 250 hadve aralığı, 100 ölçüsü dolgu eni (mühendis doğruladı)."),
    "Tedarikci G/PNL-G5_100_FR.dwg": C("PNL-G5 çatı paneli, 100 mm", KESIT, "olcu",
                                        K(SP, _CC, "Tedarikçi G", "PNL-G5 FR", None, [100]), ozet="Ölçü: 100 kalınlık, 37 hadve, 250 aralık, 1000 faydalı."),
    "Tedarikci G/PNL-G01-100.dwg": C("PNL-G01 cephe paneli, 100 mm", KESIT, "olcu",
                                         K(SP, _CK, "Tedarikçi G", "PNL-G01", None, [100])),
    "Tedarikci H/EPS-TAŞYÜNÜ ÇATI PANELİ.DWG": C("EPS / taşyünü çatı paneli", PAFTA, "yazi",
                                              K(SP, _CC, "Tedarikçi H", "EPS / Taşyünü Çatı Paneli")),
    "Tedarikci H/EPS-TAŞYÜNÜ GV CEPHE PANELİ.DWG": C("EPS / taşyünü gizli vidalı cephe paneli", PAFTA, "yazi",
                                                           K(SP, _CK, "Tedarikçi H", "EPS / Taşyünü GV Cephe Paneli", None, [75]),
                                                           ozet="75 ölçüsü kalınlık sayıldı."),
    "Tedarikci H/EPS-TAŞYÜNÜ GV CEPHE PANELİ_4 cm.DWG": C("Gizli vidalı cephe paneli, 40 mm", PAFTA, "ad",
                                                                K(SP, _CK, "Tedarikçi H", "EPS / Taşyünü GV Cephe Paneli", None, [40])),
    "Tedarikci H/PUR-PIR YARI SİNÜS CEPHE PANELİ.dwg": C("PUR / PIR yarı sinüs cephe paneli (P-04)", PAFTA, "yazi",
                                                               K(SP, _CK, "Tedarikçi H", "PUR / PIR Yarı Sinüs Cephe Paneli")),
    "Tedarikçi I Çatı-Cephe panel.dwg": C("Alüminyum sandviç çatı ve cephe kaplama detayı", DETAY, "yazi",
                                     K(SP, _CC, "Tedarikçi I", "Alüminyum Sandviç Çatı", None, [100]),
                                     K(SP, _CK, "Tedarikçi I", "Alüminyum Sandviç Cephe (GV)", None, [60])),
    "Tedarikci J/cephe_1030.dwg": C("Cephe paneli 1030 kesit", KESIT, "kontrol",
                                K(SP, _CK, "Tedarikçi J", "Cephe Paneli 1030"), ozet="Yalnız 1030 ölçüsü var; ürün adı dosya adından."),
    "Tedarikci J/Cephe-Sistemi-1000-Horizontal-Details.dwg": C("Cephe Sistemi 1000 yatay uygulama detayları", DETAY, "yazi",
                                                        K(SP, _CK, "Tedarikçi J", "Cephe Sistemi 1000", "Yatay")),
    "Tedarikci J/Cephe-Sistemi-1000-Vertical-Details.dwg": C("Cephe Sistemi 1000 dikey uygulama detayları", DETAY, "yazi",
                                                      K(SP, _CK, "Tedarikçi J", "Cephe Sistemi 1000", "Dikey")),
    "Tedarikci J/Cephe-EVO-Details-Horizontal-IMP-DWG.dwg": C("Cephe EVO yatay uygulama detayları", DETAY, "ad",
                                                            K(SP, _CK, "Tedarikçi J", "Cephe EVO", "Yatay")),
    "Tedarikci J/LAMBRI PANEL.dwg": C("Lambri panel", PAFTA, "kontrol",
                                       K(SP, "Soğuk Oda Panelleri", "Tedarikçi J", "Lambri Panel"),
                                       ozet="Paftada ürün açıklaması var. Alt kategori çıkarım."),

    # ---------- bağlantı elemanları ----------
    **{f"Tedarikci K Vida Cizimleri/{d}": C(f"VDA-12-5,5x{b}-R16", KESIT, "ad", K(BE, "Matkap Uçlu Vida", "Tedarikçi K", "VDA-12 (R16 rondelalı)", f"5,5 x {b}"))
       for d, b in (("VDA-12-5,5x35-R16.DWG", 35), ("VDA-12-5,5x50-R16.DWG", 50), ("VDA-12-5,5x65-R16.DWG", 65),
                    ("VDA-12-5,5x80-R16.DWG", 80), ("VDA-12-5,5x110-R16.DWG", 110), ("VDA-12-5,5x130-R16.DWG", 130))},
    "Tedarikci K Vida Cizimleri/VDA-12-5-5x35-R16.dwg": C("VDA-12-5,5x35-R16 (ikinci çizim)", KESIT, "ad",
                                                   K(BE, "Matkap Uçlu Vida", "Tedarikçi K", "VDA-12 (R16 rondelalı)", "5,5 x 35")),
    "Tedarikci K Vida Cizimleri/VDA-22-48x16-R14.dwg": C("VDA-22-4,8x16-R14", KESIT, "ad", K(BE, "Matkap Uçlu Vida", "Tedarikçi K", "VDA-22 (R14 rondelalı)", "4,8 x 16")),
    "Tedarikci K Vida Cizimleri/VDB-12-55x40-S16.dwg": C("VDB-12-5,5x40-S16", KESIT, "ad", K(BE, "Matkap Uçlu Vida", "Tedarikçi K", "VDB-12 (S16 rondelalı)", "5,5 x 40")),
    "Tedarikci K Vida Cizimleri/VDB-22P-5-5x25 S16-3.dwg": C("VDB-22P-5,5x25-S16", KESIT, "ad", K(BE, "Matkap Uçlu Vida", "Tedarikçi K", "VDB-22P (S16 rondelalı)", "5,5 x 25")),
    "Tedarikci K Vida Cizimleri/VDC-12-55x135-S16.dwg": C("VDC-12-5,5x135-S16", KESIT, "ad", K(BE, "Matkap Uçlu Vida", "Tedarikçi K", "VDC-12 (S16 rondelalı)", "5,5 x 135")),
    "Tedarikci K Vida Cizimleri/VDC-12-55x155-S16.dwg": C("VDC-12-5,5x155-S16", KESIT, "ad", K(BE, "Matkap Uçlu Vida", "Tedarikçi K", "VDC-12 (S16 rondelalı)", "5,5 x 155")),
    "Tedarikci K Vida Cizimleri/VDC-06-5-5x127-S16.dwg": C("VDC-06-5,5x127-S16", KESIT, "ad", K(BE, "Matkap Uçlu Vida", "Tedarikçi K", "VDC-06 (S16 rondelalı)", "5,5 x 127")),
    "Tedarikci L/VDL-58-5,5X31.dxf": C("VDL-58-5,5x31", PAFTA, "ad", K(BE, "Matkap Uçlu Vida", "Tedarikçi L", "VDL-58", "5,5 x 31")),
    "Tedarikci L/VDL-IR-4,8X180.dxf": C("VDL-IR-4,8x180", PAFTA, "ad", K(BE, "Matkap Uçlu Vida", "Tedarikçi L", "VDL-IR", "4,8 x 180")),
    "Tedarikci L/PUL-82X40_Sheet_1.dxf": C("PUL-82-82x40 baskı pulu", PAFTA, "ad", K(BE, "Pul / Rondela", "Tedarikçi L", "PUL-82", "82 x 40")),
    **{f"Civata_Somun/{d}": C(f"{m} cıvata, somun, pul", KESIT, "yazi", K(BE, "Cıvata Takımı", STD, "Metrik Cıvata Takımı", m))
       for d, m in (("M6_metric_bolts.dwg", "M6"), ("M8_metric_bolts.dwg", "M8"), ("M10_ metric_bolts.dwg", "M10"), ("M12_metric_bolts.dwg", "M12"),
                    ("M16_metric_bolts.dwg", "M16"), ("M20_metric_bolts.dwg", "M20"), ("M24_ metric_bolts.dwg", "M24"), ("M36_metric_bolts.dwg", "M36"))},
    "Civata_Somun/1 inc Yarım Civata.dwg": C('1" yarım dişli cıvata', KESIT, "ad", K(BE, "Cıvata Takımı", STD, "İnç Cıvata", '1" yarım dişli')),
    "Civata_Somun/BOLT1IN.DWG": C('1" cıvata başı', KESIT, "ad", K(BE, "Cıvata Takımı", STD, "İnç Cıvata", '1"')),
    **{f"Civata_Somun/ANC{d}E{y}.DWG": C(f'{o} ankraj cıvatası E{y}', KESIT, "ad", K(BE, "Ankraj Cıvatası", STD, "Bükümlü Ankraj Cıvatası", o, varyant="E" + y))
       for d, o in (("4-8", '1/2"'), ("5-8", '5/8"'), ("6-8", '3/4"'), ("7-8", '7/8"'), ("8-8", '1"'), ("128", '1 1/2"')) for y in "LR"},
    "Civata_Somun/Somunlar-1.dwg": C('İnç somun seti (1/4" – 1")', KESIT, "yazi", K(BE, "Somun", STD, "İnç Somun Seti")),
    "Civata_Somun/Somunlar-2.dwg": C("Somun ve diş seti", KESIT, "yazi", K(BE, "Somun", STD, "Somun ve Diş Seti"),
                                     mukerrer="Civata_Somun/nuts_threads.dwg"),
    "Civata_Somun/nuts_threads.dwg": C("Somun ve diş seti", KESIT, "yazi", K(BE, "Somun", STD, "Somun ve Diş Seti")),
    "Civata_Somun/Vida-1.DWG": C("Altı köşe başlı ağaç vidası", KESIT, "kontrol", K(BE, "Vida / Dübel", STD, "Ağaç Vidası")),
    "Civata_Somun/Vida-2.DWG": C("Altı köşe başlı ağaç vidası", KESIT, "kontrol", K(BE, "Vida / Dübel", STD, "Ağaç Vidası"),
                                 mukerrer="Civata_Somun/Vida-1.DWG"),
    "Civata_Somun/Çakma Dübel.DWG": C("Çakma dübel", KESIT, "ad", K(BE, "Vida / Dübel", STD, "Çakma Dübel")),

    # ---------- aksesuar ve diğer ----------
    "Tedarikci M/Suzgec.DXF": C("Tedarikçi M çatı süzgeci DN150", KESIT, "olcu", K(DG, "Çatı Drenajı", "Tedarikçi M", "Süzgeç", "DN150")),
    "Tedarikci N/Ozel Ankraj detay cizimi.dwg": C("Yaşam hattı özel ankraj detayı (ANK-100 / ANK-101)", DETAY, "yazi",
                                                                K(DG, "Yaşam Hattı", "Tedarikçi N", "Özel Ankraj Detayı")),
    "Tedarikci O/ISK-40 ISI YALITIMLI DUSEY CEPHE/ISK-40 Cephe Isiklik Detayi 2 - ısı yalıtımlı dikey 100.dwg": C(
        "ISK-40 cephe ışıklık detayı, ısı yalıtımlı dikey", DETAY, "yazi", K(DG, "Işıklık / Polikarbonat", "Tedarikçi O", "ISK-40 Cephe Işıklık")),
    "Tedarikci P/ASMA ISKELE.DWG": C("Asma merdiven, 2,40 ve 3,00 m modül (APRT-001)", PAFTA, "yazi",
                                                          K(DG, "Montaj Ekipmanı", "Tedarikçi P", "Asma İskele / Merdiven")),
}


# ---------- ürün ↔ AutoCAD (KARARLAR 15) ----------
# Kaynak: AS-BUILD FORMAT.dwg (Kişi A'nın formatı). kalinlik mm, None = varsayılan. formatta=False: formatta yok, 2024-26 çizimlerinden.
KATMANLAR = {
    "E_ÇATI PANELİ": {"renk": 6, "kalinlik": 0.30}, "E_CEPHE PANELİ": {"renk": 3, "kalinlik": 0.30},
    "E_TRAPEZ": {"renk": 150, "kalinlik": 0.30}, "E_MEMBRAN": {"renk": 50, "kalinlik": 0.30},
    "E_TASYUNU": {"renk": 52, "kalinlik": None, "cizgi": "BATTING"}, "E_PIR-PUR": {"renk": 60, "kalinlik": 0.30},
    "E_PROFİL": {"renk": 22, "kalinlik": 0.30},
    "E_KOMBİPANEL": {"renk": 6, "kalinlik": None, "formatta": False},
    "E_PIR": {"renk": 61, "kalinlik": None, "cizgi": "HIDDEN", "formatta": False},
    "E_KASET": {"renk": 70, "kalinlik": None, "formatta": False},
    "E_BLOK": {"renk": 8, "kalinlik": None}, "E_AKSESUAR BYL.": {"renk": 4, "kalinlik": 0.30}, "E_NOTE": {"renk": 40, "kalinlik": 0.20}, "E_YAZI": {"renk": 7, "kalinlik": None, "cizgi": "BATTING"},
}
# AutoCAD renk numarası → ekranda gösterilecek yaklaşık renk
ACI_RGB = {4: "#00ffff", 7: "#1d2330", 8: "#808080", 40: "#ffbf00", 3: "#00ff00", 6: "#ff00ff", 22: "#a52900", 50: "#ffff00", 52: "#a5a500", 60: "#bfff00", 61: "#7ca500", 70: "#7fff00", 150: "#007fff"}
_OLCULDU, _CIKARIM, _FORMAT = "Çizimlerden ölçüldü", "Çıkarım, kontrol edilmeli", "Formattan"
_MUHENDIS = "Mühendis onayı; sondaki numara örnek, kural değil"


def _kural(katmanlar, dayanak, etiket=None, etiket_dayanak=None, not_=None):
    liste = []
    for k in katmanlar:
        a = KATMANLAR[k]
        liste.append({"ad": k, "renk": a["renk"], "rgb": ACI_RGB[a["renk"]], "kalinlik": a["kalinlik"],
                      "cizgi": a.get("cizgi", "Continuous"), "formatta": a.get("formatta", True)})
    return {"katmanlar": liste, "dayanak": dayanak, "etiket": etiket, "etiket_dayanak": etiket_dayanak, "not": not_}


def autocad_kurali(alt, urun):
    """Ürünün AutoCAD karşılığı. Bilinmeyen için None: uydurma kural üretmez."""
    u = urun.replace("I", "ı").replace("İ", "i").lower()
    if alt.endswith("Detayları"):  # mimari detay: katman ayrımı çizgi şeklinden, ürüne göre değil
        return _kural(["E_BLOK", "E_TASYUNU", "E_AKSESUAR BYL.", "E_NOTE", "E_YAZI"], "Şekilden kaba ayrım", not_="Sac, taşıyıcı ve dolgu tek tek ayrılmadı; gri kalan çizgiler E_BLOK'ta.")
    if alt == "Metal Kiremit":
        return _kural(["E_TRAPEZ"], _CIKARIM, not_="Formatta metal kiremit katmanı yok; trapez varsayıldı, sorulacak.")
    if alt == "Anahtar Pafta":
        return _kural(["E_BLOK", "E_NOTE", "E_YAZI"], "Şekilden kaba ayrım", not_="Bina çizgisi E_BLOK, detay numaraları E_NOTE. Rakamlar PDF'te yazı değil çizgi.")
    if alt == "Bitiş Aksesuarları":
        return _kural(["E_AKSESUAR BYL."], _FORMAT, not_="PDF'te renk RAL olduğu için boyalı sayıldı. Galvaniz ise E_AKSESUAR GLV.")
    if alt == "Sünger":
        return _kural(["E_BLOK"], _CIKARIM, not_="Formatta sünger katmanı yok.")
    if alt == "Vida / Dübel" and urun in VIDALAR:
        return _kural(["E_BLOK"], _CIKARIM, not_="Formatta vida katmanı yok. Şematik, ölçeksiz.")
    if alt in ("Çatı Panelleri", "Cephe Panelleri", "Soğuk Oda Panelleri"):
        panel = "E_ÇATI PANELİ" if alt == "Çatı Panelleri" else "E_CEPHE PANELİ"
        if "kombi" in u:
            return _kural(["E_KOMBİPANEL", "E_TASYUNU", "E_PIR"], _OLCULDU, "KOMBİ-P", _OLCULDU,
                          "KOMBİ-P etiketli 6 dosyanın 5-6'sında üçü birlikte çizilmiş. E_KOMBİPANEL ve E_PIR formatta yok.")
        if "fibro" in u:
            return _kural([panel, "E_PIR-PUR", "E_MEMBRAN"], _CIKARIM, not_="Dolgu ve kaplama Tedarikçi A'dan; çizimde ölçülmedi.")
        if alt == "Soğuk Oda Panelleri":
            return _kural([panel, "E_PIR-PUR"], _CIKARIM, not_="Formatta soğuk oda paneli katmanı yok; cephe paneli varsayıldı.")
        pir = any(x in u for x in ("pir", "poliüretan", "pur", "alutherm"))
        tasyunu = any(x in u for x in ("mineral", "taşyünü", "sts"))
        if u == "mineral yün yalıtımlı cephe paneli":
            return _kural([panel, "E_TASYUNU"], _OLCULDU, "TY-CP", _MUHENDIS,
                          "TY-CP etiketli 19 dosyanın 18'inde E_CEPHE PANELİ, 16'sında E_TASYUNU var.")
        if u == "mineral yün yalıtımlı çatı paneli":
            return _kural([panel, "E_TASYUNU"], _FORMAT, "TY-ÇP", _MUHENDIS,
                          "ÇP çatı paneli, TY taş yünü. Baştaki kısaltma dolgu malzemesine göre değişir.")
        dolgu = ["E_PIR-PUR"] if pir else ["E_TASYUNU"] if tasyunu else []
        ek = "ÇP" if alt == "Çatı Panelleri" else "CP"
        return _kural([panel] + dolgu, _FORMAT if dolgu else _CIKARIM, f"<dolgu>-{ek}" if dolgu else None, _MUHENDIS if dolgu else None,
                      "Baştaki kısaltma dolgu malzemesine göre değişir; bu dolgunun kısaltması çizimde doğrulanmadı." if dolgu else "Dolgu bu üründe belirlenemedi.")
    if alt in ("Çatı Trapezi", "Cephe Trapezi"):
        return _kural(["E_TRAPEZ"], _FORMAT)
    if alt == "Kompozit Döşeme (Deck)":
        return _kural(["E_TRAPEZ"], _CIKARIM, not_="Formatta deck katmanı yok.")
    if alt == "Taşıyıcı Profiller":
        if "kaset" in u:
            return _kural(["E_KASET"], _OLCULDU, not_="Mühendis kararı: E_KASET ayrı katman.")
        return _kural(["E_PROFİL"], _CIKARIM)
    return None


# ---------- Tedarikçi A kataloğu PDF (tedarikci-a-katalogu.pdf) ----------
PDF_SAYFA = {
    "Mineral Yün Yalıtımlı Çatı Paneli": [10, 11], "Mineral Yün Yalıtımlı Cephe Paneli": [12, 13], "Mineral Yün Yalıtımlı Sinüs Cephe Paneli": [14, 15],
    "Mineral Yün Yalıtımlı Akustik Cephe Paneli": [16, 17], "Poliüretan/PIR Yalıtımlı Çatı Paneli": [18, 19, 20, 21], "Poliüretan/PIR Yalıtımlı Cephe Paneli": [22, 23],
    "Kombi Panel": [24, 25], "Fibro Panel": [26, 27], "Soğuk Depo Paneli": [28, 29],
    "TRC-105 Çatı Trapezi": [32, 33], "TRC-90 Çatı Trapezi": [32, 33], "TRC-94 Çatı Trapezi": [32, 33], "TRC-100 Çatı Trapezi": [32, 34],
    "TRC-27 Çatı Trapezi": [32, 34], "TRC-101 Çatı Trapezi": [32, 34], "PRF-100": [32, 35], "TRD-90 Cephe Trapezi": [36, 37], "TRD-99 Cephe Trapezi": [36, 37],
    "TRD-15 Parapet İç Kaplama": [36], "LMB Serisi": [39], "SNS-90 Sinüs Cephe Trapezi": [38], "Kaset Sistem Profili": [40, 41, 42],
}


PDF_SAYFA["Metal Kiremit"] = [43]
PDF_SAYFA.update({a: [44] for a in AKSESUARLAR})
PDF_SAYFA.update({a: [45] for a in SUNGERLER + VIDALAR})


def pdf_detay_anahtari(alt, urun):
    """Ürünün mimari detaylarını PDF'te hangi kelime bulur? Bilinmeyen için None."""
    for ad, anahtar in (("Kombi", "KOMBİ"), ("Fibro", "FİBRO"), ("PRF-100", "PRF-100"), ("Kaset", "KASET")):
        if ad in urun:
            return anahtar
    return {"Çatı Trapezi": "TRAPEZ", "Cephe Trapezi": "TRAPEZ", "Çatı Panelleri": "ÇATI PANELİ", "Cephe Panelleri": "CEPHE PANELİ"}.get(alt)
