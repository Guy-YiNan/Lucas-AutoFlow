"""Run with an ephemeral browser, no persistent Chrome profile or remote routes."""
from i2v import MOCK, prepare, require

SAMPLE = dict(start="start.png", end="end.png", prompt="Slow push in. 缓慢推进。")


def run(pw, job=None):
    with pw.chromium.launch(channel="chrome", headless=True) as browser:
        with browser.new_context(offline=True, service_workers="block",
                                 accept_downloads=False) as ctx:
            blocked = []
            def route(r):
                if r.request.url == MOCK and r.request.method == "GET":
                    r.continue_()
                else:
                    blocked.append(r.request.method)
                    r.abort()
            ctx.route("**/*", route)
            p = ctx.new_page()
            p.set_default_timeout(3500)
            errors = []
            p.on("pageerror", lambda err: errors.append(str(err)))
            print("Chrome", browser.version, "offline=True")
            cases = [
                ("single", dict(SAMPLE, end=""), "", "", ""),
                ("pair", SAMPLE, "", "", ""),
                ("video-default", SAMPLE, "config.mode='视频';render()", "", ""),
                ("frames-default", SAMPLE, "config.mode='视频';config.kind='帧';render()", "", ""),
                ("draft", SAMPLE, "editor.innerText='keep'", "", "已有草稿"),
                ("attached", SAMPLE, "slots.firstElementChild.dataset.name='keep'", "", "槽位"),
                ("swapped", SAMPLE, "", "swap", "槽位"),
                ("corrupt", SAMPLE, "", "corrupt", "槽位"),
                ("missing", SAMPLE, "", "missing", "槽位"),
                ("tail-missing", SAMPLE, "", "tail", "槽位"),
                ("unexpected-tail", dict(SAMPLE,end=""), "", "extra", "槽位"),
                ("changed-after-prompt", SAMPLE, "", "late", "槽位"),
                ("ambiguous-settings", SAMPLE, "settings.after(settings.cloneNode(true))", "", "控件缺失或重复"),
                ("multiline", dict(SAMPLE,prompt="Slow push in.\\n缓慢推进。"), "", "", ""),
                ("duplicate", SAMPLE, "slots.append(slots.firstElementChild.cloneNode(true))", "", "槽位"),
                ("unsafe-button", SAMPLE, "slots.firstElementChild.type='submit'", "", "提交型"),
                ("restore-failure", SAMPLE, "", "restore", "设置恢复失败"),
            ]
            if job is not None:
                cases = [("local job", job, "", "", "")]
            for title, cfg, setup, fault, expected in cases:
                p.goto(MOCK)
                if setup:
                    p.evaluate(setup)
                p.evaluate("v=>window.fault=v", fault)
                old = p.evaluate("config")
                try:
                    result = prepare(p, cfg)
                except (ValueError, RuntimeError) as exc:
                    if not expected or expected not in str(exc):
                        raise
                else:
                    require(not expected, "未拦截 " + title)
                    names = [cfg["start"]] + ([cfg["end"]] if cfg.get("end") else [])
                    require(result == names, "帧顺序错误")
                    require(p.locator("#editor").inner_text() == cfg["prompt"].strip().replace("\r\n", "\n").replace("\r", "\n"), "提示词不一致")
                audit = p.evaluate("audit")
                require(not any(audit[k] for k in ("enters", "submits", "clicks")), "发生提交尝试")
                require(not errors and not blocked, f"页面异常 {errors} 请求 {blocked}")
                if title == "changed-after-prompt":
                    require(p.locator("#generate").is_enabled(), "未覆盖按钮误启用场景")
                if not expected:
                    require(audit["files"] == len(names), "文件数错误")
                if title == "draft":
                    require(p.locator("#editor").inner_text() == "keep", "已有草稿被覆盖")
                if title == "attached":
                    require(p.evaluate("slots.firstElementChild.dataset.name") == "keep", "已有素材被覆盖")
                if fault != "restore":
                    require(p.evaluate("config") == old, "设置未恢复")
                else:
                    require(p.evaluate("config") != old, "未触发恢复故障")
                print("PASS", title, expected or "draft verified", "local files", audit["files"])
            print("PASS zero generation clicks / submits / Enter / external requests")
