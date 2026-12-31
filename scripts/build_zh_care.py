"""Extract attributed care sections from a local archive of CC BY 4.0 field guides.

Run offline. The input manifest contains one canonical publication URL per line.
Keep the original URLs and hashes for an audit, not images, comments or HTML.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
from pathlib import Path

from bs4 import BeautifulSoup
from opencc import OpenCC

SITE = "kmweb.moa.gov.tw"
SOURCE = "农业部农业知识入口网"
URL = re.compile(
    r"https://kmweb\.moa\.gov\.tw/theme_data\.php\?"
    r"(?:theme=plant_illustration&id=[1-9]\d{0,5}|id=[1-9]\d{0,5}&theme=plant_illustration)"
)
_EXCLUDED = re.compile(
    r"版權|著作權|經.{0,10}同意|保留.{0,4}權利|不得轉載|禁止轉載|撰文|作者[：:]|"
    r"資料來源[：:]|引用自|農藥|殺蟲劑|殺菌劑|除草劑|藥劑|藥用"
)
_SECTIONS = ("栽培方式", "繁殖方式")
_CONVERT = OpenCC("t2s")


def extract(url: str, raw: bytes) -> dict[str, str] | None:
    if not URL.fullmatch(url):
        raise ValueError("Unsupported article URL")
    soup = BeautifulSoup(raw.decode("utf-8"), "html.parser")
    article = soup.select_one("article.sitearticle")
    if not article or not soup.title or _EXCLUDED.search(article.get_text(strip=True)):
        return None
    title = soup.title.get_text(strip=True)
    name, _, site = title.partition(" - ")
    if site != "農業知識入口網" or not re.fullmatch("[一-鿿]{2,14}", name):
        return None
    alias = article.select_one('td[title="別名"]')
    names = [name]
    if alias:
        names += [
            s.strip()
            for s in re.split("[、，,；;]", alias.get_text(strip=True))
            if re.fullmatch("[一-鿿]{2,12}", s.strip()) and s.strip() not in {"其他", "不詳"}
        ][:5]
    sections = {}
    for item in article.select(".articlepara dt"):
        label = item.get_text(strip=True)
        if label not in _SECTIONS:
            continue
        desc = item.find_next_sibling()
        if desc and desc.name == "dd" and not desc.select_one("script,iframe,object,style"):
            value = re.sub(r"\s+", "", desc.get_text(strip=True))
            if 7 <= len(value) <= 5000:
                sections[label] = value
    if len(sections.get("栽培方式", "")) < 42:
        return None
    labels = "、".join(dict.fromkeys(_CONVERT.convert(s) for s in names))
    body = "\n".join(k + "：" + sections[k] for k in _SECTIONS if k in sections)
    return {
        "title": labels
        + " · "
        + "与".join(k.removesuffix("方式") for k in _SECTIONS if k in sections),
        "url": url,
        "source": SOURCE,
        "license": "CC BY 4.0",
        "text": _CONVERT.convert(body),
        "original_html_sha256": hashlib.sha256(raw).hexdigest(),
    }


def build(cache: Path, manifest: Path, output: Path) -> int:
    rows = []
    seen = set()
    for url in manifest.read_text("utf-8").splitlines():
        if not URL.fullmatch(url):
            raise ValueError("Invalid archive member")
        digest = hashlib.sha256(url.encode()).hexdigest()[:16]
        path = cache / f"{SITE}-{digest}.txt"
        if not path.is_file():
            raise FileNotFoundError(path)
        key = re.search(r"[?&]id=(\d+)", url)
        if not key or key[1] in seen:
            raise ValueError("Missing or duplicated id")
        seen.add(key[1])
        row = extract(url, path.read_bytes())
        if row:
            rows.append(json.dumps(row, ensure_ascii=False, separators=(",", ":")))
    if not rows:
        raise ValueError("No eligible documents")
    with output.open("xb") as f:
        f.write(gzip.compress(("\n".join(rows) + "\n").encode(), mtime=0))
    return len(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(build(args.cache, args.manifest, args.output), "care guides")
