#!/usr/bin/env python3
"""İstasyonların yürüme mesafesindeki yerleri (restoran, kafe, cami, tuvalet, akaryakıt, market…) OpenStreetMap'ten çıkarır.

Kullanım:
  curl -o tr.osm.pbf https://download.openstreetmap.fr/extracts/europe/turkey.osm.pbf   (~730 MB; pip install osmium)
  python3 -I scripts/tesis_uret.py tr.osm.pbf <depo_klasoru> YYYY-MM-DD(harita verisinin tarihi)
Çıktı: tesis/<enlem*2>_<boylam*2>.json = {"t":tarih,"s":{istasyon no:[[tür,ad,metre],…]}}, tesis/liste.json = var olan kareler
Tür: r restoran, f hızlı yemek, k kafe, c cami/mescit, w tuvalet, y akaryakıt, m market, a AVM, t dinlenme tesisi, o otel, p çocuk parkı
Otoyolun ya da bölünmüş ana yolun karşı tarafındaki yerler yazılmaz. Lisans: ODbL, © OpenStreetMap katkıcıları.
"""
import collections, json, math, os, shutil, sys

SINIR = {"r": 6, "f": 4, "k": 5, "c": 1, "w": 1, "y": 2, "m": 3, "a": 1, "t": 1, "o": 1, "p": 1}
YARICAP = {"a": 350, "t": 350}  # metre; diğerleri 300
AD = ("name:tr", "name", "brand", "operator")


def tur(t):
    a, s, h, o = t.get("amenity"), t.get("shop"), t.get("highway"), t.get("tourism")
    if a in ("restaurant", "food_court"): return "r"
    if a == "fast_food": return "f"
    if a == "cafe" or s in ("coffee", "pastry", "confectionery"): return "k"
    if (a == "place_of_worship" and t.get("religion", "muslim") == "muslim") or a == "prayer_room": return "c"
    if a == "toilets": return "w"
    if a == "fuel": return "y"
    if s in ("supermarket", "convenience", "bakery"): return "m"
    if s == "mall": return "a"
    if h in ("services", "rest_area"): return "t"
    if o in ("hotel", "motel"): return "o"
    if t.get("leisure") == "playground": return "p"


def oku(pbf):
    import osmium
    yer, yol = [], []
    fp = osmium.FileProcessor(pbf).with_areas().with_locations().with_filter(
        osmium.filter.KeyFilter("amenity", "shop", "highway", "tourism", "leisure"))
    for x in fp:
        if x.is_relation(): continue
        t = x.tags
        if x.is_way():
            h = t.get("highway")
            if (h == "motorway" or (h == "trunk" and t.get("oneway") == "yes")) and t.get("tunnel") != "yes":
                yol.append([(q.lat, q.lon) for q in x.nodes if q.location.valid()])
            continue
        if t.get("access") in ("private", "no") or t.get("disused") == "yes" or t.get("abandoned") == "yes": continue
        k = tur(t)
        if not k: continue
        if x.is_node(): la, ln = x.location.lat, x.location.lon
        else:
            p = [(q.lat, q.lon) for r in x.outer_rings() for q in r]
            if not p: continue
            la, ln = sum(a for a, _ in p) / len(p), sum(b for _, b in p) / len(p)
        yer.append((k, " ".join(next((t.get(i) for i in AD if t.get(i)), "").split())[:60], la, ln))
    return yer, yol


def main():
    pbf, depo, gun = sys.argv[1:4]
    yer, yol = oku(pbf)
    K = 100
    ky, kr = collections.defaultdict(list), collections.defaultdict(list)
    for y in yer: ky[int(y[2] * K), int(y[3] * K)].append(y)
    for p in yol:
        for a, b in zip(p, p[1:]):
            n = max(1, math.ceil(max(abs(a[0] - b[0]), abs(a[1] - b[1])) * K))
            for q in {(int((a[0] + (b[0] - a[0]) * i / n) * K), int((a[1] + (b[1] - a[1]) * i / n) * K)) for i in range(n + 1)}:
                kr[q].append((a, b))
    yon = lambda p, q, r: (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    keser = lambda a, b, c, d: yon(a, b, c) * yon(a, b, d) < 0 and yon(c, d, a) * yon(c, d, b) < 0
    komsu = lambda la, ln: [(int(la * K) + i, int(ln * K) + j) for i in (-1, 0, 1) for j in (-1, 0, 1)]
    cik = collections.defaultdict(dict)
    for s in json.load(open(os.path.join(depo, "data.json"), encoding="utf-8"))["stations"]["rows"]:
        no, la, ln = s[0], s[3], s[4]
        cos, hk = math.cos(math.radians(la)), komsu(la, ln)
        yollar = [r for q in hk for r in kr.get(q, ())]
        ad = []
        for q in hk:
            for k, n, a, b in ky.get(q, ()):
                m = math.hypot((a - la) * 111200, (b - ln) * 111200 * cos)
                if m <= YARICAP.get(k, 300) and not any(keser((la, ln), (a, b), c, d) for c, d in yollar): ad.append((m, k, n))
        ad.sort()
        gor, say, L = set(), collections.Counter(), []
        for m, k, n in ad:
            if k in "rfkymao" and not n: continue  # adsız restoran/kafe/akaryakıt göstermeye yaramaz
            if (k, n.casefold()) in gor or say[k] >= SINIR[k]: continue
            gor.add((k, n.casefold())); say[k] += 1; L.append([k, n, round(m)])
        if L: cik[f"{math.floor(la * 2)}_{math.floor(ln * 2)}"][no] = L
    hedef = os.path.join(depo, "tesis")
    if sum(map(len, cik.values())) < 5000: sys.exit("Beklenenden az istasyon eşleşti, yazılmadı")
    shutil.rmtree(hedef, ignore_errors=True); os.makedirs(hedef)
    yaz = lambda ad, v: json.dump(v, open(os.path.join(hedef, ad), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    for q, v in cik.items(): yaz(q + ".json", {"t": gun, "s": v})
    yaz("liste.json", {"t": gun, "kaynak": "© OpenStreetMap katkıcıları (ODbL)", "k": sorted(cik)})
    print(len(yer), "yer,", len(yol), "yol,", sum(map(len, cik.values())), "istasyon,", len(cik), "kare")


main()
