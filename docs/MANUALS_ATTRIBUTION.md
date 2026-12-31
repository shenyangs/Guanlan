# 观澜中文实操手册的来源与署名

本批语料来自以下公开项目。观澜选取部分页面，整理为可检索的纯文本。原文权利及许可按来源分别保留，项目代码的许可不替代上游内容的许可。上游作者未为观澜背书。原文与摘录按现状提供，不附担保。

分发包含这些文本的语料或索引时，请随附这份说明，保留每条记录的标题、来源、原文链接及许可标识，展示摘录时提供可访问的来源和署名入口。继续改编时请注明后续修改。以下链接提供许可全文。

## HowToCook

[Anduin2017 与 HowToCook 贡献者](https://github.com/Anduin2017/HowToCook/graphs/contributors)通过 [The Unlicense](https://github.com/Anduin2017/HowToCook/blob/7263e6ed9a0defd0227151532afbd09a5cffa458/LICENSE) 将内容贡献至公有领域，允许复制、修改、商业使用和再分发。

选取 [HowToCook 固定版本](https://github.com/Anduin2017/HowToCook/tree/7263e6ed9a0defd0227151532afbd09a5cffa458) 的菜谱和厨房技巧 393 篇。去除图片、排版、贡献提示和部分链接，保留配料、用量和操作的原有顺序。部分标题添加主题前缀。

## tldr-pages 中文命令手册

Copyright © 2014—present the [tldr-pages team](https://github.com/orgs/tldr-pages/people) and [contributors](https://github.com/tldr-pages/tldr/graphs/contributors).

[上游许可说明](https://github.com/tldr-pages/tldr/blob/23d5d3056ab2cdff0f1bc79dd3bdee8a984127b6/LICENSE.md)将手册页面授权为 [Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/legalcode)（CC BY 4.0）。

选取 [简体中文通用命令页](https://github.com/tldr-pages/tldr/tree/23d5d3056ab2cdff0f1bc79dd3bdee8a984127b6/pages.zh/common) 151 篇，涵盖媒体处理、文件操作与开发工具。以命令名和原说明组成标题，去除排版和扩展阅读，按用途合并说明与示例。示例保留占位符，未执行。

## Godot 简体中文文档

Juan Linietsky, Ariel Manzur and the Godot community

依据 [Godot 翻译库的署名要求](https://github.com/godotengine/godot-docs-l10n/blob/a6c8724535f1502558606dc29923f2d645177b50/README.md#license)，译文适用 [Creative Commons Attribution 3.0 Unported](https://creativecommons.org/licenses/by/3.0/legalcode)（CC BY 3.0）。

选取[简体中文翻译目录](https://github.com/godotengine/godot-docs-l10n/blob/a6c8724535f1502558606dc29923f2d645177b50/weblate/zh_CN.po)中的入门与教程内容 277 篇。依据原文路径和行号重排已翻译段落，简化标记、交叉引用与标题，省略未译、待校对及部分非正文内容。摘录可能缺少原页的示例代码、图表或操作步骤。记录指向 [Godot 4.x 在线手册](https://docs.godotengine.org/zh-cn/4.x/)，网页可能随版本更新，固定译文以翻译目录为准。

## Blender 4.5 中文手册

[Blender Documentation Team 编写的 Blender 4.5 Manual](https://docs.blender.org/manual/zh-hans/4.5/) 按[手册许可声明](https://docs.blender.org/manual/zh-hans/4.5/copyright.html)使用。原文、这里分发的摘录及对这些摘录的改编均采用 [Creative Commons Attribution-ShareAlike 4.0 International](https://creativecommons.org/licenses/by-sa/4.0/)（CC BY-SA 4.0）。保留原页和小节锚点。文字按章节拆分，添加栏目与页面标题，整理空白及列表，略去图形、代码、导航、交叉引用区与部分示例。摘录可能省略上下文。图片、商标、源代码、脚本和图标不在这份文本中。

选取动画、蜡笔、曲线与非线性编辑、视频剪辑与渲染输出等 900 个小节。源码包中的独立快照 `scripts/data/blender-4.5-zh.jsonl.gz` 采用相同许可，解压后 SHA-256 为 `cd487e0d77619ccca2b56c547461ffddb459d4050143965e59e0b558300d4f6d`。维护者可在已安装本项目依赖的环境中运行 `python3 scripts/build_blender_manual.py blender_manual_html.zip new.jsonl.gz`，输入为上述站点的[离线 HTML 包](https://docs.blender.org/manual/zh-hans/4.5/blender_manual_html.zip)。官方包会更新，替换快照前需复核许可、样文及摘要校验值。

## 复现

在项目根目录运行以下命令。首次下载使用 curl，无需账户或令牌。脚本使用 Python 标准库，按固定版本和 SHA-256 校验七个下载输入及本地的 Blender 手册快照，不执行上游文件。

```sh
python3 scripts/build_zh_manuals.py --cache /tmp/guanlan-manuals --download --output /tmp/guanlan-manuals/corpus.jsonl
```

离线复建时保留缓存，省略 `--download` 并指定新的输出文件名。校验失败时停止构建。归档服务重新压缩文件也可能改变校验值，需先核对原件。每行包含 `title`、`url`、`text`、`source`、`license`，按链接排序。此快照共 1854 条，UTF-8 JSONL 的 SHA-256 为 `06a01df54796612854a517b495248b3a59ca94aec63e005af8d749bdb2e57b66`。

在源码根目录，用包含 SQLite FTS5 的 Python 将上一步得到的语料转换成独立只读索引，输出路径应当尚不存在。

```sh
PYTHONPATH=. python3 scripts/build_zh_handbook_index.py /tmp/guanlan-manuals/corpus.jsonl /tmp/guanlan-manuals/zh_handbooks.sqlite3
```

本地用相同环境两次生成的索引均为 6,950,912 字节，SHA-256 为 `8886f958e93d9251bbd86f672d9cf37e75fb51a72bebdb8af0cef4f9e9059fc7`。SQLite 与压缩库的版本可能影响文件的二进制布局。安装包已附带索引，以上步骤仅供开发维护和复核使用。

## 羽毛球动作库、咖啡冲煮、滑雪装备与亲子共读

- [yuqing niu 的 badminton-moves](https://github.com/Crazycreate/badminton-moves/tree/05983f4e610dd6d56a6dbb0dbd342d6a248bc88d) 提供 32 个动作的原创说明。只选动作要点、练习与常见错误等文字。保留错误提示，不收录视频、外部参考资料或动画。
- [Zheng Li 的 Coffee](https://github.com/nocoo/coffee/tree/ae367b26ba84eceb033c28dd4617821dbd76216e) 提供 10 套冲煮方法和 30 条品鉴、练习与问题排查说明。保留中文，按字段补全单位、标题与段落。配方是该作者的参考值。未选地图、字体和外部资料。
- [aisuanle 的私人滑雪教练](https://github.com/aisuanle/Private-ski-instructor/tree/de56d4e9dc659b54d1def8142320f5aabd69f00d) 提供选购和保养问答。按章节抽取装备类问题，排除教练提示词、教学动作、救援等内容。将问题与答复分别作为标题和正文。
- [mitoly 的 noob-dad](https://github.com/mitoly/noob-dad/tree/873a5997a6fc7fbe8d6f60acea5923001f1dc2aa) 只摘录阅读进阶路径中 1 至 6 岁的材料和共读方式，按原表逐行转为文本，年龄分段是作者的建议。未选取医疗、喂养等内容。

- [Leafmate](https://github.com/lq351311572-dotcom/leafmate/tree/703f76ddf3f4365bb70654e123cde09ef8e5d9e4) 的浇水、配土等 5 份养护资料和 4 份示例档案，按章节去除交叉引用、个人记录和药剂处理内容，表格转为文本。
- [Barista Coffee Coach](https://github.com/mkc2077/barista-skill/blob/3be6d1f190ff687968bc2627c0b7c4c5cfd522d5/data/flavor_diagnosis.json) 的 12 条咖啡风味排查建议。将感受、入门建议和进一步调整方向依次串成文本。

六个项目的摘录分别按上游 MIT 许可提供。每条记录都附有指向固定提交的原文链接。

```text
MIT License

Copyright (c) 2026 yuqing niu (Crazycreate)
Copyright (c) 2026 Zheng Li
Copyright (c) 2026 aisuanle
Copyright (c) 2026 mitoly
Copyright (c) 2026 mkc2077
Copyright (c) 2026 leafmate contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Kdenlive 中文手册

[Kdenlive Manual 文档作者及贡献者名单、原作许可](https://docs.kdenlive.org/zh_CN/more_information/credits_and_license.html) · [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/legalcode.zh-hans)。这些摘录及本文本改编沿用 CC BY-SA 4.0。

观澜从 [KDE 提供的中文 EPUB](https://docs.kdenlive.org/zh_CN/epub/KdenliveManual.epub) 选取中文小节，将标题加上软件名，省去图像、表格、导航和部分非中文内容，合并空白。原文链接保留页面与小节锚点。可在项目根目录用 `python scripts/build_kdenlive_manual.py KdenliveManual.epub 新文件.jsonl.gz` 从固定版重建。输入文件 SHA-256 为 `c6e824c5999cf41df0a7c0e54dbd8b6a898eea20634b6f09da3ee001019af9a2`，上游更新后需另作复核。

## 农业部农业知识入口网

[农业部农业知识入口网](https://kmweb.moa.gov.tw/) · [网站资料开放宣告](https://kmweb.moa.gov.tw/ws.php?id=260) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/legalcode.zh-hans)。观澜保留各篇的原页链接，选录植物图鉴的栽培、繁殖文字及部分别名，转换为简体，合并空白并改写标题。未选取图片、评论、署名转载或另有权利说明的内容。季节等经验须结合原文适用的地区理解。

用 `python scripts/build_zh_care.py 本地原页目录 scripts/data/care-pages.txt 新文件.jsonl.gz` 离线处理目录清单中的原页。文件名采用 `kmweb.moa.gov.tw-网址的SHA256前16位.txt` 格式。发布前复核原文、署名与许可，校验解压后的摘要。页面变更后不保证逐字一致。

## Guitar Assistant

[Guitar Assistant](https://github.com/KamiOrz/GuitarAssistant/blob/33a0ff7924cccddc908aeea0f0e81880560c5f92/src/music/glossary.ts) 的 19 个条目保留中英文名称和中文动作说明。检索词来自项目标签，不保证是同义词。原作许可如下。

```text
MIT License

Copyright (c) 2026 Guitar Assistant contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## 生活用品指南

以下简体中文摘编由观澜整理。原机构发布的资料适用[政府资料开放授权条款第 1 版](https://data.gov.tw/license)，本摘编按其第四条的兼容条款采用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。参见[标准检验局声明](https://www.bsmi.gov.tw/wSite/ct?ctNode=8095&mp=6&xItem=76765)及[食品药物管理署声明](https://www.fda.gov.tw/TC/opendata.aspx)。标题、措辞及篇幅有调整，未收录图像、标志或表单。只选用日常检查与使用说明。年份据原始文件创建时间或网页编修日期记录，文件指纹见 `scripts/data/product-guides.jsonl`。原机构未对本项目或产品作背书。

- 经济部标准检验局（2025） [婴儿床选购及使用注意事项](https://www.bsmi.gov.tw/wSite/ct?ctNode=9898&xItem=120727) 的床位、寝具、二手床与床架床垫四条简体摘编。原文由经济部标准检验局秘书室发布，见[网站资料开放宣告](https://www.bsmi.gov.tw/wSite/ct?ctNode=8095&mp=6&xItem=76765)。
- 经济部标准检验局（2016） [婴童用品 · 婴儿推车的锁定与乘梯](https://www.bsmi.gov.tw/wSite/public/Data/f1457588139932.pdf)
- 经济部标准检验局（2018） [婴童用品 · 儿童餐椅（高脚椅）的安全带和摆放](https://www.bsmi.gov.tw/wSite/public/Data/f1516351874513.pdf)
- 经济部标准检验局（2023） [婴童用品 · 婴儿背带的选购和使用条件](https://www.bsmi.gov.tw/bsmiGIP/wSite/public/Data/f1677804284885.pdf)
- 经济部标准检验局（2019） [露营装备 · 选购睡袋时检查填充物和洗涤标识](https://www.bsmi.gov.tw/wSite/public/Data/f1560224173582.pdf)
- 经济部标准检验局（2017） [轮滑 · 直排轮鞋的检查、护具与场地](https://www.bsmi.gov.tw/wSite/public/Data/f1491895618999.pdf)
- 卫生福利部食品药物管理署（2015） [婴童用品 · 塑料奶瓶、奶嘴的老化与更换](https://www.fda.gov.tw/tc/includes/GetFile.ashx?id=f636694946120939263&type=4)
- 经济部标准检验局（2023） [旅行装备 · 选购旅行箱时的外观与拉链检查](https://www.bsmi.gov.tw/wSite/public/Data/f1685930723331.pdf)
- 经济部标准检验局（2026） [婴童用品 · 家用游戏围栏的选购与组装](https://www.bsmi.gov.tw/wSite/fp?ctNode=8261&mp=65&xItem=125916)

### Wikibooks 实操章节

`scripts/data/practical-lessons.jsonl` 收录 Wikibooks 贡献者的 38 个章节中文摘编。各章有内容删节、简体术语统一、同主题段落合并与说明性改写。译编部分按照 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) 单独提供，见 [Wikibooks 版权说明](https://en.wikibooks.org/wiki/Wikibooks:Copyrights)。不含图片、示例音乐或乐谱。

| 原作固定修订 | 贡献记录 |
| --- | --- |
| [Badminton / Equipment](https://en.wikibooks.org/wiki/Special:PermanentLink/3312629) | [页面历史](https://en.wikibooks.org/w/index.php?title=Badminton/Equipment&action=history) |
| [Badminton / Strategy](https://en.wikibooks.org/wiki/Special:PermanentLink/4344722) | [页面历史](https://en.wikibooks.org/w/index.php?title=Badminton/Strategy&action=history) |
| [Guitar / Bending and Vibrato](https://en.wikibooks.org/wiki/Special:PermanentLink/3306520) | [页面历史](https://en.wikibooks.org/w/index.php?title=Guitar/Bending_and_Vibrato&action=history) |
| [Guitar / Effects Pedals](https://en.wikibooks.org/wiki/Special:PermanentLink/4531572) | [页面历史](https://en.wikibooks.org/w/index.php?title=Guitar/Effects_Pedals&action=history) |
| [Guitar / Tremolo Picking](https://en.wikibooks.org/wiki/Special:PermanentLink/3306566) | [页面历史](https://en.wikibooks.org/w/index.php?title=Guitar/Tremolo_Picking&action=history) |
| [Adventist Youth Honors Answer Book / Recreation / Backpacking](https://en.wikibooks.org/wiki/Special:PermanentLink/4531690) | [页面历史](https://en.wikibooks.org/w/index.php?title=Adventist_Youth_Honors_Answer_Book/Recreation/Backpacking&action=history) |
| [Animal Care / Cockatoo](https://en.wikibooks.org/wiki/Special:PermanentLink/3251834) | [页面历史](https://en.wikibooks.org/w/index.php?title=Animal_Care/Cockatoo&action=history) |
| [Animal Care / Turtle](https://en.wikibooks.org/wiki/Special:PermanentLink/3381494) | [页面历史](https://en.wikibooks.org/w/index.php?title=Animal_Care/Turtle&action=history) |
| [Badminton / Deceptions](https://en.wikibooks.org/wiki/Special:PermanentLink/1713943) | [页面历史](https://en.wikibooks.org/w/index.php?title=Badminton/Deceptions&action=history) |
| [Badminton / Footwork](https://en.wikibooks.org/wiki/Special:PermanentLink/4234511) | [页面历史](https://en.wikibooks.org/w/index.php?title=Badminton/Footwork&action=history) |
| [Badminton / Strokes](https://en.wikibooks.org/wiki/Special:PermanentLink/3202548) | [页面历史](https://en.wikibooks.org/w/index.php?title=Badminton/Strokes&action=history) |
| [Guitar / Adjusting the Guitar](https://en.wikibooks.org/wiki/Special:PermanentLink/3794034) | [页面历史](https://en.wikibooks.org/w/index.php?title=Guitar/Adjusting_the_Guitar&action=history) |
| [Guitar / Buying an Amplifier](https://en.wikibooks.org/wiki/Special:PermanentLink/3497590) | [页面历史](https://en.wikibooks.org/w/index.php?title=Guitar/Buying_an_Amplifier&action=history) |
| [Guitar / Cables](https://en.wikibooks.org/wiki/Special:PermanentLink/3568447) | [页面历史](https://en.wikibooks.org/w/index.php?title=Guitar/Cables&action=history) |
| [Guitar / Guitar Accessories](https://en.wikibooks.org/wiki/Special:PermanentLink/4531566) | [页面历史](https://en.wikibooks.org/w/index.php?title=Guitar/Guitar_Accessories&action=history) |
| [Guitar / Tone and Volume](https://en.wikibooks.org/wiki/Special:PermanentLink/3306567) | [页面历史](https://en.wikibooks.org/w/index.php?title=Guitar/Tone_and_Volume&action=history) |

每条记录保留英文页或小节链接、修订号和本次抓取的解码后 HTML 的 SHA-256。服务器模板可能变化，复建使用锁定校验值的译稿，无需访问原站。检索卡片保留原作者、改编标识和许可。


## 亲子共读和游戏

国民健康署孕产儿关怀中心、孕产儿关怀网站、孕产儿网站及孕产妇关怀中心，依[政府网站资料开放宣告](https://mammy.hpa.gov.tw/OpenData)注明出处。观澜对以下文字作简体摘编、分段及重拟小标题，保留原文发布年份和段落定位。未采用有单独转载声明的分龄选书文章、图片、影音或转出链接中的内容。内容不代表原机构推荐本产品。

- [对话式共读](https://mammy.hpa.gov.tw/Articles/1019/1899)（2021）
- [练习翻书](https://mammy.hpa.gov.tw/Articles/1019/1900)（2021）
- [收玩具与语言互动](https://mammy.hpa.gov.tw/Articles/25/1613)（2021）
- [撕书与选书](https://mammy.hpa.gov.tw/Articles/25/1620)（2021）
- [障碍赛](https://mammy.hpa.gov.tw/Articles/25/1668)（2021）
- [纸箱游戏](https://mammy.hpa.gov.tw/Articles/25/1673)（2021）
- [颜色与几何配对](https://mammy.hpa.gov.tw/Articles/25/1675)（2021）
- [重复听故事](https://mammy.hpa.gov.tw/Articles/25/1685)（2021）
- [户外观察力](https://mammy.hpa.gov.tw/Articles/25/1687)（2021）
- [家庭保龄球和扮演游戏](https://mammy.hpa.gov.tw/Articles/25/1695)（2021）
- [商店角色互换](https://mammy.hpa.gov.tw/Articles/25/1698)（2021）
- [亲子共读小技巧](https://mammy.hpa.gov.tw/Articles/1019/1904)（2021）
- [爸比和宝宝互动小游戏](https://mammy.hpa.gov.tw/Articles/1041/2413)（2023）
- [亲子共读好处多多](https://mammy.hpa.gov.tw/Articles/1041/2415)（2023）
- [生活小常识-亲子共读](https://mammy.hpa.gov.tw/Articles/1019/3633)（2025）

每条记录及原始网页摘要值见 `scripts/data/reading-guides.jsonl`。全文检索只用本地摘编，不依赖网络。


## 盧家宏《吉他之鑰》

`scripts/data/guitar-guides.jsonl` 收录 42 段设备、维护和基础练习说明，每段附原作者和对应章节链接。每个入选页面都允许转载文字，要求保留作者署名、注明出处及附原页链接。请连同这些署名和链接一起保留。授权仅针对作者明确允许的转载，不适用本项目的代码许可证。

以下标题加入了乐器或小节提示。正文由繁体转为简体，统一了空白。6 段摘自表格，按行展开并重复相关列标题。没有收录乐谱、曲例、音频、视频或图片。源页面快照的 SHA-256 记录在各条数据中。

- 盧家宏《吉他之鑰》[吉他 · 左撇子一定要买左手吉他吗？](https://www.guitarlu.net/lesson-newbie-01-left-handed-guitar.html#faq)
- 盧家宏《吉他之鑰》[吉他 · 手汗很多，每次弹完要怎么擦？](https://www.guitarlu.net/lesson-newbie-10-guitar-cleaning-water-alcohol-sun.html#faq)
- 盧家宏《吉他之鑰》[吉他 · 弦一直绷著，琴颈会不会被拉弯？](https://www.guitarlu.net/lesson-newbie-11-loosen-strings-when-to-change.html#faq)
- 盧家宏《吉他之鑰》[吉他 · 电吉他弦可以装在木吉他上吗？](https://www.guitarlu.net/lesson-newbie-13-acoustic-strings-how-to-choose.html#faq)
- 盧家宏《吉他之鑰》[电吉他 · 电吉他上的 Tone 钮是做什么的？](https://www.guitarlu.net/lesson-electric-02-amp-tone-settings.html#faq)
- 盧家宏《吉他之鑰》[电吉他 · 效果器一开就有很大的杂音怎么办？](https://www.guitarlu.net/lesson-electric-03-effects-pedals.html#faq)
- 盧家宏《吉他之鑰》[电吉他 · 闷音时声音完全没有音高怎么办？](https://www.guitarlu.net/lesson-electric-06-palm-mute-rock-rhythm.html#faq)
- 盧家宏《吉他之鑰》[电吉他 · 推弦时其他弦也发出声音怎么办？](https://www.guitarlu.net/lesson-electric-08-string-bending.html#faq)
- 盧家宏《吉他之鑰》[电吉他 · 乐团里我的吉他声音老是听不到，要开更大声吗？](https://www.guitarlu.net/lesson-electric-14-playing-in-a-band.html#faq)
- 盧家宏《吉他之鑰》[电吉他 · 戴耳机后邻居完全听不到吗？](https://www.guitarlu.net/lesson-electric-17-headphone-practice.html#faq)
- 盧家宏《吉他之鑰》[电吉他 · 消音时目标音也变小，怎么办？](https://www.guitarlu.net/lesson-electric-18-string-noise-muting.html#faq)
- 盧家宏《吉他之鑰》[电吉他 · 新手买琴，单线圈和双线圈选哪一种比较好？](https://www.guitarlu.net/lesson-electric-24-pickups-single-coil-humbucker-switch.html#faq)
- 盧家宏《吉他之鑰》[电吉他 · 完全新手买二手电吉他，会不会风险太大？](https://www.guitarlu.net/lesson-electric-25-used-electric-guitar-check.html#faq)
- 盧家宏《吉他之鑰》[电吉他 · 我买了一条「吉他转 3.5mm」的线，插电脑麦克风孔可以用吗？](https://www.guitarlu.net/lesson-electric-26-connect-home-stereo-speakers.html#faq)
- 盧家宏《吉他之鑰》[电吉他 · 用细一点的弦，会不会让我「练不出手指力气」？](https://www.guitarlu.net/lesson-electric-27-string-gauge-09-10-11.html#faq)
- 盧家宏《吉他之鑰》[电吉他 · 摇杆可以拔下来吗？不用会不会坏？](https://www.guitarlu.net/lesson-electric-28-whammy-bar-how-to-use.html#faq)
- 盧家宏《吉他之鑰》[电吉他 · 主动式拾音器的电池没电，吉他就完全不能弹了吗？](https://www.guitarlu.net/lesson-electric-31-active-vs-passive-pickups.html#faq)
- 盧家宏《吉他之鑰》[电吉他 · 电吉他一定要买保养组吗？](https://www.guitarlu.net/lesson-electric-39-electric-guitar-care-cleaning.html#faq)
- 盧家宏《吉他之鑰》[电吉他 · 保护膜不撕，会比较保值吗？](https://www.guitarlu.net/lesson-electric-40-new-electric-guitar-first-day-checklist.html#faq)
- 盧家宏《吉他之鑰》[电吉他 · 电吉他不接音箱可以练吗？](https://www.guitarlu.net/lesson-electric-50-electric-vs-acoustic-guitar.html#faq)
- 盧家宏《吉他之鑰》[吉他 · 网路上买二手琴看不到实品怎么办？](https://www.guitarlu.net/lesson-repair-03-used-guitar-inspection.html#faq)
- 盧家宏《吉他之鑰》[吉他 · 在家练习买 100 瓦音箱会不会比较好？](https://www.guitarlu.net/lesson-repair-04-amplifier-buying.html#faq)
- 盧家宏《吉他之鑰》[吉他 · 效果器一定要照顺序接吗？](https://www.guitarlu.net/lesson-repair-05-effects-pedal-buying.html#faq)
- 盧家宏《吉他之鑰》[吉他 · 弦钮螺帽要多久检查一次？](https://www.guitarlu.net/lesson-repair-15-tuners-loose-replace-upgrade.html#faq)
- 盧家宏《吉他之鑰》[吉他 · 什么时候该换品丝，而不是整平？](https://www.guitarlu.net/lesson-repair-18-refret-full.html#faq)
- 盧家宏《吉他之鑰》[吉他 · 木吉他拾音器要选哪一种？](https://www.guitarlu.net/lesson-repair-19-acoustic-pickup-install.html#faq)
- 盧家宏《吉他之鑰》[吉他 · 调整杆可以用来调弦距吗？](https://www.guitarlu.net/lesson-repair-06-neck-relief-truss-rod.html#faq)
- 盧家宏《吉他之鑰》[吉他 · 弦距越低越好吗？](https://www.guitarlu.net/lesson-repair-07-action-nut-saddle.html#faq)
- 盧家宏《吉他之鑰》[吉他 · 新买的吉他就打弦正常吗？](https://www.guitarlu.net/lesson-repair-09-fret-buzz-troubleshooting.html#faq)
- 盧家宏《吉他之鑰》[吉他 · 琴衍凹槽会影响声音吗？](https://www.guitarlu.net/lesson-repair-10-fret-care-leveling-refret.html#faq)
- 盧家宏《吉他之鑰》[吉他 · 木吉他琴桥翘起来要怎么确认？](https://www.guitarlu.net/lesson-repair-20-bridge-reglue-plate.html#faq)
- 盧家宏《吉他之鑰》[电吉他 · 效果器接线顺序](https://www.guitarlu.net/lesson-electric-03-effects-pedals.html#s4)
- 盧家宏《吉他之鑰》[电吉他 · 闷音的手掌位置与压力](https://www.guitarlu.net/lesson-electric-06-palm-mute-rock-rhythm.html#s0)
- 盧家宏《吉他之鑰》[电吉他 · 推弦 音准练习：先弹目标音，再推到一样高](https://www.guitarlu.net/lesson-electric-08-string-bending.html#s1)
- 盧家宏《吉他之鑰》[电吉他 · 乐队合奏 两把吉他怎么分工：错开音域与节奏](https://www.guitarlu.net/lesson-electric-14-playing-in-a-band.html#s3)
- 盧家宏《吉他之鑰》[电吉他 · 三种常见拾音器：单线圈、双线圈、P-90](https://www.guitarlu.net/lesson-electric-24-pickups-single-coil-humbucker-switch.html#s0)
- 盧家宏《吉他之鑰》[电吉他 · 尖叫泛音 拨片怎么拿](https://www.guitarlu.net/lesson-electric-44-pinch-harmonics.html#s1)

## 带原文定位的实操笔记

[观澜实操笔记](../scripts/data/practical-notes.jsonl)保留每条的来源、链接、页码或文件行号及参考文件的 SHA-256。构建时同时校验正文和出处。

- 羽毛球基础训练的 8 条笔记参考 [hakupao/badminton-coach 的中文技术与训练资料](https://github.com/hakupao/badminton-coach/tree/c72248ce25b89964225b71766e73f4b08704ddd8/content/i18n/zh)。鹦鹉日常互动的 10 条笔记参考 [topedu2008/parrot-diary 的饲养指南素材](https://github.com/topedu2008/parrot-diary/blob/fbfcf001555a3728c02ced5ff7206fee35ff33be/docs/饲养指南素材.md)。这部分是观澜根据事实自行撰写的短文，标为“原撰事实摘要”，不包含这两个项目的原文件、图片或代码，未对两个项目的资料宣称开源许可。
- 农业部《宠物饲养与照顾指南·鸟类篇》的 13 条内容根据[农业部发布的资料](https://animal.moa.gov.tw/Frontend/News/Detail/N0000000002133)及[桃园市政府动物保护处提供的 PDF](https://animal.tycg.gov.tw/News_Content.aspx?n=8545&s=1602448&sms=12544)整理。依据[政府网站资料开放宣告](https://animal.moa.gov.tw/Frontend/VUC/OpenDeclare)，标明出处，改写为简体中文短文，并在记录中附原 PDF 文件页码。仅涉及环境、用品和日常互动，未选用照片、图表或第三方素材。引用时保留原出处和改编说明。
- 非洲迷你刺猬的 10 条笔记参考[佛罗里达大学兽医学院](https://smallanimal.vethospital.ufl.edu/clinical-services/zoological-medicine/how-to-care-for-your-pet-hedgehog/)和[伊利诺伊大学兽医学院](https://vetmed.illinois.edu/pet-health-columns/hedgehog-pets/)。豹纹守宫的 10 条笔记参考[利物浦大学兽医教学诊所资料](https://www.liverpool.ac.uk/media/livacuk/facultyofhealthandlifesciences/universityveterinarypractice/Leopard%2Cgecko.pdf)和 [Gencko Studio 的饲育指南](https://www.genckobreeding.com/care)。观澜根据事实独立撰写中文笔记，仅收录日常饲养和环境设置，不分发这些网站的文章、照片或原版 PDF。原网站的版权和许可不作变更。原网页可能更新，记录中的摘要值对应核对时的版本。

### 汉服、手工、艺术、宠物、亲子游戏与体育

以下为观澜依据公开资料独立撰写的中文事实笔记。链接指向参考网页，外文机构的数字和建议保留对应物种或适用月龄。原始网页不随包分发。

婴儿用品清洁笔记参考美国疾病控制与预防中心（CDC）公开资料。原资料可从 [CDC 官网](https://www.cdc.gov/) 免费获取。本文与链接不代表美国政府、美国卫生与公众服务部（HHS）、CDC 或 ATSDR 对观澜的认可或推荐。设备保养说明仅适用于标题列出的厂商和型号。

| 主题 | 原文 | 笔记内容 |
|---|---|---|
| 汉服 | [硅谷汉服社](https://www.chinesecultureinhightech.org/culture/daily) | 交领右衽和系带的顺序、襦裙和宫绦的打结方式 |
| 汉服 | [伊秀服饰网](https://dress.yxlady.com/List_100/List_108/2880023.shtml) | 一片式穿孔褶裙 |
| 汉服 | [山东轻工职业学院图书馆](https://library.sdlivc.edu.cn/info/1060/9021.htm) | 深衣和襦裙的结构 |
| 文玩核桃 | [新浪收藏](https://collection.sina.cn/wenwan/2016-10-18/detail-ifxwvpaq1586661.d.html) | 刷子的选择和先后顺序、盘玩时刷核桃的作用 |
| 文玩核桃 | [今晚经济周报（新浪河北转载）](https://hebei.sina.com.cn/wenhua/collect/2014-12-24/07151442.html) | 纹路里的积垢和剔污工具、上油与颜色、暂停盘玩时收纳 |
| 二次元周边 | [中央广播电视总台中国之声（新华网转载）](https://www.xinhuanet.com/legal/20241113/497a5b088ed04f29a54ff06b8097a94c/c.html) | 谷子的含义 |
| 二次元周边 | [中国经济周刊](https://paper.people.com.cn/zgjjzk/pc/content/202501/30/content_30061358.html) | 吧唧、立牌和纸片 |
| 吧唧徽章 | [DIGITA](https://www.digitaprint.jp/badge_caution_2.php) | 佩戴时沾水和防锈、长期保存和干燥剂 |
| 吧唧徽章 | [缶バッジ研究所](https://canb-c.com/pages/storage) | 防刮和背面清洁 |
| 亚克力立牌 | [Watts](https://watts-online.jp/blogs/column/681478291756) | 便携收纳盒的内衬 |
| 收藏卡牌 | [Mercari](https://jp-news.mercari.com/contents/12805) | 小卡和卡套的尺寸、卡片翘曲和保存湿度 |
| 街舞 | [HashtagDance](https://www.hashtagdance.com/hip-hop-dance-moves-for-beginners/) | 嘻哈舞 Bounce 的上下律动、嘻哈舞 Rock 的胸部律动、嘻哈舞 Two Step 并步、Running Man 奔跑步、Roger Rabbit 和奔跑步的区别、Cabbage Patch 绕臂动作、Breaking 的 Toprock 交叉步、分解练习和即兴 |
| 毛笔书法 | [兰陵县第二实验小学](https://www.lanling.gov.cn/info/4423/58193.htm) | 写字坐姿和执笔、长横的起笔、行笔和收笔 |
| 毛笔书法 | [品才网](https://www.pincai.com/article/4795735.htm) | 斜撇的运笔和出锋、横画的粗细和倾斜 |
| 毛笔书法 | [品才网](https://www.pincai.com/article/4806136.htm) | 认识米字格 |
| 香道 | [广州市黄埔区永和街道](https://www.hp.gov.cn/gzjg/jz/yhjdbsc/xxgk/content/post_10804086.html) | 打香篆的顺序和用力 |
| 莞香制作 | [中国非物质文化遗产网](https://www.ihchina.cn/Article/Index/detail?id=14748) | 理香和拣香、合香与窨香的区别、莞香的用途和形态 |
| 毛笔书法 | [Qi Ming Calligraphy](https://qimingcalligraphy.com/prepare-and-care-for-chinese-calligraphy-brush/) | 新毛笔开笔与水温、开笔容器和笔尖、开笔后第一次蘸墨 |
| 毛笔书法 | [奈良笔 Akashiya](https://www.akashiya-fude.co.jp/fude-oteire/) | 大楷笔局部开锋后的清洗、散锋毛笔洗笔和积墨、毛笔收纳和笔帽 |
| 汉服马面裙 | [东华大学出版社](https://dhupress.dhu.edu.cn/2024/0927/c17159a351208/page.htm) | 裙门的数量和穿着位置、明代和清代的褶子与装饰 |
| 汉服 | [长安汉服](https://www.changanhanfu.com/blog/hanfu-care-wash-storage) | 刺绣、织金与机洗、定褶马面裙的洗护和晾干 |
| 汉服马面裙 | [PandaSilk](https://www.pandasilk.com/zh-hans/product/mamianqun/) | 熨烫褶子和衣柜收纳 |
| 香道 | [山田松香木店](https://yamadamatsu.co.jp/practice/monkou/) | 闻香的含义、隔火熏香的银叶和火窗、闻香时的呼吸 |
| 玉米蛇 | [英国皇家防止虐待动物协会](https://www.rspca.org.uk/adviceandwelfare/pets/other/cornsnake) | 躲避屋的数量和位置、晒点温度和冷端测温、为什么只加热饲养箱一端、喂食后多久可以上手、上手姿势和时间 |
| 玉米蛇 | [PetMD](https://www.petmd.com/reptile/corn-snake-care-sheet) | 蜕皮期眼睛发白与上手 |
| 睫角守宫 | [英国皇家防止虐待动物协会](https://www.rspca.org.uk/adviceandwelfare/pets/other/crestedgecko) | 湿度、喷水和积水、喷水和水碗、上手和断尾、树栖布景和攀爬树枝、保湿底材 |
| 鬃狮蜥 | [英国皇家防止虐待动物协会](https://www.rspca.org.uk/adviceandwelfare/pets/other/beardeddragon) | 饲养箱温度和晒点、攀爬布景和躲避屋、UVB 灯的位置和隔窗晒太阳、上手姿势和退避信号 |
| 亲子游戏 | [联合国儿童基金会](https://www.unicef.org/parenting/child-care/21-learning-activities-babies-and-toddlers) | 2个月宝宝的轮流对话、4个月宝宝的亲子阅读、4个月宝宝的布料触觉游戏、6个月宝宝够玩具的翻身游戏、6个月宝宝的户外观察、9个月宝宝带头的模仿游戏、9个月宝宝听指令拍手、1岁宝宝藏玩具找物游戏、1岁宝宝指物说话、18个月宝宝玩过家家、18个月宝宝的装箱取物游戏、2岁宝宝的家务分类游戏、2岁宝宝搭积木游戏 |
| 羽毛球 | [World Badminton 规则汇编](https://www.worldbadminton.com/rules/index.html) | 压线与出界、网柱的高度和安装位置、球网两端和中间的高度、羽毛根数、长度与球重、试球速的方法和落点、球拍最大长度和宽度、挑边、发球和接发球选择权、15分制与21分制的平分和封顶、决胜局何时换边、发球擦网和落点、发球动作的停顿和延误、发球和接发球的脚步、踩线、旋转发球和击球部位、发球的高度限制、发球挥空和漏球、接发球没准备好、双打发球时搭档站位、单打的左右发球区和发球权、双打发球区和接发球人、双打得分后要不要换位、双打发球顺序和轮转、下一局谁先发球、发球区错误或发球顺序错了、发球挂网和回合中挂网、打到身体、衣服和天花板、连击、持球与拍框拍线、触网和过网击球、网下越界和妨碍击球、重发球的情形和处理、死球的判断、局中休息与局间休息、场外指导与接收建议、违纪处罚和取消资格、裁判长、裁判员与司线员分工 |
| 亲子游戏 | [联合国儿童基金会](https://www.unicef.org/turkiye/en/stories/indoor-play-ideas-stimulate-young-children-home) | 0至9个月宝宝的躲猫猫游戏、0至9个月宝宝认物游戏、0至9个月在家教宝宝认识身体部位、1岁至2岁孩子的厨房打击乐游戏、1岁至2岁孩子的自由涂鸦游戏、3岁至4岁孩子的换装游戏、3岁至4岁孩子的听声音猜动物游戏、3岁至4岁孩子的身体动作游戏、5岁至8岁孩子的角色扮演游戏 |
| 婴儿用品 | [美国疾控中心 CDC 免费指南，引用不代表美政府或其部门背书](https://www.cdc.gov/hygiene/about/clean-sanitize-store-infant-feeding-items.html) | 配方奶粉罐开封前的外部清洁、奶粉勺弄脏后的清洗与晾干、洗碗机清洗奶瓶与小配件、手洗奶瓶和清洗奶嘴孔、奶瓶清洗盆与专用刷、奶瓶清洗后怎么晾干和收纳 |
| 婴儿用品 | [美国疾控中心 CDC 免费指南，引用不代表美政府或其部门背书](https://www.cdc.gov/hygiene/about/about-breast-pump-hygiene.html) | 吸奶器软管里的冷凝水珠、吸奶器软管进奶或发霉、吸奶器软管的例行清洗和外壁清洁、吸奶器每次用完后要拆洗的部件 |
| 婴儿用品 | [Anex](https://anexbaby.com/cn-cn/customer-service/how-to-care) | 【型号 Anex IQ】婴儿推车的轮子和轴承清洁、【型号 Anex Air-X】婴儿推车的轴承保养、【型号 Anex Air-X2】婴儿推车的外层清洗 |
| 鹦鹉 | [世界鹦鹉信托基金会](https://parrots.org/focus/improving-parrot-care/the-power-of-positive-reinforcement/) | 训练中的正向强化、能否用喷水纠正行为 |
| 鹦鹉 | [VCA 动物医院](https://vcahospitals.com/know-your-pet/taming-training-talking-to-birds) | 新到家多久开始训练、从上棍过渡到上手、上手时先伸嘴、上来和停留两个口令、为什么学会了电话铃声 |
| 虎皮鹦鹉 | [VCA 动物医院](https://vcahospitals.com/know-your-pet/budgies-general) | 幼鸟额头的条纹、成年虎皮鹦鹉分公母、平均寿命与体型 |
| 鹦鹉 | [VCA 动物医院](https://vcahospitals.com/know-your-pet/cage-hygiene-in-birds) | 笼底铺纸多久换一次、食盆水碗清洗频率 |
| 鹦鹉 | [VCA 动物医院](https://vcahospitals.com/know-your-pet/bathing-birds) | 多久洗一次澡、洗澡的水温和沐浴液、怎样用喷壶洗澡 |
| 鹦鹉 | [VCA 动物医院](https://vcahospitals.com/know-your-pet/perches-for-birds) | 站杆直径与脚趾抓握、棉绳站棍起毛了怎么办、站棍沾上鸟粪怎么洗 |
| 鹦鹉 | [VCA 动物医院](https://vcahospitals.com/know-your-pet/topics/new-pet) | 新鸟进家要隔离多久、隔离后两只鸟如何见面、合笼前打架怎么办 |
| 鹦鹉 | [VCA 动物医院](https://vcahospitals.com/know-your-pet/biting-and-screaming-in-birds) | 伸手前怎样看咬人信号、清晨和傍晚总叫、怎么改掉用尖叫吸引注意 |
| 鹦鹉 | [英国 RSPCA](https://www.rspca.org.uk/adviceandwelfare/pets/birds/training) | 怕外出笼，如何练习靠近、进运输笼后何时关门 |
| 鹦鹉 | [Lafeber](https://lafeber.com/pet-birds/bird-behavior/) | 鸟喙发出咔嗒声、吃完东西总在站棍上蹭嘴、睡前磨嘴是什么原因、玄凤鹦鹉哈气怎么办、抓着站杆原地扇翅膀、人一离开房间鹦鹉就叫、尾羽展开成扇形、玄凤鹦鹉冠羽竖起来 |
| 鹦鹉 | [澳大利亚 RSPCA](https://kb.rspca.org.au/categories/companion-animals/other-pets/birds/how-can-i-keep-my-birds-entertained-alert-and-interested-in-their-environment) | 第一次使用觅食盒、给鹦鹉放音乐或视频 |
| 鹦鹉 | [BirdTricks](https://birdtricksstore.com/blogs/parrot-care-blog/target-training-and-clicker-conditioning) | 目标棒训练第一步、目标棒训练时咬坏棒子、目标训练在笼里怎么做 |
| 鹦鹉 | [BirdTricks](https://birdtricksstore.com/blogs/parrot-care-blog/how-to-clicker-train-your-bird) | 响片训练怎么开始、没有响片怎样标记正确动作、怕人只敢抢零食怎么练 |
| 玄凤鹦鹉 | [Lafeber](https://lafeber.com/pet-birds/species/cockatiel/) | 头顶的冠羽能显示什么情绪、磨嘴和放松时的表现、对着镜子吹口哨、会说话还是只会吹口哨、离开房间后一直叫、笼门和笼内空间、怎么安排地面觅食、适合啃咬的玩具 |
| 鹦鹉 | [澳大利亚 RSPCA](https://kb.rspca.org.au/categories/companion-animals/other-pets/birds/what-kind-of-enclosure-does-my-bird-need) | 能否在站棍上裹砂纸、选什么材质的食盆和水碗、食盆和水碗为什么要分开放 |
| 非洲迷你刺猬 | [VCA 动物医院](https://vcahospitals.com/a-plus/know-your-pet/hedgehogs---feeding) | 能否喂院子里的虫、体重管理和运动、是否需要另补维生素、水壶清洗和检查 |
| 非洲迷你刺猬 | [VCA 动物医院](https://vcahospitals.com/westcreek/know-your-pet/hedgehogs---housing) | 两只刺猬能否合笼、为什么要勤清理笼子 |
| 非洲迷你刺猬 | [VCA 动物医院](https://vcahospitals.com/know-your-pet/hedgehogs---owning) | 宠物刺猬需要冬眠吗、缩成球、哈气和竖刺、为什么往背上涂口水 |
| 非洲迷你刺猬 | [MSD 兽医手册](https://www.msdvetmanual.com/exotic-and-laboratory-animals/four-toed-african-pygmy-hedgehogs/management-of-four-toed-african-pygmy-hedgehogs?autoredirectid=51440) | 饲养箱通风和防逃、垫料厚度与钻洞区、适宜温度和湿度、每天的光照时间、跑轮能用铁丝网吗、放风和丰富环境、多久称一次体重、能否喂牛奶、生肉和蛋、换粮和饮水、缩成球时观察腹部 |
| 非洲迷你刺猬 | [伊利诺伊大学兽医学院](https://vetmed.illinois.edu/pet-health-columns/hedgehog-pets/) | 刚到家如何熟悉主人气味 |
| 非洲迷你刺猬 | [伊利诺伊大学兽医学院](https://vetmed.illinois.edu/pet-health-columns/how-to-care-for-your-hedgehog/) | 木屑垫材的选择、多久换垫料、洗笼子、躲避屋的材料和入口、喂虫前怎样准备、接触后为什么要洗手 |
| 豹纹守宫 | [英国 RSPCA](https://www.rspca.org.uk/adviceandwelfare/pets/other/leopardgecko) | UVB 灯装在哪边、怎样检查 UVB 强度、夜间需要留灯吗、饲养箱多久清理一次、水盆放在冷区还是热区、幼体和成体喂食频率、没吃完的活虫要拿出来吗、湿躲用什么材料、多久喷水、能用钙砂或木片做底材吗、新饲养箱要先空跑多久 |
| 爬宠 | [英国 RSPCA](https://www.rspca.org.uk/adviceandwelfare/pets/other/hides) | 躲避屋要多大、怎样自制躲避屋、湿躲是什么 |
| 玉米蛇 | [英国 RSPCA](https://www.rspca.org.uk/adviceandwelfare/pets/other/cornsnake) | 饲养箱长宽高怎么选、夜间温度和加热、湿度多大、太高了怎么办、白化玉米蛇的紫外线强度、玉米蛇晚上要开灯吗、多久清洁一次饲养箱、水盆大小、位置和换水、幼蛇和成蛇多久喂一次、在原箱还是换箱喂食、玉米蛇需要攀爬树枝吗、湿躲和普通躲避屋怎么配、底材能只铺沙子吗 |
| 鬃狮蜥 | [VCA 动物医院](https://vcahospitals.com/know-your-pet/bearded-dragons-feeding) | 幼体和成体分别吃什么、蔬菜怎么处理、水果能当主食吗、能喂野外抓的虫吗、饲料虫喂前怎么准备、水碗和换水 |
| 鬃狮蜥 | [英国 RSPCA](https://www.rspca.org.uk/en/adviceandwelfare/pets/other/beardeddragon) | 湿度计放哪一端、UV 灯为什么要换、晚上要关吗、喂什么虫、多大合适、底材选择和钙砂风险、两只鬃狮蜥可以合养吗、刚到家多久可以上手 |
| 徽章 | [稻荷家](https://inarihouse.com/badge-storage-guide/) | 收纳册的格子选多宽、吧唧要单独装保护套吗、不同尺寸怎么分装、别针朝向和收纳册摆放、亚克力吧唧要撕膜吗、吧唧怎么防潮防锈、吧唧背面有锈点怎么办、能否用酒精擦吧唧、挂包上怎样防掉 |
| 痛包 | [稻荷家](https://inarihouse.com/badge-storage-guide/) | 大小不一的徽章怎么排版、吧唧需要留间距吗 |
| 痛包 | [推しグッズ入荷手帳](https://nyuka-techo.com/yomimono/itabag/) | A4、A3 是包的尺寸还是展示窗的尺寸、不重叠时能排多少个吧唧、吧唧怎样错位排、异形排版怎么试位置、不用刺穿包布怎么固定吧唧、普通帆布包可以做痛包吗、买布包还是皮包、一板徽章大概多重 |
| 亚克力立牌 | [MONOファーム](https://mono-farm.com/column/oshi_goods_hokan/) | 底座怎么装才不刮花、展示为什么会发黄 |
| 二次元周边 | [MONOファーム](https://mono-farm.com/column/oshi_goods_hokan/) | 吧唧的 OPP 袋怎么封口、毛绒玩偶能用塑料袋密封吗、毛绒玩偶怎么除尘、海报怎么卷起来存放、海报展示怎么防褪色、生写和明信片怎么收纳、演唱会后荧光棒里的电池怎么收 |
| 亚克力立牌 | [株式会社ユニット](https://note.com/unit_note/n/nab22e98d0e3b) | 立牌能用酒精擦吗 |
| 手办 | [株式会社ユニット](https://note.com/unit_note/n/nab22e98d0e3b) | 日常怎么清灰、包装盒晒褪色了怎么办 |
