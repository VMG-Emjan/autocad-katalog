"""Katalog sihirbazının mantığı: sıradaki soru, seçenekler, seçim → çizim eşleştirme, atama, öğrenme.

Kurallar KARARLAR.md'de. Asıl çizim dosyalarına yazmaz; kullanıcı verisi yalnız veri/ altında.
"""
import json
import os
import re
import threading
import unicodedata
from decimal import Decimal, InvalidOperation
from pathlib import Path

KOK = Path(__file__).resolve().parent
AGAC = ("kategori", "alt_kategori", "marka", "urun")
ALANLAR = [
    ("kategori", "Kategori?", ""), ("alt_kategori", "Alt kategori?", ""), ("marka", "Marka?", ""), ("urun", "Ürün?", ""),
    ("tip", "Tip?", ""), ("kalinlik", "Yalıtım kalınlığı?", "mm"), ("desen", "Yüzey deseni?", ""), ("varyant", "Varyant?", ""),
]
ETIKET = {"kategori": "Kategori", "alt_kategori": "Alt kategori", "marka": "Marka", "urun": "Ürün", "tip": "Tip",
          "kalinlik": "Kalınlık", "desen": "Desen", "varyant": "Varyant"}
DAYANAK_SIRA = {"yazi": 0, "olcu": 1, "ad": 2, "kontrol": 3, "pdf": 4}
_SAYI = re.compile(r"^\s*-?\d+([.,]\d+)?\s*$")
_TR = str.maketrans({"I": "ı", "İ": "i"})
_kilit = threading.Lock()
REFERANS_PROJE = KOK / "Referans Projeler"  # hazır olunca ürün adıyla buraya konur: <ürün adı>.dwg
OLCULU = {"Sandviç Paneller", "Trapezler"}  # en ve boy sorulan, referans proje beklenen ürünler; diğerleri çizim olduğu gibi kopyalanır


def norm(v):
    """Karşılaştırma anahtarı: '80' = '80,0' = '80.0'; metinde TR küçük harf, tek boşluk."""
    s = str(v).strip()
    if _SAYI.match(s):
        try:
            return "#" + format(Decimal(s.replace(",", ".")).normalize(), "f")
        except InvalidOperation:
            pass
    return re.sub(r"\s+", " ", s.translate(_TR).lower())


def ayni(a, b):
    return norm(a) == norm(b)


class Depo:
    def __init__(self, veri_klasoru=None):
        self.veri = Path(veri_klasoru or os.environ.get("KATALOG_VERI") or KOK / "veri")
        self.veri.mkdir(parents=True, exist_ok=True)
        k = json.loads((KOK / "uretilen" / "katalog.json").read_text(encoding="utf-8"))
        self.urunler, self.sorunlar = k["urunler"], k["sorunlar"]
        self.tum_cizimler = k["cizimler"]
        self.cizim = {c["id"]: c for c in self.tum_cizimler}
        # mükerrer çizim katalogda görünür ama eşleşmeye girmez; hatalı çizim de
        self.cizimler = [c for c in self.tum_cizimler if not c.get("mukerrer_id") and not c.get("hata")]

    def _oku(self, ad, bos):
        p = self.veri / ad
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else bos

    def _yaz(self, ad, veri):
        p = self.veri / ad
        gecici = p.with_suffix(".tmp")
        gecici.write_text(json.dumps(veri, ensure_ascii=False, indent=1), encoding="utf-8")
        gecici.replace(p)

    def atamalar(self):
        return self._oku("atamalar.json", [])

    def ogrenilen(self):
        return self._oku("ogrenilen.json", {})


# ---------- ağaç ----------

def uygun_urunler(depo, c):
    return [u for u in depo.urunler if all(a not in c or ayni(u[a], c[a]) for a in AGAC)]


def _urun_degerleri(u, alan):
    if alan in AGAC:
        return [u[alan]]
    if alan == "tip":
        return [t["ad"] for t in u["tipler"]]
    if alan == "kalinlik":
        return [str(v) for v in u["kalinliklar"]]
    return u["desenler"] if alan == "desen" else u["varyantlar"]


