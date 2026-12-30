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
 5. istasyon_elle.json "ekle": EPDK listesinde olmayan ama işletmecinin resmi haritasında çalışan
    istasyon. Haritadan kalkarsa ya da EPDK'ya girerse kendiliğinden düşer.
Her düzeltme EPDK'daki eski konumu taşır; EPDK kaydı değişirse eski düzeltme uygulanmaz.
"""
import datetime, json, math, os, re, subprocess, sys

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


def main():
    depo = sys.argv[1]
    arg = lambda n: open(sys.argv[sys.argv.index(n)+1], encoding="utf-8").read() if n in sys.argv else None
    kay = lambda n: os.path.join(depo, "kaynak", n)
    rows = json.load(open(kay("epdk_stations.json"), encoding="utf-8"))["rows"]
    iller = json.load(open(kay("iller.json"), encoding="utf-8"))["iller"]
    elle = json.load(open(kay("istasyon_elle.json"), encoding="utf-8"))
    T = trugo_oku(arg("--trugo") or indir(TRUGO))
    O = [o for o in json.loads(arg("--otopriz") or indir(OTOPRIZ))["data"] if o.get("publish")]
    if len(T) < 1000 or len(O) < 800:
        sys.exit(f"HATA: resmi haritalar eksik (Trugo {len(T)}, Otopriz {len(O)}); eski düzeltme korunuyor")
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

    konum, gizle = {}, {}
    dogru = elle.get("konum_dogru", {})
    for r in rows:
        no, ad, net, k, adres = r[0], r[1], r[2], (r[3], r[4]), r[5]
        m = re.search(r"/\s*([^/]+)$", adres)
        il = m.group(1).strip().translate(UP).upper() if m else None
        il = il if il in iller else None

        def yaz(yeni, neden):
            konum[no] = {"ad": ad, "eski": list(k), "yeni": [round(yeni[0], 5), round(yeni[1], 5)],
                         "neden": neden, "km": round(km(k, yeni), 1)}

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
        if not il or no in dogru:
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

    ekle, dusen = [], []
    for e in elle.get("ekle", []):
        es = [x for x in oi.get(govde(e["ad"]), []) if any(v["status"] not in ("UNKNOWN", "REMOVED") for v in x[1]["evses"])]
        epdk = any(r[2] == e["net"] and km((r[3], r[4]), es[0][0]) < .25 for r in rows) if es else False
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
             "tarih": datetime.date.today().isoformat(), "kaynaklar": [TRUGO, OTOPRIZ],
             "konum": konum, "gizle": gizle, "ekle": ekle, "adres": elle.get("adres", {})}
    tmp = kay("istasyon_duzeltme.json.tmp")
    json.dump(cikti, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, kay("istasyon_duzeltme.json"))
    print(f"konum {len(konum)}, gizle {len(gizle)}, ekle {len(ekle)}; düşen ek: {', '.join(dusen) or 'yok'}")


main()
