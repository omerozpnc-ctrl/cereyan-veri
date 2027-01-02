// Resmi fiyat ve kampanya sayfalarını tarayıcıda okur; sayfadaki fiyat kümesini / kampanya satırlarını çıkarır.
// Kullanım: node scripts/sayfa_oku.js <depo> <cikti.json>
// Çıktı: {"fiyat": {ağ: {"s": [8.99, 10.9]} | {"hata": "..."}}, "kampanya": {id: {"l": ["satır", ...]} | {"hata": "..."}}}
//        "ek": {ağ: {"l": [...]}} — işgal/bekleme ücreti satırları (kaynak/ek_ucret.json'daki sayfalar)
// Engel, insan kontrolü ya da sertifika hatası veren site AŞILMAZ; "hata" yazılır.
const {chromium} = require('playwright'), fs = require('fs');
const [depo, cikti] = process.argv.slice(2);
const P = JSON.parse(fs.readFileSync(depo + '/prices.json')), C = JSON.parse(fs.readFileSync(depo + '/camps.json'));
const elle = Object.keys(JSON.parse(fs.readFileSync(depo + '/dogrulama.json')));
const is = [], ISCI = +process.env.ISCI || 6, YALNIZ = (process.env.YALNIZ || '').split(',').filter(Boolean);
for (const [ad, k] of Object.entries(P.PSRC))
  if (k.url && k.st !== 'user' && !k.kaynak && !elle.includes(ad)) is.push({tur: 'fiyat', ad, url: 'https://' + k.url});
const EK = JSON.parse(fs.readFileSync(depo + '/kaynak/ek_ucret.json')).ag, yalin = u => u.replace(/^(https?:\/\/)?(www\.)?/, '').split('#')[0].replace(/\/$/, '');
// Ek ücret fiyat sayfasındaysa aynı okumadan çıkarılır; başka sayfadaysa o sayfa ayrıca açılır.
const ekAyni = ad => EK[ad] && P.PSRC[ad] && yalin(EK[ad].url) === yalin(P.PSRC[ad].url);
for (const [ad, k] of Object.entries(EK))
  if (k.st !== 'bilinmiyor' && ad !== 'Tesla' && !elle.includes(ad) && !(ekAyni(ad) && is.some(x => x.ad === ad))) is.push({tur: 'ek', ad, url: 'https://' + k.url});
for (const c of C) if (c.url) is.push({tur: 'kampanya', ad: c.id, url: c.url});

const PARA = '(?:₺|TL|TRY|kr)', SAYI = '(\\d{1,2}(?:[.,]\\d{1,2})?)(?![\\d.,]*\\d)';
// Fiyat: para birimine ya da kWh'ye bitişik 3-40 arası sayı (KDV, kW, dakika ücretleri kümeye girse de zararı yok: küme her gün aynı kalmalı).
function fiyatlar(t) {
  const s = new Set();
  for (const re of [new RegExp('(?<![\\d.,])' + SAYI + '.{0,12}?(?:' + PARA + '|kWh)', 'gi'), new RegExp('(?:' + PARA + '|kWh).{0,12}?(?<![\\d.,])' + SAYI, 'gi')])
    for (let m; (m = re.exec(t)); re.lastIndex = m.index + 1) { const x = parseFloat(m[1].replace(',', '.')); if (x >= 3 && x <= 40) s.add(x); }
  return [...s].sort((a, b) => a - b);
}
// Bu sayfaların düz HTML'inde fiyat hazır; tarayıcı açmadan, kimliğini gizlemeyen sade bir istekle (curl) okunur.
// Site isteği reddederse ısrar edilmez, "hata" yazılır. Yeni ağ eklemeden önce düz HTML'deki fiyatın tarayıcıda görünenle aynı olduğunu doğrula.
const DUZ = ['Migen Enerji', 'Desa Enerji', 'Tcdd Teknik'];
function duzOku(url) {
  return new Promise(ok => require('child_process').execFile('curl', ['-sSfL', '-m', '25', url], {maxBuffer: 2e7}, (e, t) => {
    if (e) return ok({hata: 'düz okuma: ' + (e.message.match(/curl: .*/) || ['hata'])[0].slice(0, 80)});
    const metin = t.replace(/<(script|style)[\s\S]*?<\/\1>/gi, ' ').replace(/\s+/g, ' ').replace(/<\/?(p|div|li|ul|td|tr|h\d|br|section)\b[^>]*>/gi, '\n').replace(/<[^>]+>/g, ' ').replace(/&nbsp;/g, ' ');
    ok({metin, s: fiyatlar(metin.replace(/\s+/g, ' '))});
  }));
}
const satirlar = t => [...new Set(t.split('\n').map(x => x.replace(/\s+/g, ' ').trim()).filter(x => x.length > 40 && !/çerez|cookie/i.test(x)))];

