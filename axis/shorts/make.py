import json, sys, os, re, difflib, subprocess, numpy as np, soundfile as sf, librosa, hashlib, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Rectangle, Polygon, FancyBboxPatch, Ellipse, Wedge
from matplotlib.animation import FuncAnimation, FFMpegWriter
plt.rcParams.update({"font.family":"Inter"})
BG="#0E1A2B"; FG="#F4F1EA"; AMB="#FFB020"; RED="#FF6B5A"; MUT="#B9C4D3"; FPS=30; SR=48000
S={s["id"]:s for s in json.load(open("specs.json"))}
def key(t): return hashlib.md5(t.encode()).hexdigest()[:10]
def nw(x): return re.sub(r"[^a-z0-9]","",x.lower())
# ---------- audio ----------
def clip(text):
    a,_=librosa.load(f"vo/{key(text)}.wav",sr=SR)
    _,(i0,i1)=librosa.effects.trim(a,top_db=35); a=a[max(0,i0-int(0.06*SR)):min(len(a),i1+int(0.04*SR))]
    # cut junk before first expected word using whisper word timestamps
    from faster_whisper import WhisperModel
    global W
    if "W" not in globals(): W=WhisperModel('base.en',device='cpu',compute_type='int8')
    segs,_=W.transcribe(librosa.resample(a,orig_sr=SR,target_sr=16000),word_timestamps=True)
    words=[w for s in segs for w in s.words]
    first=nw(text.split()[0])
    for i,w in enumerate(words[:4]):
        if difflib.SequenceMatcher(None,nw(w.word),first).ratio()>0.6:
            if i>0:
                cut=max(0,words[i].start-0.06); a=a[int(cut*SR):]; print("  trimmed",[x.word for x in words[:i]],"from",text[:30])
            break
    fade=int(0.01*SR); a[:fade]*=np.linspace(0,1,fade); a[-fade:]*=np.linspace(1,0,fade)
    return a
