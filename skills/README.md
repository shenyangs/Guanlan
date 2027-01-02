# 观澜 Agent Skills

按要交付的结果选择。两套可以并存，都调用本机的[观澜 CLI](../docs/install.md)。基础公开检索无需密钥、注册或付费，读取在线资料需要网络。Skill 包内只有操作指南和辅助文件，解压不会安装或升级 CLI。

| 需要什么 | 入口 | 下载 |
| --- | --- | --- |
| 回答问题、查新闻、读网页和 PDF、找原文、查论文与图片 | [`guanlan` · 通用搜索](guanlan/SKILL.md) | [中文](guanlan.zip?raw=true) · [English](guanlan-en.zip?raw=true) |
| 给品牌团队做日报、查口碑、梳理危机、审宣传语、比竞品、策划活动、跟踪变化 | [`brand-guanlan` · 品牌传播](brand-guanlan/SKILL.md) | [中文](brand-guanlan.zip?raw=true) |

例如，“帮我查这款车的官方保修期限”用 `$guanlan`。“发布稿能不能写全系终身保修？请按车型和限制条件给出送审稿”用 `$brand-guanlan`。品牌版附[按场景取证的步骤](brand-guanlan/references/brand-comms-workflows.md)与[离线日报检查工具](brand-guanlan/references/evidence-review.md)。工具标出待核材料，最终判断由人复核。

## 使用独立下载包

1. 确认 Agent 能运行 `guanlan version`。只有 CLI 的用户可以继续直接运行命令。
2. 将选好的 ZIP 解压到空目录，检查顶层目录。通用版中英文共用 `guanlan` 这个名字，任选一种。英文包的主说明和界面为英文，专题参考资料为中文。
3. 把所选目录放入 Agent 读取的 skills 目录。例如 `~/.agents/skills/brand-guanlan/SKILL.md`，不要多套一层目录。已有同名目录时先备份并核对本地修改，合并时保留个人文件。
4. 让 Agent 重新加载技能，检查名称和简介。品牌版可在该 Skill 目录执行 `bash scripts/install_or_update_guanlan.sh` 查看 CLI 路径和版本。默认只检查。

## 用 v0.11.2 及以上版本安装

先运行 `guanlan skill --help`。帮助里出现 `--name` 才支持下列命令。v0.11.1 只内置旧通用版，使用上面的独立包即可，无需为更新 Skill 重装 CLI。旧命令可能覆盖整份通用目录。

```bash
guanlan skill --list
guanlan skill --install
guanlan skill --install --name brand-guanlan
```

默认只选 `guanlan`。品牌版单独安装。英文通用版可用 `GUANLAN_LANG=en guanlan skill --install`，中文用 `GUANLAN_LANG=zh`。未指定时按系统语言选用，无法识别时选中文。

安装命令会同步所有已存在的 `~/.agents/skills`、`~/.claude/skills`、`~/.openclaw/skills` 和自定义的 `$OPENCLAW_HOME/.openclaw/skills`，都不存在时使用 `~/.agents/skills`。只想改一个客户端时用单独的 ZIP。再次安装会覆盖同名分发文件，先备份自行修改过的文件。确认移除范围后才用 `guanlan skill --uninstall --name brand-guanlan` 或 `guanlan skill --uninstall --name guanlan`。两者都仅处理所选 Skill 的分发文件，个人笔记和另一套 Skill 会保留。

## 从旧路径迁移

| 旧版位置（固定在 v0.11.1） | 当前入口 |
| --- | --- |
| [guanlan-skill/brand-guanlan](https://github.com/shenyangs/Guanlan/tree/v0.11.1/guanlan-skill/brand-guanlan) 及[旧的独立包](https://github.com/shenyangs/Guanlan/blob/v0.11.1/guanlan-skill/brand-guanlan.zip) | [skills/brand-guanlan](brand-guanlan/) 与 [brand-guanlan.zip](brand-guanlan.zip?raw=true) |
| [guanlan/skill](https://github.com/shenyangs/Guanlan/tree/v0.11.1/guanlan/skill) | [skills/guanlan](guanlan/) 与 [guanlan.zip](guanlan.zip?raw=true) |

原来使用 `brand-guanlan` 的用户保留该名称。更新指向主分支的脚本和书签时请同时换成新路径。`guanlan-skill` 是旧仓库目录名，不能用作 Skill 名称。旧版记录见[更新日志](../CHANGELOG.md)。

## 维护

编辑本目录各自的源文件。调整清单时同步 `guanlan/skill_assets.py`，再运行 `python3 scripts/package_skills.py` 更新三个包。用 `python3 scripts/package_skills.py --check` 比对文件、目录和权限，并运行 `uv run pytest tests/test_skill_command.py tests/test_brand_brief.py`。提交前核对新旧版安装说明与实际命令。发布前检查会拦截包与源文件不一致的情况。
