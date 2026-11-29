"""envanter.json (çizimlerden okunan) + tanimlar.py (elle) + tedarikci.json (site) → uretilen/katalog.json

python -X utf8 katalog_kur.py
Tanımı olmayan yeni çizim düşmez: "Sınıflandırılmamış" altında görünür, tanimlar.py'ye eklenene kadar orada kalır.
Sorunlar (dosyası olmayan tanım, tutmayan mükerrer işareti) ekrana ve katalog.json → sorunlar'a yazılır.
"""
import json
import unicodedata
from pathlib import Path

from tanimlar import CIZIMLER, PDF_SAYFA, PDF_YAYINDA_DEGIL, TEDARIKCI, TEDARIKCI_URUNLER, autocad_kurali, pdf_detay_anahtari

KOK = Path(__file__).resolve().parent
URETILEN = KOK / "uretilen"
YENI = "Sınıflandırılmamış"


def nfc(s):
    return unicodedata.normalize("NFC", s)


def koprulu(p):
    k = (p.get("birlesme") or {}).get("kopruler") or []
    if not k:
        return ""
    return f"; PDF'te çizgi olmayan {len(k)} boşluk düz köprüyle kapatıldı, en büyüğü {str(k[0]).replace('.', ',')} mm"


def kur():
    envanter = json.loads((URETILEN / "envanter.json").read_text(encoding="utf-8"))
    tedarikci_yolu = URETILEN / "tedarikci.json"
    site = json.loads(tedarikci_yolu.read_text(encoding="utf-8")) if tedarikci_yolu.exists() else {}
    tanim = {nfc(k): v for k, v in CIZIMLER.items()}
    yollar = {k["yol"]: k for k in envanter}
    sorunlar = [f"Tanımı var, dosyası yok: {y}" for y in tanim if y not in yollar]

    cizimler = []
    for k in envanter:
        t = tanim.get(k["yol"])
        if not t:
            parca = k["yol"].split("/")
            t = {"baslik": k["ad"], "tur": "Tanımsız", "dayanak": "kontrol", "ozet": "tanimlar.py'de tanımı yok.", "mukerrer": None,
                 "kayitlar": [{"kategori": YENI, "alt_kategori": "Yeni eklenen", "marka": parca[0] if len(parca) > 1 else "Klasörsüz",
                               "urun": k["ad"], "tip": None, "kalinliklar": [], "desen": None, "varyant": None}]}
            sorunlar.append(f"Tanımsız çizim: {k['yol']}")
        mukerrer = None
        if t.get("mukerrer"):
            asil = yollar.get(nfc(t["mukerrer"]))
            if asil and asil.get("parmak_izi") == k.get("parmak_izi"):
                mukerrer = asil["id"]
            else:
                sorunlar.append(f"Mükerrer işareti tutmuyor: {k['yol']}")
        arama = " ".join([k["yol"], t["baslik"], t.get("ozet") or "", *k.get("yazilar", []),
                          *[str(v) for r in t["kayitlar"] for v in r.values() if isinstance(v, str)]])
        cizimler.append({**k, "baslik": t["baslik"], "tur": t["tur"], "dayanak": t["dayanak"], "ozet": t.get("ozet"),
                         "kayitlar": t["kayitlar"], "mukerrer_id": mukerrer, "arama": arama})

    pdften_yolu = URETILEN / "pdften.json"
    pdften = json.loads(pdften_yolu.read_text(encoding="utf-8")) if pdften_yolu.exists() else {"urunler": [], "dogruluk": []}
    for p in pdften["urunler"]:
        if p.get("durum") != "gecti" or not p.get("id") or p["ad"] in PDF_YAYINDA_DEGIL:
            continue
        dosya = URETILEN / "cevrilmis" / f"{p['id']}.dwg"
        kat = "E_PROFİL" if p["alt"] == "Taşıyıcı Profiller" else "E_TRAPEZ"
        panel = p.get("tur") == "panel"
        ince = p.get("tur") == "ince"
        if ince:
            kat = next(iter(p["dagilim"]))
        baslik = f"{p['ad']} kesiti (Tedarikçi A kataloğu s. {p['sayfa']})"
        if panel:
            sinama = (f"Hadve ölçülen {str(p['hadve_olcum']).replace('.', ',')}, Tedarikçi A {p['hadve']} mm; nervür adımı ölçülen {p['tekrar']['kayma_mm']}, PDF'te {round(p['adim'])} mm." if p.get("hadve")
                      else "Bu üründe hadve yok, desen var: yalnız genişlik ve yüzey düzgünlüğü sınandı, desen sınanmadı.")
        ozet = (f"Katalog görselinden çıkarılmış referans: teknik çizim değil, baz alınmaz. Faydalı {p['faydali']} mm ölçü çizgisinden, hadve {p['hadve']} mm Tedarikçi A değerine oturtuldu "
                f"(ölçülen {str(p['hadve_olcum']).replace('.', ',')}). Tekrar adımı {(p.get('tekrar') or {}).get('kayma_mm')} mm, PDF'te {p.get('adim')} mm.")
        if ince:
            ozet = (f"Katalog görselinden çıkarılmış referans: teknik çizim değil, baz alınmaz. Parçalar tek kapalı çizgide birleştirildi (%{p['kapsama']} kapsama){koprulu(p)}. Faydalı {p['faydali']} mm ölçü çizgisinden. "
                    + (f"Hadve {p['hadve']} mm PDF ölçüsüne oturtuldu (ölçülen {str(p['hadve_olcum']).replace('.', ',')}). " if p.get("hadve_oturt") else f"Yükseklik {str(p['hadve_olcum']).replace('.', ',')} mm; Tedarikçi A'da hadve değeri yok, zayıf sınama. ")
                    + (p.get("not") or ""))
        if panel:
            ozet = f"Katalog görselinden çıkarılmış referans: teknik çizim değil, baz alınmaz. Kalınlık ölçüsü X, çizimde {p['kalinlik_cizim']} mm. Faydalı {p['faydali']} mm ölçü çizgisinden. {sinama}"
        cizimler.append({"id": p["id"], "ad": f"{p['ad'].replace('/', '-')} (PDF s.{p['sayfa']}).dwg", "yol": f"Tedarikçi A kataloğu PDF, sayfa {p['sayfa']}", "md5": "", "boyut": dosya.stat().st_size if dosya.exists() else 0,
                         "yazilar": [], "olculer": [str(v) for v in (p["faydali"], p["hadve"]) if v], "baslik": baslik, "tur": "Referans (PDF'ten)", "dayanak": "pdf", "ozet": ozet,
                         "kayitlar": [{"kategori": p.get("kategori", "Trapezler"), "alt_kategori": p["alt"], "marka": TEDARIKCI, "urun": p["urun"], "tip": p["tip"], "kalinliklar": p.get("kalinliklar", []), "desen": p.get("desen"), "varyant": None}],
                         "mukerrer_id": None, "arama": f"{baslik} {p['urun']} {p['tip']} pdf katalog",
                         "pdften": {"sayfa": p["sayfa"], "hadve_olcum": p["hadve_olcum"], "adim_olcum": (p.get("tekrar") or {}).get("kayma_mm"), "adim": p.get("adim")},
                         "cevrim": {"durum": "tamam", "dagilim": p.get("dagilim") or {kat: 1, "E_DIMAN": 2, "E_YAZI": 1}, "belirsiz": 0, "nesne": 4, "fark": 0}})
    detay_yolu = URETILEN / "pdf_detay.json"
    detaylar_dwg = json.loads(detay_yolu.read_text(encoding="utf-8")) if detay_yolu.exists() else []
    for x in detaylar_dwg:
        if x["durum"] != "gecti":
            sorunlar.append(f"PDF detayı {x['no']} yayımlanmadı: {x.get('neden', '')[:80]}")
            continue
        ad = f"Detay {x['no']} - {x['baslik'].title().replace('İ', 'İ')}"
        cizimler.append({"id": x["id"], "ad": f"Detay {x['no']} (PDF s.{x['sayfa']}).dwg", "yol": f"Tedarikçi A kataloğu PDF, sayfa {x['sayfa']}", "md5": "", "boyut": x.get("boyut", 0), "yazilar": [], "olculer": [],
                         "baslik": f"Detay {x['no']}: {x['baslik']}", "tur": "Mimari detay", "dayanak": "pdf",
                         "ozet": f"Katalogdan çıkarıldı. PDF'in kendi notu: ölçeksizdir; şablon olarak kullan, ölçü alma. Katmanlar çizgi şeklinden kaba ayrıldı. PDF çizgilerinin %{round(x['kapsama'])}'i DWG'de var.",
                         "kayitlar": [{"kategori": "Mimari Detaylar", "alt_kategori": x["grup"], "marka": TEDARIKCI, "urun": f"Detay {x['no']} - {x['baslik']}", "tip": None, "kalinliklar": [], "desen": None, "varyant": None}],
                         "mukerrer_id": None, "arama": f"detay {x['no']} {x['baslik']} {x['grup']} mimari", "pdften": {"sayfa": x["sayfa"], "detay": True},
                         "cevrim": {"durum": "tamam", "dagilim": x["dagilim"], "belirsiz": 0, "nesne": x.get("nesne"), "fark": 0, "kaba": True}})
    aks_yolu = URETILEN / "pdf_aksesuar.json"
    for x in (json.loads(aks_yolu.read_text(encoding="utf-8")) if aks_yolu.exists() else []):
        if x["durum"] != "gecti":
            sorunlar.append(f"PDF s.{x['sayfa']} {x['ad']} yayımlanmadı: {x.get('neden', '')[:80]}")
            continue
        g, ad = x["grup"], x["ad"]
        olculer, sablon = [], g in ("vida", "anahtar")
        if g == "aksesuar":
            tur, baslik = "Referans (PDF'ten)", f"{ad} kesiti (Tedarikçi A kataloğu)"
            ozet = f"Katalog görselinden çıkarılmış referans: teknik çizim değil, baz alınmaz. Tablodan: açılım {x['acilim']} mm, sac {x['kalinlik']} mm. Ölçek açılımdan: çizgi boyu açılıma eşitlendi, bükümlerin oranı kataloğun krokisinden."
            if "-" in x["acilim"]:
                ozet += f" Tablo aralık verdiği için çizim {x['cizilen_acilim']} mm açılımla kuruldu."
            olculer = [str(round(x["cizilen_acilim"]))]
        elif g == "sunger":
            tur, baslik = "Referans (PDF'ten)", f"{ad} profili (Tedarikçi A kataloğu)"
            ozet = (f"Katalog görselinden çıkarılmış referans: teknik çizim değil, baz alınmaz. PDF ölçü vermiyor: 1000 mm panel genişliği varsayıldı, 4 tekrar 250 mm adıma oturuyor (ölçülen {', '.join(str(v).replace('.', ',') for v in x['adimlar'])}). "
                    f"Yükseklik {str(x['yukseklik']).replace('.', ',')} mm çıktı, doğrulanmadı.")
            olculer = ["1000", "250"]
        elif g == "vida":
            tur, baslik = "Şematik simge", f"{ad} simgesi (Tedarikçi A kataloğu)"
            ozet = f"Katalogdaki küçük simgeden çıkarıldı; şematik ve ölçeksiz, ölçü alma. Tablodan: çap {x['cap']} mm, boy {x['boy']} mm."
        else:
            tur, baslik = "Anahtar pafta", "Anahtar pafta: detayların binadaki yeri (Tedarikçi A kataloğu)"
            ozet = "Katalogdan çıkarıldı. PDF'in kendi notu: ölçeksizdir. Çizimdeki rakamlar Mimari Detaylar'daki detay numaralarıdır; rakamlar yazı değil çizgi olarak taşındı."
        cizimler.append({"id": x["id"], "ad": f"{ad} (PDF s.{x['sayfa']}).dwg", "yol": f"Tedarikçi A kataloğu PDF, sayfa {x['sayfa']}", "md5": "", "boyut": x.get("boyut", 0), "yazilar": [], "olculer": olculer,
                         "baslik": baslik, "tur": tur, "dayanak": "pdf", "ozet": ozet,
                         "kayitlar": [{"kategori": x["kat"], "alt_kategori": x["alt"], "marka": TEDARIKCI, "urun": ad, "tip": None if g == "anahtar" else ad, "kalinliklar": [], "desen": None, "varyant": None}],
                         "mukerrer_id": None, "arama": f"{baslik} {ad} {x['alt']} pdf katalog", "pdften": {"sayfa": x["sayfa"], **({"sablon": True} if sablon else {})},
                         "cevrim": {"durum": "tamam", "dagilim": x["dagilim"], "belirsiz": 0, "nesne": sum(x["dagilim"].values()), "fark": 0, "kaba": g == "anahtar"}})
    detay_id = {x["sayfa"]: x["id"] for x in detaylar_dwg if x["durum"] == "gecti"}
    tedarikci_ad = {u["urun"] for u in TEDARIKCI_URUNLER}
    urunler = []
    for u in TEDARIKCI_URUNLER:
        urunler.append({"kategori": u["kat"], "alt_kategori": u["alt"], "marka": TEDARIKCI, "urun": u["urun"],
                        "tipler": u["tipler"], "kalinliklar": u.get("kalinliklar", []), "desenler": u.get("desenler", []),
                        "varyantlar": [], "site": site.get(u["sayfa"]), "tedarikci": True})
    # Tedarikçi A dışı ürünler çizimlerden türer: kataloğu olmayan markada soru ancak çizimde olan değerlerden çıkar
    dizin = {}
    for c in cizimler:
        for r in c["kayitlar"]:
            if r["marka"] == TEDARIKCI and r["urun"] in tedarikci_ad:
                continue
            a = (r["kategori"], r["alt_kategori"], r["marka"], r["urun"])
            u = dizin.setdefault(a, {"kategori": a[0], "alt_kategori": a[1], "marka": a[2], "urun": a[3], "tipler": [],
                                     "kalinliklar": [], "desenler": [], "varyantlar": [], "site": None, "tedarikci": False})
            if r["tip"] and r["tip"] not in [t["ad"] for t in u["tipler"]]:
                u["tipler"].append({"ad": r["tip"], "faydali": None, "hadve_y": None, "hadve_n": None})
            u["kalinliklar"] = sorted(set(u["kalinliklar"]) | set(r["kalinliklar"]))
            if r["desen"] and r["desen"] not in u["desenler"]:
                u["desenler"].append(r["desen"])
            if r["varyant"] and r["varyant"] not in u["varyantlar"]:
                u["varyantlar"].append(r["varyant"])
    urunler.extend(dizin.values())
    pdf_yolu = URETILEN / "tedarikci_pdf.json"
    detaylar = json.loads(pdf_yolu.read_text(encoding="utf-8"))["detaylar"] if pdf_yolu.exists() else []
    for u in urunler:
        u["autocad"] = autocad_kurali(u["alt_kategori"], u["urun"])
        if u["tedarikci"]:
            anahtar = pdf_detay_anahtari(u["alt_kategori"], u["urun"])
            u["pdf"] = {"sayfalar": PDF_SAYFA.get(u["urun"], []),
                        "detaylar": [{"sayfa": d["sayfa"], "baslik": d["baslik"], "id": detay_id.get(d["sayfa"])} for d in detaylar if anahtar and anahtar in d["anahtar"]]}
    rapor_yolu = URETILEN / "cevirme_raporu.json"
    rapor = json.loads(rapor_yolu.read_text(encoding="utf-8")) if rapor_yolu.exists() else {}
    for c in cizimler:
        r = rapor.get(c["id"])
        if r:
            c["cevrim"] = {"durum": r["durum"], "neden": r.get("neden"), "dagilim": r.get("dagilim"), "belirsiz": sum((r.get("belirsiz") or {}).values()),
                           "nesne": (r.get("dogrulama") or {}).get("nesne"), "fark": (r.get("dogrulama") or {}).get("koordinat_farki"), "kaba": bool(r.get("kaba"))}

    (URETILEN / "katalog.json").write_text(json.dumps({"urunler": urunler, "cizimler": cizimler, "sorunlar": sorunlar},
                                                      ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(urunler)} ürün, {len(cizimler)} çizim, {sum(1 for c in cizimler if c['mukerrer_id'])} mükerrer")
    for s in sorunlar:
        print("SORUN:", s)


if __name__ == "__main__":
    kur()
