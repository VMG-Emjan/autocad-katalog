"use strict";
const $ = (id) => document.getElementById(id);
const ALAN_SIRA = ["kategori", "alt_kategori", "marka", "urun", "tip", "kalinlik", "desen", "varyant"];
const DAYANAK = {
  yazi: ["Çizimdeki yazıdan", "yesil"], olcu: ["Çizimden ölçüldü", "yesil"],
  ad: ["Dosya adından", ""], kontrol: ["Kontrol edilmeli", "turuncu"], pdf: ["PDF'ten çıkarıldı", "turuncu"],
};

let secim = {};        // kullanıcının seçtikleri; tek seçenekli alanları motor doldurur
let son = null;        // son /api/adim cevabı
let katalog = null;
let katKategori = "";

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
const SUNUCU_YOK = "Katalog sunucusuna ulaşılamadı: siyah pencere kapalı olabilir. baslat.bat ile aç ve sayfayı yenile (adres http://127.0.0.1:8797).";
async function api(yol, govde) {
  if (location.protocol === "file:") throw new Error(SUNUCU_YOK);  // dosyadan açılan sayfanın arkasında sunucu yok
  let y;
  try {
    y = await fetch(yol, govde === undefined ? {} : {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(govde),
    });
  } catch (h) { throw new Error(SUNUCU_YOK); }
  let v;
  try { v = await y.json(); } catch (h) { throw new Error(y.ok ? "Sunucudan beklenmeyen cevap" : `Sunucu hatası (${y.status})`); }
  if (!y.ok) throw new Error(v.hata || "İstek başarısız");
  return v;
}

