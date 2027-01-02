<h1 align="center">观澜 / Guanlan</h1>

<p align="center">
  <strong>让 AI Agent 看懂中文互联网</strong>
</p>

<p align="center">
  临流观势，循源取义。观澜是面向 AI Agent 的中文互联网研究工具：会路由信源、阅读网页、观察热榜、整理证据。
</p>

<p align="center">
  <img src="https://img.shields.io/badge/license-MIT-1677ff?style=for-the-badge" alt="MIT License">
  <img src="https://img.shields.io/badge/python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/context-chinese--web-84cc16?style=for-the-badge" alt="Chinese web context">
  <img src="https://img.shields.io/badge/mode-cli--first-06b6d4?style=for-the-badge" alt="CLI-first mode">
  <img src="https://img.shields.io/badge/stage-alpha-555555?style=for-the-badge" alt="Alpha stage">
</p>

<p align="center">
  <a href="#30-秒-tldr">30 秒 TL;DR</a> ·
  <a href="#安装">安装</a> ·
  <a href="skills/README.md">Agent Skills</a> ·
  <a href="https://github.com/shenyangs/Guanlan/releases/latest">正式版</a> ·
  <a href="#安全边界">安全边界</a> ·
  <a href="#文档入口">文档</a>
</p>

<p align="center">
  语言：<strong>中文</strong> ·
  <a href="docs/README_en.md">English</a> ·
  <a href="docs/README_ja.md">日本語</a> ·
  <a href="docs/README_ko.md">한국어</a>
</p>

<p align="center">
  <img src="docs/assets/guanlan-overview.png" alt="观澜 Guanlan 面向 AI Agent 的中文互联网研究底座流程图">
</p>

## 30 秒 TL;DR

普通搜索让 Agent 看见网页，观澜让 Agent 看懂中文互联网。

观澜不是“又一个搜索 CLI”，而是给 AI Agent 用的中文互联网研究底座：它会先判断该去哪里找，再把网页、热榜、RSS、官方源、垂类媒体和社区样本整理成可追溯的证据上下文。

如果你只想先用起来：

```bash
uv tool install --force --upgrade --refresh --default-index https://pypi.org/simple guanlan
guanlan version
guanlan agent "人工智能 政策 最新" --json
guanlan search "人工智能 政策 最新" --profile china --limit 80
```

## 选用 Agent Skill

| 我想做什么 | 选择 | 下载 |
| --- | --- | --- |
| 查新闻、读网页、核对产品参数、查论文和图片出处 | [`guanlan` · 通用搜索](skills/guanlan/SKILL.md) | [中文](skills/guanlan.zip?raw=true) · [English](skills/guanlan-en.zip?raw=true) |
| 做品牌日报、查投诉、梳理危机、对比竞品、复核对外文案 | [`brand-guanlan` · 品牌传播](skills/brand-guanlan/SKILL.md) | [中文](skills/brand-guanlan.zip?raw=true) |

两套 Skill 可以并存，共用本机 CLI。用 `guanlan skill --list` 查看两套 Skill，`guanlan skill --install` 安装通用版，`guanlan skill --install --name brand-guanlan` 安装品牌版。旧版 CLI 可直接搭配独立包使用。详见[安装、迁移与日报复核](skills/README.md)。

## 最稳能力

1. **中文网页搜索**：公开网页搜索、去重、排序、来源标注，默认给 Agent 足够大的候选池。
2. **信源路由**：政策看官方和党央媒，口碑看社区样本，技术看开发者与 RSS，产业看垂类媒体。
3. **网页阅读**：把网页转成 Markdown；公众号文章优先走公开专项抽取，并提供正文质量、噪声、fallback 和 trace。
4. **热榜观察**：用 `hotnews` 和 `feeds` 帮 Agent 观察“今天中文互联网在涌动什么”。
5. **股票财经结构化入口**：`guanlan stock` / `guanlan_stock` 先拿股票行情、指数、ETF/基金净值、资金流、榜单和时效边界，再回到公告、宏观、研报和情绪样本分层核验。
6. **证据包输出**：`research`、`yinshen`、`compare`、`timeline`、`dossier`、`recipe`、`archive`、`--format context` 面向 Agent 继续推理。
7. **证据来源链**：`research --format json` 增量返回 `evidence_bundle_v1`；Archive 保留同一 URL 的不可变历史快照和可回查段落偏移。
8. **可恢复研究任务**：`case` 把长研究固化为本地 Research Case，支持持久化状态、暂停、恢复、取消、过期和审计；MCP `tasks` profile 同步提供 Resources/Tasks。
9. **时序与附件证据**：Archive 可比较 Snapshot/Claim Delta；PDF 入库保存页码和父附件，表格/图表由宿主 Agent 直接读取。
10. **长期意图雷达**：`watch` 把一次性 query 固化为本地 standing intent，按需 fire，复用搜索、RSS、归档和去重状态发现新线索。

