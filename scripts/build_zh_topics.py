"""Build the Chinese topical passage snapshot. No queries or benchmark inputs.

See docs/SOURCE_ATTRIBUTION.md. PyArrow is only used by this packaging script.
"""

from __future__ import annotations

import argparse
import hashlib
import heapq
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import opencc
from build_zh_reference import DEFINITION, pack

SHA256 = (
    "853ddf4a138c792ad7386d6de831788f96326c03e1e3349f7a315498392e8b56",
    "038b08e5aae38b5a1671794cee3fa0d4952c0d00fa0890a903d2de3f3fe5f703",
    "ec8f6c0dd1418b8fcd454278fb4f2bc7cd0ce8312f29c80b672533942601338f",
    "4884e4933fa91f46dc9bf711db8be07f368da59b8cfc2e00e895a65a3284cbb1",
    "415a5cd235a359a009c6bd6d488c3d9ee81ed3220b9f33fd04214558bc5150cd",
    "803ae27118b1daf9be4403b57b679b8ce065fbffdfdea0c33c517255c17478df",
)
# Use broad subject labels from the article and its category footer. These
# allocate space to tutorials, crafts and technical concepts over biographies.
SUBJECT = re.compile(
    r"艺术|工艺|体育|运动|竞技|棋类|球类|健身|器材|乐器|乐理|音乐术语|演奏|音频|"
    r"音响|绘画|动画术语|漫画术语|游戏术语|游戏规则|设计|摄影|图像|书画|书法|"
    r"民俗|手工|服装|服饰|纺织|戏剧|曲艺|陶瓷|木工|珠宝|宝石|收藏|文具|印刷|"
    r"宠物|观赏|栽培|园艺|饲养|养殖|农业|食材|烹饪|料理|菜肴|饮料|食品|美食|"
    r"教育|学习方法|育儿|训练|户外|登山|旅行|天文|气象|家用|家具|电器|材料|"
    r"工程|机械|制造|建筑|电子学|电子产品|计算机|软件|程序设计|编程|数字技术|"
    r"科学术语|学术语|数学|物理学|语言学|经济学|原理|操作方法|技术术语"
)
OMIT = re.compile(
    r"位于|坐落|(?:[12]\d{3}年|年出生|年生|出生于|生于|逝世)|成立于|创立于|现任|"
    r"现有|目前|截至|最新|现今|近年来|行政区|公司|列表|^.{0,12}(?:可以指|可指|可以是)|"
    r"出版社|电视剧|电影|专辑|歌曲|单曲|动画片|电视台|俱乐部|联赛|代表队|运动员|"
    r"模式产地|人物|艺人|导演|主演|职业选手|战役|政党|"
    r"患者|药物|诊断|处方|剂量|用药|治疗|急救|医疗|疾病|手术|症状|临床|有毒|"
    r"武器|炸药|枪械|歌词|乐谱|消歧义|https?:|[<>\[\]{}\\]|维基百科|版权"
)
HOW = re.compile(
    r"先将|然后|接着|必须|需要|注意|建议|应当|避免|通常|一般|可以用|可以将|"
    r"常用|用于|作用|方法|步骤|规则|做法|操作|使用|用来|技巧|原理|称为|是指|"
    r"分为|不同|区别|如果|因为|因此|由于|所以|例如|优点|缺点|特点|适合|选择|不能"
)
# Look for practical guidance even when the first sentence is taxonomic.
PRACTICE = re.compile(
    r"饲养|养护|繁殖方法|栽培|浇水|施肥|烹调|制作方法|演奏|操作方法|技法|"
    r"练习|比赛规则|使用方法|调节|调试|安装步骤|故障|保养|修复"
)
TAXON = re.compile(r"分布于|学名[：:]")
TITLE = re.compile(r"[\u3400-\u9fffA-Za-z0-9-]{2,14}(?: \([\u3400-\u9fff]{2,8}\))?")
END = re.compile(r"^(?:参考(?:资料|文献)|注释|相关条目|外部链接|参见|参考来源)\s*$")
SEP = "¶"


def chunk(text: str, length: int) -> str:
    if len(text) <= length:
        return text
    stop = text.rfind("。", 60, length)
    return text[: stop + 1] if stop >= 0 else text[: length - 1] + "…"


