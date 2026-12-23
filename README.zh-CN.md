# Lucas AutoFlow 中文说明

这是 Lucas 自研的独立 Google Flow 图生视频工作流工具的公开预览版，源自 V0.8 和后续 Omni/Veo 执行器。它不是 Google 官方产品。

## 核心功能

- 单帧、首尾帧任务与素材指纹校验，用户指定积分上限，提示词与输出文件校验。
- 本地模拟页面离线演练，保护已有草稿，验证图片槽位与提交拦截。
- 实验性实站适配：Omni 1.2 Flash / Veo 3.1 Lite，使用独立 Chrome 配置；逐任务核对模型、界面实际报价、时长、份数，提交前记录凭证，不自动重试；下载后核验 1080p 视频解码与哈希。
- 公开版不包含私人账户、项目地址、任务、视频、浏览器配置或历史日志。

## 如何试用

Windows，Python 3.10+，Chrome。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe make_demo.py
.\.venv\Scripts\python.exe checks.py
.\.venv\Scripts\python.exe flow.py test
.\.venv\Scripts\python.exe runner.py jobs.json check
.\.venv\Scripts\python.exe runner.py jobs.json status
```

上述演练使用本地生成的抽象图形，不访问真实 Flow，不上传、不消耗额度。示例积分为占位数值，**不是官方当前报价**。

## 实站警告

公开版本重新整理了生产依赖，尚未进行真实 Flow 兼容性、付费生成或下载实测。原适配器针对中文版 UI；界面更新可能使它停止。请遵守 [Google 服务条款](https://policies.google.com/terms)及 [Flow 使用说明](https://support.google.com/flow/answer/16353333)，只使用有权上传的素材，不规避账户限制、验证码、配额或内容安全政策。

若你确认实际价格、任务文件和预算后自愿测试，先运行 `flow.py login`，由本人在独立 Chrome 配置中手动登录；再用 `runner.py 你的任务文件.json check` 做离线检查。实际执行只能显式运行 `runner.py 你的任务文件.json run --confirm-run`，可能产生真实积分消耗并上传素材。不要用合成演示任务直接进行实站运行。

任务文件格式、停止机制、暂停及恢复风险详见 [英文 README](README.md)。若出现状态不明，不删除记录、不重提；先人工核验。私有目录和运行产物不要提交 GitHub。

开源许可：MIT。
