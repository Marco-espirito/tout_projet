"""Render a self-contained motion-design retrospective with original audio."""
from pathlib import Path
import sys, math, subprocess, wave, json, time
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent/'.video-runtime'))
import imageio_ffmpeg
FFMPEG=imageio_ffmpeg.get_ffmpeg_exe()
OUT=ROOT/'exports'; OUT.mkdir(exist_ok=True)
W,H=1920,1080; S=1.5; FPS=30
CREAM='#efece2'; INK='#20271f'; ORANGE='#ec8053'; SAGE='#bccda6'; MUTED='#9ba48f'
def font(n,serif=False): return ImageFont.truetype('C:/Windows/Fonts/'+('georgiai.ttf' if serif else 'bahnschrift.ttf'),round(n*S))
FONTS={}
def ft(n,serif=False):
    k=(n,serif)
    if k not in FONTS:FONTS[k]=font(n,serif)
    return FONTS[k]
def xy(p):return tuple(round(v*S) for v in p)
def text(d,p,s,size=14,fill=CREAM,serif=False,anchor=None):d.text(xy(p),s,font=ft(size,serif),fill=fill,anchor=anchor)
def line(d,points,fill=MUTED,width=1):d.line([xy(p) for p in points],fill=fill,width=max(1,round(width*S)))
def rect(d,b,fill=None,outline=None,r=0,width=1):
    b=xy(b)
    if r:d.rounded_rectangle(b,radius=round(r*S),fill=fill,outline=outline,width=round(width*S))
    else:d.rectangle(b,fill=fill,outline=outline,width=round(width*S))
def circle(d,x,y,r,outline=ORANGE,width=1,fill=None):d.ellipse(xy((x-r,y-r,x+r,y+r)),outline=outline,width=round(width*S),fill=fill)
def ease(t):t=max(0,min(1,t));return 1-(1-t)**3
def label(d,x,y,s,fill=ORANGE):text(d,(x,y),s,10,fill)
def star(d,x,y,r,a=0,color=ORANGE):
    for k in range(8):
        z=a+k*math.pi/4
        line(d,[(x+math.cos(z)*r*.22,y+math.sin(z)*r*.22),(x+math.cos(z)*r,y+math.sin(z)*r)],color,2)

scenes=[
 dict(dur=8,theme='light',label='01 / LE PREMIER DÉCLIC',title=['On a fait','du chemin.'],italic=1,sub=['Des idées. Des essais. Du code.','Une rétrospective de notre collaboration.'],kind='intro'),
 dict(dur=10,theme='dark',label='02 / DONNER FORME AUX AMBITIONS',title=['Relier talents','et opportunités.'],italic=1,sub=['Du premier parcours candidat','aux espaces de recrutement.'],kind='jobs'),
 dict(dur=10,theme='dark',label='03 / L’INTELLIGENCE ARTIFICIELLE',title=['Des idées,','augmentées.'],italic=1,sub=['Dialoguer, analyser, retrouver.','L’IA au service d’usages concrets.'],kind='ai'),
 dict(dur=10,theme='dark',label='04 / LA DONNÉE DEVIENT LISIBLE',title=['Observer.','Comprendre.'],italic=1,sub=['Explorer la finance, les ventes','et le risque de transaction.'],kind='data'),
 dict(dur=9,theme='dark',label='05 / CONNECTER LES ÉTAPES',title=['Du signal','à l’histoire.'],italic=1,sub=['GeoFlash AI : une chaîne éditoriale,','de la veille au format vertical.'],kind='flow'),
 dict(dur=8,theme='light',label='06 / CONSTRUIRE L’EXPÉRIENCE',title=['Le produit,','de bout en bout.'],italic=1,sub=['Relier boutique et administration.','Donner une place aux réalisations.'],kind='web'),
 dict(dur=9,theme='dark',label='07 / LES PIÈCES DU PUZZLE',title=['11 projets.','Un même élan.'],italic=1,sub=['Apprendre en construisant.','Améliorer en recommençant.'],kind='wall'),
 dict(dur=8,theme='light',label='08 / LE PROCHAIN CHAPITRE',title=['La suite reste','à construire.'],italic=1,sub=['Une idée. Un essai. Un pas de plus.'],kind='end'),
]
TOTAL=sum(s['dur'] for s in scenes)
rng=np.random.default_rng(12)
def background(light):
    yy,xx=np.mgrid[0:H,0:W];cx=W*.8;cy=H*.38
    glow=np.exp(-((xx-cx)**2/(W*.5)**2+(yy-cy)**2/(H*.6)**2))
    base=np.array([239,236,226] if light else [29,36,28])
    tint=np.array([-8,-8,-12] if light else [15,20,10])
    noise=rng.normal(0,.65,(H,W,1))
    arr=np.clip(base+glow[:,:,None]*tint+noise,0,255).astype(np.uint8)
    return Image.fromarray(arr,'RGB')