def _kapsam(alan, c):
    onceki = [a for a, _, _ in ALANLAR if a in AGAC and a != alan and a in c]
    return alan + "|" + "|".join(norm(c[a]) for a in onceki)


def _sira(alan, degerler):
    tekil, gorulen = [], set()
    for v in degerler:
        if norm(v) not in gorulen:
            gorulen.add(norm(v))
            tekil.append(v)
    if alan == "kalinlik":
        return sorted(tekil, key=lambda v: float(str(v).replace(",", ".")) if _SAYI.match(str(v)) else 1e9)
    return tekil


def secenekler(depo, alan, c):
    """Bu alanın seçenekleri: ürün değerleri, sonra öğrenilen serbest değerler ve atamalardaki değerler."""
    onceki = {a: v for a, v in c.items() if a != alan}
    degerler = [v for u in uygun_urunler(depo, onceki) for v in _urun_degerleri(u, alan)]
    degerler += depo.ogrenilen().get(_kapsam(alan, onceki), [])
    for atama in depo.atamalar():
        ac = atama["cevaplar"]
        if alan in ac and all(a not in ac or ayni(ac[a], v) for a, v in onceki.items()):
            degerler.append(ac[alan])
    sonuc = []
    for v in _sira(alan, degerler):
        bulunan = eslestir(depo, {**onceki, alan: v})
        sonuc.append({"deger": v, "cizim": len(bulunan["birebir"]), "referans": len(bulunan["referans"]),
                      "ornek": bulunan["birebir"][0]["id"] if bulunan["birebir"] else bulunan["referans"][0]["id"] if bulunan["referans"] else None})
    return sonuc


def adim(depo, cevaplar):
    """Sıradaki soru ya da sonuç. Tek seçenekli alan sorulmaz, kendiliğinden dolar (`otomatik`)."""
    gecerli, otomatik = {}, []
    for alan, soru, birim in ALANLAR:
        if cevaplar.get(alan) not in (None, ""):
            gecerli[alan] = cevaplar[alan]
            continue
        sec = secenekler(depo, alan, gecerli)
        if not sec:
            continue
        if len(sec) == 1:
            gecerli[alan] = sec[0]["deger"]
            otomatik.append(alan)
            continue
        return {"bitti": False, "alan": alan, "soru": soru, "birim": birim, "secenekler": sec, "cevaplar": gecerli,
                "otomatik": otomatik, "iz": _iz(gecerli, otomatik)}
    return {"bitti": True, "cevaplar": gecerli, "otomatik": otomatik, "iz": _iz(gecerli, otomatik), "sonuc": sonuc(depo, gecerli)}


def _iz(c, otomatik):
    return [{"alan": a, "etiket": ETIKET[a], "deger": c[a], "otomatik": a in otomatik} for a, _, _ in ALANLAR if a in c]


# ---------- referans proje ----------

def referans_proje_adi(urun):
    """Dosya adında olamayan karakter tireye döner (Poliüretan/PIR ...)."""
    return re.sub(r'[\\/:*?"<>|]+', "-", str(urun)).strip() + ".dwg"


def referans_proje(urun):
    """{'ad': beklenen dosya adı, 'var': bool}. Unicode biçim farkı (Mac'ten gelen dosya) adı bozmasın diye klasör taranır."""
    ad = referans_proje_adi(urun)
    bulunan = None
    if REFERANS_PROJE.is_dir():
        hedef = unicodedata.normalize("NFC", ad).casefold()
        bulunan = next((p for p in REFERANS_PROJE.iterdir() if p.is_file() and unicodedata.normalize("NFC", p.name).casefold() == hedef), None)
    return {"ad": ad, "var": bool(bulunan), "_yol": bulunan}


# ---------- eşleşme ----------

