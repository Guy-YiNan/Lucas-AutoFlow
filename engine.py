"""Generic engine extracted from the V0.8 production workflow.
The runner supplies job metadata, quote and budget functions before live use.
"""
import json, os, time, re
from datetime import datetime
from pathlib import Path
from media import sha, save
from browser_session import Session, PROFILE, EDITOR, require, sync_playwright
from bindings import chips, verify, open_slot
from i2v import Asset
ROOT=Path(__file__).resolve().parent
R=ROOT/'runs'
IDS=()
BASE_TITLES=set()

def stamp():
    return datetime.now().isoformat(timespec='seconds')

def log(event,**kw):
    row=dict(time=stamp(),event=event,pid=os.getpid(),**kw)
    with (R/'events.jsonl').open('a',encoding='utf8') as f:
        f.write(json.dumps(row,ensure_ascii=False)+'\n')
    print(row,flush=True)

def exclusive(path,**data):
    with path.open('x',encoding='utf8') as f:
        json.dump(dict(time=stamp(),**data),f,ensure_ascii=False,indent=2)
        f.flush()
        os.fsync(f.fileno())

def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))

def guard_scope(sid):
    require(sid in IDS,'超出范围')
    return R/sid

def ticket(sid):
    return guard_scope(sid)/'submit.json'

def receipt(sid):
    return guard_scope(sid)/'receipt.json'

def initial(s,sid):
    frames,t,out=inputs(sid)
    folder=guard_scope(sid)
    folder.mkdir(exist_ok=True)
    require(not out.exists() and not (folder/'accepted.json').exists(),'发现已有成片')
    budget(sid)
    expected=prior(sid)
    require(set(s.titles())==expected and len(s.titles())==len(expected),'出现未知视频，停止查重')
    s.empty()
    require(not chips(s),'已有素材')
    return frames,t,out

def upload_bind(s,sid,i):
    f=inputs(sid)[0][i]
    marker=guard_scope(sid)/(f.name+'.attempt')
    tile=s.p.locator('flow-grid-tile-container[aria-label="'+f.name+'"]')
    require(tile.count()<=1,'同名素材重复')
    open_slot(s,i)
    if not tile.count():
        require(not marker.exists() and not s.q(f.name,'option').count(),'上传状态不明')
        with s.p.expect_file_chooser() as fc:
            s.hit('上传媒体')
        s.guard()
        chooser=fc.value
        require(chooser.page==s.p and chooser.element.evaluate("e=>e.type==='file'"),'异常选择器')
        exclusive(marker,sha256=f.digest,name=f.name)
        chooser.set_files(dict(name=f.name,mimeType='image/png',buffer=f.data))
        log('upload_sent',shot=sid,name=f.name)
        s.wait(4500)
    else:
        require(marker.exists() and read(marker)['sha256']==f.digest,'既有素材来源不明')
    s.q('添加到提示').wait_for(timeout=30000)
    s.p.get_by_text('正在上传',exact=True).wait_for(state='hidden',timeout=420000)
    tile.wait_for(state='attached',timeout=60000)
    row=s.q(f.name,'option')
    row.wait_for(timeout=60000)
    require(row.count()==tile.count()==1 and row.evaluate("e=>e.type==='button'&&!e.form"),'素材未唯一匹配')
    if row.get_attribute('aria-selected')!='true':
        row.click()
        s.wait()
    require(row.get_attribute('aria-selected')=='true' and s.p.locator('[role=option][aria-selected=true]:visible').count()==1,'选中异常')
    s.hit('添加到提示')
    s.wait(1600)
    data=verify(s,inputs(sid)[0][:i+1])
    log('bound',shot=sid,slots=data)

def title_list(s):
    return [n for t,n in s.tiles().evaluate_all("""es=>es.map(e=>[e.querySelector('flow-image-tile')?'image':'other',e.ariaLabel])""") if t!='image']

def prepare(s,sid):
    frames,t,out=initial(s,sid)
    for i in range(len(frames)):
        upload_bind(s,sid,i)
    set_prompt(s,sid)

def submit(s,sid):
    proof=quote(s,sid)
    button=s.one('开始生成')
    require(button.get_attribute('type')=='submit','按钮异常')
    exclusive(ticket(sid),**proof)
    s.guard()
    button.click(timeout=5000)
    log('submitted',shot=sid,held=total())
    identify(s,sid)

