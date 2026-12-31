"""Build a deterministic, attributed Chinese manuals JSONL offline from pinned inputs.

See docs/MANUALS_ATTRIBUTION.md for licenses, scope and usage. No build-time
downloads happen unless explicitly requested. Never extract or execute upstream files.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
import subprocess
import tarfile
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import quote

COOK = "Anduin2017/HowToCook"
TLDR = "tldr-pages/tldr"
GODOT = "godotengine/godot-docs-l10n"
COOK_REV = "7263e6ed9a0defd0227151532afbd09a5cffa458"
TLDR_REV = "23d5d3056ab2cdff0f1bc79dd3bdee8a984127b6"
GODOT_REV = "a6c8724535f1502558606dc29923f2d645177b50"
MOVES = "Crazycreate/badminton-moves"
COFFEE = "nocoo/coffee"
MOVES_REV = "05983f4e610dd6d56a6dbb0dbd342d6a248bc88d"
COFFEE_REV = "ae367b26ba84eceb033c28dd4617821dbd76216e"
SKI = "aisuanle/Private-ski-instructor"
SKI_REV = "de56d4e9dc659b54d1def8142320f5aabd69f00d"
READING = "mitoly/noob-dad"
READING_REV = "873a5997a6fc7fbe8d6f60acea5923001f1dc2aa"
LEAF = "lq351311572-dotcom/leafmate"
LEAF_REV = "703f76ddf3f4365bb70654e123cde09ef8e5d9e4"
BARISTA = "mkc2077/barista-skill"
BARISTA_REV = "3be6d1f190ff687968bc2627c0b7c4c5cfd522d5"
GUITAR = "KamiOrz/GuitarAssistant"
GUITAR_REV = "33a0ff7924cccddc908aeea0f0e81880560c5f92"
INPUTS = {
    "guitarassistant.tar.gz": (
        f"https://codeload.github.com/{GUITAR}/tar.gz/{GUITAR_REV}",
        "0d62b7bab402f3a9be8cd39cbda542b530a49f20ea79c2d8b5b41dcb9690973f",
    ),
    "leafmate.tar.gz": (
        f"https://codeload.github.com/{LEAF}/tar.gz/{LEAF_REV}",
        "0ffe14326dbbfdf2f619a74371189d3c5fa2e92b7e9e2dea6a7d8439ffd129dc",
    ),
    "barista.tar.gz": (
        f"https://codeload.github.com/{BARISTA}/tar.gz/{BARISTA_REV}",
        "0442fa583bae60d9350cdbcc3e6c08838a9ac7a14f5ea338dd7aebb491d08d96",
    ),
    "reading.tar.gz": (
        f"https://codeload.github.com/{READING}/tar.gz/{READING_REV}",
        "61be9bc207b79beaaac5ea42bca2e84d35c3646368d445ca39081dcf38a2de40",
    ),
    "ski.tar.gz": (
        f"https://codeload.github.com/{SKI}/tar.gz/{SKI_REV}",
        "70e41884d20836d6936a71aaac46277055ae03d42bf73e5d58096de495dfb87e",
    ),
    "badminton-moves.tar.gz": (
        f"https://codeload.github.com/{MOVES}/tar.gz/{MOVES_REV}",
        "67c8dad2a50e1089a3210da4dde1758ee81caa7d1d4ecea89e18ffab55268bba",
    ),
    "coffee.tar.gz": (
        f"https://codeload.github.com/{COFFEE}/tar.gz/{COFFEE_REV}",
        "12906f8053280edf2952fa897b6be662b4a8045fae959709ac30560c3b69053b",
    ),
    "HowToCook.tar.gz": (
        f"https://codeload.github.com/{COOK}/tar.gz/{COOK_REV}",
        "ff05abea529861f731372740b1769ce4fad9407eddbab97422958f9973ba5c25",
    ),
    "tldr.tar.gz": (
        f"https://codeload.github.com/{TLDR}/tar.gz/{TLDR_REV}",
        "f1cf9ff1af0424ee81fd5453e40993a0cdf9bbe8a66f48eb072bfcc278402397",
    ),
    "zh_CN.po": (
        f"https://raw.githubusercontent.com/{GODOT}/{GODOT_REV}/weblate/zh_CN.po",
        "6015f1bc1ffb86f1fd53d06a4f84ea756b7f0dd378445088cfd36d6e32b1fe3c",
    ),
}


def verify_inputs(cache: Path, download: bool) -> None:
    if download:
        cache.mkdir(parents=True, exist_ok=True)
    for name, (url, expected) in INPUTS.items():
        path = cache / name
        if not path.exists() and download:
            # Disable curlrc and restrict redirects. Save only a verified response.
            data = subprocess.check_output(
                [
                    "curl",
                    "-q",
                    "--proto",
                    "=https",
                    "-fsSL",
                    "--max-time",
                    "180",
                    "--max-filesize",
                    "150000000",
                    "--retry",
                    "2",
                    url,
                ]
            )
            if hashlib.sha256(data).hexdigest() != expected:
                raise ValueError(f"Unexpected SHA256 for {url}")
            with path.open("xb") as out:
                out.write(data)
        with path.open("rb") as stream:
            digest = hashlib.sha256()
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        if digest.hexdigest() != expected:
            raise ValueError(f"Unexpected SHA256 for {path}")


def markdown_files(archive: Path, folders: tuple[str, ...]):
    with tarfile.open(archive, "r:gz") as tar:
        for member in tar:
            path = member.name.partition("/")[2]
            if not path.startswith(folders) or not path.endswith(".md"):
                continue
            if member.isfile() and 0 < member.size <= 500_000:
                stream = tar.extractfile(member)
                if stream is not None:
                    yield path, stream.read().decode("utf-8-sig")


def record(title: str, url: str, paragraphs: list[str], source: str, license_id: str):
    return dict(title=title, url=url, text="\n".join(paragraphs), source=source, license=license_id)


def recipes(archive: Path):
    for path, document in markdown_files(archive, ("dishes/", "tips/")):
        if path.startswith("dishes/template/") or "转载自" in document:
            continue
        paragraphs = []
        title = ""
        for line in document.splitlines():
            if re.search(r"Issues?\b|Pull Requests?\b|预估烹饪难度|^## 附加内容", line, re.I):
                continue
            line = re.sub(r"!\[[^]]*\]\([^)]*\)", "", line)
            line = re.sub(r"\[([^]]+)\]\([^)]*\)", r"\1", line).strip()
            if not title and line.startswith("# "):
                title = line[2:].strip()
                continue
            # List entries can be individual cooking instructions. Keep their order.
            line = re.sub(r"^(?:#+|[-+*]|\d+[.)])(?:\s+|$)", "", line)
            line = line.replace("**", "").replace("`", "").strip()
            if line and not re.search(r"<!--|-->|https?://|^[-:| ]+$", line):
                paragraphs.append(line)
        if not title or len("".join(paragraphs)) < 90:
            continue
        if path.startswith("tips/"):
            title = "厨房技巧 · " + title
        yield record(
            title,
            f"https://github.com/{COOK}/blob/{COOK_REV}/{quote(path)}",
            paragraphs,
            "HowToCook",
            "Unlicense",
        )


# Select ordinary media, file, text and development tools. Never ingest all commands.
TOOLS = re.compile(
    r"7z[a-z]?|afconvert|anki|arduino|awk|basename|bat|bc|brew|bunzip2|bzcat|"
    r"cargo(?:-(?:build|check|doc|fmt|new|run|test|tree))?|cat|cd|clang\+\+|clang|cmake|"
    r"code|conda(?:-(?:activate|deactivate|list))?|cut|df|diff|du|echo|egrep|fc-list|fd|"
    r"feh|ffmpeg|fgrep|file|find|fzf|g\+\+|gcc|git(?:-(?:add|archive|bisect|blame|branch|"
    r"checkout|cherry-pick|clone|commit|describe|diff|fetch|grep|init|log|ls-files|merge|"
    r"pull|rebase|reflog|remote|restore|show|stash|status|switch|tag|worktree))?|go(?:fmt|"
    r"-build|-doc|-run)?|grep|gunzip|gzip|head|hugo|imgcat|javac?|join|jpegoptim|jq|"
    r"jupyter(?:lab|-lab)?|less|libreoffice|ls|magick(?:-[a-z]+)?|make|manim|matlab|"
    r"mkdir|mogrify|montage|more|mpv|mscore|mysql|nano|node|npm|nvim|pandoc|paste|pdfgrep|"
    r"pip(?:3|-check|-install)?|pnpm|printf|pwd|pyenv|python3?|qrencode|quarto|rg|"
    r"rustc|rustfmt|sort|sqlite3|tail|tar|tmux|tree|ufraw-batch|uniq|units|unrar|unzip|"
    r"uv(?:-add|-pip|-python|-sync|-tool|-venv)?|venv|vi|vim|virtualenv|vlc|wc|xz|yarn|"
    r"yq|zcat|zip|zipinfo|zopflipng|zotero|zstd"
)


def cheatsheets(archive: Path):
    for path, document in markdown_files(archive, ("pages.zh/common/",)):
        command = Path(path).stem
        if not TOOLS.fullmatch(command):
            continue
        paragraphs = []
        description = ""
        for line in document.splitlines():
            line = line.strip()
            if line.startswith("> ") and not re.search(r"参阅|另见|更多信息|https?://", line):
                paragraphs.append(line[2:].replace("`", ""))
                description = description or paragraphs[-1].split("。")[0]
            elif line.startswith("- "):
                paragraphs.append(line[2:].replace("`", ""))
            elif paragraphs and line.startswith("`") and line.endswith("`"):
                # Keep placeholders literal, including argument alternatives.
                paragraphs[-1] += " " + line[1:-1]
        if len(paragraphs) >= 3 and description and not description.startswith("此命令"):
            title = f"{command} 命令 · {description}"
            yield record(
                title,
                f"https://github.com/{TLDR}/blob/{TLDR_REV}/{quote(path)}",
                paragraphs,
                "tldr-pages 中文命令手册",
                "CC-BY-4.0",
            )


def plain_rst(s: str) -> str:
    s = re.sub(r":\w+:`([^`]+)`", r"\1", s)
    s = re.sub(r"\s*<(?:https?://|[\w-]+_)[^>]+>`?_?", "", s)
    s = re.sub(r"\*\*?([^*\n]+)\*\*?", r"\1", s)
    s = re.sub(r"\|([a-zA-Z_]+)\|", r"\1", s)
    return s.replace("`", "").replace("\\ ", "").strip()


def tutorials(catalog: Path):
    # Sphinx merges identical translations, so restore *every* source occurrence
    # and sort by RST line number rather than by the translation catalog order.
    pages: dict[str, dict[int, str]] = defaultdict(dict)
    for entry in catalog.read_text(encoding="utf-8").split("\n\n"):
        references, _, translation = entry.partition("\nmsgstr ")
        if not translation or "#, fuzzy" in references:
            continue
        paths = re.findall(
            r"\.\./\.\./docs/((?:getting_started|tutorials)/[\w/-]+)\.rst:(\d+)",
            references.partition("\nmsgid ")[0],
        )
        if not paths:
            continue
        text = "".join(
            json.loads(line) for line in translation.splitlines() if line.startswith('"')
        )
        text = plain_rst(text)
        if not text or re.search(r"https?://|@|(?:^|\s)doc_[a-z_]+", text):
            continue
        for path, number in paths:
            if path.startswith(
                ("tutorials/migrating/", "tutorials/networking/", "tutorials/export/")
            ):
                continue
            # Some nested RST table cells are recorded as line 1. They are
            # not page titles and cannot be placed reliably in source order.
            if int(number) >= 4 and (number == "4" or re.search(r"[\u3400-\u9fff]", text)):
                pages[path].setdefault(int(number), text)

    for path, lines in sorted(pages.items()):
        if path.endswith("/index") or 4 not in lines:
            continue
        first, *body = [lines[k] for k in sorted(lines)]
        if len(first) > 65 or len("".join(body)) < 180 or first.endswith("。"):
            continue
        if first in {"介绍", "概述", "简介"}:
            first = path.split("/")[-2].replace("_", " ") + " · " + first
        yield record(
            f"Godot 4.x · {first}",
            f"https://docs.godotengine.org/zh-cn/4.x/{path}.html",
            body,
            "Godot 简体中文文档",
            "CC-BY-3.0",
        )


def pinned_text(archive: Path, filename: str) -> str:
    """Read one pinned UTF-8 member as data. Never import upstream code."""
    with tarfile.open(archive, "r:gz") as tar:
        for member in tar:
            if member.name.partition("/")[2] != filename:
                continue
            if member.isfile() and 0 < member.size <= 2_000_000:
                stream = tar.extractfile(member)
                if stream is not None:
                    return stream.read().decode("utf-8")
            break
    raise ValueError(f"No safe member {filename} in {archive.name}")


def movements(archive: Path):
    path = "data/moves.json"
    text = pinned_text(archive, path)
    offsets = [m.start() for m in re.finditer(r'^  "id":', text, re.M)]
    moves = json.loads(text)
    if len(offsets) != 32 or len(moves) != len(offsets):
        raise ValueError("unexpected move file layout")
    for move, start in zip(moves, offsets, strict=True):
        line = text.count("\n", 0, start) + 1
        yield record(
            "羽毛球 · " + move["category"] + " · " + move["name_zh"],
            f"https://github.com/{MOVES}/blob/{MOVES_REV}/{path}#L{line}",
            [
                move["summary"],
                *move["key_points"],
                *["练习：" + item for item in move["drills"]],
                *["常见错误：" + item for item in move["common_mistakes"]],
            ],
            "Crazycreate · 羽毛球动作库",
            "MIT",
        )


def coffee(archive: Path):
    # These two reviewed files contain bilingual calls with a Chinese string
    # first. A format or field change must fail the build, never execute JS.
    for name, expected in (("methods", 10), ("knowledge", 30)):
        path = f"src/data/{name}.ts"
        text = pinned_text(archive, path).split("\n];", 1)[0]
        entries = list(re.finditer(r"^    id: '[\w-]+',", text, re.M))
        if len(entries) != expected:
            raise ValueError(f"unexpected format in {path}")
        for i, entry in enumerate(entries):
            end = entries[i + 1].start() if i + 1 < expected else len(text)
            block = text[entry.start() : end]
            fields = re.findall(r"\bb\(\s*'([^'\\]+)'\s*,", block)
            line = text.count("\n", 0, entry.start()) + 1
            if name == "knowledge":
                title, summary, body, practice = fields
                paragraphs = [summary, body, "练习：" + practice]
            else:
                title, description, grind, *steps, tip, caution = fields
                if len(steps) != 4:
                    raise ValueError(f"missing {title} instructions")
                param = dict(re.findall(r"^    (\w+): (.+?),$", block, re.M))
                low, high = json.loads(param["temperature"])
                basis = "粉液比" if param["ratioBasis"] == "'yield'" else "粉水比"
                recipe = (
                    f"参考用量：粉 {param['dose']} 克，{basis} 1:{param['ratio']}，"
                    f"{low}–{high} ℃。研磨：{grind}。"
                )
                paragraphs = [description, recipe, *steps, "建议：" + tip, "注意：" + caution]
            yield record(
                "咖啡 · " + title,
                f"https://github.com/{COFFEE}/blob/{COFFEE_REV}/{path}#L{line}",
                paragraphs,
                "Zheng Li · Coffee",
                "MIT",
            )


def winter_equipment(archive: Path):
    """Import equipment FAQs only. No coaching prompts, jumps or safety guidance."""
    seen = set()
    for name, chapters in (
        ("gear", {"一", "二", "三", "四", "七", "九"}),
        ("snowboard", {"九"}),
        ("alpine", {"八"}),
    ):
        path = f"references/faq-{name}.md"
        included = False
        for line, value in enumerate(pinned_text(archive, path).splitlines(), 1):
            if value.startswith("## "):
                included = value[3:4] in chapters
            if not included or not re.match(r"^\| \d+ \|", value):
                continue
            _, _, question, answer, _ = (t.strip() for t in value.split("|"))
            question = question.rstrip("?？")
            if (
                question in seen
                or len(answer) <= 20
                or re.search(
                    r"DIN|脱落|释放|脱扣|救援|急救|重伤|骨折|摔伤|护具|高反|雪崩|野雪|儿童|禁止|`|\[S\d|认证|\bhttps?",
                    question + answer,
                    re.I,
                )
            ):
                continue
            seen.add(question)
            yield record(
                "滑雪装备 · " + question,
                f"https://github.com/{SKI}/blob/{SKI_REV}/{path}#L{line}",
                [answer],
                "aisuanle · 私人滑雪教练",
                "MIT",
            )


def shared_reading(archive: Path):
    """Use only the non-clinical book-selection and shared reading table."""
    path = "topics/早教与学习发展.md"
    text = pinned_text(archive, path).splitlines()
    start = text.index("## 四、阅读进阶路径")
    end = text.index("## 五、屏幕时间规范表")
    url = f"https://github.com/{READING}/blob/{READING_REV}/{quote(path)}"
    for i in range(start, end):
        line = text[i]
        if not re.match(r"\| \d+～\d+ 岁 \|", line):
            continue
        age, materials, method = [cell.strip() for cell in line.strip("|").split("|")]
        yield record(
            f"亲子共读 · {age} · {materials}",
            f"{url}#L{i + 1}",
            [f"{age}｜材料：{materials}｜共读方式：{method.replace('**', '')}"],
            READING,
            "MIT",
        )


def guitar_terms(archive: Path):
    """Use static Chinese action descriptions only. Never execute downloaded JS."""
    path = "src/music/glossary.ts"
    text = pinned_text(archive, path)
    terms = list(
        re.finditer(
            r"^  \{ id: '[^']+', category: '[^']+', name: \['([^']+)', '([^']+)'\],.*\n"
            r"    aliases: \[(.*)\],\n    action: \[.*?, '([^']+)'\],",
            text,
            re.M,
        )
    )
    if len(terms) != 19:
        raise ValueError("Unexpected Guitar Assistant glossary")
    rows = []
    for item in terms:
        english, name, keywords, action = item.groups()
        tags = re.findall(r"'([一-鿿]{2,})'", keywords)
        related = " 相关检索词：" + "、".join(tags) + "。" if tags else ""
        rows.append(f"{name}（{english}）：{action}{related}")
    line = text.count("\n", 0, terms[0].start()) + 1
    last = text.count("\n", 0, terms[-1].end()) + 1
    yield record(
        "吉他 · 演奏技巧与乐理术语",
        f"https://github.com/{GUITAR}/blob/{GUITAR_REV}/{path}#L{line}-L{last}",
        rows,
        "Guitar Assistant",
        "MIT",
    )


def barista(archive: Path):
    """Keep each symptom and its alternatives together, with an exact source link."""
    path = "data/flavor_diagnosis.json"
    raw = pinned_text(archive, path)
    for key, item in json.loads(raw).items():
        symptoms = "、".join(s for s in item["symptoms"] if re.search("[一-鿿]", s))
        first = item["beginner"]["zh"].replace(";", "，")
        more = item["advanced"]["zh"].replace(";", "，").replace("/", "、")
        more = re.sub(r"(?<=\d)C\b", "℃", more)
        # The data covers both espresso and filter brewing.
        line = 1 + raw.count("\n", 0, raw.index(f'"{key}":'))
        yield record(
            f"咖啡冲煮 · {symptoms}的参数调整",
            f"https://github.com/{BARISTA}/blob/{BARISTA_REV}/{path}#L{line}",
            [f"{symptoms}，入门建议：{first}。可选调整与排查方向：{more}。"],
            "Barista Coffee Coach",
            "MIT",
        )


def leafmate(archive: Path):
    """Public growing guides only. No templates, personal records or chemical treatments."""
    for path, md in markdown_files(archive, ("我的花园/",)):
        profile = "/示例-" in path
        name = Path(path).stem.removeprefix("示例-")
        if not profile and name not in {
            "浇水基本原则",
            "季节管理",
            "配土大全",
            "常见室内花卉推荐",
            "湿度与补水指南",
        }:
            continue
        group = ""
        line = 1
        paragraphs: list[str] = []
        for i, text in enumerate(md.splitlines(), 1):
            if text.startswith("## "):
                group = re.sub(r"^[^一-鿿]+", "", text)
                if not group or re.search("关联|相关|症状|问题|缺素|施肥|注意事项|环境画像", group):
                    group = ""
                    continue
                if not paragraphs:
                    line = i
            if (
                not group
                or "[[" in text
                or re.search(
                    r"\]\(|https?://|药剂|杀虫|杀菌|农药|喷药|硫酸亚铁|多菌灵|百菌清|代森锰锌|螨|杀灭",
                    text,
                )
            ):
                continue
            clean = re.sub(r"[#*>`\U00010000-\U0010ffff\u2300-\u2bff\ufe0f]", "", text).strip(
                " \t-|"
            )
            if not re.search("[一-鿿]", clean) or re.search("^[: -]+[|]", clean):
                continue
            if "|" in clean:
                cells = [x.strip() for x in clean.split("|")]
                if cells[1:] == ["原则", "代表植物"] or cells[0] in {
                    "项目",
                    "时间",
                    "品种",
                    "季节",
                    "植物",
                    "要素",
                    "阶段",
                }:
                    continue
                clean = cells[0] + "：" + "，".join(cells[1:])
            paragraphs.append(clean)
        if len("".join(paragraphs)) >= 60:
            yield record(
                f"植物养护 · {name}" + ("（示例档案）" if profile else ""),
                f"https://github.com/{LEAF}/blob/{LEAF_REV}/{quote(path)}#L{line}",
                paragraphs,
                "Leafmate",
                "MIT",
            )


def community():
    snapshot = Path(__file__).parent / "data" / "stack-zh.jsonl"
    raw = snapshot.read_bytes()
    if (
        hashlib.sha256(raw).hexdigest()
        != "6cd93082672458627ee3ad5d10ca131197e022e23a4625b3406adc03f7397ba7"
    ):
        raise ValueError("Community translation snapshot changed")
    for line in raw.splitlines():
        yield json.loads(line)


def blender():
    snapshot = Path(__file__).parent / "data" / "blender-4.5-zh.jsonl.gz"
    raw = gzip.decompress(snapshot.read_bytes())
    if (
        hashlib.sha256(raw).hexdigest()
        != "cd487e0d77619ccca2b56c547461ffddb459d4050143965e59e0b558300d4f6d"
    ):
        raise ValueError("Blender Manual snapshot changed")
    for line in raw.splitlines():
        yield json.loads(line)


def kdenlive():
    snapshot = Path(__file__).parent / "data" / "kdenlive-zh.jsonl.gz"
    raw = gzip.decompress(snapshot.read_bytes())
    if (
        hashlib.sha256(raw).hexdigest()
        != "9647ba8f19741825bb672ab8bd3d67823785d2d09b2d5951415068e2c2110db6"
    ):
        raise ValueError("Kdenlive Manual snapshot changed")
    for line in raw.splitlines():
        yield json.loads(line)


def reading():
    raw = (Path(__file__).parent / "data" / "reading-guides.jsonl").read_bytes()
    if (
        hashlib.sha256(raw).hexdigest()
        != "ae8c632ea58b0eebf0323083c775ad142939231dcb0d1e5bca672bc1c353a9aa"
    ):
        raise ValueError("Reading guides changed")
    for line in raw.splitlines():
        yield json.loads(line)


def guitar_guides():
    raw = (Path(__file__).parent / "data" / "guitar-guides.jsonl").read_bytes()
    if (
        hashlib.sha256(raw).hexdigest()
        != "0756ec8d38bb73b5db030f6881788089c3658ba4045fa1cdfae5e11d2884eee7"
    ):
        raise ValueError("Attributed guitar excerpts changed")
    for line in raw.splitlines():
        yield json.loads(line)


def practical_notes():
    """Pin the reviewed text together with its source, licence and precise locator."""
    raw = (Path(__file__).parent / "data" / "practical-notes.jsonl").read_bytes()
    if (
        hashlib.sha256(raw).hexdigest()
        != "55c2156f018ac3e2c2fdad626afe9d2fdfdae779d5a8c8687339f6f08304259e"
    ):
        raise ValueError("Practical notes changed")
    for line in raw.splitlines():
        yield json.loads(line)


def lessons():
    raw = (Path(__file__).parent / "data" / "practical-lessons.jsonl").read_bytes()
    if (
        hashlib.sha256(raw).hexdigest()
        != "ff5ca68600bf8c8e9db0f8e5a0fb2e08f680829301e1cbf0e3743c88d082301c"
    ):
        raise ValueError("Practical lessons changed")
    for line in raw.splitlines():
        yield json.loads(line)


def products():
    snapshot = Path(__file__).parent / "data" / "product-guides.jsonl"
    raw = snapshot.read_bytes()
    if (
        hashlib.sha256(raw).hexdigest()
        != "99fb8713e9fa7e46061fb2216516798f232f37fd14b11632438edd7def9bdeba"
    ):
        raise ValueError("Consumer guides changed")
    for line in raw.splitlines():
        yield json.loads(line)


def care():
    snapshot = Path(__file__).parent / "data" / "care-zh.jsonl.gz"
    raw = gzip.decompress(snapshot.read_bytes())
    if (
        hashlib.sha256(raw).hexdigest()
        != "797a6afa07df9a39f1ce299345af603867b56508ff493e1d157fae04a0fb6d09"
    ):
        raise ValueError("Plant care snapshot changed")
    for line in raw.splitlines():
        yield json.loads(line)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", required=True, type=Path, help="Directory for pinned inputs")
    parser.add_argument("--download", action="store_true", help="Fetch missing inputs with curl")
    parser.add_argument("--output", required=True, type=Path, help="New UTF-8 JSONL file")
    args = parser.parse_args()
    verify_inputs(args.cache, args.download)
    docs = [
        *leafmate(args.cache / "leafmate.tar.gz"),
        *guitar_terms(args.cache / "guitarassistant.tar.gz"),
        *barista(args.cache / "barista.tar.gz"),
        *community(),
        *blender(),
        *kdenlive(),
        *care(),
        *products(),
        *lessons(),
        *practical_notes(),
        *guitar_guides(),
        *reading(),
        *shared_reading(args.cache / "reading.tar.gz"),
        *winter_equipment(args.cache / "ski.tar.gz"),
        *movements(args.cache / "badminton-moves.tar.gz"),
        *coffee(args.cache / "coffee.tar.gz"),
        *recipes(args.cache / "HowToCook.tar.gz"),
        *cheatsheets(args.cache / "tldr.tar.gz"),
        *tutorials(args.cache / "zh_CN.po"),
    ]
    if len({d["url"] for d in docs}) != len(docs):
        raise ValueError("Duplicate manual URL")
    with args.output.open("x", encoding="utf-8", newline="\n") as out:
        for item in sorted(docs, key=lambda d: d["url"]):
            out.write(json.dumps(item, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(len(docs), dict(Counter(item["source"] for item in docs)))


if __name__ == "__main__":
    main()
