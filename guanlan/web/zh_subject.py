"""Lightweight question framing shared by retrieval and evidence checks."""

import re

from guanlan.web import zh_terms

# A capacity question frequently glues an unfamiliar name to a counter,
# creating phantom terms such as “个人” or “人玩”.
_CAPACITY = re.compile(
    r"(?<=\w{2})\s*(?:一般|通常|最多|最少|至少|至多)?(?:可以|能|可|适合|是|要|需要|支持)?"
    r"(?:坐|容纳|供)?(?:几|多少)个?人(?:一起|同时)?(?:玩(?:的)?|参加|参与|使用|乘坐|入住)?[啊呀呢吗？?！!。\s]*$"
)
_AGE_NUMBER = r"(?:\d{1,3}|[〇零一二两三四五六七八九十]{1,3})"
_AGE_REQUEST = re.compile(
    rf"(?<![〇零一二两三四五六七八九十\d])({_AGE_NUMBER})(?:\s*(?:周?岁)?\s*[～~至到－—-]\s*({_AGE_NUMBER}))?\s*周?岁"
)
_COUNTER_REQUEST = re.compile(
    r"(?:一共|总共|大约|至少|最多)?(?:需要|要用|得用|有|要|用)?(?:几|多少)"
    r"(?P<counter>[根片颗粒张条枚只块支件双套本辆组斤])(?![一二三四五六七八九十\d])"
)


_INSTRUMENT = re.compile(
    r"^(?:怎么|怎样|如何)(?:用|拿)(?P<tools>[一-鿿a-z0-9]{2,18}?)"
    r"(?:制作|拍摄|搭建|缝合|拼出|做|拍|玩|画|写|剪|折|量|搭|编|练|熏)"
    r"(?P<goal>[一-鿿a-z0-9]{2,12})[？? ]*$"
)


def _instrument(text: str) -> re.Match[str] | None:
    """Separate a leading tool phrase from the activity it enables."""
    if text.startswith(("怎么", "怎样", "如何")) and (match := _INSTRUMENT.fullmatch(text)):
        if not re.search(r"不|多少|必须|怎么|如何|怎样|是否|能否", match["goal"]):
            return match
    return None


def subject_text(text: str) -> str:
    """Strip only unambiguous intent phrases, keeping negations and concrete numbers."""
    if match := _instrument(text):
        text = match["tools"] + " " + match["goal"]
    # In a suffix such as 用材料能做什么, the noun after 用 is the
    # instrument. Don't join the preposition or 能 to that noun.
    text = re.sub(
        r"(?<![不禁无未别])(?:用|拿)([一-鿿a-z0-9]{2,12}?)(?:(?:能|可以)(?:做|玩|拍|折|画|写|练|搭|编)什么|"
        r"(?:怎么|怎样|如何)(?:做|玩|拍|折|画|写|练|搭|编))(?:呢|好)?[？? ]*$",
        r" \1 ",
        text,
    )
    text = _CAPACITY.sub("", text)
    text = _COUNTER_REQUEST.sub(" ", text)
    text = re.sub(r"(?:从|在|往|向)?哪一?[边侧]", " ", text)
    text = re.sub(r"是什么样(?:子)?的?[?？ ]*$|有啥(?=区别|作用|不同|用)", " ", text)
    # Isolate the noun before a definition or a purpose question. Leave
    # negatives and free-standing questions about an activity intact.
    text = re.sub(
        r"(?<=\w{2})(?<![不没])(?:是(?:用来)?|用来)干(?:什么|啥)(?:用)?的?[呢啊？? ]*$",
        " ",
        text,
    )
    text = re.sub(
        r"(?<=\w{2})(?<!不)(?:是指(?P<object>[一-鿿]{1,8}?)\s*|分别指)"
        r"哪(?:一?[个块处]?(?:部[分位]|位置)|一?[个处段边种里块面])(?:呢|啊)?[?？ ]*$",
        r" \g<object> ",
        text,
    )
    text = re.sub(r"^(?:什么(?:是|叫(?:做|作)?)|啥叫)(?=\w{2})", " ", text)
    # A numeric age suffix must not become the first character of a noun.
    if "岁" in text:
        text = _AGE_REQUEST.sub(r"\g<0> ", text)
    # An interrogative counter (which one/side/part) is not a numeric limit.
    text = re.sub(
        r"(?:的?是)?(?:指|算|量|看|取)(?:的?是)?哪一?[侧圈段边端块种处部点个](?:分|位置)?(?:呢|啊)?[?？ ]*$",
        " ",
        text,
    )
    text = re.sub(r"^(?:我(?:的|家)?|自己)?(?:心爱|喜欢|新买|刚买|刚入手)的(?=\w{2})", "", text)
    # A leading preposition may also be part of a lexical word (把手, 用电).
    prefix = re.match(r"^(?:怎么|如何|怎样)?([用拿把给将][一-鿿])(?=[一-鿿]{2,})", text)
    if prefix and not zh_terms._entry(prefix[1])[0]:
        text = text[prefix.start(1) + 1 :]
    text = re.sub(r"了?怎么办[?？ ]*$", " ", text)
    text = re.sub(r"了?(?:从|在|到|向)哪[里儿](?=[一-鿿])", " ", text)
    text = re.sub(
        r"(?<=\w{2})(?:里(?:面)?|中|上)(?:常|经常|所)?(?:说|讲|提到|见到|称|谓)(?:到)?的(?=\s*\w{2})",
        " ",
        text,
    )
    return re.sub(r"(?:为什么|为何)(?:要(?!点|求|领|素)|会|需要)?", " ", text)
