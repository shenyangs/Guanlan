"""Build the packaged, contentless FTS5 postings plus compressed original manuals.

Run with PYTHONPATH=. after scripts/build_zh_manuals.py. Inputs and licences are
described in docs/MANUALS_ATTRIBUTION.md. No search history or test data is used.
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import zlib
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit

from guanlan.web.zh_handbooks import tokens
from scripts.build_zh_manuals import practical_notes, products
from scripts.build_zh_questions import build as build_questions


def _community(url: str, data: dict) -> bool:
    match = re.fullmatch(
        r"https://((?:pets|music|coffee|sports|boardgames|outdoors|parenting|crafts|gardening)\.stackexchange\.com)/a/[1-9]\d*",
        url,
    )
    return bool(
        match
        and data["source"].startswith("Stack Exchange · ")
        and data.get("author_url", "").startswith(f"https://{match[1]}/users/")
        and data["license"] in {"CC BY-SA 3.0", "CC BY-SA 4.0"}
        and re.fullmatch(r"[a-f0-9]{64}", data.get("original_html_sha256", ""))
    )


def _care(url: str, data: dict) -> bool:
    return bool(
        data["source"] == "农业部农业知识入口网"
        and data["license"] == "CC BY 4.0"
        and re.fullmatch(r"[a-f0-9]{64}", data.get("original_html_sha256", ""))
        and re.fullmatch(
            r"https://kmweb\.moa\.gov\.tw/theme_data\.php\?"
            r"(?:theme=plant_illustration&id=[1-9]\d{0,5}|id=[1-9]\d{0,5}&theme=plant_illustration)",
            url,
        )
    )


def _reading(url: str, data: dict) -> bool:
    return bool(
        data["license"] == "政府网站资料开放宣告"
        and re.fullmatch(
            r"国民健康署孕产(?:儿(?:关怀(?:网站|中心)|网站)|妇关怀中心)（20[0-9]{2}）",
            data["source"],
        )
        and re.fullmatch(r"[a-f0-9]{64}", data.get("original_sha256", ""))
        and re.fullmatch(
            r"https://mammy\.hpa\.gov\.tw/Articles/(?:25|1019|1041)/[0-9]{4}#:~:text=(?:%[0-9A-F]{2}|[0-9]){3,150}",
            url,
        )
    )


_LESSON_VERSIONS = {
    "Adventist_Youth_Honors_Answer_Book/Recreation/Backpacking": 4531690,
    "Animal_Care/Cockatoo": 3251834,
    "Animal_Care/Turtle": 3381494,
    "Badminton/Deceptions": 1713943,
    "Badminton/Footwork": 4234511,
    "Badminton/Strokes": 3202548,
    "Guitar/Adjusting_the_Guitar": 3794034,
    "Guitar/Buying_an_Amplifier": 3497590,
    "Guitar/Cables": 3568447,
    "Guitar/Guitar_Accessories": 4531566,
    "Guitar/Tone_and_Volume": 3306567,
    "Badminton/Equipment": 3312629,
    "Badminton/Strategy": 4344722,
    "Guitar/Bending_and_Vibrato": 3306520,
    "Guitar/Effects_Pedals": 4531572,
    "Guitar/Tremolo_Picking": 3306566,
}


def _lesson(url: str, data: dict) -> bool:
    u = urlsplit(url)
    version = _LESSON_VERSIONS.get(u.path.removeprefix("/wiki/"))
    return bool(
        version
        and data.get("revision_id") == version
        and u.netloc == "en.wikibooks.org"
        and u.path.startswith("/wiki/")
        and not u.query
        and (
            re.fullmatch(r"[A-Za-z_/-]{2,60}", u.fragment)
            or (not u.fragment and version in {4234511, 1713943, 3202548, 3251834})
            or (version == 4531690 and u.fragment == "6._Know_how_to_pack_a_backpack_properly.")
        )
        and data["source"] == "Wikibooks 贡献者"
        and data["license"] == "CC BY-SA 4.0"
        and re.fullmatch(r"[a-f0-9]{64}", data.get("original_html_sha256", ""))
    )


def _guitar(url: str, data: dict) -> bool:
    return bool(
        data["source"] == "盧家宏《吉他之鑰》"
        and data["license"] == "署名附链接转载"
        and re.fullmatch(
            r"https://www\.guitarlu\.net/lesson-(?:newbie|electric|repair)-[0-9]{2}-[a-z0-9-]+\.html#(?:faq|s[0-9])",
            url,
        )
        and re.fullmatch(r"[0-9a-f]{64}", data.get("original_html_sha256", ""))
        and 28 <= len(data["text"]) <= 150
    )


def build(corpus: Path, output: Path) -> int:
    if output.exists():
        raise FileExistsError(output)
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute(
            "CREATE TABLE manuals(title TEXT,url TEXT UNIQUE,source TEXT,license TEXT,body BLOB)"
        )
        db.execute("CREATE VIRTUAL TABLE passages USING fts5(title, body, content='')")
        reviewed = {note['url']: note for note in (*practical_notes(), *products())}
        rows = 0
        for line in corpus.read_text("utf-8").splitlines():
            data = json.loads(line)
            title, url, source, body = (data[k] for k in ("title", "url", "source", "text"))
            u = urlsplit(url)
            note = (
                url in reviewed
                or u.hostname in {"www.bsmi.gov.tw", "www.fda.gov.tw"}
                or "reference_sha256" in data
                or data["license"] in {"原撰事实摘要", "署名开放资料"}
            )
            if note and reviewed.get(url) != data:
                raise ValueError(f"unreviewed practical note at row {rows + 1}")
            if (
                u.scheme != "https"
                or (
                    not note
                    and not _reading(url, data)
                    and not _lesson(url, data)
                    and not _guitar(url, data)
                    and not _care(url, data)
                    and (
                        u.query
                        or (
                            u.netloc
                            not in {
                                "github.com",
                                "docs.godotengine.org",
                                "docs.blender.org",
                                "docs.kdenlive.org",
                            }
                            and not _community(url, data)
                        )
                    )
                )
                or not 0 < len(body.encode()) <= 200000
                or not title
                or not source
                or not tokens(body)
            ):
                raise ValueError(f"invalid public manual at row {rows + 1}")
            rows += 1
            db.execute(
                "INSERT INTO manuals VALUES (?,?,?,?,?)",
                (title, url, source, data["license"], zlib.compress(body.encode(), 9)),
            )
            db.execute(
                "INSERT INTO passages(rowid,title,body) VALUES(?,?,?)",
                (rows, " ".join(tokens(title)), " ".join(tokens(body))),
            )
        if not rows:
            raise ValueError("empty corpus")
        db.execute("INSERT INTO passages(passages) VALUES('optimize')")
        db.execute("INSERT INTO passages(passages) VALUES('integrity-check')")
        build_questions(db)
        db.commit()
        db.execute("VACUUM INTO ?", (str(output),))
        return rows


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("corpus", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    print(build(args.corpus, args.output), "indexed manuals")
