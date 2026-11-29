"""AutoCAD ürün kataloğu yerel sunucusu: http://127.0.0.1:8797 (yalnız bu bilgisayar).

python -X utf8 sunucu.py [--port 8797] [--veri <klasör>] [--kuru] [--ac]
  --kuru: "AutoCAD'de aç" kopyayı geçici klasöre çıkarır, program açmaz; "Klasörde göster" Gezgin açmaz (test için)
  GET  /                  ekran (arayuz/)
  GET  /onizleme/...      çizim önizlemesi (png, svg)
  GET  /indir/<id>        asıl DWG'nin kopyasını indirir
  GET  /api/katalog       bütün çizimler · GET /api/kapsam: Tedarikçi A ürünlerinde çizim durumu
  POST /api/adim          {cevaplar} → sıradaki soru ya da sonuç
  POST /api/serbest       {alan, deger, cevaplar} → listede olmayan değeri öğrenir
  POST /api/ata           {cevaplar, cizim_id} · POST /api/ata_kaldir: seçime çizim atar / kaldırır
  POST /api/ac            {id} → çalışma kopyası çıkarır, AutoCAD'de açar (asıl dosya açılmaz)
  POST /api/klasor        {id} → asıl dosyayı Gezgin'de gösterir
  POST /api/sablon        {cevaplar, ad, en, boy, kalinlik, cizim_id} → şablon planı ve önizleme
  POST /api/panoya        aynı gövde → DWG üretir, panoya koyar (--kuru: panoya yazmaz); kişi Ctrl+V ile yapıştırır
  GET  /api/parcalar/<id> paftanın ayrı kopyalanabilen parçaları · GET /onizleme/parca/<id>_<no>.png: parça önizlemesi
       (/api/panoya {cizim_id, oldugu_gibi: true, parca: no} yalnız o parçayı panoya koyar)
  GET  /api/pano          son kopyalanan şablon hâlâ panoda mı (başka bir kopyalama ezdiyse false)
  POST /api/dusum         {sekil: dortgen|yuvarlak, en, yukseklik, cap, desen, olcek, seffaflik} → dusum planı ve alan
  POST /api/dusum_panoya  aynı gövde → DWG üretir, panoya koyar
  GET  /sablon/<klasör>/<dosya>.dwg  panoya konan şablonun indirme bağlantısı
  POST /api/referans_ac   {urun} → referans proje dosyasının kopyasını açar
"""
import argparse
import json
import math
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unicodedata
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

sys.dont_write_bytecode = True
import motor  # noqa: E402
import pano  # noqa: E402
import sablon  # noqa: E402

KOK = motor.KOK
ARAYUZ = KOK / "arayuz"
ONIZLEME = KOK / "onizleme"
AYAR = json.loads((KOK / "ayar.json").read_text(encoding="utf-8"))
CIZIM_KOK = KOK / AYAR["cizim_kok"]
CEVRILMIS = KOK / "uretilen" / "cevrilmis"
TEDARIKCI_PDF = KOK / (AYAR.get("tedarikci_pdf") or "")
# Proje klasörü derin olabilir; kopya Windows'un 260 karakter yol sınırına takılmasın diye kısa bir yerde
KOPYALAR = Path(AYAR.get("kopya_klasoru") or Path.home() / "Documents" / "AutoCAD Katalog Kopyaları")
mimetypes.add_type("image/svg+xml", ".svg")
mimetypes.add_type("text/javascript", ".js")


def asil_dosya(cizim):
    if cizim.get("pdften"):  # özgün DWG'si yok; tek dosyası formatlı kesit
        return CEVRILMIS / f"{cizim['id']}.dwg"
    """Envanterdeki yol NFC; diskteki ad NFD olabilir (dosyalar Mac'ten gelmiş), iki biçimi de dener."""
    for bicim in ("NFC", "NFD"):
        p = CIZIM_KOK / unicodedata.normalize(bicim, cizim["yol"])
        if p.is_file():
            return p
    for p in CIZIM_KOK.rglob("*"):
        if p.is_file() and unicodedata.normalize("NFC", p.relative_to(CIZIM_KOK).as_posix()) == cizim["yol"]:
            return p
    raise FileNotFoundError(f"Çizim klasörde yok: {cizim['yol']}")


