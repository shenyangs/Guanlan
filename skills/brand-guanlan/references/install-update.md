# CLI 环境检查

品牌研究不要求注册、密钥或付费接口。公开检索需要联网，第三方站点可能限制访问。不要为普通调研变更用户环境。已装 CLI 时，先检查用到的子命令是否存在。Skill 与 CLI 分开更新。

```bash
command -v guanlan
which -a guanlan
guanlan version
guanlan daily --help
guanlan read --help
bash scripts/install_or_update_guanlan.sh
```

脚本默认只看当前 PATH 和版本。交互式终端可能另设别名，须和调用方的路径对照。传 `--expected X.Y.Z` 只核对版本，不会指定下载版本。版本或路径不符时停止，说明当前路径、实际版本和目标版本。用[正式发行记录](https://github.com/shenyangs/Guanlan/releases/latest)与[包索引](https://pypi.org/project/guanlan/)核对。旧环境缺少日报时可用公开搜索和原文逐项核实，清楚说明未运行的步骤。

仅在用户明确要求安装或更新、确认管理器与范围后选择一个 `--mode uv`、`--mode brew` 或 `--mode pipx`。显式模式会重装基础包并运行联网检查。先核对已有安装方式和附加组件。若有 MCP 或浏览器 Cookie 组件，保留原依赖组合，勿用只重装基础包的脚本覆盖。不要修改其他安装、清缓存、读取凭据或变更 PATH。已有 CLI 可以仅加 `--smoke` 做检查。`--skip-smoke` 跳过联网验证，须注明未验证。

```bash
guanlan capabilities
guanlan doctor --install-check
guanlan doctor --trace
guanlan search "人工智能 政策" --profile china --limit 5 --trace
guanlan read "https://example.com/" --backend direct --no-fallback-search --format json
guanlan hotnews today --limit 5 --trends
```

重装后记录真实可执行路径、版本、逐项执行状态。退出码仅能证明命令执行情况。须检查返回的渠道状态与正文，失败时保留具体缺口，不把小样本当成调研结论。