/** Deneme (kuru) sunucusunda panoya yazılmaz: kişi bunu kopyalamadan önce görsün. */
(async () => {
  try {
    const d = await api("/api/durum");
    if (d.kuru) {
      const b = document.createElement("div");
      b.className = "kuru-serit";
      b.setAttribute("role", "status");
      b.textContent = `Deneme sunucusu (kuru çalışma, port ${location.port}): "Panoya kopyala" panoya yazmaz. Gerçek kullanım için http://127.0.0.1:8797 adresini kullan.`;
      document.body.prepend(b);
    }
  } catch (h) { bildir(h.message, true); }
})();
let bildirimZaman;
let acPopupZaman;
function acPopupKapat() {
  clearTimeout(acPopupZaman);
  $("acPopup").classList.add("gizli");
}
function acPopup(asama, baslik, metin) {
  const p = $("acPopup");
  clearTimeout(acPopupZaman);
  p.dataset.asama = asama;
  $("acPopupBaslik").textContent = baslik;
  $("acPopupMetin").textContent = metin;
  if (p.classList.contains("gizli")) {
    p.classList.remove("gizli");
    p.style.animation = "none";
    void p.offsetWidth; // animasyon her açılışta baştan oynasın
    p.style.animation = "";
  }
  if (asama !== "bekle") acPopupZaman = setTimeout(acPopupKapat, asama === "hata" ? 8000 : 5500);
}
document.addEventListener("click", (e) => { if (e.target.closest("#acPopupKapat")) acPopupKapat(); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape") acPopupKapat(); });

function bildir(metin, hata) {
  const b = $("bildirim");
  b.textContent = metin;
  b.classList.toggle("hata", !!hata);
  b.classList.remove("gizli");
  clearTimeout(bildirimZaman);
  bildirimZaman = setTimeout(() => b.classList.add("gizli"), hata ? 6000 : 3500);
}
function trKucuk(s) {
  return String(s).replace(/I/g, "ı").replace(/İ/g, "i").toLowerCase().replace(/\s+/g, " ").trim();
}
function kb(n) {
  return n >= 1048576 ? (n / 1048576).toFixed(1).replace(".", ",") + " MB" : Math.round(n / 1024) + " KB";
}

// ---------- sihirbaz ----------
async function ilerle() {
  try {
    son = await api("/api/adim", { cevaplar: secim });
  } catch (h) {
    return bildir(h.message, true);
  }
  izCiz();
  if (son.bitti) return sonucCiz();
  $("sonuc").classList.add("gizli");
  $("sahne").classList.remove("gizli");
  soruCiz();
}

function izCiz() {
  $("iz").innerHTML = son.iz.map((x) => `<button data-alan="${x.alan}" ${x.otomatik ? "disabled title='Tek seçenek var, kendiliğinden doldu'" : ""}>
    <span>${esc(x.etiket)}</span>${esc(x.deger)}${x.alan === "kalinlik" ? " mm" : ""}</button>`).join("");
}

$("iz").addEventListener("click", (e) => {
  const b = e.target.closest("button");
  if (b && !b.disabled) geriDon(b.dataset.alan);
});

function geriDon(alan) {
  const i = ALAN_SIRA.indexOf(alan);
  for (const a of ALAN_SIRA.slice(i)) delete secim[a];
  ilerle();
}

function soruCiz() {
  const s = $("soru");
  s.textContent = son.soru;
  s.focus({ preventScroll: true });
  const gorselli = ["urun", "tip"].includes(son.alan) && son.secenekler.some((x) => x.ornek);
  const kutu = $("secenekler");
  kutu.classList.toggle("gorselli", gorselli);
  kutu.innerHTML = son.secenekler.map((x) => {
    const gorsel = !gorselli ? "" : x.ornek
      ? `<img loading="lazy" src="/onizleme/png/${x.ornek}.png" alt="">`
      : `<div class="gorsel-yok">Çizim yok</div>`;
    const alt = x.cizim ? `${x.cizim} çizim` : x.referans ? `${x.referans} referans` : "çizim yok";
    return `<button class="secenek ${x.cizim ? "" : "cizimsiz"}" data-deger="${esc(x.deger)}">${gorsel}
      <span class="ad">${esc(x.deger)}${son.birim ? " " + esc(son.birim) : ""}</span><span class="alt">${alt}</span></button>`;
  }).join("");
  $("serbestBirim").textContent = son.birim || "";
  $("serbestGirdi").value = "";
  $("serbestUyari").textContent = "";
  $("geri").disabled = !Object.keys(secim).length;
}

$("secenekler").addEventListener("click", (e) => {
  const b = e.target.closest(".secenek");
  if (!b) return;
  secim[son.alan] = b.dataset.deger;
  ilerle();
});

$("geri").addEventListener("click", () => {
  const sonAlan = ALAN_SIRA.filter((a) => secim[a] !== undefined).pop();
  if (sonAlan) geriDon(sonAlan);
});

$("serbestForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const deger = $("serbestGirdi").value.trim();
  if (!deger) return ($("serbestUyari").textContent = "Önce bir değer yaz.");
  try {
    const v = await api("/api/serbest", { alan: son.alan, deger, cevaplar: son.cevaplar });
    secim[son.alan] = v.deger;
    ilerle();
  } catch (h) {
    $("serbestUyari").textContent = h.message;
  }
});

$("yeniBasla").addEventListener("click", () => {
  secim = {};
  bolumAc("sihirbaz");
  ilerle();
});

// ---------- şablon: isim, en, boy, panoya kopyala ----------
const ACI_RENK = { 1: "#ff0000", 2: "#ffff00", 3: "#00ff00", 6: "#ff00ff", 7: "#ffffff", 30: "#ff7f00", 50: "#ffff00", 52: "#a5a500", 60: "#bfff00", 61: "#7ca500", 70: "#7fff00", 150: "#007fff", 22: "#a52900" };
let sablonZaman;
let sablonDurum = { ad: "" };
const sablonSecim = () => JSON.stringify(son.cevaplar);

/** İstek: En'in yanında "?"; üzerine gelince ürün föyündeki faydalı genişlikler (seçili tip, diğer tipler, föy tablosu). */
function enIpucu(b) {
  if (!b) return "";
  const tipler = b.tipler.filter((t) => t.faydali);
  const satir = tipler.map((t) => `<li${t.secili ? ' class="secili"' : ""}>${esc(t.ad)}: <strong>${esc(t.faydali)} mm</strong>${t.secili ? " (seçili)" : ""}</li>`).join("");
  const kullanilan = new Set(tipler.map((t) => String(t.faydali)));
  const farkli = b.foy && b.foy.degerler.some((x) => !kullanilan.has(String(x).replace(",", ".").replace(/\.0+$/, "")));
  const icerik = tipler.length
    ? `<strong>Ürün föyündeki faydalı genişlik</strong><ul>${satir}</ul>
       ${farkli ? `<p>Föy tablosunda: ${esc([...new Set(b.foy.degerler)].join(", "))} mm (çizimdeki ölçü çizgisi farklı; şablon yukarıdaki değeri alır).</p>` : ""}
       <p>Boş bırakırsan ${esc(b.varsayilan)} mm alınır.</p>`
    : `<strong>Faydalı genişlik</strong><p>Bu ürünün föyünde faydalı genişlik yok. Boş bırakırsan ${esc(b.varsayilan)} mm alınır.</p>`;
  return `<span class="ipucu" tabindex="0" role="button" aria-label="Ürün föyündeki faydalı genişlik" aria-describedby="sbEnBilgi">?</span>
    <span class="ipucu-kutu" role="tooltip" id="sbEnBilgi">${icerik}</span>`;
}

function sablonGovde() {
  const v = (id) => ($(id) ? $(id).value.trim() : "");
  return { cevaplar: son.cevaplar, ad: v("sbAd"), en: v("sbEn"), boy: v("sbBoy"), kalinlik: v("sbKal"), cizim_id: sablonDurum.cizim,
    egim: v("sbEgim"), egim_birim: $("sbEgimBirim") ? $("sbEgimBirim").value : "yuzde", kal_ty: v("sbTy"), kal_pir: v("sbPir"),
    egim_yon: $("sbEgimYon") ? $("sbEgimYon").value : "sag", dolgu_olcek: v("sbDolgu") };
}

const sayiTr = (x, ond = 1) => Number(x).toLocaleString("tr-TR", { minimumFractionDigits: ond, maximumFractionDigits: ond });

/** Eğim girilince: üst görünüş yatay mesafe, sipariş boyu eğik boy (mühendis: kesitteki boy verilir, yuvarlama yok). */
function boyBilgisi(p) {
  const k = $("sbBoyBilgi");
  if (!k) return;
  if ($("sbBoyEtiket")) $("sbBoyEtiket").firstChild.textContent = p.egim_derece ? "Yatay mesafe (mm) " : "Boy (mm) ";
  const satir = [];
  if (p.egim_derece) satir.push(`Eğim %${sayiTr(p.egim_yuzde, 2)} = ${sayiTr(p.egim_derece, 3)}°. Sipariş boyu (eğik): <strong>${sayiTr(p.boy)} mm</strong>; planda ${sayiTr(p.yatay)} mm görünür.`);
  if (p.toplam) satir.push(`Kalınlık ${sayiTr(p.kalinlik, 0)} mm${p.kombi ? ` (taş yünü ${sayiTr(p.kal_ty, 0)} + PIR ${sayiTr(p.kal_pir, 0)})` : ""}, toplam yükseklik ${sayiTr(p.toplam, 0)} mm.`);
  k.innerHTML = satir.join("<br>");
}

async function sablonAc(liste, s) {
  const kap = $("sablon");
  if (sablonDurum.secim !== sablonSecim()) sablonDurum = { secim: sablonSecim(), ad: "" };
  const gercek = liste.find((c) => !c.pdften);
  sablonDurum.cizim = gercek ? gercek.id : (liste[0] ? liste[0].id : null);
  sablonDurum.ref = s.referans_proje;
  sablonDurum.urun = s.urun;
  let p;
  try { p = await api("/api/sablon", { cevaplar: son.cevaplar, cizim_id: sablonDurum.cizim }); }
  catch (h) { kap.classList.add("gizli"); return bildir(h.message, true); }
  kap.classList.remove("gizli");
  if (p.mod === "yok") {
    kap.innerHTML = `<div class="sb-sol"><h2>Projeye aktarım</h2><p class="sb-not">${esc(p.neden)}</p>${referansSatir()}</div>`;
    return referansBagla();
  }
  const oz = p.mod === "panel"
    ? `<div class="sb-alanlar">
        <label class="sb-genis">İsim <input id="sbAd" maxlength="60" value="${esc(sablonDurum.ad || p.ad_oneri)}" placeholder="${esc(p.ad_oneri)}"></label>
        <label><span class="sb-etiket">En (mm) ${enIpucu(p.en_bilgi)}</span><input id="sbEn" inputmode="decimal" placeholder="${esc(p.en_oneri)}"></label>
        <label id="sbBoyEtiket">Boy (mm) <input id="sbBoy" inputmode="decimal" placeholder="1000"></label>
        ${p.egimli ? `<label>Eğim <span class="sb-egim"><input id="sbEgim" inputmode="decimal" placeholder="0">
          <select id="sbEgimBirim" aria-label="Eğim birimi"><option value="yuzde">%</option><option value="derece">°</option></select></span></label>
          <label>Eğim yönü <select id="sbEgimYon"><option value="sag">Sağa yükselen</option><option value="sol">Sola yükselen</option></select></label>` : ""}
        ${p.kombi ? `<label>Taş yünü (mm) <input id="sbTy" inputmode="decimal" placeholder="zorunlu"></label>
          <label>PIR (mm) <input id="sbPir" inputmode="decimal" placeholder="zorunlu"></label>`
        : `<label>Kalınlık (mm) <input id="sbKal" inputmode="decimal" placeholder="${esc(p.kalinlik_oneri ?? "zorunlu değil")}"></label>`}
        <label title="Taş yünü çizgisinin ve PIR taramasının sıklığı; müşteriye göre değişir">Dolgu deseni ölçeği <input id="sbDolgu" inputmode="decimal" placeholder="1"></label>
      </div><p class="sb-ipucu">${p.kombi ? "Kombi'de taş yünü ve PIR kalınlığını yaz (standart dağılım yok). Diğerleri isteğe bağlı" : "Hepsi isteğe bağlı"}. Boş bırakırsan en ${esc(p.en_oneri)}, boy 1000 mm${p.kalinlik_oneri && !p.kombi ? `, kalınlık ${esc(p.kalinlik_oneri)} mm` : ""} olur.${p.egimli ? " Eğim yazarsan boy yerine yatay mesafeyi yaz; panel boyu eğimden hesaplanır." : ""} Dolgu deseni ölçeği 1'den büyükse desen seyrekleşir, küçükse sıklaşır.</p>
      <p class="sb-bilgi" id="sbBoyBilgi"></p>`
    : `<p class="sb-not"><strong>${esc(p.ad)}</strong> olduğu gibi kopyalanır. Bu üründe en ve boy sorulmaz.</p>`;
  kap.innerHTML = `<div class="sb-sol">
      <h2>Projeye aktarım</h2>
      ${oz}
      <div class="sb-dugmeler">
        <button class="dugme ana" id="sbKopyala">Panoya kopyala</button>
        <a class="dugme hayalet gizli" id="sbIndir" download>DWG indir</a>
      </div>
      ${p.mod === "panel" ? `<div class="sb-gorunus" id="sbGorunus" role="group" aria-label="Tek görünüş kopyala"></div>` : ""}
      <p class="sb-durum" id="sbDurum" role="status" aria-live="polite"></p>
      <ul class="sb-uyari" id="sbUyari"></ul>
      ${referansSatir()}
    </div>
    ${p.mod === "panel" ? `<div class="sb-sag"><div class="sb-resim" id="sbResim" role="img" aria-label="Üç görünüş önizlemesi"></div>
      <p class="onizleme-not">Önizleme yaklaşıktır. Ölçüyü projeye yapıştırdıktan sonra al.</p></div>` : ""}`;
  referansBagla();
  // "?" etiketin içinde: tıklayınca alana odaklanmasın, kutu açık kalsın
  kap.querySelectorAll(".ipucu").forEach((e) => e.addEventListener("click", (o) => { o.preventDefault(); e.focus(); }));
  $("sbKopyala").addEventListener("click", () => sablonKopyala());
  if ($("sbGorunus")) $("sbGorunus").addEventListener("click", (e) => {
    const b = e.target.closest("[data-gorunus]");
    if (b) sablonKopyala(b.dataset.gorunus, b);
  });
  if (p.mod === "panel") {
    ortaTusKaydirmasin($("sbResim"));
    for (const id of ["sbAd", "sbEn", "sbBoy", "sbKal", "sbEgim", "sbTy", "sbPir", "sbDolgu"]) if ($(id)) $(id).addEventListener("input", sablonYenile);
    for (const id of ["sbEgimBirim", "sbEgimYon"]) if ($(id)) $(id).addEventListener("change", sablonYenile);
    sablonCiz(p);
  } else uyarilar(p.uyarilar);
}

function referansSatir() {
  const r = sablonDurum.ref;
  if (!r) return "";
  return `<p class="sb-ref">Referans proje: ${r.var
    ? `<button class="baglanti" id="sbRefAc">${esc(r.ad)} dosyasını aç</button>`
    : `<span class="rozet turuncu">Henüz yok</span> <span class="soluk">Eksik çizimler listesinde.</span>`}</p>`;
}
function referansBagla() {
  const b = $("sbRefAc");
  if (b) b.addEventListener("click", async () => {
    try {
      const v = await api("/api/referans_ac", { urun: sablonDurum.urun });
      acPopup("tamam", v.kuru ? "Kopya hazır (kuru çalışma)" : "Referans proje açılıyor", `Asıl dosya değişmez. Kopya: ${v.kopya}`);
    } catch (h) { acPopup("hata", "Dosya açılamadı", h.message); }
  });
}

function uyarilar(l) {
  if ($("sbUyari")) $("sbUyari").innerHTML = (l || []).map((u) => `<li>${esc(u)}</li>`).join("");
}

function sablonYenile() {
  clearTimeout(sablonZaman);
  if ($("sbAd")) sablonDurum.ad = $("sbAd").value;
  sablonZaman = setTimeout(async () => {
    try {
      const p = await api("/api/sablon", sablonGovde());
      if ($("sbDurum") && $("sbDurum").dataset.olcu) { $("sbDurum").textContent = ""; $("sbDurum").dataset.tur = ""; delete $("sbDurum").dataset.olcu; }
      if ($("sbKopyala")) $("sbKopyala").disabled = false;
      if (p.mod === "panel") sablonCiz(p);
    } catch (h) {
      if ($("sbDurum")) { $("sbDurum").textContent = h.message; $("sbDurum").dataset.tur = "hata"; $("sbDurum").dataset.olcu = "1"; }
      if ($("sbKopyala")) $("sbKopyala").disabled = true;
    }
  }, 180);
}

const GORUNUS_AD = { ust: "Üst görünüş", yan: "Yan görünüş", on: "Ön görünüş" };
function sablonCiz(p) {
  uyarilar(p.uyarilar);
  boyBilgisi(p);
  const g = $("sbGorunus");  // şablonun parçaları: her görünüş ayrı kopyalanır
  if (g) g.innerHTML = (p.gorunusler || []).length > 1
    ? `<span class="sb-gorunus-baslik">Yalnız bir görünüş:</span>${p.gorunusler.map((x) => `<button class="dugme hayalet" data-gorunus="${x}">${GORUNUS_AD[x]}</button>`).join("")}`
    : "";
  if ($("sbResim")) cizimSvg($("sbResim"), p.nesneler, p.katmanlar, p.olcu_yazi);
}

/** Şablon ve düşüm önizlemesi: sunucunun planındaki nesneler, AutoCAD koordinatından SVG'ye. Yaklaşık; ölçü yazısı gerçek değeri gösterir. */
/** Tarama deseninin SVG karşılığı (yaklaşık): AutoCAD desen aralıkları mm, ölçekle çarpılır. ANSI31 45° tek çizgi (3,175),
 * ANSI32 45° çift çizgi (9,525 adımda 3,175 aralık), ANSI37 45° çapraz, NET kare ızgara, DOTS nokta, SOLID dolu, HONEY petek yerine dolgu. */
function desenSvg(id, desen, olcek, renk, op) {
  const k = olcek || 1, sw = (q) => `stroke="${renk}" stroke-opacity="${op}" stroke-width="${q}"`;
  if (desen === "ANSI31" || desen === "ANSI37") {
    const a = 3.175 * k, w = a * 0.08;
    return `<pattern id="${id}" patternUnits="userSpaceOnUse" width="${a}" height="${a}" patternTransform="rotate(-45)">
      <line x1="0" y1="0" x2="${a}" y2="0" ${sw(w)}/>${desen === "ANSI37" ? `<line x1="0" y1="0" x2="0" y2="${a}" ${sw(w)}/>` : ""}</pattern>`;
  }
  if (desen === "ANSI32") {
    const a = 9.525 * k, w = 3.175 * k * 0.08;
    return `<pattern id="${id}" patternUnits="userSpaceOnUse" width="${a}" height="${a}" patternTransform="rotate(-45)">
      <line x1="0" y1="0" x2="${a}" y2="0" ${sw(w)}/><line x1="0" y1="${3.175 * k}" x2="${a}" y2="${3.175 * k}" ${sw(w)}/></pattern>`;
  }
  if (desen === "NET") {
    const a = 3.175 * k, w = a * 0.08;
    return `<pattern id="${id}" patternUnits="userSpaceOnUse" width="${a}" height="${a}"><line x1="0" y1="0" x2="${a}" y2="0" ${sw(w)}/><line x1="0" y1="0" x2="0" y2="${a}" ${sw(w)}/></pattern>`;
  }
  if (desen === "DOTS") {
    const a = 0.79375 * k * 4;
    return `<pattern id="${id}" patternUnits="userSpaceOnUse" width="${a}" height="${a}"><circle cx="${a / 2}" cy="${a / 2}" r="${a * 0.12}" fill="${renk}" fill-opacity="${op}"/></pattern>`;
  }
  return "";
}

function cizimSvg(kap, nesneler, katmanlar, olcuYazi) {
  const noktalar = [];
  for (const n of nesneler) {
    if (n.t === "poli" || (n.t === "tarama" && n.n)) noktalar.push(...n.n);
    if (n.t === "cizgi") noktalar.push(n.a, n.b);
    if (n.t === "daire") noktalar.push([n.m[0] - n.r, n.m[1] - n.r], [n.m[0] + n.r, n.m[1] + n.r]);
    if (n.t === "yazi") noktalar.push([n.x - 900, n.y], [n.x + 900, n.y + n.h]);
    if (n.t === "olcu" || n.t === "olcu_h") noktalar.push(n.yer);
    if (n.t === "kesit") noktalar.push([n.tum[0], n.tum[1]], [n.tum[2], n.tum[3]]);
  }
  const xs = noktalar.map((q) => q[0]), ys = noktalar.map((q) => q[1]);
  const gen = Math.max(...xs) - Math.min(...xs), yuk = Math.max(...ys) - Math.min(...ys);
  const pay = Math.max(gen, yuk) * 0.06 + 50, x0 = Math.min(...xs) - pay, x1 = Math.max(...xs) + pay, y0 = Math.min(...ys) - pay, y1 = Math.max(...ys) + pay;
  const Y = (y) => y1 + y0 - y;  // AutoCAD'de y yukarı, SVG'de aşağı
  const yazi = olcuYazi || Math.max(gen, yuk) / 30;  // şablonda ölçü yazısı gerçek boyunda (panel boyuyla ölçekli)
  const desenler = [];
  const renk = (k) => ACI_RENK[(katmanlar[k] || [7])[0]] || "#ffffff";
  const P = (q) => `${q[0]},${Y(q[1])}`;
  const olcuSvg = (a, b, deger) => {
    const orta = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
    let aci = Math.atan2(-(b[1] - a[1]), b[0] - a[0]) * 180 / Math.PI;
    if (aci > 90) aci -= 180;
    if (aci < -90) aci += 180;
    return `<line x1="${a[0]}" y1="${Y(a[1])}" x2="${b[0]}" y2="${Y(b[1])}" stroke="#ff7f00"/>
      <text x="${orta[0]}" y="${Y(orta[1])}" dy="-0.35em" font-size="${yazi}" text-anchor="middle" fill="#ff7f00" transform="rotate(${aci} ${orta[0]} ${Y(orta[1])})">${sayiTr(deger, deger % 1 ? 1 : 0)}</text>`;
  };
  const parca = nesneler.map((n) => {
    if (n.t === "poli") return `<polygon points="${n.n.map(P).join(" ")}" fill="none" stroke="${renk(n.kat)}"/>`;
    if (n.t === "cizgi") return `<line x1="${n.a[0]}" y1="${Y(n.a[1])}" x2="${n.b[0]}" y2="${Y(n.b[1])}" stroke="${renk(n.kat)}"${n.olcek ? ' stroke-dasharray="6 3"' : ""}/>`;
    if (n.t === "daire") return `<circle cx="${n.m[0]}" cy="${Y(n.m[1])}" r="${n.r}" fill="none" stroke="${renk(n.kat)}"/>`;
    if (n.t === "tarama") {
      // şeffaflık: nesnede yazılıysa o, yoksa katmandaki (%30)
      const op = Math.max(0.12, (100 - (n.seffaflik == null ? 30 : n.seffaflik)) / 100);
      const id = `t${desenler.length}_${Math.random().toString(36).slice(2, 7)}`;
      const tanim = n.desen && n.desen !== "SOLID" && n.desen !== "HONEY" ? desenSvg(id, n.desen, n.olcek, renk(n.kat), op) : "";
      if (tanim) desenler.push(tanim);
      const dolgu = tanim ? `fill="url(#${id})"` : `fill="${renk(n.kat)}" fill-opacity="${n.desen === "SOLID" ? op : op * 0.45}"`;
      if (n.daire) return `<circle cx="${n.daire.m[0]}" cy="${Y(n.daire.m[1])}" r="${n.daire.r}" ${dolgu} stroke="none"/>`;
      return `<polygon points="${n.n.map(P).join(" ")}" ${dolgu} stroke="none"/>`;
    }
    if (n.t === "yazi") {
      const don = n.aci ? ` transform="rotate(-${n.aci} ${n.x} ${Y(n.y)})"` : "";
      return `<text x="${n.x}" y="${Y(n.y)}" font-size="${n.h}" text-anchor="middle" dominant-baseline="central" fill="${renk(n.kat)}"${don}>${esc(n.metin)}</text>`;
    }
    if (n.t === "olcu") {  // doğrusal: dikey ya da yatay
      const dik = n.yon === "dikey" || (n.yon !== "yatay" && n.p1[0] === n.p2[0]);
      const a = dik ? [n.yer[0], n.p1[1]] : [n.p1[0], n.yer[1]], b = dik ? [n.yer[0], n.p2[1]] : [n.p2[0], n.yer[1]];
      return olcuSvg(a, b, dik ? Math.abs(n.p2[1] - n.p1[1]) : Math.abs(n.p2[0] - n.p1[0]));
    }
    if (n.t === "olcu_h") {  // hizalı: ölçülen doğruya paralel, ölçü yerinden geçer
      const d = [n.p2[0] - n.p1[0], n.p2[1] - n.p1[1]], L = Math.hypot(...d), u = [d[0] / L, d[1] / L], nn = [-u[1], u[0]];
      const s = (n.yer[0] - n.p1[0]) * nn[0] + (n.yer[1] - n.p1[1]) * nn[1];
      return olcuSvg([n.p1[0] + nn[0] * s, n.p1[1] + nn[1] * s], [n.p2[0] + nn[0] * s, n.p2[1] + nn[1] * s], L);
    }
    if (n.t === "kesit") {
      const aci = n.aci ?? (n.don ? 180 : 0);
      if (n.resim) {  // eğimle dönmüş kesit: görüntü kendi boyunda, yeni merkezinde, toplam açıyla (SVG'de y ters: açı eksi)
        const { w, h, m } = n.resim;
        return `<image href="/onizleme/png/${n.id}_f.png" x="${m[0] - w / 2}" y="${Y(m[1]) - h / 2}" width="${w}" height="${h}" preserveAspectRatio="none" transform="rotate(${-aci} ${m[0]} ${Y(m[1])})"/>`;
      }
      const [a, b, c, d] = n.tum;
      const don = aci ? ` transform="rotate(${-aci} ${(a + c) / 2} ${Y((b + d) / 2)})"` : "";
      return `<image href="/onizleme/png/${n.id}_f.png" x="${a}" y="${Y(d)}" width="${c - a}" height="${d - b}" preserveAspectRatio="none"${don}/>`;
    }
    return "";
  }).join("");
  kap.innerHTML = `<svg viewBox="${x0} ${y0} ${x1 - x0} ${y1 - y0}" preserveAspectRatio="xMidYMid meet" font-family="Arial, sans-serif"><defs>${desenler.join("")}</defs><g stroke-width="1">${parca}</g></svg>`;
  kap.querySelectorAll("g > polygon, g > line, g > circle").forEach((e) => e.setAttribute("vector-effect", "non-scaling-stroke"));
}

async function sablonKopyala(gorunus, dugme) {
  const b = dugme || $("sbKopyala"), d = $("sbDurum");
  b.disabled = true;
  d.dataset.tur = "";
  d.textContent = gorunus ? `${GORUNUS_AD[gorunus]} hazırlanıyor...` : "Şablon hazırlanıyor...";
  try {
    const v = await api("/api/panoya", { ...sablonGovde(), gorunus: gorunus || "" });
    if (gorunus) {  // tek görünüş: aynı panelin parçası, isim numarası ilerlemez
      d.dataset.tur = "tamam";
      d.textContent = v.kuru ? "Görünüş üretildi (kuru çalışma: panoya yazılmadı)." : `${v.ad} panoya kopyalandı. AutoCAD'de Ctrl+V bas, yerini tıkla; sol alt köşesi tıkladığın noktaya gelir.`;
      sablonDurum.kopyalanan = v.kuru ? null : true;
      katalogKopya = false;
      if ($("sbIndir")) { $("sbIndir").href = v.indir; $("sbIndir").classList.remove("gizli"); }
      b.disabled = false;
      return;
    }
    d.dataset.tur = "tamam";
    d.textContent = v.kuru ? "Şablon üretildi (kuru çalışma: panoya yazılmadı)." : `${v.ad} panoya kopyalandı. AutoCAD'de projene geç, Ctrl+V bas, yerini tıkla. Bu arada başka bir şey kopyalama.`;
    uyarilar(v.uyarilar);
    sablonDurum.kopyalanan = v.kuru ? null : ($("sbAd") ? $("sbAd").value : true);
    katalogKopya = false;
    b.textContent = "Panoya kopyala";
    if ($("sbIndir")) { $("sbIndir").href = v.indir; $("sbIndir").classList.remove("gizli"); }
    if ($("sbAd")) {  // sıradaki numarayı öner: -1 sonrası -2; kişi değiştirebilir
      const m = $("sbAd").value.match(/^(.*?)(\d+)\s*$/);
      if (m) { $("sbAd").value = m[1] + (+m[2] + 1); sablonDurum.ad = $("sbAd").value; sablonDurum.oneri = $("sbAd").value; sablonYenile(); d.dataset.tur = "tamam"; }
    }
  } catch (h) {
    d.dataset.tur = "hata";
    d.textContent = h.message;
  }
  b.disabled = false;
}

/** Ekrana dönünce: kopyalanan şablon hâlâ panoda mı? Başka bir kopyalama ezdiyse Ctrl+V başka şey yapıştırır. */
let katalogKopya = false;  // Katalog penceresinden kopyalandı: ezilirse bildirimle uyarılır
async function panoDenetle() {
  const sablonda = sablonDurum.kopyalanan && $("sbDurum");
  if (!sablonda && !katalogKopya) return;
  let v;
  try { v = await api("/api/pano"); } catch (h) { return; }
  if (!v.kopyalandi || v.duruyor) return;
  if (katalogKopya) {
    katalogKopya = false;
    sablonDurum.kopyalanan = null;
    return bildir("Pano değişti: sonradan başka bir şey kopyalanmış, Ctrl+V çizimi getirmez. Panoya kopyala'ya yeniden bas.", true);
  }
  const kopya = sablonDurum.kopyalanan;
  sablonDurum.kopyalanan = null;
  if ($("sbAd") && typeof kopya === "string" && $("sbAd").value === sablonDurum.oneri) {  // numara otomatik ilerlemişti: aynı şablon yeniden kopyalansın
    $("sbAd").value = kopya;
    sablonDurum.ad = kopya;
    sablonYenile();
  }
  $("sbDurum").dataset.tur = "hata";
  $("sbDurum").textContent = "Pano değişti: sonradan başka bir şey kopyalanmış, Ctrl+V şablonu getirmez. Panoya kopyala'ya yeniden bas.";
  $("sbKopyala").textContent = "Yeniden panoya kopyala";
}
window.addEventListener("focus", panoDenetle);
document.addEventListener("visibilitychange", () => { if (!document.hidden) panoDenetle(); });

// ---------- sonuç ----------
const DURUM_METNI = {
  birebir: (s) => ["Çizim bulundu", s.birebir.length > 1 ? `${s.birebir.length} çizim bu seçimle birebir tutuyor.` : "Bu seçimle birebir tutuyor."],
  uyarlama: () => ["Birebir çizim yok, uyarlanabilir çizim var", "Aynı ürünün çizimi; farkı aşağıda yazıyor. Kullanmadan önce çizimde düzelt."],
  benzer: () => ["Bu seçimin çizimi yok, benzer çizim var", "Aynı çizim değil. Başlangıç olarak kullanılabilir."],
  referans: () => ["Teknik çizim yok, yalnız referans var", "Katalog görselinden çıkarıldı. Teknik çizim olmadığı için baz alınmaz, ölçü alma. Gerçek DWG Tedarikçi A'dan istenecek."],
  yok: () => ["Bu seçimin çizimi yok", "Klasörde karşılığı yok. Varsa buradan çizim atayabilirsin."],
};

function sonucCiz() {
  $("sahne").classList.add("gizli");
  $("sonuc").classList.remove("gizli");
  const s = son.sonuc;
  const yalnizPdf = s.durum === "birebir" && s.birebir.every((c) => c.pdften);
  const detay = yalnizPdf && s.birebir.every((c) => c.pdften.detay);
  const sablon = yalnizPdf && s.birebir.every((c) => c.pdften.sablon);
  const [b, a] = detay ? ["Katalogdan çıkarılmış ölçeksiz şablon", "Tedarikçi A kataloğundaki detaydan üretildi. PDF'in kendi notu: ölçeksizdir. Şablon olarak kullan, ölçü alma."]
    : sablon ? ["Katalogdan çıkarılmış ölçeksiz şablon", "Tedarikçi A kataloğundaki çizimden üretildi. Ölçeksizdir, ölçü alma."]
    : DURUM_METNI[yalnizPdf ? "referans" : s.durum](s);
  $("durum").className = "durum " + (yalnizPdf ? "uyarlama" : s.durum);
  $("durum").innerHTML = `<div><h1 tabindex="-1">${esc(b)}</h1><p>${esc(a)}</p></div>
    <button class="dugme hayalet" id="ataAc">Bu seçime ${s.durum === "birebir" ? "başka " : ""}çizim ata</button>`;
  $("ataAc").addEventListener("click", ataPenceresi);
  const liste = [...s.birebir, ...s.uyarlama, ...(s.referans || []), ...s.benzer];
  sablonAc(liste, s);
  if (!liste.length) {
    $("sonucGovde").innerHTML = bosSonuc(s);
    $("sonucGovde").style.gridTemplateColumns = "minmax(0, 1fr)";
    return;
  }
  $("sonucGovde").style.gridTemplateColumns = "";
  cizimEkrani($("sonucGovde"), liste, s);
}

function bosSonuc(s) {
  const site = s.site;
  const gorsel = site && site.gorsel && site.gorsel[0];
  return `<div class="sonuc-sol bos-sonuc">
    <h2>${esc(s.urun || son.iz.map((x) => x.deger).join(" · "))}</h2>
    ${site ? `<p class="aciklama">Tedarikçi A'nın sayfasında yalnız görsel ve broşür var, AutoCAD dosyası yok.</p>
      <div class="dugmeler-yan" style="max-width:420px;margin:0 auto">${siteDugmeleri(site)}</div>
      ${gorsel ? `<div><img src="${esc(gorsel)}" alt="Tedarikçi A sitesindeki teknik görsel" onerror="this.remove()"></div>` : ""}` : ""}
    ${s.tip ? tipOlculeri(s.tip) : ""}
    <div class="bos-autocad">${autocadBlok(s.autocad, "Çizilecekse AutoCAD karşılığı")}${pdfBlok(s.pdf)}</div>
  </div>`;
}

function autocadBlok(k, baslik) {
  if (!k) return `<div class="bilgi"><h3>${baslik}</h3><div class="yol">Bu ürün için formatta kural yok.</div></div>`;
  const satir = k.katmanlar.map((a) => `<div class="katman">
      <span class="renk-kutu" style="background:${esc(a.rgb)}" aria-hidden="true"></span>
      <span class="katman-ad">${esc(a.ad)}</span>
      <span class="katman-oz">renk ${a.renk} · ${a.kalinlik == null ? "varsayılan" : a.kalinlik.toFixed(2).replace(".", ",") + " mm"}${a.cizgi !== "Continuous" ? " · " + esc(a.cizgi) : ""}</span>
      ${a.formatta ? "" : '<span class="rozet turuncu">formatta yok</span>'}</div>`).join("");
  return `<div class="bilgi autocad"><h3>${baslik}</h3>${satir}
    <div class="etiket-satir">Etiket: ${k.etiket ? `<code>${esc(k.etiket)}</code> <span class="soluk">${esc(k.etiket_dayanak)}</span>` : '<span class="soluk">çizimlerde yerleşik etiket görülmedi</span>'}</div>
    <div class="yol">Katmanlar: ${esc(k.dayanak)}${k.not ? ". " + esc(k.not) : ""}</div></div>`;
}

function pdfBlok(pdf) {
  if (!pdf || (!pdf.sayfalar.length && !pdf.detaylar.length)) return "";
  const sayfa = (n) => `<a href="/katalog.pdf#page=${n}" target="_blank" rel="noopener">s. ${n}</a>`;
  const kisa = pdf.detaylar.slice(0, 8).map((d) => `<li><a href="/katalog.pdf#page=${d.sayfa}" target="_blank" rel="noopener">${esc(d.baslik)}</a> <span class="soluk">s. ${d.sayfa}</span>${d.id ? ` · <a href="/indir/${d.id}?surum=format" download>DWG</a>` : ""}</li>`).join("");
  return `<div class="bilgi pdf-blok"><h3>Tedarikçi A kataloğu (PDF)</h3>
    ${pdf.sayfalar.length ? `<div>Ürün sayfaları: ${pdf.sayfalar.map(sayfa).join(", ")}</div>` : ""}
    ${kisa ? `<div class="soluk" style="margin-top:6px">Mimari detaylar (${pdf.detaylar.length})</div><ul>${kisa}</ul>` : ""}
    ${pdf.detaylar.length > 8 ? `<div class="soluk">ve ${pdf.detaylar.length - 8} detay daha</div>` : ""}</div>`;
}

function siteDugmeleri(site) {
  let h = `<a class="dugme hayalet" href="${esc(site.url)}" target="_blank" rel="noopener">Tedarikçi A sayfası</a>`;
  if (site.brosur && site.brosur[0]) h += `<a class="dugme hayalet" href="${esc(site.brosur[0])}" target="_blank" rel="noopener">Broşür (PDF)</a>`;
  return h;
}
function tipOlculeri(t) {
  const p = [];
  if (t.faydali) p.push(`Faydalı genişlik ${t.faydali} mm`);
  if (t.hadve_y) p.push(`Hadve yüksekliği ${t.hadve_y} mm`);
  if (t.hadve_n) p.push(`${t.hadve_n} hadve`);
  return p.length ? `<p class="aciklama" style="margin-top:12px">${esc(p.join(" · "))}</p>` : "";
}

/** Görüntüleyici + bilgi paneli. `s` varsa sihirbaz sonucu: site bilgisi ve atama kaldırma da gösterilir. */
function cizimEkrani(kap, liste, s) {
  kap.innerHTML = `<div class="sonuc-sol">
      ${liste.length > 1 ? `<div class="sekmecikler" role="group" aria-label="Çizimler">${liste.map((c, i) => `<button class="minik" data-i="${i}" aria-pressed="${i === 0}">
        <img loading="lazy" src="/onizleme/png/${c.id}.png" alt="">${esc(c.baslik)}</button>`).join("")}</div>` : ""}
      <div class="gorunum" data-gorunum><div class="yakinlastir">
        <button data-z="1.4" aria-label="Yakınlaştır">+</button><button data-z="0.7" aria-label="Uzaklaştır">−</button><button data-z="0">Sığdır</button>
      </div></div>
      <p class="onizleme-not">Tekerlekle yakınlaştır, sürükleyerek gez. Önizleme yaklaşıktır; yazı tipi farkı olabilir, ölçüyü DWG'den al.</p>
    </div>
    <div class="sonuc-sag" data-panel></div>`;
  const gorunum = kap.querySelector("[data-gorunum]");
  const panel = kap.querySelector("[data-panel]");
  const gezici = goruntuleyici(gorunum);
  const goster = (i) => {
    const c = liste[i];
    kap.querySelectorAll(".minik").forEach((m, j) => {
      m.classList.toggle("secili", j === i);
      m.setAttribute("aria-pressed", j === i);
    });
    panelCiz(panel, c, s, gezici);
  };
  kap.querySelectorAll(".minik").forEach((m) => m.addEventListener("click", () => goster(+m.dataset.i)));
  goster(0);
}

/** Orta tuşa basınca tarayıcı sayfayı kendisi kaydırmaya başlıyor (otomatik kaydırma); çizimde gezinirken sayfa da kayıyordu. */
function ortaTusKaydirmasin(el) {
  el.addEventListener("mousedown", (e) => { if (e.button === 1) e.preventDefault(); });
  el.addEventListener("auxclick", (e) => { if (e.button === 1) e.preventDefault(); });
}

function goruntuleyici(kap) {
  const img = document.createElement("img");
  img.alt = "Çizim önizlemesi";
  img.draggable = false;
  kap.appendChild(img);
  let gen = 0, yuk = 0, olcek = 1, x = 0, y = 0, surukle = null;
  const uygula = () => {
    img.style.width = gen * olcek + "px";
    img.style.height = yuk * olcek + "px";
    img.style.left = x + "px";
    img.style.top = y + "px";
  };
  const sigdir = () => {
    const k = kap.getBoundingClientRect();
    if (!gen || !k.width) return;
    olcek = Math.min((k.width - 16) / gen, (k.height - 16) / yuk);
    x = (k.width - gen * olcek) / 2;
    y = (k.height - yuk * olcek) / 2;
    uygula();
  };
  const buyut = (oran, mx, my) => {
    const yeni = Math.min(Math.max(olcek * oran, 0.05), 60);
    x = mx - ((mx - x) * yeni) / olcek;
    y = my - ((my - y) * yeni) / olcek;
    olcek = yeni;
    uygula();
  };
  img.addEventListener("load", () => {
    gen = img.naturalWidth || 1000;
    yuk = img.naturalHeight || 700;
    sigdir();
  });
  kap.addEventListener("wheel", (e) => {
    e.preventDefault();
    const k = kap.getBoundingClientRect();
    buyut(e.deltaY < 0 ? 1.2 : 1 / 1.2, e.clientX - k.left, e.clientY - k.top);
  }, { passive: false });
  ortaTusKaydirmasin(kap);
  kap.addEventListener("pointerdown", (e) => {
    if (e.target.closest(".yakinlastir")) return;
    if (e.button === 1) e.preventDefault();  // orta tuşla gezinme: AutoCAD'deki gibi
    surukle = { px: e.clientX, py: e.clientY, x, y };
    kap.setPointerCapture(e.pointerId);
    kap.classList.add("tasiniyor");
  });
  kap.addEventListener("pointermove", (e) => {
    if (!surukle) return;
    x = surukle.x + e.clientX - surukle.px;
    y = surukle.y + e.clientY - surukle.py;
    uygula();
  });
  const birak = () => { surukle = null; kap.classList.remove("tasiniyor"); };
  kap.addEventListener("pointerup", birak);
  kap.addEventListener("pointercancel", birak);
  kap.querySelector(".yakinlastir").addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    const z = +b.dataset.z;
    if (!z) return sigdir();
    const k = kap.getBoundingClientRect();
    buyut(z, k.width / 2, k.height / 2);
  });
  return {
    yukle(id, format) {
      const ad = format ? id + "_f" : id;
      kap.classList.toggle("koyu", !!format);
      img.onerror = () => { img.onerror = null; img.src = `/onizleme/png/${ad}.png`; };
      img.src = `/onizleme/svg/${ad}.svg`;
    },
  };
}

