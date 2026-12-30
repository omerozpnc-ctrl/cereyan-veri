// Resmi istasyon haritası okunmayan ağların sitelerinde yeni kaynak arar (haftada bir).
// Kullanım: node scripts/harita_ara.js <depo> [gövdelerin yazılacağı klasör]
// Ağ listesi: data.json'daki ağlardan resmi_haritalar.py / istasyon_denetle.py'nin okumadıkları; site adresi psrc.url.
// Sayfa ve istasyon/harita bağlantıları açılır, en az 8 farklı Türkiye koordinatı taşıyan yanıtlar yazılır.
// Bilinen bulgular kaynak/harita_arama.json'da durur; yalnızca yeni çıkanlar "YENİ" diye yazdırılır.
// Giriş isteyen ya da insan kontrolü gösteren siteler aşılmaz, "engelli" yazılır.
const {chromium} = require('playwright'), fs = require('fs'), path = require('path');
const depo = process.argv[2], cikti = process.argv[3], durumYolu = path.join(depo, 'kaynak/harita_arama.json');
const oku = f => JSON.parse(fs.readFileSync(path.join(depo, f), 'utf8'));
const d = oku('data.json'), py = fs.readFileSync(path.join(depo, 'scripts/resmi_haritalar.py'), 'utf8');
const okunan = new Set(['Trugo', 'Dicle Kök', ...[...py.slice(py.indexOf('KAYNAK = {')).matchAll(/^ {4}"([^"]+)": \(/gm)].map(m => m[1])]);
const eski = fs.existsSync(durumYolu) ? JSON.parse(fs.readFileSync(durumYolu, 'utf8')) : {ag: {}};
const say = {}; for (const r of d.stations.rows) say[r[2]] = (say[r[2]] || 0) + 1;
const site = {...(eski.site || {})};
for (const n in say) { const u = (d.psrc[n] || {}).url; if (!site[n] && u) site[n] = 'https://' + u.replace(/^https?:\/\//, '').split('/')[0] + '/'; }
const liste = Object.keys(say).filter(n => !okunan.has(n)).sort((a, b) => say[b] - say[a]);
// Yan yana enlem-boylam (ya da boylam-enlem) çiftleri; çizim yolları ve ölçüler sayılmaz.
const E = '(?:3[5-9]|4[0-2])[.,]\\d{4,}', B = '(?:2[6-9]|3\\d|4[0-4])[.,]\\d{4,}', AR = '[^\\d<>.-]{1,40}';
const kord = ham => { const s = new Set(), t = ham.replace(/["'`][Mm]\s?-?\d[^"'`]{20,}["'`]/g, ''); for (const rx of [`(?<![\\d.-])${E}${AR}${B}`, `(?<![\\d.-])${B}${AR}${E}`])
  for (const m of t.matchAll(new RegExp(rx, 'g'))) { s.add(m[0]); if (s.size > 5000) break; } return s.size; };
const sade = u => u.split('?')[0].slice(0, 160);
(async () => {
  const b = await chromium.launch(), q = liste.filter(n => site[n]), son = {}, T0 = Date.now();
  const isci = async () => {
    while (q.length && Date.now() - T0 < 480e3) {
      const n = q.shift(), r = son[n] = {istasyon: say[n], bulgu: [], durum: 'kaynak yok'};
      const c = await b.newContext({locale: 'tr-TR', serviceWorkers: 'block'});
      await c.route(/\.(png|jpe?g|webp|gif|svg|woff2?|mp4)(\?|$)/, x => x.abort());
      const gor = new Set();
      c.on('response', async z => { try {
        const t = z.request().resourceType(), u = z.url();
        if (!['xhr', 'fetch', 'document', 'script'].includes(t) || gor.has(u) || /google|gstatic|facebook|hotjar|clarity|yandex|openstreetmap|mapbox|cookie|yastatic|youtube|font-awesome/.test(u)) return;
        gor.add(u); const x = await z.text(), g = kord(x);
        if (g >= (t === 'script' ? 20 : 8)) {
          r.bulgu.push({adet: g, tur: z.request().method(), url: sade(u)});
          if (cikti) fs.writeFileSync(path.join(cikti, n.replace(/[^\wçğıöşüÇĞİÖŞÜ]/g, '_') + '_' + r.bulgu.length + '.txt'), x);
        }
      } catch (e) {} });
      const p = await c.newPage();
      try {
        const y = await p.goto(site[n], {timeout: 20000, waitUntil: 'domcontentloaded'}); await p.waitForTimeout(3000);
        if (y && [401, 403, 429].includes(y.status())) r.durum = 'engelli';
        const a = await p.evaluate(() => [...document.querySelectorAll('a[href]')].map(e => [e.href, (e.innerText || '').trim().slice(0, 40)]));
        const l = [...new Set(a.filter(([x, t]) => x.startsWith('http') && /istasyon|harita|map|lokasyon|nokta|network|station|location|nerede/i.test(x + ' ' + t)
          && !/fiyat|blog|haber|google|apple|sitemap|franchise|basvuru/i.test(x)).map(x => x[0].split('#')[0]))].slice(0, 4);
        for (const x of l) { try { await p.goto(x, {timeout: 18000, waitUntil: 'domcontentloaded'}); await p.waitForTimeout(4000); } catch (e) {} }
      } catch (e) { r.durum = 'açılmadı'; }
      await c.close().catch(() => {});
      r.bulgu.sort((a, b) => b.adet - a.adet); r.bulgu = r.bulgu.slice(0, 3);
      if (r.bulgu.length) r.durum = 'konumlu veri var';
    }
  };
  await Promise.all(Array.from({length: 8}, isci));
  const ag = {}; let yeni = 0;
  for (const n of liste) {
    const e = eski.ag[n], r = son[n] || (e ? {...e, istasyon: say[n]} : {istasyon: say[n], bulgu: [], durum: site[n] ? 'bakılamadı' : 'site bilinmiyor'});
    const once = new Set((e ? e.bilinen || [] : []));
    const y = r.bulgu.filter(x => !once.has(x.url));
    if (y.length) { yeni++; console.log(`YENİ ${n} (${say[n]} istasyon): ` + y.map(x => `${x.adet} koordinat ${x.tur} ${x.url}`).join(' ; ')); }
    ag[n] = {istasyon: r.istasyon, durum: r.durum, bulgu: r.bulgu, bilinen: [...new Set([...once, ...r.bulgu.map(x => x.url)])], ...(e && e.not ? {not: e.not} : {})};
  }
  const tarih = new Date(Date.now() + 3 * 3600e3).toISOString().slice(0, 10);
  fs.writeFileSync(durumYolu, JSON.stringify({_aciklama: 'scripts/harita_ara.js üretir. "site" elle eklenebilir: {"ağ": "https://..."}; "not" korunur.', tarih, site: eski.site || {}, ag}, null, 1));
  const o = {}; for (const n in ag) o[ag[n].durum] = (o[ag[n].durum] || 0) + 1;
  console.log(`tamam ${tarih}: ${liste.length} ağ`, JSON.stringify(o), 'yeni kaynak adayı:', yeni);
  process.exit();
})();