def build_audio(s):
    parts=[]; scenes=[]; caps=[]; t=0.25
    for li,(txt,big,ic) in enumerate(s["lines"]):
        a=clip(txt); d=len(a)/SR
        scenes.append([t if li else 0,d]); parts.append((t,a))
        ws=txt.split(); n=len(ws); chunks=[ws[i:i+3] for i in range(0,n,3)]
        tot=sum(len(" ".join(c)) for c in chunks); u=t
        for c in chunks:
            dd=d*len(" ".join(c))/tot; caps.append([u,u+dd," ".join(c)]); u+=dd
        t+=d+(0.18 if li<len(s["lines"])-2 else 0.35)
    total=t+0.9
    for i in range(len(scenes)-1): scenes[i][1]=scenes[i+1][0]-scenes[i][0]
    scenes[-1][1]=total-scenes[-1][0]
    v=np.zeros(int(total*SR)+SR)
    for st,a in parts: i=int(st*SR); v[i:i+len(a)]+=a
    v=v[:int(total*SR)]; v=v/np.max(np.abs(v))*0.9
    # music: pluck arpeggio 120 bpm + kick + whoosh at scene starts
    rng=np.random.default_rng(len(s["id"])); m=np.zeros_like(v); beat=0.5
    roots=50+(sum(map(ord,s["id"]))%12)
    prog=[[0,4,7,12],[-3,0,4,9],[-7,-3,0,5],[-5,-1,2,7]]
    for k in range(int(total/beat*2)):
        st=k*beat/2; ch=prog[(k//8)%4]; note=roots+ch[k%4]+(12 if k%8>=6 else 0)
        f=440*2**((note-69)/12); n=int(0.35*SR); tt=np.arange(n)/SR
        tone=(np.sin(2*np.pi*f*tt)+0.3*np.sin(4*np.pi*f*tt))*np.exp(-tt*9)
        i=int(st*SR); m[i:i+n]+=0.25*tone[:len(m[i:i+n])]
        if k%2==0:
            n2=int(0.2*SR); tt=np.arange(n2)/SR; kick=np.sin(2*np.pi*(50+80*np.exp(-tt*30))*tt)*np.exp(-tt*18)
            m[i:i+n2]+=0.5*kick[:len(m[i:i+n2])]
    for st,_ in scenes[1:]:
        n=int(0.35*SR); nz=rng.normal(0,1,n); env=np.sin(np.linspace(0,np.pi,n))**2
        nz=np.convolve(nz,np.ones(30)/30,"same")*env; i=max(0,int((st-0.15)*SR)); m[i:i+n]+=0.6*nz[:len(m[i:i+n])]
    m=m/np.max(np.abs(m))*0.9
    fo=int(0.8*SR); m[-fo:]*=np.linspace(1,0,fo)
    sf.write(f"out/{s['id']}_voice.wav",v,SR); sf.write(f"out/{s['id']}_music.wav",m,SR)
    json.dump(dict(scenes=scenes,caps=caps,total=total),open(f"out/{s['id']}_plan.json","w"))
# ---------- visuals ----------
def ease(p): p=min(max(p,0),1); return 1-(1-p)**3
def pop(p): p=min(max(p,0),1); return 1+0.3*np.sin(p*np.pi)*(1-p) if p<1 else 1
def heart(ax,x,y,r,c,a=1):
    t=np.linspace(0,2*np.pi,80); hx=16*np.sin(t)**3; hy=13*np.cos(t)-5*np.cos(2*t)-2*np.cos(3*t)-np.cos(4*t)
    ax.add_patch(Polygon(np.c_[x+hx*r/16,y+hy*r/16],color=c,alpha=a))
def cube(ax,x,y,r,c,a=1):
    ax.add_patch(Polygon([[x-r,y],[x,y-r*.55],[x+r,y],[x,y+r*.55]],color=c,alpha=a))
    ax.add_patch(Polygon([[x-r,y],[x,y-r*.55],[x,y-r*1.6],[x-r,y-r*1.05]],color=c,alpha=a*.75))
    ax.add_patch(Polygon([[x+r,y],[x,y-r*.55],[x,y-r*1.6],[x+r,y-r*1.05]],color=c,alpha=a*.5))
def pyramid(ax,x,y,r,a=1):
    ax.add_patch(Polygon([[x-r,y],[x+r,y],[x,y+r*.95]],color="#E3B868",alpha=a))
    ax.add_patch(Polygon([[x,y],[x+r,y],[x,y+r*.95]],color="#B88A3E",alpha=a))
def jar(ax,x,y,r,a=1):
    ax.add_patch(FancyBboxPatch((x-r,y-r),2*r,1.7*r,boxstyle=f"round,pad=0,rounding_size={r*.4}",color=AMB,alpha=a))
    ax.add_patch(Rectangle((x-r*.8,y+.7*r),1.6*r,.35*r,color="#8A5A2B",alpha=a))
    ax.text(x,y-.1*r,"HONEY",ha="center",va="center",fontsize=30,weight="black",color="#5A3A10",alpha=a)
def icon(ax,ic,p,col,li,s):
    q=ease(p*2.5); b=1+0.06*np.sin(p*20)
    if ic=="heart3":
        for i,x in enumerate([30,54,78]):
            c="#5AA9FF" if (s["id"]=="octopus" and li==5) else RED
            heart(ax,x,72,11*q*(b if i==2 or li!=1 else 1),c)
        if li==1: ax.text(54,50,"gills   gills    body",ha="center",fontsize=30,color=MUT)
    elif ic=="flat":
        xs=np.linspace(10,98,300); stop=ease(p*1.5)
        ys=72+np.where(xs<54,10*np.sin(xs*1.2)*np.exp(-((xs%12)-6)**2/4),0)*1+np.where(xs<54,0,0)
        ys=np.where(xs<54,72+14*np.exp(-((xs%14)-7)**2/1.5),72)
        k=int(300*stop); ax.plot(xs[:k],ys[:k],color=RED,lw=7)
    elif ic=="drop":
        t=np.linspace(0,2*np.pi,80); r=14*q
        ax.add_patch(Polygon(np.c_[54+r*np.sin(t)*np.where(np.cos(t)<0,1,np.abs(np.sin(t/2))**.8*1.0),70+r*np.cos(t)*1.4],color="#3D7BFF"))
    elif ic=="cube": cube(ax,54,84,18*q*b,col)
    elif ic=="cubes":
        n=int(100*ease(p/0.8))
        for i in range(n): cube(ax,18+(i%10)*8,104-(i//10)*5,3.2,col)
        ax.text(54,42,f"{n}",ha="center",fontsize=60,weight="black",color=col)
    elif ic=="star":
        r=12*q*b
        for k in range(12):
            a_=k*np.pi/6+p; ax.plot([54+r*1.3*np.cos(a_),54+r*2*np.cos(a_)],[72+r*1.3*np.sin(a_),72+r*2*np.sin(a_)],color=col,lw=5)
        ax.add_patch(Circle((54,72),r,color=col)); ax.add_patch(Circle((54,72),r*.6,color=FG))
    elif ic=="jar": jar(ax,54,72,15*q)
    elif ic=="pyramid": pyramid(ax,54,52,26*q)
    elif ic=="uni":
        x0=30; w=48
        ax.add_patch(Polygon([[x0-3,92],[x0+w+3,92],[54,106]],color=col,alpha=q))
        for k in range(5): ax.add_patch(Rectangle((x0+3+k*10,58),4,32*q,color=FG))
        ax.add_patch(Rectangle((x0-3,54),w+6,4,color=col,alpha=q))
    elif ic in ("timeline1","timeline2","tl_a","tl_b"):
        if ic.startswith("timeline"): lo,hi=1000,1400; pts=[(1096,"OXFORD",col),(1325,"AZTECS",RED)]
        else: lo,hi=-2700,2100; pts=[(-2560,"PYRAMID","#E3B868"),(-51,"CLEOPATRA",col),(2026,"YOU",FG)]
        X=lambda yr:12+84*(yr-lo)/(hi-lo); ax.plot([10,98],[70,70],color=MUT,lw=4)
        shown=pts if ic in("timeline2","tl_b") else pts[:2] if ic=="tl_a" else pts[:1]
        for yr,lab,c in shown:
            ax.add_patch(Circle((X(yr),70),2.4,color=c)); ax.text(X(yr),76,lab,ha="center",fontsize=24,weight="bold",color=c)
            ax.text(X(yr),59,str(yr) if yr>0 else f"{-yr} BC",ha="center",fontsize=22,color=MUT)
        seg={"timeline2":(1096,1325),"tl_a":(-2560,-51),"tl_b":(-51,2026)}.get(ic)
        if seg: x1,x2=X(seg[0]),X(seg[1]); xe=x1+(x2-x1)*ease(p*1.6); ax.plot([x1,xe],[66,66],color=AMB,lw=9)
    elif ic in ("planet","tub"):
        if ic=="tub":
            ax.add_patch(FancyBboxPatch((18,50),72,22,boxstyle="round,pad=0,rounding_size=8",color=FG))
            ax.add_patch(Rectangle((20,66),68,4,color="#5AA9FF"))
            for xx in (26,82): ax.add_patch(Rectangle((xx-2,42),4,8,color=FG))
            y=74+1.5*np.sin(p*12)
        else: y=76
        r=13*q; ax.add_patch(Ellipse((54,y),r*3.4,r*.9,angle=-12,fill=False,ec="#C9A26B",lw=6))
        ax.add_patch(Circle((54,y),r,color=col))
        ax.add_patch(Rectangle((54-r*.9,y-1),r*1.8,2,color="#C9A26B",alpha=.7))
    elif ic in ("tower","towercircle"):
        h=55*q; b=34; x=54
        if ic=="towercircle":
            ax.add_patch(Circle((x,50+h+6),5,fill=False,ec=AMB,lw=3,ls="--")); a_=p*2*np.pi*1.5; x+=0
            tx,ty=x+5*np.cos(a_),50+h+6+5*np.sin(a_)
        else: tx,ty=x,50+h
        ax.add_patch(Polygon([[x-b/2,50],[x-b/6,50],[tx,ty],[x-b/2+2,50]],color=col))
        ax.add_patch(Polygon([[x+b/2,50],[x+b/6,50],[tx,ty]],color=col))
        ax.add_patch(Polygon([[x-b/2,50],[x+b/2,50],[x+b/3,62],[x-b/3,62]],color=col,alpha=.8))
        ax.add_patch(Rectangle((x-b/4,72),b/2,2.5,color=BG))
    elif ic in ("otter","otters"):
        n=2 if ic=="otter" else 5
        for k in range(n):
            xx=54+(k-(n-1)/2)*(26 if n==2 else 16); yy=72+2*np.sin(p*6+k)
            ax.add_patch(Ellipse((xx,yy),18*q,8*q,color="#8A6A4F")); ax.add_patch(Circle((xx-7*q,yy+3*q),4.5*q,color="#B89A7F"))
            ax.add_patch(Circle((xx-8.5*q,yy+4*q),.8,color=BG)); ax.add_patch(Circle((xx-5.5*q,yy+4*q),.8,color=BG))
        if n==2: ax.add_patch(Circle((54,75),2.5*q,color="#B89A7F"))
        ax.add_patch(Rectangle((8,64),92,3,color="#2E6F9E",alpha=.6))
    elif ic in ("bottle","pills"):
        if ic=="bottle":
            ax.add_patch(FancyBboxPatch((44,50),20,32*q,boxstyle="round,pad=0,rounding_size=5",color=col))
            ax.add_patch(Rectangle((50,50+32*q),8,8*q,color=col)); ax.add_patch(Rectangle((49,58+32*q),10,4*q,color=FG))
            ax.add_patch(Rectangle((44,60),20,10,color=FG,alpha=q)); ax.text(54,65,"KETCHUP",ha="center",va="center",fontsize=18,weight="black",color=col,alpha=q)
        else:
            for k in range(5):
                xx=26+k*14; yy=72+3*np.sin(p*8+k)
                ax.add_patch(FancyBboxPatch((xx-5,yy-2.5),10,5,boxstyle="round,pad=0,rounding_size=2.5",color=col if k%2 else FG,alpha=q))
    elif ic=="mammoth":
        x,y,r=54,70,16*q
        ax.add_patch(Ellipse((x,y),r*2.6,r*1.7,color="#7A4E2D"))
        ax.add_patch(Circle((x-r*1.2,y+r*.5),r*.75,color="#7A4E2D"))
        for dx in (-.8,-.3,.3,.8): ax.add_patch(Rectangle((x+dx*r-2,y-r*1.4),4,r*.7,color="#7A4E2D"))
        t=np.linspace(0,np.pi*.8,20); ax.plot(x-r*1.6-r*.5*np.sin(t),y+r*.2-r*.9*(1-np.cos(t)),color="#7A4E2D",lw=10)
        ax.plot(x-r*1.4+r*.6*np.sin(t),y-r*.9*(1-np.cos(t))*.6,color=FG,lw=5)
    elif ic in ("tl_m1","tl_m2"):
        lo,hi=(-3000,2100) if ic=="tl_m1" else (-2700,-2150); X=lambda yr:12+84*(yr-lo)/(hi-lo); ax.plot([10,98],[70,70],color=MUT,lw=4)
        pts=[(-2560,"PYRAMID","#E3B868",-1),(-2300,"MAMMOTH",col,1),(2026,"YOU",FG,1)]
        for yr,lab,c,s_ in (pts[1:] if ic=="tl_m1" else pts[:2]):
            ax.add_patch(Circle((X(yr),70),2.4,color=c)); ax.text(X(yr),70+7*s_,lab,ha="center",va="center",fontsize=22,weight="bold",color=c)
            ax.text(X(yr),70-7*s_ if s_>0 else 63+14,("~" if yr<0 else "")+(f"{-yr} BC" if yr<0 else str(yr)),ha="center",va="center",fontsize=20,color=MUT)
    elif ic=="butterfly":
        f_=abs(np.sin(p*14))*.6+.4; x,y=54,74
        for s_ in (-1,1):
            ax.add_patch(Ellipse((x+s_*9*f_*q,y+5),17*f_*q,20*q,color=col)); ax.add_patch(Ellipse((x+s_*7*f_*q,y-7),11*f_*q,12*q,color=AMB))
        ax.add_patch(Ellipse((x,y),3,22*q,color=FG))
        for s_ in (-1,1): ax.plot([x+s_*1,x+s_*4],[y-10,y-17],color=FG,lw=3)
    elif ic=="glow":
        g=.5+.5*np.sin(p*6)
        for k in range(6,0,-1): ax.add_patch(Circle((54,74),14+k*3.5,color=col,alpha=.05*g*q))
        ax.add_patch(Circle((54,74),14*q,color="#2A3B55")); ax.add_patch(Circle((49,77),1.6,color=FG)); ax.add_patch(Circle((59,77),1.6,color=FG))
        t=np.linspace(np.pi*1.15,np.pi*1.85,20); ax.plot(54+7*np.cos(t),72+5*np.sin(t),color=FG,lw=4)
    elif ic=="sunset":
        ax.add_patch(Rectangle((0,40),108,30,color="#8A3B22"))
        sy=92-12*ease(p); 
        for k in range(6,0,-1): ax.add_patch(Circle((54,sy),6+k*4,color="#5AA9FF",alpha=.07))
        ax.add_patch(Circle((54,sy),6,color="#DDEEFF")); ax.add_patch(Rectangle((0,40),108,30,color="#8A3B22",zorder=0))
        ax.add_patch(Polygon([[0,70],[20,74],[40,71],[62,75],[84,72],[108,74],[108,40],[0,40]],color="#A4482A"))
    elif ic in ("crow","mask"):
        x,y=54,74
        if ic=="crow":
            hop=2*abs(np.sin(p*8))
            ax.add_patch(Ellipse((x,y+hop),26*q,16*q,color="#5A6488")); ax.add_patch(Circle((x+11*q,y+7*q+hop),6*q,color="#5A6488"))
            ax.add_patch(Polygon([[x+16*q,y+8*q+hop],[x+24*q,y+6*q+hop],[x+16*q,y+5*q+hop]],color="#444B5C"))
            ax.add_patch(Circle((x+12.5*q,y+8.5*q+hop),1.2,color=FG))
            ax.add_patch(Polygon([[x-12*q,y+hop],[x-24*q,y+5*q+hop],[x-22*q,y-3*q+hop]],color="#5A6488"))
        else:
            ax.add_patch(Ellipse((x,y),30*q,38*q,color="#6FBF5B"))
            for dx in (-6,6): ax.add_patch(Ellipse((x+dx*q,y+5*q),7*q,4*q,color=BG))
            ax.add_patch(Polygon([[x-8*q,y-9*q],[x+8*q,y-9*q],[x+6*q,y-12*q],[x-6*q,y-12*q]],color=BG))
            for dx in (-10,10): ax.add_patch(Polygon([[x+dx*q-3,y+16*q],[x+dx*q+3,y+16*q],[x+dx*q*1.4,y+26*q]],color="#EDE6D0"))
    elif ic in ("koala","leaf"):
        x,y=54,72
        if ic=="koala":
            z=.5+.5*np.sin(p*4)
            for dx in (-14,14): ax.add_patch(Circle((x+dx*q,y+10*q),8*q,color="#8C99A6")); ax.add_patch(Circle((x+dx*q,y+10*q),4.5*q,color="#E8D8DE"))
            ax.add_patch(Circle((x,y),15*q,color="#A9B8C6")); ax.add_patch(Ellipse((x,y-2*q),7*q,9*q,color="#2A2E36"))
            for dx in (-6,6): ax.plot([x+dx*q-2.5,x+dx*q+2.5],[y+4*q,y+4*q],color="#2A2E36",lw=4)
            ax.text(x+18,y+20+z*4,"z",fontsize=40,weight="black",color=FG,alpha=z); ax.text(x+25,y+28+z*4,"Z",fontsize=52,weight="black",color=FG,alpha=z*.7)
        else:
            for k in range(3):
                a_=-40+k*40; ax.add_patch(Ellipse((x+(k-1)*14,y+4*np.sin(p*5+k)),9*q,26*q,angle=a_,color="#6FA88A"))
    elif ic=="rope":
        sh=3*np.sin(p*10); ax.plot([8,100],[70,70+0*sh],color="#C9A26B",lw=10)
        ax.plot([54+sh,54+sh],[64,76],color=RED,lw=6)
        for s_ in (-1,1):
            for k in range(2):
                xx=54+s_*(22+k*12)+sh; ax.add_patch(Circle((xx,86),4,color=FG)); ax.plot([xx,xx-s_*4],[82,70],color=FG,lw=7); ax.plot([xx-s_*4,xx-s_*1],[70,58],color=FG,lw=6)
    elif ic=="pineapple":
        x,y=54,66
        ax.add_patch(Ellipse((x,y),24*q,32*q,color="#E3A83A"))
        for k in range(-2,3):
            ax.plot([x-12*q,x+12*q],[y+k*6*q-6*q,y+k*6*q+6*q],color="#B07A20",lw=2); ax.plot([x-12*q,x+12*q],[y+k*6*q+6*q,y+k*6*q-6*q],color="#B07A20",lw=2)
        for a_ in (-30,-12,0,12,30): 
            t=np.deg2rad(90+a_); ax.add_patch(Polygon([[x-2,y+15*q],[x+2,y+15*q],[x+18*q*np.cos(t),y+15*q+18*q*np.sin(t)]],color="#3FB950"))
    elif ic=="bolt":
        fl=1 if (int(p*20)%5)!=0 else .3
        P=np.array([[58,98],[44,72],[54,72],[46,46],[66,78],[56,78],[64,98]])
        P=(P-[54,72])*q+[54,72]; ax.add_patch(Polygon(P,color=col,alpha=fl))
        for k in range(5,0,-1): ax.add_patch(Circle((54,72),10+k*5,color=col,alpha=.04*fl))
    elif ic in ("flamingo","chick"):
        x,y=54,70
        if ic=="chick":
            ax.add_patch(Circle((x,y),13*q,color="#D8D8DC")); ax.add_patch(Circle((x+7*q,y+11*q),7*q,color="#D8D8DC"))
            ax.add_patch(Polygon([[x+13*q,y+11*q],[x+19*q,y+9*q],[x+13*q,y+8*q]],color="#2A2E36")); ax.add_patch(Circle((x+9*q,y+13*q),1,color=BG))
            ax.plot([x-3,x-3],[y-13*q,y-22*q],color="#888",lw=3); ax.plot([x+3,x+3],[y-13*q,y-22*q],color="#888",lw=3)
        else:
            ax.add_patch(Ellipse((x,y+4),22*q,13*q,color=col))
            t=np.linspace(0,1,30); ax.plot(x+8*q+4*q*np.sin(t*np.pi*1.5),y+6+t*26*q,color=col,lw=8)
            ax.add_patch(Circle((x+8*q+4*q*np.sin(np.pi*1.5),y+6+26*q),3.5*q,color=col))
            ax.plot([x,x],[y-2,y-30*q],color=col,lw=4); ax.plot([x,x+7*q],[y-12*q,y-8*q],color=col,lw=4)
    elif ic=="banana":
        t=np.linspace(0.2,2.94,60); R=30; cx,cy=54,98
        outer=np.c_[cx+R*np.cos(t+np.pi),cy+R*np.sin(t+np.pi)*1.0]; inner=np.c_[cx+(R-9*np.sin(t))*np.cos(t+np.pi),cy+(R-9*np.sin(t))*np.sin(t+np.pi)][::-1]
        sc=q; P=np.r_[outer,inner]; P=(P-[54,80])*sc+[54,80]; ax.add_patch(Polygon(P,color="#FFE14D"))
    elif ic=="straw":
        r=16*q*b; t=np.linspace(0,2*np.pi,60); ax.add_patch(Polygon(np.c_[54+r*np.sin(t)*(0.6+0.4*np.cos(t)*-1)**.7*1.1,72+r*1.2*np.cos(t)],color="#E8344E"))
        ax.add_patch(Polygon([[54-r*.6,72+r*1.1],[54+r*.6,72+r*1.1],[54,72+r*.7]],color="#3FB950"))
        rng=np.random.default_rng(3)
        for k in range(14): ax.add_patch(Ellipse((54+rng.uniform(-.5,.5)*r,72+rng.uniform(-.8,.8)*r),1.2,1.8,color="#FFE14D"))
FIG=plt.figure(figsize=(10.8,19.2),dpi=100)
def render(sid):
    s=S[sid]; plan=json.load(open(f"out/{sid}_plan.json")); col=s["color"]
    scen=plan["scenes"]; caps=plan["caps"]; total=plan["total"]
    def draw(k):
        t=k/FPS; FIG.clf(); FIG.patch.set_facecolor(BG); ax=FIG.add_axes([0,0,1,1]); ax.set_xlim(0,108); ax.set_ylim(0,192); ax.axis("off")
        for j in range(3): ax.add_patch(Circle((20+34*j+8*np.sin(t*.5+j),150-40*j+6*np.cos(t*.4+j)),26,color=col,alpha=.07))
        ax.text(54,184,"AXIS EXPLAINED",ha="center",fontsize=26,weight="bold",color=AMB)
        i=max(j for j,(st,d) in enumerate(scen) if st<=t+1e-6); st,d=scen[i]; p=(t-st)/max(d,.01)
        txt,big,ic=s["lines"][i]; last=i==len(scen)-1
        if last:
            sc=pop(p*2.5); ax.text(54,118,"FOLLOW",ha="center",fontsize=120*sc,weight="black",color=AMB)
            ax.text(54,96,"for facts that sound fake\n(but aren't)",ha="center",va="center",fontsize=46,color=FG)
            ax.text(54,66,"Source: "+s["source"],ha="center",va="center",fontsize=24,color=MUT,wrap=True)
        else:
            sz=(110 if i==0 else 92); L=len(big); sz=min(sz,int(1000/max(L,6)))
            ax.text(54,132,big,ha="center",va="center",fontsize=sz*pop(p*4),weight="black",color=col if i%2==0 else FG,rotation=-4 if i==0 else 0)
            icon(ax,ic,p,col,i,s)
        for a,b,c in caps:
            if a<=t<b+0.08:
                ax.text(54,26,c,ha="center",va="center",fontsize=min(54,int(1150/max(len(c),1))),weight="black",color=FG,bbox=dict(boxstyle="round,pad=0.45",fc="#000000",ec="none",alpha=.6)); break
    if len(sys.argv)>2 and sys.argv[2]=="stills":
        for i,(st,d) in enumerate(scen):
            draw(int((st+d*0.6)*FPS)); FIG.savefig(f"out/{sid}_still{i}.png",dpi=40,facecolor=BG)
        return
    FuncAnimation(FIG,draw,frames=int(total*FPS)).save(f"out/{sid}_video.mp4",writer=FFMpegWriter(fps=FPS,bitrate=6000,codec="libx264",extra_args=["-pix_fmt","yuv420p","-preset","veryfast"]),savefig_kwargs={"facecolor":BG})
    subprocess.run(["ffmpeg","-y","-loglevel","error","-i",f"out/{sid}_video.mp4","-i",f"out/{sid}_voice.wav","-i",f"out/{sid}_music.wav","-filter_complex",
      "[1:a]aresample=48000,apad,loudnorm=I=-14:TP=-1.5[v];[2:a]volume=0.12[m];[v][m]amix=inputs=2:duration=longest:normalize=0[a]",
      "-map","0:v","-map","[a]","-c:v","copy","-c:a","aac","-b:a","192k","-t",f"{total:.3f}",f"out/axis_short_{sid}.mp4"],check=True)
if __name__=="__main__":
    mode=sys.argv[1]
    if mode=="audio":
        for sid in S: build_audio(S[sid]); print(sid,json.load(open(f"out/{sid}_plan.json"))["total"],flush=True)
    else: render(mode)