function panelCiz(panel, c, s, gezici, surum) {
  const cevrildi = c.cevrim && c.cevrim.durum === "tamam";
  surum = surum || (cevrildi ? "format" : "ozgun");
  const format = surum === "format";
  gezici.yukle(c.id, format);
  const [dy, dr] = DAYANAK[c.dayanak] || ["", ""];
  const yerler = c.kayitlar.map((r) => [r.marka, r.urun, r.tip].filter(Boolean).join(" · "));
  const site = s && s.site;
  panel.innerHTML = `
    <h2>${esc(c.baslik)}</h2>
    <div class="rozetler">
      <span class="rozet">${esc(c.tur)}</span>
      <span class="rozet ${dr}" title="Bu eşleşmenin dayanağı">${esc(dy)}</span>
      ${c.atama ? '<span class="rozet yesil">Elle atandı</span>' : ""}
      ${c.mukerrer_id ? '<span class="rozet turuncu">Mükerrer dosya</span>' : ""}
    </div>
    ${c.neden && !c.atama ? `<p class="neden">${esc(c.neden)}</p>` : ""}
    ${c.ozet ? `<p class="ozet">${esc(c.ozet)}</p>` : ""}
    ${cevrildi && !c.pdften ? `<div class="surum" role="group" aria-label="Çizim sürümü">
      <button data-surum="format" aria-pressed="${format}" class="${format ? "secili" : ""}">Formata uygun</button>
      <button data-surum="ozgun" aria-pressed="${!format}" class="${format ? "" : "secili"}">Özgün</button></div>` : ""}
    ${c.cevrim && c.cevrim.durum !== "tamam" ? `<p class="neden">Formata çevrilmedi. ${esc(c.cevrim.neden || "")}</p>` : ""}
    <div class="dugmeler">
      <button class="dugme ana" data-is="ac">AutoCAD'de aç${cevrildi && !c.pdften ? (format ? " (formatlı)" : " (özgün)") : ""}</button>
      <div class="dugmeler-yan">
        <a class="dugme hayalet" href="/indir/${c.id}?surum=${surum}" download>DWG indir</a>
        <button class="dugme hayalet" data-is="klasor">Klasörde göster</button>
      </div>
      ${c.pdften ? '<p class="neden">Katalog PDF\'inden çıkarıldı: teknik çizim sayılmadığı için projeye kopyalanmaz.</p>'
        : /\.dwg$/i.test(c.ad) ? `<button class="dugme hayalet tam" data-is="pano">Tüm çizimi panoya kopyala${cevrildi ? (format ? " (formatlı)" : " (özgün)") : ""}</button>` : ""}
      ${c.atama ? '<button class="dugme hayalet" data-is="kaldir">Atamayı kaldır</button>' : ""}
    </div>
    <div class="bilgi parca-kap gizli" data-parcalar><h3>Parçalar</h3>
      <p class="yol">Paftadan yalnız istediğin kesiti ya da detayı kopyala. Antet ve çerçeve parçalara girmez.</p>
      <div class="parcalar" data-parca-liste></div></div>
    ${autocadBlok(s ? s.autocad : c.autocad, "AutoCAD karşılığı")}
    ${cevrildi && format && !c.pdften ? `<div class="bilgi"><h3>Format çevirisi</h3>
      <div class="ciplik">${Object.entries(c.cevrim.dagilim).map(([k, v]) => `<span>${esc(k)}: ${v}</span>`).join("")}</div>
      <div class="yol" style="margin-top:6px">${c.cevrim.nesne} nesne, geometri farkı ${c.cevrim.fark}.${c.cevrim.belirsiz ? ` ${c.cevrim.belirsiz} nesnenin katmanı tahmin, çizimde kontrol et.` : ""}${c.cevrim.kaba ? " Kaba ayrım: ölçü ve yazı ayrıldı, kalan geometri ürünün ana katmanında; sac, profil ve kenet ayrılmadı." : ""}</div></div>` : ""}
    ${s ? pdfBlok(s.pdf) : ""}
    <div class="bilgi"><h3>Dosya</h3><div class="yol">${esc(c.yol)} · ${kb(c.boyut)}</div></div>
    <div class="bilgi"><h3>Karşılık geldiği seçim</h3>${yerler.map((y) => `<div>${esc(y)}</div>`).join("")}</div>
    ${c.olculer && c.olculer.length ? `<div class="bilgi"><h3>Çizimdeki ölçüler</h3><div class="ciplik">${c.olculer.slice(0, 24).map((o) => `<span>${esc(o)}</span>`).join("")}</div></div>` : ""}
    ${site ? `<div class="bilgi"><h3>Tedarikçi A teknik bilgileri</h3>
      ${site.teknik && site.teknik.length ? `<table class="teknik">${site.teknik.slice(0, 12).map((r) => `<tr><td>${esc(r[0])}</td><td>${esc(r.slice(1).join(" / "))}</td></tr>`).join("")}</table>` : ""}
      <div class="dugmeler-yan" style="margin-top:8px">${siteDugmeleri(site)}</div></div>` : ""}`;
  panel.querySelectorAll("[data-surum]").forEach((b) => b.addEventListener("click", () => panelCiz(panel, c, s, gezici, b.dataset.surum)));
  panel.querySelector('[data-is="ac"]').addEventListener("click", async (e) => {
    const dugme = e.currentTarget;
    dugme.disabled = true;
    acPopup("bekle", "AutoCAD açılıyor", c.baslik || c.ad);
    try {
      const v = await api("/api/ac", { id: c.id, surum });
      acPopup("tamam", v.kuru ? "Kopya hazır (kuru çalışma)" : "Çalışma kopyası açılıyor", v.kuru ? v.kopya : `AutoCAD birkaç saniye içinde gelir. Asıl dosya değişmez. Kopya: ${v.kopya}`);
    } catch (h) { acPopup("hata", "Çizim açılamadı", h.message); }
    dugme.disabled = false;
  });
  const kopyala = async (dugme, govde, ad) => {
    // İstek: üstte (Projeye aktarım) eğim yazılıysa alttaki çizim ve parçaları da o eğimle gelir
    const egim = s && $("sbEgim") && $("sbEgim").value.trim() && $("sbEgim").value.trim() !== "0" ? { egim: $("sbEgim").value.trim(), egim_birim: $("sbEgimBirim").value, egim_yon: $("sbEgimYon").value } : {};
    dugme.disabled = true;
    acPopup("bekle", "Panoya kopyalanıyor", ad);
    try {
      const v = await api("/api/panoya", { ...govde, ...egim });
      katalogKopya = !v.kuru;
      sablonDurum.kopyalanan = null;  // panoda artık şablon değil bu çizim var
      const egimNot = egim.egim ? ` Eğim ${egim.egim_birim === "derece" ? egim.egim + "°" : "%" + egim.egim} (${egim.egim_yon === "sol" ? "sola" : "sağa"} yükselen) uygulandı.` : "";
      acPopup("tamam", v.kuru ? "Kopya hazır (kuru çalışma: panoya yazılmadı)" : "Panoya kopyalandı",
        `${v.ad || ad}.${egimNot} AutoCAD'de projene geç, Ctrl+V bas, yerini tıkla. Bu arada başka bir şey kopyalama.${(v.uyarilar || []).length ? " " + v.uyarilar.join(" ") : ""}`);
    } catch (h) { acPopup("hata", "Panoya kopyalanamadı", h.message); }
    dugme.disabled = false;
  };
  const panoDugme = panel.querySelector('[data-is="pano"]');
  if (panoDugme) panoDugme.addEventListener("click", () => kopyala(panoDugme, { cizim_id: c.id, oldugu_gibi: true, surum }, c.baslik || c.ad));
  if (!c.pdften && /\.dwg$/i.test(c.ad)) parcaListesi(panel, c, kopyala);
  panel.querySelector('[data-is="klasor"]').addEventListener("click", async () => {
    try { await api("/api/klasor", { id: c.id }); } catch (h) { bildir(h.message, true); }
  });
  const kaldir = panel.querySelector('[data-is="kaldir"]');
  if (kaldir) kaldir.addEventListener("click", async () => {
    try {
      await api("/api/ata_kaldir", { cevaplar: son.cevaplar, cizim_id: c.id });
      bildir("Atama kaldırıldı");
      ilerle();
    } catch (h) { bildir(h.message, true); }
  });
}

