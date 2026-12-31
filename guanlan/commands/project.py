"""Public GitHub project CLI."""

import json
import sys


def add_project_parser(sub):
    parser = sub.add_parser("project", help="查询 GitHub 公开仓库和对比发布说明")
    commands = parser.add_subparsers(dest="project_command", required=True)
    for command, help_text in (
        ("search", "搜索公开仓库"),
        ("info", "读取仓库元数据"),
        ("diff", "对比两份原始发布说明"),
    ):
        child = commands.add_parser(command, help=help_text)
        child.add_argument("query" if command == "search" else "url")
        child.add_argument("--json", action="store_true")
        child.add_argument("--format", choices=["json", "markdown"], default="markdown")
        if command == "diff":
            child.add_argument("--from-tag", default="")
            child.add_argument("--to-tag", default="")
            child.add_argument("--include-prereleases", action="store_true")


def run_project(args):
    from guanlan.project_releases import format_diff, project_diff, project_info, search_projects

    try:
        if args.project_command == "diff":
            data = project_diff(
                args.url,
                from_tag=args.from_tag,
                to_tag=args.to_tag,
                include_prereleases=args.include_prereleases,
            )
        elif args.project_command == "info":
            data = project_info(args.url)
        else:
            data = search_projects(args.query)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1) from None
    if args.json or args.format == "json":
        print(json.dumps(data, indent=2, ensure_ascii=False))
    elif args.project_command == "diff":
        print(format_diff(data))
    else:
        rows = data.get("items", [data])
        print(f"公开仓库 {len(rows)} 个" + ("（结果不完整）" if data.get("incomplete") else ""))
        for row in rows:
            print(f"- [{row['full_name']}]({row['url']}) · {row['description'] or ''}")
            print(
                f"  默认分支 {row['default_branch']} · 最后推送 {row['pushed_at']} · 归档 {row['archived']}"
            )