def identify(s,sid):
    saved=read(ticket(sid))
    require(saved['shot']==sid and saved['project']==sha(s.url.encode()) and
            saved['promptSHA']==sha(inputs(sid)[1].encode()),'回执身份不符')
    if receipt(sid).exists():return
    deadline=time.monotonic()+100
    while time.monotonic()<deadline:
        s.wait(1100)
        titles=s.titles()
        fresh=[n for n in titles if n not in saved['before']]
        require(len(fresh)<=1,'多个新任务，禁止重试')
        if len(fresh)==1 and fresh[0] and not inputs(sid)[1].startswith(fresh[0]):
            require(set(saved['before']).issubset(titles),'原始视频清单异常')
            exclusive(receipt(sid),shot=sid,title=fresh[0],pid=os.getpid())
            log('checkpoint',shot=sid,title=fresh[0])
            return
    raise ValueError('无可确认回执，禁止重新提交')

def video(s,sid):
    title=read(receipt(sid))['title']
    require(title not in BASE_TITLES and s.titles().count(title)==1,'视频不唯一或已更名')
    v=s.videos().and_(s.p.locator('flow-grid-tile-container[aria-label='+json.dumps(title,ensure_ascii=False)+']'))
    require(v.count()==1,'定位失败')
    return v

def monitor(s,sid,timeout=900):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        v=video(s,sid)
        status=v.inner_text()
        progress=re.search(r'\d+%',status)
        if not progress:
            v.hover()
            s.wait(700)
        ready=v.get_by_role('button',name='下载',exact=True).count()==1
        log('monitor',shot=sid,progress=progress.group() if progress else None,ready=ready)
        require('失败' not in status,'云端任务失败')
        if ready:return
        s.wait(8500)
    raise TimeoutError('监控超时，不重提')

def restore(s):
    state=read(R/'original.json')
    s.esc()
    s.snapshot()
    if s.one('视频','radio').is_checked():
        s.count(state['count'])
        if not s.one(state['kind'],'radio').is_checked():
            s.hit(state['kind'],'radio')
        s.hit('图片','radio')
    current=s.snapshot()
    s.esc()
    require(current==state['original'],'设置与基线不同')
    s.empty()
    require(not chips(s),'残留素材')
    log('restored',settings=current,kind=state['kind'],videoCount=state['count'])

def accepted(sid):
    f=guard_scope(sid)/'accepted.json'
    if not f.exists():return False
    meta=read(f)
    target=inputs(sid)[2]
    require(meta['shot']==sid and meta['file']==target.name and
            meta['sha256']==sha(target.read_bytes()) and meta['title']==read(receipt(sid))['title'],
            '验收记录冲突')
    return True

def advance(s,sid):
    require(sid in IDS and not (R/'PAUSED.json').exists(),'暂停中或超出范围')
    if accepted(sid):
        log('skip',shot=sid)
        return
    prior(sid)
    if not ticket(sid).exists():
        configure(s)
        prepare(s,sid)
        submit(s,sid)
    else:
        require(receipt(sid).exists(),'提交后回执不明，禁止重发')
        identify(s,sid)
        log('resume',shot=sid,oldPID=read(receipt(sid))['pid'])
    monitor(s,sid)
    download(s,sid)
    cleanup(s,sid)
    require(accepted(sid),'验收缺失')

class Batch(Session):
    def __init__(self,pw):
        self.url=project_url()
        require(PROFILE.is_dir() and PROFILE.resolve()==PROFILE, 'Separate profile required; use flow.py login')
        self.context=pw.chromium.launch_persistent_context(str(PROFILE),channel='chrome',headless=True,
            viewport={'width':1920,'height':3000},accept_downloads=True)
        self.p=self.context.pages[0]
        self.p.set_default_timeout(7000)
        self.old=self.kind=None
        self.p.goto(self.url,wait_until='domcontentloaded',timeout=60000)
        self.q(EDITOR,'textbox').wait_for(timeout=25000)
        self.wait(6000)

    def tiles(self):
        self.guard()
        return self.p.locator('flow-grid-tile-container')

    def videos(self):
        return self.tiles().filter(has=self.p.locator('flow-video-tile'))

    def titles(self):
        return self.videos().evaluate_all('es=>es.map(e=>e.ariaLabel)')

    def prices(self):
        return self.p.evaluate(r"""()=>document.body.innerText.split('\n').filter(t=>t.includes('点数')&&t.length<120)""")

    def count(self,n):
        require(n in (1,2),'数量错误')
        b=self.one('x'+str(n),'radio')
        require(b.get_attribute('type')=='button','非单选')
        if not b.is_checked():
            b.click()
            self.wait()
        require(b.is_checked(),'份数错误')
