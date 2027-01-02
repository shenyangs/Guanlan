# 公开音视频与播客

```bash
guanlan search "访谈 嘉宾 主题" --scope podcast --limit 80 --trace --json
guanlan feeds curated --type podcast --limit 80 --json
guanlan search "公开演讲" --site bilibili.com --limit 80 --trace --json
guanlan video search "公开演讲"
guanlan video info BV_ID
guanlan video subtitles VIDEO_ID
```

后面三条按可用渠道选用。前两条视频命令针对 B 站，字幕命令传 YouTube 视频 ID。核对标题、上传者、原始发布页、时间与节目期数。区分节目简介、人工字幕、自动转写和原音。引用时给时间点，姓名、数字和否定词回听确认。只见到标题或摘要就注明未核实音视频内容。不自动下载媒体或安装额外工具，不绕过字幕和访问限制。
