# 按任务选择取证步骤

以下命令是互相独立的示例。将名称、网址、ID 和问题换成公开对象。只执行当前任务需要的分支。需要保存结果时使用本次任务的新文件，避免覆盖已有材料。

## 1. 品牌早报与交接

```bash
guanlan daily "品牌名 产品线" --edition brand --time-window 3d --search-limit 80 --limit 12 --read-top 2 --format json
```

口碑版选 `reputation`，市场版选 `market`。时间窗可选 `today`、`24h`、`3d`、`7d`。`--limit 12` 控制成稿条数。检查 `diagnostics`、`editorial_health`、`source_health`、`storylines`、`editorial_decisions` 和每条时间证据。需要滚动 24 小时时，用 `3d` 初筛后按[日报复核步骤](evidence-review.md)执行 `--rolling-24h`，避免自然日分组漏掉昨晚的材料。日历日期或“近日”不足以判定时刻。以原发布时区核对，再换算团队时区。按事发日期排事件，另记传播日期。旧事件今天被转载时，只将传播变化列作新动态。

有同口径本地日报才用 `--compare-days 7` 对照 `history_delta`。写入历史需获准后加 `--record-history`，用 `--history-path` 隔离项目。没有历史就标“首轮观察”。交付最多三条影响决策的变化、当天待核和下次检查条件。`--format im` 仅生成文本。

## 2. 口碑与投诉

```bash
guanlan pulse "品牌名 型号 售后 体验" --profile china --limit 80 --read-top 1 --format json
guanlan research "品牌名 型号 退款 处理进展" --preset reputation --limit 80 --read-top 2 --format context
```

快查选第一条，专题选第二条。先看 `samples` 的来源和原帖，再看 `readings` 是否读到正文。`stance`、正负词频和 `tendency` 只用于挑选待核样本，逐一核实否定、反讽和转述。正反两侧分别寻找“故障/投诉”和“解决/恢复”证据。把一位用户的首帖、补充、客服回应和搬运合并到同一案例，保留时间顺序。按版本、地区、渠道、问题和是否解决归组。标明可见渠道、去重样本数和反例。只有单个平台时写“在该平台样本中”。不从候选条数推断投诉率、市场份额或情绪占比。

## 3. 危机时间线与回应

```bash
guanlan timeline "品牌名 事件 回应 更正" --limit 80 --read-top 2 --order asc --format json
guanlan search "品牌名 事件 通报" --site gov.cn --limit 80 --trace --json
```

监管记录关系到结论时才补第二条，按实际管辖机构调整站点。先检查 `timeline_quality`。逐条回读 `events`，确认日期对应的事件。将 `undated_evidence` 单列待核，`background_events` 只用作背景。先溯源首发，再读当事方原文和后续修订。每项记录发生时间、公开时间、首次看到时间、发言主体、原话、后续更正。删除的帖子只记“当前无法核验”。发现多个相互矛盾的版本，保留双方依据、未解决条件与可能改变结论的下一份材料。

给值班同事的交接按下面的顺序写。每条附公开链接和对应原句，不给未经核实的截图加上肯定性标题。

| 看到的情况 | 建议动作 | 何时重新判断 |
| --- | --- | --- |
| 只看到单条投诉或多站同一通稿 | 合并为一件待核案例，交客服核对版本和渠道 | 出现独立案例、工单结论或原始公告 |
| 已有当事方回应，关键事实仍有冲突 | 给出双方原话和争议点，准备标明归属的待审稿 | 出现可验证的原件、修订或第三方记录 |
| 原文确认既有宣传语缺少条件 | 标出受影响页面和渠道，建议负责人暂缓使用并补齐条件 | 新稿和原件逐项核对完成，负责人同意 |

- 涉及人身安全、监管或重大指控时，优先交业务、法务或安全负责人核查，未经确认不复述个人细节和责任归属。
- 只有转述时，提议暂缓定性并给下一次复核触发点。已有权威更正时，在相同传播渠道列明原说法、更正范围、依据及对受众的影响。代拟发言只写已授权事实。

## 4. 宣传语、优惠条款和图文出处

```bash
guanlan read URL --question "套餐 生效日 适用范围" --no-fallback-search --format json
guanlan map URL --include '/support/*' --check 退订 --read-top 2 --format json
guanlan diagnose page URL
```

