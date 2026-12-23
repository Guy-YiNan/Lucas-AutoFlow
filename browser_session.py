"""Browser helpers. Uses only a separate, user-authorized Chrome profile."""
import re, time
from pathlib import Path
from i2v import ROOT, require, EDITOR
from playwright.sync_api import sync_playwright
PROFILE = ROOT/'private'/'chrome'
ALLOWED = {'button': {'设置触发器','开始','结束','上传媒体','添加到提示'},
           'radio': {'视频','图片','帧','素材'}}

class Session:
    def guard(self):
        require(self.p.url==self.url and len(self.context.pages)==1,'项目或标签发生变化')

    def wait(self,ms=800):
        self.p.wait_for_timeout(ms)
        self.guard()

    def q(self,name,role='button'):
        self.guard()
        return self.p.get_by_role(role,name=name,exact=True)

    def one(self,name,role='button'):
        b=self.q(name,role)
        require(b.count()==1 and b.is_visible(),'控件缺失或重复 '+name)
        return b

    def hit(self,name,role='button'):
        require(name in ALLOWED[role],'非白名单操作')
        b=self.one(name,role)
        require(b.evaluate("e=>e.tagName==='BUTTON'&&(e.type==='button'||(!e.form&&e.ariaLabel==='设置触发器'))"),'可疑提交按钮')
        b.click()
        self.wait()

    def esc(self):
        self.guard()
        self.p.keyboard.press('Escape')
        self.wait()

    def snapshot(self):
        if not self.q('图片','radio').count():
            self.hit('设置触发器')
        return [self.one('设置触发器').inner_text(),self.p.evaluate("""()=>[...document.querySelectorAll('button[aria-checked=true],button[aria-label^="宽高比"]')].filter(e=>e.offsetWidth).map(e=>e.ariaLabel||e.innerText)""")]

    def empty(self):
        require(not self.one(EDITOR,'textbox').inner_text().strip() and self.one('开始生成').is_disabled(),'非空草稿')

    def begin(self):
        self.empty()
        require(self.one('所有媒体').get_attribute('aria-pressed')=='true','不在所有媒体')
        initial=self.snapshot()
        print('original',initial)
        require(self.one('图片','radio').is_checked(),'原始模式不是图片')
        self.old=initial
        self.hit('视频','radio')
        self.kind='素材' if self.one('素材','radio').is_checked() else '帧'
        if self.kind!='帧':self.hit('帧','radio')
        require(self.one('帧','radio').is_checked(),'帧模式失败')
        self.esc()
        self.empty()
        for n in ('开始','结束'):self.one(n)
