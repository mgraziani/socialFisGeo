import sys
from PIL import Image, ImageDraw, ImageFont
F="/System/Library/Fonts/Supplemental/"
f=lambda n,s: ImageFont.truetype(F+n,s)
NAVY=(22,20,92); TEAL=(48,152,186); ORA=(210,85,40); GR=(90,90,110)
src,out=sys.argv[1],sys.argv[2]
W,H=1080,1350
im=Image.new("RGB",(W,H),"white"); d=ImageDraw.Draw(im)
b=Image.open(src).convert("RGBA")
bw=W-40; bh=round(b.height*bw/b.width)
b=b.resize((bw,bh),Image.LANCZOS)
im.paste(b,(20,70),b)
y=70+bh+50; m=80
d.line((m,y,m+140,y),fill=ORA,width=8); y+=45
rows=[("QUANDO","17–19 febbraio 2027"),
      ("DOVE","DAMA – Tecnopolo Data Manifattura Emilia-Romagna, Bologna"),
      ("INVIO ABSTRACT","Dal 16 novembre al 20 dicembre 2026"),
      ("ISCRIZIONI","Obbligatoria – partecipazione in presenza")]
fk,fv=f("Arial Bold.ttf",32),f("Arial Bold.ttf",42)
def wrap(t,font,w):
    r,l=[], ""
    for p in t.split():
        q=(l+" "+p).strip()
        if d.textlength(q,font=font)<=w: l=q
        else: r.append(l); l=p
    return r+[l]
for k,v in rows:
    d.text((m,y),k,font=fk,fill=TEAL); y+=42
    for l in wrap(v,fv,W-2*m):
        d.text((m,y),l,font=fv,fill=NAVY); y+=54
    y+=26
d.text((m,H-130),"agenda.infn.it/event/53380",font=f("Arial Bold.ttf",36),fill=ORA)
d.text((m,H-80),"Immagine: pagina Indico del workshop (INFN)",font=f("Arial.ttf",24),fill=GR)
im.save(out,quality=95); print(y)
