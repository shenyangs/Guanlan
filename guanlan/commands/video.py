"""CLI for public video text and discovery."""

import json
import sys


def add_video_parser(sub):
    parser = sub.add_parser("video", help="B 站公开搜索与元数据，YouTube 公开字幕")
    children = parser.add_subparsers(dest="video_command", required=True)
    for name, help_text in (
        ("search", "B 站搜索词"),
        ("info", "B 站 BV 号"),
        ("subtitles", "YouTube 视频 ID"),
    ):
        child = children.add_parser(name, help=help_text)
        child.add_argument("target", help=help_text)
        child.add_argument("--json", action="store_true")
        if name == "subtitles":
            child.add_argument("--language", default="en")


def run_video(args):
    from guanlan.public_video import VideoError, bilibili_info, search_bilibili, youtube_subtitles

    try:
        if args.video_command == "search":
            data = {"items": search_bilibili(args.target)}
            if not data["items"]:
                raise VideoError("no_video_results")
        elif args.video_command == "info":
            data = bilibili_info(args.target)
        else:
            data = youtube_subtitles(args.target, args.language)
    except VideoError as exc:
        if args.json:
            print(json.dumps({"status": "unavailable", "reason": str(exc)}, ensure_ascii=False))
        else:
            print(str(exc), file=sys.stderr)
        raise SystemExit(1) from None
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    elif "lines" in data:
        print(data["url"], data["source"], data["language"])
        for line in data["lines"]:
            print(f"[{line['start_ms']} ms] {line['text']}")
    else:
        for row in data.get("items", [data]):
            print(f"- {row['title']} · {row['url']}")
        if "listed_languages" in data:
            print("仅元数据，公开列出的字幕语言", ", ".join(data["listed_languages"]) or "无")
