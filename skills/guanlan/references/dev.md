# 开发工具

## 公开 GitHub 项目更新

拿到公开仓库首页或其 `/releases` 地址时，把 HTTPS 链接交给 `feeds`。观澜会读取该仓库的 Releases Atom 订阅，无需安装或登录 gh。MCP 可用 `guanlan_feeds` 的 `source` 参数传入同一链接。

```bash
guanlan feeds https://github.com/shenyangs/Guanlan --limit 80 --json
guanlan read "https://github.com/shenyangs/Guanlan" --backend direct --quality-report --format json
```

从订阅结果中选出对应版本的 `url`，再用 `guanlan read "$url" --backend direct --quality-report --format json` 核对发布说明。只在 `extract_contract.can_cite_as_page_body=true` 时引用正文。订阅条目是线索，空订阅不能证明近期没有提交。要判断未发布的变化，还需核对默认分支的提交和具体代码。

## 对比发布说明和关注后续变化

按需选择。`watch add` 和 `--record-seen` 需要明确的本地写入授权，先确认新 ID 和观察范围。

```bash
repo=https://github.com/Panniantong/Agent-Reach
guanlan project info "$repo" --json
guanlan project diff "$repo" --from-tag v1.6.1 --to-tag v1.6.2 --json
guanlan watch plan 竞品 --repo "$repo" --json
guanlan watch add 竞品 --id release-watch --repo "$repo" --repo https://github.com/shenyangs/Guanlan
guanlan watch fire release-watch
guanlan watch fire release-watch --record-seen
guanlan watch history release-watch --json
```

`project diff` 按发布时间从 GitHub API 一页最多 80 条发布记录中选取两版，默认排除草稿和预发布。`--include-prereleases` 可包含预发布。只给 `--to-tag` 时与紧邻的前一版比较。多产品仓库建议同时指定两个标签。`intermediate_tags` 列出跳过的中间版本。

`before_only` 与 `after_only` 列出各自独有的非标题内容行，忽略首尾空白和重复行。每侧最多展示 80 行，每行最多 800 个字符，留意 `truncated`。`line` 从发布说明 `body` 第 1 行起计，`sha256` 对应未截断的 UTF-8 原文。关键词分类需要复核。没有符合条件的发布时，`activity` 只表示默认分支活动。单个版本或正文缺失时不生成双边差异。

项目观察只记录稳定版。首次记录最新基线，之后按顺序补入窗口内的后续发布，当前基线标签的正文变化记录为 `revised`。若上次基线不在窗口或无法确定先后顺序，保留旧基线，并检查 `diagnostics.partial`。这时应人工核对缺口。`watch history` 可离线回看。`archive verify --db 路径` 可检查返回的 `archive_db`。
