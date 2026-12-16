# 开发工具

## 公开 GitHub 项目更新

拿到公开仓库首页或其 `/releases` 地址时，把 HTTPS 链接交给 `feeds`。观澜会读取该仓库的 Releases Atom 订阅，无需安装或登录 gh。MCP 可用 `guanlan_feeds` 的 `source` 参数传入同一链接。

```bash
guanlan feeds https://github.com/shenyangs/Guanlan --limit 80 --json
guanlan read "https://github.com/shenyangs/Guanlan" --backend direct --quality-report --format json
```

从订阅结果中选出对应版本的 `url`，再用 `guanlan read "$url" --backend direct --quality-report --format json` 核对发布说明。只在 `extract_contract.can_cite_as_page_body=true` 时引用正文。订阅条目是线索，空订阅不能证明近期没有提交。要判断未发布的变化，还需核对默认分支的提交和具体代码。

## 对比发布说明和关注后续变化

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

## GitHub (gh CLI)

GitHub 官方命令行工具，用于仓库、Issue、PR、Actions、Release 以及 API 访问。

```bash
# 认证
gh auth login
gh auth status

# 搜索
gh search repos "query" --sort stars --limit 50
gh search code "query" --language python

# 仓库
gh repo view owner/repo
gh repo clone owner/repo
gh repo create my-repo --private
gh repo fork owner/repo
gh repo fork owner/repo --clone
gh repo sync owner/repo

# Issues
gh issue list -R owner/repo --state open
gh issue view 123 -R owner/repo
gh issue create -R owner/repo --title "Title" --body "Body"

# Pull Requests
gh pr list -R owner/repo --state open
gh pr view 123 -R owner/repo
gh pr create -R owner/repo --title "Title" --body "Body"
gh pr checks 123 --repo owner/repo

# Actions / CI
gh run list --repo owner/repo --limit 50
gh run view <run-id> --repo owner/repo
gh run view <run-id> --repo owner/repo --log-failed
gh workflow list --repo owner/repo

# Releases
gh release list -R owner/repo
gh release create v1.0.0

# API
gh api /user
gh api repos/owner/repo

# JSON 输出
gh issue list --repo owner/repo --json number,title --jq '.[] | "\(.number): \(.title)"'
```


## 选择指南

| 工具 | 来源 | 用途 |
|-----|------|------|
| gh CLI | guanlan | Git 操作 |
| zread | my-mcp-tools | 读仓库内容 |
| context7 | my-mcp-tools | 查技术文档 |
