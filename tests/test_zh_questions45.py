"""End-to-end boundaries for the optional paraphrase index."""

import json
import sqlite3
import unicodedata
import zlib
from contextlib import closing

import pytest

from guanlan.web import zh_concepts as c
from guanlan.web import zh_focus as focus
from guanlan.web import zh_handbooks as books
from guanlan.web import zh_normalize, zh_reverse
from scripts import build_zh_questions as expand
from scripts.build_zh_handbook_index import build

DOCUMENTS = (
    ("木工 · 榫卯打磨", "木工榫卯打磨时，先把砂纸包在平整的小木块上，再顺着纹理轻推。"),
    (
        "亲子 · 3～5个月的手指游戏",
        "手指游戏时，先让孩子看到你的手，再缓缓挪动手指，让宝宝的目光跟着移动。",
    ),
    (
        "帐篷 · 【型号 Acme Air-9】支架折叠",
        "支架折叠时先取下外帐，再逐节拔出支架。从中间开始收拢，避免弹力绳受力不均。",
    ),
    ("版画 · 木版水印", "木版水印又称饾版，制作时需要逐色分版，然后按次序印在纸上。"),
    ("陶艺 · 上釉", "上釉时需要保持器身洁净。先刷掉表面的灰尘，再把釉料均匀地涂在上面。"),
)


@pytest.fixture
def index(tmp_path, monkeypatch):
    corpus = tmp_path / "manuals.jsonl"
    records = [
        {
            "title": title,
            "text": text,
            "license": "fixture",
            "source": "test",
            "url": f"https://github.com/example/manual-{i}",
        }
        for i, (title, text) in enumerate(DOCUMENTS)
    ]
    corpus.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in records), encoding="utf-8"
    )
    path = tmp_path / "book.db"
    assert build(corpus, path) == len(records)
    monkeypatch.setattr(books, "_DATA", path)
    return path


@pytest.mark.parametrize(
    "query",
    [
        "想请教前辈，我刚开始学，木工榫卯怎么打磨",
        "木工榫卯怎么打磨，劳烦解释一下",
        "各位好，我想问问，木工榫卯怎么打磨",
        "以前没学过这方面，木工榫卯怎么打磨",
        "论坛上的意见各不相同，想搞清楚，木工榫卯怎么打磨",
        "木工榫卯怎么打磨，劳烦有经验的师傅指点指点",
    ],
)
def test_background_has_no_vote_but_evidence_must_be_original(index, query):
    assert c.focus(query) == "木工榫卯怎么打磨"
    card = books.search(query, 1)[0]
    assert card.snippet in DOCUMENTS[0][1] and "顺着纹理" in card.snippet
    assert card.trace["snippet_origin"] == "local_fulltext"


@pytest.mark.parametrize(
    "detail",
    [
        "在家里玩",
        "上海",
        "学跳绳",
        "幼年",
        "4个月大的",
        "不能跑跳",
        "不能泡水",
        "不含糖",
        "春天",
        "具体时间",
        "连续三天",
        "想买个球拍",
        "Acme Air-9",
        "怎么上釉",
        "我以前没接触过海水",
        "论坛上的两个用量不同",
        "想弄明白原因",
        "请专业的朋友看这张图",
        "请上海的老师指点",
        "朋友说不能加水",
    ],
)
def test_keep_unknown_nouns_scope_and_negation(detail):
    assert detail in c.focus(f"师傅，{detail}，如何安排")


def test_vote_per_non_overlapping_concept():
    score, mask = c._dismax(
        [("照相机", 7, 1.8), ("照相", 3, 1.6), ("相机", 6, 1.5), ("清洁", 24, 1.2)]
    )
    assert mask == 31 and score == pytest.approx(3.2)