/** Paftanın ayrı kopyalanabilen parçaları (kesit, detay): küçük resim + ad + düğme. Tek parçalı çizimde bölüm görünmez. */
async function parcaListesi(panel, c, kopyala) {
  let v;
  try { v = await api(`/api/parcalar/${c.id}`); } catch (h) { return; }
  const kap = panel.querySelector("[data-parcalar]");
  if (!kap || !v.parcalar.length) return;
  kap.classList.remove("gizli");
  kap.querySelector("[data-parca-liste]").innerHTML = v.parcalar.map((p) => `<div class="parca">
      <img loading="lazy" src="/onizleme/parca/${c.id}_${p.no}.png" alt="${esc(p.ad)} önizlemesi">
      <span class="parca-ad">${esc(p.ad)}</span>
      <button class="dugme hayalet" data-parca="${p.no}">Panoya kopyala</button></div>`).join("")
    + (v.kaynak === "ozgun" ? '<p class="yol">Parçalar çizimin özgün halinden.</p>' : "");
  kap.querySelectorAll("[data-parca]").forEach((b) => b.addEventListener("click", () => {
    const p = v.parcalar.find((x) => x.no === +b.dataset.parca);
    kopyala(b, { cizim_id: c.id, oldugu_gibi: true, parca: p.no }, `${c.baslik} · ${p.ad}`);
  }));
}