def _kayit_agacta(r, c):
    return all(a not in c or ayni(r[a], c[a]) for a in AGAC)


def _araliktan_metin(kalinliklar):
    return " / ".join(str(v) for v in kalinliklar) + " mm"


def _kayit_fark(r, c):
    """Ağaç ve tip tutan kaydın seçimden farkı: kalınlık, desen. Boş liste = birebir.
    Çizimde değer belirtilmemişse fark sayılmaz (Tedarikçi H EPS gibi)."""
    fark = []
    if "kalinlik" in c and r["kalinliklar"] and not any(ayni(v, c["kalinlik"]) for v in r["kalinliklar"]):
        fark.append(f"Çizim {_araliktan_metin(r['kalinliklar'])}, seçim {c['kalinlik']} mm")
    if "desen" in c and r["desen"] and not ayni(r["desen"], c["desen"]):
        fark.append(f"Çizim deseni {r['desen']}, seçim {c['desen']}")
    return fark


def _sirala(depo, liste, c):
    def anahtar(b):
        d = depo.cizim[b["id"]]
        tek = 0 if ("kalinlik" in c and any(len(r["kalinliklar"]) == 1 and ayni(r["kalinliklar"][0], c["kalinlik"]) for r in d["kayitlar"])) else 1
        return (0 if b.get("atama") else 1, tek, DAYANAK_SIRA.get(d["dayanak"], 9), d["baslik"])
    return sorted(liste, key=anahtar)


def _tip_bilgisi(depo, c):
    for u in uygun_urunler(depo, c):
        for t in u["tipler"]:
            if "tip" in c and ayni(t["ad"], c["tip"]):
                return u, t
    return None, None


def referans_mi(d):
    """Katalog görselinden çıkarılmış kesit: teknik çizim değil, baz alınmaz (KARARLAR 24). Ölçeksiz şablonlar bunun dışında."""
    p = d.get("pdften")
    return bool(p) and not p.get("detay") and not p.get("sablon")


def eslestir(depo, c):
    birebir, uyarlama, referans, gorulen = [], [], [], set()
    for atama in depo.atamalar():
        ac = atama["cevaplar"]
        if atama["cizim_id"] in depo.cizim and all(a not in c or a not in ac or ayni(ac[a], c[a]) for a in ALAN_ADLARI):
            if all(a in c for a in ac) or len(c) < len(ac):
                if atama["cizim_id"] not in gorulen:
                    gorulen.add(atama["cizim_id"])
                    birebir.append({"id": atama["cizim_id"], "atama": True, "neden": "Bu seçime elle atandı."})
    for d in depo.cizimler:
        if d["id"] in gorulen:
            continue
        en_iyi = None
        for r in d["kayitlar"]:
            if not _kayit_agacta(r, c):
                continue
            if "tip" in c and r["tip"] and not ayni(r["tip"], c["tip"]):
                continue
            if "varyant" in c and r["varyant"] and not ayni(r["varyant"], c["varyant"]):
                continue
            fark = _kayit_fark(r, c)
            if en_iyi is None or len(fark) < len(en_iyi):
                en_iyi = fark
        if en_iyi is None:
            continue
        gorulen.add(d["id"])
        if referans_mi(d):
            referans.append({"id": d["id"]})  # "baz alınmaz" uyarısı özetin başında ve durum şeridinde
        elif en_iyi:
            uyarlama.append({"id": d["id"], "neden": "; ".join(en_iyi)})
        else:
            birebir.append({"id": d["id"]})
    return {"birebir": _sirala(depo, birebir, c), "uyarlama": _sirala(depo, uyarlama, c), "referans": _sirala(depo, referans, c)}