先读原页。已有 `research --format json` 结果时，查看 `claim_ledger.claims` 的 `scope`、`passage`、`citable`、`conflict_set` 与 `needs_verification`。冲突值并列，回读日期与条件，保留排除某个值的理由。没有台账时直接从原文核对，不为获取字段重复跑重型命令。核对表头、单位、含税口径、地域、试用门槛、到期价和脚注。`map` 用于多页目录，知道官方总数才传 `--expected-count`。页面空壳、登录或正文不可用时用 `diagnose page`，改查可公开读取的官方材料。未确认范围就缩小文案承诺。

```bash
guanlan open URL --json
guanlan find REF "适用范围" --json
guanlan click REF 7 --json
guanlan images --url REF --json
guanlan screenshot PDF_REF --page 2 --output terms-page-2.png
```

`REF` 取本次 `ref_id`。7 是本次链接编号的示例。PDF 页码从 1 开始，输出路径须未占用。快照会过期，交付原链接与页码。图像素材先查原站、发布时间和授权，不把相似图片当成授权或事件现场证明。

## 5. 竞品比较与合作尽调

```bash
guanlan compare "品牌甲" "品牌乙" --focus "定价 条款 售后" --limit 80 --read-top 1 --format json
guanlan dossier "合作方全称" --focus "主体 公开合作 历史争议" --limit 80 --format context
```

多对象用第一条，单对象用第二条。比较时先看 `shared_caveats` 和 `source_diversity_guard`，将 `comparison_table` 逐格对回 `subject_reports` 里的 `grounded_claims` 和原始证据。没有可引用原文的项留待补证。对象字段只填名称。按相同市场、时间、版本、套餐层级、购买渠道列矩阵，缺失项填“未核实”。仅对会改变判断的差异补读条款。合作方核查签约主体、同名混淆、品牌授权期限和公开更正。输出可用卖点、须补条件、建议暂缓三类，不将缺失项判作对方没有该能力。

## 6. 活动选题与媒体地图

```bash
guanlan yinshen "公开活动主题 用户场景" --limit 80 --angles 6 --read-top 1 --plan-only --format json
guanlan search "行业 主题 一线采访" --profile china --limit 80 --trace --json
guanlan sources explain "行业 主题 媒体报道"
```

`--plan-only` 仍检索基础主题，省去每个角度的深搜。先看 `base.evidence`，结合 `priority_shortlist` 选择与目标受众最相关的一项。检查 `angles` 里的 `deep_query` 是否只包含公开词，再对该方向执行定向检索。创意从有依据的候选角度里选一到两项，每项附受众问题、支撑案例、反例、适用渠道和需要补证的承诺。媒体地图从最近署名原稿归纳媒体、栏目、议题、原采访或转载、适合切入的问题。`sources explain` 只说明路由，不能证明某媒体已报道。不得收集私人联系方式或代发邀约。

## 7. 持续监测和变更

```bash
guanlan watch plan "品牌名 产品 上线 维护公告" --json
guanlan watch add "品牌名 产品 上线 维护公告" --id product-news
guanlan watch fire product-news --limit 80 --json
guanlan watch show product-news --include-seen --json
```

先预览计划，获准保存后才运行 `add`，使用未占用的 ID。已有任务直接预览 `fire`。只在同意建立或推进基线时加 `--record-seen`。`show --include-seen` 可核对去重记录。缺失同口径基线时不报告增长。创建任务不等于已有调度进程，不承诺自动推送。已有观察项可以传给 `daily --watch-id product-news`。

```bash
guanlan watch fire product-news --fact-url URL --json
guanlan feeds "https://github.com/OWNER/REPO" --limit 80 --json
guanlan project diff "https://github.com/OWNER/REPO" --json
```

`--fact-url` 用于普通关注项，单独核对指定页价格、日期和版本。首次获准记录后才有对比基线。`pages` 中的 `unavailable` 或 `no_comparable_evidence` 都不支持“没有变化”的结论。对照 `changes` 的前后引文和表头，排除版式变化。`new_fields` 只代表本次新识别的字段。

开源产品可看仓库发布流和版本差异，区分公告、已发布版本和实际可用范围。已有 `--repo` 关注项时用 `guanlan watch history REPO_ID --json` 离线查看已记录的版本与引文。该命令只查仓库记录。
