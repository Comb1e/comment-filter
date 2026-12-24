# comment-filter

本机工具，帮创作者处理自己作品下的评论。广告词和不雅词在一处设置。站点自己有的能力就同步到创作者中心，没有的才由本地模块执行。有把握的危险评论删评并拉黑。激烈争吵只在页面里警告。

## 要求

- Python 3.12
- Windows

## 安装

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
```

## 第一条有用的命令

```powershell
.venv\Scripts\python -m pytest
.venv\Scripts\python -m comment_filter
```

页面在 http://127.0.0.1:8787 。每个站点默认是预演，只记录将要做的动作。

## 常用检查

`pytest` 覆盖能力调度、评论状态机、屏蔽词差量，以及预演页上的放过和执行。

当前还没有登录创作者中心，也还没有真正调用 B站或抖音。阈值在 `config/default.toml`：0.9 自动执行，0.6 起进入待确认。

队列、预演开关和审计写在 `data/comment-filter.db`。这个目录不进仓库。重启后，待确认、警告和预演开关还在。词表仍以 `config/policy.toml` 为准。

## 代码结构

见 [AGENTS.md](AGENTS.md)。