def surum_dosyasi(cizim, surum):
    """(dosya, indirme adı). surum 'format': formata çevrilmiş kopya; yoksa ya da 'ozgun': asıl dosya."""
    if surum == "format":
        p = CEVRILMIS / f"{cizim['id']}.dwg"
        if p.is_file():
            return p, f"{Path(cizim['ad']).stem} (format).dwg"
        raise FileNotFoundError("Bu çizimin formata çevrilmiş hali yok")
    return asil_dosya(cizim), cizim["ad"]


def calisma_kopyasi(cizim, klasor=None, surum="ozgun"):
    klasor = klasor or KOPYALAR
    klasor.mkdir(parents=True, exist_ok=True)
    kaynak, ad = surum_dosyasi(cizim, surum)
    damga = datetime.now().strftime("%Y%m%d-%H%M%S")
    hedef = klasor / f"{Path(ad).stem} ({damga}){kaynak.suffix}"
    shutil.copy2(kaynak, hedef)
    hedef.chmod(0o666)  # kaynak salt okunursa kopya da öyle kalmasın
    return hedef


class Isleyici(BaseHTTPRequestHandler):
    depo = None
    kuru = False
    pano_sayac = None  # son şablon kopyalandığında panonun değişim sayacı

    def log_message(self, bicim, *args):
        sys.stderr.write("[katalog] " + (bicim % args) + "\n")

    def _json(self, veri, kod=200):
        govde = json.dumps(veri, ensure_ascii=False).encode("utf-8")
        self.send_response(kod)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(govde)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(govde)

    def _dosya(self, p, indir_adi=None):
        icerik = p.read_bytes()
        tur = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", tur + ("; charset=utf-8" if tur.startswith("text/") else ""))
        self.send_header("Content-Length", str(len(icerik)))
        self.send_header("Cache-Control", "no-store" if p.parent == ARAYUZ else "max-age=3600")
        if indir_adi:
            self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{quote(indir_adi)}")
        self.end_headers()
        self.wfile.write(icerik)

    def do_GET(self):
        yol = unquote(urlparse(self.path).path)
        if yol == "/api/katalog":
            return self._json(motor.katalog(self.depo))
        if yol == "/api/kapsam":
            return self._json(motor.kapsam(self.depo))
        m = re.fullmatch(r"/api/parcalar/(c[0-9a-f]{10})", yol)
        if m:
            k = sablon.parcalar(m.group(1)) or {"parcalar": []}
            return self._json({"kaynak": k.get("kaynak"), "parcalar": [{a: x[a] for a in ("no", "ad", "nesne")} for x in k["parcalar"]]})
        m = re.fullmatch(r"/onizleme/parca/(c[0-9a-f]{10}_\d{1,3})\.png", yol)
        if m:
            p = ONIZLEME / "parca" / f"{m.group(1)}.png"
            return self._dosya(p) if p.is_file() else self._json({"hata": "Önizleme yok"}, 404)
        if yol == "/api/durum":  # ekran deneme sunucusunda "panoya yazılmaz" şeridini gösterir
            return self._json({"kuru": self.kuru})
        if yol == "/api/pano":
            kopya = Isleyici.pano_sayac is not None
            return self._json({"kopyalandi": kopya, "duruyor": kopya and pano.sayac() == Isleyici.pano_sayac})
        m = re.fullmatch(r"/onizleme/(png|svg)/(c[0-9a-f]{10}(?:_f)?)\.(png|svg)", yol)
        if m and m.group(1) == m.group(3):
            p = ONIZLEME / m.group(1) / f"{m.group(2)}.{m.group(1)}"
            if not p.is_file():  # PDF'ten çıkan çizimin yalnız formatlı önizlemesi var
                p = ONIZLEME / m.group(1) / f"{m.group(2)}_f.{m.group(1)}"
            return self._dosya(p) if p.is_file() else self._json({"hata": "Önizleme yok"}, 404)
        m = re.fullmatch(r"/indir/(c[0-9a-f]{10})", yol)
        if m:
            c = self.depo.cizim.get(m.group(1))
            if not c:
                return self._json({"hata": "Bulunamadı"}, 404)
            try:
                p, ad = surum_dosyasi(c, parse_qs(urlparse(self.path).query).get("surum", ["ozgun"])[0])
                return self._dosya(p, indir_adi=ad)
            except FileNotFoundError as h:
                return self._json({"hata": str(h)}, 404)
        m = re.fullmatch(r"/sablon/([sd]\d{10,16})/(sablon|cizim)\.dwg", yol)
        if m:
            p = sablon.calisma_klasoru() / m.group(1) / f"{m.group(2)}.dwg"
            return self._dosya(p, indir_adi="sablon.dwg") if p.is_file() else self._json({"hata": "Dosya artık yok, yeniden üret"}, 404)
        if yol == "/katalog.pdf":
            return self._dosya(TEDARIKCI_PDF) if TEDARIKCI_PDF.is_file() else self._json({"hata": "PDF yok: ayar.json → tedarikci_pdf"}, 404)
        dosya = (ARAYUZ / (yol.lstrip("/") or "index.html")).resolve()
        if ARAYUZ.resolve() not in dosya.parents or not dosya.is_file():
            return self._json({"hata": "Bulunamadı"}, 404)
        return self._dosya(dosya)

    def do_POST(self):
        # başka bir sitenin tarayıcıdan bu sunucuya istek atmasını engeller
        koken = self.headers.get("Origin")
        if koken and urlparse(koken).hostname not in ("127.0.0.1", "localhost"):
            return self._json({"hata": "İzin yok"}, 403)
        try:
            n = int(self.headers.get("Content-Length") or 0)
            g = json.loads(self.rfile.read(n) or b"{}")
            if self.path == "/api/adim":
                return self._json(motor.adim(self.depo, g.get("cevaplar") or {}))
            if self.path == "/api/serbest":
                return self._json({"deger": motor.serbest_kaydet(self.depo, g["alan"], g["deger"], g.get("cevaplar") or {})})
            if self.path == "/api/ata":
                motor.ata(self.depo, g["cevaplar"], g["cizim_id"])
                return self._json({"tamam": True})
            if self.path == "/api/ata_kaldir":
                return self._json({"kaldirilan": motor.ata_kaldir(self.depo, g["cevaplar"], g["cizim_id"])})
            if self.path in ("/api/dusum", "/api/dusum_panoya"):
                p = sablon.dusum_plan(g.get("sekil"), g.get("en"), g.get("yukseklik"), g.get("cap"), g.get("desen"), g.get("olcek"), g.get("seffaflik"))
                if self.path == "/api/dusum":
                    return self._json(p)
                dwg, taban = sablon.uret(p)
                if not self.kuru:
                    Isleyici.pano_sayac = pano.kopyala(dwg, taban)
                return self._json({"tamam": True, "kuru": self.kuru, "ad": p["ad"], "alan": p["alan"], "indir": f"/sablon/{dwg.parent.name}/{dwg.name}"})
            if self.path in ("/api/sablon", "/api/panoya"):
                if g.get("oldugu_gibi") and g.get("parca") not in (None, ""):  # paftanın tek bir parçası (kesit, detay)
                    p = sablon.parca_plan(self.depo, g.get("cizim_id"), g.get("parca"))
                elif g.get("oldugu_gibi"):  # gösterilen çizimin kendisi, ölçü sorulmaz
                    p = sablon.cizim_plan(self.depo, g.get("cizim_id"))
                else:
                    p = sablon.plan(self.depo, g.get("cevaplar") or {}, g.get("ad"), g.get("en"), g.get("boy"), g.get("kalinlik"), g.get("cizim_id"),
                                    egim=g.get("egim"), egim_birim=g.get("egim_birim") or "yuzde", kal_ty=g.get("kal_ty"), kal_pir=g.get("kal_pir"),
                                    egim_yon=g.get("egim_yon") or "sag", dolgu_olcek=g.get("dolgu_olcek"))
                if self.path == "/api/sablon":
                    return self._json(p)
                if p["mod"] == "panel" and g.get("gorunus"):  # şablonun tek görünüşü
                    p = sablon.tek_gorunus(p, g["gorunus"])
                if p["mod"] == "yok":
                    raise ValueError(p["neden"])
                if p["mod"] == "panel":
                    dwg, taban = sablon.uret(p)
                else:
                    c = self.depo.cizim[p["id"]]
                    formatli = (c.get("cevrim") or {}).get("durum") == "tamam" and g.get("surum") != "ozgun"
                    kaynak = Path(p["dosya_yolu"]) if p.get("dosya_yolu") else surum_dosyasi(c, "format")[0] if formatli else asil_dosya(c)
                    # Üstteki şablonda eğim yazılıysa çizim / parça o eğimle döndürülmüş gelir
                    derece = math.degrees(sablon._egim(g.get("egim"), g.get("egim_birim") or "yuzde")[0]) if g.get("egim") not in (None, "") else 0.0
                    if g.get("egim_yon") == "sol":  # sola doğru yükselen
                        derece = -derece
                    dwg, taban = sablon.dosya_hazirla(kaynak, derece)
                if not self.kuru:
                    Isleyici.pano_sayac = pano.kopyala(dwg, taban)
                return self._json({"tamam": True, "kuru": self.kuru, "ad": p["ad"], "indir": f"/sablon/{dwg.parent.name}/{dwg.name}", "uyarilar": p.get("uyarilar") or []})
            if self.path == "/api/referans_ac":
                r = motor.referans_proje(g.get("urun") or "")
                if not r["var"]:
                    return self._json({"hata": f"Referans proje dosyası yok: {r['ad']}"}, 404)
                KOPYALAR.mkdir(parents=True, exist_ok=True)
                hedef = (Path(tempfile.gettempdir()) / "autocad_katalog_kuru" if self.kuru else KOPYALAR) / f"{r['_yol'].stem} ({datetime.now():%Y%m%d-%H%M%S}){r['_yol'].suffix}"
                hedef.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(r["_yol"], hedef)
                hedef.chmod(0o666)
                if not self.kuru:
                    os.startfile(hedef)
                return self._json({"kopya": hedef.name, "kuru": self.kuru})
            if self.path in ("/api/ac", "/api/klasor"):
                c = self.depo.cizim.get(g.get("id"))
                if not c:
                    return self._json({"hata": "Bilinmeyen çizim"}, 404)
                if self.path == "/api/ac":
                    k = calisma_kopyasi(c, Path(tempfile.gettempdir()) / "autocad_katalog_kuru" if self.kuru else None, g.get("surum") or "ozgun")
                    if not self.kuru:
                        os.startfile(k)  # dosya türünün varsayılan programı: AutoCAD
                    return self._json({"kopya": k.name, "kuru": self.kuru})
                p = asil_dosya(c)
                if not self.kuru:
                    subprocess.Popen(["explorer", "/select,", str(p)])
                return self._json({"yol": str(p), "kuru": self.kuru})
            return self._json({"hata": "Bulunamadı"}, 404)
        except subprocess.TimeoutExpired:
            return self._json({"hata": "AutoCAD şablonu zamanında üretemedi, yeniden dene."}, 500)
        except (ValueError, KeyError, FileNotFoundError, OSError) as h:
            return self._json({"hata": str(h)}, 400)