def benzerler(depo, c):
    """Birebir ve uyarlama yoksa: (a) aynı ürünün başka tipi, (b) aynı markada aynı profil ölçüsü olan başka ürün."""
    sonuc, gorulen = [], set()
    if not all(a in c for a in AGAC):
        return sonuc
    gercek = [d for d in depo.cizimler if not referans_mi(d)]
    for d in gercek:
        for r in d["kayitlar"]:
            if _kayit_agacta(r, c) and d["id"] not in gorulen and "tip" in c and r["tip"]:
                gorulen.add(d["id"])
                sonuc.append({"id": d["id"], "neden": f"Aynı ürünün başka tipi: {r['tip']}"})
    u, t = _tip_bilgisi(depo, c)
    if t and t["faydali"]:
        for u2 in depo.urunler:
            if u2 is u or u2["marka"] != u["marka"] or u2["kategori"] != u["kategori"]:
                continue
            if u["kategori"] == "Sandviç Paneller" and u2["alt_kategori"] != u["alt_kategori"]:
                continue  # çatı paneli ile cephe panelinin birleşimi farklı
            for t2 in u2["tipler"]:
                if (t2["faydali"], t2["hadve_y"], t2["hadve_n"]) != (t["faydali"], t["hadve_y"], t["hadve_n"]):
                    continue
                for d in gercek:
                    if d["id"] in gorulen:
                        continue
                    if any(ayni(r["urun"], u2["urun"]) and (not r["tip"] or ayni(r["tip"], t2["ad"])) for r in d["kayitlar"]):
                        gorulen.add(d["id"])
                        sonuc.append({"id": d["id"], "neden": f"Aynı profil ölçüsü, farklı ürün: {u2['urun']}"})
    return _sirala(depo, sonuc, c)


def sonuc(depo, c):
    b = eslestir(depo, c)
    benzer = [] if b["birebir"] or b["uyarlama"] else benzerler(depo, c)
    durum = "birebir" if b["birebir"] else "uyarlama" if b["uyarlama"] else "referans" if b["referans"] else "benzer" if benzer else "yok"
    urun = next((u for u in uygun_urunler(depo, c) if all(a in c for a in AGAC)), None)
    _, tip = _tip_bilgisi(depo, c)
    uyarlama = [] if b["birebir"] else b["uyarlama"]  # birebir varken 80 mm seçimine 100 mm çizimi önerilmez
    return {"durum": durum, "birebir": [_kart(depo, x) for x in b["birebir"]], "uyarlama": [_kart(depo, x) for x in uyarlama],
            "benzer": [_kart(depo, x) for x in benzer], "referans": [] if b["birebir"] else [_kart(depo, x) for x in b["referans"]], "tip": tip, "site": (urun or {}).get("site"), "urun": (urun or {}).get("urun"), "autocad": (urun or {}).get("autocad"), "pdf": (urun or {}).get("pdf"),
            "referans_proje": {a: v for a, v in referans_proje(urun["urun"]).items() if a != "_yol"} if urun and urun["kategori"] in OLCULU else None}


def _kart(depo, x):
    return {**kart(depo.cizim[x["id"]]), "neden": x.get("neden"), "atama": bool(x.get("atama"))}


def kart(d):
    """Ekrana giden çizim bilgisi (arama metni ve yerel iç alanlar hariç)."""
    return {a: d.get(a) for a in ("id", "ad", "yol", "baslik", "tur", "dayanak", "ozet", "olculer", "yazilar", "kayitlar", "boyut",
                                  "genislik", "yukseklik", "kaynak_alan", "mukerrer_id", "hata", "cevrim", "pdften")}


ALAN_ADLARI = [a for a, _, _ in ALANLAR]


# ---------- öğrenme ve atama ----------

def serbest_kaydet(depo, alan, deger, c):
    """Listede olmayan değer: bir sonraki sihirbazda seçeneklerde çıkar (aynı değer iki kez yazılmaz)."""
    if alan not in ALAN_ADLARI:
        raise ValueError("Bilinmeyen alan")
    deger = re.sub(r"\s+", " ", str(deger)).strip()
    if not deger:
        raise ValueError("Değer boş")
    if alan == "kalinlik" and not _SAYI.match(deger):
        raise ValueError("Kalınlık sayı olmalı")
    with _kilit:
        o = depo.ogrenilen()
        liste = o.setdefault(_kapsam(alan, c), [])
        if not any(ayni(v, deger) for v in liste) and not any(ayni(s["deger"], deger) for s in secenekler(depo, alan, c)):
            liste.append(deger)
            depo._yaz("ogrenilen.json", o)
    return deger


