from html import escape

from comment_filter.app.desk import SITE_NAMES, Desk, binding_label
from comment_filter.domain.disposition import Stage
from comment_filter.domain.policy import Category

_CATEGORY = {
    Category.AD: "广告",
    Category.VULGAR: "不雅",
    Category.ARGUMENT: "争吵",
    Category.OTHER: "其他",
}


def render_home(desk: Desk) -> str:
    sites = "\n".join(_site_row(desk, site) for site in SITE_NAMES)
    review = _queue(desk, Stage.NEEDS_REVIEW, "待确认", "置信度不够，不会自动拉黑")
    warnings = _queue(desk, Stage.ARGUMENT_WARN, "警告", "吵得很厉害。默认放过")
    logs = _logs(desk)
    ads = escape("\n".join(desk.policy.ad_keywords))
    vulgar = escape("\n".join(desk.policy.vulgar_keywords))
    return f"""<!doctype html>
<html lang="zh">
<head>
<meta charset="utf-8">
<title>评论治理</title>
<style>
body {{ margin: 0; font: 15px/1.45 "Segoe UI", sans-serif; background: #f4f1ea; color: #1c1915; }}
main {{ display: grid; grid-template-columns: 280px 1fr 280px; min-height: 100vh; }}
section {{ padding: 20px; }}
.sites {{ background: #1c1915; color: #f4f1ea; }}
.queues {{ display: grid; gap: 20px; }}
article {{ background: white; padding: 12px 14px; margin: 8px 0; }}
h1 {{ font-size: 18px; margin: 0 0 16px; }}
h2 {{ font-size: 15px; margin: 0 0 8px; }}
form {{ margin: 8px 0 0; }}
button {{ margin-right: 8px; }}
button:disabled {{ opacity: 0.4; }}
.muted {{ color: #6b645c; }}
.sites .muted {{ color: #c8c0b4; }}
.risk {{ color: #ffb4a8; }}
label {{ display: block; margin-top: 12px; }}
textarea {{ width: 100%; min-height: 72px; }}
</style>
</head>
<body>
<main>
<section class="sites">
<h1>站点</h1>
{sites}
<h2>词表</h2>
<p>模型：{"已配置" if desk.llm_configured else "未配置"}</p>
{f'<p class="muted">{escape(desk.llm_base_url)}</p>' if desk.llm_base_url else ""}
<form method="post" action="/policy">
<label>广告词<textarea name="ads">{ads}</textarea></label>
<label>不雅词<textarea name="vulgar">{vulgar}</textarea></label>
<button type="submit">保存</button>
</form>
</section>
<section class="queues">
{review}
{warnings}
</section>
<section>
<h1>记录</h1>
{logs}
</section>
</main>
</body>
</html>
"""


def _site_row(desk: Desk, site: str) -> str:
    labels = [label for binding in desk.bindings(site) if (label := binding_label(binding))]
    preview = desk.preview[site]
    checked = "checked" if preview else ""
    status = "已登录" if desk.logged_in[site] else "未登录"
    login_disabled = "" if desk.logged_in[site] else "disabled"
    bits = "".join(f"<div>{escape(label)}</div>" for label in labels)
    flags = ""
    if desk.risk[site]:
        flags += '<p class="risk">风控</p>'
    if desk.block_note[site]:
        flags += f'<p class="risk">{escape(desk.block_note[site])}</p>'
    if desk.held_note[site]:
        flags += f'<p class="muted">{escape(desk.held_note[site])}</p>'
    return f"""<article>
<h2>{escape(SITE_NAMES[site])}</h2>
<p>{status}</p>
{flags}
{bits}
<form method="post" action="/sites/{site}/login"><button type="submit">登录</button></form>
<form method="post" action="/sites/{site}/poll"><button type="submit" {login_disabled}>检查</button></form>
<form method="post" action="/sites/{site}/preview">
<label><input type="checkbox" name="preview" value="1" {checked}> 预演</label>
<button type="submit">更新</button>
</form>
</article>"""


def _queue(desk: Desk, stage: Stage, title: str, hint: str) -> str:
    rows = "\n".join(_card(desk, item) for item in desk.open_items(stage))
    if not rows:
        rows = "<p class=\"muted\">空</p>"
    return f"<section><h1>{title}</h1><p class=\"muted\">{escape(hint)}</p>{rows}</section>"


def _card(desk: Desk, item) -> str:
    disabled = "" if desk.logged_in[item.site] else "disabled"
    return f"""<article>
<p>{escape(item.text)}</p>
<p class="muted">{escape(SITE_NAMES[item.site])} · {escape(item.work_title)} · {_CATEGORY[item.category]} · {item.confidence:.2f} · {escape(item.reason)}</p>
<form method="post" action="/items/{item.id}/dismiss"><button type="submit">放过</button></form>
<form method="post" action="/items/{item.id}/act"><button type="submit" {disabled}>删评并拉黑</button></form>
</article>"""


def _logs(desk: Desk) -> str:
    if not desk.logs:
        return "<p class=\"muted\">还没有处理</p>"
    rows = []
    for entry in reversed(desk.logs):
        mode = "预演" if entry.preview else "已执行"
        rows.append(f"<article><p>{escape(entry.text)}</p><p class=\"muted\">{mode} · {escape(entry.reason)}</p></article>")
    return "\n".join(rows)
