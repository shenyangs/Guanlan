# 候选 D 接入前的单源试读

[与 0.10.44 B 同题对照](zh-circles-0.10.45d.md) · [原站目录和更新范围](../zh-article-index.md) · [资料许可和出处](../MANUALS_ATTRIBUTION.md)

以下均为开发样本。先单独检查文章能否回答已有问题，人工核对原文或独立构建临时索引，再决定哪些进入安装包。验证特定文章有信息与随机新题能搜到答案是两次不同测量，前者不可外推。

## 用原站正文定位操作

* 11 个现有站点各试 3 页，33 页中读到 31 页。核对具体问题，在 8 个站点找到可单独说明操作的例子，包括水洗与日晒风味、吉他和弦切换、手冲闷蒸、吸奶器驱动方式、核桃种类、皮面鞋护理、双打推腰与播种。对这批目录复查 178 页，157 页增加正文检索特征。
* 对 [吉他课](https://guitar.rothcold.me/lessons/08b)、[手冲研磨](https://twtagcoffee.com/2026/08/04/coffee-grind-size-guide/)、[周边收纳](https://mono.windmori.com/zh/journal/otaku-merch-storage-guide/)等多主题页分节。整页曾把冷萃粗细当成手冲答案。按小节重读后可定位到手冲的研磨范围。多篇正文仍依赖在线返回，未随包分发整页。
* 额外检查 [雪场教学目录](https://www.crazyforsnow.com/ski-journal)、汉服、背包、羽毛球、刺猬、鸟、守宫、蛇、龟、街舞、香道等。原网页重新分段后，目录可能只提供标题或无法再提取，计入线上失败。

## 本机可全文搜索的资料

* 汉服、周边、核桃、香道、街舞、书法六类整理 48 条原创短笔记。57 道开发题中单独试读有 43 道能把对应资料排到第一，放入完整库后 41 道能返回其中资料，20 道有动作性线索。命中并不等于完整回答。
* 羽毛球 34 条。30 道目标题初测首条切题 22 道，第二条另 2 道，改查术语及规则适用范围后首条 26 道。核对[原规则](https://worldbadminton.com/laws/rules_2025.htm)、[新规则](https://www.worldbadminton.com/rules/index.html)和[生效日](https://www.badminton.org.au/newsevents/bwf-15-point-scoring-system-adopted-by-badminton-australia/)，保留时间条件。
* 爬宠 15 条，依照福利机构和兽医说明，按种类拆开。亲子活动 13 条，按月龄拆开。另据 [UNICEF](https://www.unicef.org/turkiye/en/stories/indoor-play-ideas-stimulate-young-children-home)、[CDC 喂养用具](https://www.cdc.gov/hygiene/about/clean-sanitize-store-infant-feeding-items.html)、[CDC 吸奶器](https://www.cdc.gov/hygiene/about/about-breast-pump-hygiene.html)及 [Anex 推车](https://anexbaby.com/cn-cn/customer-service/how-to-care)核对并独立撰写 22 条，24 道目标题有 21 道给出所查信息，6 道非目标控制题均未错答。未复制站点全文。具体授权和署名见资料清单。

## 未接入的路线

* [Chinese Open WordNet](https://github.com/bond-lab/cow/releases/tag/v1.1)试做同义扩展。2,148 道里 623 道产生 1,240 个变体。新增网页的结果中唯一被动作规则选中的例子把猫埋食误引到猫零食制作。[THUOCL](https://github.com/thunlp/THUOCL)试读四份词表也未证实答清增益。
* [FineWeb 2](https://huggingface.co/datasets/HuggingFaceFW/fineweb-2) 中文配置通过 [Dataset Viewer](https://huggingface.co/docs/dataset-viewer/search)查吉他无可用网址、羽毛球超时，未进入在线路径。单次空结果不能证明全库没有记录。[OpenCSG 数据集](https://huggingface.co/datasets/opencsg/Fineweb-Edu-Chinese-V3)难以追到原文。
* [羽毛球资料库](https://github.com/gxsri/badminton-knowledge-base)的再分发限制、[PhiloCoffee](https://github.com/PhiloCoffee/PhiloCoffee.github.io)的使用说明不适合打包。[Ac-Wiki](https://github.com/Ac-Wiki/Ac-Wiki)与[公开笔记](https://github.com/itrewub/jh-notes)未验证到切题操作。
* [Mwmbl](https://developer.mwmbl.org/terms/)有服务条款及注册要求。[Keenable](https://docs.keenable.ai/api-reference/search-public)、[Firecrawl](https://www.firecrawl.dev/blog/firecrawl-keyless-launch)未在当前延迟预算下验证稳定足答。未把第三方公共演示端点作为安装前提。
