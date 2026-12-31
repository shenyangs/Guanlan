from guanlan.web import china, zh_handbooks
from guanlan.web.search_types import SearchResult


def _manual(title, body):
    return SearchResult(
        title,
        "https://example.org/manual",
        body,
        source="zh_handbooks",
        trace={"snippet_origin": "local_fulltext"},
    )


def test_visible_steps_can_replace_a_teaser_across_origins():
    hits = [
        SearchResult("分层合成", "https://example.org/" + str(i), "", source=source)
        for i, source in enumerate(("bing", "netease_web", "cctv_web"))
    ]
    manual = _manual("合成手册", "分层合成是将多个独立图层组合成单幅画面的方法。")
    query = "什么是分层合成"
    results = china.diversify_previews(query, hits + [manual])
    assert results == hits[:2] + [manual, hits[2]]
    assert manual.trace["preview_diversity"]["prior_rank"] == 4
    assert china.diversify_previews("site:example.org " + query, hits + [manual]) == hits + [manual]


def test_disallow_partial_word_and_definition_of_other_subject():
    other = _manual("压缩格式", "压缩文件可以使用如下命令进行解压：gzip -d file.gz")
    assert not zh_handbooks.actionable("zip 用法", other)
    other = _manual("分层合成", "引擎是进行图像处理的重要基础，下文将介绍图层的使用。")
    assert not zh_handbooks.actionable("什么是分层合成", other)
    assert not zh_handbooks.actionable(
        "果酱的用量", _manual("果酱", "将水果洗干净，放入处理机进行搅拌，然后即可装瓶。")
    )