class TekSunucu(ThreadingHTTPServer):
    """Windows'ta adres yeniden kullanımı açıkken ikinci sunucu aynı portu sessizce paylaşır, istekleri eski sürüm karşılayabilir (yaşandı)."""
    allow_reuse_address = False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8797)
    ap.add_argument("--veri")
    ap.add_argument("--kuru", action="store_true")
    ap.add_argument("--ac", action="store_true")
    a = ap.parse_args()
    if not (KOK / "uretilen" / "katalog.json").exists():
        sys.exit("uretilen/katalog.json yok. Önce: python -X utf8 cizim_isle.py ve python -X utf8 katalog_kur.py")
    Isleyici.depo, Isleyici.kuru = motor.Depo(a.veri), a.kuru
    motor.REFERANS_PROJE.mkdir(exist_ok=True)
    adres = f"http://127.0.0.1:{a.port}"
    try:
        sunucu = TekSunucu(("127.0.0.1", a.port), Isleyici)
    except OSError:
        sys.exit(f"{adres} kullanımda: katalog başka bir pencerede açık olabilir. Eski sürüm çalışmasın diye o pencereyi kapatıp yeniden başlat.")
    print("AutoCAD ürün kataloğu:", adres, "(kuru çalışma)" if a.kuru else "", flush=True)
    if a.ac:
        threading.Timer(0.5, lambda: webbrowser.open(adres)).start()
    sunucu.serve_forever()


if __name__ == "__main__":
    main()
