# 从 Agent-Reach 1.6.2 到观澜的逐项实测与版本跟踪

2026 年 12 月 16 日

观澜 `v0.10.20` 在 `v0.10.19` 的 `575011f` 基础上开发。测试使用隔离的用户目录，未读取浏览器登录信息，未配置定时任务。

Agent-Reach 的 1.6 系列把平台能力拆成具体操作，并在发布时说明哪些操作已经实测。对观澜最有价值的是让用户能核对一次操作究竟拿到了什么。用本次问题做样例，交付标准是从仓库链接找到发布记录、读到对应版本说明、识别哪些内容可引用。

## 上游变化

| 版本 | 主要变化 | 对观澜的意义 |
| --- | --- | --- |
| [1.6.0，10 月 23 日](https://github.com/Panniantong/Agent-Reach/releases/tag/v1.6.0) | 统一命令入口，公开内容优先，登录渠道可排队使用专用浏览器 | 公开项目更新应允许直接查阅。观澜继续保留浏览器辅助的明确授权要求。 |
| [1.6.1，11 月 1 日](https://github.com/Panniantong/Agent-Reach/releases/tag/v1.6.1) | 修复多个平台空内容显示成功、认证失败提示错误的问题 | 订阅命中、读到正文、正文可引用应分开判断。 |
| [1.6.2，12 月 12 日](https://github.com/Panniantong/Agent-Reach/releases/tag/v1.6.2) | 收紧 B 站短链和登录数据使用范围，修复无 README 仓库读取、重复请求、字幕缺失等问题 | 本次改动覆盖渠道域名识别、重复探测和文档误判。无 README 时可单独检查仓库元数据。 |

上游在 [1.6.2 更新日志](https://github.com/Panniantong/Agent-Reach/blob/3bf3f00078d32d023b3ee150906e7cd006312e8a/CHANGELOG.md) 中披露，发布前在其环境中实测通过 40 个动作中的 25 个。其余动作受登录、网络、上游返回或配置等条件影响。这组数字只能说明该次验收覆盖情况。查看 [GitHub 渠道实现](https://github.com/Panniantong/Agent-Reach/blob/3bf3f00078d32d023b3ee150906e7cd006312e8a/agent_reach/channels/github.py) 可以看到，搜索和读取分别有实测输入。

## 用同一份 GitHub 页面复测

以观澜 0.10.19 的 `575011f` 为基线。对照组和改动组复用同一份公开 HTML，均使用直接读取的正文提取与质量判断，关闭搜索兜底。下表的分数是观澜的正文质量分。

| 输入 | 原行为 | 应用改动后 |
| --- | --- | --- |
| [仓库首页](https://github.com/Panniantong/Agent-Reach) | 39 分。README 赞助段落中的“验证码处理”使整页被判为验证页 | 84 分。通过严格检查，允许引用正文 |
| [1.6.2 发布页](https://github.com/Panniantong/Agent-Reach/releases/tag/v1.6.2) | 92 分，可引用正文，但独立页面诊断因出现 login 判为登录墙 | 92 分，阅读与诊断均认定为可用正文 |

公网检查中，CLI、MCP 工具入口和 HTTP 路由分别取得 10 条订阅记录，首条为 1.6.2。网页直读偶有传输中断。网页、订阅和 API 逐项记录，避免把其中一项的结果外推到其他入口。

## 复测网页和订阅

在包含本次改动的观澜环境运行以下命令。第二条使用本次从订阅中选出的版本链接。

```bash
guanlan feeds https://github.com/Panniantong/Agent-Reach --limit 80 --json
guanlan read https://github.com/Panniantong/Agent-Reach/releases/tag/v1.6.2 --backend direct --quality-report --format json
guanlan read https://github.com/Panniantong/Agent-Reach --backend direct --quality-report --format json
python -m pytest -q tests/test_public_project_updates.py
```

订阅只提供发布线索。引用目标页面前检查 `extract_contract.can_cite_as_page_body` 和 `read_evidence.usable`。没有发布条目时，还须检查默认分支提交才能判断项目是否继续开发。CLI、MCP 和 HTTP 复用同一套订阅解析。

## 逐项实测

19 个已登记渠道各有样本或未测原因，另列一条独立的北交所行情对照，共 30 项。`pass` 需要实际返回符合样本要求的结果。`fail` 含空内容、过期缓存和请求错误。`blocked` 表示受登录、上游或工具环境限制。`skipped` 表示未运行内容操作。每轮单独计数，不能与其他工具的样本清单直接排名。

| 轮次 | 开始时间（北京时间） | 通过 | 失败 | 受限 | 跳过 |
| --- | --- | ---: | ---: | ---: | ---: |
| 1 | 22:27:05 | 16 | 6 | 1 | 7 |
| 2 | 22:30:12 | 18 | 3 | 2 | 7 |
| 3 | 22:33:55 | 19 | 2 | 2 | 7 |
| 4 | 22:38:21 | 19 | 3 | 3 | 5 |

第一轮暴露了传输中断和缓存问题。第二轮细分了订阅诊断，对部分传输错误最多重试一次。第三轮起抖音聚合热榜绕过本地缓存。第四轮加入隔离配置的匿名 Exa 和 Open-WebSearch 实测。四轮全量 `--strict` 均按预期返回 1。

表中通过项后面的数字是符合条件的条目数。单页、单仓库或一次对比只计一次。热榜条目、搜索结果和订阅命中只能作为发现线索。

| 操作 | 第 1 轮 | 第 2 轮 | 第 3 轮 | 第 4 轮 | 第 4 轮样本或未通过原因 |
| --- | --- | --- | --- | --- | --- |
| `github.search` | 失败 | 通过 1 | 通过 1 | 通过 1 | Agent-Reach in:name |
| `github.info` | 通过 1 | 通过 1 | 通过 1 | 通过 1 | https://github.com/octocat/octocat.github.io |
| `github.releases` | 失败 | 通过 10 | 通过 10 | 通过 10 | https://github.com/Panniantong/Agent-Reach |
| `github.read` | 通过 1 | 通过 1 | 通过 1 | 失败 | transport_incomplete |
| `github.release_body` | 失败 | 通过 1 | 通过 1 | 通过 1 | https://github.com/Panniantong/Agent-Reach/releases/tag/v1.6.2 |
| `github.diff` | 通过 1 | 通过 1 | 通过 1 | 通过 1 | Agent-Reach v1.6.1 → v1.6.2 |
| `bilibili.search` | 通过 20 | 通过 20 | 通过 20 | 通过 20 | python |
| `bilibili.info` | 通过 1 | 通过 1 | 通过 1 | 通过 1 | BV1rpWjevEip |
| `bilibili.popular` | 通过 80 | 通过 80 | 通过 80 | 通过 80 | bilibili |
| `bilibili.hotwords` | 通过 10 | 通过 10 | 通过 10 | 通过 10 | bilibili-hot-search |
| `youtube.feed` | 通过 15 | 通过 15 | 通过 15 | 通过 15 | https://www.youtube.com/feeds/videos.xml?channel_id=UCnpBg7yqNauHtlNSpOl5-cg |
| `youtube.subtitles` | 受限 | 受限 | 受限 | 受限 | login_required |
| `reddit.feed` | 失败 | 受限 | 受限 | 受限 | feed_blocked |
| `wechat.feed` | 失败 | 失败 | 失败 | 失败 | feed_stale_cache |
| `douyin.hotboard` | 通过 30 | 失败 | 通过 30 | 通过 30 | vvhan:douyin |
| `weibo.hot` | 通过 51 | 通过 51 | 通过 52 | 通过 52 | weibo |
| `v2ex.hot` | 通过 8 | 通过 8 | 通过 8 | 通过 8 | v2ex |
| `v2ex.node` | 通过 10 | 通过 10 | 通过 10 | 通过 10 | python |
| `xueqiu.quote` | 失败 | 失败 | 失败 | 失败 | http_400 |
| `rss.read` | 通过 10 | 通过 10 | 通过 10 | 通过 10 | https://github.blog/feed/ |
| `hotnews.baidu` | 通过 51 | 通过 51 | 通过 51 | 通过 51 | baidu |
| `web.read` | 通过 1 | 通过 1 | 通过 1 | 通过 1 | https://docs.python.org/3/tutorial/ |
| `stock.quote` | 通过 1 | 通过 1 | 通过 1 | 通过 1 | 920001 · bj920001 |
| `twitter.search` | 跳过 | 跳过 | 跳过 | 跳过 | 需要单独授权登录 |
| `xiaohongshu.search` | 跳过 | 跳过 | 跳过 | 跳过 | 需要 xhs 与登录授权 |
| `linkedin.jobs` | 跳过 | 跳过 | 跳过 | 跳过 | 需要独立服务或登录授权 |
| `xiaoyuzhou.transcribe` | 跳过 | 跳过 | 跳过 | 跳过 | 需要外部转写服务及授权 |
| `zsxq.read` | 跳过 | 跳过 | 跳过 | 跳过 | 需要独立登录授权 |
| `exa_search.search` | 跳过 | 跳过 | 跳过 | 通过 14 | Agent-Reach Panniantong GitHub · Exa |
| `open_websearch.search` | 跳过 | 跳过 | 跳过 | 受限 | search_engine_unavailable |

第四轮仓库首页传输中断。22:39:19 单独重跑 GitHub 和 B 站，10 项全部通过，严格检查退出码为 0。该次结果保留为独立记录，未改写第四轮。

- B 站搜索 `python` 返回 20 条匹配结果，按 BV 号查到视频资料，样本未列出字幕语言。YouTube 订阅有 15 条，读取 `rfscVS0vtbw` 的英语字幕时上游要求登录。时间戳、轨道匹配和空字幕判断仅用受控数据验证。
- 抖音样本来自 VVHan 聚合热榜。微信样本来自公开 RSS 镜像，只返回旧缓存。Reddit 订阅受限。这些结论仅适用于相应入口。
- 北交所 `920001` 在独立行情源返回 `bj920001` 和有效报价。雪球请求使用 `BJ920001`，匿名接口返回 HTTP 400。未将其他行情源计作雪球通过。
- Exa 的 14 条为目标仓库及其子页面的不同链接。Open-WebSearch 限制为请求模式，按工具上限取 50 条，百度和必应均报告网络限制，没有改动本机网络。
- X、小红书、LinkedIn、知识星球和小宇宙转写仅核对了工具依赖及授权条件。登录、私域读取和外部音频转写未执行。

## 0.10.20 发布前复测

12 月 16 日 23:06:29（北京时间）开始的全量实测中，30 项有 21 项通过、0 项失败、5 项受限、4 项跳过。`--strict` 返回 1。以下为与第四轮相比需要关注的结果。

- GitHub 六项与 B 站四项全部通过。GitHub 订阅重试一次后返回 10 条。Exa 返回 12 条目标仓库相关链接。
- 微信聚合源支持 gzip 后读到 50 条，但最新文章为 11 月 10 日。观澜检查近七天的有效文章链接，改用 [Wechat2RSS 公开列表](https://wechat2rss.xlab.app/list/all.html) 中的极客公园订阅，验证了 17 条公众号文章线索。`provider=wechat2rss`、`sample_scope=account`、`primary_status=stale_source` 仅说明这个账号的订阅可用，无法判断全平台热度。
- 雪球匿名接口返回 HTTP 400，正文的错误码 400016 提示重新登录。其他 HTTP 400 仍按失败处理。独立行情源通过。
- 其余四项受限为 YouTube 字幕要求登录、Reddit RSS 拒绝访问、LinkedIn 公开职位请求返回 HTTP 429，以及 Open-WebSearch 的 DNS 地址策略限制。未更改网络或放宽访问策略。
- X 搜索、小红书搜索、知识星球读取和小宇宙转写需要登录授权或外部服务，未执行。

## 版本对比与原文校对

`project search` 返回 80 个项目，命中目标仓库。[没有 README 的样本](https://github.com/octocat/octocat.github.io)返回默认分支 `master`。[无发布记录的样本](https://github.com/octocat/Hello-World)返回 `no_eligible_release`，另列[默认分支提交](https://github.com/octocat/Hello-World/commit/7fd1a60b01f91b314f59955a4e4d4e80d8edf11d)。预发布选项用 [TypeScript v7.1-rc](https://github.com/microsoft/TypeScript/releases/tag/v7.1-rc) 实测，跨产品仓库需指定两个标签以免比较不同产品。

以 [GitHub Releases API](https://api.github.com/repos/Panniantong/Agent-Reach/releases?per_page=80) 返回的 `body` 作为发布说明原文。对两组对比逐行按行号回查原始响应，并重算 SHA-256，均一致。

| 版本 | 发布时间（UTC） | 本版独有内容行 | 首条行号 | 正文 SHA-256 前 12 位 |
| --- | --- | ---: | ---: | --- |
| [v1.6.1](https://github.com/Panniantong/Agent-Reach/releases/tag/v1.6.1) | 2026-11-01 07:24:15 | 22 | 3 | `f01f5b344c70` |
| [v1.6.2](https://github.com/Panniantong/Agent-Reach/releases/tag/v1.6.2) | 2026-12-12 07:18:31 | 32 | 3 | `c32935ef6917` |

默认比较 v1.6.1 和 v1.6.2，核对了 54 行。显式比较 v1.6.0 和 v1.6.2，报告列出未参与比较的 v1.6.1。前版有 86 条独有内容，展示前 80 条并标记截断，后版展示 32 条。行数不能用作功能增减的统计。

## 连续观察与离线归档

| 测试方式 | 操作 | 结果 |
| --- | --- | --- |
| 公网 | 对 Agent-Reach 和观澜执行 `watch plan`、`add` 和预览 | 识别 v1.6.2 与 v0.10.19，历史为 0，没有新建版本索引 |
| 公网 | 首次 `fire --record-seen` | 保存两条基线，归档两份正文 |
| 公网 | 再次记录 | 新增 0，重复 2，历史仍为 2 |
| 离线 | `watch history` 和 `archive verify` | 两条基线可回看，全文索引与正文校验通过 |
| 真实发布记录回放 | 以 v1.6.0 为基线再提供完整列表 | 按顺序补入 v1.6.1、v1.6.2，重复执行不新增 |
| 模拟异常 | 同一标签追加一行，再返回不含基线的旧列表 | 记录一次 `revised`，旧列表触发 `baseline_outside_window`，历史保持四条 |

## 工程验证

开发阶段 1,294 项测试通过。修复后增加 8 项测试，发布前全量回归 1,301 项通过，1 项按工作区状态跳过。单独在包含修改的工作区验证了该项，确认预检会拦截未提交改动。Ruff 检查通过。自动化回归与公网操作采用独立统计。

## 复测版本、关注和实测清单

```bash
repo=https://github.com/Panniantong/Agent-Reach
guanlan project diff "$repo" --from-tag v1.6.1 --to-tag v1.6.2 --json
guanlan quality actions --channel github --channel bilibili --strict --json
guanlan quality actions --record-history --history-path ./actions.jsonl --strict --json
store="$(mktemp -d)/watch.json"
guanlan watch add 竞品 --repo "$repo" --repo https://github.com/shenyangs/Guanlan --store "$store" --id scan
guanlan watch fire scan --store "$store"
guanlan watch fire scan --store "$store" --record-seen
guanlan watch fire scan --store "$store" --record-seen
guanlan watch history scan --store "$store" --json
guanlan archive verify --db "$store.archive.sqlite3"
python -m pytest -q
```