## 典型命令

```bash
# 1. 搜中文网页，默认建议给 Agent 足够候选池
guanlan agent "WPS AI 灵犀 最近热点" --mode fresh --json
guanlan search "新质生产力 政策 原文" --profile china --limit 80 --trace

# scope 默认是软收敛：优先看这类信源，质量不足时自动混入开放网页
guanlan search "AI Agent 近期发展趋势" --profile china --scope tech_dev --limit 80 --trace

# 为 WPS/AI Office 赛道找选题线索，品牌、竞品、技术、信创、安全和热点一起看
guanlan research "WPS AI PPT Agent 办公选题 最近热点" --preset wps_office --limit 80 --read-top 5 --advisor

# 股票/指数/ETF/基金净值/资金流先走结构化入口，不要让 Agent 硬读动态财经页
guanlan stock plan "宁德时代 股价 财报 公告 最近风险"
guanlan stock quote "024051"
guanlan stock detail "宁德时代"

# 2. 读取网页正文，检查是否干净
guanlan read "https://example.com/article" --quality-report --trace
guanlan read "https://mp.weixin.qq.com/s/ARTICLE_ID" --trace --max-chars 12000

# 用户自配公众号导出服务后，才使用授权 exporter 适配器
guanlan wechat-exporter status --probe
guanlan wechat-exporter account-search "公众号名称" --json

# 3. 做一份 Agent 可直接使用的研究证据包
guanlan research "某产品 用户评价 值不值得买" --preset reputation --advisor --format context
guanlan recipe run public-opinion-pulse "某产品 最近风评 被夸还是被骂"
guanlan recipe run competitor-watch "某产品 竞品 功能 定价 口碑"
guanlan yinshen "AI写代码" --limit 80 --angles 6 --format context

# 检查本地归档的历史版本与精确段落
guanlan archive history 1
guanlan archive snapshot SNAPSHOT_ID --passages --json
guanlan archive diff OLD_SNAPSHOT NEW_SNAPSHOT --json
guanlan archive add-pdf ./report.pdf --source-url https://example.com/report.pdf --json

# `add-pdf` 只保存页级文本与定位；表格、图表、复杂版面由宿主 Agent 直接读取原 PDF

# 创建可恢复的长研究；run 只在显式调用时执行
guanlan case create "复杂研究问题" --request '{"limit":80,"read_top":2}'
guanlan case run CASE_ID
guanlan case status CASE_ID --task

# 4. 看今日中文互联网水势
guanlan hotnews today --limit 80 --trends

# 5. 把一个主题变成长期观察意图，先诊断 fire，再按需记录 seen
guanlan watch plan "OpenAI API release notes" --profile english
# 确认需要保存任务后执行。预览时不写入去重记录。
guanlan watch add "WPS AI PPT Agent 办公选题" --id office-news --feed-source curated --schedule "daily 09:00"
guanlan watch fire office-news --limit 80

# 6. 不确定去哪搜时，先看信源路由
guanlan route "AI 产业政策 地方 补贴" --json

# 7. 想系统搞懂一个对象时，先生成对象脉络/同类格局研究链路
guanlan recipe run trajectory-map "Cursor 发展历程 竞品格局"
```

更多命令见 [完整使用手册](docs/full-guide.md) 和 [Agent 使用指南](docs/agent-usage.md)。

## 七项公开检索与原文核对

安装基础包后即可直接进行中文搜索，无需用户提供 API 密钥、账号或付费服务。普通中文问题并行查找公开网页，来源包括搜狗、中国新闻网、头条、新浪、央视网、网易、360 资讯与问答等。部分地域问题会补查 DuckDuckGo 简版中文网页，地铁站首末班可查地铁通公开时刻表。时刻和政策请向运营方或当地主管部门核实。技术问题可补查 CSDN，政策问题可查中国政府网。文字检索优先展示有内容的网页，匹配不足时仍可补充视频和其他来源。站点限定仅交给支持该条件的搜索源。查询会发送至相关公开网站，验证、限流及网络状况可能影响覆盖。

