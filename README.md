# Cereyan veri

Cereyan uygulamasının günlük verisi: halka açık elektrikli araç şarj istasyonları, şarj firmalarının kWh fiyatları ve banka/operatör şarj kampanyaları.

Kaynaklar:
- İstasyonlar: EPDK'nın resmi şarj istasyonu listesi
- Fiyatlar: şarj firmalarının kendi resmi web siteleri
- Kampanyalar: bankaların ve operatörlerin resmi kampanya sayfaları

İstasyon konumları `scripts/istasyon_denetle.py` ile Trugo, Otopriz ve `scripts/resmi_haritalar.py`'deki 39 ağın resmi haritalarına, adresteki il ve ilçeye göre denetlenir (ilçe sınırları: geoBoundaries / OpenStreetMap katkıcıları, ODbL); düzeltmeler `kaynak/istasyon_duzeltme.json` içindedir ve `yayinla.py` her yayında uygular. EPDK'nın halka açık saydığı ama işletmecinin kendi haritasında özel/sınırlı kullanım yazan istasyonlar listede kalır ve `data.json` içinde `stations.ozel` (`{"ŞRJ/…": "ozel" | "sinirli"}`) ile işaretlenir.

Kampanya ve fiyatlar her sabah 07:12'de (İstanbul) resmi sayfalardan kontrol edilip `data.json`, `camps.json` ve `prices.json`'a yazılır. İstasyon listesi EPDK güncellemesiyle yenilenir. Resmi kaynaktan okunamayan bilgi uydurulmaz; son doğrulanan değer, doğrulama tarihiyle birlikte gösterilir.

Otomatik okuma: `.github/workflows/gunluk.yml` her gün 07:17 ve 16:17'de (İstanbul) GitHub'ın ücretsiz sunucusunda `scripts/sayfa_oku.js` ile bütün resmi fiyat ve kampanya sayfalarını açar; `scripts/otomatik.py` son doğrulanan hâlle karşılaştırıp `kaynak/otomatik.json`'a yazar. Sayfa birebir aynıysa `yayinla.py --otomatik` doğrulama tarihini ilerletir. Değişen sayfanın fiyatı ya da koşulu kendiliğinden yazılmaz (`degisti` / `fiyat_yok`); günlük kontrol okuyup düzeltir. Güvenlik kontrolü isteyen site aşılmaz.

`tesis/` klasörü istasyonların yürüme mesafesindeki yerleri (restoran, kafe, cami, tuvalet, akaryakıt…) içerir; `scripts/tesis_uret.py` ile OpenStreetMap'ten üretilir. © [OpenStreetMap katkıcıları](https://www.openstreetmap.org/copyright), [ODbL](https://opendatacommons.org/licenses/odbl/) lisansıyla.

İstasyon verisi sırası: `scripts/epdk_cek.py .` (EPDK listesini yeniler), `scripts/istasyon_denetle.py .` (denetler; yeni gelen ya da yeri değişen istasyon adresindeki il/ilçeye uymuyorsa bekletir), `scripts/yayinla.py` (denetlenmemiş listeyi yayınlamaz). Haftada bir `node scripts/harita_ara.js .` haritası okunmayan ağların sitelerinde yeni kaynak arar, sonucu `kaynak/harita_arama.json`'a yazar.
