"""Verify visible frame bindings and slot order."""
import time
from i2v import require, Asset

def chips(s):
    s.guard()
    return s.p.evaluate("""()=>Array.from(document.querySelectorAll('button[aria-label="图片素材"]'),b=>{
      const img=b.querySelector('img');
      const tiles=[...document.querySelectorAll('flow-grid-tile-container')].filter(t=>img?.src&&t.querySelector('img')?.src===img.src);
      return [tiles.length===1?tiles[0].ariaLabel:null,b.getBoundingClientRect().x,img?.naturalWidth,img?.naturalHeight,b.ariaBusy]
    })""")

def verify(s,frames):
    deadline=time.monotonic()+50
    data=chips(s)
    while any(not x[0] or not x[2] or x[4]=='true' for x in data) and time.monotonic()<deadline:
        s.wait(700)
        data=chips(s)
    require([x[0] for x in data]==[f.name for f in frames],'绑定文件不符 '+str(data))
    center=s.one('交换第一帧和最后一帧').bounding_box()['x']
    for i,(entry,f) in enumerate(zip(data,frames)):
        require((entry[1]<center if not i else entry[1]>center) and tuple(entry[2:4]) in (f.size, (1600,900) if f.size==(1920,1080) else f.size) and entry[4]=='false','槽位或尺寸异常 '+str(data))
    require(s.q('开始').count()==0 and s.q('结束').count()==2-len(frames),'槽位计数异常')
    return data

def open_slot(s,i):
    if i==0:s.empty()
    s.hit(('开始','结束')[i])
    s.one('类别导航','tablist')
    s.wait(1000)
