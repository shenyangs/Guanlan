# 网页、目录与长期观察

## 动态页与原文

```bash
guanlan read URL --question "关键词" --format json
guanlan diagnose page URL
guanlan read URL --backend direct --no-fallback-search --format json
guanlan map URL --include '/docs/*' --check 价格 --read-top 2 --format json
```

先读用户指定的公开网址。公众号链接走公开正文提取。先看 `read_outcome`、`extract_contract` 和截断情况。失败先诊断，每个 URL 最多公开读取两次。根据建议改查结构化来源或定向搜索。目录有官方总数才传 `--expected-count`，报告缺页。引用表格时核实表头和脚注。

正常读取保持默认策略。已有可用 Defuddle 时可显式选择 `--backend defuddle` 保留公开 HTML 的表格或代码。它不负责渲染或登录。禁止转发 Cookie、注入脚本或用其他手段绕过验证。需要可见页时请用户确认具体页面、只读用途和范围。等待实际内容稳定，只提取已授权可见字段，说明浏览器补证来源。私人页面需单独授权，避免自动归档。

## RSS、监测与归档

```bash
guanlan feeds "https://example.org/feed.xml" --limit 80 --json
guanlan feeds watchlist --watchlist PATH --limit 80 --json
guanlan watch plan "公开主题" --json
guanlan watch fire ID --limit 80 --json
guanlan watch fire ID --fact-url URL --json
guanlan archive search "关键词" --limit 80 --format context
guanlan archive diff OLD_SNAPSHOT NEW_SNAPSHOT --json
```

固定源用 RSS 或订阅清单，主题监测先规划。已有任务 `fire` 默认预览。`--fact-url` 独立核查指定页价格、日期和版本。有明确保存要求才加 `--record-seen` 建立或推进基线。定时执行需另行配置。断网可查已有本地归档，标明快照日期和时效限制。不得擅自持久化浏览记录、批量采集账号页或外发资料。