BGS={True:background(True),False:background(False)}

def base_layer(s,index):
    im=Image.new('RGBA',(W,H));d=ImageDraw.Draw(im);light=s['theme']=='light';fg=INK if light else CREAM;mute='#78806f' if light else MUTED
    text(d,(62,37),'slow motion',19,fg);text(d,(194,33),'®',8,fg)
    text(d,(1217,44),'NOTRE PARCOURS / 2026',9,mute,anchor='ra')
    line(d,[(62,77),(1218,77)],'#d3d3c5' if light else '#44503c')
    label(d,65,147,s['label'], '#b65d36' if light else ORANGE)
    title_size=76 if index in [0,7] else 60
    for j,t in enumerate(s['title']):text(d,(60,203+j*(title_size+7)),t,title_size,fg if j!=s['italic'] else ('#b45e3b' if light else '#edb28f'),j==s['italic'])
    sy=203+len(s['title'])*(title_size+7)+22
    for j,t in enumerate(s['sub']):text(d,(65,sy+j*25),t,16,mute)
    line(d,[(62,645),(1218,645)],'#cecfbf' if light else '#44503c')
    text(d,(65,670),'TOI  ×  L’IA  ×  BEAUCOUP D’IDÉES',9,mute)
    text(d,(1218,670),f'{index+1:02d} / 08',10,mute,anchor='ra')
    if index not in [0,7]:text(d,(1218,615),'VISUELS ILLUSTRATIFS / SYNTHÈSE DES README',7,mute,anchor='ra')
    return im
BASE=[base_layer(s,i) for i,s in enumerate(scenes)]

def project_card(d,x,y,w,title,sub,color=SAGE):
    rect(d,(x,y,x+w,y+115),'#303b2d','#56644b',r=9)
    circle(d,x+21,y+23,3,color,fill=color)
    text(d,(x+18,y+43),title,19,CREAM)
    text(d,(x+18,y+80),sub,10,MUTED)

