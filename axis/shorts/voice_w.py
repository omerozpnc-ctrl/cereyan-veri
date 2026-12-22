import re, json, os, sys, difflib, time, hashlib, torch, torchaudio, librosa
from chatterbox.tts import ChatterboxTTS
from faster_whisper import WhisperModel
from num2words import num2words
REF="/mnt/project-files/youtube-axis/ses/referans_klip.wav"
def norm(s):
    s=s.replace(",","").replace("$"," dollars ").replace("%"," percent ")
    s=re.sub(r"\d+",lambda m:" "+num2words(int(m.group()))+" ",s)
    return re.sub(r"[^a-z ]"," ",s.lower().replace("-"," ").replace("'","")).replace(" and "," ").split()
S=json.load(open("specs.json")); os.makedirs("vo",exist_ok=True)
man=json.load(open("vo/manifest.json")) if os.path.exists("vo/manifest.json") else {}
todo=[]
for s in S:
  for l in s["lines"]:
    k=hashlib.md5(l[0].encode()).hexdigest()[:10]
    if k not in man and k not in [x[0] for x in todo]: todo.append((k,l[0]))
print("todo",len(todo),flush=True)
if not todo: sys.exit(0)
T0=time.time(); LIMIT=float(sys.argv[1]) if len(sys.argv)>1 else 1e9
m=ChatterboxTTS.from_pretrained(device="cpu"); w=WhisperModel('base.en',device='cpu',compute_type='int8')
for k,t in todo:
    if time.time()-T0>LIMIT: break
    fn=f"vo/{k}.wav"; best=None
    for attempt in range(3):
      torch.manual_seed(attempt*7+1+int(os.environ.get("SEEDOFF","0")))
      wav=m.generate(t, audio_prompt_path=REF, exaggeration=0.75, cfg_weight=0.4)
      torchaudio.save(fn+".tmp.wav", wav, m.sr)
      a,_=librosa.load(fn+".tmp.wav",sr=16000)
      hyp=" ".join(x.text for x in w.transcribe(a)[0])
      r=difflib.SequenceMatcher(None,norm(t),norm(hyp)).ratio()
      if best is None or r>best[0]: best=(r,hyp); os.replace(fn+".tmp.wav",fn)
      if r>=float(os.environ.get("THR","0.85")): break
    man[k]=dict(text=t,file=fn,dur=librosa.get_duration(path=fn),score=round(best[0],3),heard=best[1])
    print(k,round(best[0],2),round(man[k]["dur"],1),t[:40],"|",best[1][:60],flush=True)
    json.dump(man,open("vo/manifest.json","w"),indent=1)
