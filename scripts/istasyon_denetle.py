#!/usr/bin/env python3
"""EPDK istasyon kayıtlarını denetler, kaynak/istasyon_duzeltme.json dosyasını üretir.

Kullanım: python3 -I scripts/istasyon_denetle.py <depo> [--trugo dosya.html] [--otopriz dosya.json]
Dosya verilmezse Trugo ve Otopriz'in resmi haritaları indirilir.

Neden: EPDK listesinde bazı koordinatlar adresle uyuşmuyor (ör. ŞRJ/13195 Sinop adresli, Ordu'da
görünüyor), bazı istasyonlar da işletmecinin kendi haritasında henüz hizmette değil. Kurallar:
 1. Trugo / Otopriz istasyonu adıyla resmi haritada tek ve kesin bulunuyorsa ve EPDK konumu
    sapmışsa (Trugo 1 km, Otopriz 250 m) işletmecinin resmi konumu kullanılır.
 2. Trugo haritasında yalnızca "yakında hizmete girecek" (status 2) olan istasyon gizlenir.
 3. Konum adresteki ilin dışındaysa ve enlem/boylam yer değiştirince ile düşüyorsa takas edilir.
 4. Bunlarla çözülmeyen, ilinden 15 km'den uzak kayıt gizlenir (yanlış iğne göstermeyiz).
    kaynak/istasyon_elle.json "konum_dogru" listesi (elle bakılmış istisnalar) dokunulmaz.
    Aynı dosyadaki "konum" elle doğrulanmış düzeltmedir, "gizle" elle gizlenen istasyondur.
 5. istasyon_elle.json "ekle": EPDK listesinde olmayan ama işletmecinin resmi haritasında çalışan
    istasyon. Haritadan kalkarsa ya da EPDK'ya girerse kendiliğinden düşer.
 6. Diğer ağlar (resmi_haritalar.py): istasyon adı işletmecinin resmi haritasında tek yerdeyse, EPDK
    konumu oradan 1 km'den uzaksa ve resmi konum adresteki ilçedeyse resmi konum kullanılır.
    Haritası o gün açılmayan ağın önceki düzeltmeleri korunur.
 7. Konumu resmi haritayla (ya da elle) doğrulanan ama EPDK adresi başka ilçeyi gösteren istasyonun
    adresi, konumun bulunduğu ilçe olarak yazılır.
 8. Konum ilçe dışındaysa ve derece-dakika-saniye olarak okununca adresteki ilçeye düşüyorsa çevrilir.
 9. YAYIN KAPISI: listeye yeni giren ya da konumu değişen istasyonun konumu adresteki ilçeden (ilçe
    yazmıyorsa ilden) 5 km'den uzaksa ya da adresinde il yoksa ve resmi harita / elle kontrol doğrulamıyorsa
    yayınlanmaz ("gizle", neden "BEKLETİLİYOR"). istasyon_elle.json'a konum_dogru / konum yazılınca ya da
    EPDK kaydı düzelince kendiliğinden açılır. Önceden yayında olanlar "ELLE BAK" diye yazdırılır.
    yayinla.py denetlenmemiş EPDK listesini kullanmaz ("epdk" özeti tutmalı).
10. EPDK'nın halka açık saydığı ama işletmecinin kendi haritasında özel/sınırlı kullanım yazan istasyon
    listede kalır, "ozel" altında işaretlenir; uygulama uyarı gösterir ve rotada durak seçmez. Haritası
    buradan okunmayan ağlar için istasyon_elle.json "ozel" kullanılır.
Bir istasyonun resmi haritada bulunmaması tek başına gizleme nedeni değildir (yeni lisanslar geç ekleniyor).
Her düzeltme EPDK'daki eski konumu taşır; EPDK kaydı değişirse eski düzeltme uygulanmaz.
"""
import datetime, hashlib, json, math, os, re, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import resmi_haritalar

UP = str.maketrans("iı", "İI")
TRUGO = "https://trugo.com.tr/individual/network"
OTOPRIZ = "https://otopriz.mapcontentpartners.service.electroop.io/2.2/locations"


def km(a, b):
    p = math.pi / 180
    x = math.sin((a[0]-b[0])*p/2)**2 + math.cos(a[0]*p)*math.cos(b[0]*p)*math.sin((a[1]-b[1])*p/2)**2
    return 12742 * math.asin(math.sqrt(x))


