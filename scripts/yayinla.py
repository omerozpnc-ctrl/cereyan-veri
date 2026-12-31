#!/usr/bin/env python3
"""Bulut kontrolünün ürettiği kampanya/fiyat verisini depodaki data.json'a işler.

Kullanım: python3 -I scripts/yayinla.py <bulut_klasoru> <depo_klasoru>
- İstasyon listesi (stations) depodaki data.json'da korunur; uygulama
  1000'den az istasyonu olan dosyayı reddettiği için bu şarttır.
- camps, price, psrc, updated, updated_tr buluttaki data.json'dan alınır.
- camps.json ve prices.json da depoya kopyalanır.
- kaynak/epdk_stations.json (Mac'in EPDK'dan ürettiği liste) 3 günden yeni ve
  en az 10.000 istasyonluysa stations ondan alınır; değilse eldeki liste korunur.
- Hangi ağ olursa olsun, fiyat doğrulama tarihi ('d') 3 günden eskiyse
  st="ok" kaldırılır, st="no" yapılır (uygulama "son bilinen fiyat" gösterir).
"""
import hashlib, json, shutil, sys, os, datetime

AY = ["Oca","Şub","Mar","Nis","May","Haz","Tem","Ağu","Eyl","Eki","Kas","Ara"]
GECERLILIK_GUN = 3


def elle_dogrulananlar(depo, veri):
    """dogrulama.json'daki ağların fiyatını bottan değil, elle doğrulanan değerden al."""
    yol = os.path.join(depo, "dogrulama.json")
    if not os.path.exists(yol):
        return []
    kayit = json.load(open(yol, encoding="utf-8"))
    bugun = datetime.date.today()
    adlar = []
    for ad, k in kayit.items():
        if ad.startswith("_"):
            continue
        yas = (bugun - datetime.date.fromisoformat(k["iso"])).days
        veri["price"][ad] = k["price"]
        veri["psrc"][ad] = {"st": "ok" if yas <= GECERLILIK_GUN else "no", "url": k["url"], "d": k["d"]}
        adlar.append(f"{ad} ({k['d']}, {'ok' if yas <= GECERLILIK_GUN else 'no'})")
    return adlar

def tarih(d):
    """'11 Ara 2026' -> date; çözülemezse None."""
    try:
        g, a, y = d.split()
        return datetime.date(int(y), AY.index(a) + 1, int(g))
    except Exception:
        return None


def bayatlari_isaretle(psrc):
    """Doğrulama tarihi 3 günden eski ya da tarihsiz 'ok' fiyatları 'no' yap."""
    bugun = datetime.date.today()
    bayat = []
    for ad, k in psrc.items():
        if k.get("st") != "ok":
            continue
        t = tarih(k.get("d", ""))
        if t is None or (bugun - t).days > GECERLILIK_GUN:
            k["st"] = "no"
            bayat.append(f"{ad} ({k.get('d', 'tarihsiz')})")
    return bayat


def epdk_listesi(depo, eski):
    """Mac'in yayınladığı EPDK listesi yeni ve yeterliyse stations'ı değiştir."""
    yol = os.path.join(depo, "kaynak", "epdk_stations.json")
    if not os.path.exists(yol):
        return "kaynak/epdk_stations.json yok, eldeki liste korundu"
    try:
        k = json.load(open(yol, encoding="utf-8"))
        rows = k["rows"]
        t = datetime.date.fromisoformat(k["fetched"])
    except Exception as e:
        return f"kaynak/epdk_stations.json okunamadı ({e}), eldeki liste korundu"
    yas = (datetime.date.today() - t).days
    if yas > GECERLILIK_GUN or len(rows) < 10000:
        return f"EPDK listesi kullanılmadı ({k['fetched']}, {len(rows)} istasyon), eldeki liste korundu"
    # Denetlenmemiş liste yayınlanmaz: istasyon_duzeltme.json bu dosyadan üretilmiş olmalı.
    d = json.load(open(os.path.join(depo, "kaynak", "istasyon_duzeltme.json"), encoding="utf-8"))
    if d.get("epdk") != hashlib.md5(open(yol, "rb").read()).hexdigest():
        return "HATA: EPDK listesi denetlenmemiş (önce istasyon_denetle.py çalışmalı). Eldeki liste korundu"
    # EPDK'da işletmeci unvanı değişince ağ adı kayabilir (30 Ara 2026: ZES -> "Electrip Enerji", 1.800 istasyon fiyatsız kaldı).
    fiyatli = lambda s: sum(r[2] in eski.get("price", {}) for r in s)
    once, sonra = fiyatli(eski["stations"]["rows"]), fiyatli(rows)
    if sonra < once * .97:
        return (f"HATA: yeni EPDK listesinde fiyatı olan istasyon {once} -> {sonra}; bir ağın adı değişmiş olabilir "
                "(cereyan-app/scripts/build_stations.py NETS). Eldeki liste korundu")
    eski["stations"] = {"src": k.get("src", "EPDK Serbest Erişim Platformu"),
                        "url": k.get("url", "https://apigateway.epdk.gov.tr/sarjIstasyonlari"),
                        "fetched": k["fetched"], "n": len(rows), "rows": rows}
    return f"EPDK listesi güncellendi ({k['fetched']}, {len(rows)} istasyon)"