// ---------- atama penceresi ----------
async function katalogYukle() {
  if (!katalog) katalog = await api("/api/katalog");
  return katalog;
}
async function ataPenceresi() {
  const k = await katalogYukle();
  $("pencereBaslik").textContent = "Bu seçime çizim ata: " + son.iz.map((x) => x.deger).join(" · ");
  $("pencereIc").innerHTML = `<label class="gizli-etiket" for="ataAra">Çizim ara</label>
    <input id="ataAra" type="search" placeholder="Ara: ürün, dosya adı, çizimdeki yazı"><div class="izgara" id="ataIzgara"></div>`;
  const ciz = () => {
    const q = trKucuk($("ataAra").value);
    const liste = k.cizimler.filter((c) => !c.mukerrer_id && (!q || c.arama.includes(q)));
    $("ataIzgara").innerHTML = kartlar(liste) || `<div class="bos-liste">Eşleşen çizim yok.</div>`;
  };
  $("ataAra").addEventListener("input", ciz);
  $("ataIzgara").addEventListener("click", async (e) => {
    const b = e.target.closest(".kart");
    if (!b) return;
    try {
      await api("/api/ata", { cevaplar: son.cevaplar, cizim_id: b.dataset.id });
      $("pencere").close();
      bildir("Çizim bu seçime atandı");
      ilerle();
    } catch (h) { bildir(h.message, true); }
  });
  ciz();
  $("pencere").showModal();
}
$("pencereKapat").addEventListener("click", () => $("pencere").close());
$("pencere").addEventListener("click", (e) => { if (e.target === $("pencere")) $("pencere").close(); });

