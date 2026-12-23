"""Experimental I2V runner adapted from the V0.8 engine. Check mode is offline; run is explicit and can spend credits."""
import json,os,re,sys,hashlib,msvcrt
from io import BytesIO
from pathlib import Path
from PIL import Image
import media as inventory06
import engine
from engine import read,exclusive,stamp,Asset,sync_playwright,PROFILE,EDITOR,sha,save
from bindings import verify,chips

ROOT=Path(__file__).resolve().parent

def check(c,msg):
    if not c: raise ValueError(msg)

def safe_id(value):
    check(isinstance(value,str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}",value) and not Path(value).is_reserved(), "Invalid job or run identifier")
    return value

if len(sys.argv)<2:
    raise SystemExit("Usage: python runner.py JOBS.json [check|status|run] [--confirm-run]")
JOBFILE=Path(sys.argv[1]).resolve(strict=True)
MODE=sys.argv[2] if len(sys.argv)>2 else 'check'
check(MODE in ('check','status','run') and (len(sys.argv)<=3 or (MODE=='run' and sys.argv[3:]==['--confirm-run'])), 'Invalid command')
WORKSPACE=JOBFILE.parent

def safe_path(value):
    check(isinstance(value,str) and value and ':' not in value, 'Use a relative path inside the job file directory')
    raw=Path(value)
    check(not raw.is_absolute() and not any(part in ('..','.') or Path(part).is_reserved() for part in raw.parts), 'Unsafe path')
    target=(WORKSPACE/raw)
    resolved=target.resolve()
    check(resolved==target and resolved.is_relative_to(WORKSPACE), 'Redirected or escaped path')
    return target

spec=json.loads(JOBFILE.read_text(encoding='utf-8-sig'), object_pairs_hook=inventory06.unique)
check(isinstance(spec,dict),'Expected job object')
MODEL=spec.get('model','Veo 3.1 - Lite')
R=ROOT/'runs'/safe_id(spec['name'])
check(R.resolve()==R,'Redirected run folder')
PRICE=spec.get('price')
CAP=spec['cap']
check(isinstance(spec.get('jobs'),list) and 0<len(spec['jobs'])<=200,'1–200 jobs required')
jobs={safe_id(j['id']):dict(j) for j in spec['jobs']}
IDS=tuple(jobs)
current=None

def job_price(sid):
    p=jobs[sid].get('price',PRICE)
    check(type(p)==int and p>0,'Enter the exact displayed generation price for '+sid)
    return p

def omni_1080p_extra_pts(sec):
    p=jobs[current].get('upscale_price')
    check(type(p)==int and p>=0,'Enter the exact displayed 1080p surcharge')
    return p

def job_total_pts(sid):
    p=jobs[sid].get('upscale_price')
    check(type(p)==int and p>=0,'Specify expected 1080p surcharge per job')
    return job_price(sid)+p

check(MODEL in ('Veo 3.1 - Lite','Omni 1.2 Flash'),'Unsupported model')
check(type(CAP)==int and CAP>0 and len(IDS)==len(spec['jobs']) and len({k.casefold() for k in IDS})==len(IDS),'Invalid budget or duplicate job ID')
outputs=set()
for j in jobs.values():
    check(isinstance(j.get('frames'),list) and 1<=len(j['frames'])<=2,'One or two input frames required')
    allowed=range(3,11 if len(j['frames'])==2 else 16) if MODEL=='Omni 1.2 Flash' else (4,6,8)
    check(type(j.get('duration'))==int and j['duration'] in allowed,'Unsupported duration')
    check(isinstance(j.get('prompt'),str) and 0<len(j['prompt'].strip())<=4000 and not j['prompt'].lstrip().startswith('/') and '\0' not in j['prompt'],'Invalid prompt')
    j['out']=str(safe_path(j['out']))
    check(Path(j['out']).suffix.lower()=='.mp4' and j['out'].casefold() not in outputs,'Invalid or duplicate output filename')
    outputs.add(j['out'].casefold())
    frame_paths=set()
    for f in j['frames']:
        p=safe_path(f['path'])
        check(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*\.png',p.name,re.I) and re.fullmatch(r'[0-9a-fA-F]{32}',f['md5']),'Safe PNG filename and MD5 required')
        check(str(p).casefold() not in frame_paths,'Duplicate frame')
        frame_paths.add(str(p).casefold())
        f['path']=str(p)
        f['md5']=f['md5'].lower()
    check(len({f['md5'] for f in j['frames']})==len(j['frames']),'Duplicate frame digest')
check(sum(job_total_pts(k) for k in IDS)<=CAP,'Budget cap too low')

def job(sid):
    check(sid in IDS,'not in job file')
    j=jobs[sid]; frames=[]
    for f in j['frames']:
        p=Path(f['path']); inventory06.plain(p); check(0<p.stat().st_size<=20*1024**2 and p.stat().st_nlink==1,'Input size or hardlink'); b=p.read_bytes()
        check(hashlib.md5(b).hexdigest()==f['md5'],'MD5 mismatch '+p.name)
        with Image.open(BytesIO(b),formats=['PNG']) as im:
            check(im.size==(1920,1080) and not getattr(im,'is_animated',False),'not 1920x1080 PNG '+p.name); im.load()
        frames.append(Asset(p.name,b,'image/png',(1920,1080)))
    return frames,j['prompt'],Path(j['out'])

def reserved():
    total=0
    for k in IDS:
        f=R/k/'submit.json'
        if f.exists():
            rec=read(f); check(rec['shot']==k and rec['price']==job_price(k) and rec['count']==1,'ledger'); total+=rec['price']
        if (R/k/'hd.lock').exists():
            total+=jobs[k]['upscale_price']
    return total

def budget(sid,price=None):
    # engine.initial() passes its legacy Omni price (24); reserve both 720p generation + any 11-15s 1080p upscale fee upfront
    check(reserved()+job_total_pts(sid)<=CAP,'over cap')
    check(not any((R/sid/n).exists() for n in ('submit.json','receipt.json','accepted.json','hd.lock')),'records exist')
    check(not Path(jobs[sid]['out']).exists(),'output exists')
    check(not (R/'STOP').exists() and not (R/'PAUSED.json').exists(),'paused')
    for prev in IDS[:IDS.index(sid)]:check((R/prev/'accepted.json').is_file(),'previous not accepted')

def dur():return jobs[current]['duration']

def quality(meta):
    d=dur()
    check(meta['dimensions']==[[1920,1080]],'not 1080p')
    check(meta['fps']>0 and abs(meta['seconds']-d)<=0.25 and abs(meta['frames']/meta['fps']-d)<=0.25 and abs(meta['containerSeconds']-d)<=0.3,f'duration != {d}s (±0.25)')
    check(meta['frames']>0 and meta['bytes']>0,'empty video')

def finish_hd(sid,path):
    proof=read(engine.receipt(sid))
    meta=inventory06.inspect_hd(path)
    target=Path(jobs[sid]['out']); target.parent.mkdir(parents=True,exist_ok=True)
    if not target.exists():
        with path.open('rb') as a,target.open('xb') as b:b.write(a.read())
    check(sha(target.read_bytes())==meta['sha256'],'archive conflict')
    meta.update(file=target.name,title=proof['title'],shot=sid,model=MODEL,duration=dur())
    save(R/sid/'accepted.json',meta); engine.log('accepted',**meta)

def model_button(s):
    b=s.p.get_by_role('button',name='选择模型系列',exact=True)
    check(b.count()==1,'model button'); return b

def select_model(s,m=None):
    target=m or MODEL
    if model_button(s).inner_text().splitlines()[0]!=target:
        model_button(s).click(); s.wait(1000)
        item=s.p.get_by_role('menuitem',name=target,exact=True)
        check(item.count()==1,'model menu item '+target); item.click(); s.wait(1200)
    check(model_button(s).inner_text().splitlines()[0]==target,'model not selected '+target)

def radio(s,name):
    r=s.p.get_by_role('radio',name=re.compile('(^|\\s)'+re.escape(name)+'$'))
    check(r.count()==1,'radio '+name)
    if not r.is_checked():r.click(); s.wait(900)
    check(r.is_checked(),'radio not set '+name)

def set_omni_duration(s,sec):
    sl=s.p.locator('input[type=range][aria-label="时长"]')
    check(sl.count()==1,'Omni duration slider missing')
    sl.focus(); s.wait(200)
    for _ in range(16):
        m=re.search(r'(\d+)\s*秒',s.one('设置触发器').inner_text())
        cur=int(m.group(1)) if m else -1
        if cur==sec:break
        s.p.keyboard.press('ArrowRight' if cur<sec else 'ArrowLeft'); s.wait(220)
    check(f'{sec} 秒' in s.one('设置触发器').inner_text(),f'Omni duration not set to {sec}s')

def norm_txt(x):
    return re.sub(r'\n+','\n',x.replace('\r\n','\n')).strip()

def set_prompt(s,sid):
    frames,t,out=job(sid)
    verify(s,frames)
    edit=s.one(EDITOR,'textbox')
    cur=norm_txt(edit.inner_text())
    check(cur in ('',norm_txt(t)),'unexpected draft in editor')
    if not cur:
        edit.fill(t); s.wait(1250)
    check(norm_txt(edit.inner_text())==norm_txt(t),'prompt mismatch in editor')
    verify(s,frames)
    engine.log('draft',shot=sid,characters=len(t),promptSHA=sha(t.encode()))

def cleanup(s,sid):
    frames,t,out=job(sid)
    s.esc()
    txt=norm_txt(s.one(EDITOR,'textbox').inner_text())
    check(txt in ('',norm_txt(t)),'other draft in editor')
    data=chips(s)
    if data or txt:
        if data:verify(s,frames[:len(data)])
        btn=s.one('清除提示'); check(btn.get_attribute('type')=='button','clear button'); btn.click(); s.wait(1400)
    s.empty(); check(not chips(s),'residual chips'); engine.log('cleared',shot=sid)

def configure(s):
    s.snapshot()
    radio(s,'视频'); radio(s,'帧'); select_model(s)
    if MODEL=='Omni 1.2 Flash':
        radio(s,'720p'); set_omni_duration(s,dur())
    else:
        radio(s,f'{dur()} 秒')
    radio(s,'x1'); radio(s,'16:9')
    p=job_price(current)
    check(s.prices()==[f'生成将消耗 {p} 个点数'],'quote changed: '+str(s.prices()))
    s.esc()

def quote(s,sid):
    frames,t,out=job(sid)
    check(not out.exists(),'output exists')
    expected=engine.prior(sid)
    summary,active=s.snapshot()
    model=model_button(s).inner_text().splitlines()[0]; prices=s.prices()
    engine.log('quote',shot=sid,prices=prices,model=model,details=summary,reserved=reserved())
    p=job_price(sid)
    check(model==MODEL and prices==[f'生成将消耗 {p} 个点数'],'model or price changed')
    budget(sid,p)
    req_radios=('视频','帧','720p','x1') if MODEL=='Omni 1.2 Flash' else ('视频','帧',f'{dur()} 秒','x1')
    for n in req_radios:
        check(s.p.get_by_role('radio',name=re.compile('(^|\\s)'+re.escape(n)+'$')).is_checked(),'setting '+n)
    check(f'{dur()} 秒' in summary and summary.endswith('x1') and '16:9' in str(active),'summary '+summary)
    s.esc()
    check(s.one('设置触发器').inner_text()==summary and norm_txt(s.one(EDITOR,'textbox').inner_text())==norm_txt(t),'draft changed')
    data=verify(s,frames)
    live=engine.title_list(s)
    check(len(live)==len(expected) and set(live)==expected,'unknown task in project')
    check(s.one('开始生成').is_enabled(),'generate disabled')
    return dict(shot=sid,price=p,count=1,model=model,duration=dur(),settings=summary,slots=data,
                promptSHA=sha(t.encode()),before=sorted(expected),project=sha(s.url.encode()))

def progress(event,**kw):
    raw_log(event,**kw)
    done=[k for k in IDS if (R/k/'accepted.json').is_file()]
    text=[f'Lucas AutoFlow I2V  {stamp()}',f'{spec["name"]}  {current or ""}  {event} {kw.get("progress") or ""}',
          f'done {len(done)}/{len(IDS)}   points {reserved()}/{CAP}',f'last accepted {done[-1] if done else "-"}',f'pid {os.getpid()}']
    if event=='paused':text.append(kw.get('reason',''))
    try:
        tmp=R/'progress.tmp'; tmp.write_text('\n'.join(text),encoding='utf-8-sig'); tmp.replace(R/'进度.txt')
    except OSError:pass

def project_url():
    rec=read(R/'project.json'); check(re.fullmatch(r'https://flow.google.com/project/[\w-]+/?',rec['url']),'project'); return rec['url']

def new_project(pw):
    if (R/'project.json').exists():return
    with pw.chromium.launch_persistent_context(str(PROFILE),channel='chrome',headless=True,viewport={'width':1920,'height':1500}) as ctx:
        p=ctx.pages[0]
        p.goto('https://flow.google.com/',wait_until='domcontentloaded',timeout=60000)
        p.locator('a[href*="/project/"]').first.wait_for(timeout=60000)
        btn=p.get_by_role('button',name=re.compile('新建项目$')); btn.wait_for(timeout=20000)
        check(btn.count()==1 and btn.get_attribute('type')=='button','new project button')
        exclusive(R/'create.lock'); btn.click()
        for _ in range(120):
            p=ctx.pages[-1]
            if re.fullmatch('https://flow.google.com/project/[a-zA-Z0-9_-]+/?',p.url):break
            p.wait_for_timeout(500)
        check(re.fullmatch('https://flow.google.com/project/[a-zA-Z0-9_-]+/?',p.url),'project not created')
        exclusive(R/'project.json',url=p.url)

def prior(sid):
    check(sid in IDS,'out of scope')
    titles=set()
    for k in IDS[:IDS.index(sid)]:
        rep=read(R/k/'accepted.json')
        check(sha(Path(jobs[k]['out']).read_bytes())==rep['sha256'],'previous archive changed '+k)
        titles.add(read(R/k/'receipt.json')['title'])
    return titles

def download(s,sid,timeout=1200):
    import time
    folder=R/sid; hdfile=folder/'HD.mp4'
    if hdfile.exists():return finish_hd(sid,hdfile)
    check(not (folder/'hd.lock').exists(),'hd already requested')
    v=engine.video(s,sid); v.hover()
    v.get_by_role('button',name='更多选项',exact=True).click()
    s.one('下载','menuitem').hover()
    hd=s.p.get_by_role('menuitem',name=re.compile('^1080p'))
    hd.wait_for(); check(hd.count()==1,'1080p menu item missing')
    lines=[x.strip() for x in hd.inner_text().splitlines() if x.strip()]
    extra=omni_1080p_extra_pts(jobs[sid]['duration'])
    if extra==0:
        check(lines==['1080p','已高清重塑'],f'unexpected 1080p fee label for <=10s: {lines}')
    else:
        nums=[int(x) for x in re.findall(r'\d+',' '.join(lines[1:]))]
        check(nums==[extra],f'1080p surcharge not verified: {lines}')
    files=[]; listener=files.append; s.p.on('download',listener)
    try:
        s.guard()
        exclusive(folder/'hd.lock',shot=sid,title=read(engine.receipt(sid))['title'],extraPoints=extra,menuLabel=lines)
        hd.click(); engine.log('hd_requested',shot=sid,extraPoints=extra,menuLabel=lines)
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            s.wait(2500)
            if files:
                d=files[0]; name=d.suggested_filename
                check(len(files)==1 and name.lower().endswith('_1080p.mp4'),'download filename')
                temp=folder/'HD.part'; d.save_as(temp); check(not d.failure(),'download failed')
                temp.rename(hdfile); engine.log('received',shot=sid,name=name)
                return finish_hd(sid,hdfile)
        raise TimeoutError('1080p download timeout')
    finally:s.p.remove_listener('download',listener)

raw_log=engine.log
engine.prior=prior
engine.IDS=IDS; engine.BASE_TITLES=set(); engine.R=R
engine.inputs=job; engine.budget=budget; engine.total=reserved; engine.log=progress
engine.finish_hd=finish_hd; engine.download=download; engine.configure=configure; engine.quote=quote; engine.project_url=project_url
engine.set_prompt=set_prompt; engine.cleanup=cleanup
inventory06.quality=quality

def freeze():
    R.mkdir(parents=True,exist_ok=True)
    fp=R/'jobfile.sha256'; h=sha(JOBFILE.read_bytes())
    if fp.exists():check(fp.read_text().strip()==h,'job file changed after first run')
    else:fp.write_text(h)

def status():
    out={k:next((v for n,v in [('accepted.json','accepted'),('HD.mp4','downloaded'),('hd.lock','hd_requested'),('receipt.json','generating'),('submit.json','submitted_unconfirmed')] if (R/k/n).exists()),'pending') for k in IDS}
    print(json.dumps(dict(points=reserved(),cap=CAP,shots=out,paused=read(R/'PAUSED.json') if (R/'PAUSED.json').exists() else None),ensure_ascii=False,indent=1))

def run():
    global current
    check(PROFILE.is_dir() and PROFILE.resolve()==PROFILE,'Run flow.py login first; no other Chrome profile will be accessed')
    freeze()
    lock=(R/'worker.lock').open('a+b'); msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
    check(not (R/'PAUSED.json').exists() and not (R/'STOP').exists() and not (R/'FINISHED.json').exists(),'paused or finished')
    save(R/'worker.json',dict(pid=os.getpid(),started=stamp(),cap=CAP))
    try:
        for k in IDS:
            current=k; _,_,out=job(k); check(not out.exists() or (R/k/'accepted.json').is_file(),'output exists '+k)
        with sync_playwright() as pw:
            current=IDS[0]; progress('opening'); new_project(pw)
            s=engine.Batch(pw)
            try:
                s.p.set_viewport_size(dict(width=2400,height=5400)); s.wait(3500)
                if not any((R/k/'submit.json').exists() for k in IDS):check(not s.titles(),'project not empty')
                s.empty()
                if not (R/'original.json').exists():
                    s.snapshot()
                    if not s.one('图片','radio').is_checked():
                        if s.q('素材','radio').count() and not s.one('素材','radio').is_checked():s.hit('素材','radio')
                        s.count(2); s.hit('图片','radio')
                    s.esc(); s.begin(); s.snapshot(); exclusive(R/'original.json',original=s.old,kind=s.kind,count=2); s.esc()
                for current in IDS:
                    check(not (R/'STOP').exists(),'user stop')
                    engine.advance(s,current)
                engine.restore(s)
            finally:s.context.close()
        exclusive(R/'FINISHED.json',end=IDS[-1],count=len(IDS),held=reserved())
        progress('finished')
    except BaseException as e:
        reason=f'{type(e).__name__} {str(e)[:200]}'
        save(R/'PAUSED.json',dict(time=stamp(),shot=current,error=reason)); progress('paused',shot=current,reason=reason); raise
    finally:lock.close()

if __name__=='__main__':
    if MODE=='check':
        for k in IDS:current=k; job(k)
        tot=sum(job_total_pts(k) for k in IDS)
        print(f'OK {len(IDS)} jobs, total {tot} (incl. 1080p upscale) <= cap {CAP}; records -> {R}')
    elif MODE=='status':status()
    elif MODE=='run':
        check(sys.argv[3:]==['--confirm-run'],'Live mode spends credits and uploads inputs; explicitly add --confirm-run only after checking the job file and displayed prices')
        run()
    else:raise SystemExit('mode: check | status | run')