def art(s,t,p):
    im=Image.new('RGBA',(W,H));d=ImageDraw.Draw(im);kind=s['kind'];light=s['theme']=='light';fg=INK if light else CREAM
    bob=math.sin(t*.4)*6;cx=936;cy=350+bob
    if kind in ['intro','end']:
        for k in range(6):
            r=103+k*13
            points=[]
            for a in np.linspace(0,math.tau,145):
                phase=a+t*.045+k*.08
                points.append((cx+math.cos(phase)*r,cy+math.sin(phase)*r*.55+math.cos(phase)*k*7))
            line(d,points,'#a6ae98' if k%2 else '#c9b5a1',.8)
        star(d,cx,cy,55,t*.11)
        for a,name in [(0,'IMAGINER'),(2.1,'CONSTRUIRE'),(4.2,'ÉVOLUER')]:
            x=cx+math.cos(a+t*.04)*206;y=cy+math.sin(a+t*.04)*150
            circle(d,x,y,4,ORANGE,fill=ORANGE);text(d,(x,y+18),name,9,fg,anchor='ma')
        if kind=='end':text(d,(936,555),'À NOUS D’ÉCRIRE LA SUITE.',10,fg,anchor='ma')
    elif kind=='jobs':
        project_card(d,726,198+bob,435,'Nexora','CRM · ÉQUIPE · AUTOMATISATIONS')
        project_card(d,749,331+bob,435,'JobPilot','INTERFACE DE DÉMONSTRATION',ORANGE)
        project_card(d,726,464+bob,435,'JobApply','COLLECTE · CLASSEMENT · SUIVI')
        for k in range(3):
            x=1130+math.sin(t*.6+k)*9;y=230+k*133+bob
            circle(d,x,y,13,'#9aab85')
            line(d,[(x-4,y+4),(x+4,y-4)],SAGE,1)
            line(d,[(x-3,y-4),(x+4,y-4),(x+4,y+3)],SAGE,1)
    elif kind=='ai':
        for r in [100,143,187]:circle(d,cx,cy,r,'#516143',1)
        rect(d,(cx-70,cy-48,cx+70,cy+48),'#becda8',r=16)
        text(d,(cx,cy-23),'IA',36,INK,anchor='ma')
        for k,(name,sub) in enumerate([('SuperBot','ASSISTANT MULTI-SPÉCIALITÉS'),('Ensemble','RECHERCHE VISUELLE LOCALE')]):
            a=t*.08+k*math.pi+.35;x=cx+math.cos(a)*180;y=cy+math.sin(a)*180
            circle(d,x,y,9,ORANGE,fill=ORANGE)
            rect(d,(x-92,y+21,x+112,y+88),'#34402f','#5d6b51',r=7)
            text(d,(x-79,y+31),name,18);text(d,(x-79,y+60),sub,7,MUTED)
    elif kind=='data':
        rect(d,(700,205,1200,514),'#2c3629','#526047',r=10)
        label(d,722,228,'BRVM EXPLORER / SALESBOARD')
        for k in range(4):line(d,[(725,296+k*48),(1173,296+k*48)],'#47543c',.7)
        points=[]
        for k in range(70):
            q=k/69;v=.18+q*.58+.1*math.sin(q*17)+.035*math.sin(q*43)
            if q<=min(1,ease(p/2)):
                points.append((725+q*445,470-v*170+math.sin(t*.4+q*5)*4))
        if len(points)>1:line(d,points,SAGE,3);circle(d,*points[-1],5,ORANGE,fill=ORANGE)
        text(d,(723,483),'TRAJECTOIRE GRAPHIQUE FICTIVE',7,MUTED)
        rect(d,(845,535,1198,594),'#384331','#5d6b51',r=7)
        text(d,(862,548),'Sentinel',17);text(d,(862,573),'RISQUE EXPLICABLE · ANALYSE',8,MUTED)
        for k in range(9):rect(d,(1100+k*8,553,1104+k*8,577),ORANGE if k<5 else '#59634e',r=1)
    elif kind=='flow':
        nodes=[(760,265,'01','COLLECTER'),(1025,265,'02','ANALYSER'),(1025,450,'03','PRÉPARER'),(760,450,'04','VALIDER')]
        path=[(760,265),(1025,265),(1025,450),(760,450)]
        line(d,path,'#71805c',2)
        for k,(x,y,n,l) in enumerate(nodes):
            circle(d,x,y,39,'#95a77c',1,'#303c2b');text(d,(x,y-17),n,28,ORANGE,anchor='ma');text(d,(x,y+56),l,10,CREAM,anchor='ma')
        q=(t*.12)%3;seg=int(q);a=path[seg];b=path[seg+1];f=q-seg
        circle(d,a[0]+(b[0]-a[0])*f,a[1]+(b[1]-a[1])*f,6,ORANGE,fill=ORANGE)
        text(d,(900,577),'VALIDATION HUMAINE AVANT PUBLICATION',8,MUTED,anchor='ma')
    elif kind=='web':
        rect(d,(704,218+bob,1190,467+bob),'#dbddd0','#b8bfaa',r=9)
        text(d,(726,239+bob),'E-commerce Admin',21,INK)
        for k in range(3):
            x=728+k*148
            rect(d,(x,290+bob,x+126,425+bob),'#efeee5',r=6)
            for j in range(4):rect(d,(x+16,324+j*17+bob,x+110-(j%2)*25,329+j*17+bob),'#c2cbb2',r=2)
            text(d,(x+16,303+bob),['PRODUITS','COMMANDES','STOCKS'][k],9,INK)
        rect(d,(825,493-bob,1190,576-bob),INK,r=8)
        text(d,(848,509-bob),'Portfolio 2.0',22,CREAM);text(d,(848,547-bob),'UN ESPACE POUR SES RÉALISATIONS',8,SAGE)
    elif kind=='wall':
        names=['Nexora','Ensemble','SuperBot','GeoFlash AI','BRVM Explorer','Sentinel','SalesBoard','JobApply','JobPilot','E-commerce Admin','Portfolio 2.0']
        for k,n in enumerate(names):
            x=692+(k%2)*256;y=181+(k//2)*68+bob
            rect(d,(x,y,x+242,y+54),'#34402f','#526047',r=4)
            text(d,(x+13,y+17),f'{k+1:02d}',10,ORANGE);text(d,(x+43,y+14),n,16)
    return im

def frame(i,t):
    s=scenes[i];light=s['theme']=='light';base=BGS[light].copy().convert('RGBA')
    # Slow independent art movement and staggered entrance, rather than static slides.
    a=art(s,t,t)
    fade=ease(t/1.35)
    if fade<1:a.putalpha(a.getchannel('A').point(lambda v:round(v*fade)))
    base.alpha_composite(a,(0,round((1-fade)*38*S)))
    layer=BASE[i]
    f=ease(t/1.05)
    if f<1:layer=layer.copy();layer.putalpha(layer.getchannel('A').point(lambda v:round(v*f)))
    base.alpha_composite(layer,(0,round((1-f)*20*S)))
    return base.convert('RGB')

def audio():
    rate=44100;n=int(TOTAL*rate);mix=np.zeros((n,2),dtype=np.float32)
    # Original ambient score: soft minor-9 pads, low pulses, airy panned notes.
    chords=[[146.832,174.614,220,261.626,329.628],[130.813,164.814,195.998,246.942,293.665],[110,130.813,164.814,195.998,246.942],[98,123.471,146.832,174.614,220]]
    for start in np.arange(0,TOTAL,8):
        dur=min(10,TOTAL-start);tt=np.arange(int(dur*rate))/rate;env=np.minimum(tt/2,1)*np.minimum((dur-tt)/3,1)
        chord=chords[int(start/8)%4]
        for k,f in enumerate(chord):
            v=(np.sin(2*np.pi*f*tt)+.18*np.sin(2*np.pi*f*2.002*tt))*.022*env
            off=int(start*rate);end=off+len(v);mix[off:end,0]+=v*(.8+.2*math.sin(k));mix[off:end,1]+=v*(.8+.2*math.cos(k))
    for beat in np.arange(1,TOTAL-2,1):
        dur=.5;tt=np.arange(int(dur*rate))/rate;v=np.sin(2*np.pi*(58*tt+4*(1-np.exp(-tt*12))))*np.exp(-tt*12)*.065
        off=int(beat*rate);mix[off:off+len(v),:]+=v[:,None]
    for k,start in enumerate(np.arange(2,TOTAL-2,.75)):
        tt=np.arange(int(1.8*rate))/rate;f=[440,523.251,659.255,783.991,659.255,523.251][k%6]
        v=np.sin(2*np.pi*f*tt)*np.exp(-tt*3)*(1-np.exp(-tt*50))*.019
        off=int(start*rate);pan=(math.sin(k*.7)+1)/2;mix[off:off+len(v),0]+=v*(1-pan);mix[off:off+len(v),1]+=v*pan
    fade=np.minimum(np.arange(n)/rate/3,1)*np.minimum((n-np.arange(n))/rate/4,1);mix*=fade[:,None]
    pcm=(np.clip(mix,-.95,.95)*32767).astype('<i2')
    p=OUT/'musique-originale.wav'
    with wave.open(str(p),'wb') as f:f.setnchannels(2);f.setsampwidth(2);f.setframerate(rate);f.writeframes(pcm.tobytes())
    return p

def main():
    print(f'Rendering {TOTAL}s · {W}x{H} · {FPS}fps',flush=True)
    music=audio();movie=OUT/'Slow-Motion-nos-projets.mp4'
    cmd=[FFMPEG,'-y','-hide_banner','-loglevel','error','-f','rawvideo','-vcodec','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(FPS),'-i','pipe:0','-i',str(music),'-c:v','libx264','-preset','fast','-crf','19','-pix_fmt','yuv420p','-c:a','aac','-b:a','192k','-movflags','+faststart','-shortest',str(movie)]
    enc=subprocess.Popen(cmd,stdin=subprocess.PIPE)
    starts=np.cumsum([0]+[s['dur'] for s in scenes]);fade=.85
    for k in range(TOTAL*FPS):
        at=k/FPS;i=min(len(scenes)-1,int(np.searchsorted(starts,at,side='right')-1));local=at-starts[i]
        im=frame(i,local)
        if i>0 and local<fade:
            prev=frame(i-1,scenes[i-1]['dur']+local)
            im=Image.blend(prev,im,ease(local/fade))
        # Global progress mark doubles as a quiet visual rhythm.
        dd=ImageDraw.Draw(im);dd.rectangle((0,H-4,round(W*at/TOTAL),H),fill=ORANGE)
        enc.stdin.write(im.tobytes())
        if k%(FPS*4)==0:print(f'{at:05.1f}s / {TOTAL}s',flush=True)
    enc.stdin.close();code=enc.wait()
    if code:raise RuntimeError(f'FFmpeg returned {code}')
    # Contact sheet for visual QA, sampled from actual encoded output.
    shots=[]
    for i,at in enumerate(starts[:-1]+3):
        shot=OUT/f'frame-{i+1:02d}.jpg'
        subprocess.run([FFMPEG,'-y','-hide_banner','-loglevel','error','-ss',str(at),'-i',str(movie),'-frames:v','1','-q:v','2',str(shot)],check=True)
        thumb=Image.open(shot).convert('RGB');thumb.thumbnail((640,360));shots.append(thumb)
    sheet=Image.new('RGB',(1280,1440),'#1d241c')
    for i,im in enumerate(shots):sheet.paste(im,((i%2)*640,(i//2)*360))
    sheet.save(OUT/'contact-sheet.jpg',quality=93)
    Image.open(OUT/'frame-01.jpg').save(OUT/'affiche.jpg',quality=95)
    meta={'duration_seconds':TOTAL,'width':W,'height':H,'fps':FPS,'frames':TOTAL*FPS,'projects':11,'original_music':True,'narration':False,'file':str(movie),'bytes':movie.stat().st_size}
    (OUT/'verification.json').write_text(json.dumps(meta,indent=2),encoding='utf-8');print(json.dumps(meta),flush=True)
if __name__=='__main__':main()
