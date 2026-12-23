"""Create synthetic offline rehearsal images and example job files, never overwrite."""
from pathlib import Path
from PIL import Image, ImageDraw
import json, hashlib
base=Path(__file__).resolve().parent
folder=base/'inputs'
folder.mkdir(exist_ok=True)
for name,x in [('start.png',420),('end.png',720)]:
    p=folder/name
    if not p.exists():
        im=Image.new('RGB',(1920,1080),(242,238,222))
        d=ImageDraw.Draw(im)
        d.ellipse((x,360,x+360,720),fill=(42,87,93))
        with p.open('xb') as f:im.save(f,format='PNG')
cfg={'project':'','start':'start.png','end':'end.png','prompt':'A circle moves gently to the right. Locked camera.'}
jobs={'name':'offline_demo','model':'Veo 3.1 - Lite','cap':10,'jobs':[{'id':'DEMO_01','duration':4,'price':10,'upscale_price':0,'frames':[{'path':'inputs/'+n,'md5':hashlib.md5((folder/n).read_bytes()).hexdigest()} for n in ('start.png','end.png')],'prompt':cfg['prompt'],'out':'outputs/demo_01.mp4'}]}
for name,obj in [('job.json',cfg),('jobs.json',jobs)]:
    p=base/name
    if not p.exists():
        with p.open('x',encoding='utf8') as f:json.dump(obj,f,indent=2)
print('Synthetic demo created. The example prices are placeholders, NOT actual UI quotes. Do not run live using this demo.')
