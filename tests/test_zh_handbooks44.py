"""Offline integration checks for the practical index and independent article targets."""

import io
import json
import sqlite3
import time
import zlib
from contextlib import closing

import pytest

from guanlan.web import china, zh_handbooks
from scripts.build_zh_handbook_index import build


def test_all_packaged_manuals_have_licences_and_real_bodies():
    uri = zh_handbooks._DATA.as_uri() + "?mode=ro&immutable=1"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        assert db.execute("PRAGMA quick_check").fetchone()[0] == "ok"
        docs = db.execute("SELECT title,url,source,license,body FROM manuals").fetchall()
        assert len(docs) == db.execute("SELECT count(*) FROM passages").fetchone()[0] == 3099
        assert len({url for _, url, *_ in docs}) == len(docs)
        for title, url, source, license_id, body in docs:
            assert title and source and license_id and url.startswith("https://")
            assert len(zlib.decompress(body).decode("utf-8").strip()) > 20


def test_title_not_required_for_a_full_text_match(monkeypatch, tmp_path):
    corpus, path = tmp_path / "fixture.jsonl", tmp_path / "index.sqlite3"
    record = {
        "title": "传统工艺",
        "source": "test",
        "license": "fixture",
        "url": "https://github.com/example/manual",
        "text": ("本段介绍传统手工艺中的工具和原料。\n" * 10)
        + "木工榫卯打磨时，先把砂纸包在平整的小木块上，再顺着纹理轻推。",
    }
    corpus.write_text(json.dumps(record), encoding="utf-8")
    assert build(corpus, path) == 1
    monkeypatch.setattr(zh_handbooks, "_DATA", path)
    q = "木工榫卯怎么打磨"
    doc = zh_handbooks.search(q, 1)[0]
    assert doc.title == record["title"] and "砂纸" in doc.snippet[:150]
    assert doc.snippet in record["text"].replace("\n", " ")
    assert doc.trace["offline"] and doc.trace["snippet_origin"] == "local_fulltext"
    doc.trace["extra"] = True
    assert "extra" not in zh_handbooks.search(q, 1)[0].trace
    assert not zh_handbooks.search("木工榫卯打磨多少钱", 1)
    assert not zh_handbooks.search(q, 0)
    with pytest.raises(FileExistsError):
        build(corpus, path)
    broken = tmp_path / "broken.sqlite3"
    monkeypatch.setattr(zh_handbooks, "_DATA", broken)
    assert not zh_handbooks.search(q, 1)
    assert not broken.exists()
    broken.write_bytes(b"invalid sqlite")
    assert not zh_handbooks.search(q, 1)


@pytest.mark.parametrize(
    ("query", "word"),
    [
        ("西红柿炒鸡蛋怎么做", "西红柿"),
        ("怎么在 Godot 里给动画加关键帧", "关键帧"),
        ("怎么用git克隆远程仓库", "git clone"),
    ],
)
def test_packaged_search_has_visible_steps(query, word):
    doc = zh_handbooks.search(query, 1)[0]
    assert word in doc.snippet[:150]
    assert doc.trace["license"] and doc.trace["body_chars"] >= len(doc.snippet)


def test_only_stop_reading_after_an_organic_article():
    def read(data):
        return china._read_index(io.BytesIO(data), "shenma", time.monotonic() + 2, 1_000_000)

    organic = b'<article class="sc_structure_template_normal" data-reco="1">item</article>'
    assert read(organic + b"analytics") == organic
    assert read(b"<article></article>tail").endswith(b"tail")
    assert read(b'<article data-reco="1"></article>tail').endswith(b"tail")


@pytest.mark.parametrize(
    "url", ["https://www.to8to.com/ask/k1234.html", "https://www.isdpp.com/xq-99.html"]
)
def test_fixed_public_question_pages_only(url):
    assert china._article_target(url)
    for fake in (
        url + "?next=x",
        url + "#x",
        url.replace("www.", "bad@www."),
        url.replace(".html", "x.html"),
    ):
        assert not china._article_target(fake)


