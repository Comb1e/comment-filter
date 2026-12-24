# 代码结构

- `config/default.toml`：置信度阈值、轮询间隔、黑名单剩余下限、SQLite 路径、登录地址和等待时间。
- `src/comment_filter/domain/`：能力枚举、词表差量、评论状态机。
- `src/comment_filter/router.py`：按站点能力绑定同步模块或本地模块。
- `src/comment_filter/sites/catalog.py`：四个站点目前声明的能力。登录核对前，抖音、小红书、TikTok 的屏蔽词按可同步，B站按本地删评。
- `src/comment_filter/sites/adapter.py`：站点协议。没有命中列表时返回 unsupported，调用方不能把它当成空名单。
- `src/comment_filter/sites/login.py`：用创作者中心标记判断是否已登录。登录页上提到功能名仍算未登录。
- `src/comment_filter/sites/browser.py`：按站点打开持久浏览器目录。只读取页面，不点击删评或拉黑。
- `src/comment_filter/sites/guard.py`：未登录时不调用删评和拉黑。
- `src/comment_filter/sites/bilibili.py`：读稿件评论、删评、拉黑。屏蔽词仍是本地删评。没有命中列表。
- `src/comment_filter/domain/rules.py`：链接、手机号、谐音。命中只送去模型，不直接拉黑。
- `src/comment_filter/llm/`：OpenAI 兼容接口。密钥在 `config/secrets.toml`。规范化文本命中 `llm_cache` 后不再请求。
- `src/comment_filter/poll.py`：只轮询已登录站点。B站实轮在词表之后走规则和模型。风控后停止本轮并拉长间隔。
- `src/comment_filter/sites/keywords.py`：屏蔽词差量。同步站没有命中列表时不能据此拉黑。同步失败不改为本地删评。
- `src/comment_filter/sites/enforce.py`：TikTok 删评失败则隐藏并写入审计。过滤评论只拉黑。开关同步失败互不影响。账号没有的 Filter all 记为未绑定。
- `src/comment_filter/store/db.py`：SQLite。保存评论队列、审计、预演开关。词表不进数据库。
- `src/comment_filter/app/`：本地预演页。警告和待确认都要人点了才进入执行；预演开着时不调用站点动作。
