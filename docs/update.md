# 观澜更新指南

## 0.11.3 单文件在线安装

下载 [guanlan-install.pyz](https://github.com/shenyangs/Guanlan/releases/download/v0.11.3/guanlan-install.pyz)，按 [SHA256SUMS](https://github.com/shenyangs/Guanlan/releases/download/v0.11.3/SHA256SUMS) 核对。首次安装需要 Python 3.10 及以上、pip 和网络。无需密钥或订阅。旧安装器不会自己升级，请使用新文件。

- 首次安装可运行 `python3 -m venv .venv`，然后运行 `.venv/bin/python guanlan-install.pyz`。
- 旧版在虚拟环境中用 pip 安装时，在原环境运行 `python guanlan-install.pyz`。uv tool 用户用 `python3 guanlan-install.pyz --uv`。pipx 和 Homebrew 用户沿用原渠道。
- 网络波动时，每个程序或索引文件最多尝试 5 次。仍失败时，保留 `~/.guanlan/indexes/v1/downloads` 下的下载进度。恢复网络后在同一账号下重跑原命令即可。服务器不支持续传时可能重下当前文件。安装器核对完整文件长度和 SHA-256 后再使用。pip 和 uv 自行管理依赖下载。详见[断网和中断恢复实测](reports/index-recovery-0.11.3.md)。

## ZIP 离线与增量安装

常规安装已包含两套 Skill。运行 `guanlan skill --list` 查看名称，按需[选择或下载通用搜索和品牌传播 Skill](../skills/README.md)。升级 CLI 后，已复制到客户端的旧 Skill 需要单独更新。

从 [GitHub Release](https://github.com/shenyangs/Guanlan/releases/tag/v0.11.3) 获取文件和 [SHA256SUMS](https://github.com/shenyangs/Guanlan/releases/download/v0.11.3/SHA256SUMS)。选与当前安装渠道相符的一项，解压到空目录，在该目录执行。保持原来的用户账号和 Python 环境。无需注册、密钥或订阅。

| 场景 | 选择 | 命令 |
| --- | --- | --- |
| 原来在 Python 虚拟环境内用 pip 安装了 0.11.0 至 0.11.2 | [升级 ZIP](https://github.com/shenyangs/Guanlan/releases/download/v0.11.3/guanlan-0.11.3-upgrade.zip) | 在原环境运行 `python guanlan-install.pyz` |
| 原来使用 uv tool | [升级 ZIP](https://github.com/shenyangs/Guanlan/releases/download/v0.11.3/guanlan-0.11.3-upgrade.zip) | `python3 guanlan-install.pyz --uv`，uv 会刷新依赖 |
| 全新安装，能下载 Python 依赖 | [完整 ZIP](https://github.com/shenyangs/Guanlan/releases/download/v0.11.3/guanlan-0.11.3-complete.zip) | 在新环境运行 `python guanlan-install.pyz` |
| 断网全新安装 | [Mac 离线 ZIP](https://github.com/shenyangs/Guanlan/releases/download/v0.11.3/guanlan-0.11.3-offline-macos-arm64-cp312.zip) | 在新环境运行 `python guanlan-install.pyz` |
| 常规 PyPI、pipx、Homebrew 或 MCP 一键更新 | 原安装渠道 | 仍按下文全量重装，下载量与独立安装器不同 |

新环境可用 `python3 -m venv .venv` 创建，再运行 `.venv/bin/python guanlan-install.pyz`。Mac 离线包适用于 macOS 13 及以上的 Apple Silicon 和 CPython 3.12，包含基础依赖，不含 Python 本身、uv 或可选 MCP 组件。离线全新安装需预先取得这个包。安装器自动读取同目录文件，保留解压后的文件名和子目录。升级 ZIP 只带程序和差异，依赖完整的 0.11.0 至 0.11.2 基线。uv 的依赖缓存如果失效，可能另有下载。

默认同时更新程序和资料。已有兼容资料时可以先运行 `python guanlan-install.pyz --program-only`，再单独运行 `python guanlan-install.pyz --index-only`。0.11.0 的程序还不能读取独立资料目录，首次不可只更新索引。uv 用户在以上命令中都加 `--uv`。用原安装环境运行 `guanlan version` 和 `guanlan doctor --install-check`，长驻进程和 MCP 客户端需重启以读取新一代索引。

安装器在 `~/.guanlan/indexes/v1` 暂存、校验并切换只读资料。旧资料会保留，占用额外磁盘空间。下载中断、文件损坏或基线不符时不会自动改下整套资料。先重试，若提示需要修复，用完整 ZIP 或离线 ZIP 运行 `python guanlan-install.pyz --full`。完整重建比直接安装自带资料的标准 wheel 更耗 CPU。只从可信来源获取安装器，校验文件后再执行。安装器没有常驻更新服务，本地检索不触发索引下载。

维护者可在仓库根目录用以下命令生成安装器。输入为当前完整 wheel 和从旧版 wheel 的 `guanlan/data` 提取的资料目录。多个旧版可重复指定 `--base`。仅在准备了目标平台的依赖 wheel 时才加 `--wheels`。

```bash
python -m scripts.build_index_release dist/guanlan-0.11.3-py3-none-any.whl dist/index-assets --base dist/base-0.11.0 --archives dist/bundles
```

独立安装器内置清单及每个文件的大小和 SHA-256。未附同目录程序时，才会从版本对应的 GitHub Release 取文件。维护者也可以用 `--source` 指定本地目录或 HTTPS 镜像。发布时将 `dist/index-assets` 全部文件作为独立附件，不要混入 PyPI 分发目录。0.11.1 的基线实测见[独立索引验收](reports/zh-index-0.11.1.md)。

## 从早期版本升级

早期版本可以直接升级到最新版。请在原安装渠道全量重装一次，有 MCP 客户端的用户在完成后重新连接观澜 MCP。

| 安装渠道 | 全量重装命令 |
| --- | --- |
| uv | `uv tool install --force --upgrade --refresh --default-index https://pypi.org/simple 'guanlan[mcp]'` |
| pipx | `pipx install --force 'guanlan[mcp]'` |
| Homebrew | `brew update && brew reinstall shenyangs/tap/guanlan` |
| pip | 在原 Python 环境内运行 `python -m pip install --upgrade --force-reinstall 'guanlan[mcp]'` |

Homebrew 公式提供 CLI。需要 MCP 时，可用表中的 uv 命令安装 `guanlan[mcp]`，再把客户端指向 uv 安装的 `guanlan-mcp`。

升级后运行 `guanlan version` 和 `guanlan doctor --install-check`，核对客户端指向的 `guanlan-mcp` 路径。旧版 CLI 也可以运行 `guanlan check-update` 查询最新版本。

## 在 MCP 客户端中更新

v0.10.18 起，本地 `guanlan-mcp` 会后台检查版本。有更新时，支持显示 MCP 日志的客户端会收到通知，`guanlan_status` 的文字输出也会显示提醒。`GUANLAN_UPDATE_CHECK=off` 可关闭版本检查。

可以对 Agent 说「把观澜升级到最新版」。`guanlan_update` 会查询稳定版，安装时由客户端显示确认表单。核对目标版本和安装入口，勾选「确认升级」并提交。收到完成提示后，重新连接观澜 MCP，或重启 MCP 客户端以加载新版。

一键升级适用于 macOS 和 Linux 上使用 `guanlan-mcp` 启动的标准 uv、pipx 或独立 pip 虚拟环境安装。它需要客户端支持 MCP 表单确认。Windows、系统 Python、源码、`uvx`、定制安装和远程 MCP 请通过各自的安装渠道更新。

## Agent 全量更新协议

本文档写给正在维护本地安装的 Agent。更新观澜时默认走“全量更新”：
强制重装、刷新命令入口、核对版本和路径、运行最小 smoke。不要把 `brew upgrade`、
`uv tool upgrade` 或 `pipx upgrade` 这类增量升级当成首选路径，因为它们容易留下旧入口，
导致 Agent 实际调用的不是刚发布的版本。

把下面这段作为 Agent 更新观澜的固定流程：

如果已有 MCP 安装，在 uv 或 pipx 的命令里保留 `guanlan[mcp]` 和原有可选组件。

```bash
# 1) 选择一个安装路径。优先 uv，避免 Homebrew tap 缓存滞后。
rm -f ~/.guanlan/cache/update-check.json
uv tool install --force --upgrade --refresh --default-index https://pypi.org/simple guanlan

# 注意：uv 更新必须同时带 --force、--upgrade 和 --refresh。
# 只写 `uv tool install --force guanlan` 可能只是重装旧锁定版本。

# 如果用户明确要求 Homebrew：
brew update
brew reinstall shenyangs/tap/guanlan

# 如果用户明确使用 pipx：
pipx install --force guanlan

# 2) 刷新 shell 命令缓存，避免继续命中旧 guanlan。
hash -r 2>/dev/null || true

# 3) 核对路径和版本。多路径并存时，以 command -v 的第一个为准。
command -v guanlan
which -a guanlan
guanlan version

# 4) 最小 smoke：确认能力说明、健康检查、搜索降级、网页读取、热榜都可用。
guanlan capabilities
guanlan doctor --install-check
guanlan doctor --trace
guanlan search "人工智能 政策" --profile china --limit 5 --trace
guanlan read "https://example.com/" --backend direct --no-fallback-search --format json
guanlan hotnews today --limit 5 --trends
```

如果外部 Agent 说 PyPI 低于 GitHub，用安装源复核，不要看搜索结果摘要或缓存页面：

```bash
curl -fsSL -H 'Cache-Control: no-cache' https://pypi.org/pypi/guanlan/json \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["info"]["version"])'
python3 -m pip index versions guanlan --index-url https://pypi.org/simple
```

验收规则：

- `guanlan version` 必须等于 README 或发布说明中的当前版本。
- `command -v guanlan` 指向的路径必须是刚刚更新的安装路径。
- `which -a guanlan` 如果列出多个路径，Agent 必须报告它们；不要假设第一个就是新版。
- smoke 中 `search --trace` 如果显示 `baidu=blocked`，这是百度安全验证，不是更新失败；继续看 Bing/DuckDuckGo 和 `backend_recovery`。
- smoke 中 `read` 必须返回 JSON 且 `extract_contract.can_cite_as_page_body=true`；任何统一 `parse_error` 都阻断发布和后续配置。
- smoke 中 `hotnews today --trends` 应该返回至少一个来源；如果失败，报告错误文本和版本路径。
- 任何一步版本或路径不一致，都停止配置 MCP、可选渠道和登录态，先修安装入口。

## 维护者发布同步

发布新版本时不要只推主仓 tag。维护者需要在同一轮确认这些公开入口都同步到同一版本：

- GitHub 主仓、tag 和 release notes。
- PyPI/uv 安装结果。
- Homebrew tap：`shenyangs/homebrew-tap` 的 `Formula/guanlan.rb`。
- 官网：`website/index.html` 和实际部署后的站点页面。

Homebrew 本地缓存可能滞后。先跑 `brew update` 再判断；如果 `brew info shenyangs/tap/guanlan`
仍显示旧 stable，说明 tap 公式本身没同步，必须更新并推送 `Formula/guanlan.rb` 后再告诉用户
Homebrew 已经可用。官网如果展示版本、安装命令、能力说明或发版口径，也必须跟随同一版本更新和部署。

## GitHub 源码更新

确认你位于观澜仓库根目录后，先拉取最新代码，再重装：

```bash
git pull --ff-only
```

然后执行：

```bash
pipx install --force .
hash -r 2>/dev/null || true
command -v guanlan
which -a guanlan
guanlan version
guanlan doctor --install-check
guanlan doctor --trace
```

如果使用虚拟环境安装：

```bash
source ~/.guanlan-venv/bin/activate
pip install --upgrade .
hash -r 2>/dev/null || true
command -v guanlan
which -a guanlan
guanlan version
guanlan doctor --install-check
guanlan doctor --trace
```

## Skill 更新

更新 CLI 后，Agent 已安装的 Skill 仍是原来的文件。先检查 `guanlan skill --help`。支持 `--name` 时，按需要用 `guanlan skill --install --name guanlan` 或 `guanlan skill --install --name brand-guanlan` 同步对应版本。默认 `--install` 只管通用搜索。

使用旧 CLI、需要独立升级或只想更新某个 Agent 时，使用[单独下载包及旧路径对照](../skills/README.md)。先备份同名文件的本地改动。更新后重新加载 Agent，并确认识别到所选名称。

## 可选工具更新

观澜会尽量通过 `doctor` 给出缺失提示。只有用户确实需要对应渠道时，再更新外部工具：

```bash
pipx upgrade twitter-cli
pipx upgrade rdt-cli
pipx upgrade xiaohongshu-cli
pipx upgrade bilibili-cli
npm update -g mcporter
```

这些命令可能因为安装方式不同而失败。失败时不要强行清理用户环境，先运行
`guanlan doctor --install-check` 和 `guanlan doctor --trace` 看当前渠道状态。

## 版本检查

`guanlan check-update` 会尝试读取 GitHub Release 信息。第一版早期如果维护者还没有创建 release，检查失败不代表本地安装损坏。

公开发布源接入后，可以使用：

```bash
guanlan check-update
```

## 更新后核对

运行：

```bash
guanlan version
command -v guanlan
which -a guanlan
guanlan doctor --install-check
guanlan doctor --trace
guanlan search "人工智能 政策" --profile china --limit 5 --trace
guanlan read "https://example.com/" --backend direct --no-fallback-search --format json
guanlan hotnews today --limit 5 --trends
```

向用户报告：

- 当前版本号。
- `command -v guanlan` 与 `which -a guanlan` 的结果。
- 哪些渠道可用。
- 哪些渠道需要重新登录、补 Cookie、配置代理或补 API Key。
- 本次是否只更新了观澜本体，还是也更新了外部工具。

## 注意事项

- 不主动删除用户已经安装的工具；它们可能仍被其他工作流使用。
- 不读取 Cookie 或钥匙串来“验证更新成功”。
- 不在用户项目目录里生成临时文件。
- 如果更新涉及系统权限，先向用户说明原因和影响。
