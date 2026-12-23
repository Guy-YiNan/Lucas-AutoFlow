"""Lucas AutoFlow public preview: offline rehearsal and isolated login/probe."""
import argparse, json, re, sys, time
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
from i2v import asset, validate, prepare, require
from offline import run as offline

BASE = Path(__file__).resolve().parent
HOME = 'https://flow.google.com/'
PROFILE = BASE/'private'/'chrome'
def project(url):
    u=urlsplit(url)
    require(u.scheme=='https' and u.netloc=='flow.google.com' and
            re.fullmatch(r'/project/[A-Za-z0-9_-]+/?',u.path) and not u.query and not u.fragment,
            '只接受 https://flow.google.com/project/项目ID 的所有媒体页')
    return u.path.rstrip('/')

def image(name):
    return BASE / 'inputs' / asset(name).name

def named(page,role,pattern):
    return page.get_by_role(role,name=re.compile(pattern,re.I))
def button(page,pattern):
    return named(page,'button',pattern)
def guard(page,wanted):
    require(project(page.url)==wanted,'项目已切换，停止')
def empty(box):
    require(not box.evaluate("e=>(e.value ?? e.innerText).trim()"),'已有草稿，拒绝覆盖')
def probe(page,wanted,read_only=False):
    pattern=r'描述您的目标|描述你的目标|Describe your goal|Describe what'
    if read_only:
        pattern += r'|^您希望创作什么[？?]?$'
    box=named(page,'textbox',pattern)
    box.wait_for(state='visible',timeout=20000)
    guard(page,wanted)
    empty(box)
    return box

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=['test','login','probe','draft','validate'])
    parser.add_argument('--seconds',type=int,default=30,choices=range(1,3601),metavar='1..3600')
    a=parser.parse_args()
    if a.mode not in ('test','login'):
        cfg=json.loads((BASE/'job.json').read_text(encoding='utf-8-sig'))
        url=cfg['project'].strip()
        if url or a.mode=='probe':
            wanted=project(url)
        if a.mode in ('validate','draft'):
            frames,_=validate(cfg)
            print('PASS local assets', [f.size for f in frames])
            if a.mode=='validate':
                return
    with sync_playwright() as pw:
        if a.mode in ('test','draft'):
            return offline(pw, cfg if a.mode=='draft' else None)
        PROFILE.mkdir(exist_ok=True,parents=True)
        ctx=pw.chromium.launch_persistent_context(str(PROFILE),channel='chrome',headless=a.mode!='login',
            viewport={'width':1440,'height':960},accept_downloads=False)
        try:
            page=ctx.pages[0]
            page.set_default_timeout(15000)
            page.goto(HOME if a.mode=='login' else url,wait_until='domcontentloaded',timeout=60000)
            if a.mode=='login':
                input('请在独立 Chrome 手动登录，打开空白测试项目，复制所有媒体页网址，再回这里按回车关闭。')
                return
            if a.mode=='probe':
                start=time.monotonic()
                while True:
                    probe(page,wanted,read_only=True)
                    elapsed=time.monotonic()-start
                    if elapsed>=a.seconds: break
                    time.sleep(min(5,a.seconds-elapsed))
                print('PASS 后台页面可读',round(elapsed,1),'秒')
        finally:
            ctx.close()
if __name__=='__main__':
    try: main()
    except Exception as exc:
        print('STOP',type(exc).__name__,str(exc)[:350])
        sys.exit(1)
