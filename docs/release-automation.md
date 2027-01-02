# 发布自动化（PyPI、Homebrew Tap 与官网）

本项目已经配置以下自动发布链路：

1. 推送 `v*` tag 后自动构建并发布到 PyPI。
2. PyPI 发布成功后，自动更新 `shenyangs/homebrew-tap` 中的 `Formula/guanlan.rb`。

官网由受信任的发布机在分发就绪后执行，GitHub Actions 记录的分发快照可能早于官网切换。包发布工作流见 `.github/workflows/release-pypi.yml`

## 一次性配置

### 1) 配置 PyPI Trusted Publisher

在 PyPI 项目 `guanlan` 的 Publishing 页面添加 GitHub Trusted Publisher：

- Owner: `shenyangs`
- Repository: `Guanlan`
- Workflow: `release-pypi.yml`
- Environment: `pypi`

GitHub 侧 workflow 已使用 OIDC（`id-token: write`），无需保存 PyPI API token。

### 2) 配置 Homebrew tap 推送 token

在 `shenyangs/Guanlan` 仓库设置一个 secret：

- Name: `HOMEBREW_TAP_GITHUB_TOKEN`

推荐使用 fine-grained PAT，并只授予 `shenyangs/homebrew-tap` 的 `Contents: Read and write` 权限（以及默认 metadata 读取权限）。

## 发版流程

版本约定：

- 默认每次发布/推送功能改动时递增 patch 版本，即 `+0.0.1`。
- 版本号需要同时更新 `pyproject.toml` 和 `guanlan/__init__.py`。
- 每次发版前同步更新 `CHANGELOG.md`，把已完成内容放入对应版本，把下一版计划保留在 `Unreleased`。
- 默认直接推送到 `main`，不走长期 release 分支。
- 提交信息和 GitHub Release note 中文优先；commit 可保留 `feat/fix/docs/test/refactor/chore:` 前缀，但冒号后使用中文说明，例如 `feat: 扩展垂直路由和搜索质量反馈`。

流程：

1. 按版本约定同步各版本字段。改动 [Agent Skills](../skills/README.md) 时运行 `python3 scripts/package_skills.py` 并纳入三个 ZIP。预检执行 `python3 scripts/package_skills.py --check`，逐项比对路径、文件内容和权限。
2. 更新 `CHANGELOG.md`。
3. 先核对本次改动并完成版本提交，保持工作区干净。运行完整本地发布闸门 `scripts/release_gate.sh`。它会先执行 `scripts/pre_release_status.sh`，确认版本、changelog、文档版本和工作区状态没有漂移；随后依次执行 `ruff`、全量 `pytest`、0.10.10→1.x 兼容门禁、`guanlan quality foundational`、`guanlan quality coverage`、`guanlan quality regression`、`guanlan quality robustness`、`guanlan quality backend-fixtures`、`guanlan quality performance`、`guanlan eval benchmark`、`guanlan eval suite run chinese-web-v1`、`uv build`、隔离 venv/uv tool/pipx 安装、真实 MCP stdio 握手和版本核对。
4. 如果 `pre_release_status` 报告存在未提交文件，先判断这些文件是否属于本次发版；不要自动 revert 其他进程改动，也不要把未知半成品混入 release。只有本地诊断需要临时放行时，才使用 `GUANLAN_RELEASE_ALLOW_DIRTY=1 scripts/pre_release_status.sh`，正式发版不得依赖该放行。
5. 确认本次版本、发布目标和对外发布授权。按下文核对生产站点，禁止用旧实例替代。
6. 在 `main` 上使用发布脚本。默认先运行完整闸门及生产站点只读预检，再推送 `main`。`release-preflight.yml` 会先验证 `HOMEBREW_TAP_GITHUB_TOKEN` 对 tap 仓库确有 push 权限；脚本看到同一 commit 的预检成功后才创建同版本 tag：

```bash
scripts/publish_release.sh
```

本地诊断使用 `scripts/pre_release_status.sh` 或 `scripts/release_gate.sh`。`GUANLAN_RELEASE_SKIP_GATE=1` 仍会执行推送，不能用于试跑。

