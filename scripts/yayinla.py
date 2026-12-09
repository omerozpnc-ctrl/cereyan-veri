#!/usr/bin/env python3
"""Bulut kontrolünün ürettiği kampanya/fiyat verisini depodaki data.json'a işler.

Kullanım: python3 -I scripts/yayinla.py <bulut_klasoru> <depo_klasoru>
- İstasyon listesi (stations) depodaki data.json'da korunur; uygulama
  1000'den az istasyonu olan dosyayı reddettiği için bu şarttır.
- camps, price, psrc, updated, updated_tr buluttaki data.json'dan alınır.
- camps.json ve prices.json da depoya kopyalanır.
"""
import json, shutil, sys, os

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

for k in ("v", "updated", "updated_tr", "camps", "price", "psrc"):
    if k in yeni:
        eski[k] = yeni[k]

tmp = yol + ".tmp"
with open(tmp, "w", encoding="utf-8") as f:
    json.dump(eski, f, ensure_ascii=False, separators=(",", ":"))
json.load(open(tmp, encoding="utf-8"))  # geçerli JSON mu
os.replace(tmp, yol)
for ad in ("camps.json", "prices.json"):
    src = os.path.join(bulut, ad)
    if os.path.exists(src):
        shutil.copyfile(src, os.path.join(depo, ad))
print(f"tamam: {len(rows)} istasyon korundu, {len(eski['camps'])} kampanya, güncelleme {eski.get('updated')}")
