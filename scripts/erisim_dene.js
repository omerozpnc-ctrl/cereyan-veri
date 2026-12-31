const {chromium}=require('playwright');
const L=`mithrapod.com/tarife-ve-fiyatlar
bolgem.com.tr/fiyat-tarifesi
turksarj.com.tr/ucretlendirme
evroad.com.tr
voltup.petroo.dev/price-list/true/true
www.tuvturk.com.tr/hizmetlerimiz/muayene-hizmetleri/elektrikli-sarj-uniteleri-tarife-fiyatlari
www.paraf.com.tr/tr/parafi-taniyin/elektrikli-arac-sarj-istasyonu-indirimi.html
on.com.tr/on-kredi-karti-elektrikli-arac-sarj-kampanyasi
apimobile.oto-jet.com.tr/exapi/charge_point/1
ksarj.com/fiyatlandirma
astorsarj.com.tr
ev-epdkbildirim.turkiyeshell.com/MapEmbed
www.shell.com.tr/suruculer/shell-recharge-turkiye/fiyat-tarifesi.html`.split('\n');
(async()=>{const b=await chromium.launch();const c=await b.newContext({locale:'tr-TR',timezoneId:'Europe/Istanbul'});
await Promise.all(L.map(async u=>{const p=await c.newPage();let o;try{const r=await p.goto('https://'+u,{waitUntil:'domcontentloaded',timeout:45000});await p.waitForTimeout(12000);
const t=(await p.innerText('body')).replace(/\s+/g,' ');o={s:r.status(),url:p.url(),title:await p.title(),len:t.length,fiyat:(t.match(/.{0,60}\d{1,2}[,.]\d{2}(?!\d).{0,40}/g)||[]).slice(0,6),bas:t.slice(0,150)}}catch(e){o='HATA '+e.message.slice(0,150)}
console.log(u,JSON.stringify(o));}));await b.close()})();
