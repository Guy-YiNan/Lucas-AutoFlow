"""I2V draft rehearsal. Only the bundled local page can receive file bytes."""
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent
INPUTS = ROOT / "inputs"
MOCK = (ROOT / "mock.html").as_uri()
LIMIT = 20 * 1024**2
FORMATS = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP"}
SLOTS = ("开始", "结束")
EDITOR = "您希望创作什么？"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


@dataclass(frozen=True)
class Asset:
    name: str
    data: bytes
    mime: str
    size: tuple

    @property
    def digest(self):
        return sha256(self.data).hexdigest()


def asset(name):
    require(isinstance(name, str) and name == name.strip() and name
            and Path(name).name == name and not Path(name).is_reserved()
            and not any(c in '/\\:*?"<>|' or ord(c) < 32 for c in name),
            "图片必须为 inputs 内的普通文件名")
    path = INPUTS / name
    fmt = FORMATS.get(path.suffix.lower())
    require(fmt and path.is_file() and not path.is_symlink()
            and path.resolve().parent == INPUTS and path.stat().st_nlink == 1,
            "图片路径或格式错误")
    require(0 < path.stat().st_size <= LIMIT, "每张图限 20 MiB")
    with path.open("rb") as stream:
        data = stream.read(LIMIT + 1)
    require(0 < len(data) <= LIMIT, "读取图片大小异常")
    try:
        with Image.open(BytesIO(data), formats=[fmt]) as im:
            require(im.width * im.height <= 40_000_000, "图片超过本地 4000 万像素保护上限")
            im.verify()
        with Image.open(BytesIO(data), formats=[fmt]) as im:
            require(not getattr(im, "is_animated", False), "只支持静态图片")
            im.load()
            return Asset(name, data, Image.MIME[fmt], im.size)
    except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError("图片损坏或扩展名与内容不符") from exc


def validate(cfg):
    require(isinstance(cfg, dict), "任务格式错误")
    prompt = cfg.get("prompt")
    require(isinstance(prompt, str) and 0 < len(prompt.strip()) <= 4000
            and not prompt.strip().startswith("/") and "\0" not in prompt, "提示词无效")
    frames = [asset(cfg.get("start"))]
    if cfg.get("end") not in (None, ""):
        frames.append(asset(cfg["end"]))
        require(frames[0].digest != frames[1].digest, "首尾图片内容重复")
    return frames, prompt.strip().replace("\r\n", "\n").replace("\r", "\n")


def local(page):
    require(page.url == MOCK, "仅允许在本地 mock.html 演练")


def control(page, name, role="button"):
    local(page)
    node = page.get_by_role(role, name=name, exact=True)
    require(node.count() == 1 and node.is_visible(), f"控件缺失或重复 {name}")
    return node


def click(page, name, role="button"):
    allowed = {"button": ("设置触发器", *SLOTS, "上传媒体"),
               "radio": ("图片", "视频", "素材", "帧")}
    require(name in allowed.get(role, ()), "禁止点击此控件")
    node = control(page, name, role)
    require(node.evaluate("e=>e.tagName==='BUTTON' && e.type==='button' && !e.form"),
            "拒绝提交型控件")
    node.click()


def selected(page, labels):
    active = [n for n in labels if control(page, n, "radio").is_checked()]
    require(len(active) == 1, "模式状态不明确")
    return active[0]


def choose(page, name):
    if not control(page, name, "radio").is_checked():
        click(page, name, "radio")
    require(control(page, name, "radio").is_checked(), f"切换失败 {name}")


def escape(page):
    local(page)
    page.keyboard.press("Escape")


def bindings(page):
    local(page)
    # These attributes are a mock contract, not a claim about the real site.
    return page.locator("#slots button[aria-label]").evaluate_all(
        "bs=>bs.map(b=>[b.getAttribute('aria-label'),b.dataset.name||'',b.dataset.hash||''])")


def verify_slots(page, frames):
    expected = [[label, frames[i].name, frames[i].digest] if i < len(frames)
                else [label, "", ""] for i, label in enumerate(SLOTS)]
    require(bindings(page) == expected, "槽位、文件名或内容校验失败")


def attach(page, label, item):
    click(page, label)
    control(page, "类别导航", "tablist")
    control(page, "搜索资源", "textbox")
    with page.expect_file_chooser() as fc:
        click(page, "上传媒体")
    local(page)
    require(fc.value.element.get_attribute("id") == "file", "未知文件选择器")
    fc.value.set_files(dict(name=item.name, mimeType=item.mime, buffer=item.data))
    page.locator("#picker").wait_for(state="hidden")


def prepare(page, cfg):
    frames, prompt = validate(cfg)
    field = control(page, EDITOR, "textbox")
    require(not field.inner_text().strip(), "已有草稿，拒绝覆盖")
    verify_slots(page, [])
    require(control(page, "开始生成").is_disabled(), "初始生成按钮异常")
    summary = control(page, "设置触发器").inner_text()
    mode = kind = None
    try:
        click(page, "设置触发器")
        mode = selected(page, ("图片", "视频"))
        choose(page, "视频")
        kind = selected(page, ("素材", "帧"))
        choose(page, "帧")
        escape(page)
        for i, frame in enumerate(frames):
            verify_slots(page, frames[:i])
            attach(page, SLOTS[i], frame)
            verify_slots(page, frames[:i+1])
        require(not field.inner_text().strip(), "草稿已变化")
        local(page)
        field.fill(prompt)
        require(field.inner_text() == prompt, "提示词回读不符")
        verify_slots(page, frames)
        require(control(page, "开始生成").is_enabled(), "草稿状态异常")
        return [f.name for f in frames]
    finally:
        # Refuse to modify another page even during cleanup.
        try:
            escape(page)
            if mode:
                click(page, "设置触发器")
                try:
                    if kind:
                        choose(page, kind)
                finally:
                    choose(page, mode)
                    escape(page)
                require(control(page, "设置触发器").inner_text() == summary, "设置摘要不符")
        except Exception as exc:
            raise RuntimeError(f"设置恢复失败，已停止：{exc}") from exc
