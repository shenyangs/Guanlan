# 垂直检索和专题

## 查询选择

意图明确时直接走对应渠道。复杂或多义问题先核对实际主体和动作。需要说明选择理由时看以下命令返回的元数据。

```bash
guanlan route "公开问题" --json
guanlan sources explain "公开问题"
guanlan workflow "公开问题" --json
guanlan research --list-presets
guanlan recipe list
```

## 按领域选一条

```bash
guanlan search "研究生 招生简章" --scope university --limit 80 --trace
guanlan search "台风 路径" --scope weather_disaster --limit 80 --trace
guanlan search "电影 票房 评分" --scope entertainment --limit 80 --trace
guanlan search "公告 财报" --scope finance_disclosure --limit 80 --trace
guanlan stock plan "公司名 股价 财报 公告"
guanlan search "开发者平台 更新" --scope tech_dev --limit 80 --trace
guanlan search "WPS AI 办公" --scope wps_office --limit 80 --trace
guanlan feeds curated --category ai --limit 80 --json
guanlan feeds ai-official --limit 80 --json
guanlan feeds arxiv --keyword "paper topic" --limit 80 --json
```

财经先核对交易市场、代码、币种和数据时点。区分结构化行情、公告、媒体分析和预测。灾害、赛程、考试等时效题先找主管机构实时材料。技术和 AI 问题补查对应 RSS 或官方发布流，核实实际版本。论文可补查 arXiv，明确预印本身份与可读范围。

## 热点与研究

```bash
guanlan hotnews today --limit 80 --trends
guanlan pulse "讨论主题" --limit 80 --read-top 1 --format json
guanlan yinshen "选题" --limit 80 --angles 6 --format context
guanlan research "专题" --limit 80 --read-top 2 --format context
guanlan compare "甲" "乙" --focus "价格 功能" --limit 80 --format context
guanlan timeline "事件" --limit 80 --format context
guanlan dossier "对象" --limit 80 --format context
guanlan investigate "需要多来源验证的复杂问题" --limit 80 --format context
```

热点结合榜单和原始报道，区分事件日期和上榜日期。`pulse` 用于样本观察，`yinshen` 用于选题。最后五条重型工作流只选一条。比较对象只填名称，维度放在 `--focus`。强时效问题不要拿旧缓存代替本期证据。第二轮只补缺少的角色、站点或时间段，缺口仍在就如实说明。
