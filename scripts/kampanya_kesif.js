// Yeni şarj kampanyası keşfi: banka/kart/operatör sitelerinin kampanya listelerini ve site haritalarını tarar,
// şarjla ilgili sayfaları bulur, kaynak/kesif.json'a aday yazar. camps.json'a ASLA yazmaz: aday, resmi sayfası
// baştan sona okunduktan sonra elle eklenir; karar kaynak/kesif_karar.json'a {"<anahtar>": "neden"} olarak yazılır.
// Kullanım: node scripts/kampanya_kesif.js <depo> [--zorla]
//   Normal gün en az 5, sıkı günde (ayın son günü, 1-2'si, özel gün ve öncesi) en az 1,5 saatte bir çalışır.
// Açılmayan / insan kontrolü isteyen site aşılmaz, "hata" yazılır.
const {chromium} = require('playwright'), fs = require('fs');
const depo = process.argv[2], K = f => depo + '/kaynak/' + f;
const oku = (f, y) => fs.existsSync(f) ? JSON.parse(fs.readFileSync(f)) : y;
const eski = oku(K('kesif.json'), {}), KAYNAK = oku(K('kesif_kaynak.json')), KARAR = oku(K('kesif_karar.json'), {});
const gun = d => d.toLocaleDateString('sv-SE', {timeZone: 'Europe/Istanbul'}), simdi = new Date(), ekle = n => gun(new Date(+simdi + n * 864e5));
const ozel = oku(K('ozel_gunler.json')).gunler, bugun = ekle(0), yarin = ekle(1);
const siki = ['01', '02'].includes(bugun.slice(8)) || yarin.endsWith('-01') || ozel.includes(bugun) || ozel.includes(yarin);
const gecen = (simdi - new Date(eski.zaman || 0)) / 36e5;
if (!process.argv.includes('--zorla') && gecen < (siki ? 1.5 : 5)) { console.log(`son tarama ${gecen.toFixed(1)} saat önce, atlandı`); process.exit(0); }