def duzelt(depo, veri):
    """kaynak/istasyon_duzeltme.json'u (istasyon_denetle.py üretir) stations'a uygula.

    Tekrar çalıştırmak zararsızdır. EPDK konumu düzeltmedeki 'eski' konumdan farklıysa
    kayıt EPDK'da değişmiş demektir; konum düzeltmesi uygulanmaz.
    """
    yol = os.path.join(depo, "kaynak", "istasyon_duzeltme.json")
    if not os.path.exists(yol):
        return "istasyon düzeltmesi yok"
    d = json.load(open(yol, encoding="utf-8"))
    ayni = lambda r, k: abs(r[3] - k[0]) < .001 and abs(r[4] - k[1]) < .001
    ekle = {r[0]: r for r in d["ekle"]}
    rows, nk, ng = [], 0, 0
    for r in veri["stations"]["rows"]:
        if r[0] in ekle or r[0].startswith(("OTO/", "EK/")):
            continue
        g, k = d["gizle"].get(r[0]), d["konum"].get(r[0])
        if g and ayni(r, g["eski"]):
            ng += 1
            continue
        if k and ayni(r, k["eski"]):
            r = r[:3] + k["yeni"] + r[5:]
            nk += 1
        if r[0] in d.get("adres", {}):
            r = r[:5] + [d["adres"][r[0]]] + r[6:]
        rows.append(r)
    # Gücü resmi kaynakta yazmayan DC istasyonlar (12. alan "DC"/"DC+AC") ayrı listede: 1.0.8 ve
    # öncesi bunları AC sanıp AC fiyatı gösterirdi; stations.ek'i yalnız 1.0.9 ve sonrası okur.
    ek = [r for r in ekle.values() if len(r) > 11]
    rows += [r for r in ekle.values() if len(r) <= 11]
    if len(rows) < 10000:
        return f"HATA: düzeltme sonrası {len(rows)} istasyon kalıyor, uygulanmadı"
    veri["stations"]["rows"], veri["stations"]["n"] = rows, len(rows)
    veri["stations"]["ek"] = ek
    # İşletmecisi halka açık göstermeyen istasyonlar: {no: "ozel" | "sinirli"}
    veri["stations"]["ozel"] = {r[0]: d["ozel"][r[0]] for r in rows if r[0] in d.get("ozel", {})}
    return f"istasyon düzeltmesi ({d['tarih']}): {nk} konum, {ng} gizlenen, {len(ekle)} eklenen, {len(veri['stations']['ozel'])} özel/sınırlı"


if sys.argv[1] == "--istasyon":
    # Yalnızca istasyon listesini kaynak/epdk_stations.json'dan yenile; fiyat/kampanyaya dokunma.
    depo = sys.argv[2]
    yol = os.path.join(depo, "data.json")
    eski = json.load(open(yol, encoding="utf-8"))
    print(epdk_listesi(depo, eski))
    print(duzelt(depo, eski))
    tmp = yol + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(eski, f, ensure_ascii=False, separators=(",", ":"))
    json.load(open(tmp, encoding="utf-8"))
    os.replace(tmp, yol)
    sys.exit(0)

bulut, depo = sys.argv[1], sys.argv[2]
yeni = json.load(open(os.path.join(bulut, "data.json"), encoding="utf-8"))
yol = os.path.join(depo, "data.json")
eski = json.load(open(yol, encoding="utf-8"))

rows = eski.get("stations", {}).get("rows", [])
if len(rows) <= 1000:
    sys.exit("HATA: depodaki data.json'da istasyon listesi yok/eksik; yazılmadı")
for k in ("camps", "price", "psrc"):
    if not yeni.get(k):
        sys.exit(f"HATA: bulut data.json'da '{k}' boş; yazılmadı")

for k in ("v", "updated", "updated_tr", "camps", "price", "psrc", "marka"):
    if k in yeni:
        eski[k] = yeni[k]

elle = elle_dogrulananlar(depo, eski)
bayat = bayatlari_isaretle(eski["psrc"])
epdk = epdk_listesi(depo, eski)
duz = duzelt(depo, eski)
rows = eski["stations"]["rows"]

tmp = yol + ".tmp"
with open(tmp, "w", encoding="utf-8") as f:
    json.dump(eski, f, ensure_ascii=False, separators=(",", ":"))
json.load(open(tmp, encoding="utf-8"))  # geçerli JSON mu
os.replace(tmp, yol)
for ad in ("camps.json", "prices.json"):
    src = os.path.join(bulut, ad)
    if os.path.exists(src):
        shutil.copyfile(src, os.path.join(depo, ad))
# prices.json kopyasını da elle doğrulanan değerlerle hizala
pj = os.path.join(depo, "prices.json")
if os.path.exists(pj):
    p = json.load(open(pj, encoding="utf-8"))
    pk = "PRICE" if "PRICE" in p else "price"
    sk = "PSRC" if "PSRC" in p else "psrc"
    for ad in [e.split(" (")[0] for e in elle]:
        p.setdefault(pk, {})[ad] = eski["price"][ad]
    p[sk] = eski["psrc"]
    json.dump(p, open(pj, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("elle doğrulanan:", ", ".join(elle) or "yok")
print("3 günden eski, st=no yapılan:", ", ".join(bayat) or "yok")
print(epdk)
print(duz)
print(f"tamam: {len(rows)} istasyon, {len(eski['camps'])} kampanya, güncelleme {eski.get('updated')}")
