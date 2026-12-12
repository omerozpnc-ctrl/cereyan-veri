# Axis Explained üretim hattı

Kanal: https://www.youtube.com/@AxisExplained (UCpMTe_eh242t83u1ylJ5Ckg)

## Kurulum (bulut, CPU)
```
python3 -m venv ~/tts && . ~/tts/bin/activate
pip install chatterbox-tts "setuptools<81" faster-whisper num2words matplotlib soundfile
```
huggingface.co ağ izni gerekli (model indirme). Ses referansı repoda değil, proje dosyalarında.

## Bir video
1. `videos/vN/script.txt`: sahneler `#` ile ayrılır. Rakamları yazıyla yaz; "BloombergNEF" yerine "Bloomberg New Energy Finance".
2. Videonun klasöründe `python ../../pipeline/voice.py 520` (devam ettirilebilir; arka plan süreçleri oturum bitince ölür, 9 dk parçalarla önplanda çalıştır).
3. Sahne süreleri + ses birleştirme + SRT (bkz. v1), `rs.py` ile sahneleri çiz, ffmpeg concat.

## Kurallar
- Her rakam resmi/birincil kaynaktan; kaynaklar açıklamada.
- Yatırım tavsiyesi, siyaset, sağlık önerisi yok. Başkasının klibi/müziği yok.
- Yükleme yalnızca YouTube Studio'dan (API onaysız projede videoyu kalıcı gizli kilitler).
