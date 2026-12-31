"""Quantities need the right function as well as the right unit."""

import pytest

from guanlan.web import zh_focus as focus


def test_delta_alone_is_not_evidence_for_requested_temperature():
    query = "面包发酵温度是多少"
    title = "面包发酵温度"
    error = "家用发酵箱的温度误差为 1℃，可先用单独的测温计校准。"
    target = "面包发酵时，温度应控制在 28℃ 左右，不要过高。"
    assert not focus.provides(query, title, error)
    assert focus.provides(query, title, error + target)


def test_water_volume_does_not_match_words_beginning_with_water():
    assert focus.measure_for("树上能结多少水果") is None
    assert focus.measure_for("每次要撒多少水") is not None


@pytest.mark.parametrize(
    ("query", "title", "other", "answer", "expected"),
    [
        (
            "手工皂入模温度多少合适",
            "手工皂入模温度和操作说明",
            "手工皂入模温度计的选择\n建议购买数字显示的温度计，温度误差 ±1℃，方便清洗。",
            "入模时，先将皂液冷却到 43°-46° 再倒入模具，放置在阴凉避风的地方。",
            "46°",
        ),
        (
            "面包发酵温度是多少",
            "面包发酵温度",
            "家用发酵箱的温度误差为 1℃，可先用单独的测温计校准。",
            "发酵时，温度应控制在 28℃ 左右。",
            "28℃",
        ),
        (
            "室内温度计的误差是多少度",
            "室内温度计的误差",
            "室内温度维持在 22℃ 左右。",
            "室内温度计误差为±1℃，可与其他设备对比。",
            "±1℃",
        ),
        (
            "滑板坡面角度是多少度",
            "滑板坡面角度",
            "室外训练场地的温度在 25℃ 左右。",
            "滑板坡面角度约为 33°，最高点与起点之间有明显坡度差。",
            "33°",
        ),
        (
            "布艺染色要用多少水",
            "布艺染色入门",
            "布艺染色时水温要控制在 36 度，染色时间控制在 15 分钟内。",
            "染色前，在大桶里注入 1200 毫升清水，搅拌到没有气泡后再添加其他材料。",
            "1200 毫升",
        ),
        (
            "蓄水桶每天蒸发多少水",
            "蓄水桶与蒸发量",
            "蓄水桶通常有 25 升容量，可以放在室外。",
            "每天约蒸发两升水，日晒时间越长蒸发的水越多。",
            "两升水",
        ),
        (
            "拌面时需要多少水",
            "拌面时的加水量",
            "拌面时准备面粉三百克，放进盆里。",
            "分几次加入 125 克温水，一边加一边搅动。",
            "125 克温水",
        ),
        (
            "加热后的水温是多少",
            "加热后的水温",
            "加热后的水温比室温提高了12度。",
            "加热后的水温在 45℃ 到 50℃ 之间，停止加热后会有所下降。",
            "45℃",
        ),
    ],
)
def test_measurement_matches_role(query, title, other, answer, expected):
    filler = "操作前先确认现场条件与示意图基本相符，然后再进行下一步。" * 7
    for parts in ((other, answer), (answer, other)):
        _, result = focus.window(query, title, (filler + "\n").join(parts))
        assert expected in result
