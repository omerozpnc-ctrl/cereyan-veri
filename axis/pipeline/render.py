import sys, json, numpy as np, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
from matplotlib.animation import FuncAnimation, FFMpegWriter
plt.rcParams.update({"font.family":"Inter","text.color":"#F4F1EA","axes.labelcolor":"#B9C4D3","xtick.color":"#B9C4D3","ytick.color":"#B9C4D3"})
BG="#0E1A2B"; FG="#F4F1EA"; AMB="#FFB020"; BLU="#3A5577"; MUT="#B9C4D3"; RED="#FF6B5A"
FPS=30
def ease(p): p=min(max(p,0),1); return 1-(1-p)**3
def fig():
    f=plt.figure(figsize=(19.2,10.8),dpi=100); f.patch.set_facecolor(BG); return f
def src(f,t): f.text(0.04,0.04,"Source: "+t,fontsize=15,color=MUT)
def brand(f): f.text(0.96,0.04,"Axis Explained",fontsize=15,color=AMB,ha="right",weight="bold")
def style(ax):
    ax.set_facecolor(BG)
    for s in ["top","right"]: ax.spines[s].set_visible(False)
    for s in ["left","bottom"]: ax.spines[s].set_color(MUT)
    ax.tick_params(labelsize=18)

def title_card(f,lines,sub=None):
    def draw(p):
        f.clf(); f.patch.set_facecolor(BG); a=ease(p*2)
        y=0.58
        for i,(t,c,s) in enumerate(lines):
            f.text(0.5,y-i*0.12,t,fontsize=s,color=c,ha="center",va="center",weight="bold",alpha=a)
        if sub: f.text(0.5,0.25,sub,fontsize=26,color=MUT,ha="center",alpha=a)
        brand(f)
    return draw

YEARS=[2010,2019,2020,2021,2022,2023,2024,2025]; PRICE=[1100,156,137,132,151,139,115,108]
def curve(f,upto,hl2022=False):
    def draw(p):
        f.clf(); f.patch.set_facecolor(BG); ax=f.add_axes([0.08,0.15,0.86,0.68]); style(ax)
        n=len(upto); k=ease(p/0.7)*(n-1)
        xs=[YEARS[i] for i in range(n)]; ys=[PRICE[i] for i in range(n)]
        i=int(k); fr=k-i
        px=xs[:i+1]; py=ys[:i+1]
        if i<n-1: px=px+[xs[i]+(xs[i+1]-xs[i])*fr]; py=py+[ys[i]+(ys[i+1]-ys[i])*fr]
        ax.plot(px[:2],py[:2],color=AMB,lw=4,ls=(0,(3,3)))
        if len(px)>2: ax.plot(px[1:],py[1:],color=AMB,lw=6,solid_capstyle="round")
        for j in range(min(i+1,n)):
            c=RED if (hl2022 and YEARS[j]==2022) else AMB
            ax.scatter([xs[j]],[ys[j]],s=180,color=c,zorder=3)
            lab=(">$1,100" if YEARS[j]==2010 else f"${ys[j]}")
            ax.annotate(lab,(xs[j],ys[j]),textcoords="offset points",xytext=(0,22),ha="center",fontsize=22,color=c if c==RED else FG,weight="bold")
        ax.set_xlim(2009.3,2025.8); ax.set_ylim(0,1250); ax.set_xticks(YEARS); ax.set_ylabel("US$ per kWh (battery pack)",fontsize=20)
        ax.text(2015.5,950,"dashed: years 2011–2018\nnot shown",fontsize=16,color=MUT,ha="center",alpha=.8)
        f.text(0.08,0.9,"Average lithium-ion battery pack price",fontsize=38,weight="bold",color=FG)
        src(f,"BloombergNEF battery price surveys (each year's reported figure)"); brand(f)
    return draw