// İşgal/bekleme ücreti satırları. Tablo hücresi gibi kısa satır, bir önceki ve iki sonraki satırla birlikte alınır (tutar iki satır aşağıda olabiliyor).
const EKRE = /işgal|İşgal|İŞGAL|[Dd]akika|DAKİKA|\bdk\b|[Bb]ekleme|BEKLEME|[Pp]ark ücret|ek ücret|ilave/;
function ekSatir(t) {
  const L = t.split('\n').map(x => x.replace(/\s+/g, ' ').trim()).filter(Boolean), s = new Set();
  L.forEach((x, i) => { if (EKRE.test(x) || /^(AC|DC) ?(\d+ ?(TL|₺) ?){2,}/.test(x)) s.add(x.length < 30 ? L.slice(Math.max(0, i - 1), i + 3).map(y => y.slice(0, 120)).join(' ¦ ') : x.slice(0, 600)); });
  return [...s];
}
if (YALNIZ.length) is.splice(0, is.length, ...is.filter(x => YALNIZ.includes(x.ad)));  // deneme için

(async () => {
  const out = {fiyat: {}, kampanya: {}, ek: {}};
  // Her işçinin kendi tarayıcısı var: biri çökerse yalnız o sayfa etkilenir, tarayıcı yeniden açılır.
  async function oku(isci, {tur, ad, url}) {
    if (tur === 'fiyat' && DUZ.includes(ad)) {
      const {metin, s, hata} = await duzOku(url);
      if (hata) return {hata};
      if (ekAyni(ad)) { const l = ekSatir(metin); out.ek[ad] = l.length ? {l} : {hata: 'ek ücret görünmüyor'}; }
      return s.length ? {s} : {hata: 'fiyat görünmüyor'};
    }
    let p;
    try {
      if (!isci.b || !isci.b.isConnected() || ++isci.n > 12) {
        if (isci.b) isci.b.close().catch(() => {});
        isci.n = 0; isci.b = await chromium.launch();
        isci.c = await isci.b.newContext({locale: 'tr-TR', timezoneId: 'Europe/Istanbul'});
      }
      p = await isci.c.newPage();
      const r = await p.goto(url, {waitUntil: 'domcontentloaded', timeout: 30000});
      if (r && r.status() >= 400) return {hata: 'HTTP ' + r.status()};
      // Bazı siteler önce eski fiyatı gösterip güncelini sonradan yüklüyor (Voltrun, Magicline): ağ durulana kadar bekle.
      await p.waitForLoadState('networkidle', {timeout: 12000}).catch(() => {});
      await p.waitForTimeout(3000);
      for (let i = 0; i < 15; i++) { await p.mouse.wheel(0, 900); await p.waitForTimeout(150); }  // sayaçla gelen fiyatlar görünür olsun
      await p.waitForTimeout(2500);
      let t = await p.innerText('body');
      if (tur === 'kampanya') { const l = satirlar(t); return l.length ? {l} : {hata: 'boş sayfa'}; }
      if (tur === 'ek') { const l = ekSatir(t); return l.length ? {l} : {hata: 'ek ücret görünmüyor'}; }
      if (ekAyni(ad)) { const l = ekSatir(t); out.ek[ad] = l.length ? {l} : {hata: 'ek ücret görünmüyor'}; }
      t = t.replace(/(₺\s*\n\s*\d{1,2})\s*\n\s*(\d{2})(?=\s*\n)/g, '$1,$2');  // kuruşu ayrı satıra yazan siteler
      t += '\n' + await p.evaluate(() => [...document.querySelectorAll('[aria-label]')].map(e => e.getAttribute('aria-label')).map(x => /^\d{1,2}[.,]\d{1,2}$/.test(x) ? x + ' ₺' : x).join('\n'));
      const s = fiyatlar(t.replace(/\s+/g, ' '));
      return s.length ? {s} : {hata: 'fiyat görünmüyor'};
    } catch (e) { if (!p) isci.n = 99; return {hata: e.message.split('\n')[0].slice(0, 90)}; } finally { if (p) await p.close().catch(() => {}); }
  }
  const tur = async liste => { const q = [...liste]; await Promise.all(Array.from({length: ISCI}, async () => {
    let i = {n: 0};
    for (let x; (x = q.shift());) {
      // Donan sayfa bütün işi bekletmesin: 60 saniyede bitmezse tarayıcı kapatılıp geçilir.
      let z; const sinir = new Promise(r => { z = setTimeout(() => r({hata: 'zaman aşımı'}), 60000); });
      const o = out[x.tur][x.ad] = await Promise.race([oku(i, x), sinir]); clearTimeout(z);
      if (process.env.CI) console.log(x.ad, o.hata || 'okundu', Math.round(process.uptime()) + ' sn');
      if (o.hata === 'zaman aşımı') { const b = i.b; i = {n: 0}; if (b) b.close().catch(() => {}); }
    }
    if (i.b) i.b.close().catch(() => {});  // beklenmez: kapanışı donan tarayıcı işi durdurmasın
  })); };
  await tur(is);
  // Açılmayanı bir kez daha dene; bazı siteler yalnız www'li adreste çalışıyor.
  await tur(is.filter(x => out[x.tur][x.ad].hata).map(x => ({...x, url: x.url.replace(/^https:\/\/(?!www\.)([^/.]+\.com(?:\.tr)?(?:\/|$))/, 'https://www.$1')})));
  for (const ad of Object.keys(EK)) if (ekAyni(ad) && !out.ek[ad] && out.fiyat[ad]) out.ek[ad] = {hata: out.fiyat[ad].hata || 'okunamadı'};
  fs.writeFileSync(cikti, JSON.stringify(out, null, 1));
  for (const k in out) { const v = Object.values(out[k]); console.log(k, 'okunan', v.filter(x => !x.hata).length, '/', v.length); }
  process.exit(0);
})();