const YENI_SINIR = +process.env.SINIR || 150;  // kaynak başına, tek turda ilk kez açılacak sayfa
const SARJ = /(elektrikli\s+(araç|araba|otomobil|oto)[^.\n]{0,60}şarj|şarj\s+(istasyon|ağı|ünite|harcama|işlem)|(araç|araba)\s+şarj|ultraşarj|recharge|\b(trugo|eşarj|voltrun|ovolt|otopriz|oncharge|otowatt|wat mobilite|en yakıt|beefull|astor şarj|aksa şarj)\b)/i;
const LINK = /elektrikli-?(arac|oto|sarj)|sarj-?(istasyon|kampanya|harcama|inda|inize|iniza)|arac-?sarj|ultrasarj|recharge|trugo|voltrun|ovolt|otopriz|oncharge|otowatt|wat-mobilite|en-?yakit|zes-|esarj/i;
const kucuk = s => s.toLocaleLowerCase('tr'), duz = u => u.split('#')[0].split('?')[0].replace(/\/$/, '');
const coz = s => s.replace(/&#x([0-9a-f]+);/gi, (_, h) => String.fromCodePoint(parseInt(h, 16))).replace(/&#(\d+);/g, (_, n) => String.fromCodePoint(+n)).replace(/&nbsp;/g, ' ').replace(/&amp;/g, '&').replace(/&quot;/g, '"').replace(/&uuml;/g, 'ü').replace(/&ouml;/g, 'ö').replace(/&ccedil;/g, 'ç').replace(/&Uuml;/g, 'Ü').replace(/&Ouml;/g, 'Ö').replace(/&Ccedil;/g, 'Ç').replace(/&[lr]squo;/g, "'");
const metin = h => coz(h.replace(/<(script|style|nav|header|footer|noscript)\b[\s\S]*?<\/\1>/gi, ' ').replace(/<[^>]+>/g, ' ')).replace(/\s+/g, ' ');
const baslik = h => coz((h.match(/<title[^>]*>([^<]*)/i) || [])[1] || '').trim().slice(0, 140);
// Aynı adres her ay yeni dönemle kullanılıyor (Bonus, Bankkart): dönem değişirse aday yeniden açılır.
const AYLAR = 'ocak|şubat|mart|nisan|mayıs|haziran|temmuz|ağustos|eylül|ekim|kasım|aralık';
const donem = t => [...new Set((kucuk(t).match(new RegExp(`\\d{1,2}(?:\\s*(?:${AYLAR}))?(?:\\s*20\\d\\d)?\\s*[-–]\\s*\\d{1,2}\\s*(?:${AYLAR})\\s*20\\d\\d|\\d{1,2}[./]\\d{1,2}[./]20\\d\\d|\\d{1,2}\\s*(?:${AYLAR})\\s*20\\d\\d`, 'g')) || []).map(x => x.replace(/\s+/g, ' ')))].slice(0, 3).join(' | ');

(async () => {
  const b = await chromium.launch(), c = await b.newContext({locale: 'tr-TR', timezoneId: 'Europe/Istanbul'});
  const cek = async u => { for (let i = 0; i < 2; i++) { try { const r = await c.request.get(u, {timeout: 12000}); if (r.ok()) return await r.text(); } catch (e) {} } return null; };
  // Düz istekle açılmayan sayfayı tarayıcıda dener (VakıfBank).
  const cekT = async u => { const h = await cek(u); if (h) return /requested URL was rejected/i.test(h) ? null : h;
    const p = await c.newPage(); try { const r = await p.goto(u, {waitUntil: 'domcontentloaded', timeout: 20000}); await p.waitForTimeout(1500); return r.ok() ? await p.content() : null; } catch (e) { return null; } finally { await p.close().catch(() => {}); } };
  const sinirli = async (liste, n, f) => { const q = [...liste]; await Promise.all(Array.from({length: n}, async () => { for (let x; (x = q.shift());) await f(x); })); };
  async function liste(u) {  // sayfayı tarayıcıda açar, "daha fazla" düğmesine birkaç kez basar, bağlantıları toplar
    const p = await c.newPage();
    try {
      let r; for (let i = 0; i < 2 && !(r && r.ok()); i++) r = await p.goto(u, {waitUntil: 'domcontentloaded', timeout: 25000}).catch(e => ({ok: () => false, status: () => e.message.split('\n')[0].slice(0, 80)}));
      if (!r.ok()) return {hata: String(r.status())};
      await p.waitForTimeout(3500);
      for (let i = 0; i < 12; i++) {
        await p.mouse.wheel(0, 4000);
        const d = p.getByText(/^\s*(daha fazla( göster| yükle| kampanya)?|tümünü gör|devamını gör)\s*$/i).first();
        if (!await d.isVisible().catch(() => false)) break;
        const href = await d.getAttribute('href').catch(() => null); if (href && !/^(#|javascript)/.test(href)) break;
        await d.click({timeout: 2000}).catch(() => {}); await p.waitForTimeout(900);
      }
      return {l: await p.evaluate(() => [...document.querySelectorAll('a[href]')].map(a => [a.href, (a.innerText || a.title || a.querySelector('img')?.alt || '').replace(/\s+/g, ' ').trim().slice(0, 140)]))};
    } finally { await p.close().catch(() => {}); }
  }
  async function harita(kok) {  // site haritasındaki kampanya adresleri
    const out = [], q = [kok + '/sitemap.xml']; let n = 0;
    while (q.length && n++ < 8) { const t = await cek(q.shift()); if (!t) continue;
      for (const [, x] of t.matchAll(/<loc>\s*(?:<!\[CDATA\[)?([^<\]]+)/g)) { const u = x.trim(); if (/\.xml/i.test(u)) q.push(u); else if (/kampanya|firsat|campaign/i.test(u)) out.push([u, '']); } }
    return out;
  }
  const out = {zaman: simdi.toISOString(), siki, kaynak: {}, aday: {}, ipucu: {}, gorulen: {}};
  async function tara([ad, urls]) {
    const M = new Map(), hata = []; let gor = new Set((eski.gorulen || {})[ad] || []);
    const host = new Set(urls.map(u => new URL(u).hostname.replace(/^www\./, '')));
    const kat = l => { for (const [u, t] of l) { let h; try { h = new URL(u).hostname.replace(/^www\./, ''); } catch { continue; } const k = duz(u); if (host.has(h) && (!M.has(k) || t)) M.set(k, t || M.get(k) || ''); } };
    for (const u of urls) { const r = await liste(u).catch(e => ({hata: e.message.slice(0, 80)})); if (r.hata) { hata.push(new URL(u).hostname + ': ' + r.hata); continue; } kat(r.l);
      // Numaralı sayfalar: en büyük numarayı bul, 2'den başlayarak gez.
      const no = r.l.map(x => x[0].match(/^(.*\/sayfa\/)(\d+)\/?$/)).filter(Boolean), son = Math.min(20, Math.max(0, ...no.map(m => +m[2])));
      if (son) await sinirli(Array.from({length: son - 1}, (_, i) => no[0][1] + (i + 2)), 3, async v => { const t = await liste(v).catch(e => ({hata: 'sayfa'})); t.hata ? hata.push(v.split('/').slice(-2).join('/') + ': ' + t.hata) : kat(t.l); }); }
    for (const o of new Set(urls.map(u => new URL(u).origin))) kat(await harita(o));
    // Liste ve kategori sayfaları (altında başka sayfa olan) ile biten kampanyalar aday değildir.
    const ust = new Set(urls.map(duz)); for (const k of M.keys()) for (let i = k.indexOf('/', 9); (i = k.indexOf('/', i + 1)) > 0;) ust.add(k.slice(0, i));
    for (const k of [...M.keys()]) if (ust.has(k) || /biten|arsiv|archive|\/sektor\/|\/sayfa\/|[?&]page=/i.test(k)) M.delete(k);
    // Şarj ağının sitesinde her sayfa şarjdan söz eder: yalnız kampanya/haber sayfalarına bak.
    if ((KAYNAK.ag || {})[ad]) for (const k of [...M.keys()]) if (!/\/(kampanya|haber|blog|news|duyuru)[^/]*\/./i.test(new URL(k).pathname + '/')) M.delete(k);
    if (!M.size && !hata.length) hata.push('liste boş ya da engelli');
    const iliskili = ([u, t]) => LINK.test(new URL(u).pathname) || SARJ.test(kucuk(t));
    const eskiAday = new Set(Object.values(eski.aday || {}).filter(a => a.kaynak === ad).map(a => a.url));
    const hepsi = [...M], once = hepsi.filter(iliskili).map(x => x[0]);
    const kalan = hepsi.map(x => x[0]).filter(u => /kampanya|firsat|campaign/i.test(u) && !gor.has(u) && !once.includes(u));
    const acilacak = [...new Set([...once, ...eskiAday, ...kalan.slice(0, YENI_SINIR)])];
    const bulunan = []; let acilan = 0;
    await sinirli(acilacak, 4, async u => {
      const h = await cekT(u); if (!h) { if (once.includes(u)) bulunan.push({u, b: M.get(u) || '', d: '', p: 'sayfa açılmadı', g: 1}); return; }
      acilan++; const t = metin(h), m = kucuk(t).match(SARJ), g = once.includes(u); gor.add(u);
      if (m || g) { const i = m ? m.index : 0; bulunan.push({u, b: baslik(h) || M.get(u), d: donem(t), p: t.slice(Math.max(0, i - 120), i + 260).trim(), g, a: m && m[0]}); }
    });
    // Her sayfada geçen menü/altbilgi sözü aday değildir: aynı parça 4+ sayfadaysa at.
    const say = {}; for (const x of bulunan) say[x.p.slice(100, 200)] = (say[x.p.slice(100, 200)] || 0) + 1;
    for (const x of bulunan) { if (!x.g && !(KAYNAK.ag || {})[ad] && say[x.p.slice(100, 200)] > 3) continue;
      // Sayfa eksik geldiyse (tarih okunamadı) bilinen dönemi koru, yeni aday sanma.
      const k = (!x.d && [...Object.keys(eski.aday || {}), ...Object.keys(KARAR)].filter(y => y.startsWith(x.u + ' @ ')).pop()) || x.u + ' @ ' + x.d, e = (eski.aday || {})[k]; out.aday[k] = {kaynak: ad, url: x.u, baslik: x.b, donem: x.d, parca: x.p, ilk: e ? e.ilk : simdi.toISOString()}; }
    // Sayfa bu kez açılmadıysa önceki aday silinmez.
    if (hata.length || !acilan) for (const [k, a] of Object.entries(eski.aday || {})) if (a.kaynak === ad && !out.aday[k]) out.aday[k] = a;
    out.gorulen[ad] = [...gor].filter(u => M.has(u) || hata.length).sort();
    out.kaynak[ad] = {baglanti: M.size, acilan, kalan: Math.max(0, kalan.length - YENI_SINIR), ...(hata.length && {hata})};
    console.log(ad, JSON.stringify(out.kaynak[ad]), Math.round(process.uptime()) + ' sn');
  }
  const yalniz = (process.env.YALNIZ || '').split(',').filter(Boolean);
  const islenecek = Object.entries({...KAYNAK.resmi, ...KAYNAK.ag}).filter(x => !yalniz.length || yalniz.includes(x[0]));
  // Donan kaynak bütün işi bekletmesin.
  await sinirli(islenecek, 6, x => { let z; return Promise.race([tara(x), new Promise(r => { z = setTimeout(() => { out.kaynak[x[0]] = {hata: ['zaman aşımı']}; out.gorulen[x[0]] = (eski.gorulen || {})[x[0]] || []; for (const [k, a] of Object.entries(eski.aday || {})) if (a.kaynak === x[0]) out.aday[k] = a; r(); }, 360000); })]).finally(() => clearTimeout(z)); });
  for (const [ad, urls] of Object.entries(KAYNAK.ipucu)) for (const u of urls) { const r = await liste(u).catch(() => ({l: []}));
    for (const [h, t] of r.l || []) if (/\/kampanya\//.test(h) && t) { const e = (eski.ipucu || {})[duz(h)]; out.ipucu[duz(h)] = {baslik: t, ilk: e ? e.ilk : simdi.toISOString()}; } }
  const bitti = k => { const y = [...k.matchAll(/20\d\d/g)].map(m => +m[0]); return y.length && Math.max(...y) < +bugun.slice(0, 4); };
  out.yeni = Object.keys(out.aday).filter(k => !KARAR[k] && !bitti(k.split(' @ ')[1]));
  out.yeni_ipucu = Object.keys(out.ipucu).filter(k => !KARAR[k]);
  fs.writeFileSync(K('kesif.json'), JSON.stringify(out, null, 1));
  console.log('YENİ ADAY', out.yeni.length); for (const k of out.yeni) console.log(' *', out.aday[k].kaynak, '|', out.aday[k].baslik, '|', k);
  console.log('YENİ İPUCU', out.yeni_ipucu.length);
  process.exit(0);
})();
