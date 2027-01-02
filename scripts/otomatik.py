#!/usr/bin/env python3
"""sayfa_oku.js çıktısını son doğrulanan hâlle karşılaştırır, sonucu kaynak/otomatik.json'a yazar.

Kullanım: python3 -I scripts/otomatik.py <okuma.json> <depo>
Yeni fiyat ya da koşul ASLA kendiliğinden yazılmaz. Yalnızca "resmi sayfa son doğrulamadan beri
aynı" denebiliyorsa doğrulama tarihi ilerler. Durumlar:
  ayni        sayfadaki fiyat kümesi / kampanya satırları kayıttakiyle birebir aynı -> iso = bugün
  degisti     sayfa farklı -> tarih ilerlemez; günlük kontrol sayfayı okuyup düzeltir
              (neden "ilk okuma" ise eski hâl hiç kaydedilmemiş; simdi kayıttaki tutarla karşılaştırılır)
  fiyat_yok   sayfa okundu ama uygulamadaki AC ya da DC fiyatı sayfada yok -> degisti gibi
  okunamadi   sayfa açılmadı -> tarih ilerlemez
Kayıttaki hâl (s / l), günlük kontrol o ağı/kampanyayı sayfa değiştikten sonra doğruladığında
(prices.json'da d, camps.json'da checked) kendiliğinden yenilenir.
"""
import datetime, json, os, sys

AY = ["Oca","Şub","Mar","Nis","May","Haz","Tem","Ağu","Eyl","Eki","Kas","Ara"]


def iso(d):
    """'31 Ara 2026' -> '2026-12-31'; çözülemezse ''."""
    try:
        g, a, y = d.split()[:3]
        return datetime.date(int(y), AY.index(a) + 1, int(g)).isoformat()
    except (ValueError, AttributeError):
        return ""


def karsilastir(k, okunan, alan, deger, dogrulandi, bugun, uygun=True):
    """k: önceki kayıt, deger: kayıtlı fiyat/koşul özeti, dogrulandi: günlük kontrolün doğrulama tarihi."""
    k = dict(k or {})
    if "hata" in okunan:
        return {**k, "durum": "okunamadi", "neden": okunan["hata"]}
    k.pop("neden", None)
    yeni = okunan[alan]
    if not uygun:
        return {**k, "durum": "fiyat_yok", "fark_iso": k.get("fark_iso") or bugun, "simdi": yeni}
    if k.get("deger") == deger and k.get(alan) == yeni:
        return {alan: yeni, "deger": deger, "iso": bugun, "durum": "ayni"}
    # İlk kayıt ya da değişiklikten sonra günlük kontrolün doğruladığı hâl: yeni temel.
    fark = k.get("fark_iso") or bugun
    if dogrulandi >= fark:
        return {alan: yeni, "deger": deger, "iso": dogrulandi, "durum": "ayni"}
    if alan not in k:
        k["neden"] = "ilk okuma: karşılaştırılacak eski hâl yok"
    return {**k, "durum": "degisti", "fark_iso": fark, "simdi": yeni}


def main():
    okuma, depo = json.load(open(sys.argv[1], encoding="utf-8")), sys.argv[2]
    yol = os.path.join(depo, "kaynak", "otomatik.json")
    eski = json.load(open(yol, encoding="utf-8")) if os.path.exists(yol) else {}
    p = json.load(open(os.path.join(depo, "prices.json"), encoding="utf-8"))
    camps = {c["id"]: c for c in json.load(open(os.path.join(depo, "camps.json"), encoding="utf-8"))}
    bugun = datetime.date.today().isoformat()
    out = {"tarih": bugun, "fiyat": {}, "kampanya": {}}
    for ad, o in okuma["fiyat"].items():
        fiyat = p["PRICE"][ad]
        out["fiyat"][ad] = karsilastir(eski.get("fiyat", {}).get(ad), o, "s", fiyat, iso(p["PSRC"][ad].get("d")), bugun,
                                       uygun="hata" in o or all(x in o["s"] for x in fiyat if x))
    for ad, o in okuma["kampanya"].items():
        c = camps[ad]
        # Seçili istasyon listeleri ayrı betikle yenilenir; burada yalnız koşullara bakılır.
        deger = {x: v for x, v in c.items() if x not in ("checked", "pts", "ids")}
        out["kampanya"][ad] = karsilastir(eski.get("kampanya", {}).get(ad), o, "l", deger, iso(c.get("checked")), bugun)
    # Kart dışı ücretler (işgal, bekleme): kaynak/ek_ucret.json, doğrulama tarihi d
    ek = json.load(open(os.path.join(depo, "kaynak", "ek_ucret.json"), encoding="utf-8"))["ag"]
    out["ek"] = {}
    for ad, o in okuma.get("ek", {}).items():
        deger = {x: v for x, v in ek[ad].items() if x != "d"}
        out["ek"][ad] = karsilastir(eski.get("ek", {}).get(ad), o, "l", deger, iso(ek[ad].get("d")), bugun)
    with open(yol + ".tmp", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    os.replace(yol + ".tmp", yol)
    for tur in ("fiyat", "kampanya", "ek"):
        for d in ("ayni", "degisti", "fiyat_yok", "okunamadi"):
            ad = [a for a, k in out[tur].items() if k["durum"] == d]
            print(f"{tur} {d}: {len(ad)}" + ("" if d == "ayni" else " " + ", ".join(ad)))
    n = sum(k["durum"] != "okunamadi" for k in out["fiyat"].values())
    if n < len(out["fiyat"]) / 2:
        sys.exit(f"HATA: fiyat sayfalarının yarısından azı okundu ({n}/{len(out['fiyat'])})")


if __name__ == "__main__":
    main()