def sade(s):
    s = s.replace("İ", "i").replace("I", "ı").lower()
    for a, b in zip("ışğüöçâ", "isguoca"):
        s = s.replace(a, b)
    return " ".join(re.sub("[^a-z0-9]", " ", s).split())


def govde(ad):
    """'Ayzek Otel, Altınordu - DC 1, AC' -> 'ayzek otel altinordu'"""
    return sade(re.sub(r"\s*[-–]?\s*\b(AC|DC)\b.*$", "", ad))


def icinde(halkalar, la, lo):
    ic = False
    for h in halkalar:
        j = len(h) - 1
        for i in range(len(h)):
            (x1, y1), (x2, y2) = h[i], h[j]
            if (y1 > la) != (y2 > la) and lo < (x2-x1)*(la-y1)/(y2-y1)+x1:
                ic = not ic
            j = i
    return ic


def il_uzak(iller, il, la, lo):
    """İlin dışındaysa sınıra km, içindeyse 0."""
    if icinde(iller[il], la, lo):
        return 0
    return min(km((la, lo), (y, x)) for h in iller[il] for x, y in h)


def indir(u):
    r = subprocess.run(["curl", "-sSL", "-f", "-m", "120", u], capture_output=True)
    if r.returncode:
        sys.exit(f"HATA: {u} indirilemedi; eski düzeltme dosyası korunuyor")
    return r.stdout.decode("utf-8")


def trugo_oku(h):
    a = json.loads(re.search(r'<script[^>]*id="__NUXT_DATA__"[^>]*>(.*?)</script>', h, re.S).group(1))
    out = []
    for v in a:
        if isinstance(v, dict) and {"coordinates", "chargingTypes", "name", "status"} <= set(v):
            c = [a[i] for i in a[v["coordinates"]]]
            out.append({"ad": a[v["name"]], "k": (c[1], c[0]), "st": str(a[v["status"]])})
    return out


BOS = set("ac dc kw sarj istasyonu istasyon sarji elektrikli arac lokasyon ve no hizli unitesi noktasi "
          "astorsarj otojet toger onizsarj lumicle epsis zes wat ecojet esarj charging cv".split())


def anahtar(ad):
    """Ad -> (kelimeler, numara): 'PO Manisa OSB-2' -> ({po, manisa, osb}, '2')"""
    t = [x for x in re.sub(r"\b\d+ ?(kw|kva)\b", "", sade(ad)).split() if x not in BOS]
    return frozenset(x for x in t if not re.fullmatch(r"\d{1,2}", x)), " ".join(x for x in t if re.fullmatch(r"\d{1,2}", x))


def resmi_yer(ad, dizin):
    """Adı resmi haritada tek bir yerde bulunan istasyonun konumu, yoksa None."""
    k, no = anahtar(ad)
    es = dizin.get(k, []) if k else []
    ayni = [x for n, x in es if n == no]
    # Numarası tutan yoksa ve iki tarafta da numara varsa (Petrol 2 / Petrol 1) eşleşme sayılmaz.
    es = ayni or [x for n, x in es if not n or not no]
    return es[0] if es and max(km(es[0], x) for x in es) < .5 else None


def ozel_mi(ad, k, harita):
    """İşletmecinin haritasında aynı istasyon halka açık değilse "ozel" / "sinirli", yoksa None."""
    a = anahtar(ad)[0]
    y = [(km(k, x["k"]), anahtar(x["ad"])[0], x.get("erisim")) for x in harita if abs(x["k"][0] - k[0]) < .003]
    y = [x for x in y if x[0] < .3]
    # Önce adı tutanlar; ad tutmuyorsa yalnız 100 m içinde ve çevredeki bütün kayıtlar aynı durumdaysa.
    n = [x for x in y if a and x[1] and (a <= x[1] or x[1] <= a)] or (y if y and min(y)[0] < .1 else [])
    if n and all(x[2] in ("ozel", "sinirli") for x in n):
        return "ozel" if any(x[2] == "ozel" for x in n) else "sinirli"


def dms(v):
    """Ondalık sanılan derece-dakika-saniye: 41.0547 (41°05'47") -> 41.0964; olamıyorsa None."""
    d, f = divmod(round(v * 10000), 10000)
    dk, sn = divmod(f, 100)
    return d + dk / 60 + sn / 3600 if dk < 60 and sn < 60 else None


