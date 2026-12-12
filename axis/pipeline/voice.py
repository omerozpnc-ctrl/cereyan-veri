import re, json, os, sys, difflib, torch, torchaudio, librosa
from chatterbox.tts import ChatterboxTTS
from faster_whisper import WhisperModel
REF="/mnt/project-files/youtube-axis/ses/referans_klip.wav"
m=ChatterboxTTS.from_pretrained(device="cpu"); w=WhisperModel('base.en',device='cpu',compute_type='int8')
from num2words import num2words
def norm(s):
    s=s.replace(",","").replace("$"," dollars ").replace("%"," percent ")
    s=re.sub(r"\d+",lambda m:" "+num2words(int(m.group()),to="year" if 1900<int(m.group())<2100 else "cardinal")+" ",s)
    return re.sub(r"[^a-z ]"," ",s.lower().replace("-"," ")).replace(" and "," ").split()
scenes=[s.strip() for s in open("script.txt").read().split("#")]
os.makedirs("vo",exist_ok=True)
man=json.load(open("vo/manifest.json")) if os.path.exists("vo/manifest.json") else []
done={(x["scene"],x["idx"]) for x in man}
import time; T0=time.time(); LIMIT=float(sys.argv[1]) if len(sys.argv)>1 else 1e9
for si,sc in enumerate(scenes):
  sents=[x for x in re.split(r'(?<=[.!?])\s+', sc.replace("\n"," ")) if x.strip()]
  for ti,t in enumerate(sents):
    if (si,ti) in done: continue
    if time.time()-T0>LIMIT: sys.exit(0)
    fn=f"vo/s{si:02d}_{ti:02d}.wav"; best=None
    for attempt in range(3):
      torch.manual_seed(attempt*7+1)
      wav=m.generate(t, audio_prompt_path=REF)
      torchaudio.save(fn+".tmp.wav", wav, m.sr)
      a,_=librosa.load(fn+".tmp.wav",sr=16000)
      hyp=" ".join(x.text for x in w.transcribe(a)[0])
      r=difflib.SequenceMatcher(None,norm(t),norm(hyp)).ratio()
      if best is None or r>best[0]: best=(r,hyp); os.replace(fn+".tmp.wav",fn)
      if r>=0.8: break
    d=librosa.get_duration(path=fn)
    man.append(dict(scene=si,idx=ti,text=t,file=fn,dur=d,score=round(best[0],3),heard=best[1]))
    print(si,ti,round(best[0],2),round(d,1),flush=True)
    json.dump(man,open("vo/manifest.json","w"),indent=1)