// ---------- katalog ----------
function kartlar(liste) {
  return liste.map((c) => {
    const [dy, dr] = DAYANAK[c.dayanak] || ["", ""];
    return `<button class="kart" data-id="${c.id}">
      <img loading="lazy" src="/onizleme/png/${c.id}.png" alt="">
      <span class="ad">${esc(c.baslik)}</span>
      <span class="yer">${esc(c.marka)} · ${esc(c.alt_kategori)}</span>
      <span class="rozetler" style="margin:2px 0 0">
        ${c.dayanak === "kontrol" ? `<span class="rozet ${dr}">${esc(dy)}</span>` : ""}
        ${c.mukerrer_id ? '<span class="rozet turuncu">Mükerrer</span>' : ""}
        ${c.pdften ? `<span class="rozet turuncu">${c.pdften.detay || c.pdften.sablon ? "Ölçeksiz şablon" : "Referans"}</span>` : c.cevrim && c.cevrim.durum === "tamam" ? '<span class="rozet yesil">Formatlı</span>' : ""}
        ${c.hata ? '<span class="rozet kirmizi">Hatalı</span>' : ""}
      </span></button>`;
  }).join("");
}
async function katalogCiz() {
  const k = await katalogYukle();
  const kategoriler = [...new Set(k.cizimler.map((c) => c.kategori))];
  $("kategoriCip").innerHTML = ["", ...kategoriler].map((a) => `<button class="cip ${a === katKategori ? "etkin" : ""}" data-k="${esc(a)}">${esc(a || "Tümü")}</button>`).join("");
  const q = trKucuk($("ara").value);
  const yalniz = $("yalnizKontrol").checked;
  const liste = k.cizimler.filter((c) => (!katKategori || c.kategori === katKategori) && (!yalniz || c.dayanak === "kontrol") && (!q || c.arama.includes(q)));
  $("katalogAdet").textContent = `${liste.length} / ${k.cizimler.length} çizim`;
  $("izgara").innerHTML = kartlar(liste) || `<div class="bos-liste">Eşleşen çizim yok.</div>`;
}
$("ara").addEventListener("input", katalogCiz);
$("yalnizKontrol").addEventListener("change", katalogCiz);
$("kategoriCip").addEventListener("click", (e) => {
  const b = e.target.closest(".cip");
  if (!b) return;
  katKategori = b.dataset.k;
  katalogCiz();
});
$("izgara").addEventListener("click", async (e) => {
  const b = e.target.closest(".kart");
  if (!b) return;
  const c = katalog.cizimler.find((x) => x.id === b.dataset.id);
  $("pencereBaslik").textContent = c.baslik;
  $("pencere").showModal();
  $("pencereIc").innerHTML = `<div class="sonuc-gövde"></div>`;
  cizimEkrani($("pencereIc").firstChild, [c], null);
});