7. `scripts/publish_release.sh` 推送成功后会自动执行 `scripts/post_release_sync.sh`，默认完成以下同步动作：
   - 优先轮询 GitHub `release-pypi` workflow（tag 分支）；如果匿名 API 命中 `403`/rate limit，不阻塞整条发版链路，而是继续由 PyPI、Homebrew 和官网版本面确认发布已生效。
   - 轮询 PyPI，确认目标版本已可见。
   - 轮询 Homebrew tap 公式，确认已指向目标版本 tarball。
   - 从标签部署官网，再逐文件核验两个正式公网域名。
   - 自动刷新本机 `uv` / `brew` / `pipx` 安装并核验 `which -a guanlan` 下的所有可执行入口版本。`uv` 路径会使用 `--reinstall-package guanlan --no-sources --default-index https://pypi.org/simple`，若第一次仍解析到旧版，再自动 `--no-cache` 重试一次。
8. 等待 `release` workflow 完成：
   - Job `publish-pypi`：发布到 PyPI。
   - Job `update-homebrew-tap`：更新 tap 仓库公式，并从 tap 真实安装一次确认版本。

注意：PyPI 发布由 `v*` tag 触发。只推 `main` 不会发布 PyPI，也不会让 `uv tool install --upgrade guanlan` 拿到新版本。
如果 Homebrew tap secret 缺失、失效或只有读取权限，发布脚本会停在 main 已推送但 tag 尚未创建的安全位置；修复 secret 后手动重跑同一 commit 的 `release-preflight`，再重新运行发布脚本即可，不要手工越过 tag 前门禁。

## 官网部署和公网验收

### 发布机一次性绑定

由维护者从独立可信的生产记录确认当前服务节点、SSH 端口和主机密钥，在本机 SSH 配置及 `known_hosts` 中完成核对。发布机需有 Python 3、Git、OpenSSH 和 curl。生产节点需有 Bash、flock、GNU coreutils、tar、curl，允许发布账户写入 `/var/www/guanlan-site` 及其 `releases/`。`current` 必须是指向 `releases/` 直接子目录的软链接。两个 HTTPS 站点均须由该目录提供服务，证书有效。

只在发布机的仓库本地 Git 配置中保存以下设置，禁止提交真实主机、私钥、连接参数或代理资料。

```bash
git config --local guanlan.websiteSSH "$VERIFIED_SSH_ALIAS"
git config --local guanlan.websiteHostSHA256 "$VERIFIED_ENDPOINT_SHA256"
```

`VERIFIED_ENDPOINT_SHA256` 为已核实的 `hostname:port` 原文的 SHA-256 小写十六进制值，无末尾换行。拼写应与 `ssh -G` 展开的 `hostname` 和 `port` 一致。它用于防止别名漂移。服务器身份还须由 OpenSSH 严格核对已知主机密钥。迁移时先独立核对新目标，再更新本地配置，禁止从报错时的地址自动重算并接受。需要专用通道时，在发布机的受信任 SSH 配置内指定，仅用于同一已核验目标，保留主机密钥校验，再运行只读预检。连接失败立即停止。旧云助手入口已禁用，禁止改走旧实例或默认 IP 站点。

### 只读预检与正式切换

将 `X.Y.Z` 替换为本次版本。以下命令只读，可在打标签前单独检查。

```bash
scripts/deploy_website_ecs.sh --preflight --version X.Y.Z
```

1. 两个公网首页都须返回 200，内容一致且没有比目标更新的版本。受信任节点的 `current/index.html` 必须与公网一致。源站在本机回环地址上用 `curl --resolve` 逐个校验正式域名、TLS 证书和虚拟主机，保留正确的 Host 与 SNI。错误目标、证书异常、目录不符或并发锁冲突均阻断发布。
2. 正常发布由 `scripts/post_release_sync.sh` 调用 `scripts/deploy_website_ecs.sh --deploy --version X.Y.Z`。这是写操作，只有已获授权且确认需要单独恢复部署时才手工执行。脚本检查本地 HEAD、本地标签、远端 `main` 及远端标签指向同一提交，仅读取该提交的 `website/`，排除本机预览和未提交文件。检查页脚版本和文件清单，重新预检生产节点。
3. 持锁解包到唯一的新目录，逐文件比对 SHA-256，复核原链接与首页后原子切换 `current`，保留前一版。已生效的相同内容只复验。切换后逐一检查两个源站 HTTPS 虚拟主机的所有文件。如果失败且 `current` 仍指向本轮新目录，脚本尝试恢复旧链接，并核对原首页摘要和两个源站虚拟主机后才报告已恢复。若连接中断或未确认恢复，先查明 `current`、源站与公网的实际状态，禁止盲目重跑。无需改 Nginx、DNS 或系统代理。