@pytest.fixture
def sample_manuals(tmp_path, monkeypatch):
    preface = "本文介绍常见工具的用途和发展历史。" * 16
    records = {
        "桂花糕的做法": preface + "\n必备原料和工具\n面粉\n桂花\n白糖\n计算\n总量：\n"
        "面粉 250 克\n桂花 5 克\n白糖 30 克\n操作\n先把面粉过筛，再拌入桂花和白糖。\n"
        "将面团揉成小团，放入模具中压实。\n" + "慢慢脱模，装入盘中，盖上盖子静置十分钟。\n" * 14,
        "foo-bar 命令 · 文件操作": preface + "\n查看内容： foo bar show {{文件}}\n"
        "导出文件： foo bar export {{目标文件}}\n",
        "foobar 命令 · 导出文件": "导出文件： foobar export {{目标文件}}\n" * 3,
        "桂花糖的做法": "桂花糖可以作为桂花糕的原料，制作前需要准备白糖、桂花和瓶子。",
        "松木板": preface + "\n松木板是指使用松木加工而成的板材。\n",
        "竹编如何收边": "竹编收边前，"
        + "需要逐个检查每个连接处，" * 17
        + "收边时先将竹条末端向内弯折，再穿入上一排的缝隙中固定。",
    }
    corpus, index = tmp_path / "manuals.jsonl", tmp_path / "manuals.sqlite3"
    corpus.write_text(
        "\n".join(
            json.dumps(
                dict(
                    title=k,
                    text=v,
                    source="fixture",
                    license="fixture",
                    url=f"https://github.com/example/{i}",
                )
            )
            for i, (k, v) in enumerate(records.items())
        ),
        encoding="utf-8",
    )
    build(corpus, index)
    monkeypatch.setattr(zh_handbooks, "_DATA", index)
    return records


@pytest.mark.parametrize(
    ("query", "answer"),
    [
        ("怎样做桂花糕", "面粉过筛"),
        ("做桂花糕要多少面粉", "面粉 250 克"),
        ("桂花糕需要准备哪些原料", "桂花 白糖"),
        ("怎么用 foo bar 导出文件", "foo bar export"),
        ("foo-bar 怎么用", "foo bar show"),
        ("什么是松木板", "是指使用松木"),
        ("竹编怎么收边", "先将竹条末端"),
    ],
)
def test_manual_intent_selects_contiguous_evidence(sample_manuals, query, answer):
    doc = zh_handbooks.search(query, 1)[0]
    assert answer in doc.snippet[:150]
    assert doc.snippet in sample_manuals[doc.title].replace("\n", " ")
    if query == "怎样做桂花糕":
        assert doc.snippet.endswith("。")


def test_no_command_substrings_or_nearby_subjects(sample_manuals):
    assert [r.title for r in zh_handbooks.search("怎么用 foo 导出文件", 4)] == [
        "foo-bar 命令 · 文件操作"
    ]
    assert [r.title for r in zh_handbooks.search("怎样做桂花糕", 3)] == ["桂花糕的做法"]
    assert not zh_handbooks.search("怎样做桂花饼", 3)
    assert not zh_handbooks.search("怎么用 foo baz 导出文件", 3)


def test_equipment_guides_keep_the_precautions_and_do_not_claim_medical_relevance():
    for q, details in [
        ("婴儿推车能上自动扶梯吗", ("直梯", "不搭自动扶梯")),
        ("选购婴儿背带应该看哪些标示", ("最大体重", "最小年龄", "咨询")),
        ("挑睡袋时怎么检查填充物", ("表布", "杂质")),
    ]:
        row = zh_handbooks.search(q, 1)[0]
        assert row.url.startswith("https://www.bsmi.gov.tw/")
        assert row.trace["license"] == "CC BY 4.0"
        assert all(t in row.snippet[:150] for t in details)
        assert "经济部标准检验局" in row.title
    for q in ["婴儿推车怎么治疗湿疹", "婴儿怎么用药", "玻璃奶瓶怎么蒸汽消毒", "水洗睡袋怎么晾干"]:
        assert not zh_handbooks.search(q, 2)