// ---------- eksikler ----------
async function eksikCiz() {
  const satir = await api("/api/kapsam");
  const say = (d) => satir.filter((x) => x.durum === d).length;
  const refUrun = new Map(satir.filter((x) => x.referans_proje !== null).map((x) => [x.urun, x.referans_proje]));
  const refVar = [...refUrun.values()].filter(Boolean).length;
  $("eksikOzet").textContent = `Tedarikçi A'nın ${satir.length} ürün / tip / desen seçiminde: ${say("tam")} tam, ${say("kismi")} kalınlığı eksik, ${say("pdf")} ölçeksiz şablon, ${say("referans")} yalnız referans, ${say("yok")} çizimi yok. Referans proje dosyası: ${refUrun.size} üründen ${refVar} tanesinde var; hazır olunca "Referans Projeler" klasörüne ürün adıyla koyulur (ör. Kombi Panel.dwg).`;
  const gruplar = {};
  for (const x of satir) (gruplar[x.alt_kategori] ||= []).push(x);
  const rozet = { tam: ["Tam", "yesil"], kismi: ["Kalınlık eksik", "turuncu"], pdf: ["Ölçeksiz şablon", "turuncu"], referans: ["Yalnız referans", "turuncu"], yok: ["Çizim yok", "kirmizi"] };
  $("eksikTablo").innerHTML = Object.entries(gruplar).map(([ad, l]) => `<h2>${esc(ad)}</h2><table>
    <thead><tr><th>Ürün</th><th>Tip</th><th>Desen</th><th>Durum</th><th>Çizim</th><th>Eksik kalınlık (mm)</th><th>Referans proje</th><th></th></tr></thead><tbody>
    ${l.map((x) => `<tr><td>${esc(x.urun)}</td><td>${esc(x.tip)}</td><td>${esc(x.desen || "")}</td>
      <td><span class="rozet ${rozet[x.durum][1]}">${rozet[x.durum][0]}</span></td><td class="sayi">${x.cizim}</td>
      <td class="sayi">${esc(x.kalinlik_eksik.join(", "))}</td>
      <td>${x.referans_proje === null ? "" : x.referans_proje ? '<span class="rozet yesil">Var</span>' : `<span class="rozet turuncu" title="Beklenen dosya: ${esc(x.referans_proje_ad)}">Yok</span>`}</td>
      <td><button class="baglanti" data-c='${esc(JSON.stringify(x.cevaplar))}'>Seçimi aç</button></td></tr>`).join("")}
    </tbody></table>`).join("");
}
$("eksikTablo").addEventListener("click", (e) => {
  const b = e.target.closest("[data-c]");
  if (!b) return;
  secim = JSON.parse(b.dataset.c);
  bolumAc("sihirbaz");
  ilerle();
});

