# comment-filter

本机工具，帮创作者处理自己作品下的评论。广告词和不雅词在一处设置。站点自己有的能力就同步到创作者中心，没有的才由本地模块执行。有把握的危险评论删评并拉黑。激烈争吵只在页面里警告。

## 要求

- Python 3.12
- Windows

## 安装

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m playwright install chromium
```

## 第一条有用的命令

```powershell
.venv\Scripts\python -m pytest
.venv\Scripts\python -m comment_filter
```

页面在 http://127.0.0.1:8787 。每个站点默认是预演，只记录将要做的动作。

## 常用检查

`pytest` 覆盖能力调度、评论状态机、屏蔽词差量，以及预演页上的放过和执行。

阈值在 `config/default.toml`：0.9 自动执行，0.6 起进入待确认。登录等待 `login.wait_seconds` 为 120 秒，浏览器目录是 `profiles/`。

页面上每个站点有「登录」和「检查」。登录只打开创作者中心并记下是否已登录。未登录时不能检查、删评或拉黑。

B站检查会读取自己稿件下的评论。广告词或不雅词在预演里只记一笔；关掉预演后先删评再拉黑。黑名单剩余不超过 `blacklist_stop_remaining`（默认 20，上限 `blacklist_cap` 1000）时只删评。遇到风控，这一轮停止，下一轮间隔加倍，且不会低于 `min_interval_seconds`。

抖音屏蔽词只提交本软件写过的词的差量，不删除你在创作者中心手添的词。同步失败时暂停这一条，不会改成本地删评。创作者中心的真实入口还没有登录核对，检查按钮不会向抖音提交词表。

精确词表之后，链接、手机号和 `rules.homophones` 里的谐音才会交给模型，楼中楼也交给模型。模型地址和密钥写在 `config/secrets.toml`（样例是 `config/secrets.example.toml`），不进仓库。页面只显示已配置或未配置，以及地址，不显示密钥。未配置、超时或返回无法解析时，评论进入待确认，理由是模型不可用。本地精确词仍然删评并拉黑。同一条规范化评论文本会写入 `llm_cache`，下次不再请求。

小红书如果没有命中列表，页面写「屏蔽词已同步，站点不提供命中名单，无法据此拉黑」，并且不会据此拉黑。TikTok 上有把握的危险评论先删评；删评失败则隐藏，审计写明是隐藏，拉黑仍单独进行。已被关键词过滤的评论只拉黑。Care Mode 同步失败只暂停这个开关。账号上没有 Filter all 时，这一项保持未绑定。小红书和 TikTok 的真实接口还没有登录核对，检查按钮不会向这两个站点发动作。

队列、预演开关、登录状态和审计写在 `data/comment-filter.db`。`data/` 和 `profiles/` 不进仓库。重启后，待确认、警告、预演开关和登录状态还在。词表仍以 `config/policy.toml` 为准。

## 代码结构

见 [AGENTS.md](AGENTS.md)。
