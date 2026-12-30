#!/usr/bin/env python3
"""EPDK istasyon listesini indirir, kaynak/epdk_stations.json'u yeniler (Mac gerekmez).

Kullanım: python3 -I scripts/epdk_cek.py <depo> [--ham dosya.json]
EPDK saatte yaklaşık bir isteğe yanıt verir; liste bugün alındıysa yeniden istenmez.
Ağ adı: bir işletmeci unvanının istasyonları yayındaki data.json'da hangi adlaysa o ad sürer (30 Ara 2026: ZES'in unvanı
"Electrip Enerji" oldu, 1.800 istasyon fiyatsız kaldı). Yeni unvanın adı ilk iki kelimesidir ve yazdırılır.
Kişi adı içerebilen sarjIstasyonuIsletmecisi alanı hiç kullanılmaz.
Hata olursa eski dosyaya dokunulmaz.
"""
import collections, datetime, json, os, subprocess, sys

URL = "https://apigateway.epdk.gov.tr/sarjIstasyonlari"
UP = str.maketrans("iı", "İI")
ATLA = {"A.Ş.", "AŞ", "ANONİM", "LİMİTED", "LTD.", "ŞTİ.", "ŞİRKETİ", "TİCARET", "SANAYİ", "VE"}


def up(s):
    return (s or "").translate(UP).upper()


def baslik(w):
    w = w.lower().replace("i̇", "i")
    return w[:1].translate(UP).upper() + w[1:]


def sayi(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def main():
    yol = os.path.join(sys.argv[1], "kaynak", "epdk_stations.json")
    eski = json.load(open(yol, encoding="utf-8"))
    bugun = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=3)).date().isoformat()
    onceki = {r[0]: r[2] for r in json.load(open(os.path.join(sys.argv[1], "data.json"), encoding="utf-8"))["stations"]["rows"]}
    if "--ham" in sys.argv:
        ham = open(sys.argv[sys.argv.index("--ham") + 1], encoding="utf-8").read()
    elif eski["fetched"] == bugun:
        # Listeyi bugün Mac yazdıysa ağ adları eski kurala göre olabilir: yayındaki adlara çevir.
        c = collections.defaultdict(collections.Counter)
        for r in eski["rows"]:
            if r[0] in onceki:
                c[r[2]][onceki[r[0]]] += 1
        ad = {n: x.most_common(1)[0][0] for n, x in c.items()}
        fark = {n: a for n, a in ad.items() if n != a}
        if fark:
            for r in eski["rows"]:
                r[2] = ad.get(r[2], r[2])
            json.dump(eski, open(yol + ".tmp", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
            os.replace(yol + ".tmp", yol)
        return print("EPDK listesi bugün zaten alınmış:", eski["n"], "; düzeltilen ağ adı:", fark or "yok")
    else:
        r = subprocess.run(["curl", "-sS", "-f", "-m", "180", "-X", "GET", "-H", "Content-Type: application/json",
                            "--data", "{}", URL], capture_output=True)
        if r.returncode:
            sys.exit(f"UYARI: EPDK listesi alınamadı ({r.stderr.decode()[:120].strip()}); {eski['fetched']} listesi korunuyor")
        ham = r.stdout.decode("utf-8")
    try:
        v = json.loads(ham)
        kayit = v["data"] if isinstance(v, dict) else v
    except (ValueError, KeyError):
        sys.exit(f"UYARI: EPDK yanıtı okunamadı; {eski['fetched']} listesi korunuyor")

    ag = collections.defaultdict(collections.Counter)
    for r in kayit:
        no = (r.get("sarjIstasyonuNo") or "").strip()
        if no in onceki:
            ag[up(r.get("sarjAgiIsletmecisiUnvan"))][onceki[no]] += 1
    yeni_ag = set()

    def ad(unvan):
        if ag.get(unvan):
            return ag[unvan].most_common(1)[0][0]
        n = " ".join(baslik(w) for w in [w for w in unvan.split() if w not in ATLA][:2]) or "Şarj istasyonu"
        yeni_ag.add(n)
        return n

    rows = []
    for r in kayit:
        la, lo = sayi(r.get("enlem")), sayi(r.get("boylam"))
        if not up(r.get("hizmetSekli")).startswith("HALKA") or la is None or lo is None or not (35 <= la <= 43 and 25 <= lo <= 45):
            continue
        dc = ac = ccs = t2 = cha = 0
        for s in r.get("soketler") or []:
            tur, p = up(s.get("soketTuru")), sayi(s.get("soketGucu")) or 0
            if "CHADEMO" in tur:
                cha += 1; dc = max(dc, p)
            elif up(s.get("soketTipi")) == "DC" or tur.startswith("DC"):
                ccs += 1; dc = max(dc, p)
            else:
                t2 += 1; ac = max(ac, p)
        rows.append([(r.get("sarjIstasyonuNo") or "").strip(), " ".join((r.get("sarjIstasyonuAdi") or "").split()),
                     ad(up(r.get("sarjAgiIsletmecisiUnvan"))), round(la, 5), round(lo, 5),
                     " ".join((r.get("adres") or "").split()), round(dc), round(ac), ccs, t2, cha])
    rows.sort(key=lambda x: x[0])
    if len(rows) < .97 * len(eski["rows"]):
        sys.exit(f"HATA: EPDK listesi {len(eski['rows'])} -> {len(rows)} istasyona düştü; eski liste korunuyor")
    json.dump({"src": eski["src"], "url": URL, "fetched": bugun, "n": len(rows), "count": len(rows), "rows": rows},
              open(yol + ".tmp", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    os.replace(yol + ".tmp", yol)
    y = {r[0]: r for r in rows}
    e = {r[0]: r for r in eski["rows"]}
    print(f"EPDK {eski['fetched']} -> {bugun}: {len(rows)} istasyon; yeni {len(y.keys() - e.keys())}, kalkan {len(e.keys() - y.keys())}, "
          f"konumu değişen {sum(y[n][3:5] != e[n][3:5] for n in y.keys() & e.keys())}")
    print("yeni ağ adı:", ", ".join(sorted(yeni_ag)) or "yok")


if __name__ == "__main__":
    main()
