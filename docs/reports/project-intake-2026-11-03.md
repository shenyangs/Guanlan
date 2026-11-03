# 2026-11-03 外部项目调研与本轮更新

本轮优先接入 Defuddle 作为观澜的可选本地正文提取器，补充公开 HTML 到 Markdown 的读取能力。本轮以 v0.10.13 接入 CLI、MCP、HTTP、研究与站点代表页读取，并同步操作文档、来源说明与官网。

## 候选项目与取舍

核验时间为 2026-11-03。“近期更新”依据项目发布记录；这些项目并非都在近期首次创建。下表的适配判断是结合观澜现有架构作出的工程判断，不是跨项目性能排名。

| 项目与核验版本 | 近期变化与能力 | 与观澜的结合点 | 本轮决定 |
| --- | --- | --- | --- |
| [Defuddle 0.19.6](https://github.com/kepano/defuddle/releases/tag/0.19.6)，2026-10-24，MIT | 面向正文提取并支持 Markdown；该版本补充不安全 URL、事件处理属性和 Markdown 内 HTML 的处理修复 | 让代码块、表格、列表、元数据和相对链接在技术资料读取中保留下来 | 接入显式 `defuddle` 后端；npm 独立安装 |
| [Trafilatura 2.3.1](https://github.com/adbar/trafilatura/releases/tag/v2.3.1)，2026-10-06，Apache-2.0 | Python 正文与元数据提取，支持 Markdown；该版本包含代码相关的去重及行内代码修复 | 适合未来验证无需 Node.js 的本地提取方案 | 保留为候选，先验证单一新增提取器，避免同轮引入两套解析语义 |
| [Scrapling 0.5](https://github.com/D4Vinci/Scrapling/releases/tag/v0.5)，BSD-3-Clause | 涵盖抓取、浏览器会话与爬虫；该版本继续扩展浏览器和抓取能力 | 可参考公开动态页的结构化读取，但需要单独评估会话、资源和执行边界 | 本轮暂不引入，功能范围超出单页正文提取 |

项目原始说明和许可证见 [Defuddle](https://github.com/kepano/defuddle)、[Trafilatura](https://github.com/adbar/trafilatura)、[Scrapling](https://github.com/D4Vinci/Scrapling)。Defuddle 的来源与独立安装方式已登记到 `docs/SOURCE_ATTRIBUTION.md` 和 `NOTICE`，没有复制上游源码进仓库。

## 本轮实现

新增 `guanlan/defuddle_reader.py`，观澜先按现有公开 URL 和重定向策略下载页面，再将 HTML 通过 stdin 交给独立 Node.js 进程转换。实际核验 npm 包为 `defuddle@0.19.6`，兼容范围限定在 `>=0.19.6,<0.20`。

- CLI `read --backend defuddle`、MCP/HTTP `backend=defuddle` 均可使用。
- 研究与站点导航等代表页读取支持 `--read-backend defuddle` / `read_backend=defuddle`。
- 延用 `quality_report`、`backend_capability`、`extract_contract` 和正文截断契约；提取出文本不直接等于可引用证据。
- 缺少可选依赖、版本不符、非 article 模式会给出明确错误；显式选择此后端时，不自动转用其他读取器。
- README、完整手册、Agent 操作指南、仓库与随包技能中的操作约定已同步。

选型依据是能力契合度、变更范围、真实包验证和下述六页对照；本次样本不构成跨站点质量胜率排名。

## 使用方式与限制

在具有新源码的环境中，安装 Node.js 后执行：

```bash
npm install -g defuddle@0.19.6
guanlan read "https://docs.python.org/zh-cn/3/tutorial/controlflow.html" --backend defuddle --format json
```

MCP/HTTP 宿主须能在同一 PATH 中找到 `node` 与 `defuddle`。Python 包不捆绑 npm 运行时，默认 auto 仍使用 Jina/direct。

该后端仅支持 `extract=article`。HTML 输入上限 2 MiB，提取结果上限 4 MiB，解析最多 15 秒，Node 堆内存限制 256 MiB；超时或调用被中断时回收子进程。解析时禁用异步补抓及补充 fetch，不运行页面脚本；这不是操作系统网络沙箱。动态页渲染、登录页面、浏览器会话与视频字幕不属于本轮能力。

## 同一 HTML 的读取对照

固定选取六个公开页面。观澜下载一次 HTML，再让 direct 与 Defuddle 解析同一输入，输入哈希及指标留在 [原始指标](read-backends-2026-11-03.json)。Jina 使用原有托管兼容模式，独立取页，因此其耗时不能直接与本地解析耗时比较。没有使用浏览器会话、Cookie 或私有页面。

| 页面 | direct 字符数 | Defuddle 字符数 | Defuddle 结构观察 |
| --- | ---: | ---: | --- |
| [Python 中文控制流教程](https://docs.python.org/zh-cn/3/tutorial/controlflow.html) | 18,101 | 24,235 | 保留代码块与链接；人工检查 `fib` 示例的缩进，direct 中该示例已变成无缩进的散行 |
| [MDN 中文 table 文档](https://developer.mozilla.org/zh-CN/docs/Web/HTML/Reference/Elements/table) | 1,162 | 17,141 | 保留 11 行 Markdown 表格；direct 返回的片段缺少这部分结构 |
| [Go 入门教程](https://go.dev/doc/tutorial/getting-started) | 5,443 | 5,923 | 保留嵌套代码块与 9 个正文链接 |
| [Cloudflare Workers 介绍](https://blog.cloudflare.com/introducing-cloudflare-workers/) | 17,110 | 18,228 | 保留标题、3 个代码块和 16 个正文链接 |
| [国务院人工智能发展规划](https://www.gov.cn/zhengce/content/2017-07/20/content_5211996.htm) | 6,696 | 20,454 | 返回更长的正文；长度本身不能证明完整性或准确性 |
| [Defuddle GitHub 项目页](https://github.com/kepano/defuddle) | 12,542 | 13,364 | 两者均触发现有 `forbidden` 标记，正文不可直接引用；没有为样本放宽质量规则 |

本轮 direct 本地解析约 0.02–0.15 秒，Defuddle 含 Node 冷启动约 0.19–0.42 秒，未包括共同的 HTML 下载时间。对技术文档的结构保留有明确收益，同时增加可选运行时和少量本地解析耗时，适合作为显式后端。

六个 Jina 首次读取均超时；按观澜超时规则各做一次 `cache_ttl=3600` 的有界重试，六次重试也均超时，结果单独记入 JSON。缺少可用 Jina 正文时，不能判断 Defuddle 比 Jina 提取更好，网络结果也不计入解析质量排名。

所有结构计数仅用于检查格式保留，不代表语义准确率。质量分数只反映现有可用性规则；MDN 的 direct 输出虽被打为 clean，仍可能缺少主要内容。强引用继续检查正文实际覆盖范围。

重跑方式（完整公开正文保存在指定的本地输出目录，仓库只记录指标）：

```bash
npm install -g defuddle@0.19.6
uv sync --extra dev
uv run python scripts/compare_read_backends.py --output-dir /tmp/guanlan-read-comparison
```

本次读取发生在 0.10.12 基线加上新后端实现、尚未同步版本号的候选源码上；最终发布包版本为 0.10.13。指标明确保留实测版本，不改写成发布后实测。

## 验证与交付边界

新增 22 项提取器测试，覆盖真实 npm 解析、中文与代码缩进、表格、相对链接、噪声清理、依赖与版本错误、编码与最终 URL、输入上限、公开 URL、逐跳重定向检查、进程超时及中断回收、引用与截断判断、CLI/MCP/HTTP 一致性和 map 代表页读取。相关回归组已通过 141 项；完整测试通过 1,162 项、跳过 1 项。测试 PATH 中包含临时安装的 `defuddle@0.19.6`。

```bash
uv run pytest -q tests/test_defuddle_reader.py tests/test_webtools_read.py \
  tests/test_jina_reader.py tests/test_contract_docs.py tests/test_webtools_cli.py \
  tests/test_mcp_server.py tests/test_site_map.py tests/test_tool_invocation.py
scripts/release_gate.sh
```

发布使用独立工作区，从已提交的 0.10.12 基线应用本轮补丁。原工作区中其他未提交的宿主 API、执行上下文、搜索、归档与安全改动不混入本次发布。Defuddle 后端只依赖已提交的公开 URL 策略，不依赖这些未发布模块。