def bars(f,title,labels,vals,fmt,colors,note,source,ymax=None,horiz=False):
    def draw(p):
        f.clf(); f.patch.set_facecolor(BG); ax=f.add_axes([0.1,0.16,0.82,0.62]); style(ax); a=ease(p/0.6)
        v=[x*a for x in vals]
        b=ax.bar(labels,v,color=colors,width=0.55)
        for r,x in zip(b,vals):
            ax.text(r.get_x()+r.get_width()/2,r.get_height()+(ymax or max(vals))*0.02,fmt(x*a),ha="center",fontsize=30,weight="bold",color=FG)
        ax.set_ylim(0,ymax or max(vals)*1.2); ax.set_yticks([]); ax.spines["left"].set_visible(False); ax.tick_params(axis="x",labelsize=24)
        f.text(0.08,0.88,title,fontsize=38,weight="bold",color=FG)
        if note: f.text(0.08,0.82,note,fontsize=22,color=MUT)
        src(f,source); brand(f)
    return draw

def cards(f,title,items,source):
    def draw(p):
        f.clf(); f.patch.set_facecolor(BG); f.text(0.08,0.86,title,fontsize=40,weight="bold",color=FG)
        n=len(items)
        for i,(big,small,c) in enumerate(items):
            a=ease((p*n*1.3)-i); 
            if a<=0: continue
            x=0.08+i*(0.88/n)
            f.patches.append(plt.Rectangle((x,0.3),0.88/n-0.03,0.42,transform=f.transFigure,color="#16263D",alpha=a))
            f.text(x+0.02,0.6,big,fontsize=44 if len(big)<9 else 34,weight="bold",color=c,alpha=a)
            f.text(x+0.02,0.52,small,fontsize=23,color=FG,alpha=a,va="top",wrap=True)
        src(f,source); brand(f)
    return draw

def scenes():
    f=fig()
    S=[title_card(f,[("Why EV prices are",FG,72),("finally falling",AMB,72)],"Following the battery price, 2010 to 2025"),
       curve(f,YEARS[:4]),
       curve(f,YEARS,hl2022=True),
       bars(f,"Cheaper chemistry: pack prices in 2025",["LFP","NMC"],[81,128],lambda x:f"${x:.0f}/kWh",[AMB,BLU],"LFP = lithium iron phosphate. NMC = nickel manganese cobalt.","BloombergNEF, Dec 2025"),
       bars(f,"A 60 kWh battery: then and now",["2010\n(>$1,100/kWh)","2025\n(EV avg $99/kWh)"],[66000,5940],lambda x:(">" if x>60000 else "")+f"${x:,.0f}",[RED,AMB],"Our own simple calculation: 60 kWh × average pack price","BloombergNEF surveys; calculation by Axis Explained"),
       cards(f,"Are electric cars cheaper yet?",[("70%","of battery EVs sold in China\n(2025) cost less than the\naverage conventional car",AMB),("≈ 0%","EV vs petrol price gap\nin Thailand\n(past 2 years)",AMB),("+40%","average EV premium\nin Indonesia (2025)",RED),("+45%","small EV vs small petrol\ncar in Germany (2024)",RED)],"IEA Global EV Outlook 2026 and 2025"),
       bars(f,"Battery pack prices by region, 2025",["China","North America","Europe"],[84,84*1.44,84*1.56],lambda x:f"${x:.0f}/kWh",[AMB,BLU,BLU],"North America +44%, Europe +56% vs China (US$ figures derived from those percentages)","BloombergNEF, Dec 2025"),
       title_card(f,[("The battery is no longer",FG,60),("the main reason",AMB,60)],"BloombergNEF expects pack prices to fall again in 2026"),
       title_card(f,[("Sources in the description",FG,56),("Subscribe for more data",AMB,56)],"New videos every Tuesday and Friday")]
    return f,S

if __name__=="__main__":
    durs=json.loads(sys.argv[1]); f,S=scenes()
    for i,(draw,d) in enumerate(zip(S,durs)):
        nfr=int(d*FPS)
        an=FuncAnimation(f,lambda k:draw(k/max(nfr-1,1)),frames=nfr)
        an.save(f"scene{i:02d}.mp4",writer=FFMpegWriter(fps=FPS,bitrate=6000,codec="libx264",extra_args=["-pix_fmt","yuv420p"]),savefig_kwargs={"facecolor":BG})
        print("scene",i,d,flush=True)
