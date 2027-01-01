"""Original 12-second animated study for the in-app player."""
from pathlib import Path
import math
import random
import subprocess
from PIL import Image, ImageDraw
import numpy as np

out = Path(__file__).resolve().parents[1] / 'assets' / '帆船摄影 · 运动构图.mp4'
out.parent.mkdir(exist_ok=True)
random.seed(31)
y,x = np.mgrid[:720,:1280]
colors = [[48,68,155],[146,135,205],[255,166,135],[255,216,151],
          [242,155,130],[110,105,173],[26,47,105]]
glow = np.exp(-((x-861)**2+(y-275)**2)/48000)
pixels = [np.interp(y,[0,185,305,400,401,497,720],col)+glow*k for col,k in zip(zip(*colors),[61,50,12])]
im = Image.fromarray(np.stack(pixels,axis=-1).clip(0,255).astype('uint8'))
d = ImageDraw.Draw(im,'RGBA')
d.ellipse((786,193,936,343),'#fff4c4')
for level,color in enumerate(['#c88299','#876da0','#504e8b','#292f60']):
    profile = []
    for i in range(-5,1290,5):
        h = (1-0.18*level)*(0.35+0.65*abs(i-820)/800)*(190+88*math.sin(i/76+level*3)+23*math.sin(i/24+level))
        profile.append((i,378+level*35-h+random.uniform(-5,5)))
    d.polygon([(0,401)]+[(i,min(h,401)) for i,h in profile]+[(1280,401)],color)
for i in range(650):
    u,v=random.randrange(1280),random.randrange(403,720)
    d.line((u,v,u+random.uniform(3,63),v),(227,208,238,random.randrange(16,87)),random.randrange(1,4))
for u,v,s in [(584,142,18),(621,119,10),(657,142,7),(1034,216,12)]:
    d.line([(u-s,v),(u-5,v+2),(u,v+7),(u+6,v+1),(u+s,v-3)],'#36365a',3)
shimmer=[(random.gauss(866,55),random.randint(405,696),random.uniform(4,82)) for _ in range(154)]
proc = subprocess.Popen(['ffmpeg','-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s','1280x720','-r','30','-i','-','-c:v','libx264','-preset','veryfast','-crf','15','-pix_fmt','yuv420p',str(out)],stdin=subprocess.PIPE)
for frame in range(360):
    f = im.copy()
    d = ImageDraw.Draw(f,'RGBA')
    t = frame/30
    for a,b,w in shimmer:
        l=w*(0.6+0.4*math.sin(b+t*3))
        d.line((a-l,b,a+l,b),(255,237,182,int(200-(b-402)*0.45)),3)
    u,v=round(184+t*34),round(533+3*math.sin(t*2.7))
    def shape(points,color):
        d.polygon([(u+i,v+j) for i,j in points],color)
    for i in range(1,115,3):
        a=u+11*math.sin(i+t*2)
        d.line((a-76+i*.5,v+i,a+89-i*.6,v+i),(22,26,60,130-i),2)
    shape([(-84,-27),(-69,-3),(73,0),(105,-33),(45,-26)],'#161d40')
    shape([(-88,-31),(104,-36),(94,-29),(-87,-25)],'#f58e62')
    shape([(-13,-49),(35,-49),(48,-30),(-36,-30)],'#2b2c52')
    d.line((u,v-30,u,v-286),'#292440',5)
    shape([(-6,-277),(-6,-68),(-106,-55),(-96,-126),(-69,-191)],'#ffedce')
    shape([(6,-242),(9,-65),(99,-50)],'#ffbb89')
    shape([(-8,-272),(-55,-185),(-89,-64),(-106,-55),(-96,-126),(-69,-191)],'#ffc096')
    shape([(0,-283),(-47,-275),(0,-265)],'#ec5a42')
    d.line((u-180,v,u+92,v),'#f8cbca',3)
    if 3.5<=t<8.5:
        for i in (1,2):
            d.line((426*i,0,426*i,720),(255,254,231,124),2)
            d.line((0,240*i,1280,240*i),(255,254,231,124),2)
    proc.stdin.write(f.tobytes())
proc.stdin.close()
if proc.wait():
    raise RuntimeError('Course encode failed')