@pytest.mark.parametrize(
    ("query", "title", "text", "expected"),
    [
        ("成体能吃吗", "成体", "具体用量请参照饲喂表", 1),
        ("成体能吃吗", "幼体", "具体用量请参照饲喂表", -1),
        ("室外玩什么", "手指游戏", "按节拍轮流敲桌面。", 0),
        ("用100克面粉", "烹饪手册", "准备1100克面粉。", 0),
        ("用100克面粉", "烹饪手册", "准备100g面粉。", 1),
        ("正手发球", "反手发球", "站位与击球点。", -1),
        ("滤芯V90能换吗", "滤芯V900", "需要更换。", 0),
        ("电源进水还能用吗", "水洗说明", "需要擦干外壳。", -1),
    ],
)
def test_conflicts_are_not_partial_evidence(query, title, text, expected):
    assert c.qualifiers(query, title, text) == expected


def test_only_the_printed_designation_is_an_alias():
    assert zh_reverse.printed("工具 · Acme Air-9") == ("acmeair9",)
    assert not zh_reverse.printed("Tool 4.5 版本")
    assert not zh_reverse.aliases("AcmeAir-90怎么折叠", DOCUMENTS[2][0])
    assert not zh_reverse.aliases("AcmeAir怎么折叠", DOCUMENTS[2][0])


def test_multiple_question_forms_only_point_to_original_spans(index):
    with closing(sqlite3.connect(index)) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == zh_reverse.FORMAT
        assert set(db.execute("SELECT head,evidence,ask FROM questions")) == {(None, None, None)}
        for n, start, end, blob in db.execute(
            "SELECT owner,beginning,ending,body FROM origins JOIN manuals ON manuals.rowid=owner"
        ):
            text = zlib.decompress(blob).decode()
            assert text == DOCUMENTS[n - 1][1]
            assert 0 <= start < end <= len(text) and end - start <= 150
        for n, query in ((2, "四个月的手指游戏"), (3, "AcmeAir9的支架怎么折叠"), (4, "饾版是什么")):
            pointers = zh_reverse.locate(db, query, set(books.tokens(query)), direct=False)
            assert 1 <= len(pointers) <= 4 and n in pointers
            start, end = pointers[n]
            assert DOCUMENTS[n - 1][1][start:end] == DOCUMENTS[n - 1][1]
        assert not zh_reverse.locate(db, "AcmeAir8支架", {"支架"}, direct=True)


def test_expansion_cannot_validate_itself(index):
    with closing(sqlite3.connect(index)) as db:
        title, body = DOCUMENTS[0]
        good = next(expand.propose(title, body))
        assert expand._roundtrip(db, 1, good, title, body, set())[0]
        assert not expand._roundtrip(db, 2, good, title, body, set())[0]
        one_bad = expand.Proposal(
            0, len(body), good.focus, ((("steps",), ("榫卯打磨怎么做", "无关词项")),)
        )
        assert not expand._roundtrip(db, 1, one_bad, title, body, set())[0]


def test_reject_noise_and_wrong_version():
    assert not list(expand.propose("如何使用", "请点击这里查看全文，了解更多内容。" * 10))
    with closing(sqlite3.connect(":memory:")) as db:
        assert not zh_reverse.locate(db, "AcmeAir9的支架", {"支架"}, direct=False)


def test_object_and_task_must_both_be_bound_to_visible_measure_or_list():
    label = "红茶的冲泡温度为92℃。"
    assert focus._field_value("泡红茶的温度要多少", "红茶指南", label)
    assert not focus._field_value("泡红茶的温度要多少", "红茶指南", "红茶器具的消毒温度为92℃。")
    tools = "清洁相机的工具包括气吹、镜头布和棉签。"
    assert focus._tool_list("相机清洁需要什么工具", "清洁相机", tools)
    assert not focus._tool_list("相机维修需要什么工具", "清洁相机", tools)
    task = "镜片清洗：先吹掉灰尘，再用擦拭纸轻轻擦净。"
    assert focus._joined_label("相机镜片怎么清洗", "相机保养", task)
    assert not focus._joined_label("相机镜片怎么安装", "相机保养", task)


