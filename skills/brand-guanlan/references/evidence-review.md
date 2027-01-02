# 交付前复核

## 用本机脚本检查日报

在 Skill 目录运行。脚本只用 Python 3.10 及以上版本的标准库，只读输入，默认输出 JSON，可用 `--format markdown` 生成人工复核单。单独传入日报便可检查缺口。下列命令示范如何向全新工作目录保存公开查询结果。`URL` 换成日报条目原网址，多个页面分别保存，用多次 `--read` 传入。

```bash
guanlan daily "品牌名" --edition brand --time-window 3d --search-limit 80 --limit 12 --read-top 1 --format json > daily.json
guanlan read URL --question "承诺 适用范围" --no-fallback-search --format json > read-1.json
python3 scripts/brief_check.py daily.json --read read-1.json
python3 scripts/brief_check.py daily.json --read read-1.json --rolling-24h --format markdown
```

也可用 `python3 scripts/brief_check.py < daily.json`。默认成功输出复核表时返回 0。加 `--strict` 后如有任一待查项返回 1。文件或格式错误返回 2。该程序只检查 `daily_report_v1.items` 正选列表，序号从 1 开始。候选总数、备选、压缩展示数量和独立证据数各有不同。

需要滚动 24 小时时，先用 `3d` 收集，再用 `--rolling-24h` 以报告生成时刻 `generated_at` 为终点核对。v0.11.2 的 `24h` 初筛按自然日判断，昨天深夜的报道可能漏掉。脚本只会缩小正选范围，补不回未入选的报道。缺时刻或时区时回原站核实。权威更新也要另查发布方原页。

| 输出 | 处理 |
| --- | --- |
| `editorial_health` 和 `issues` | 先读报告中的警告与失败渠道。阻塞或覆盖不足时交内部缺口说明。仅一个层级或同一网站（`same_host_check_independence`）时补查独立出处。两个层级也可能同源。 |
| `background`、`date_unknown`、`future`、`time_or_zone_unknown`、`outside_or_uncertain`、`cross_midnight_recheck` | 移至背景或核实首发时间。24h 窗口须有时区和时刻，跨日以原文为准。 |
| `duplicate_url`、`check_reprint`、`same_body` | 同网址合并，与已入选复核的条目同标题时核查首发和署名。已定位且符合其他条件的 A/B 正文去掉阅读器元数据与空白后，至少 120 字且完全相同才标记同文。改写转载需人工查。 |
| `lead_only`、`missing_url` | 社区故事、搬运或缺网址的材料单列，不进事实摘要。 |
| `no_citable_body`、`locate_passage` | 补读原文并带上 `--question`。搜索摘要、导航页和兜底均不能代替正文。 |
| `quote_mismatch`、`body_unverified`、`body_missing`、`body_changed`、`not_in_selection` | 核对原网址、正文授权字段、引句行号与表头。同一网址出现两份不同正文时，暂停合并行号，重新对应原页，勿拼接。 |
| `for_manual_review` | 能定位到原文的当期 A/B 候选。按 `lines` 回原始读取结果看上下文。报告存在警告时优先处理警告。 |

A 可能是监管、官方或当事方，B 可能是媒体、行业或开发者，C 是社区样本，D 是弱线索。分层由检索系统推断。检查原始发布者、转载来源和品牌隶属关系，尤其要识别官方稿被多个媒体转发的情况。脚本无法判断语义、否定、主体归属、事件真伪、法律责任或可否发布。

## 复核示例（虚构）

待审句“全国所有门店即日起免费换新”。假设有三份材料。

| 材料 | 可支持 | 缺口 |
| --- | --- | --- |
| 甲品牌 6 月 3 日公告第 2 条“6 月 8 日起，上海直营店开放符合条件的 A 型号免费换新” | 起始日、城市、渠道、型号、附条件 | 未覆盖其他城市和加盟店 |
| 两家媒体 6 月 4 日同文转载，标题写“全国换新” | 该说法出现过 | 两篇同源，正文仍引上述公告 |
| 6 月 5 日帖子称有门店拒绝受理 | 存在一条待核反馈 | 门店身份、购买凭证及适用条件未知 |

截至 6 月 5 日，建议暂缓原句。可送审的表述为“据甲品牌公告，6 月 8 日起，上海直营店将为符合条件的 A 型号提供免费换新”。请渠道团队在扩大表述前核实门店清单与资格细则。客服团队跟进个案，不据此认定承诺落空。真实交付在每项事实后附原链接和原文位置。
