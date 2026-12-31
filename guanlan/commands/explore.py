"""CLI for public research tools. Filesystem output is intentionally CLI-only."""

from __future__ import annotations

import base64
import json
import sys
from pathlib import Path

from guanlan.explore.service import DESCRIPTIONS, execute, schema


def register(sub) -> None:
    for name, description in DESCRIPTIONS.items():
        aliases = {"images": ["image"], "literature": ["papers"]}.get(name, [])
        parser = sub.add_parser(name, aliases=aliases, help=description)
        parser.set_defaults(explore_name=name)
        spec = schema(name)
        for key, prop in spec["properties"].items():
            if key in spec["required"]:
                parser.add_argument(key, type=int if prop["type"] == "integer" else str)
            elif key == "query":
                parser.add_argument("query", nargs="?")
            elif key == "target":
                parser.add_argument(
                    "--url", "--target", dest="target", help="Web URL or snapshot ref_id"
                )
            elif key == "full_text":
                parser.add_argument("--full-text", help=prop["description"])
            elif key == "source":
                parser.add_argument("--source", choices=prop["enum"])
            else:
                parser.add_argument(
                    "--" + key.replace("_", "-"),
                    type=int,
                    help=f"Minimum {prop['minimum']}"
                    + (f", maximum {prop['maximum']}" if "maximum" in prop else ""),
                )
        if name == "screenshot":
            parser.add_argument(
                "-o", "--output", help="Create a PNG file without overwriting an existing file"
            )
        parser.add_argument("--json", action="store_true", help="Print structured JSON")


def run(args) -> None:
    name = args.explore_name
    params = {
        key: getattr(args, key)
        for key in schema(name)["properties"]
        if getattr(args, key) is not None
    }
    try:
        result = execute(name, params)
        if name == "screenshot":
            path = Path(args.output or f"{result['ref_id']}-p{result['page']}.png").expanduser()
            image = base64.b64decode(result.pop("png_base64"))
            with path.open("xb") as output:
                output.write(image)
            result["output"] = str(path.absolute())
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        elif name == "screenshot":
            print(result["output"])
        elif "results" in result:
            for i, row in enumerate(result["results"], 1):
                print(f"{i}. {row['title']}\n   {row['url']}")
                for key in ("doi", "pdf_url", "source_url", "author", "license"):
                    if row.get(key):
                        print(f"   {key}  {row[key]}")
                if info := row.get("full_text"):
                    if "match_count" in info:
                        print(f"   {info['ref_id']}  全文命中 {info['match_count']} 处")
                        for hit in info["matches"]:
                            print(f"   p{hit['page']} L{hit['lineno']}  {hit['text']}")
                    else:
                        print(f"   全文未核对  {info['status']}")
            if not result["results"]:
                print("未找到匹配结果。可用 --json 查看来源状态。")
        else:
            print(
                f"{result['title']}  {result['url']}\n{result['ref_id']}  {result['line_count']} 行"
            )
            if result.get("page_count"):
                print(f"{result['page_count']} 页")
            if result["quality"].get("weak"):
                print("正文过短、受限或无文本层，请核对原文。")
            if "match_count" in result:
                print(f"共 {result['match_count']} 处匹配")
            for item in result.get("lines", result.get("matches", [])):
                prefix = f"p{item['page']} " if item.get("page") else ""
                print(f"{prefix}L{item['lineno']}  {item['text']}")
            for link in result.get("links", []):
                print(f"[{link['id']}] {link['text']}  {link['url']}")
    except Exception as exc:
        if args.json:
            print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        else:
            print(f"观澜 {name} 失败，{exc}", file=sys.stderr)
        raise SystemExit(1) from exc