def test_equipment_guide_requires_issuer_original_and_reuse_grant(tmp_path):
    from scripts.build_zh_manuals import products

    path = tmp_path / "sample.txt"
    row = next(products())
    for override in [
        dict(source="unverified"),
        dict(license="all rights reserved"),
        dict(url=row["url"] + "?test=1"),
        dict(original_sha256=""),
        dict(url=row["url"].replace("www.", "www2.")),
    ]:
        path.write_text(json.dumps(row | override), encoding="utf-8")
        with pytest.raises(ValueError):
            build(path, tmp_path / "test.sqlite")


@pytest.mark.parametrize(
    ("query", "anchor", "evidence"),
    [
        ("吉他推弦怎么用力", "Bending", "前臂"),
        ("吉他过载和失真的区别", "Overdrive_Distortion", "轻弹"),
        ("羽毛球双打转防守怎么站位", "Doubles", "左右并排"),
    ],
)
def test_licensed_lessons_match_the_operation(query, anchor, evidence):
    first = zh_handbooks.search(query, 2)[0]
    assert first.url.startswith("https://en.wikibooks.org/wiki/")
    assert first.url.endswith("#" + anchor)
    assert evidence in first.snippet[:150]
    assert "Wikibooks 贡献者" in first.title
    assert first.trace["license"] == "CC BY-SA 4.0"


def test_lessons_do_not_match_just_the_category():
    matches = zh_handbooks.search("电吉他换弦的顺序", 5)
    assert all("Wikibooks" not in item.title for item in matches)


def test_lesson_snapshot_requires_the_right_edition_and_source(tmp_path):
    from scripts.build_zh_manuals import lessons

    row = next(lessons())
    corpus = tmp_path / "input.jsonl"
    for invalid in [
        dict(row, url=row["url"].replace("en.wikibooks.org", "example.org")),
        dict(row, revision_id=row["revision_id"] + 1),
        dict(row, license="MIT"),
        dict(row, original_html_sha256=""),
    ]:
        corpus.write_text(json.dumps(invalid), encoding="utf-8")
        with pytest.raises(ValueError):
            build(corpus, tmp_path / "invalid.db")


@pytest.mark.parametrize(
    "question,phrase",
    [
        ("亲子游戏给九个月宝宝用纸箱能玩什么", "另一头放上玩具"),
        ("4个月的宝宝怎么选书", "布书"),
        ("孩子三岁，亲子共读怎么读", "故事大意"),
        ("六个月宝宝照镜子的游戏怎么玩", "尝试伸手"),
    ],
)
def test_reading_and_play_keep_age_in_months(question, phrase):
    hits = zh_handbooks.search(question, 3)
    assert hits and phrase in hits[0].snippet
    assert hits[0].url.startswith("https://mammy.hpa.gov.tw/Articles/")
    assert "#:~:text=" in hits[0].url
    assert "国民健康署" in hits[0].title
    assert hits[0].trace["license"] == "政府网站资料开放宣告"


def test_months_are_not_years_or_item_counts():
    focus = zh_handbooks.zh_focus
    assert focus._matches_age("八个月宝宝", "亲子游戏 · 6个月以上")
    assert not focus._matches_age("五个月宝宝", "亲子游戏 · 6个月以上")
    assert not focus._matches_age("三岁孩子", "亲子共读 · 3～6个月")
    assert focus._matches_age("十六个月的孩子", "亲子共读 · 1～2岁")
    assert focus._missing_counts("三个球", "3个月以上")
    assert not focus._missing_counts("四个月宝宝", "适合3～6个月的孩子")
    assert not any("关怀" in r.title for r in zh_handbooks.search("一岁宝宝玩纸箱需要几个大人", 3))


@pytest.mark.parametrize(
    ("query", "unrelated"),
    [
        ("亲子游戏幼儿园传球", "亲子游戏 · "),
        ("电吉他换弦的顺序", "效果器"),
        ("虎皮鹦鹉怎么看公母", "镜子"),
        ("婴儿推车高景观是什么意思", "锁定"),
    ],
)
def test_shared_subject_cannot_substitute_for_an_unmatched_operation(query, unrelated):
    for hit in zh_handbooks.search(query, 3):
        if unrelated in hit.title:
            assert any(
                term in hit.title + hit.snippet for term in ("传球", "换弦", "公母", "高景观")
            )
