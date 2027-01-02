# 观澜更新日志

本文记录观澜每个版本的能力变化、边界调整和下一步收口方向。

格式遵循“未发布 / 已发布”两段：`Unreleased` 只记录已经决定进入下一轮的计划，不代表已经完成；带版本号的条目只记录已经随 tag 发布的内容。

## Unreleased

## v0.11.4 - 2027-01-02

- [观澜官网](https://guanlan.xin/)换上海岸长卷。跟着红尖纸飞机走过十个场景，看 AI 助理怎样找资料、核对原文、追踪更新。
- 同一道问题，直接对照接入观澜前后的回答。展开实测记录，可以查看原始提问、证据和核对过程。
- 电脑和手机分别安排飞行路线，分段加载插画，支持减少动态效果。官网插画单独发布，安装命令和本地检索资料保持不变。

## v0.11.3 - 2027-01-02

- 修复单文件在线安装器在部分网络下下载到末尾提前断开的问题。新文件从[正式发布页](https://github.com/shenyangs/Guanlan/releases/tag/v0.11.3)获取。
- 增加自动重试和跨进程断点续传。断网后重跑原命令即可继续，下载完整且校验通过后才使用。保留增量升级、完整资料和 Mac 离线安装包。
- 新增[公网下载与故障恢复实测](docs/reports/index-recovery-0.11.3.md)，覆盖空环境安装、增量升级、连续断网、进程退出、损坏数据和重复执行。

## v0.11.2 - 2027-01-02

- 将通用搜索 `guanlan` 和品牌传播 `brand-guanlan` 整理到 [Skills 目录](skills/README.md)，提供独立下载和按名称安装。通用版支持中英文入口。
- 品牌版按七类任务更新取证步骤，增加日报离线复核，标出时间缺失、疑似转载、不可引用的正文与无法定位的引文。
- 新增 `guanlan skill --list` 和 `--name` 选择。安装和卸载只处理所选 Skill 的分发文件，保留个人笔记和另一套 Skill。
- [发布附件](https://github.com/shenyangs/Guanlan/releases/tag/v0.11.2)提供三份 Skill 下载、支持 0.11.0 和 0.11.1 的增量升级包、完整资料包和 Mac 离线包。
- 修正官网部署流程。发布前核对生产站点，按标签切换后逐文件核验两个公网域名。

## v0.11.1 - 2027-01-01

- 新增独立安装器。升级前核对已有资料，只下载需要替换的程序、词项差异或资料包。在临时目录构建并验证新索引，完成后切换，保留上次可用资料。常规安装包仍含完整离线资料。
- 压缩百科索引并按首字定位词项，保留全部 64,000 条资料。新增 107 个已有专业网页的正文词项索引，显示原文时仍需联网核验。
- 提供[增量升级包、完整资料包和 Mac 离线安装包](https://github.com/shenyangs/Guanlan/releases/tag/v0.11.1)。从资料完整的 0.11.0 升级时，升级包约 1.40 MB，常规 pip 和 Homebrew 仍安装完整包。

## v0.11.0 - 2026-12-31

- 中文搜索增加专业网站文章目录和 3,099 条随包实操资料。目录覆盖 124 个域名、23,632 个网址，返回网页摘要前在线读取原文。手册支持离线检索，基础搜索无需注册、密钥或额外模型。
- 支持口语提问和多种切词。根据原文离线派生的问法只参与召回。改进年龄、地域、型号、数值和否定条件的核对，减少无关开场白导致的漏检。
- 改进公开页面正文、表格、问答和步骤的定位，保留引文来源和省略标记。部分动态网页仍会受网络、登录或访问限制影响。
- 增加网页快照、页内查找、跟随链接、论文检索、图片检索和 PDF 截图六项实验工具，覆盖 CLI、完整 MCP 和本地 HTTP。升级后请重新连接 MCP 客户端。
- 改进出行、地域限定、政策和教程检索。增加可复核的搜索评测和手册逐阶段诊断。开发报告中的 0.10.21 至 0.10.45 为内部候选编号，正式发布版本以 Git 标签和 PyPI 为准。

## v0.10.20 - 2026-12-16

- 新增 `project search/info/diff`。可从 GitHub 仓库链接查发布记录，按标签对比两版说明，并回查原文、行号和链接。修复 README 中提及登录或验证码时被误判为验证页的问题。
- `watch` 支持通过 `--repo` 关注多个仓库。预览默认只读，显式记录后可离线查看版本历史、补齐中间发布并识别同标签修订。
- 新增 `quality actions` 逐项核验公开样本，区分通过、失败、受限和跳过。新增 B 站视频搜索、详情和 YouTube 字幕读取，受登录限制时给出明确提示。
- 修复微信订阅传输中断和旧文误判。聚合源缺少近七天有效文章时，明确标注单个公众号样本。雪球登录要求与公开行情结果分别报告。

## v0.10.19 - 2026-12-08

- 延长 MCP 版本检查的网络等待时间，让网络较慢时也能收到更新提醒。连接失败后缩短重试间隔，并保留上次查到的版本。

## v0.10.18 - 2026-12-08

- 本地 MCP 支持新版提醒。通过 `guanlan_update` 发起升级后，客户端会显示安装来源和具体版本，用户确认后重装当前安装并验证入口。
- 0.5.x 用户可通过原安装渠道直接更新到新版，使用 MCP 的用户更新后重新连接客户端。

## v0.10.17 - 2026-12-08

- 修复部分 Python 环境证书库不完整时的遥测上报失败，保留 TLS 证书和域名校验，尊重显式配置的 CA 证书库。

## v0.10.16 - 2026-12-08

- 匿名遥测默认连接与读取超时从 350 毫秒延长至 2 秒，改善经代理或较慢网络上报的成功率。减少同步重试和每次补传的数量，限制对正常命令的额外等待。

## v0.10.15 - 2026-12-08

- 新装和升级观澜时，未设置过遥测偏好的用户默认开启匿名遥测。升级保留用户主动关闭的设置，可用 `guanlan configure telemetry status` 查看当前状态。
- 补齐 HTTP 调用的匿名事件，CLI、MCP 和 HTTP 的搜索事件记录是否有结果。网络暂时异常时，将待发事件暂存在本地，后续调用时分批重传。
- 遥测看板增加最近活动时间、近 7 天活跃版本和搜索空结果率。文字反馈仍需用户主动提交或开启自动反馈。

## v0.10.14 - 2026-12-08

- 检索排序和代表页选择会考虑题目用词、版本号与词典意图。arXiv 关键词检索按相关度取候选，支持字段检索。新增中文原题和改写的离线评测，同时检查前五个链接和前两个代表页。
- `read --question` 返回带行号的原文，表格行保留表头。研究与对比按套餐、计费周期和日期用途区分数值，方便回到原文复核。
- `watch fire --fact-url` 对照公开页面中的价格、日期和版本，保留变更前后的引文，标出疑似转载。加 `--record-seen` 可记录本次基线。
- `map --check` 可按名单分批核查，列出命中、已读未命中、部分读取、无法读取和未检查的成员。在已核实目录总数、成员数一致且逐项读完时标记完成。

## v0.10.13 - 2026-11-03

### Added

- 为 `guanlan read` / MCP `guanlan_read` / HTTP 正文读取新增显式可选的 `defuddle` 后端，保留公开 HTML 中的代码块、表格、列表、链接和文章元数据。
- 研究命令及 `map` 的代表页读取支持 `read_backend=defuddle`，沿用原有正文质量、可引用性和截断契约。
- 新增可复跑的单页读取后端对照脚本、真实解析器样本测试与外部项目调研记录。

### Changed

- Defuddle 依赖独立安装 Node.js 与 `defuddle>=0.19.6,<0.20`；仅支持 article 提取，默认 auto 仍使用 Jina/direct。
- 公开页面由观澜下载并逐跳检查重定向，HTML 限制 2 MiB；本地解析禁用补充 fetch，限制时间、内存与输出大小，出错时回收子进程。
- 同步来源说明、Agent 操作指南、工具枚举、安装文档与官网能力说明。

## v0.10.12 - 2026-08-30

### Added

- 固化 0.10.10 的 21 个 stable/guarded 工具请求与核心输出 JSON 兼容基线，覆盖 required 字段、默认值、枚举、数值/数组边界、已记录核心字段和版本化输出契约。
- 新增 `scripts/v1_compatibility_guard.py`，允许新增可选字段或放宽边界，但阻断删除旧字段、增加必填项、修改旧默认值和缩窄既有请求范围。
- 隔离安装 smoke 新增 uv tool 路径和真实 MCP stdio 初始化/`tools/list` 验证；venv、uv tool、pipx 都必须从构建产物安装 `[mcp]` 并返回完整 25 工具。
- 新增 tag 前分发预检：main 推送后先验证 Homebrew tap secret 的实际 push 权限，同一 commit 预检未通过时不得创建版本 tag。

### Changed

- 完整发布门禁新增 1.x 兼容检查；文档明确实验工具不进入 1.x 承诺，稳定等级以 25 工具冻结表为准。

### Verification

- 新增兼容门禁正向、破坏性收窄和 additive 扩展回归；完整发布门禁在本版本提交前执行。

## v0.10.11 - 2026-08-30

### Added

- 冻结 `guanlan_tool_surface_v1`：25 个 Agent-facing 工具明确分为 19 个 stable、2 个 guarded 和 4 个 experimental，并向 CLI、MCP、HTTP 工具元数据公开同一兼容策略。
- 新增 1.0 工具稳定面文档与阻断式回归；稳定或 guarded 工具进入 1.x 向后兼容承诺，实验工具继续可用但不进入该承诺。

### Changed

- 清理 Agent-Reach 遗留的本地 `v1.1.0` 至 `v1.4.0` 标签；远端无对应引用，Guanlan 可继续使用标准 `v1.0.0` 版本标签。
- 质量门禁新增工具名称与稳定等级漂移检查，未经明确契约更新不得改变 1.0 工具面。

### Verification

- 新增 25 工具精确清单、兼容策略和稳定等级回归；完整发布门禁在本版本提交前执行。

## v0.10.10 - 2026-08-30

### Added

- 扩展高价值信源：Linux.do、Hacker News、CISA KEV、USGS 显著地震，以及学术发现、标准规范、开发者社区、网络安全和产品评价的高质量站点池。
- 新增 `standards` 垂直范围，并将 RFC、标准、合规与规范类问题路由到相应的官方与标准组织来源。
- 技术热榜补充 Linux.do 与 Hacker News；告警入口可汇总 CISA 已知在野利用漏洞和 USGS 显著地震。
- 增加 1.0 发布准备清单，明确稳定 API、兼容性、质量门禁与分发同步的收口条件。

### Changed

- Linux.do 公共入口在 HTTP/1.1 受限时使用有界 HTTP/2 RSS 兼容读取，保留 JSON 优先与可审计的降级边界。
- 更新信源清单、Agent 指南与路由回归样例，覆盖新增标准与学术发现路径。

### Verification

- 覆盖新增原生热榜/告警端点的真实公共读取、路由与信源注册回归；完整发布门禁、构建和安装 smoke 见本次发布记录。

## v0.10.9 - 2026-08-24

### Fixed

- 清理遥测服务滚动重启时健康探针预期内的首次连接拒绝输出；探针仍会最多等待 12 秒，但成功部署只输出可验证的备份路径。

### Verification

- 重新执行完整质量门禁、隔离安装、无噪声部署探针和线上健康验证。

## v0.10.8 - 2026-08-24

### Fixed

- 修正留存历史回放完成后仍可能在 API 元数据中显示 99% 的边界不一致；`complete=true` 现在始终对应 `processed=total` 和 `percent=100`。
- 遥测部署健康探针改为在服务重启后最多等待 12 秒，避免采集器完成安全初始化前的一次短暂拒绝连接被错误报告为部署失败。

### Verification

- 新增完成态 100% 一致性回归，并重新执行遥测专项、完整质量门禁、隔离安装和线上健康/面板验证。

## v0.10.7 - 2026-08-24

### Fixed

- 遥测留存分析改为基于持久化匿名日活读模型计算，移除每次看板刷新对全量生命周期日志重复执行十组日期 CTE 的路径；历史数据按可中断、可续跑的小批次回放，新写入同步更新读模型。
- 留存回放期间不再显示无含义的省略号，改为显示“建立中”和已处理进度；完整回放前不展示可能失真的留存率。
- 反馈面板增加最新接收时间和采集边界说明，明确反馈是显式提交或 opt-in 自动反馈，避免把没有近期反馈误判为事件遥测停摆。
- 采集器部署探针改为读取服务实际的 `GUANLAN_PORT`，兼容 Nginx 反代到非 8080 的本地监听端口。

### Verification

- 新增历史分批回放、增量写入同步、留存 cohort 一致性与占位状态语义回归；发布前继续执行完整测试、构建安装、生产备份回放与线上受控验证。

## v0.10.6 - 2026-08-24

### Fixed

- 修复大库采集器重启时无条件重复执行全量 agent-id 回填与生命周期去重的问题；已有唯一索引现在作为完成迁移标记，正常重启不再因历史清理长期不监听端口。

### Verification

- 新增“已有唯一生命周期索引时不得重跑启动迁移”回归，并重新执行遥测专项、完整质量门禁、隔离构建安装和线上健康验证。

## v0.10.5 - 2026-08-24

### Fixed

- 修复遥测面板把离线队列补传误记为“最近 24 小时”使用的问题：健康、时长、错误和未闭环指标改按客户端事件发生时间计算，接收时间只用于投递延迟诊断。
- 修复慢统计首次渲染阻塞和超时后重复启动刷新 worker 的刷新风暴；重型统计改为单飞后台任务，页面优先返回最近完整快照或明确的刷新状态。
- 修复核心卡片数值为 `0` 时被渲染为空白的问题；新增事件时间索引，并将 WAL 初始化移出每次连接，降低采集写入被看板读操作拖慢的风险。
- 遥测客户端与采集器默认确认但丢弃超过七天的生命周期积压事件，避免历史补传继续污染实时看板或无限放大数据库负担。

### Verification

- 新增延迟补传、陈旧队列、零值卡片和卡住刷新单飞回归；完整测试门禁通过后，线上按“数据库备份→校时→可回滚部署→健康验证”切换。

## v0.10.4 - 2026-08-23

### Fixed

- 修复 `guanlan read URL --format json` 在未显式传入 `--max-chars` 时，把 CLI 的“不截断”哨兵值错误收缩成 1 字符的问题；默认读取现在与普通 Markdown 输出、MCP 和 HTTP 契约保持一致，返回完整的可用正文。

### Verification

- 增加默认读取长度回归测试，并继续沿用 0.10.3 的代理 fake-IP 安全兼容矩阵、私网拒绝边界、安装包 MCP 微信读取及发布后公网读取门禁。

## v0.10.3 - 2026-08-23

### Fixed

- 修复本机 loopback HTTP(S) 代理使用 `198.18.0.0/15` fake-IP DNS 时，公网域名在读取前被 URL 安全策略误判为非公网地址、导致 `guanlan read` 与 MCP `guanlan_read` 统一返回契约错误的问题。
- 自动兼容正常公网 DNS、本机 loopback 代理 fake-IP、公网与 fake-IP 混合答案，以及由 loopback 代理承担远程解析的本地 DNS 失败；fake-IP 字面量、回环/私网/元数据地址、混入真实私网的 DNS 答案、代理绕过目标和局域网代理继续 fail-closed。
- URL 安全策略拒绝现在归类为 `contract_error`，不再误报为正文 `parse_error`，让 Agent 能区分安全边界与解析质量问题。

### Changed

- 发布安装 smoke 新增代理 fake-IP 环境下的完整 MCP 微信专项读取，发布后同步新增安装版真实公网 `read`；更新指南和 Agent 维护规则把 `read` 纳入强制 smoke，避免搜索/热榜正常掩盖读取通道回归。

### Verification

- 使用故障报告中的真实微信公众号文章复测：微信专项后端返回标题、作者、时间与 7,690 字正文，质量 100，正文引用契约可用且无截断；IT之家、腾讯云开发者社区和 WPS 官网的 MCP 读取同时恢复。
- 新增正常公网、fake-IP、混合公网/fake-IP、代理远程 DNS 四态网络矩阵，无代理/字面量/混合私网反例，安装包 MCP 微信读取与发布后公网读取门禁；0.10.3 必须通过完整质量门禁、全量重装和公开分发同步后才作为推荐版本。

## v0.10.2 - 2026-08-22

### Added

- 为 `guanlan read` 增加 Jina Reader 现行 API 的安全可选控制：支持上游强制刷新、`browser/curl` 引擎、等待/目标/移除选择器及 frontmatter 输出，CLI、MCP 与 HTTP 共用同一请求契约。
- 新增 `jina_read_contract_v1` 诊断字段与 Jina 限流/额度错误分类；frontmatter 可兼容提取标题、作者、时间、站点、摘要和 canonical URL。

### Changed

- 默认 Jina 请求继续使用历史 `text/plain`、上游默认 engine 和 content 输出，不默认启用 preset、browser、frontmatter、Cookie、代理凭据或脚本注入。
- 仅当 Jina 与 direct 两条普通读取都返回明确动态页壳时，在搜索兜底前追加一次无缓存 browser 修复；登录墙、验证码/WAF、网络错误和结构化财经页不会触发。
- `--no-cache` 现在同时绕过观澜本地缓存与 Jina 上游缓存；冲突参数下仍以强制刷新为准。

### Verification

- 新增默认 wire 契约、选择器校验、缓存语义、动态页壳正反例、frontmatter、CLI/MCP/HTTP 和错误分类回归；全量测试 1102 项通过。
- 本轮按用户要求跳过官网部署与线上版本校验，GitHub、PyPI、Homebrew 和本机安装仍按完整发布链路同步。

## v0.10.1 - 2026-08-21

### Changed

- 收窄 PDF 证据边界：Guanlan 只保存页级文本、页码、父附件关系与不可变快照；表格、图表和复杂版面交给宿主 Agent 的原生 PDF/视觉能力直接读取。
- 从默认安装移除 `pdfplumber` 及其 Pillow、pypdfium2、cryptography、Rust/LLVM 构建链，只保留轻量 `pypdf`，避免为边缘能力显著放大安装体积与 Homebrew 构建风险。

### Verification

- 增加 PDF 职责边界与轻量依赖回归；0.10.1 必须重新通过完整门禁、默认 wheel 安装和 Homebrew 真实重装后才成为推荐版本。

## v0.10.0 - 2026-08-21

### Added

- 新增本地持久化 `Research Case`：支持 queued/running/paused/completed/failed/cancelled/expired 状态、乐观 revision、审计事件、进程中断恢复和终态保护；取消后的迟到结果不会覆盖终态。
- Archive 升级为 schema v3，新增 Snapshot Diff、保守 Claim Delta 和追加式 `change_events`；CLI 提供 `archive diff` 与 `archive changes`。
- 新增 PDF/表格/附件证据入库：页正文和表格单元格带稳定 locator、页码、表格坐标与父附件关系；PDF 二进制更新强制生成新快照。
- MCP 增加 Resources 和显式 `tasks` profile，接入当前 SDK 的 `tasks/get`、`tasks/result`、`tasks/cancel` 与 `tasks.requests.tools` 能力协商；同时提供 Research Case HTTP/CLI 服务面。

### Changed

- PDF 阅读依赖纳入标准安装，设置 50 MiB / 200 页默认上限，拒绝非 PDF 签名和需密码的加密文件，不执行脚本或外链读取。
- MCP 可选依赖约束为 `mcp[cli]>=1.26,<2`，使用已验证的 Tasks 扩展 API，避免未经适配的 2.x 破坏现有服务入口。
- 默认 MCP `full` 仍为 25 个工具，`compact` 仍为 6 个工具；搜索、阅读、研究默认值、排序和成功判定保持 v0.9.0 基线。
- 发布同步增加显式 `GUANLAN_RELEASE_SKIP_WEBSITE=1` 边界；只跳过用户排除的官网部署/校验，不跳过 GitHub、PyPI、Homebrew 或本机安装验证。

### Verification

- 新增 Research Case 状态/并发取消、Archive v1→v3 迁移、时序变化、PDF 页表定位、MCP Resources/Tasks 和 HTTP 生命周期回归。
- 发布原则保持“失败数不得高于 v0.9.0”；严格门禁不通过则不发布。本轮按用户要求不执行官网部署。

## v0.9.0 - 2026-08-21

### Added

- 新增 `evidence_bundle_v1` 证据来源链：只把可引用的代表页正文转成稳定的 SourceIdentity、DocumentSnapshot 与可回查字符偏移的 Passage。
- Archive 升级为追加式 schema v2；同一 URL 的内容变化会生成不可变快照并保留历史，可用 `archive history` 和 `archive snapshot --passages` 检查。
- 新增分层 URL 安全策略，公网读取拒绝凭据、私网/回环/元数据地址和不安全 DNS 答案，并在使用跳转正文前复核最终目标；显式配置端点保留独立边界。
- MCP 增加显式 `--profile compact` 六工具只读表面和工具注解，默认 `full` 工具集合保持不变。

### Changed

- Research JSON 以纯增量字段携带证据来源链；现有候选结果、顺序、默认 limit/read_top 和 Evidence Mixer 模式不变。
- ClaimCandidate/EvidenceLink 在本版保持实验性与保守语义：仅记录精确字符串 `mentions`，不自动判定支持、反驳或事实真伪。
- 建立 v0.9.0 专项施工与发布台账，并用迁移、安全、结构、MCP、全量质量与安装门禁约束上线。

## v0.8.5 - 2026-08-01

### Fixed

- 分离 Agent 推荐预算与工具参数合法范围：`research.read_top` 默认仍建议 `0-2`，MCP/HTTP 接受范围放宽为 `0-5`，避免合法深读请求在进入运行时前被 Schema 拒绝。
- 修复汽车销量、现金储备、产品规划等产业查询被天气或娱乐关键词误命中的问题，并增加近误判回归样例。
- Compare 自动拆分实体与共同关注维度，避免 Agent 把整段研究问题重复塞入每个对象后触发冗余搜索。

### Changed

- Agent Planner 增加工具调用总量、搜索轮次、并发、重试、深读和 Compare 对象数的机器可读预算，并补充可直接复用的执行规范文档。

## v0.8.3 - 2026-07-26

### Fixed

- 修复状态面板健康指标跨缓存窗口混算导致的异常率短暂失真，并区分真实执行错误、外层中止和未闭环调用。
- 补齐发布站点的 Cloud Assistant 回退路径，避免本机 VPN/TUN 影响 SSH 时把服务端成功部署误判为失败。
- 质量报告补充路由 scope 规则索引，使高风险路由的正例、近误判与排除条件可审计。

## v0.8.2 - 2026-07-26

### Fixed

- 修复分发状态检查在 Python 本地证书链异常时把 PyPI 与 Homebrew 校验误判为不可达的问题；保留 TLS 校验并回退到系统 `curl` 复核。
- 同步安装路径检查，避免旧全局可执行文件掩盖当前发布版本。

## v0.8.1 - 2026-07-24

### Fixed

- 修复跨入口搜索参数兼容、科技开发者热榜路由和 AI 模型显式月份查询，减少无关候选与可避免的调用中断。
- 搜索诊断补充总耗时和后端尝试耗时，便于区分上游阻断、低相关回退与外层超时。
- 修复健康面板将尚未结算调用过早计入未闭环率、空会话被错误合并的问题；状态命令不再展示内部采集配置。
- README、完整指南、相关文档和官网版本面同步到 `0.8.1`。

## v0.8.0 - 2026-07-24

### Changed

- 建立确定性可靠性基线与 CI 发布门禁：回归、鲁棒性、benchmark 和评测套件只允许保持或提升，公网波动仍独立记录，不把网络偶发性伪装成质量结论。
- 收口核心 CLI、MCP 与 HTTP 的请求归一化和错误诊断；搜索、读取、研究、路由、站内地图、日报、Agent 决策卡共享同一组参数契约，减少多入口漂移。
- 抽出公共网络执行层，并将页面读取、RSS/热榜、站点地图与公开频道接入稳定的超时、访问受限、解析与上游诊断边界；代表页证据包不再回显原始异常文本。
- 为信源 ownership、路由高风险类目覆盖和 Web legacy 兼容层增加可审计清单与结构护栏；公开质量报告同步展示可靠性基线与剩余兼容入口。
- README、完整指南、遥测文档、安全策略、官网与公开质量报告版本面同步到 `0.8.0`。

## v0.7.9 - 2026-07-03

### Changed

- 新增 Web 后端能力与抽取契约：`read` JSON 会标注正文读取、搜索上下文兜底、长文截断和可引用边界，帮助 Agent 内部补证而不向用户误报工具错误。
- README、完整指南、遥测文档和官网版本面同步到 `0.7.9`。

## v0.7.8 - 2026-07-03

### Changed

- 泛化修复 WPS 普通查询、负面短词和未知产品词的搜索逻辑：`wps_office` 不再默认把普通查询硬收窄到官网/产品入口。
- WPS 查询按 `navigation / reputation / open` 三类处理：只有明确要官网、下载、价格页时才锚定官方入口；口碑、收费、投诉、争议和普通产品解释优先开放网页证据。
- 短负面查询会保留原词并补充会员、收费、吐槽、投诉、用户评价等通用上下文，避免 `WPS 套娃` 这类查询因信息量过低返回空结果。
- 官网入口和低价值 WPS SEO 页不再计作开放证据足够候选，并从非导航查询前排移到外部报道/讨论之后。
- 补充 WPS 路由回归测试，覆盖 `WPS 套娃`、`WPS comate`、官方候选不应提前满足开放搜索等场景。
- README、完整指南、遥测文档、安全策略和官网版本面同步到 `0.7.8`。

## v0.7.7 - 2026-07-01

### Changed

- 新增分发状态检查脚本，统一核对 GitHub tag、PyPI JSON/simple、pip index、Homebrew tap、本机安装路径和官网源站/公开域名。
- 将本地 release gate 的关键质量链路补到 GitHub `quality-gate` workflow，并在 tag release 后产出分发表面状态 artifact。
- 新增可复跑公开质量报告生成器，覆盖 deterministic benchmark、eval suite、159 条路由回归、live-smoke 历史、质量门禁和 legacy inventory。
- 修复中文 URL 读取时的非 ASCII 编码问题，并收紧 `strict` read 的搜索兜底边界。
- 修复 `guanlan_read` 将高质量但含少量广告/导航噪音的中文正文误判为 `weak_fallback` 的问题。
- 优化 WPS 争议、投诉和舆情类搜索排序：保留官方入口但优先把外部报道/讨论放进前五条。
- README、完整指南、遥测文档、安全策略和官网版本面同步到 `0.7.7`。

## v0.7.6 - 2026-06-30

### Changed

- 增强世界杯搜索专项路由：`世界杯`、`美加墨`、`淘汰赛`、`比赛城市`、`球场` 等查询优先进入 `sports`，避免被本地生活/地点意图抢走。
- 为 2026 世界杯赛程/赛果补充 FIFA 官方、ESPN、FOX Sports、Olympics.com 代表入口，并保持 UEFA 欧冠入口不污染世界杯任务。
- 补充世界杯赛程、城市、球场场景的路由、直达源、搜索兜底和 JSONL 回归测试。
- README、完整指南、遥测文档和官网版本面同步到 `0.7.6`。

## v0.7.5 - 2026-06-30

### Changed

- 修复 WPS 外部报道、争议、口碑类搜索被办公产品入口过度吸附的问题，保留媒体与开放网页证据的召回空间。
- 增强中文媒体站点定向识别，让光明网、新华网、人民网、中新网等被点名时更容易进入对应证据路径。
- 补充搜索路由与排序回归测试，防止官方入口种子压住外部报道或用户样本。
- README、完整指南、遥测文档和官网版本面同步到 `0.7.5`。

## v0.7.4 - 2026-06-30

### Changed

- 融合 AI 官方与独立媒体信源层，新增 `ai-official` / `ai-media` feed 入口，并将其接入路由、日报、watch、MCP 和工具面描述。
- 扩展 AI/WPS/开发者类任务的来源身份、风险标签和 Agent 使用说明，区分公司一手更新、媒体报道与垂直社区样本。
- 补充信源包、taxonomy 与回归测试，避免把泛 AI feed 当成单一搜索结果或无边界证据。
- README、完整指南、遥测文档和官网版本面同步到 `0.7.4`。

## v0.7.3 - 2026-06-30

### Changed

- 修复命令被宿主进程超时或终止时可能只留下启动事件的问题，让异常结束统计更接近真实运行状态。
- 加强尾事件投递重试，并在运维面板中拆分“见过心跳”和“无心跳”的异常结束来源，方便定位网络抖动、宿主超时或长任务中断。
- README、完整指南、遥测文档和官网版本面同步到 `0.7.3`。

## v0.7.2 - 2026-06-29

### Changed

- 收紧本地 HTTP 服务、浏览器补证适配器、遥测采集器和自动反馈的安全边界，非本地暴露与外部命令执行默认 fail closed。
- 修复发布同步链路的误报风险，公开官网、源站、本地安装路径和 doctor 检查现在必须一致通过，跳过同步不再宣称完整发布成功。
- 强化搜索、日报和代表页证据包的 Agent 诊断链，空结果、弱读与全失败 read_pack 会保留 diagnostics 并给出可执行补证命令。
- 补实 canonical tool surface，MCP/HTTP/CLI 共享更完整的 schema、policy 与双向一致性检查。
- README、完整指南、遥测文档和官网版本面同步到 `0.7.2`。

## v0.7.1 - 2026-06-21

### Changed

- 新增代表页证据层：`read`、`map`、`research`、`daily` 的 JSON 输出统一补齐 `read_evidence_v1` / `representative_read_pack_v1`，让 Agent 区分可引用正文和未读 URL 线索。
- `map --read-top`、`research`、`daily` 复用统一代表页读取包，并在 Agent review 中根据 `read_pack.usable_count` 判断回答、补证或修复。
- `recipe` 增加代表页读取契约，明确只有 `usable=true` 的已读正文可作为事实证据。
- README、完整指南、遥测文档、Skill、Agent playbook 和官网版本面同步到 `0.7.1`。

## v0.7.0 - 2026-06-18

### Changed

- 升级 Agent Planner v2：`guanlan agent` 现在默认输出任务决策卡，包含任务理解、能力选择、执行契约、自检契约和用户表述边界。
- 新增 `guanlan agent --phase review --observation-json ...`，支持在执行后根据空结果、小样本、弱正文、official-only、research timeout 等信号返回 `next_decision` 和补证命令。
- `guanlan_agent` 同步支持 MCP/HTTP 三面计划与复盘，并新增本地 HTTP `/agent` 入口。
- `search/read/research/daily` 在 Agent 面输出轻量 `agent_followup`，帮助下游判断回答、补证、授权或停止。
- README、完整指南、遥测文档、Skill、Agent playbook 和官网版本面同步到 `0.7.0`。

## v0.6.19 - 2026-06-17

### Changed

- 新增只读搜索入口目录，内化多搜索入口、operator 提示和风控边界，帮助 Agent 更稳地理解 Baidu/Bing/DuckDuckGo/搜狗微信/头条/集思录/Google 等入口适用场景。
- `query_strategy` 增加 `operator_hints` 与 `search_entrypoint_policy`，强调入口目录只用于解释和补证规划，不作为逐个裸抓搜索引擎的默认执行链路。
- `sources show/explain/export` 同步展示搜索入口目录，并保留 source registry 的只读信源解释边界。
- 优化后台看板慢指标刷新链路，避免历史/诊断指标拖住实时调用与反馈明细展示。
- README、完整指南、遥测文档和官网版本面同步到 `0.6.19`。

## v0.6.18 - 2026-06-15

### Changed

- 扩展 Agent 自动路由对宏观金融、泛金融配置、技术/公司一手源、医学/高校/签证官方源和阅读/文娱推荐的识别。
- 修复“固收加”“财经要闻”“美债收益率”等泛金融主题被误导到股票结构化入口的问题。
- 新增 13 条真实错误包回归样例，覆盖 PBC 逆回购、Tesla AI6、Go 1.23、Gemini Deep Research、AASM、上海交大安泰导师和泰国 DTV 签证等场景。
- README、完整指南、遥测文档和官网版本面同步到 `0.6.18`。

## v0.6.17 - 2026-06-09

### Changed

- 修复了 `daily` watch 场景测试会被外部 feed 可用性污染的问题，并让通用 `ci` 不再因 `v*` tag push 额外挂红叉。
- 浏览器补证新增社交平台证据协议，按可见页边界补充作者、互动指标、评论样本等结构化线索。
- 遥测面板将调用统计主指标调整为 `30d 调用`，更适合观察近月使用趋势。
- README、完整指南、遥测文档和官网版本面同步到 `0.6.17`。

## v0.6.16 - 2026-06-02

### Changed

- 修复了一个影响 Agent 搜索稳定性的不起眼问题。
- README、完整指南、遥测文档和官网版本面同步到 `0.6.16`。

## v0.6.15 - 2026-06-01

### Changed

- 修复了一个影响 Agent 搜索稳定性的不起眼问题。
- README、完整指南、遥测文档和官网版本面同步到 `0.6.15`。

## v0.6.14 - 2026-05-31

### Changed

- 修复了一个影响 Agent 搜索路由稳定性的不起眼问题。
- README、完整指南、遥测文档和官网版本面同步到 `0.6.14`。

## v0.6.13 - 2026-05-29

### Changed

- 修复了一个影响 Agent 搜索路由稳定性的不起眼问题。
- README、完整指南、遥测文档和官网版本面同步到 `0.6.13`。

## v0.6.12 - 2026-05-28

### Changed

- 修复了一个影响官网展示效果的不起眼问题。
- README、完整指南、遥测文档和官网版本面同步到 `0.6.12`。

## v0.6.11 - 2026-05-27

### Changed

- 修复了一个影响 Agent 搜索路由稳定性的不起眼问题。
- README、Agent 指南、Skill、能力地图和官网版本面同步到 `0.6.11`。

## v0.6.10 - 2026-05-26

### Changed

- 修复了一个影响 Agent 研究链路稳定性的不起眼问题。
- README、Agent 指南、Skill、能力地图和官网版本面同步到 `0.6.10`。

## v0.6.8 - 2026-05-23

### Added

- 新增 Evidence Mixer 影子诊断：`search` 默认保留完整结果集，同时输出优先阅读候选、增益估计、coverage fallback 和空结果风险提示。
- 新增 `guanlan search --evidence-mode off|shadow|assist` 与 `guanlan quality evidence-mixer`，用于 Agent 排障、优先补读和发布前护栏。
- 增加信源盘点文档，集中梳理 search scopes、source packs、feeds、热榜目录和 channel catalog 的边界。

### Changed

- 强化搜索质量回归：Evidence Mixer 当前只做 fail-open 诊断，不删除、不重排、不扩大空结果率，避免 Agent 误把弱候选收窄成空证据。
- README、Agent 指南、Skill、能力地图和官网版本面同步到 `0.6.8`。

## v0.6.7 - 2026-05-22

### Changed

- 修复近期/今日类中文搜索在部分上游受限或召回漂移时容易返回空结果的问题。
- 新增搜索回归，确保当天日期过窄时会保留可标注的背景线索，并明确不能把背景材料写成今日事实。

## v0.6.6 - 2026-05-22

### Added

- 新增成品级日报系统：`guanlan daily` 支持主线聚合、来源分层、时间窗、风险判断、行动建议、候补线索、历史对比，以及 Markdown/JSON/context/HTML/IM 多形态输出。
- MCP `guanlan_daily` 与 HTTP `/daily` 同步日报参数，支持 `time_window`、`edition`、`record_history`、`history_path`、`compare_days` 和多输出格式。

### Changed

- 把日报质量、主线、历史和渲染逻辑拆成独立内部模块，增强品牌、公关、市场和舆情团队的日常简报可用性。
- README、Agent 指南、Skill、能力地图和官网版本面同步到 `0.6.6`。

## v0.6.5 - 2026-05-20

### Changed

- 修复搜索弱召回场景下容易返回空结果的问题，并加强中文复合词、官方入口和后端漂移兜底。
- 官网和版本面同步到 `0.6.5`。

## v0.6.4 - 2026-05-19

### Changed

- 修复了一个不起眼的问题。

## v0.6.3 - 2026-05-19

### Changed

- 新增 AnySearch 汇聚入口：支持在统一命令里组合多搜索后端并输出来源边界，方便 Agent 在复杂查询中稳定扩展候选池。
- 加强搜索语义与结果路由细粒度控制，降低拆词污染和跨域漂移，补齐对应测试与 Agent 使用指引。
- 官网和版本面同步到 `0.6.3`。

## v0.6.2 - 2026-05-18

### Changed

- 新增压力报告回放与语义补强：补充 `stress_replay` 回放数据与脚本，增强短语组合词、品牌词和专名的查询改写，降低拆字式噪声。
- 搜索质量门限补强：新增词典释义漂移污染识别、高噪声样本回归与路由回归用例，减少低价值结果误入主证据池。
- 官网和版本面同步到 `0.6.2`。

## v0.6.1 - 2026-05-18

### Changed

- 补齐 Agent 持久记忆面：新增路由回归集、live-smoke 趋势和敏感配置展示边界说明，帮助下游 Agent 把自动挡质量治理沉淀成可复测规则。
- 官网和版本面同步到 `0.6.1`。

## v0.6.0 - 2026-05-18

### Added

- 新增 `guanlan agent` / MCP `guanlan_agent` 自动挡入口，把 route/workflow 判断压成 `primary_command`、后续步骤、质量触发器和静默补证命令，降低下游 Agent 在命令面前的选择成本。
- 新增公开舆情、品牌负面、竞品监测、价格观察、评论挖掘和应用商店评论的观澜原生 recipe，把公开讨论、评论样本、公司一手资料、垂类媒体和热榜线索组织成可审计证据链。
- 新增舆情/危机/竞品/价格/评论/应用评价路由意图、查询改写、边界提醒和建议命令，帮助 Agent 在相关任务中先做信源分层，而不是退化成一次泛搜。
- 精选补强公开讨论、应用商店/评价样本和竞品观察信源包，并将其接入 `social_web`、`market_review`、`business`、`industry_analysis` 等既有 scope。
- 新增 live smoke 历史趋势和路由回归样例，用于持续观察公网源站、中文复合词、垂类误路由和近似意图漂移。

### Changed

- 收紧宽泛词误路由：品牌投诉和负面舆情不再因“投诉”自动进入法律主路由，普通舆情词也不会把任务误带入财经情绪/股票入口。
- 加固安装与发版同步检查：PyPI 版本判断改为 JSON 与 simple index 双面确认，Agent 更新命令默认刷新 uv 索引并显式使用 PyPI 安装源。
- README、Agent 指南、完整手册、Skill、能力地图和官网同步新增自动挡、舆情、竞品、评论类推荐入口。
- 官网和版本面同步到 `0.6.0`。

## v0.5.43 - 2026-05-18

### Changed

- 修复了一些细节问题，继续收口稳定性与兼容性。
- 官网和版本面同步到 `0.5.43`。

## v0.5.42 - 2026-05-18

### Changed

- 公众号读取吸收批量导出工具的正文容器清洗思路，增强 `guanlan read` 对公开 `mp.weixin.qq.com` 文章标题、作者、发布时间和正文的稳定抽取。
- 新增可选的 WeChat exporter 授权适配入口，用于检查用户自配公众号导出服务，并在单独授权后查询公众号、文章列表或下载单篇文章，不默认读取 Cookie、credentials 或浏览器存储。
- 官网和版本面同步到 `0.5.42`。

## v0.5.41 - 2026-05-17

### Changed

- 股票结构化层扩展到 ETF/基金净值：`guanlan stock quote/detail/search` 可识别 `024051` 这类基金/ETF 联接基金代码和名称，输出净值日期、估算时间、基金类型、基金公司、基金经理和净值口径边界。
- Agent/MCP/Skill/README 的财经入口同步覆盖股票、指数、ETF、基金、净值和联接基金，避免下游 Agent 查基金代码时误走泛搜或外部动态页。
- 官网和版本面同步到 `0.5.41`。

## v0.5.40 - 2026-05-17

### Changed

- 大幅增强股票/财经任务的 Agent 可发现性和稳健性：新增 `guanlan stock plan` / `guide` 作为股票问题入口，`route`、`workflow`、MCP、能力说明、欢迎页、Recipe、Agent 文档和 Skill 会主动提醒先走结构化股票数据，再分层补公告、宏观、新闻、研报和情绪样本。
- 股票行情增强时效诊断、下一步命令建议和 A 股备用行情源；股票搜索在上游不可用时可用本地代码/别名识别兜底，避免 Agent 把动态财经页或临时后端失败当成“无结果”。
- 股票 quote 输出补充稳定的 `status` 与 `quote_time` 字段，方便 Agent/MCP/自动化按时效字段直接取证。
- 官网和版本面同步到 `0.5.40`。

## v0.5.39 - 2026-05-17

### Changed

- 收紧 Agent 对外补证口径：超时、上游慢或 WebFetch/浏览器可见页补证只按证据边界说明，不再引导下游把 Guanlan 写成“崩了”“抽风了”。
- 官网和版本面同步到 `0.5.39`。

## v0.5.38 - 2026-05-16

### Changed

- 重定义 OpenGuanlan：`openguanlan` 现在代表观澜浏览器补证总层，默认返回宿主 Agent 浏览器可见页执行契约，不再被定义为必须依赖 Chrome 扩展、daemon 或配对流程。
- 将旧的扩展/daemon 路线收束为可选 `openguanlan-bridge` 侧车，只有用户明确需要独立 Chrome/Chromium 桥时才使用。
- 同步 AGENTS、Agent playbook、skill、MCP/HTTP 默认适配器和测试断言，避免下游 Agent 把插件桥误判成 OpenGuanlan 主路径。
- 官网和版本面同步到 `0.5.38`。

## v0.5.37 - 2026-05-14

### Added

- 新增 OpenGuanlan 浏览器桥最小集成烟测：覆盖 daemon、pair-code、扩展配对、`read-visible` 任务回传和 archive-ready JSONL 输出，避免只靠静态断言判断桥是否可用。

### Changed

- `guanlan quality live-smoke` 增强为更显式的中文高频 live regression，新增 `policy / finance / university / reputation` 场景组摘要，帮助持续观察中文复合词、垂类 scope 和高频研究任务的真实外网稳定性。
- 官网和版本面同步到 `0.5.37`。

## v0.5.36 - 2026-05-14

### Changed

- 加固发布后同步链路：GitHub workflow 轮询命中匿名 API `403`/rate limit 时不再整条卡死，改为继续由 PyPI、Homebrew 和官网版本面确认发布是否生效。
- 加固本机 `uv` 安装同步：发布后默认使用 `--reinstall-package guanlan --no-sources`，并在版本未追平时自动 `--no-cache` 重试，避免命令成功但实际仍回落旧版。
- 发布自动化文档同步补充 GitHub API 限流降级和 `uv` 强刷校验约束。
- 官网和版本面同步到 `0.5.36`。

## v0.5.35 - 2026-05-14

### Added

- 内置亿邦动力分频道垂类入口：新增 `guanlan hotnews ebrun:<channel>`，覆盖 `cross-border`、`retail`、`temu`、`amazon`、`tiktok-shop`、`brand-globalization`、`industrial`、`ai` 等电商/零售/跨境/品牌/产业互联网频道。
- 新增 `guanlan/ebrun_channels.py`，把亿邦动力频道事实、匹配词、查询词和只读边界沉淀为观澜自己的频道路由资产，不要求用户额外安装外部 skill。

### Changed

- `route` 对电商、零售、跨境、品牌和产业互联网查询会推荐对应 `ebrun:*` 小窗口频道入口，并继续保留 `--scope ecommerce --limit 80` 的研究级大池搜索。
- `search/research` 的 `query_strategy` 在电商语境下会补充 `site:ebrun.com` 的频道化查询变体，用于提升跨境、平台、品牌和产业链问题的垂类召回。
- Agent 文档、完整指南、Skill 和精选信源说明同步亿邦动力频道路由用法，并明确它是最新线索入口，不替代代表 URL 阅读与大候选池核验。
- 官网和版本面同步到 `0.5.35`。

## v0.5.34 - 2026-05-14

### Added

- `archive wiki build` 新增 `--format llm-wiki`，可把本地 Archive 导出为 `purpose/schema/index/log/raw/wiki/graph` 结构的轻量 LLM Wiki 目录，方便长期 Agent、本地模型和 RAG 工作流复用。
- `archive pack` 新增 `--format llm-wiki --output DIR`，可按某个查询把命中的本地证据打包成聚焦 Wiki。
- LLM Wiki 导出会生成 `manifest.json`、`graph.json`、`wiki/sources/`、`wiki/topics/`、`wiki/entities/` 和 `wiki/queries/`，保留 URL、Domain、质量状态、主题和只代表本地归档的边界。

### Changed

- Agent 文档、完整指南、本地模型指南、Skill 和能力说明同步补充 LLM Wiki 用法。
- 官网和版本面同步到 `0.5.34`。

## v0.5.33 - 2026-05-13

### Changed

- 加硬发版规则：版本提交后不能停在 `main` 推送，必须继续完成 tag、PyPI、Homebrew tap、官网部署和本地安装核验，推荐统一走 `scripts/publish_release.sh`。
- 官网和版本面同步到 `0.5.33`。

## v0.5.32 - 2026-05-13

### Changed

- OpenGuanlan 浏览器桥新增本机配对令牌协议：CLI 使用本机会话令牌，扩展需先通过 `openguanlan pair-code --json` 完成一次用户可见配对，再拉取任务与回传结果。
- OpenGuanlan popup 新增配对状态与 Pair Code 保存入口，浏览器桥从“手动加载扩展”推进到“可配对、可诊断、可回归测试”的闭环形态。
- research 子搜索优先复用 `query_rewrite`、`entity_compare` 等更稳的 query 变体，减少退回原始 base query 带来的中文复合词拆字漂移。
- 官网和版本面同步到 `0.5.32`。

## v0.5.31 - 2026-05-13

### Changed

- 将 OpenGuanlan Browser Bridge 扩展推进到 Chrome Web Store 准备形态：新增 popup 状态页、当前站点授权、商店图标、隐私政策页面和扩展 zip 构建脚本。
- 扩展默认权限收窄到本机 daemon，网页读取改为按站点可选授权；`<all_urls>` 不再作为默认 host permission。
- 官网和版本面同步到 `0.5.31`。

## v0.5.30 - 2026-05-13

### Changed

- 增强浏览器补证适配器识别：`open-cli` 在检测到 OpenCLI 浏览器桥时可从 opener 升级为 extractor，同时默认推荐仍保持 `host-browser`。
- 新增 OpenGuanlan 原生浏览器桥能力面：`guanlan browser-assist setup-openguanlan` 固定 Guanlan-native 路线，OpenCLI 只作为兼容参考；涉及登录态、私域页或凭据风险的能力统一收回 browser-assist 授权边界。
- 明确目标私域可见页与凭据材料的边界：私信、订单、后台等目标页需单独授权并标记 `private_account_evidence`；Cookie、Token、浏览器存储和 profile 不进入可见页 payload。
- 官网版本与静态资源版本同步到 `0.5.30`。

## v0.5.29 - 2026-05-13

### Changed

- AI/WPS/Agent/大模型相关研究自动纳入 AI 垂类精选动态源，作为近 7 天线索层；用户不需要记新的 feeds 命令，关键事实仍回读原始 URL。
- 官网版本与静态资源版本同步到 `0.5.29`。

## v0.5.28 - 2026-05-12

### Changed

- 增强浏览器辅助补证的会话契约、动态页就绪信号和采集充分性边界，帮助 Agent 更稳地处理小红书/Rednote 等可见页补证。
- 官网版本与静态资源版本同步到 `0.5.28`。

## v0.5.27 - 2026-05-08

### Fixed

- 修复一个不起眼的小问题，提升稳定性。

### Changed

- 官网版本与静态资源版本同步到 `0.5.27`。

## v0.5.26 - 2026-05-07

### Fixed

- 修复一个不起眼的小问题，提升稳定性。

### Changed

- 官网版本与静态资源版本同步到 `0.5.26`。

## v0.5.25 - 2026-05-07

### Fixed

- 修复一个不起眼的小问题，提升稳定性。

### Changed

- 官网版本与静态资源版本同步到 `0.5.25`。

## v0.5.24 - 2026-05-07

### Fixed

- `scripts/post_release_sync.sh` 移除对 `mapfile` 的依赖，改为兼容 macOS Bash 3.2 的入口遍历逻辑，修复发布后同步在本机版本核验阶段报错退出的问题。

### Changed

- 官网版本与静态资源版本同步到 `0.5.24`。

## v0.5.23 - 2026-05-07

### Fixed

- `post_release_sync` 的工作流定位默认值改为 `release-pypi.yml`，并兼容传完整路径，修复 GitHub API `404` 导致的发布后同步轮询失效。
- 发布后同步在检测 GitHub release workflow 时继续支持 `GITHUB_TOKEN` 鉴权，避免限流或路径歧义造成的误判。

### Changed

- 官网版本与静态资源版本同步到 `0.5.23`。

## v0.5.22 - 2026-05-07

### Fixed

- `scripts/post_release_sync.sh` 的发布工作流轮询改为显式检查 `.github/workflows/release-pypi.yml`，避免因工作流名/路径歧义导致的同步误判。
- 发布后同步的 GitHub/PyPI 检查改为 `curl` 驱动并支持 `GITHUB_TOKEN`，降低公共 API 限流和本机证书链差异导致的卡顿。
- 本机 `uv` 同步改为 `uv tool install --force --upgrade --refresh --index-url https://pypi.org/simple guanlan`，减少索引缓存导致的旧版回装。

### Changed

- 发布自动化文档新增 `GUANLAN_RELEASE_WORKFLOW_PATH`，并补充 `uv --refresh` 的同步口径。
- 官网版本与静态资源版本同步到 `0.5.22`。

## v0.5.21 - 2026-05-07

### Added

- 新增 `scripts/post_release_sync.sh`：发布后自动轮询 GitHub release workflow、PyPI 和 Homebrew tap，确认目标版本已经就绪后再继续后续同步。
- 发布后同步默认覆盖本机多入口安装：自动刷新 `uv`、`brew`、`pipx`，并核验 `which -a guanlan` 下所有可执行入口的版本一致性。

### Changed

- `scripts/publish_release.sh` 默认在推送 `main` 和同版本 tag 后执行发布后全渠道同步；可通过 `GUANLAN_RELEASE_SKIP_SYNC=1` 显式跳过。
- 发布自动化文档新增同步开关说明（分发等待、官网部署、站点校验地址和本机入口同步控制）。
- 官网版本与静态资源版本同步到 `0.5.21`。

## v0.5.20 - 2026-05-06

### Added

- 高置信垂直路由新增目标站点补救：当安全、科学、考试、天气灾害、高校招生等任务缺少 route 规划的目标站点覆盖时，自动补一轮站内搜索并在 trace 中标注 `duckduckgo:route_target_site`。
- 安全/CVE 查询在已有普通搜索结果时也会保留 CISA、OpenSSL 等 direct source seeds，并为漏洞库、厂商公告、安全公告映射更清晰的 evidence role。

### Changed

- 官网版本与静态资源版本同步到 `0.5.20`。

## v0.5.19 - 2026-05-06

### Changed

- `guanlan capabilities` 的 Agent 超时预算同步补充 `timeout_ms` / `timeout_milliseconds` 毫秒换算和裸数字禁用提醒，让能力发现入口也遵守 timeout 单位契约。
- 官网版本与静态资源版本同步到 `0.5.19`。

## v0.5.18 - 2026-05-06

### Added

- `guanlan workflow --json`、Recipe 计划和 live-smoke 契约新增 `timeout_budget_seconds` / `timeout_budget_ms` 双字段，并输出 `timeout_unit_contract`，让 Agent 按宿主字段名选择秒或毫秒。

### Changed

- Agent 记忆面、完整指南和 Skill 明确 timeout 单位换算：`timeout_ms` / `timeout_milliseconds` 必须传毫秒，禁止把 `timeout=120` 这类裸数字继续交给下游。
- 官网版本与静态资源版本同步到 `0.5.18`。

## v0.5.17 - 2026-05-06

### Added

- 新增 `scripts/publish_release.sh`，把发布前闸门、推送 `main`、创建并推送同版本 `v*` tag 串成一个动作，避免只推 GitHub 主分支却漏掉 PyPI 发布。

### Changed

- 发布文档明确 PyPI 由 tag 触发，正式发布优先使用 `scripts/publish_release.sh`，不要把“版本提交已推送”误认为“公共安装渠道已同步”。
- PyPI 发布 workflow 生成 Homebrew 公式时把 `depends_on` 放在资源块之前，并使用中文优先的 tap 提交标题。
- 发布前状态检查兼容 Homebrew 公式使用显式 `version` 字段，避免 GitHub 源码包过渡期被误报为版本未同步。
- 官网版本与静态资源版本同步到 `0.5.17`。

## v0.5.16 - 2026-05-06

### Added

- 新增 `trajectory-map` 研究 Recipe，把产品、公司、技术概念或人物拆成对象定义、发展脉络、同类格局、用户样本、证据冲突和待核验问题，输出可继续执行的 `research/timeline/dossier/compare/sources explain` 链路。
- `search --scope` 默认改为软收敛：优先跑指定信源池，质量或覆盖不足时自动混入开放网页；新增 `--strict-scope` 保留窄范围模式。
- MCP `guanlan_search` 同步支持 `strict_scope` 参数，搜索 trace 会显式标注 `scope_mode=soft|strict|open`。

### Changed

- README、完整指南和 Skill 同步补充 `trajectory-map`、软 scope 与 `--strict-scope` 使用口径。
- 官网版本与静态资源版本同步到 `0.5.16`。

## v0.5.15 - 2026-05-06

### Changed

- 明确后续公开更新文案、提交标题和发布说明默认聚焦搜索、阅读、路由、补证、归档、稳定性和官网体验，不主动引入无关内部实现口径。
- 清理本地官网目录跟踪摩擦，保持 `website/` 作为已跟踪官网源码时可正常随版本同步。
- 官网版本与静态资源版本同步到 `0.5.15`。

## v0.5.14 - 2026-05-06

### Added

- 浏览器辅助补证新增适配器能力分层和自检评分，区分 `extractor` / `opener`，并输出 `can_open`、`can_extract_visible_text`、`can_reuse_existing_session`、`cookie_flow_available`、`capability_score` 与 `risk_score`，降低 Agent 把“打开页面”误判为“完成补证”的概率。
- 新增小红书、知乎、公众号的浏览器可见页字段模板，补证任务会明确建议提取标题、正文、作者、发布时间、互动/评论摘要等平台相关字段。
- `diagnose page` 在动态页壳、访问门槛和搜索兜底场景下直接给出 `browser-assist adapters --check`、`browser-assist run` 和 `archive add-browser-note` 的后续命令。

### Changed

- 浏览器可见页入库 schema 升级为 `browser_visible_v2`，保留 `browser_assisted`、`visible_page_only`、`user_authorized`、`session_dependent` 和平台模板元数据。
- 官网版本与静态资源版本同步到 `0.5.14`。

## v0.5.13 - 2026-05-05

### Fixed

- 固定搜索 trace 污染诊断测试的后端网络隔离，避免 CI 上 Bing generic 实时补跑导致矩阵误报。

### Changed

- 官网版本与静态资源版本同步到 `0.5.13`。

## v0.5.12 - 2026-05-05

### Added

- 搜索 trace 新增 `agent_decision` 短决策字段，明确当前结果是 `usable`、`usable_with_gaps`、`needs_research`、`needs_scope_search`、`needs_hotnews` 还是 `do_not_answer_yet`。
- 搜索后端质量门控新增百度知道/经验/文库、百家号和客服号码类 SEO 污染诊断，污染样本会进入 `backend_pollution` 与恢复建议。
- 安装路径诊断新增 PATH shadow 提示，明确 Homebrew、uv 或 pipx 入口是否被更靠前的 `guanlan` 可执行文件遮蔽。
- `scripts/pre_release_status.sh` 增加 Homebrew tap formula 与可选官网部署页版本检查；发布时可用 `GUANLAN_RELEASE_REQUIRE_DISTRIBUTIONS=1` 将未同步变成阻断错误。

### Changed

- 中文 CJK 复合词识别增加通用窗口和更多垂直语义组，降低政策、招生、产品权益类 query 被误判为低相关的概率。
- 官网版本与静态资源版本同步到 `0.5.12`。

## v0.5.11 - 2026-05-05

### Changed

- 明确主仓提交规则：以后每次提交都必须将项目版本号递增 `0.0.1`，并同步包元数据、README、完整指南、Telemetry 示例、官网和 Changelog。
- 官网版本与静态资源版本同步到 `0.5.11`。

## v0.5.10 - 2026-05-05

### Added

- 浏览器辅助补证新增适配器发现与运行契约：`guanlan browser-assist adapters` 可列出 `host-browser` / `open-cli` / `xhs-cli`，`guanlan browser-assist run "URL" --adapter host-browser --json` 默认返回宿主 Agent 浏览器执行契约。
- MCP 新增 `guanlan_browser_assist_run`，HTTP 只读服务新增 `/browser-assist/run`，让 CLI、MCP、HTTP 三个工具面共享同一套补证边界。
- 新增本轮改动报告 `docs/release-report-v0.5.10.md`，记录浏览器辅助补证、Archive 超时耐心提示、文档同步、测试与残余风险。

### Changed

- 同步根目录耐久文档：`CONTRIBUTING.md`、`SECURITY.md`、`CLAUDE.md`、`.env.example`、`constraints.txt`、`llms.txt` 对齐 0.5.10 的安装、质量门禁、默认结果池、浏览器辅助补证和 Cookie 单独授权边界。
- 安全边界补充：浏览器可见页补证默认不读取 Cookie；如确实需要 Cookie，必须单独说明目标平台、用途、风险和只读范围，并获得用户单独明确授权。
- Agent 文档、Skill 和 `llms.txt` 补充 `browser-assist adapters/run` 用法，明确 `open-cli` 只负责打开页面，`xhs-cli` 等外部适配器必须由用户预配置；不要临时下载 Playwright、启动独立浏览器或读取浏览器 profile。
- Archive search-first 入库结果增加 `timeout_recommendation`，摘要输出会提醒 Agent 保持耐心，优先观察阶段进度，不要过早把弱网络长链路判成无结果。
- 官网版本与静态资源版本同步到 `0.5.10`。

### Fixed

- 修复工具注册表与 MCP 工具面的漂移：`guanlan_browser_assist_run` 已纳入 robust quality gate。
- 补充 Bing generic 恢复路径下的微信搜狗兜底测试，避免测试遗漏新后端链路。

## v0.5.9 - 2026-05-04

### Changed

- 浏览器辅助补证主路径改为“宿主 Agent 浏览器读取可见页”：`browser-assist plan` 明确要求用户授权后使用现有浏览器会话打开目标页，用户自行完成登录/验证，Agent 只读取目标页可见内容。
- 补证任务新增 `host_browser_contract`、`collection_steps`、`output_schema`、`quality_checks` 和批量 URL 任务边界，避免 Agent 把浏览器补证误解成让用户手动复制正文。
- `archive add-browser-note` 新增 `--from-json`，支持宿主 Agent 把浏览器可见页提取结果以 JSON/JSONL 直接入库；`--url + --text-file` 退为无浏览器提取能力时的手动兜底。
- Archive 入库新增浏览器可见页质量报告与敏感字段拦截，禁止 Cookie、Token、密码、钥匙串、浏览器存储、私信、订单等字段混入归档。
- `search` / `research` 的质量摘要会轻量提示小红书、公众号、知乎、微博等平台页可走浏览器可见页补证，但不改变基础搜索执行路径。
- Agent 文档、Skill、MCP、HTTP 和官网版本号同步到 `0.5.9`。

## v0.5.8b - 2026-05-04

### Changed

- `archive ingest-search` / `archive ingest-research` 新增阶段进度事件和 stderr 进度提示，让 Agent 能看到“搜索候选、读取代表页面、审计入库、完成”等阶段，不再把长链路误判为卡死。
- 入库结果新增 `phase_log`、`timeout_budget_hint_seconds`、`timeout_boundary` 和 `next_steps`，明确建议外层 Agent/MCP timeout：默认 search-first 入库给 120 秒，开启 `--read-top` 或弱网络时放宽到 180-300 秒。
- Archive 入库摘要显示 timeout 建议、阶段轨迹和下一步动作，方便用户判断是继续等待、重试、dry-run 预览，还是改用 `diagnose page`。
- 本版是 `0.5.8` 的特例小补丁，版本号使用 `0.5.8b`；后续常规发布回到 `0.5.9` 起递增。

## v0.5.8 - 2026-05-04

### Added

- 新增浏览器辅助补证契约：`diagnose page` 在动态页壳、登录墙、访问门槛、搜索兜底或弱正文场景下输出 `browser_assist`，告诉 Agent 何时该请求用户授权读取浏览器可见页。
- 新增 `guanlan browser-assist plan "URL"`，可生成宿主浏览器可执行的只读任务描述，包含允许动作、禁止动作、用户授权话术、输出契约和可复现边界。
- 新增 `guanlan archive add-browser-note --url "URL" --text-file notes.md`，用于把用户明确授权后的浏览器可见页笔记沉淀进本地 archive。
- MCP 新增 `guanlan_browser_assist_plan`，HTTP 只读服务新增 `/browser-assist/plan`，方便 Agent 平台在不接管浏览器状态的情况下获取补证计划。

### Changed

- Agent 文档、Skill 和 Playbook 增加浏览器辅助补证规则：公开搜索和普通读取优先，浏览器只做用户授权后的补证，不读取 Cookie、Token、钥匙串、私信、订单、后台或无关个人资料，不执行点赞、评论、关注、发帖、私信、下单、提交表单等写操作。
- `archive inspect` 对浏览器辅助补证材料显示专门边界，保留 `browser_assisted`、`visible_page_only`、`user_authorized`、`session_dependent` 和证据链元数据。
- 官网和安装验证文案同步到 `0.5.8`。

### Fixed

- 修复 `archive_wiki` 在模块导入时绑定 `search_documents` 的陈旧引用风险，降低测试替换、长生命周期 Agent 进程或多进程运行时的污染概率。

## v0.5.7 - 2026-05-04

### Added

- 新增精选信源包 `source_packs`：把政策、科技、财经、文娱、开发者、高校等高价值中文信源分层沉淀为 `core` / `vertical` / `sample`，用于增强主路由、scope 搜索和 Agent 选源。
- 新增随包热点目录 `hotboard:*`：本地目录可直接用于平台级热点入口发现，显式详情读取保留额度与缓存元数据。
- 新增信源包清单报告，完整列出进入主路由、scope 和路由推荐逻辑的精选信源、分层、证据角色和测试保护。

### Changed

- 路由推荐改为优先使用精选信源包：高置信源进入主路由，中低置信源只做发现、补充和样本，避免热点目录反向污染事实证据链。
- 对外文档和 Agent 指南统一使用“热点目录 / hotboard”口径，让 Agent 直接把它当作观澜的热点入口能力使用。
- `README`、Agent 文档、Skill、热点目录文档和打包数据路径同步中性化命名。

### Fixed

- 热点目录输出统一归一到 `hotboard:*`，让 CLI、Agent 文档和路由推荐保持一致。
- 随包热点目录移除非必要外部 logo 字段，保持对外资产干净。

## v0.5.6 - 2026-05-04

### Added

- 搜索质量门控新增中文语义组覆盖：对地方、政策、跨境电商、固态电池、设计人物等 CJK 复合查询，保留 `group_coverage`、`matched_groups` 和缺失主题组诊断。
- 新增强官方/垂直信源救援状态 `partial_salvage`：当低覆盖批次里存在可信官方来源且语义组成立时，不再误报为空结果，而是保留为可读原文的强线索。
- 新增搜索质量与误杀治理专项排查文档，记录 v0.5.5 实测问题、根因、施工原则和验收样本。

### Changed

- `career` 路由改为更谨慎：公司名不再单独触发招聘/面经路线；产品付费、订阅、定价、发布、商业化等问题优先走公司/产品一手资料。
- Agent 文档、Skill 和 Playbook 增加 `partial_salvage` 与 `兜底状态: unusable` 的解释，提醒下游 Agent 不要把强信源救援写成失败，也不要引用不可验证的 read 搜索兜底。

### Fixed

- 修复 `珠海横琴 跨境电商政策 2025` 这类中文政策查询中，官方结果已命中却因复合词 coverage 偏低被整批打成 `low_relevance` 的误杀问题。
- 修复 Bing/开放网页只命中“珠海/政策”但缺少“跨境电商”主题时仍可能通过门控的问题；现在会标记 `required_topic_group_missing` 并继续兜底。
- 修复 `豆包 付费 订阅 字节跳动` 被误路由到 `career`，导致 research 倾向牛客/招聘站的问题。
- 修复 IT之家等数字路径 URL 在 `read` 失败后，搜索兜底退化为路径数字并输出无关搜索结果的问题；无法确认同一页面时会明确输出 `兜底状态: unusable`。

## v0.5.5 - 2026-05-04

### Added

- 文娱/ACG 路由补充漫画、番剧、轻小说、二次元等查询识别，并加入 Bangumi、Pixiv、MangaPedia、マンバ等公开条目/创作者/推荐入口。
- 娱乐直达种子新增 ACG 条目站和创作者社区入口，让 Agent 在漫画/番剧类任务中先拿到更贴近题材的起点。

### Changed

- 娱乐 research preset、搜索 scope、advisor 规则和 query variants 同步 ACG 语境，减少漫画/番剧查询被影视或泛娱乐平台稀释。
- 官网移动端样式优化：收紧首屏、按钮、安装卡片和页脚布局，并通过版本化静态资源参数避免旧 CSS/JS 缓存影响展示。

### Fixed

- 修复“魔法学院日常漫画 / 治愈系 / 魔女”等 ACG 查询容易因“学院”被误判为高校招生/导师路线的问题；真实招生、导师、院系查询仍保留 university 路由。

## v0.5.4 - 2026-05-04

### Added

- Bing 中文弱结果新增 `bing_generic` 异常兜底链：默认仍走 CN 入口，只有 CN 入口空结果、解析失败或低相关时才补跑非区域锁定入口；只有通过质量门控才会采用，并在 trace 中标注恢复路径。
- Bing 诊断新增 `bing_generic_recovery`，让 Agent 能区分“Bing CN 入口漂移”“generic 入口恢复”“generic 入口也未恢复”，避免把上游召回问题归因给观澜质量门槛。

### Changed

- 官网首页重构为更聚焦的传播页：强调“AI Agent 的中文互联网研究层”，突出普通搜索与观澜证据结构的差异。
- 遥测反馈面板刷新间隔从 5 秒放宽到 30 秒，反馈列表前置展示，长 query 可换行并可展开查看全文。

### Fixed

- 搜索网络层优先使用 `certifi` CA 证书上下文，降低 macOS/Python 证书链异常导致 Bing/DuckDuckGo/Baidu 全部 HTTPS 失败的概率。
- Bing HTML 解析兼容 `<li>` 属性顺序变化和额外 `data-id/iid` 属性，避免 Bing 页面结构微调时被误判为 `parser_miss`。

## v0.5.3 - 2026-05-04

### Changed

- 默认 Markdown 搜索结果改为“信源类型优先”：不再在每条结果标题前外显 `baidu`、`duckduckgo`、`bing` 后端名，减少人类阅读时的工程痕迹；`--trace`、`--json`、`--format context` 继续保留完整后端元数据。
- Bing 中文低相关时新增短 TTL 降权：自动搜索链路会临时把 DuckDuckGo 提到 Bing 前面，避免同一网络环境下反复被 Bing 中文召回漂移拖累。

### Fixed

- Bing 中文后端返回低相关候选时，默认输出不再只显示“暂无搜索结果”，而是展示后端诊断、拒绝样本、补证命令和 Agent 归因说明。
- Bing 中文低相关会先做有限消歧 query 补跑；若仍无可用结果，明确标注为 Bing 上游候选池/排序漂移，不让 Agent 误判为观澜质量门槛过紧。

## v0.5.2 - 2026-05-03

### Added

- 新增 `guanlan quality backend-fixtures`：用确定性坏样本检查搜索后端污染，包括中文复合词拆字、成人/不安全结果、站群刷屏、英文/低相关漂移和好结果误杀。
- 新增 `scripts/pre_release_status.sh`：发布前核验版本号、lockfile、README/docs/website 版本文案、changelog 和工作区状态，防止多进程改动混入 release。
- 新增只读 `guanlan.tool_registry`：作为 Agent/MCP 核心工具面的稳定登记表，帮助测试发现 CLI/MCP/文档漂移。
- 新增 `guanlan.errors`：统一分类 timeout、blocked、parse_error、network_error 等边界错误，减少“全部 bad_request”的黑箱感。

### Changed

- `scripts/release_gate.sh` 扩展为 13 步，把发布前状态检查和 backend fixture guard 纳入阻断式发布闸门。
- `guanlan quality robustness` 纳入后端坏样本、source registry 高关注平台口径和 MCP 工具登记表一致性检查。
- `guanlan quality live-smoke` 增加 `--profile`、`--timeout-budget` 和更完整的真实网络样本池，明确 live smoke 是外网波动探针，默认不阻断发版。
- 将搜索后端质量判断抽出为 `guanlan/search_quality.py`，先做无行为变化的小切片瘦身，降低 `webtools.py` 补丁沉积风险。
- 将 archive CLI 实现迁移到 `guanlan.commands.archive`，保持命令行为不变，同时降低 `cli.py` 继续膨胀的风险。
- 本地只读 HTTP 服务新增 `/tools`，从同一份 tool registry 暴露 Agent 工具面，降低 CLI/MCP/HTTP 漂移。

### Fixed

- 强化显式 backend 契约：坏后端批次必须返回 `low_relevance` / `unsafe_filtered` 等结构化诊断，不能把污染结果交给 Agent。

## v0.5.1 - 2026-05-03

### Fixed

- 修复 Bing 后端中文查询严重漂移：请求 Bing 时显式传入 `mkt/setLang/cc` 与 `Accept-Language`，中文 query 固定走 `zh-CN/zh-Hans/CN` 语境。
- Bing 请求默认启用 `safeSearch=Strict`，降低成人、色情或不安全候选进入搜索结果的风险。
- 搜索后端批次新增成人/不安全结果过滤：命中高风险域名或成人内容关键词时，直接拒绝把该批次作为证据返回。
- 显式 `--backend bing` 也会经过相关性门控；当 Bing 返回“胆固醇/固本培元/旅游/知乎泛讨论”等与中文复合词 query 明显不匹配的结果时，返回空结果与结构化 diagnostics，而不是把垃圾结果交给 Agent。
- 中文复合词相关性门控增强：识别 `固态电池`、`全固态电池`、`低空经济`、`宁德时代`、`量产`、`政策`、`补贴` 等关键短语，避免单字匹配污染搜索质量。

### Notes

- 自动搜索链路保持可用：当 Baidu 被验证拦截、Bing 低相关时，观澜会继续降级到 DuckDuckGo，并在 trace 中标明 `bing=low_relevance` 和恢复建议。
- 本版不改变默认候选池，也不扩大高风险平台授权面；修复重点是“宁可返回诊断，也不把污染结果伪装成搜索证据”。

## v0.5.0 - 2026-05-03

### Added

- 新增 `guanlan investigate --budget light|standard|deep` 与 `--dry-run`：把复杂研究拆成显式预算、timeout、兜底策略、网络诊断和证据充分性，不让基础 `search/read` 默认变重。
- 新增 `guanlan sources list/show/explain/audit/export`：把信源矩阵做成只读、可解释、可审计的 Agent 入口，便于说明“为什么去这些地方搜”。
- 新增 `guanlan eval suite list/run/report`，内置 `chinese-web-v1` 与 `chinese-web-live`，并把 `chinese-web-v1` 纳入 release gate。
- 新增公开 Benchmark 报告 `docs/benchmark-report.md`：锁定 80 个真实中文互联网任务，按普通搜索、`guanlan search`、`guanlan route + research` 三组比较信源类型、证据边界、英文漂移、候选池和证据包。
- 新增 Archive 语义 sidecar：`archive embed --backend local`、`archive search --semantic`、`archive context --semantic`，默认仍保持 SQLite FTS/LIKE，语义能力必须显式启用。
- 新增批量读取与归档的显式并发参数：`read batch --concurrency`、`archive add batch --concurrency`，默认继续串行，避免为了性能牺牲稳定性。
- 新增 `guanlan quality performance`，发布闸门扩展为 11 步，覆盖 ruff、全量 pytest、基础功能防回退、覆盖率、回归、稳健性、性能、benchmark、eval suite、构建和安装 smoke。
- 新增 `guanlan diagnose page` 与 MCP `guanlan_page_diagnose`：诊断页面是可读正文、动态页壳、登录墙/访问门槛、搜索兜底还是弱正文，减少 Agent 对不可读页面的盲目重试。
- 新增 `guanlan recipe list/show/run` 与 MCP `guanlan_recipe`：为高校导师、财经风险、产品口碑、文娱热度、安全公告、技术雷达等高频任务提供稳定研究模板。
- 新增低风险 `channel_runtime` 适配器实验层，只做 read-only runtime 验证，不替换现有搜索、阅读、热榜主链路。

### Changed

- README 首页瘦身为 TL;DR、最稳能力、典型命令、安装、安全边界和文档入口；完整长手册迁移到 `docs/full-guide.md`。
- Agent 文档、Playbook、Skill、AGENTS 规则同步加入页面诊断、recipe、source registry、Benchmark、语义 Archive、timeout 和 WebFetch 补证纪律。
- `capabilities` 增加页面诊断、研究 recipe 和信源查询入口，让下游 Agent 能先发现能力再选择工作流。
- 官网版本号同步到 `0.5.0`，保留官网目录为独立展示面。
- `docs/contract.md` 补充 0.5.0 上层工作流字段，明确新增字段是增强，不允许静默删减基础证据字段。

### Notes

- 本版是 0.5.0 研究工作流引擎：重点不是继续堆平台，而是让 Agent 对复杂中文互联网任务有显式预算、信源矩阵、页面诊断、研究模板和可复现评测。
- 基础命令保持轻路径：`search/read/hotnews/research` 不因 0.5.0 自动升级为深度工作流，默认候选池和 Agent-facing 证据字段不缩水。
- 遥测策略保持不变：默认开启，但只采集克制的命令生命周期元数据，不采集 query、URL、正文、Cookie、Token、本地路径或配置值。

## v0.4.5 - 2026-05-03

### Added

- 新增 `guanlan workflow`：本地判断任务应保持 `direct` 轻搜索、升级 `guided` 研究链路，还是进入 `investigate` 上层工作流；输出 `do_not_overthink`、建议候选池、读取数、timeout 和兜底策略。
- 新增 `guanlan investigate`：显式深查入口，复用既有 `route/research/read/feeds/hotnews` 证据包能力，并附带 `workflow_decision`，不改变基础 `search/read/hotnews` 的轻路径默认行为。
- MCP 新增 `guanlan_workflow` 与 `guanlan_investigate`，`guanlan_route` 输出同步携带工作流分流信息。
- 新增 `guanlan quality foundational`，把“轻任务不打扰，重任务不偷懒”固化成发版前护栏，并纳入 `scripts/release_gate.sh`。
- 新增财经结构化能力：`guanlan stock ...` 与独立入口 `guanlan-stock`，支持行情搜索、报价、详情、资金流、新闻、板块、大盘和榜单等公开数据读取。

### Changed

- 财经路由体系扩展为行情、公告披露、公司一手、财经新闻、宏观数据、研报观点和投资者情绪等分层 scope / evidence role，并同步到 route、search、research、MCP、Agent 文档和 Skill。
- `route` Markdown/JSON 现在同时展示需求路由和轻重分流，帮助 Agent 在“只搜一下”和“系统深查”之间做更稳的选择。
- `capabilities`、README、Agent Playbook、Agent Usage、Skill 和 0.5.0 施工方案同步说明 `workflow/investigate` 的使用边界：高级工作流只作为显式入口，不接管基础命令。
- 发布闸门从 8 步扩展为 9 步，先跑 foundational guard，再跑 coverage/regression/robustness/benchmark/build/smoke。
- 后台更新提示与 telemetry dashboard 继续收口：更新提示走缓存和短超时，不污染 JSON stdout；dashboard 增强平台独立设备/Agent 统计。
- 官网展示版本号同步到 `0.4.5`。

### Notes

- 本版是 `0.5.0` 研究工作流引擎的 P0 基座，不作为 0.5.0 发布；先把分流器、显式深查入口和基础护栏做稳。
- 遥测策略保持不变：默认开启，但只采集克制的命令生命周期元数据；本版没有改成 opt-in。
- 财经能力只整理公开证据和数据边界，不提供买入、卖出或持有建议。

## v0.4.3 - 2026-05-03

### Added

- 搜索 trace/context 新增 `site_filter`、`time_constraint`、`agent_limit_advice`、`scope_distinction` 和 `external_fetch_strategy`，让 Agent 能区分硬约束、时间窗、小样本风险、路由稀释和外部定点补证策略。
- `search_quality_summary` 在 `--limit < 30` 时显式提示“这是 smoke sample，不适合强结论”，建议 Agent 补跑默认 80 条候选池。
- `compare` 新增 `source_diversity_guard`，当单个对象证据被单一域名或单一来源类型支配时，会提示补公司一手、垂直媒体、社区样本或 `dossier/research/search --scope`。
- `timeline` 新增 `timeline_quality`、`background_events` 和 `low_relevance_events`：显式年份/年份范围内事件进入主线，窗口外事件只作背景。

### Changed

- `guanlan search ... --site` 改为真正硬过滤：只保留目标域名及其子域，空结果也不会放宽到知乎、SEO 页或其他域名。
- 显式年份和年份范围的排序权重加强：窗口内结果有额外加分，窗口外日期结果显著降权，缺日期结果谨慎处理。
- 垂直 scope 查询改写进一步分化：`tech_dev` 优先文档/release/GitHub issue，`ecommerce` 优先价格/售后/用户评价/垂类材料，`finance` 优先公告/财报/交易所/投资者关系/市场风险语境。
- WebFetch 被纳入 Agent 外部补证口径：当搜索后端受限、站点硬过滤为空或只剩 direct source seeds 时，观澜会输出候选 URL 与外显话术，说明这是“观澜规划信源 + WebFetch 定点读取”的增强策略。
- Agent 文档、Playbook、Skill 和质量测试计划同步新增小 limit、站点硬过滤、年份时间窗、WebFetch 补证、compare 信源护栏和 timeline 时间窗纪律。
- `scripts/guanlan_channel_benchmark.py` 改为严格通道隔离评测：WebFetch 只分别验证 Guanlan/WebSearch 各自 Top1 正文抽取，不作为独立搜索胜负方。
- 遥测 dashboard 补齐按平台统计的独立设备与独立 Agent 分布，便于观察不同运行环境的真实覆盖。
- 官网展示版本号同步到 `0.4.3`。

### Notes

- 本版继续坚持“不要让下游 Agent 拿到的内容大面积变少”：默认候选池不缩水，硬过滤只在用户明确指定 `--site` 时执行。
- `external_fetch_strategy` 不是失败提示，而是 Agent 搜索智商的一部分；只有在观澜工作流仍缺关键原文时，才调用宿主 WebFetch 补证。

## v0.4.2 - 2026-05-03

### Added

- 新增搜索网络路径控制：`guanlan search ... --network auto/current/direct/proxy`，用于在代理、直连、当前环境之间显式切换，降低弱网、代理失效或环境切换时的误判。
- 搜索 trace/context 新增 `network_profile`、`network_health` 与逐后端 `network_attempts`，会标记 `network_unreachable`、`proxy_error`、`network_changed` 等状态，提醒 Agent 不要把网络问题汇报成“没有资料”。
- 新增 `guanlan/source_seeds.py`：为体育比分/赛程、天气灾害、CVE/安全公告、科学机构声明、文娱榜单/票房、学术索引、考试官方信息等高确定性垂直任务提供 direct source seeds。
- `route` 推荐命令现在可在高确定性垂直场景里优先给出 `guanlan read` 权威入口，例如 NBA/ESPN 赛程比分、中央气象台/日本气象厅、NVD/CVE/CISA、NASA/ESA、Billboard/Oricon、NEEA/IELTS/ETS 等。
- 遥测 dashboard 新增全部独立设备与全部独立 Agent 统计，帮助观察真实使用覆盖面。

### Changed

- 搜索后端调用统一走网络路径封装：`auto` 会按场景尝试 current/direct/proxy，不再把单一路径超时直接当作后端失败或资料为空。
- DuckDuckGo 恢复补搜、多实体 fan-out、高校开放补搜和站内补搜都继承网络路径诊断，trace 能看到每次补搜使用的网络模式。
- 高确定性垂直场景会在搜索候选不足或实时体育任务中注入少量 direct source seeds；这些入口只作为“先读哪里”的权威候选，不被包装成最终答案。
- `research` 增加 preset 纠偏：当用户 query 明显命中体育、天气、安全、文娱、考试等更强垂直路线时，会自动纠正不匹配 preset，避免把任务带到错误信源池。
- 体育信源分类补充 NBA.com、ESPN 等域名，并为体育结果补充 `official_stat`、`sports_report`、`transfer_report` 等证据角色。
- Agent 文档、Playbook、Skill 和 AGENTS 规则同步补充“垂直权威入口”使用纪律：先 read direct seeds，再用匹配的 preset/scope 扩大证据面。
- 官网展示版本号同步到 `0.4.2`。

### Notes

- 本版继续保持默认候选池不缩水；direct source seeds 是补强“该先读哪个权威入口”，不是减少搜索结果池。
- 网络路径诊断只解释当前搜索后端的可达性，不替代事实判断；看到 `network_unreachable/proxy_error` 时应复测网络或切换 `--network`，不要写成“中文互联网没有相关信息”。

## v0.4.1 - 2026-05-03

### Added

- 新增 `docs/agent-playbook.md`：把 Agent 使用观澜时的动态工作流、benchmark 纪律、fallback 边界和汇报口径沉淀成长期记忆面，减少“只跑一次 search 就下结论”的误用。
- 新增 `docs/guanlan-optimization-plan-2026-05.md`：记录 2026-05 暴力测试后的搜索质量治理计划、已落地项和长期优化方向，方便后续迭代按证据推进。
- 新增 `scripts/guanlan_channel_benchmark.py`：提供 Guanlan / WebSearch / WebFetch 的真实网络 best-effort 对比脚本，保留原始输出、超时、解析失败和质量信号，避免把弱网或反爬误判为能力结论。
- 搜索空结果新增结构化 diagnostics：当 query 被护栏拒绝或没有可用候选时，`search --json` 会返回 `results` 与 `diagnostics`，让下游 Agent 能解释原因，而不是只拿到空数组。

### Changed

- 搜索入口新增 query shape 护栏：无意义、键盘乱码或信息量过低的 query 会被主动拒识，并输出“先重写 query”的 Agent 策略，避免随机网页污染推理。
- 短 query、短电商/口碑 query 和超长 query 增加保守改写/压缩路径；`search --trace` 和 `--format context` 会显式展示 `query_shape`、后端 query 与改写原因。
- DuckDuckGo 增加补搜恢复链路：当首轮结果不足时，会尝试 scope lite、open fallback 和 query variant；多实体查询会触发有限 fan-out，降低“只搜到第一个实体”的概率。
- 搜索质量画像增加动态 Agent 工作流：按场景给出 `2-step / 3-step / 4-step`、最低 Guanlan 工具数、工具顺序和 fallback 前置条件，提醒 Agent 先完成观澜工作流再转向通用搜索。
- 强一手证据场景降压：当官方/公司一手来源已经可靠命中时，质量状态可标为 `usable_with_gaps`，不再因为辅助证据角色不全就误报“搜索失败”。
- 信源分类补充 Apple、Samsung、Huawei、OpenAI、知乎、微博、小红书、B站等高频域名覆盖，提升 source_type、scope_id 和 evidence role 的一致性。
- `AGENTS.md`、`docs/agent-usage.md`、`guanlan/skill/SKILL.md` 同步新增记忆面、强路由快捷规则、动态工作流阶梯、benchmark 规则和 Agent timeout / fallback 口径。
- 发布 smoke 脚本改为优先安装本地构建 wheel，并在 uv / pip / pipx 路径下更稳地处理证书和安装目标，降低发布环境偶发失败。
- 官网展示版本号同步到 `0.4.1`。

### Notes

- 本版重点是“查询质量护栏 + 补搜恢复 + Agent 工作流纪律”，不是缩小结果池；默认候选池和 Agent 取证深度不缩水。
- 观澜不会把低信息量输入硬搜成随机结论：这类场景应先重写 query，再进入正常 `route / research / search / hotnews / feeds` 工作流。

## v0.4.0 - 2026-05-03

### Added

- 大幅扩展路由体系：新增 `university`、`cybersecurity`、`weather_disaster`、`science`、`sports`、`career`、`podcast`、`test_prep`、`global_entertainment`、`jp_kr_entertainment` 等专门 scope / preset，让 Agent 不再把高校招生、漏洞补丁、台风预警、体育转会、科学新闻、薪资面经、播客和考试备考都塞进泛搜索。
- 高校招生/导师场景新增专门路由：`academic` 继续负责 EI/SCI/Scopus、论文投稿和会议检索；`university` 优先研究生招生网、院系官网、导师主页、招生目录和官方通知，并对学校实体不匹配结果做降噪。
- 文娱路由升级为分区研究：中文文娱继续走豆瓣、猫眼、B站、微博等平台；欧美娱乐走 Variety、Deadline、Hollywood Reporter、Billboard、Rolling Stone 等英文行业/榜单源；日韩娱乐走 Soompi、Oricon、Natalie、Naver 娱乐、本地媒体与经纪公司口径。
- 新增网络安全/反诈路线：`cybersecurity` 优先 CVE/NVD/CISA、CNVD/CNNVD、厂商安全公告和补丁说明，避免把论坛复现、恐吓式安全营销或无编号转载当主证据。
- 新增天气灾害、科学、体育、职场、播客、考试备考等路由画像，并同步接入 `route`、`search --scope`、`research --preset`、source taxonomy、能力清单、Skill、Agent 文档和评测场景。
- 新增 agent 侧搜索质量反馈通道（`/v1/feedback`）：当 Agent 环境里的搜索/研究出现明显低质量信号时，可上报“搜索词、问题原因、命令上下文”到专门诊断队列，用于后续路由和排序治理。
- 遥测采集端新增 `/v1/feedback` 接口、SQLite `feedback` 表和反馈面板，支持查看高频问题词、问题原因、反馈命令分布与最近反馈明细。

### Changed

- 搜索后端稳健性增强：当某个后端返回明显低相关候选时，会标记 `low_relevance` 并继续尝试后续后端，不再因为“看似有结果”的垃圾批次提前停止。
- scope 搜索更稳：短站点表达会限制 `site:` 数量，避免查询过长导致无结果；scope 查询为空时会回到开放查询补搜，并继续保留 scope-aware 排序。
- 高校搜索新增自动补救：`site:edu.cn` 未产出可用结果时会开放补搜；如果结果里识别到学校主域，会自动追加一轮站内搜索，并在 context/trace 里解释原因。
- `--format context` 增加质量诊断：把质量状态、谨慎原因、观澜补证动作、Agent 执行策略和汇报约束直接放进上下文，提醒下游 Agent 不要把“低质量候选”包装成可靠结论。
- `search --trace` 增加 `scope_rewrite`、`low_relevance`、补搜路径、质量解释、follow-up action 和汇报约束，便于排查为什么某些结果被降权或补搜。
- 高风险场景的路由更保守：网络安全、天气灾害、医疗、法律、财经、全球政策等场景会收窄主证据范围，把社交、论坛、粉丝或经验样本降为辅助材料。
- `docs/telemetry.md` 增补搜索不满意反馈的采集边界；遥测默认策略不变，但反馈路径会明确包含搜索词和问题原因，供质量治理使用。
- README、AGENTS、Agent 使用文档、Skill、capabilities 和评测基准同步补充新路由、新命令和边界说明。
- 官网展示版本号同步到 `0.4.0`。

### Notes

- 这是一次从“中文互联网研究工具”走向“多领域信源路由底座”的重要版本：核心目标不是堆平台，而是让 Agent 在更多真实问题里知道“该去哪里搜、什么能当主证据、什么只能作样本”。
- 本版继续保持默认候选池不缩水；性能优化以跳过低价值后端、补救空 scope 和减少无效等待为主，不牺牲 Agent 拿到的证据量。

## v0.3.11 - 2026-05-03

### Added

- `hotnews` 新增外部热榜聚合旁支：`tophub:*`、`uapis:*`、`vvhan:*`，可按需补充 TopHub、UAPI、HotList/VVHan 的更大热榜目录和单平台热榜。
- 外部热榜源新增本地缓存与 `stale_cache` 兜底；条目统一标记 `external_backend`、`third_party_aggregation`、`provider_volatility`，避免把第三方聚合误当权威事实。
- 新增 `docs/hotnews-provider-integration.md`，说明外部热榜源的接入原则、风险边界和 Agent 使用建议。

### Changed

- `guanlan hotnews list`、README、AGENTS、Skill、capabilities 和 MCP schema 同步补充 TopHub/UAPI/VVHan 用法。
- `guanlan setup` 不再交互式索要 GitHub/Groq 可选 token，改为明确提示基础搜索不依赖这些凭据，降低误触授权和钥匙串焦虑。
- HTTP 只读服务的 `/search`、`/hotnews`、`/archive/search`、`/compare` 默认 limit 与统一候选池常量对齐，继续保持 Agent 默认 80 条结果池。
- 搜索后端使用更短的单后端超时，并在候选池已满时跳过后续后端，减少外层 Agent/MCP 调用超时，同时不缩小默认结果池。
- 官网展示版本号同步到 `0.3.11`。

## v0.3.10 - 2026-05-03

### Added

- 新增文娱/内容消费路由：覆盖影视、综艺、音乐、游戏、明星、票房、播放热度、豆瓣评分、猫眼/灯塔、B站/微博公开讨论等场景。
- `research` 证据包新增 `freshness_guard` 和 `source_mix_guard`，帮助 Agent 显式识别旧内容风险、无日期候选、UGC 占比和权威/一手材料不足。
- 文娱能力纳入 `route`、`search --scope entertainment`、`research --preset entertainment`、source taxonomy、capabilities、MCP 说明和评测场景。

### Changed

- 默认候选池继续向 Agent 研究场景倾斜：`search`、`research`、`hotnews`、`archive`、`pulse` 默认提升到 80 条，避免下游 Agent 因样本池过小而错判。
- `research` 在未显式指定 `--read-top` 时默认读取更多代表证据，政策、官方、技术、产业等场景优先补足正文核验。
- README、Agent 文档、Skill、质量文档和能力清单同步更新 80 条候选池、文娱路线和更宽松的外层超时建议。
- 官网展示版本号同步到 `0.3.10`。

## v0.3.9 - 2026-05-02

### Added

- 科技/AI/开发者/工程实践类路由新增强约束：必须额外补一轮 RSS/精品内容流，避免只依赖搜索引擎排名或社区单点样本。
- `research` 在科技类路线中自动把 `feeds curated` 作为 forced feed group 纳入候选池；RSS 失败会进入 `search_errors/result_groups`，不拖垮整份研究证据包。
- Agent 文档、Skill、README 和 `guanlan capabilities` 新增外层 timeout 预算建议：搜索/单 URL 阅读 60-90 秒，热榜/feeds/pulse 120 秒，research/compare/timeline/dossier 180-300 秒，安装/发布 smoke 300-600 秒。

### Changed

- `route` 对科技类问题会明确推荐 `guanlan feeds curated --limit 80` 或 `--category ai`，并输出 RSS 边界提醒。
- `research` 的 guidance 会提示 RSS 是阅读发现和新鲜线索，不替代官方文档、代码仓库、issue、benchmark 原文或可复现验证。
- 官网展示版本号同步到 `0.3.9`。

## v0.3.8 - 2026-05-02

### Added

- 新增 `guanlan archive verify`：体检本地 archive 的索引一致性、空正文、样本召回和 RAG/Wiki 就绪度，帮助 Agent 在把本地库当作记忆前先确认边界。
- 新增 `guanlan archive context`、`guanlan archive wiki context` 和 `guanlan archive pack`：从本地 archive 生成 prompt-ready 上下文，或打包成 Markdown / JSONL 供本地模型、RAG 和 Agent 工作流复用。
- 新增 `guanlan archive wiki build`：把已归档资料组织成静态 Markdown/HTML Agent Wiki，并区分 core / candidate 材料。
- Archive 导出新增 `llamaindex-jsonl`、`langchain-jsonl`、`openwebui-jsonl` 三种常见加载器 profile。
- MCP 新增 `guanlan_archive_context` 和 `guanlan_archive_verify`，并在 `guanlan_archive_search --trace` 输出本地检索诊断。
- 新增 `guanlan/archive_wiki.py` 和对应测试，覆盖 Wiki 构建、上下文生成、RAG pack 与 CLI 工作流。

### Changed

- `archive search --trace` 增加本地库文档数、查询词、索引类型、FTS/LIKE 边界、`semantic=not-vector` 和空结果建议。
- README、Agent 使用文档、本地模型指南、Skill、welcome 和 capabilities 同步补充 Archive Wiki / RAG / 本地模型上下文用法，并继续强调本地 archive 不是全网知识库。
- 官网展示版本号同步到 `0.3.8`。

## v0.3.7 - 2026-05-02

### Added

- 新增 `guanlan compare`：对多个对象分别建立研究证据包，并按官方/媒体/用户样本/近期动态/风险等维度输出对比表、代表证据、共同边界和下一步命令。
- 新增 `guanlan timeline`：从宽候选池抽取可见日期线索，生成事件时间线，并把无日期但可能重要的证据单列出来，避免把“无日期材料”静默丢掉。
- 新增 `guanlan dossier`：为公司、产品、政策、事件或主题生成研究档案，包含信源概览、分面证据、近期时间线、待核验问题、advisor 规则和下一步命令。
- MCP 新增 `guanlan_compare`、`guanlan_timeline`、`guanlan_dossier` 三个只读工具；本地 HTTP 服务新增 `/compare`、`/timeline`、`/dossier` 只读接口。
- 新增 `guanlan report html` 旁支静态 HTML 报表渲染器，只读取已有 JSON/stdin/demo 数据，不触发搜索、阅读、归档或网络请求。
- 新增 `docs/benchmark-report-v0.3.7.md`，记录高阶工作流、搜索质量 v2、阅读质量摘要和本地模型工作流的测试口径。
- 新增官网发布辅助脚本：`scripts/sync_website_version.py` 同步官网版本号，`scripts/deploy_website_ecs.sh` 用于部署 `website/` 静态站点。

### Changed

- `query_strategy` 增加 `time_window` 和 `search_quality_v2`，近期/热点类查询会更明确提醒 Agent 按时间窗口解释结果，窗口外材料仅作背景。
- `read_quality_summary` 增加 `status_counts`、`low_quality_count`、`low_quality_urls` 和 `recommendation`，让下游 Agent 更清楚哪些正文可引用、哪些只能作线索。
- README、Agent 文档、Skill、本地模型指南、契约文档和官网同步新增 compare/timeline/dossier 用法，并把安装命令继续收束到“强制拿最新 + 安装后校验版本”。
- README、Agent 文档、Skill 和能力地图同步补充 `report html` 的旁支定位，明确它不是主搜索/阅读/研究链路的替代品。
- 官网展示版本号同步到 `0.3.7`，并补充对比研究、时间线和研究档案的命令入口。

## v0.3.6 - 2026-05-02

### Changed

- README 顶部强化市场传播主轴：观澜不是普通搜索 CLI，而是“让 AI Agent 看懂中文互联网”的研究底座。
- README 新增“一眼看懂”极致点表格，集中说明中文互联网研究底座、信源身份、信息孤岛路由、Agent-ready 输出、安全边界和本地模型联网。
- 官网首屏同步新版定位、核心卖点 chips、真实 Agent 命令和“为什么是观澜”能力区块，让访客第一屏理解差异化价值。
- 官网 Open Graph / Twitter 元信息切换到 `https://Guanlan.xin`。
- 匿名遥测默认端点切换到 `https://guanlan.xin/guanlan-telemetry/v1/events`，遥测默认开启策略和采集字段不变。
- 官网展示版本号同步到 `0.3.6`。

## v0.3.5 - 2026-05-02

### Added

- 新增 `docs/benchmark.md`，把离线契约评测、40 个真实任务池和 live/manual benchmark 方法拆开说明。
- 新增运行时契约测试，直接覆盖 search result、research packet 和 archive/RAG 输出字段，防止文档契约与实际 JSON 漂移。
- `archive stats --quality` 新增本地库阅读质量、入库审计和 RAG-ready 概览；`archive export --min-quality` 支持显式过滤低阅读质量材料。
- `guanlan serve --print-token` 可只生成只读 HTTP token；`--token auto` 可启动前自动生成 token。
- 新增 `guanlan quality live-smoke`，作为可选外网探针观察网络/源站波动；默认不阻断发版，`--strict` 才按失败退出。

### Changed

- `eval tasks` 的 Markdown 输出改为共享格式器，便于 README、CLI 和后续报告保持一致。
- source registry 增加 HTTP `/sources` 与 feeds 模块一致性测试，继续以中央信源矩阵作为事实来源，但不做高风险重构。
- README 和中文文档入口补充 benchmark、live smoke、Archive 质量视图和只读 HTTP token 工作流。
- 官网展示版本号同步到 `0.3.5`。

## v0.3.4 - 2026-05-02

### Added

- 新增 `docs/contract.md`，明确 Agent/MCP/HTTP/RAG 集成方可依赖的稳定字段和边界承诺。
- `guanlan serve` 新增 `--token`，也支持 `GUANLAN_SERVE_TOKEN`；非本机监听时可用 Bearer token 或 `X-Guanlan-Token` 保护只读接口。
- 新增 40 个真实中文研究任务种子，并通过 `guanlan eval tasks` 暴露，作为后续 live/manual benchmark 的任务池骨架。

### Changed

- `source_registry` 增加一致性护栏测试，先验证信源矩阵字段、状态值和 hotnews/channel_catalog 现实边界，不做大重构。
- README、Agent 文档、本地模型指南和中文文档入口补充 Agent 输出契约与 HTTP token 边界。
- 遥测默认开启策略保持不变；本次只纳入遥测面板中英双语展示改动，不扩大采集范围。

## v0.3.3 - 2026-05-02

### Added

- 新增 `guanlan quality robustness`，在 coverage/regression 之上增加更深的稳健性闸门，覆盖 Archive 入库审计、Agent 字段契约、空结果解释和发布脚本完整性。
- 新增 `scripts/release_gate.sh`，一键运行 `ruff`、全量 `pytest`、coverage/regression/robustness、`eval benchmark`、构建、安装 smoke 和版本核对。
- Archive 入库候选新增 `ingest_audit`，对相关性、平台首页、重复候选、正文厚度和英文漂移做可解释审计。

### Changed

- `archive ingest-search` / `archive ingest-research` 在写入前会先审计候选，跳过明显低相关、平台首页、重复和过薄内容；dry-run 与 JSON/Markdown 输出同步返回审计摘要。
- `quality robustness` 固化 v0.3.0 测试暴露的 KV Cache / vLLM / SGLang / KIVI 场景，防止本地知识库召回和入库质量再次退化。
- README、Agent 文档和发布文档同步稳健性用法，把发布前验收从人工记忆收束为可复跑闸门。
- 官网展示版本号同步到 `0.3.3`。

## v0.3.2 - 2026-05-02

### Added

- `archive search` 新增 `--trace`，输出 query terms、matched terms、命中字段、排序分数和 `semantic=not-vector` 边界，方便 Agent 判断本地知识库召回质量。
- 新增 `archive inspect <id|url>`，查看单条归档正文、元数据、字符数和内容诊断，确认材料是否真实入库。
- 新增 `archive remove <id|url>` 和 `archive reindex`，支持删除单条归档与重建 SQLite FTS 索引。
- `archive ingest-search` / `archive ingest-research` 新增 `--dry-run`，可预览将入库的代表证据而不写入数据库。
- MCP `guanlan_archive_search` 新增 `trace` 参数，Agent 可直接拿到本地库命中依据。

### Changed

- Archive 入库增加低相关/平台首页跳过逻辑，减少 Toyota Camry、平台首页等明显漂移内容自动沉淀进本地库。
- `archive stats` 增加索引状态、正文字符数、schema version、FTS 文档数和检索边界说明。
- `quality regression` 增加 Archive 技术词召回护栏，持续检查 KV Cache / vLLM / SGLang / KIVI 这类中文技术查询不会回退到 0 召回。
- README、Agent 文档、Skill、本地模型指南和中文 README 同步 Archive 质量工作流：`list -> search --trace -> inspect -> reindex -> ingest-research --dry-run`。
- 官网展示版本号同步到 `0.3.2`。

## v0.3.1 - 2026-05-02

### Fixed

- 修复 `archive search` 对中文长短语和技术词过度严格的问题：本地检索现在会保留精确短语，同时把长中文查询切成可召回片段，并按标题、域名、URL、正文命中权重排序。
- 增加 KV Cache / vLLM / SGLang / KIVI 回归测试，防止“已归档但搜不到”的技术词场景再次退化。
- `archive search` 无结果时给出 `archive list` 和 `archive ingest-research` 的下一步提示。

### Changed

- README、Agent 文档、Skill 和能力说明明确 `archive ingest-search` / `archive ingest-research` 是“联网研究并入库”，`archive search` 才是本地库检索。
- README 明确 Archive 当前是 SQLite FTS/LIKE 宽召回检索，不包装成向量语义搜索。
- 官网展示版本号同步到 `0.3.1`。

## v0.3.0 - 2026-05-02

### Added

- 新增 `guanlan eval benchmark`，提供离线确定性评测基准，覆盖政策、口碑、热点、技术、学术、地方、电商和本地模型联网场景，检查路由意图、scope、证据角色和候选池下限。
- 新增 `guanlan doctor --install-check`，只读检查当前 `guanlan` 命令路径、公开最新版本、多安装入口和升级建议，降低 Agent 调到旧版 CLI 的风险。
- `research` 新增 `--route-chart`，输出 ASCII 路由诊断图，展示意图、证据角色、优先 scope 和路由置信度。
- `archive export` 新增 `--format rag-jsonl`，只导出 RAG 常用字段，便于本地向量库、个人知识库和无联网模型接入。
- `archive ingest-search` 增加语义别名 `archive ingest-research`，让 Agent 更容易把一次 research 的代表证据沉淀成本地知识。

### Changed

- 评估场景扩展到学术检索、地方官方、电商产业和本地模型联网，观澜的“专业调研员框架”从表达进一步落到可测命令。
- README、Agent 文档、Skill 和质量测试计划同步安装自检、路由诊断图、RAG JSONL、评测基准和发布前质量闸门。
- 官网展示版本号同步到 `0.3.0`。

## v0.2.9 - 2026-05-02

### Changed

- 安装与更新文档进一步明确 `uv tool install --force --upgrade guanlan`，避免只用 `--force` 时重装旧锁定版本。
- README、Agent 指南、Skill 文档和更新提醒同步 `--force --upgrade` 口径。
- README 增加观澜面向 AI Agent 的中文互联网研究底座流程图。
- 更新 release smoke / update-check 测试，防止后续文档回退到容易误导的旧安装命令。

## v0.2.8 - 2026-05-02

### Changed

- 更新安装与升级口径：默认建议 Agent 使用全量重装而不是增量升级，优先 `uv tool install --force guanlan`，Homebrew / pipx 也使用 reinstall / force install。
- 更新后要求刷新 shell 命令缓存、核对 `command -v guanlan` 与 `which -a guanlan`，避免旧全局可执行文件遮蔽新版。
- `format_update_notice`、README、`docs/update.md` 和 `AGENTS.md` 增加最小 post-update smoke：`capabilities`、`doctor --trace`、`search --trace` 和 `hotnews today --trends`。
- 更新检查测试覆盖 pipx 强制安装、路径核对和热榜 smoke 提示。

## v0.2.7 - 2026-05-02

### Added

- 新增 `guanlan quality regression`，把默认结果池、防缩水字段、来源多样性、RSS 缓存兜底、正文抽取信号和 advisor 动态性纳入发版回归闸门。
- `guanlan prompt` 增加 `context` 命令别名，可用 `guanlan context "问题"` 直接生成适合 Ollama、LM Studio、Open WebUI 和本地 Agent 的联网 Prompt。
- 只读 HTTP 服务新增 `/context` 和 `/prompt`，本地模型或本地工作流可以通过 HTTP 直接获取观澜整理后的 Prompt。
- 新增 `academic` 学术/论文检索 scope，覆盖 EI/Scopus/Web of Science/CNKI/万方/维普等论文索引、出版商规范和高校认定场景。

### Changed

- `feeds` 外部 RSS/OPML 成功拉取后会写入本地缓存；后续遇到超时或源站抖动时，优先返回最近一次成功结果并显式标记 `feed_status=stale_cache` 和 `risk_tags=stale_cache`。
- `read --backend direct` 增加段落密度兜底，面对不规则中文新闻、政务或转载页时，更倾向保留连续正文、过滤导航和页脚。
- `research --advisor` 的助理视角增加 `natural_guidance`，给下游 Agent 更自然的表达提示，同时继续保持“证据边界/非最终结论”的口径。
- README、Agent 文档、Skill 文档和质量计划同步 `context`、RSS 缓存兜底与 `quality regression` 用法。
- 官网展示版本号同步到 `0.2.7`。

## v0.2.6 - 2026-05-02

### Added

- 新增 `guanlan feeds` 内容发现入口，覆盖精品内容流、精品 RSS 源目录、百度实时热点 RSS 和微信热门文章 RSS。
- MCP 新增 `guanlan_feeds`，HTTP 只读服务新增 `/feeds`，方便本地 Agent、MCP 客户端和无搜索能力模型接入 RSS 内容池。
- `route` 输出 `recommended_feeds` 和 `recommended_commands`，让 Agent 在不知道该跑哪个命令时能直接拿到下一步起手式。
- `hotnews` 新增 `snapshot` / `--watch`，可显式保存本地快照并比较新上榜、消失项和排名变化。
- 热榜条目增加 `evidence_role`、`source_card`、`risk_tags`，趋势简报增加来源分布、证据角色和样本边界。
- 新增中央信源矩阵 `source_registry`，统一 hotnews、feeds、router、MCP 和 HTTP 的信源身份、风险、适用场景和可选后端边界。
- Coverage Guard 增加 `feeds >= 80` 默认结果池下限检查。

### Changed

- `today` 多源热榜改用 B 站热搜词作为默认 B 站信号，保留 B 站热门视频为独立源。
- 微信渠道诊断加入 `wechat-rss` 低摩擦热文线索能力，同时继续明确公众号全文读取仍是 best-effort。
- README、Agent 文档和 Skill 文档同步 feeds、recommended_commands、RSS 路由和 `/feeds` 用法。
- 官网展示版本号同步到 `0.2.6`。

## v0.2.5 - 2026-05-02

### Added

- 新增 `guanlan quality coverage`，作为发版前 Coverage Guard，检查 `search/research/hotnews/archive/read fallback` 默认候选池下限，防止下游 Agent 因更新拿到的材料大面积变少。
- `guanlan quality run --coverage` 可把 Coverage Guard 合并进常规质量闸门。
- `read` 新增 `--quality-report`，输出正文质量、噪声命中、正文占比、可用性和补读建议；JSON 输出同步包含 `quality_report`。
- 搜索结果新增 `evidence_role`，把信源身份压缩为 Agent 可直接使用的证据角色，例如官方原文、权威报道、用户样本、产业材料、开发者讨论等。
- `search --trace` 的质量摘要会给出“缺什么信源，建议补什么”的补搜建议。
- `research` 的原文摘读记录增加 `read_quality`、`quality_report` 和整体 `read_quality_summary`。
- `archive` 归档元数据默认保留 `source_card`、`read_quality`、`quality_report`、`route_plan` 和 `query_strategy`，便于后续接 RAG 时保留来源角色和阅读质量。
- 发布 workflow 增加 Homebrew tap 真实安装验证，降低 tap 已更新但用户装到旧版本的风险。
- `doctor`、`welcome`、`check-update` 增加轻量更新提醒，安装后优先校验当前版本。

### Changed

- 直连正文抽取加强中文站点识别，优先 `js_content`、`rich_media_content`、正文/稿件/详情/文章等容器，并提取作者、来源和发布时间线索。
- README 补充 Coverage Guard、阅读质量报告、证据角色、归档元数据和安装后版本校验说明。
- AGENTS 使用说明补充发版质量护栏和 Agent 默认使用大结果池的规则。
- 官网展示版本号同步到 `0.2.5`。

## v0.2.4 - 2026-05-02

### Added

- 新增查询策略层：`search --trace` 和 `research` 会展示/使用按证据角色拆出的 query variants，例如官方原文、权威报道、用户样本、行业材料和近期进展。
- `research` 增加信源诊断，统计权威度、样本价值、新鲜度、证据角色、风险标签和来源多样性提醒。
- `read` 增加 `--strict`，在正文偏脏或质量不足时更倾向 fallback，而不是把噪声直接交给 Agent。
- `read` 增加 `--extract article|text|metadata|links`，支持直连抽取正文、纯文本、网页元信息和页面链接。
- `hotnews --trends/--brief` 增加跨平台共振、单平台孤岛提醒、时间线和可继续执行的 research 命令。
- `guanlan prompt` 增加 `--style concise|deep|evidence|decision`，方便 Ollama、LM Studio、Open WebUI 等本地模型按任务类型接入联网证据。
- 匿名遥测增加默认 collector、失败本地队列、heartbeat 事件和 collector 并发面板增强；仍只发送命令生命周期元数据，不发送 query、URL、正文或凭据。

### Changed

- `research` 会按 scope/site/open web 自动选择更贴近证据角色的 query variant，再合并去重，减少一个宽泛 query 带来的信息面偏斜。
- MCP/context 输出补充证据审计提示，帮助 Agent 标出版本/叫法冲突、来源时间线和待核验结构化事实。
- README 补充严格阅读、元信息抽取、查询策略、热榜水势和本地模型 Prompt 风格说明。
- 官网展示版本号同步到 `0.2.4`。

## v0.2.3 - 2026-05-02

### Added

- 新增 `guanlan welcome`，安装后可展示面向新用户和 Agent 的简短上手卡片。
- 新增 `guanlan capabilities` 和 `guanlan capabilities --json`，提供可读、可编排的能力地图。
- MCP 新增 `guanlan_capabilities` 工具，让 Agent 在不知道该调用什么能力时可以先做能力发现。
- 新增能力发现和首次欢迎的 CLI/MCP 测试，并补充手动集成 smoke 脚本。

### Changed

- README、Agent 文档、Skill 文档和 `llms.txt` 增加 `welcome/capabilities` 入口，强化 Agent-first 的上手路径。
- 将维护者资料从 README 主入口收束到中文文档入口，降低外部阅读噪音。
- 将示例 MCP 配置迁移到 `docs/examples/mcporter.json`，避免被误认为默认运行配置。
- 官网展示版本号同步到 `0.2.3`。

## v0.2.2 - 2026-05-02

### Added

- 新增 `guanlan quality run`，把搜索排序、中文错配、阅读质量、趋势归并和 advisor 自然度纳入一键质量闸门；默认 `quick` 稳定可复跑，`--mode live` 可做网络探测。
- `read` 增加 `--trace`，输出 Jina/direct/search fallback 尝试、选中后端和正文质量评分。
- `hotnews` 增加 `--brief`，生成“今日水势简报”、来源分布、边界提醒和后续 research 查询建议。
- `research` 和 `prompt` 增加 `--advisor-style brief|decision|risk|strategy`，让 Agent 按不同任务组织建议骨架。

### Changed

- 搜索排序增加中文语境错配降权，减少中文口碑/产品查询混入无关英文结果。
- README 新增“本地大模型联网”专节，说明 Ollama、LM Studio、Open WebUI、MCP 和只读 HTTP 的接入方式。
- 官网展示版本号同步到 `0.2.2`。

## v0.2.1 - 2026-05-02

### Added

- 新增质量测试计划 `docs/quality-test-plan.md`，把搜索质量、热点时效、正文抽取、趋势归并和 advisor 自然度纳入可复跑质量闸门。
- 新增匿名遥测能力：CLI 与 MCP 可在显式配置 endpoint 后上报命令/tool 生命周期元数据，不包含 query、URL、正文、Cookie、Token 或本地路径。
- 新增轻量遥测采集脚本 `scripts/telemetry_collector.py`，用于自托管聚合使用深度、错误率、并发和留存面板。
- 更新三组观澜 logo 资产，改为更统一的朱砂方印视觉。

### Changed

- `research --advisor` 增加动态 briefing 和“自然作答骨架”，让 Agent 能把证据边界转化成更自然的回答，而不是机械复述规则清单。
- `read "URL" --format json/context` 现在对单 URL 生效，便于 Agent 和脚本稳定解析网页正文。
- 网页阅读增强国内老站编码处理：支持按 HTTP/meta charset 解析，并对 GBK/GB2312/GB18030 页面做兜底。
- Jina Reader 若返回明显乱码，会被视为弱读取并触发直连降级。
- 热榜趋势归并收紧相似度规则，降低通用中文 bigram 导致的错聚类风险。
- `guanlan status` 增加匿名遥测状态展示，并避免缓存目录未创建时提前返回。

## v0.1.14 - 2026-05-02

### Changed

- 移除对外独立的理念说明文档，不再把底层设计判断做成显性入口。
- README 保留更低调的观澜表达，把信源身份、证据边界、中文平台语境和“先辨水势”的判断融入主文档。
- 中文文档入口移除对应链接，避免用户看到一份过度解释的内部设计稿。

## v0.1.13 - 2026-05-02

### Added

- 新增 `guanlan route "query"` 与 MCP `guanlan_route`，输出需求路由、意图、证据角色、优先 scope、推荐站点、兜底范围和边界提醒。
- 新增 `guanlan/router.py` 和 `guanlan/source_taxonomy.py`，把需求识别和信源价值拆成可解释的本地启发式结构。
- 新增 `guanlan serve`，提供默认绑定 `127.0.0.1` 的只读 HTTP 服务，覆盖 `/route`、`/search`、`/research`、`/read`、`/hotnews`、`/archive/search`。
- 新增热榜跨源趋势归并：`guanlan hotnews today --trends` 可输出多源趋势簇。
- 新增 `guanlan archive ingest-search "query"`，把一次 research 的精选代表证据沉淀进本地知识库。
- `archive export` 增加 RAG 字段和 `--domain`、`--source-type`、`--topic` 过滤。
- 新增只读插件生态入口：`guanlan plugin list/register/template`，方便企业内部搜索 connector 接入 `search --backend plugin:name`。
- 新增 `guanlan eval scenarios`，提供比较普通 web_search 与观澜证据包的中文语境评估集。

### Changed

- `search --trace` 展示 route plan，并把路由与结构化 source card 纳入评分解释。
- `research` 会把 route 优先源与 open web 兜底一起纳入候选池，避免信源规则过窄。
- README、Agent 文档、Skill 文档同步 route、serve、plugin、archive/RAG、趋势归并和评估集用法。
- README 和中文入口同步 route、serve、plugin、archive/RAG、趋势归并和评估集用法。

## v0.1.12 - 2026-05-02

### Added

- 新增 `guanlan prompt "问题"`，直接生成适合 Ollama、LM Studio、Open WebUI 等本地模型使用的完整联网 Prompt。
- `search`、`research`、`read` 和 `read batch` 增加 `--format prompt`，输出“证据 + 回答规则 + 用户问题”的本地模型输入格式。
- `research` 增加精选代表证据层，从 50-100 条广搜候选池中挑出多 topic、多信源、多域名的代表材料。
- 新增 `guanlan mcp config`，输出可复制的 MCP 客户端配置，支持 `generic`、`claude`、`cursor`、`codex`、`openwebui` 口径。
- 新增 `docs/local-llm.md`，说明无联网本地模型如何通过 CLI、Prompt 和 MCP 接入观澜。

### Changed

- `research --format context` 默认优先输出精选代表证据，而不是把完整候选池直接塞给模型。
- 直连网页阅读继续加强正文去噪，过滤登录、APP、推荐、相关阅读、评论、广告等页面噪声块。
- MCP `guanlan_search` 和 `guanlan_research` 增加 `prompt` 输出格式，方便支持 MCP 的本地 Agent 直接拿完整上下文。
- README、Agent 文档和本地模型指南同步本地模型联网用法。

## v0.1.11 - 2026-05-02

### Added

- README 增加观澜的产品定位表达：信源身份、中文平台孤岛、证据包、安全授权和动态观察。
- 新增本地大模型联网计划，覆盖 CLI 前置器、MCP 工具层、只读 HTTP 服务和 archive/RAG 路线，帮助 Ollama、LM Studio、Open WebUI 等无联网模型接入中文互联网证据。

### Changed

- Agent 指令层明确提醒：搜索、研究、热榜、回响和归档检索应优先使用 50+ 候选池，复杂研究可提高到 80-100，再由 Agent 筛选代表证据。
- `research --advisor` 从固定建议块调整为“助理视角规则”，输出证据边界、写作规则、可展开方向和响应边界，让调用 Agent 自行生成自然建议。
- MCP tool 描述同步提示扩大 limit，并明确 advisor 返回的是 evidence-bound writing rules，不是最终建议或用户真实意图。
- README 增加产品定位入口，并把观澜定位为面向 AI Agent 的中文互联网研究工具，而不仅是通用搜索封装。

## v0.1.10 - 2026-05-02

### Added

- 显性化“助理视角”能力：`guanlan research --advisor` 在研究证据包后追加谨慎假设块，覆盖可能意图、证据支持边界和下一步建议。
- MCP `guanlan_research` 增强 `advisor` 字段描述和工具说明，明确适用场景与边界，避免把假设性判断当作用户真实意图。

### Changed

- README、Agent 使用说明、Skill 文档和 Web 参考补充 `--advisor` 用法与安全边界，便于 Agent 在“要建议/要下一步/问为什么搜这个”场景默认使用。
- MCP 回归测试增加对 `advisor` 描述文本的断言，防止后续文案回退成隐性能力。

## v0.1.9 - 2026-05-02

### Changed

- 将 CLI 搜索默认候选池从 8 提升到 50，避免 Agent 只基于少量结果做排序和归纳。
- 将研究证据包各 preset 默认搜索量统一提升到 50，MCP `guanlan_research` schema 上限提升到 100。
- 将本地知识库 `archive search/list` 默认结果提升到 50，MCP `guanlan_archive_search` 上限提升到 100。
- 将 `hotnews` 默认热榜条数提升到 50，MCP 上限提升到 100；今日多源聚合单源抓取上限同步提高，避免 50 条请求被单源上限截断。
- 将 `read` 和 `archive add` 的搜索兜底默认结果提升到 20，MCP `fallback_limit` 上限同步提升到 20。
- 将 `pulse` 默认公开样本池提升到 50，MCP 上限提升到 100。
- 将 V2EX、雪球 channel 的 hot/search 默认 limit 上调到 50。

### Added

- 新增 `guanlan.limits` 统一维护 CLI、MCP、内部函数的默认结果数和 schema 上限。
- 增加 CLI、MCP、热榜聚合和 research 默认 limit 回归测试，防止后续默认值回落。

## v0.1.8 - 2026-05-02

### Added

- 增加搜索质量画像 `query_quality`，识别政策、地方、电商、财经、技术和口碑等查询意图。
- 搜索排序增加 `intent_fit` 与 `source_quality` 因子，不同查询意图会偏好不同信源类型。
- `guanlan search --trace` 增加 query quality、命中数和质量警告，帮助 Agent 解释排序原因。
- 时效性识别补充“今年”“近24小时”“近48小时”等时间窗口。
- 增加 `tests/fixtures/search_quality/scenarios.json`，用固定样例回归搜索排序质量。
- 新增 `docs/roadmap.md`，记录后续版本路线、验收标准和暂不做事项。

### Changed

- README 的 trace 说明补充 `query_quality`，文档区新增路线图入口。
- 版本同步到 `0.1.8`。

### Verified

- 搜索质量 fixtures 覆盖政策类和电商类排序。
- 针对性测试覆盖质量画像、trace、时效性窗口和搜索排序。

## v0.1.7 - 2026-05-01

### Added

- `guanlan hotnews` 默认入口改为 `today`，聚合百度热搜、微博热搜、B站热门视频、IT之家 RSS 和 V2EX 热门。
- 新增原生公开热榜源：`weibo`、`bilibili`、`ithome`。
- `today` 多源聚合会 round-robin 合并各源结果，并容忍单个公开端点失败。
- MCP `guanlan_hotnews` 默认源同步为 `today`。

### Changed

- README、Agent 使用说明、skill 和 AGENTS.md 更新为 `today` 优先的热榜路径。
- 微博和 B站单源标记为 `best-effort`，避免对公开端点稳定性过度承诺。

### Verified

- 新增测试覆盖微博、B站、IT之家、`today` 聚合和 NewsNow fallback。
- `guanlan hotnews today --limit 5 --json` 在当前环境可返回多源结果。
- 版本同步到 `0.1.7`。

## v0.1.6 - 2026-05-01

### Changed

- README、Agent 使用说明和 skill 搜索参考补充 NewsNow 可选热榜增强入口。
- 热榜说明区分原生稳定源 `baidu/v2ex` 与 `newsnow:<source>` best-effort 增强源，避免把外部后端误认为原生稳定能力。
- 文档补充 `newsnow-base-url` 配置方式，提示公共 NewsNow 不稳时可切换自有 endpoint。

### Verified

- 复用已有 NewsNow backend、source catalog、CLI 配置和测试覆盖。
- 版本同步到 `0.1.6`。

## v0.1.5 - 2026-05-01

### Added

- `doctor --trace` 和 `status` 增加 `readiness` / `verification` 展示，区分 `verified`、`backend-ready`、`best-effort` 和 `unavailable`。
- `status` 增加“就绪”和“验证”列，避免把后端存在误读为端到端稳定。
- 增加安装与发布 smoke 脚本 `scripts/release_smoke.sh`，覆盖 `pip install .`、可用时的 `pipx install .`、`guanlan --version`、`guanlan install --env=auto` 安全预演和 `guanlan status`。
- 增加版本一致性测试，校验 `pyproject.toml` 与 `guanlan.__version__` 保持一致。
- 增加直连 HTML 正文抽取测试，覆盖导航、页脚、登录按钮等噪音过滤。
- `research --advisor` 增加谨慎辅助判断，输出意图假设、证据支持、证据边界、场景化建议和下一步行动。
- MCP `guanlan_research` 增加 `advisor` 参数，可把辅助判断一起输出给 Agent 上下文。

### Changed

- 微信公众号能力口径改为诚实模式：检测到 Exa、WechatSogou 或 Camoufox 只报告 `backend-ready / unverified / best-effort`，不再因为 Exa 存在就返回 `ok` 或暗示端到端稳定。
- `read --backend direct` 的 HTML 抽取增加正文候选选择、页面 chrome 清理和噪音行过滤，降低导航、页脚、登录/分享按钮混入正文的概率。
- 知乎热榜口径降级为明确的 `experimental`，失败时提示 `site:zhihu.com` 搜索 fallback。
- README、安装文档和 Agent 文档明确 CLI-first，MCP 只是 Agent/平台集成的可选路径。
- README 增加“当前最稳能力”小节，只列公开搜索、白名单 scope、网页阅读、稳定热榜、研究证据包和本地知识库。
- 微信、知乎、小红书、微博等高关注渠道增加现实预期说明。

### Verified

- 针对性测试已覆盖 doctor/status、微信口径、知乎 fallback、正文抽取、advisor/MCP、版本一致性和 release smoke 脚本。
- `ruff check .` 通过。
- `pytest -q` 通过，`172 passed`。
- `uv build` 成功生成 `guanlan-0.1.5` wheel 和 sdist。
- `scripts/release_smoke.sh` 通过，验证 `pip install .`、可用时的 `pipx install .`、CLI 入口和 `status`。

## v0.1.4 - 2026-05-01

### Added

- 增加时效性搜索识别：`最近`、`近期`、`热点`、`热搜`、`最新`、`快讯`、`本周`、`今天` 等词会触发时间窗口。
- 搜索请求会在时效性意图下补当前年月或具体日期，帮助上游搜索收束时间线。
- 搜索排序增加 `recency_boost` 与 `stale_penalty`，优先近期结果，降权明显陈旧内容。
- `--trace` 增加结果日期、窗口大小、是否落入窗口等时效性解释。
- 增加测试覆盖，避免英文子串误触发时效搜索，例如 `knowledge` 不应被 `news` 误命中。

### Changed

- `pyproject.toml`、`guanlan.__version__` 和 `uv.lock` 同步到 `0.1.4`。
- README 和 Agent 文档补充近期热点搜索使用说明。

### Verified

- `ruff check .` 通过。
- `pytest -q` 通过，`163 passed`。
- `uv build` 成功生成 `guanlan-0.1.4` wheel 和 sdist。
- GitHub release workflow 成功发布 PyPI `guanlan 0.1.4`。

## v0.1.3 - 2026-05-01

### Added

- 增加安全版话题回响分析 `guanlan pulse`。
- `pulse` 默认基于公开搜索摘要输出讨论倾向、关键词信号、争议点、来源分布和边界提醒。
- MCP 工具面增加 `guanlan_pulse`。
- 增加 `pulse` 单元测试和 MCP 测试。

### Changed

- README、Agent 使用说明和 skill 文档补充 `pulse` 使用方式。
- 发布自动化文档更新到 `0.1.3`。

## v0.1.2 - 2026-05-01

### Added

- 增强 `read` 自动降级路径：Jina Reader 不稳时可回退到 direct HTML 或搜索兜底上下文。
- 微信搜索路径补充可选依赖与 Sogou WeChat backend 说明。
- 增加更多 `webtools` 测试，覆盖缓存、批量读取、fallback 和搜索解释。

### Changed

- README 的安装文档改为更适合小白和 Agent 使用的路径。
- 更新发布工作流与依赖锁定文件。

## v0.1.1 - 2026-05-01

### Added

- 增加来源分布诊断 `--source-chart`，用 ASCII 图展示来源类型和域名分布。
- 增加本地知识库能力：`guanlan archive add/search/export`。
- MCP 工具面增加本地知识库搜索入口。
- 增加 PyPI 发布和 Homebrew tap 自动更新 workflow。

### Changed

- README 和 Agent 文档补充来源分布、本地知识库和发布自动化说明。
- 版本同步到 `0.1.1`。

## v0.1.0 - 2026-05-01

### Added

- 观澜第一版发布。
- 确立 CLI-first 的中文互联网研究工具定位。
- README 改为中文主文档，重写项目表达、设计原则、能力图谱、安装方式和使用场景。
- 增加 MIT License、NOTICE 和来源说明。
- 建立基础版本元数据与项目发布骨架。
