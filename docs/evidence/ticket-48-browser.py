import json
from pathlib import Path

# 复用工单 #47 的隔离项目、真实可播放视频与 Chrome 启动清理流程，
# 只将浏览器断言替换为正式动画验收脚本。
source = Path(__file__).with_name("ticket-47-browser.py").read_text(encoding="utf-8")
source = source.replace('ticket-47-cdp.mjs', 'ticket-48-cdp.mjs')
source = source.replace('ticket-47-node.json', 'ticket-48-node.json')
exec(compile(source, "ticket-48-browser.py", "exec"))