def read(part: tuple[Path, str]):
    import pyarrow.parquet as pq

    path, expected = part
    with path.open("rb") as src:
        if hashlib.file_digest(src, "sha256").hexdigest() != expected:
            raise ValueError("Unexpected Wikipedia snapshot " + path.name)
    chars = Path(opencc.__file__).parent / "dictionary/TSCharacters.txt"
    table = {
        ord(s[0]): s[1]
        for line in chars.read_text(encoding="utf-8").splitlines()
        if len(s := line.split()) > 1 and len(s[0]) == 1
    }
    rows = []
    for batch in pq.ParquetFile(path).iter_batches(2048, columns=["title", "text"]):
        for raw, text in zip(*[column.to_pylist() for column in batch.columns], strict=True):
            if not TITLE.fullmatch(raw) or len(text) < 60 or not re.search("[\u3400-\u9fff]", raw):
                continue
            title = raw.translate(table).split(" (")[0]
            if title.endswith(
                (
                    "列表",
                    "学校",
                    "公司",
                    "大学",
                    "小学",
                    "车站",
                    "中学",
                    "公路",
                    "省",
                    "镇",
                    "乡",
                    "机场",
                    "村",
                    "街道",
                    "大楼",
                    "大厦",
                    "教堂",
                    "车队",
                    "小行星",
                    "医院",
                    "学院",
                    "俱乐部",
                )
            ):
                continue
            start = text[:235].translate(table)
            if (
                title not in start[:55]
                or OMIT.search(start[:117])
                or not DEFINITION.search(start[:96])
            ):
                continue
            focus = bool(SUBJECT.search(start[:125] + " " + text[-140:].translate(table)))
            if not focus or TAXON.search(start[:117]):
                practice = (
                    PRACTICE.search(text[:3500].translate(table)) if len(title) <= 8 else None
                )
                if not practice and TAXON.search(start[:117]):
                    continue
                focus = focus or bool(practice)
            if not focus and len(title) > 8:
                continue
            parts = []
            for i, line in enumerate(text[: 11000 if focus else 2900].splitlines()[:130]):
                if not line:
                    continue
                para = " ".join(line.translate(table).split())
                if END.fullmatch(para):
                    break
                if len(para) < 26 or SEP in para or OMIT.search(para[:95]) or "。" not in para:
                    continue
                if not parts and title not in para[:56]:
                    continue
                # A long introductory paragraph often switches to instructions
                # after the definition. Preserve subsequent complete sentences
                # as separate candidates without joining unrelated paragraphs.
                for j in range(4 if focus else 1):
                    segment = chunk(para, 240 if focus else 193)
                    if len(segment) >= 26 and not OMIT.search(segment):
                        value = (
                            len(set(HOW.findall(segment)))
                            + (2 if title in segment else 0)
                            + (3 if PRACTICE.search(segment) else 0)
                        )
                        parts.append((value, -i * 4 - j, segment))
                    if not segment.endswith("。") or len(segment) >= len(para):
                        break
                    para = para[len(segment) :].strip()
                    if not parts:
                        break
                if not focus and len(parts) >= 3:
                    break
            if not parts:
                continue
            lead = parts[0][2]
            if title not in lead[:56] or not DEFINITION.search(lead[:96]):
                continue
            bonus = max((p[0] for p in parts), default=0)
            score = 9 * focus + min(6, bonus) + min(len(lead), 160) // 40 - max(0, len(title) - 5)
            # A fixed number of slots lets one long passage crowd out
            # several short definitions. Bound the uncompressed record too.
            excerpts = [lead]
            room = (1050 if focus else 420) - len(lead)
            for value, _, passage in sorted(parts[1:], reverse=True):
                if value < 3 or len(excerpts) >= (9 if focus else 3):
                    break
                if passage not in excerpts and len(passage) + 1 <= room:
                    excerpts.append(passage)
                    room -= len(passage) + 1
            body = SEP.join(excerpts)
            rows.append((score, title, raw, body))
    print(path.name, len(rows), flush=True)
    return rows


def build(source: Path, output: Path):
    parts = [(source / f"train-{i:05d}-of-00006.parquet", key) for i, key in enumerate(SHA256)]
    with ProcessPoolExecutor(4) as pool:
        rows = [item for shard in pool.map(read, parts) for item in shard]
    selected = heapq.nlargest(64000, rows)
    print(
        len(rows),
        len(selected),
        sum(1 for x in selected if SEP in x[3]),
        sum(len(x[3]) for x in selected),
        flush=True,
    )
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from guanlan.indexes.reference import compact

    pack(
        sorted(
            ((original, title, text) for _, title, original, text in selected), key=lambda x: x[1]
        ),
        output,
        magic=b"GLR2",
    )
    output.write_bytes(compact(output.read_bytes()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    build(args.source, args.output)
