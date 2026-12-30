#!/usr/bin/env python3
"""Şarj ağlarının kendi resmi istasyon haritalarını okur (istasyon_denetle.py kullanır).

oku(klasor=None) -> {ağ: [{"ad", "k": (enlem, boylam), "erisim"}]}, [okunamayan ağlar]
"erisim": işletmeci istasyonu halka açık göstermiyorsa "ozel" ya da "sinirli"; açıksa "acik"; bilgi yoksa None.
Anahtar, data.json'daki ağ adıdır (EPDK unvanından). Yalnızca girişsiz, herkese açık sayfa ve
adresler kullanılır. Bir harita açılmaz ya da beklenen sayının %70'inden az istasyon verirse o ağ
"okunamadı" sayılır; denetim o ağın önceki düzeltmelerini korur.
Denemek için: python3 -I scripts/resmi_haritalar.py [indirilen dosyaların yazılacağı klasör]
"""
import concurrent.futures, html, json, os, re, subprocess, sys

OCPI = "https://%s.mapcontentpartners.service.electroop.io/2.2/locations"
DOLDUR = "https://cpms-api.doldurapp.com/ChargePoint/GetChargePointLocationsMap?tenantCode="
AD = ("name", "locationName", "storeName", "LocationName", "title", "StationName", "stationTitle", "LOCATION_NAME", "ad", "n", "isim")
YER = (("latitude", "longitude"), ("Latitude", "Longitude"), ("lat", "lng"), ("lat", "lon"), ("LATITUDE", "LONGITUDE"))