@pytest.mark.parametrize("extra", ["", "ＡＫÅ", "e\u0301", "塚", "️👋", "Ⅰ µ ㎏"])
def test_cached_field_normalization_matches_unicode(extra):
    for n in (1, 3, 14):
        field = (
            "尺寸为１２，或为3cm！“图例”……℃°×【】。；：？％～"
            if extra
            else "尺寸为12，或为3cm！“图例”……℃°×【】。；：？％～"
        ) * n + extra
        assert zh_normalize.normalize(field) == unicodedata.normalize("NFKC", field).casefold()


@pytest.mark.parametrize(
    ("question", "conflict", "valid"),
    [
        ("电源输出电压是多少", "最大输出功率 20 W。", "输出电压为 12 V。"),
        ("钻头转速一般多少", "钻孔的角度是 80 度。", "根据尺寸选择每分钟 900 转。"),
        ("轮胎气压应该是多少", "从轮圈的直径 50 cm 算起。", "气压标为 60 psi。"),
        ("电机扭矩是多少", "旋转 60°。", "力矩范围 2～3 N·m。"),
        ("灯泡多少瓦", "使用时长大约为 6000 小时。", "每个灯泡为 5 瓦。"),
    ],
)
def test_quantities_must_match_the_requested_dimension(question, conflict, valid):
    assert focus.wrong_dimension(question, conflict)
    assert not focus.wrong_dimension(question, valid)
    assert not focus.wrong_dimension("电源电压不稳要等几分钟", conflict)


@pytest.mark.parametrize(
    ("query", "other", "valid"),
    [
        ("烤箱设定170度烤几分钟", "建议 190–200℃，烤15分钟。", "160到180 ℃ 烤 15 分钟。"),
        ("40克豆子加多少水", "豆子 140g，加入水500g。", "豆子 40 克，加入水 150 克。"),
    ],
)
def test_incompatible_inputs_cannot_supply_other_quantities(query, other, valid):
    assert c.wrong_quantity(query, other)
    assert not c.wrong_quantity(query, valid)
    assert not c.wrong_quantity(query, "只有操作步骤，缺少剂量。")


def test_partial_word_floor_cannot_promote_a_different_sport():
    assert not c.partial_topic(
        "排球发球擦网怎么办", "乒乓球 · 发球擦网", "球触网的处理", ("排球", "发球", "擦网")
    )


def test_missing_constraint_caps_even_a_literal_match():
    from guanlan.web.china import _candidate_fit
    from guanlan.web.search_types import SearchResult

    row = SearchResult(
        title="亲子 · 手指游戏的玩法",
        snippet="手指游戏的玩法很简单，先让孩子看着你的手。",
        source="zh_handbooks",
        trace={"snippet_origin": "local_fulltext"},
        url="https://example.org/test",
    )
    assert books.unconfirmed("两岁的孩子手指游戏的玩法", row)
    assert _candidate_fit("两岁的孩子手指游戏的玩法", row)[1] < 0.6
    assert not books.actionable("两岁的孩子手指游戏的玩法", row)


@pytest.mark.parametrize("suffix", ["", "\t复合"])
def test_benchmark_tracks_all_columns_and_rejects_missing_ones(tmp_path, suffix):
    from scripts.bench_zh_handbooks import questions

    path = tmp_path / "holdout.tsv"
    header = "大类\t圈层\t入门\t实操\t限定" + suffix + "\n"
    row = "手作\t陶艺\t甲\t乙\t丙" + ("\t丁" if suffix else "")
    path.write_text(header + row, encoding="utf-8")
    assert questions(path) == list("甲乙丙丁" if suffix else "甲乙丙")
    path.write_text(header + row.rsplit("\t", 1)[0], encoding="utf-8")
    with pytest.raises(ValueError, match="field count"):
        questions(path)
