"""Cereyan Instagram kuyruğu: sıradaki gönderiyi Instagram API (Instagram ile giriş) üzerinden paylaşır.

Gizli değişken: IG_TOKEN (Instagram hesabının uzun ömürlü erişim anahtarı). Yoksa hiçbir şey yapmaz.
Kuyruk ve medya ICERIK_DALI dalında durur; medya Instagram'a raw.githubusercontent adresinden verilir.
"""
import json, os, sys, time, datetime, urllib.request, urllib.parse
from zoneinfo import ZoneInfo

API = "https://graph.instagram.com/v26.0"
DAL = os.environ.get("ICERIK_DALI", "main")
BASE = f"https://raw.githubusercontent.com/omerozpnc-ctrl/cereyan-veri/{DAL}/instagram/medya/"
KUYRUK = os.path.join(os.path.dirname(__file__), "..", "instagram", "kuyruk.json")


def istek(method, path, **params):
    data = urllib.parse.urlencode(params).encode()
    url = path if path.startswith("http") else API + path
    if method == "GET":
        req = urllib.request.Request(url + "?" + data.decode())
    else:
        req = urllib.request.Request(url, data=data, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        govde = e.read().decode(errors="replace")
        govde = govde.replace(params.get("access_token", "") or "§", "***")
        raise SystemExit(f"Instagram API hatası {e.code}: {govde}")


def bekle_hazir(cid, token, deneme=20):
    for _ in range(deneme):
        d = istek("GET", f"/{cid}", fields="status_code", access_token=token)
        s = d.get("status_code")
        print("  durum:", s)
        if s == "FINISHED":
            return
        if s in ("ERROR", "EXPIRED"):
            raise SystemExit(f"Medya hazırlanamadı: {d}")
        time.sleep(30)
    raise SystemExit("Medya 10 dakikada hazır olmadı")


def main():
    token = os.environ.get("IG_TOKEN", "").strip()
    bugun = datetime.datetime.now(ZoneInfo("Europe/Istanbul")).date().isoformat()
    kuyruk = json.load(open(KUYRUK, encoding="utf-8"))
    sira = next((g for g in kuyruk["gonderiler"] if g["durum"] == "bekliyor"), None)
    if not sira:
        print("Kuyruk boş."); return
    if sira["tarih"] > bugun:
        print(f"Sıradaki gönderi {sira['no']} için tarih {sira['tarih']}, bugün {bugun}. Bekleniyor."); return
    if sira.get("dogrulama_gerekli") and sira.get("dogrulandi") != bugun:
        print(f"Gönderi {sira['no']} bugün resmi kaynaktan doğrulanmadı (dogrulandi={sira.get('dogrulandi')}). Paylaşılmadı, sıra bekliyor."); return
    if not token:
        print("IG_TOKEN tanımlı değil, paylaşım yapılmadı."); return
    if os.environ.get("KURU_CALISMA") == "1":
        print("Kuru çalışma: paylaşılacaktı ->", sira["no"], sira["medya"]); return

    print(f"Gönderi {sira['no']} paylaşılıyor ({sira['tur']})")
    if sira["tur"] == "reels":
        p = dict(media_type="REELS", video_url=BASE + sira["medya"], caption=sira["aciklama"], access_token=token)
        if sira.get("kapak"):
            p["cover_url"] = BASE + sira["kapak"]
    else:
        p = dict(image_url=BASE + sira["medya"], caption=sira["aciklama"], access_token=token)
    cid = istek("POST", "/me/media", **p)["id"]
    bekle_hazir(cid, token)
    mid = istek("POST", "/me/media_publish", creation_id=cid, access_token=token)["id"]
    sira["durum"] = "paylasildi"
    sira["paylasim_tarihi"] = datetime.datetime.now(ZoneInfo("Europe/Istanbul")).isoformat(timespec="minutes")
    sira["media_id"] = mid
    json.dump(kuyruk, open(KUYRUK, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("Paylaşıldı, media_id:", mid)


if __name__ == "__main__":
    main()
