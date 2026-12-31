// Resmi fiyat ve kampanya sayfalarını tarayıcıda okur; sayfadaki fiyat kümesini / kampanya satırlarını çıkarır.
// Kullanım: node scripts/sayfa_oku.js <depo> <cikti.json>
// Çıktı: {"fiyat": {ağ: {"s": [8.99, 10.9]} | {"hata": "..."}}, "kampanya": {id: {"l": ["satır", ...]} | {"hata": "..."}}}
// Engel, insan kontrolü ya da sertifika hatası veren site AŞILMAZ; "hata" yazılır.
const {chromium} = require('playwright'), fs = require('fs');
const [depo, cikti] = process.argv.slice(2);
const P = JSON.parse(fs.readFileSync(depo + '/prices.json')), C = JSON.parse(fs.readFileSync(depo + '/camps.json'));
const elle = Object.keys(JSON.parse(fs.readFileSync(depo + '/dogrulama.json')));
const is = [], ISCI = +process.env.ISCI || 6, YALNIZ = (process.env.YALNIZ || '').split(',').filter(Boolean);
for (const [ad, k] of Object.entries(P.PSRC))
  if (k.url && k.st !== 'user' && !k.kaynak && !elle.includes(ad)) is.push({tur: 'fiyat', ad, url: 'https://' + k.url});
for (const c of C) if (c.url) is.push({tur: 'kampanya', ad: c.id, url: c.url});

const PARA = '(?:₺|TL|TRY|kr)', SAYI = '(\\d{1,2}(?:[.,]\\d{1,2})?)(?![\\d.,]*\\d)';
// Fiyat: para birimine ya da kWh'ye bitişik 3-40 arası sayı (KDV, kW, dakika ücretleri kümeye girse de zararı yok: küme her gün aynı kalmalı).
function fiyatlar(t) {
  const s = new Set();
  for (const re of [new RegExp('(?<![\\d.,])' + SAYI + '.{0,12}?(?:' + PARA + '|kWh)', 'gi'), new RegExp('(?:' + PARA + '|kWh).{0,12}?(?<![\\d.,])' + SAYI, 'gi')])
    for (let m; (m = re.exec(t)); re.lastIndex = m.index + 1) { const x = parseFloat(m[1].replace(',', '.')); if (x >= 3 && x <= 40) s.add(x); }
  return [...s].sort((a, b) => a - b);
}
const satirlar = t => [...new Set(t.split('\n').map(x => x.replace(/\s+/g, ' ').trim()).filter(x => x.length > 40 && !/çerez|cookie/i.test(x)))];

if (YALNIZ.length) is.splice(0, is.length, ...is.filter(x => YALNIZ.includes(x.ad)));  // deneme için

(async () => {
  const out = {fiyat: {}, kampanya: {}};
  // Her işçinin kendi tarayıcısı var: biri çökerse yalnız o sayfa etkilenir, tarayıcı yeniden açılır.
  async function oku(isci, {tur, url}) {
    let p;
    try {
      if (!isci.b || !isci.b.isConnected() || ++isci.n > 12) {
        if (isci.b) await isci.b.close().catch(() => {});
        isci.n = 0; isci.b = await chromium.launch();
        isci.c = await isci.b.newContext({locale: 'tr-TR', timezoneId: 'Europe/Istanbul'});
      }
      p = await isci.c.newPage();
      const r = await p.goto(url, {waitUntil: 'domcontentloaded', timeout: 30000});
      if (r && r.status() >= 400) return {hata: 'HTTP ' + r.status()};
      await p.waitForTimeout(5000);
      for (let i = 0; i < 15; i++) { await p.mouse.wheel(0, 900); await p.waitForTimeout(150); }  // sayaçla gelen fiyatlar görünür olsun
      await p.waitForTimeout(2500);
      let t = await p.innerText('body');
      if (tur === 'kampanya') { const l = satirlar(t); return l.length ? {l} : {hata: 'boş sayfa'}; }
      t += '\n' + await p.evaluate(() => [...document.querySelectorAll('[aria-label]')].map(e => e.getAttribute('aria-label')).join('\n'));
      const s = fiyatlar(t.replace(/\s+/g, ' '));
      return s.length ? {s} : {hata: 'fiyat görünmüyor'};
    } catch (e) { if (!p) isci.n = 99; return {hata: e.message.split('\n')[0].slice(0, 90)}; } finally { if (p) await p.close().catch(() => {}); }
  }
  const tur = async liste => { const q = [...liste]; await Promise.all(Array.from({length: ISCI}, async () => {
    const i = {n: 0};
    for (let x; (x = q.shift());) out[x.tur][x.ad] = await oku(i, x);
    if (i.b) await i.b.close().catch(() => {});
  })); };
  await tur(is);
  await tur(is.filter(x => out[x.tur][x.ad].hata));  // bir kez daha dene
  fs.writeFileSync(cikti, JSON.stringify(out, null, 1));
  for (const k in out) { const v = Object.values(out[k]); console.log(k, 'okunan', v.filter(x => !x.hata).length, '/', v.length); }
})();