地域问题按城市、方向、线路与时间等条件排序。部分出行问题可根据高德公开地铁图推算换乘，或从携程和 Trip.com 公开网页提取班次示例。线路与班次请向运营方核对。部分文章能在限定时间内直接读取正文或解出页面内嵌的公开数据。用 `--trace --json` 中的 `snippet_origin` 区分正文、简介、搜索摘要、地铁图推算和班次，详见[使用说明](docs/full-guide.md#七项公开检索与原文核对)。

无需注册、配置 API 密钥或购买额度。使用公开搜索需要联网，查询词会发给所用的搜索站。可用 `--trace` 查看各路耗时和跳过原因，`--site` 只保留指定域及其子域。搜索摘要用于筛选线索，具体事实和时效请核对原文。

```bash
guanlan search "国务院 关于深入实施 人工智能+ 行动的意见" --site gov.cn --trace --json
guanlan open "https://www.gov.cn/zhengce/content/202508/content_7037861.htm" --json
guanlan find REF "2035年" --json
guanlan click REF 7 --json
guanlan images "西湖" --json
guanlan literature "Attention Is All You Need" --full-text "4000" --json
guanlan screenshot PDF_REF --page 7 --output page-7.png
```

用 `open` 返回的 `ref_id` 替换 `REF`，按本次 `links` 选择链接编号。用 `full_text.ref_id` 或另一次 `open` 返回的 PDF 引用替换 `PDF_REF`。行号、链接编号和页码从 1 开始。`find` 搜索整份已提取文本，`open --lineno` 从指定行续读。`images --url REF` 提取原网页图片，使用前请核对原站许可。

快照限本机当前用户，有效期最长 24 小时，超出缓存容量时较早记录会被淘汰。`--full-text` 只在返回的至多三份公开 PDF 内核查短语。无文本层的扫描件仍可截图。遇到登录、验证码、限流或全文不可用时，请查看来源状态。网页入口、搜索摘要和题录只用于定位，引用前用 `read URL --question "问题" --format json` 或对照原文页核实。

## 核对开源项目更新

拿到 GitHub 仓库链接，可以先看发布记录，再核对两版发布说明。

```bash
repo=https://github.com/Panniantong/Agent-Reach
guanlan feeds "$repo" --limit 80 --json
guanlan project diff "$repo" --from-tag v1.6.1 --to-tag v1.6.2 --json
guanlan quality actions --channel github --channel bilibili --strict
```

`project diff` 默认比较最近两次稳定发布，保留原文、行号和来源。仅在旧版说明中出现的文字不足以证明功能已删除。`quality actions` 实际请求公开样本，`--list` 可离线查看清单。

持续关注可用 `guanlan watch add 竞品 --repo "$repo" --id project-news`，再运行 `guanlan watch fire project-news` 预览。加 `--record-seen` 才记录基线和变化，`guanlan watch history project-news` 离线回看。详见[逐项实测和复现步骤](docs/reports/agent-reach-2026-12-16.md)。

## 核对原文、变化和名单

`guanlan read URL --question "Pro 年付价格" --format json` 会在 `question_evidence` 中列出匹配的原文行、网址和表头。用 `guanlan watch fire ID --fact-url URL --record-seen` 建立价格、日期或版本基线，之后去掉 `--record-seen` 即可查看与基线的差异。

核查目录时，可运行 `guanlan map URL --include '/dept/*' --check 声学 --expected-count 12 --read-top 2 --format json`。将示例中的 12 换成从官方目录核实的成员总数。总数未知时省略该选项，报告将保留开放范围。

## 安装

推荐任选一种方式。安装或升级后，先确认版本和路径，避免 Agent 调到旧版。

**v0.11.3 安装与检索**　[单文件在线安装器](https://github.com/shenyangs/Guanlan/releases/download/v0.11.3/guanlan-install.pyz)支持断点续传。在 Python 虚拟环境中运行 `python guanlan-install.pyz`，uv tool 用户加 `--uv`。断网后重跑同一条命令即可。可复用 0.11.0 至 0.11.2 的完整资料，[独立更新程序和索引](docs/update.md)。常规包仍自带完整资料。3,099 条实操手册和 64,000 条百科资料可以离线检索，专业网站需在线读取原文。基础搜索无需注册、密钥或付费。详见[检索范围与限制](docs/zh-article-index.md)。

**升级**　对照[最新正式版](https://github.com/shenyangs/Guanlan/releases/latest)和[更新指南](docs/update.md)选择原安装渠道。使用 MCP 时保留对应组件，升级后重新连接客户端。

### Homebrew

```bash
brew update
brew tap shenyangs/tap
brew reinstall shenyangs/tap/guanlan
```

### uv

```bash
uv tool install --force --upgrade --refresh --default-index https://pypi.org/simple guanlan
```

### pipx

```bash
pipx install --force guanlan
```

### 验证

```bash
guanlan version
guanlan doctor --install-check
guanlan read "https://example.com/" --backend direct --no-fallback-search --format json
guanlan status
```

看到 `观澜 / Guanlan v0.11.3`，并且安装检查没有版本/路径漂移，就说明基础部署成功。

## 给 Agent 复制的安装指令

```text
请帮我安装观澜 CLI，并验证基础功能可用。

优先使用：
uv tool install --force --upgrade --refresh --default-index https://pypi.org/simple guanlan

安装完成后运行：
guanlan version
guanlan doctor --install-check
guanlan read "https://example.com/" --backend direct --no-fallback-search --format json
guanlan status

如果 guanlan version 不是 README 标注的当前版本，请不要继续配置 MCP 或可选渠道，先排查 PATH 和安装来源。

安全要求：不要读取浏览器 Cookie，不要触发登录授权，不要请求钥匙串权限。
```

## 可选的本地 Markdown 提取

公开 HTML 中的代码块、表格和链接需要更完整保留时，可以选用 Defuddle 后端：

```bash
# 已安装 Node.js 时，按需安装可选提取器
npm install -g defuddle@0.19.6
guanlan read "https://example.com/article" --backend defuddle --format json
```

此后端由观澜获取公开 HTML，再在本地转成 Markdown；支持 `--extract article`，沿用正文质量与引用边界。本轮验证版本为 `0.19.6`，兼容范围为 `>=0.19.6,<0.20`。详细限制见[完整使用手册](docs/full-guide.md#可选defuddle-本地提取)。

## 安全边界

观澜默认只读、低扰、明源。

- 默认不读取浏览器 Cookie、钥匙串、登录态或私密配置。
- 浏览器辅助补证只读取用户授权后的目标页可见内容；Cookie 读取必须另行说明平台、用途、风险和只读范围，并获得单独明确授权。动态页补证使用会话契约、内容就绪信号和采集充分性，不把固定等待或空结果当作成功。
- 不自动点赞、评论、关注、发帖或发送消息。
- 高风险平台能力保持 `best-effort` / `opt-in` / `experimental` 口径，不包装成稳定端到端能力。
- `doctor` 默认不做深度授权探测；需要认证检查必须显式运行相关命令。
- Archive、Wiki、LLM Wiki、RAG 导出都基于本地已归档资料，不代表全网事实。
- 真实网络超时应被视为网络/上游证据，不应直接解释为“没有结果”。

## 文档入口

| 你想做什么 | 去哪里看 |
| --- | --- |
| 完整命令和长说明 | [完整使用手册](docs/full-guide.md) |
| Agent 怎么正确调用观澜 | [Agent 使用指南](docs/agent-usage.md) |
| Agent 调用轮次、并发、结果数和停止条件 | [Agent 执行预算与数值规范](docs/agent-execution-budget.md) |
| 安装、升级和路径排查 | [安装指南](docs/install.md) / [更新指南](docs/update.md) / [故障排查](docs/troubleshooting.md) |
| 本地模型联网 | [Local LLM 指南](docs/local-llm.md) |
| 精选信源包 | [Source Packs](docs/source-packs.md) |
| 热点目录接入 | [热点目录接入](docs/hotboard-api.md) |
| 输出字段稳定契约 | [Contract](docs/contract.md) |
| 1.0 Agent 工具稳定面 | [1.0 Tool Surface](docs/1.0-tool-surface.md) |
| 中文互联网设计依据 | [China-Aware Web Rationale](docs/chinese-web-design.md) |
| 发版和质量闸门 | [Release Automation](docs/release-automation.md) / [Quality Test Plan](docs/quality-test-plan.md) |
| 可复跑质量证据 | [Public Quality Report](docs/benchmark-report.md) / [Latest JSON](docs/reports/latest-quality.json) |
| 路线图 | [Roadmap](docs/roadmap.md) |

## 项目定位

观澜当前仍是 Alpha 阶段的 CLI-first 工具。最稳路径是公开搜索、网页阅读、热榜观察、研究证据包和本地归档；部分平台能力依赖公开页面、外部后端、网络环境或显式授权。

> 临流观势，循源取义。观澜让 Agent 在进入中文互联网之前，先学会“观”。

## License

MIT License. See [LICENSE](LICENSE) for details.