def sayi(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def erisim(o):
    """İşletmecinin kendi kaydındaki kullanım türü."""
    for a in ("isPublic", "is_public"):
        if o.get(a) is not None:
            return "acik" if o[a] else "ozel"
    if o.get("USING_TYPE"):
        return "acik" if "halka" in o["USING_TYPE"].lower() else "ozel"
    if o.get("accessType"):
        return "acik" if o["accessType"] == "PUBLIC" else "sinirli"
    if o.get("usageType"):
        return "acik" if o["usageType"] == "PublicUse" else "sinirli"


def yer(o):
    for a, b in YER:
        if sayi(o.get(a)) and sayi(o.get(b)):
            return sayi(o[a]), sayi(o[b])
    for c in ("coordinates", "location"):
        if isinstance(o.get(c), dict) and yer(o[c]):
            return yer(o[c])
    if isinstance(o.get("k"), list) and len(o["k"]) == 2:
        return tuple(o["k"])
    if isinstance(o.get("Coordinates"), str) and "," in o["Coordinates"]:
        p = [sayi(x) for x in o["Coordinates"].split(",")[:2]]
        return tuple(p) if None not in p else None


def gez(v, out):
    """JSON içinde adı ve konumu olan bütün kayıtları toplar."""
    if isinstance(v, dict):
        ad = next((v[a] for a in AD if isinstance(v.get(a), str) and v[a].strip()), None)
        k = yer(v)
        if ad and k:
            out.append({"ad": html.unescape(ad).strip(), "k": k, "ham": v})
        else:
            for x in v.values():
                gez(x, out)
    elif isinstance(v, list):
        for x in v:
            gez(x, out)
    return out


def js(t):
    return gez(json.loads(t), [])


def gomulu(bas):
    """Sayfa içine gömülü JSON nesneleri: 'bas' ile başlayan her nesneyi oku."""
    def f(t):
        out = []
        for m in re.finditer(bas, t):
            try:
                gez(json.JSONDecoder().raw_decode(t[m.start():])[0], out)
            except ValueError:
                pass
        return out
    return f


def desen(rx, ad, la, lo):
    def f(t):
        out = []
        for m in re.finditer(rx, t, re.S):
            la_, lo_ = sayi(m[la]), sayi(m[lo])
            if la_ and lo_:
                out.append({"ad": html.unescape(re.sub("<[^>]+>", " ", m[ad])).strip(), "k": (la_, lo_)})
        return out
    return f


def wat(t):
    out = []
    for c, la, lo, ad in re.findall(
            r'class="kart ([^"]*)"\s+data-lat="([\d.]+)"\s+data-lng="([\d.]+)".*?class="baslik">(.*?)</h4>', t, re.S):
        if sayi(la) and sayi(lo):
            out.append({"ad": html.unescape(re.sub("<[^>]+>", " ", ad)).strip(), "k": (sayi(la), sayi(lo)),
                        "erisim": "ozel" if "ozel-kullanim" in c else "acik"})
    return out


def derece(v):
    m = re.match(r"\s*(\d+)°(\d+)'([\d.]+)", v.replace("\\'", "'"))
    return int(m[1]) + int(m[2]) / 60 + float(m[3]) / 3600 if m else sayi(v)


def rst(t):
    return [{"ad": m[1], "k": (derece(m[2].strip("'")), derece(m[3].strip("'")))}
            for m in re.finditer(r'isim: "(.*?)", lat: (.*?), lng: (.*?), il:', t)]


def prosarj(t):
    return [{"ad": html.unescape(m[3].split(",")[0]).strip(), "k": (float(m[1]), float(m[2]))} for m in re.finditer(
        r'data-latitude="([\d.]+)"\s+data-longitude="([\d.]+)" data-charge-type="\d+" data-search="(.*?)"', t)]


def voltup(t):
    return [{"ad": html.unescape(m[3].split(",")[0]).strip(), "k": (float(m[1]), float(m[2]))} for m in re.finditer(
        r'data-lat="([\d.]+)" data-lng="([\d.]+)" data-mapinfo="(.*?)"', t)]


def aos(t):
    return [{"ad": html.unescape(re.sub("<[^>]+>", " ", m[1])).replace("AOS Şarj İstasyonu", "").strip(), "k": (float(m[2]), float(m[3]))}
            for m in re.finditer(r'<td class="aos-code">.*?</td>\s*<td>(.*?)</td>.*?query=([\d.]+),\s*([\d.]+)"', t, re.S)]


def zes(t):
    return [x for x in js(t) if x["ham"].get("isZesStation")]


def aksa(t):
    v = json.JSONDecoder().raw_decode(t[t.index("locationsRawData = ") + 19:])[0]
    return [{"ad": x[1], "k": (x[2], x[3])} for x in v["data"]]


def epsis(t):
    return [{"ad": x["properties"]["n"], "k": tuple(x["geometry"]["coordinates"][::-1])}
            for x in json.loads(t)["data"]["features"]]


def hizzlan(t):
    out = []
    for m in re.finditer(r'class="single-item">\s*<h2>(.*?)</h2>\s*<p>.*?</p>\s*<a href="([^"]*)"', t, re.S):
        k = re.search(r"!3d([\d.]+)!4d([\d.]+)", m[2]) or re.search(r"[@=]([\d.]+),([\d.]+)", m[2])
        if k:
            out.append({"ad": html.unescape(m[1]).strip(), "k": (float(k[1]), float(k[2]))})
    return out


# ağ: (adres, okuyucu, 30 Aralık 2026'daki kayıt sayısı)
KAYNAK = {
    "ZES": ("https://zes.net/Station/MarkerSet", zes, 1813),
    "WAT": ("https://www.watmobilite.com/istasyon-haritasi", wat, 648),
    "En Yakıt": ("https://m.enyakit.com.tr/ea_Locations.aspx", desen(
        r"LatLng\(([\d.]+),\s*([\d.]+)\), '(.*?)', '", 3, 1, 2), 374),
    "Otojet": ("https://mapsv2.hoops.com.tr/media/dudlbi2y/istasyon_listesi_kw.json", js, 512),
    "Kalyon": ("https://www.oncharge.com.tr/Home/GetStations", js, 213),
    "Aksa": ("https://www.aksasarj.com.tr/raquun/harita.asp?istasyon=0", aksa, 240),
    "D-Charge": ("https://dcharge.com.tr/istasyonlar/stations?", js, 218),
    "Borenco": ("https://mobileapi.5smartportal.com.tr/api/v1/mobile/sites", js, 196),
    "White Rose": ("https://powersarj.com/wp-json/wpgmza/v1/features/base64eJyrVkrLzClJLVKyUqqOUcpNLIjPTIlRsopRMoxR0gEJFGeUFni6FAPFomOBAsmlxSX5uW6ZqTkpELFapVoABU0Wug", js, 176),
    "Mionti Enerji": ("https://app.toger.co/api/v2/public/stations?", js, 118),
    "Cw Enerji": ("https://cv-charging.com/views/api/get_istasyon_api.php", js, 86),
    "Şarjon Yenilenebilir": ("https://info.sarjon.com.tr/api/public/stations", js, 113),
    "Full Elektrikli": ("https://multiforce.com.tr/assets/json/getAllAndFilteredStations.json", js, 27),
    "Jetco Elektrik": ("https://hizzlan.com/hizzlan-harita", hizzlan, 40),
    "Asm Dekorasyon": ("https://onizsarj.com/api/stations", js, 44),
    "Tora Teknik": ("https://torasarj.com/istasyonlar/", gomulu(r'\{"LOCATION_NAME"'), 48),
    "Beefull": ("https://beefull.com/", gomulu(r'\{"id":"?\d+"?,"title":'), 139),
    "Manas İplik": ("https://mycharge.com.tr/wp-json/mycharge/v1/istasyonlar", js, 45),
    "Akden Gemi": ("https://panel.mypower.net.tr/api/public/site", js, 15),
    "Solinved Güneş": (DOLDUR + "SOL", gomulu(r'\{"lat":[\d.]+,"lng"'), 75),
    "RHG Enertürk": (DOLDUR + "RHG", gomulu(r'\{"lat":[\d.]+,"lng"'), 89),
    "Form Elektrik": ("https://www.epsis.net/api/public/locations?lang=tr", epsis, 176),
    "360 Enerji": (OCPI % "360enerji", js, 219),
    "Lumhouse Enerji": (OCPI % "lumicle", js, 205),
    "Er Elektronik": (OCPI % "geldol", js, 188),
    "Volnet Enerji": (OCPI % "voltinet", js, 88),
    "Eka Enerji": (OCPI % "ekaenerji", js, 1777),
    "Gwesi Elektrikli": (OCPI % "greenwatt", js, 125),
    "Yeni Sürdürülebilir": (OCPI % "ecojet", js, 51),
    "Ayhan Teknoloji": ("https://aostechnology.com.tr/sarj-istasyonlarimiz/", aos, 51),
    "Gioev Şarj": ("https://cdn.dbeholding.tr/platform/assets/gioev/files/stations.json", js, 63),
    "Petrol Ofisi": ("https://www.petrolofisi.com.tr/istasyon-nerede", gomulu(r'\{"Id":\d+,"StationName"'), 7674),  # bütün akaryakıt istasyonları
    "Eşarj": ("https://cms.esarj.com/api/stations", js, 1197),
    "Pgd Enerji": ("https://pgdenergy.com/api/sarj-istasyonlari", js, 71),
    "Cns Solar": ("https://cnssolarsarj.com/harita.php?action=istasyonlari_getir", js, 28),
    "Rst Teknoloji": ("https://rstchargepoint.com/", rst, 47),
    "Proşarj Araç": ("https://getacharge.com.tr/harita/index.php", prosarj, 52),
    "Anttech Bilişim": ("https://voltup.com.tr/", voltup, 39),
    "Solargize": ("https://solargize.com.tr/istasyonlar/", desen(
        r'"name":"([^"]*)","id":"\d+","lat":"([\d.]+)",.*?"long":"([\d.]+)"', 1, 2, 3), 55),
}


def bir(ag, klasor):
    adres, okuyucu, beklenen = KAYNAK[ag]
    r = subprocess.run(["curl", "-sSL", "-f", "-m", "90", "--retry", "1", "-A", "Mozilla/5.0", adres], capture_output=True)
    t = r.stdout.decode("utf-8", "replace")
    if klasor:
        with open(os.path.join(klasor, ag.replace(" ", "_")), "w", encoding="utf-8") as f:
            f.write(t)
    try:
        o = [{"ad": x["ad"], "k": x["k"], "erisim": x.get("erisim") or erisim(x.get("ham", {}))} for x in okuyucu(t) if 35 < x["k"][0] < 43 and 25 < x["k"][1] < 46]
    except Exception as e:
        return ag, [], type(e).__name__
    return ag, o if len(o) >= .7 * beklenen else [], f"{len(o)}/{beklenen}"


def oku(klasor=None):
    H, yok = {}, []
    with concurrent.futures.ThreadPoolExecutor(10) as h:
        for ag, o, not_ in h.map(lambda a: bir(a, klasor), KAYNAK):
            if o:
                H[ag] = o
            else:
                yok.append(f"{ag} ({not_})")
    return H, yok


if __name__ == "__main__":
    H, yok = oku(sys.argv[1] if len(sys.argv) > 1 else None)
    print({a: len(o) for a, o in H.items()})
    print("halka açık olmayan:", {a: n for a, o in H.items() if (n := sum(x["erisim"] in ("ozel", "sinirli") for x in o))})
    print("okunamayan:", ", ".join(yok) or "yok")
