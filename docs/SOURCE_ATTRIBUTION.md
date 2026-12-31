# Source Attribution / 开源来源说明

Guanlan is released under the MIT License. This file centralizes third-party
notices for open-source projects that informed Guanlan's design, code, adapters,
or source-routing model.

## Guanlan

- Project: Guanlan
- License: MIT License
- Copyright: Copyright (c) 2026 Guanlan Team
- License file: [LICENSE](../LICENSE)

## 中文分词词典

基础安装依赖 [jieba 0.42.1](https://github.com/fxsjy/jieba)（MIT）。观澜只读访问其随包分发的 UTF-8 词频和词性表，用于在本地切分短查询、挑选检索词。不需要下载模型或配置分词服务。

## 中文地域词表

内置的 `guanlan/data/zh_regions.json` 和 `guanlan/data/zh_districts.json` 提取自 [Administrative-divisions-of-China](https://github.com/modood/Administrative-divisions-of-China) 的 npm 分发包 `china-division@2.7.0`。仅使用公开省级、地级、县级名称与隶属关系，供中文检索消歧。未引入该项目的代码或在线服务。此静态词表不用于判定最新行政区划。

## Agent-Reach

- Project: Agent-Reach
- Role in Guanlan: agent-facing CLI patterns, channel routing, installer flow,
  diagnostics, and related implementation references.
- License: MIT License
- Copyright: Copyright (c) 2025 Agent Eyes
- Source: <https://github.com/Panniantong/Agent-Reach>
- License: <https://github.com/Panniantong/Agent-Reach/blob/main/LICENSE>

## NewsNow

- Project: NewsNow
- Role in Guanlan: source catalog thinking, hotnews normalization, and optional
  backend design references.
- License: MIT License
- Copyright: Copyright (c) 2024 ourongxing
- Source: <https://github.com/ourongxing/newsnow>
- License: <https://github.com/ourongxing/newsnow/blob/main/LICENSE>

## CyberTomato Skills

- Project: cybertomato-skills
- Role in Guanlan: design reference for read-only arXiv lookups, WeChat article
  extraction fallbacks, and explicit RSS watchlist workflows.
- Code copied into Guanlan: none; Guanlan implements these capabilities with
  native public API/RSS/HTML readers and keeps the read-only boundary.
- Source: <https://github.com/TomatoCodeBase/cybertomato-skills>
- License note: repository documentation described MIT licensing at review time;
  Guanlan does not vendor its skill text or code.

## Defuddle

- Project: Defuddle
- Role in Guanlan: optional local HTML-to-Markdown parser, selected explicitly with
  `read --backend defuddle`; installed separately through npm.
- Reviewed version: 0.19.6 (2026-11-03); supported range `>=0.19.6,<0.20`.
- License: MIT License
- Source: <https://github.com/kepano/defuddle>
- License: <https://github.com/kepano/defuddle/blob/0.19.6/LICENSE>
- Code copied into Guanlan: none. The adapter invokes the separately installed
  package on Guanlan-fetched HTML with supplementary fetching disabled.

## Distribution

Guanlan release artifacts should include:

- [LICENSE](../LICENSE)
- [NOTICE](../NOTICE)
- this source attribution file

Attribution is intentionally centralized here so product docs can stay focused
on Guanlan itself.

## 0.10.43 中文网页摘录索引

`guanlan/data/zh_reference.bin` 独立适用 [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/)，署名中文维基百科贡献者。来自 [Wikimedia Wikipedia 数据集](https://huggingface.co/datasets/wikimedia/wikipedia)中 [20231101.zh 的六个分片](https://huggingface.co/datasets/wikimedia/wikipedia/tree/main/20231101.zh)。保留原始标题和指向原词条的链接，作者列表可从各词条的历史记录查阅，参见[维基媒体使用条款第七节](https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use#7._Licensing_of_Content)。摘录经筛选、截短、空白整理、简体字形映射和倒排编码，修改后的数据以相同协议提供，不代表原站对本项目的认可。

快照日期是 2023 年 11 月 1 日，简繁字形、地区用语和缺少上下文可能影响理解，不能用于核实现状。维护者可把六个原始 Parquet 文件放入同一目录，保留原始文件名，运行下列命令生成副本。构建器校验每个分片的 SHA-256。检索用户不需要 PyArrow、下载原料或本地建库。0.10.42 的旧版来自 [DBpedia 2016-10](https://www.dbpedia.org/blog/new-dbpedia-release-2016-10/)，旧构建器仅保留作复现。

```sh
uv run --no-project --with pyarrow==27.0.0 --with opencc-python-reimplemented==0.1.7 python scripts/build_zh_topics.py /path/to/20231101.zh reference-copy.bin
```

汉典、土巴兔和氧宠博士按需请求公开页面，仅保留来源明确的释义、问答或文章摘录。网页内容归原作者和权利人所有。索引中未打包以上站点的文章或用户数据。

## 实操手册全文索引

[手册来源及许可](MANUALS_ATTRIBUTION.md)列出上游版本、改动、链接和署名。随包的 `guanlan/data/zh_handbooks.sqlite3` 使用独立授权。重建时先按照署名文件生成语料，再执行以下命令，指定尚不存在的目标文件。

```sh
PYTHONPATH=. python3 scripts/build_zh_handbook_index.py /tmp/guanlan-manuals/corpus.jsonl /tmp/guanlan-manuals/zh_handbooks.sqlite3
```

[多肉联萌](https://www.drlmeng.com/)和[钓鱼人网](https://www.diaoyur.com/)以在线专题目录提供部分实操线索。各站文章未纳入随包数据库。
