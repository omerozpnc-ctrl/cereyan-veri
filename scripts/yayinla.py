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


def otomatik_uygula(depo, veri):
    """kaynak/otomatik.json (GitHub'daki günlük okuma): resmi sayfası değişmeyenlerin doğrulama tarihini ilerlet.

    Fiyat ya da koşul değiştirmez; kayıt o fiyat/koşul için değilse ya da veri daha yeniyse dokunmaz.
    """
    yol = os.path.join(depo, "kaynak", "otomatik.json")
    if not os.path.exists(yol):
        return "otomatik okuma yok"
    o = json.load(open(yol, encoding="utf-8"))
    yaz = lambda t: f"{t.day} {AY[t.month - 1]} {t.year}"
    nf = nk = 0
    for ad, k in o["fiyat"].items():
        s = veri["psrc"].get(ad)
        if not s or not k.get("iso") or k["durum"] not in ("ayni", "okunamadi") or veri["price"].get(ad) != k["deger"]:
            continue
        t = datetime.date.fromisoformat(k["iso"])
        if t > (tarih(s.get("d", "")) or datetime.date.min):
            s["st"], s["d"] = "ok", yaz(t)
            nf += 1
    for c in veri["camps"]:
        k = o["kampanya"].get(c["id"])
        if not k or not k.get("iso") or k["durum"] not in ("ayni", "okunamadi"):
            continue
        t = datetime.date.fromisoformat(k["iso"])
        if k["deger"] == {x: v for x, v in c.items() if x not in ("checked", "pts", "ids")} and \
                t > (tarih(" ".join(c.get("checked", "").split()[:3])) or datetime.date.min):
            c["checked"] = yaz(t)
            nk += 1
    return f"otomatik okuma ({o['tarih']}): {nf} fiyatın, {nk} kampanyanın doğrulama tarihi ilerledi"


def ek_ucret(depo, veri):
    """kaynak/ek_ucret.json'u (işgal, bekleme, rezervasyon ücretleri) data.json'a koy.

    Sayfa değişmediyse doğrulama tarihi otomatik okumadan ilerler. Tutar hiçbir zaman kendiliğinden değişmez.
    """
    yol = os.path.join(depo, "kaynak", "ek_ucret.json")
    if not os.path.exists(yol):
        return "ek ücret dosyası yok"
    k = json.load(open(yol, encoding="utf-8"))
    oyol = os.path.join(depo, "kaynak", "otomatik.json")
    oto = json.load(open(oyol, encoding="utf-8")).get("ek", {}) if os.path.exists(oyol) else {}
    for ad, x in k["ag"].items():
        o = oto.get(ad)
        if o and o.get("iso") and o["durum"] in ("ayni", "okunamadi") and o["deger"] == {a: v for a, v in x.items() if a != "d"}:
            t = datetime.date.fromisoformat(o["iso"])
            if t > (tarih(x["d"]) or datetime.date.min):
                x["d"] = f"{t.day} {AY[t.month - 1]} {t.year}"
    veri["ekucret"] = {"genel": k["genel"], "ag": k["ag"]}
    return f"ek ücret: {len(k['ag'])} ağ"


def bitenleri_cikar(veri):
    """Son günü geçen kampanya yayında kalmasın (günlük kontrol çalışmasa bile)."""
    bugun = datetime.date.today().isoformat()
    biten = [c["id"] for c in veri["camps"] if c.get("until") and c["until"] < bugun]
    veri["camps"] = [c for c in veri["camps"] if c["id"] not in biten]
    return biten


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
        w = d.get("guc", {}).get(r[0])
        if w and r[6] == w["eski"]:  # işletmeci kendi haritasında daha düşük DC gücü gösteriyor
            r = r[:6] + [w["yeni"]] + r[7:]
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

if sys.argv[1] == "--otomatik":
    # GitHub'daki günlük okuma: yalnız depodaki veriyle çalışır, kaynak/otomatik.json'u uygular.
    depo = sys.argv[2]
    yol = os.path.join(depo, "data.json")
    veri = json.load(open(yol, encoding="utf-8"))
    print(otomatik_uygula(depo, veri))
    print(ek_ucret(depo, veri))
    print("elle doğrulanan:", ", ".join(elle_dogrulananlar(depo, veri)) or "yok")
    print("3 günden eski, st=no yapılan:", ", ".join(bayatlari_isaretle(veri["psrc"])) or "yok")
    print("süresi biten kampanya:", ", ".join(bitenleri_cikar(veri)) or "yok")
    b = datetime.date.today()
    veri["updated"], veri["updated_tr"] = b.isoformat(), f"{b.day} {AY[b.month - 1]} {b.year}"
    p = json.load(open(os.path.join(depo, "prices.json"), encoding="utf-8"))
    p["PRICE"], p["PSRC"] = veri["price"], veri["psrc"]
    for ad, v, girinti in (("prices.json", p, 1), ("camps.json", veri["camps"], 1), ("data.json", veri, None)):
        tmp = os.path.join(depo, ad + ".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(v, f, ensure_ascii=False, indent=girinti, separators=None if girinti else (",", ":"))
        os.replace(tmp, os.path.join(depo, ad))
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

oto = otomatik_uygula(depo, eski)
oto += "\n" + ek_ucret(depo, eski)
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
print(oto)
print(epdk)
print(duz)
print(f"tamam: {len(rows)} istasyon, {len(eski['camps'])} kampanya, güncelleme {eski.get('updated')}")