def ata(depo, cevaplar, cizim_id):
    if cizim_id not in depo.cizim:
        raise ValueError("Bilinmeyen çizim")
    c = {a: cevaplar[a] for a in ALAN_ADLARI if cevaplar.get(a) not in (None, "")}
    if not c:
        raise ValueError("Seçim boş")
    with _kilit:
        liste = depo.atamalar()
        if not any(x["cizim_id"] == cizim_id and _ayni_secim(x["cevaplar"], c) for x in liste):
            liste.append({"cevaplar": c, "cizim_id": cizim_id})
            depo._yaz("atamalar.json", liste)


def ata_kaldir(depo, cevaplar, cizim_id):
    c = {a: cevaplar[a] for a in ALAN_ADLARI if cevaplar.get(a) not in (None, "")}
    with _kilit:
        liste = depo.atamalar()
        yeni = [x for x in liste if not (x["cizim_id"] == cizim_id and _ayni_secim(x["cevaplar"], c))]
        depo._yaz("atamalar.json", yeni)
    return len(liste) - len(yeni)


def _ayni_secim(a, b):
    return set(a) == set(b) and all(ayni(a[k], b[k]) for k in a)


# ---------- katalog ve kapsam ----------

def katalog(depo):
    kural = {(u["marka"], u["urun"]): u.get("autocad") for u in depo.urunler}
    return {"cizimler": [{**kart(d), "autocad": kural.get((d["kayitlar"][0]["marka"], d["kayitlar"][0]["urun"])), "kategori": d["kayitlar"][0]["kategori"], "alt_kategori": d["kayitlar"][0]["alt_kategori"],
                          "marka": d["kayitlar"][0]["marka"], "arama": norm(d["arama"])} for d in depo.tum_cizimler],
            "sorunlar": depo.sorunlar}


def kapsam(depo):
    """Tedarikçi A ürün ve tiplerinde hangi seçimin çizimi var, hangisinin yok."""
    satirlar = []
    for u in depo.urunler:
        if not u["tedarikci"]:
            continue
        ref = referans_proje(u["urun"])
        for t in u["tipler"]:
            c = {a: u[a] for a in AGAC}
            c["tip"] = t["ad"]
            desenler = u["desenler"] or [None]
            for desen in desenler:
                c2 = {**c, **({"desen": desen} if desen else {})}
                b = eslestir(depo, c2)
                olan, eksik = [], []
                for k in u["kalinliklar"]:
                    (olan if eslestir(depo, {**c2, "kalinlik": str(k)})["birebir"] else eksik).append(k)
                durum = "yok" if not b["birebir"] and not b["uyarlama"] else "kismi" if eksik else "tam"
                if b["birebir"] and all(depo.cizim[x["id"]].get("pdften") for x in b["birebir"]):
                    durum = "pdf"  # gerçek DWG yok, katalogdan çıkarılmış ölçeksiz şablon
                elif durum == "yok" and b["referans"]:
                    durum = "referans"  # teknik çizim değil, gerçek DWG istenecek
                satirlar.append({"kategori": u["kategori"], "alt_kategori": u["alt_kategori"], "urun": u["urun"], "tip": t["ad"],
                                 "desen": desen, "cizim": len(b["birebir"]), "kalinlik_olan": olan, "kalinlik_eksik": eksik, "durum": durum,
                                 "url": (u.get("site") or {}).get("url"), "cevaplar": {**c2, "marka": u["marka"]},
                                 "referans_proje": ref["var"] if u["kategori"] in OLCULU else None, "referans_proje_ad": ref["ad"]})
    return satirlar
