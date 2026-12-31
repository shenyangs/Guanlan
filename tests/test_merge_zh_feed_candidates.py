import socket

import pytest

from scripts.merge_zh_feed_candidates import merge

_BLOG = """## 博客列表
| RSS feed | Introduction | Address | tags |
| --- | --- | --- | --- |
| [Feed](https://News.demo.cn/feed/) | 示例 | https://news.demo.cn/ | 生活; 读书; 读书 |
### 疑似失效
| [Feed](https://old.demo.cn/feed) | 旧站 | https://old.demo.cn/ | 技术 |
"""
_TOP = """## 中文区优质RSS源
| 名称 | 源 | 查看 |
| --- | --- | --- |
| 日志 | [feed](https://news.demo.cn/feed) | [查看](https://other.demo.cn/rss) |
## 播客优质RSS源
| 播客 | [链接](https://audio.demo.cn/feed) | 查看 |
"""


def test_merge_only_active_sections_and_preserve_sources(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args: pytest.fail("unexpected DNS"))
    result = merge(_BLOG, _TOP)
    assert result["status"] == "unverified"
    assert result["summary"]["duplicates"] == 1
    assert result["candidates"] == [
        {
            "domain": "news.demo.cn",
            "url": "https://news.demo.cn/feed/",
            "names": ["日志", "示例"],
            "tags": ["生活", "读书"],
            "sources": ["chinese-independent-blogs", "top-rss-list"],
        }
    ]


@pytest.mark.parametrize(
    "url",
    [
        "http://demo.cn/feed",
        "file:///rss.xml",
        "https://user:dummy@demo.cn/feed",
        "https://demo.cn/feed?utm_source=other",
        "https://demo.cn/?feed=rss2&token=dummy",
        "https://demo.cn/feed#token",
        "https://demo.cn:444/feed",
        "https://demo.cn/%2e/feed",
        "https://127.0.0.1/feed",
        "https://[::1]/feed",
        "https://news.local/feed",
        "https://localhost/feed",
        "https://news.internal/rss",
        "https://a.toutiao.com/feed",
        "https://m.bilibili.cn/feed",
        "https://b23.tv/rss",
        "https://demo.cn/bilibili/rss",
        "https://feeds.feedburner.com/rss",
        "https://rsshub.app/feed",
        "https://plink.anyfeeder.com/rss",
        "https://demo.cn/redirect/feed",
        "https://demo.cn/sitemap.xml",
        "https://demo.cn/podcast/rss",
    ],
)
def test_filter_and_never_log_rejected_links(url):
    report = merge(_BLOG, _TOP.replace("https://news.demo.cn/feed", url))
    assert report["summary"]["catalogues"]["top-rss-list"]["accepted_rows"] == 0
    assert "dummy" not in str(report)


def test_mismatch_failed_and_podcast_rows_are_skipped():
    blogs = _BLOG.replace("https://news.demo.cn/", "https://else.demo.cn/")
    top = _TOP.replace("日志", "已失效")
    assert not merge(blogs, top)["candidates"]
    assert not merge(blogs, _TOP.replace("日志", "广播电台播客"))["candidates"]
    top = _TOP.replace("/feed)", "/?feed=rss2)")
    assert merge(blogs, top)["candidates"][0]["url"] == "https://news.demo.cn/?feed=rss2"


def test_fail_closed_on_wrong_table():
    with pytest.raises(ValueError):
        merge(_BLOG, _TOP.replace("中文区优质RSS源", "其他"))
    with pytest.raises(ValueError):
        merge(_BLOG.replace("Address", "Details"), _TOP)
