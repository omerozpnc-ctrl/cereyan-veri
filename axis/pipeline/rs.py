import sys,json,render
from matplotlib.animation import FuncAnimation, FFMpegWriter
durs=json.load(open('durs.json')); f,S=render.scenes()
for i in map(int,sys.argv[1:]):
    d=durs[i]; nfr=int(d*render.FPS); draw=S[i]
    an=FuncAnimation(f,lambda k:draw(k/max(nfr-1,1)),frames=nfr)
    an.save(f"scene{i:02d}.mp4",writer=FFMpegWriter(fps=render.FPS,bitrate=5000,codec="libx264",extra_args=["-pix_fmt","yuv420p","-preset","veryfast"]),savefig_kwargs={"facecolor":render.BG})
    print("done",i,flush=True)