### 公网独立验收

在有本地发布标签的仓库中执行，只读且不使用 SSH。

```bash
scripts/deploy_website_ecs.sh --verify --version X.Y.Z --timeout 60 --interval 5
```

- 通过正常公网 DNS 和 HTTPS 访问 `https://guanlan.xin/`、`https://www.guanlan.xin/`。`index.html` 对应根路径 `/`，其他文件按标签目录原路径请求。不强制源站地址、不附加随机参数、不跟随重定向、不关闭证书验证。
- 每个文件都要直接返回 HTTP 200，响应体必须与标签逐字节一致。验收数为标签文件数乘二。例如 `v0.11.1` 有 8 个文件，须 16/16 通过。记录版本、时间、匹配总数和失败路径。`scripts/distribution_status.py` 复用同一检查，JSON 含实际及期望摘要。只看到新页脚不能证明图片、脚本和样式已生效。
- 公网不一致只重试读取。到期仍失败则报告官网未完成，核实 CDN、DNS、域名路由、证书及缓存，再单独复验。不能凭默认页或源站成功宣告完成，也不能因此自动重发、切换主机或盲目回滚。需要额外改动线上配置或回滚时先确认范围和影响。

## 同步开关

- `GUANLAN_RELEASE_SKIP_SYNC=1`：仅在明确排除同步时使用。仍会推送 main 和标签，跳过同步后返回非零，标明发布未完成。
- `GUANLAN_RELEASE_DEPLOY_WEBSITE=0`：跳过源站写入和 SSH 预检，仍须通过两域名全部公网文件校验。
- `GUANLAN_RELEASE_SKIP_WEBSITE=1`：仅在用户明确排除官网时使用。跳过官网部署和校验，其他同步完成后返回非零，标明发布未完成。
- `GUANLAN_SYNC_LOCAL_INSTALLS=0`：跳过本机 `uv/brew/pipx` 刷新，仍检查当前 PATH 内的安装和读取能力。
- `GUANLAN_SYNC_SKIP_DISTRIBUTION_WAIT=1`：跳过 GitHub/PyPI/Homebrew 轮询等待。
- 已停用 `GUANLAN_RELEASE_SOURCE_ONLY=1`、`GUANLAN_RELEASE_SOURCE_SITE_URL`、`GUANLAN_RELEASE_SITE_URL` 和 `GUANLAN_RELEASE_SITE_URLS`。不能用它们缩小验收范围或另选站点。
- `GUANLAN_RELEASE_WORKFLOW_PATH=...`：自定义发布工作流文件名（默认 `release-pypi.yml`，也兼容传完整路径）。

## 用户安装方式

PyPI：

```bash
uv tool install guanlan
```

Homebrew：

```bash
brew update
brew tap shenyangs/tap
brew reinstall shenyangs/tap/guanlan
guanlan version
```

如果 Homebrew 安装出的版本低于本次 tag，说明 tap 没同步或用户本地 tap 缓存滞后。不要把这类结果当作成功安装；先刷新 tap，仍失败时临时建议用户使用 PyPI/uv。

## 故障排查

- `publish-pypi` 失败：
  - 检查 PyPI Trusted Publisher 配置中的 repo/workflow/environment 是否完全匹配。
- `update-homebrew-tap` 失败：
  - 检查 `HOMEBREW_TAP_GITHUB_TOKEN` 是否有效，且对 `homebrew-tap` 具有写权限。
  - 检查 `shenyangs/homebrew-tap` 是否存在、默认分支是否正常。
  - 检查 workflow 末尾的 Homebrew 真实安装验证；它会捕捉“公式提交成功但用户实际装到旧版本”的问题。