def main():
    depo = sys.argv[1]
    arg = lambda n: open(sys.argv[sys.argv.index(n)+1], encoding="utf-8").read() if n in sys.argv else None
    kay = lambda n: os.path.join(depo, "kaynak", n)
    rows = json.load(open(kay("epdk_stations.json"), encoding="utf-8"))["rows"]
    iller = json.load(open(kay("iller.json"), encoding="utf-8"))["iller"]
    elle = json.load(open(kay("istasyon_elle.json"), encoding="utf-8"))
    ilceler = json.load(open(kay("ilceler.json"), encoding="utf-8"))["ilceler"]
    ilce_adi = {(i.split("/")[0], sade(i.split("/")[1])): i for i in ilceler}
    onceki = json.load(open(kay("istasyon_duzeltme.json"), encoding="utf-8")) if os.path.exists(kay("istasyon_duzeltme.json")) else {}
    T = trugo_oku(arg("--trugo") or indir(TRUGO))
    O = [o for o in json.loads(arg("--otopriz") or indir(OTOPRIZ))["data"] if o.get("publish")]
    if len(T) < 1000 or len(O) < 800:
        sys.exit(f"HATA: resmi haritalar eksik (Trugo {len(T)}, Otopriz {len(O)}); eski düzeltme korunuyor")
    H, okunamayan = resmi_haritalar.oku()
    H["Trugo"] = [t for t in T if t["st"] == "1"]
    dizin = {}
    for ag, o in H.items():
        d = dizin[ag] = {}
        for x in o:
            k, n = anahtar(x["ad"])
            d.setdefault(k, []).append((n, x["k"]))

    def ilce(adres, il):
        m = re.search(r"(\S+(?: \S+)?)\s*/\s*[^/]+$", adres)
        if not m or not il:
            return None
        for a in (sade(m[1]), sade(m[1].split()[-1])):
            if (il, a) in ilce_adi or a == sade(il):
                return ilce_adi.get((il, a)) or ilce_adi.get((il, "merkez"))

    def ilce_uzak(i, k):
        return il_uzak(ilceler, i, *k) if i else 0

    ti, oi = {}, {}
    for t in T:
        ti.setdefault(sade(t["ad"]), []).append(t)
    for o in O:
        k = (float(o["coordinates"]["latitude"]), float(o["coordinates"]["longitude"]))
        oi.setdefault(govde(o["name"]), []).append((k, o))
    sayi = {}
    for r in rows:
        if r[2] == "Trugo":
            sayi[sade(r[1])] = sayi.get(sade(r[1]), 0) + 1

    konum, gizle, adresler, bak = {}, {}, {}, []
    yayinda = {r[0]: (r[3], r[4]) for r in json.load(open(os.path.join(depo, "data.json"), encoding="utf-8"))["stations"]["rows"]}
    for no, x in onceki.get("konum", {}).items():  # düzeltilmiş istasyonun denetlenmiş EPDK konumu
        if no in yayinda and km(yayinda[no], x["yeni"]) < .1:
            yayinda[no] = tuple(x["eski"])
    dogru = elle.get("konum_dogru", {})
    for r in rows:
        no, ad, net, k, adres = r[0], r[1], r[2], (r[3], r[4]), r[5]
        m = re.search(r"/\s*([^/]+)$", adres)
        il = m.group(1).strip().translate(UP).upper() if m else None
        il = il if il in iller else None

        ic = ilce(adres, il)
        uzak = ilce_uzak(ic, k)

        def yaz(yeni, neden):
            konum[no] = {"ad": ad, "eski": list(k), "yeni": [round(yeni[0], 5), round(yeni[1], 5)],
                         "neden": neden, "km": round(km(k, yeni), 1)}

        def beklet(neden):
            """Yeni ya da konumu değişmiş istasyonu yayınlama; zaten yayındakini yalnızca bildir."""
            if no in yayinda and km(yayinda[no], k) < .1:
                bak.append(f"{no} {net} {ad} | {adres[-45:]} | {neden}")
            else:
                gizle[no] = {"ad": ad, "eski": list(k), "neden": "BEKLETİLİYOR: " + neden}

        e = elle.get("konum", {}).get(no)
        if e and km(k, e["eski"]) < .1:
            yaz(e["yeni"], e["neden"])
            continue
        e = elle.get("gizle", {}).get(no)
        if e and km(k, e["eski"]) < .1:
            gizle[no] = {"ad": ad, "eski": list(k), "neden": e["neden"]}
            continue
        if net == "Trugo":
            es = ti.get(sade(ad), [])
            if es and all(t["st"] == "2" for t in es):
                gizle[no] = {"ad": ad, "eski": list(k), "neden": "Trugo resmi haritasında henüz hizmette değil (yakında)"}
                continue
            if len(es) == 1 and sayi[sade(ad)] == 1 and km(k, es[0]["k"]) > 1 \
                    and (not il or il_uzak(iller, il, *es[0]["k"]) < 5):
                yaz(es[0]["k"], "Trugo resmi haritasındaki konum")
                continue
        if net == "Dicle Kök":
            es = oi.get(govde(ad), [])
            if es and min(km(k, e[0]) for e in es) > .25 and max(km(es[0][0], e[0]) for e in es) < .3 \
                    and (not il or il_uzak(iller, il, *es[0][0]) < 5):
                yaz(es[0][0], "Otopriz resmi haritasındaki konum")
                continue
        if net in dizin and no not in dogru:
            y = resmi_yer(ad, dizin[net])
            if y and km(k, y) > 1 and min(km(k, x["k"]) for x in H[net]) > .25 \
                    and (ilce_uzak(ic, y) < 2 if ic else il and il_uzak(iller, il, *y) < 2):
                yaz(y, f"{net} resmi haritasındaki konum")
                continue
        # Harita açılmadıysa ya da istasyon haritadan düştüyse, EPDK kaydı aynı kaldıkça önceki düzeltme sürer.
        e = onceki.get("konum", {}).get(no)
        if e and no not in dogru and "resmi harita" in e["neden"] and km(k, e["eski"]) < .1 \
                and not (net in dizin and resmi_yer(ad, dizin[net])) and not (net == "Dicle Kök" and oi.get(govde(ad))):
            konum[no] = e
            continue
        if uzak > 5:
            y = resmi_yer(ad, dizin[net]) if net in dizin else None
            if no in dogru or (y and km(k, y) < .5):
                for i in ilceler:
                    if icinde(ilceler[i], *k):
                        adresler[no] = i.split("/")[1] + " / " + i.split("/")[0]
                        break
                continue
            if net in resmi_haritalar.KAYNAK and net not in H and no in onceki.get("adres", {}):
                adresler[no] = onceki["adres"][no]
                continue
            y = (dms(k[0]), dms(k[1]))
            if ic and None not in y and ilce_uzak(ic, y) < .5:
                yaz(y, "EPDK kaydında derece-dakika-saniye ondalık sayı gibi yazılmış")
                continue
            if il_uzak(iller, il, *k) <= 5:
                beklet(f"konum adresteki ilçeden {uzak:.0f} km uzakta")
                continue
        if no in dogru:
            continue
        if not il:
            if not (net in dizin and (y := resmi_yer(ad, dizin[net])) and km(k, y) < 1):
                beklet("adreste il yok, konum doğrulanamadı")
            continue
        d = il_uzak(iller, il, *k)
        if d > 5 and il_uzak(iller, il, k[1], k[0]) == 0:
            yaz((k[1], k[0]), "EPDK kaydında enlem ve boylam yer değiştirmiş")
        elif d > 15:
            es = [t["k"] for t in ti.get(sade(ad), []) if t["st"] == "1" and il_uzak(iller, il, *t["k"]) == 0] if net == "Trugo" else []
            if es and max(km(es[0], x) for x in es) < .3:
                yaz(es[0], "Trugo resmi haritasındaki konum")
                continue
            gizle[no] = {"ad": ad, "eski": list(k), "neden": f"EPDK konumu adresteki ilin ({il}) {round(d)} km dışında"}
        elif d > 5:
            beklet(f"konum adresteki ilden {d:.0f} km uzakta")

    ozel, elle_ozel = {}, elle.get("ozel", {})
    for r in rows:
        no, net = r[0], r[2]
        if no in gizle:
            continue
        if net in H:
            e = ozel_mi(r[1], konum[no]["yeni"] if no in konum else (r[3], r[4]), H[net])
        elif net in resmi_haritalar.KAYNAK:
            e = onceki.get("ozel", {}).get(no)
        else:
            e = elle_ozel.get("istasyon", {}).get(no)
        if e:
            ozel[no] = e
    if elle_ozel and (datetime.date.today() - datetime.date.fromisoformat(elle_ozel["kontrol"])).days > 30:
        bak.append("elle-ozel istasyon_elle.json 'ozel' listesini işletmeci haritalarından yenile, 'kontrol' tarihini yaz |")

    ekle, dusen = [], []
    for e in elle.get("ekle", []):
        if "satir" in e:  # haritası buradan da okunmayan ağlar için elle hazırlanmış satır
            r0 = e["satir"]
            if any(r[2] == r0[2] and km((r[3], r[4]), (r0[3], r0[4])) < .25 for r in rows):
                dusen.append(e["no"] + " (EPDK'ya girmiş)")
                continue
            if r0[2] in H and not resmi_yer(r0[1], dizin[r0[2]]):
                dusen.append(e["no"] + " (resmi haritada yok)")
                continue
            if r0[2] not in H and (datetime.date.today() - datetime.date.fromisoformat(e["kontrol"])).days > 30:
                bak.append(f"{e['no']} {r0[2]} {r0[1]} | resmi haritada hâlâ var mı, 'kontrol' tarihini yenile |")
            ekle.append(r0)
            continue
        es = [x for x in oi.get(govde(e["ad"]), []) if any(v["status"] not in ("UNKNOWN", "REMOVED") for v in x[1]["evses"])]
        epdk = any(r[2] == e["net"] and r[0] not in konum and km((r[3], r[4]), es[0][0]) < .25 for r in rows) if es else False
        if not es or epdk:
            dusen.append(e["ad"] + (" (EPDK'ya girmiş)" if epdk else " (resmi haritada çalışmıyor)"))
            continue
        ac = dc = t2 = ccs = 0
        for _, o in es:
            for v in o["evses"]:
                for c in v["connectors"]:
                    if c["power_type"] == "DC":
                        ccs += 1; dc = max(dc, c["max_voltage"]*c["max_amperage"]/1000)
                    else:
                        t2 += 1; ac = max(ac, e.get("ac_kw", 22))
        ekle.append([e["no"], e["ad"], e["net"], round(es[0][0][0], 5), round(es[0][0][1], 5), e["adres"],
                     round(dc), round(ac), ccs, t2, 0])

    cikti = {"_aciklama": "scripts/istasyon_denetle.py üretir; yayinla.py uygular. Elle değiştirme, istisnaları istasyon_elle.json'a yaz.",
             "tarih": datetime.date.today().isoformat(), "kaynaklar": [TRUGO, OTOPRIZ] + [v[0] for v in resmi_haritalar.KAYNAK.values()],
             "epdk": hashlib.md5(open(kay("epdk_stations.json"), "rb").read()).hexdigest(),
             "konum": konum, "gizle": gizle, "ekle": ekle, "adres": {**adresler, **elle.get("adres", {})}, "ozel": ozel, "guc": elle.get("guc", {})}
    tmp = kay("istasyon_duzeltme.json.tmp")
    json.dump(cikti, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, kay("istasyon_duzeltme.json"))
    print(f"konum {len(konum)}, gizle {len(gizle)}, ekle {len(ekle)}; özel {len(ozel)}; adres {len(cikti['adres'])}; düşen ek: {', '.join(dusen) or 'yok'}")
    print("okunamayan harita:", ", ".join(okunamayan) or "yok")
    bekleyen = {n: x for n, x in gizle.items() if x["neden"].startswith("BEKLETİLİYOR")}
    print("bekletilen:", len(bekleyen))
    for n, x in bekleyen.items():
        print("ELLE BAK", n, x["ad"], "|", x["neden"])
    if len(bekleyen) > 100:
        print("HATA: bekletilen istasyon çok fazla; EPDK adres biçimi değişmiş olabilir, yayınlamadan önce bak")
    for b in bak:
        if b.split()[0] not in gizle and b.split()[0] not in konum:
            print("ELLE BAK", b)


if __name__ == "__main__":
    main()