// ---------- dusum ----------
let dusumZaman;
function dusumGovde() {
  const v = (id) => $(id).value.trim();
  return { sekil: document.querySelector('input[name="mnSekil"]:checked').value, en: v("mnEn") || "1000", yukseklik: v("mnYuk") || "2200",
    cap: v("mnCap") || "600", desen: $("mnDesen").value, olcek: v("mnOlcek"), seffaflik: v("mnSef") };
}
function dusumYenile() {
  const sekil = dusumGovde().sekil;
  document.querySelectorAll("#bolumDusum [data-sekil]").forEach((e) => e.classList.toggle("gizli", e.dataset.sekil !== sekil));
  clearTimeout(dusumZaman);
  dusumZaman = setTimeout(async () => {
    try {
      const p = await api("/api/dusum", dusumGovde());
      $("mnAlan").innerHTML = `${esc(p.olcu)} · Alan <strong>${sayiTr(p.alan, 3)} m²</strong> · Tarama ${esc(p.desen)}, ölçek ${sayiTr(p.olcek, 1)}${p.olcek_otomatik ? " (otomatik)" : ""}`;
      if ($("mnDurum").dataset.olcu) { $("mnDurum").textContent = ""; $("mnDurum").dataset.tur = ""; delete $("mnDurum").dataset.olcu; }
      $("mnKopyala").disabled = false;
      cizimSvg($("mnResim"), p.nesneler, p.katmanlar);
    } catch (h) {
      $("mnDurum").textContent = h.message; $("mnDurum").dataset.tur = "hata"; $("mnDurum").dataset.olcu = "1";
      $("mnKopyala").disabled = true;
    }
  }, 150);
}
document.querySelectorAll("#bolumDusum input, #bolumDusum select").forEach((e) => e.addEventListener(e.type === "radio" || e.tagName === "SELECT" ? "change" : "input", dusumYenile));
ortaTusKaydirmasin($("mnResim"));
$("mnKopyala").addEventListener("click", async () => {
  const b = $("mnKopyala"), d = $("mnDurum");
  b.disabled = true;
  d.dataset.tur = "";
  d.textContent = "Düşüm hazırlanıyor...";
  try {
    const v = await api("/api/dusum_panoya", dusumGovde());
    d.dataset.tur = "tamam";
    d.textContent = v.kuru ? "Düşüm üretildi (kuru çalışma: panoya yazılmadı)." : `${v.ad} panoya kopyalandı (alan ${sayiTr(v.alan, 3)} m²). AutoCAD'de Ctrl+V bas, yerini tıkla.`;
    $("mnIndir").href = v.indir;
    $("mnIndir").classList.remove("gizli");
    katalogKopya = !v.kuru;  // ezilirse bildirimle uyarılır
    sablonDurum.kopyalanan = null;
  } catch (h) {
    d.dataset.tur = "hata";
    d.textContent = h.message;
  }
  b.disabled = false;
});

// ---------- sekmeler ----------
function bolumAc(ad) {
  document.querySelectorAll(".sekme").forEach((s) => {
    const etkin = s.dataset.bolum === ad;
    s.classList.toggle("etkin", etkin);
    if (etkin) s.setAttribute("aria-current", "page"); else s.removeAttribute("aria-current");
  });
  $("bolumSihirbaz").classList.toggle("gizli", ad !== "sihirbaz");
  $("bolumKatalog").classList.toggle("gizli", ad !== "katalog");
  $("bolumEksik").classList.toggle("gizli", ad !== "eksik");
  $("bolumDusum").classList.toggle("gizli", ad !== "dusum");
  if (ad === "dusum") dusumYenile();
  if (ad === "katalog") katalogCiz().catch((h) => bildir(h.message, true));
  if (ad === "eksik") eksikCiz().catch((h) => bildir(h.message, true));
}
document.querySelectorAll(".sekme").forEach((s) => s.addEventListener("click", () => bolumAc(s.dataset.bolum)));

ilerle();
