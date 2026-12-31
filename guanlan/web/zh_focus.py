"""Local subject checks and extractive answer windows for public Chinese prose."""

from __future__ import annotations

import heapq
import re
from functools import lru_cache

from guanlan.web import zh_passages, zh_phrases, zh_qualifiers, zh_terms
from guanlan.web.zh_directory import codes, grams, normalize
from guanlan.web.zh_subject import (
    _AGE_NUMBER,
    _AGE_REQUEST,
    _CAPACITY,
    _COUNTER_REQUEST,
    _instrument,
    subject_text,
)

_WEAK = re.compile(
    "方案|技巧|说的|里说|里面|区别|有什么|新手|初学|简单|使用|自己|为什么|开始|第一次|不想|容易|不容易|喜欢|"
    "在?哪一?[边侧]|哪个|哪种|哪一|合适|正常|怎样|选择|选购|感觉|适合|不同|推荐|时候|情况下|地方|儿童|孩子|家里|时间|要求|注意|作用|含义|心爱|心爱的|"
    "一个|两个|最近|用来|宝宝|一般|在家|问题|需要|用什么|只有|什么|用法|教程|可以|方法|经常|建议|一定|必须|"
    "用的|即可|直接|真的|意思|不太|除了|放在|想要|规则|标准|大概|原因|效果|影响|最好|简单|网上|容易|为何"
)
_BOUNDARY = re.compile(r"[。！？；…\n]+[”’）】]?\s*")
_CLAUSE = re.compile(r"[，,：]\s*")
_MEANING = re.compile(
    r"什么是|什么叫|是什么|什么意思|什么用|是啥|指什么|是指|定义|叫做|叫作|指的|由来|作用|(?:指|算|量|看|取)(?:的?是)?哪"
)
_DEF = re.compile(
    r"是指|指的?是|称[作为]|用于|用[于来]|意[思为]|顾名思义|代表|即为|表示|叫[做作]|是(?:一种|把|由|用|一个|在|以)|得名|因.{1,12}而|指的?就?是"
)
_HOW = re.compile(
    r"怎么|如何|怎样|从哪[里儿]|在哪[里儿]|技巧|做法|步骤|方法|办法|能否|可以吗|玩法|教程|注意|练习"
)
_STEP = re.compile(
    r"首先|先[把将用放做从让要在]|接着|然后|接下来|最后|[一二三四五六七八九\d][、.)）]|[①-⑨]|"
    r"依次|逐[一渐步]|分别|可以|需要|应用|要[把将用让先在]|应当|不[要能宜]|建议|注意|切忌|避免|防止|"
    r"保持|取出|放[入在置到]|尽量|之后|时候|再[把将用做在]|准备|用[手水力]|直到|当.{1,16}时|"
    r"即可|完成|使其|握住|重复|控制|向[前后左右上下内外]|用.{1,9}来|[。； ，,](?:把|将|让|先)|"
    r"[，,；]再[拧系绑扎扣关装放取拉按收贴夹擦洗晾拌缝][好牢紧稳平匀干净上开入回]"
)
_PERIOD = re.compile(
    r"(?:每(?:隔)?(?:个)?|[0-9一二三四五六七八九十两半百]\s*(?:个)?)"
    r"(?:秒钟?|分钟|小时|天|周|星期|礼拜|月(?!龄|大)|年(?!龄|级))"
    r"|(?:无|没|不)(?:有|用)?固定(?:间隔|时间|周期|频率)"
)
_NUMBER = re.compile(
    r"\d[.\d]*\s*(?:[-~～至]\s*\d+)?\s*(?:[个天回次克斤分岁秒度层月周米人张%g克寸组℃根片颗粒条枚只块支件双套本辆]|mm|cm|kg|ml|小时|毫升|毫米|厘米|公分|公斤|千克|公里|英寸)|\d+[:：]\d+"
)
_YEARS = re.compile(r"几年|多少年|寿命|活多久")
_YEAR_UNIT = r"(?:几|多|余)?(?<!\d{4})年(?!\d+月)|个月"
_LIFE_LABEL = re.compile(
    r"(?P<life>寿命|年限|使用期|存活|能活|可活|能用|可用|可以用|可使用|能使用)"
    r"|(?P<warranty>保修期?|质保期?)|(?P<expiry>保质期|有效期)"
)
_AMOUNT = re.compile(
    r"多少|多久|多长|几[个天周年月次米分级岁人度张克层号根片颗粒条枚只块支件双套本辆组斤]|用量|比例|尺寸|长[度短]|温度|多大"
)
_REASON = re.compile(r"为什么|为何|原因|怎么会|导致|总是|总会|怎么回事")
_CAUSE = re.compile(
    r"因为|为了|原因|导致|所以|造成|由于|从而|一般是|很可能|主要是|之所以|如果|当.{1,15}时"
)
_COMPARE = re.compile(r"区别|还是|差别|对比|不同|相比|区分|分辨")
_SIDE = re.compile(r"相比|区别|不同|但是|而|相反|前者|后者|比.{1,9}更|一般|分别|则是")
_BAD = re.compile(
    r"扫码|查看全文|收藏本站|二维码|登录后|注册后|扫码关注|扫描关注|加微信|图片来源|版权所有|更多精彩|"
    r"欢迎.{0,8}留言|购买链接|点击.{0,6}(?:链接|图片|阅读|视频|下载)|分享按钮|播放视频|视频(?:地址|链接)|"
    r"推荐阅读|版权归|下载附件|点击进入|阅读原文|小编.{0,8}(?=分享|带|来)|本文将|关注我们|"
    r"小编|历时.{1,8}天|写稿到拍摄|快收藏|打开媒体|点击播放|收看|谢谢大家|关注我|欢迎关注|欢迎订阅|快收藏|大家好[，,！]|这期教学|"
    r"以下(?:内容|文章)|[a-z]+://|</?[a-z]+>|[\x00-\x08]|\ufffd",
    re.I,
)
_QUESTION_END = re.compile(r"怎么|如何|[?？]|为什么|是否|什么|哪种|哪[些个里]|怎么回事")
_GAP = re.compile(r"[\r\n\u3000\t ]+")


_CONTEXT = re.compile(
    r"(?:^|[，,。 ])(?:如果|住在|在|作为|冬天|夏天|春天|秋天|刚开始|带着)|[，,。]"
)


_MATERIAL = re.compile(
    r"(?:选用|使用|选|用|换|买|配|穿|带|挑|选购|需要|适合)(?:什么样的|什么|哪种|哪一种)"
    r"([一-鿿])(?:好|为好|合适|好一点|比较好|比较合适|呢)?[?？ ]*$"
)
_ADVICE = re.compile(
    r"尽量|优先|最好|只要|建议|应当|推荐|不要|避免|不宜|不必|不能|适合|适用|可以用|可用|选用|使用|"
    r"宜用|首选|改用|挑选|为宜|为佳|满足|至少|合适|就行|即可|选择"
)


@lru_cache(maxsize=256)
def single_object(query: str) -> str:
    """A terminal single-character noun has no searchable bigram of its own."""
    match = _MATERIAL.search(query)
    if not match or not match.start():
        return ""
    key = match[1]
    return key if zh_terms._entry(key)[1].startswith("n") else ""


@lru_cache(maxsize=256)
def words(query: str) -> tuple[str, ...]:
    if frequency := zh_qualifiers.interval_action(query):
        return frequency
    base = _MATERIAL.sub("", query) if single_object(query) else query
    normalized = normalize(base)
    if _scoreline(normalized):
        normalized = _SCORE_QUERY.sub(" ", normalized)
    core = normalized if _instrument(normalized) else zh_qualifiers.compact_query(normalized)
    subject = subject_text(core).strip()
    if _CAPACITY.search(core) and re.fullmatch(r"[\u3400-\u9fff]{2,6}", subject):
        return (subject,)
    tokens = list(zh_phrases.segment(subject))
    # A short measured name may split entirely into one-character words.
    # Retain only isolated segments containing both a unit and a following noun.
    for part in subject.split():
        if re.fullmatch(r"[一二三四五六七八九十][米寸分尺码号层段轮步][一-鿿]{1,3}", part):
            if not any(w in part for w in tokens):
                tokens.append(part[1:])
    result = [w for w in tokens if len(w) >= 2 and not _WEAK.fullmatch(w) and not w.isdigit()]
    return tuple(dict.fromkeys(result))[:14]


def terms(query: str) -> set[str]:
    base = _MATERIAL.sub("", query) if single_object(query) else query
    tokens = grams(subject_text(base))
    # Keep a particle inside an actual word but not a bridge between nouns.
    loose = {t for t in tokens if "的" in t or "了" in t}
    if loose and loose != tokens:
        tokens -= {t for t in loose if not any(t in w for w in words(query))}
    nested = {t for w in words(query) if len(w) > 2 for t in grams(w)}
    return {t for t in tokens if t in nested or not _WEAK.fullmatch(t)}


def _covers(word: str, visible: str) -> bool:
    if word.isascii():
        if re.search(r"(?<![a-z0-9])" + re.escape(word) + r"(?![a-z0-9])", visible):
            return True
        return any(word in codes(t) for t in re.findall("[a-z0-9]+", visible))
    if word in visible:
        return True
    if re.fullmatch("[春夏秋冬][天季]", word):
        return bool(re.search(word[0] + r"(?:[天季]|[（(：:])", visible))
    # A segmented compound may have its modifier in the heading and head noun
    # in a later sentence. Each part still has to occur intact.
    return any(word[:i] in visible and word[i:] in visible for i in range(2, len(word) - 1))


def capacity_matches(query: str, text: str) -> bool:
    """A named game alone does not answer a question about player counts."""
    return not _CAPACITY.search(query) or bool(
        re.search(r"(?:[0-9]+|[一二两三四五六七八九十]+)\s*个?人", text)
    )


# A procedural verb can be answered by a concrete operation even when the
# author never repeats the verb. Never expand the object or any qualifier.
_OPERATIONS = (
    (
        re.compile("发力|用力|使劲"),
        re.compile(
            r"(?:靠|用|借助|通过|带动|利用)[^，。；]{0,9}(?:指|掌|腕|臂|腰|腿|脚|肩|肘|髋|躯干)"
            r"[^。；]{0,20}(?:带动|推|拉|控制|转动|蹬|弹|甩|抬|挥|压|击|绷|拨|打|收缩)"
        ),
    ),
    (
        re.compile("洗涤|清洗|清理|清洁"),
        re.compile(
            r"(?:用|蘸|浸|沾|放入)[^。；]{0,15}(?:水|布|液|粉|棉|刷|巾|皂|纸|剂)"
            r"[^。；]{0,16}(?:擦|冲|搓|洗|刷|拭|抹|去除)"
        ),
    ),
    (
        re.compile("收纳|存放|保存|储存|贮存"),
        re.compile(
            r"(?:置于|放入|放进|放在|放到|装进|装入|挂在|密封|放置)"
            r"[^。；]{0,18}(?:袋|盒|罐|柜|箱|桶|干燥|通风|阴凉|冷藏|冷冻|容器)|"
            r"(?:干燥|洁净|通风|阴凉|避光|密封|冷藏|冷冻|防潮|沥干|晾干)[^。；]{0,20}(?:储存|存放|保存|贮存)"
        ),
    ),
    (
        re.compile("组装|安装|固定"),
        re.compile(
            r"(?:对准|插入|穿过|套入|放入|装入|卡入|对齐)[^。；]{0,24}"
            r"(?:锁紧|旋紧|拧紧|压紧|扣紧|扎紧|卡住|扣住|固定|粘住)"
        ),
    ),
)


# Only equivalent names for a requested action participate in the same
# posting. E.g. storage instructions are not an answer to a cleaning query.
_OPERATION_NAMES = (
    ("存放", "储存", "保存", "贮存"),
    ("清洗", "洗涤"),
    ("发力", "用力"),
    ("扦插", "插枝"),
    ("鉴别", "辨别", "辨认"),
    ("选购", "挑选"),
)


@lru_cache(maxsize=256)
def operation_names(query: str) -> tuple[str, ...]:
    match = re.search(
        r"(?:怎么|如何|怎样|要怎么)(?:正确|才能|来)?([一-鿿]{2})(?:呢|好|才好)?[?？ ]*$", query
    )
    if not match:
        return ()
    requested = match[1]
    for names in _OPERATION_NAMES:
        if requested in names and not any(w in query[: match.start()] for w in names):
            return (requested, *(w for w in names if w != requested))
    return ()


def _implicit_step(query: str, missing: str, text: str) -> bool:
    if _LIMIT.search(query) or _AVOID.search(query.strip("？? ")):
        return False
    if not re.search(
        r"(?:怎么|怎样|如何)(?:正确|才能|来)?" + re.escape(missing) + r"(?:呢|好|才好)?[?？ ]*$",
        query,
    ):
        return False
    for verb, instruction in _OPERATIONS:
        if verb.fullmatch(missing):
            for line in _BOUNDARY.split(text):
                if hit := instruction.search(line):
                    before = line[: hit.start()].rsplit("，", 1)[-1]
                    if not _AVOID.search(before + hit.group()):
                        return True
            return False
    return False


_PREFERENCE = re.compile(
    r"(?P<subject>[一-鿿a-zA-Z0-9]{2,16}?)(?:更|比较)?(?:喜欢|喜爱|偏好|适合|宜用|适宜)"
    r"(?P<a>[一-鿿]{2,8})还是(?P<b>[一-鿿]{2,8}?)(?:呢|好)?[？? ]*$"
)
_FAVOUR = r"(?:性?喜(?:欢|爱)?|偏好|适[合宜]|最好|宜|应(?:该|当)?|建议|推荐|采用|需要)"
_DISFAVOUR = r"(?:不(?:宜|耐|能|要|适[合宜]|喜欢)|忌|畏|怕|避免|远离|不能用)"


def _preference_proof(query: str, title: str, text: str) -> bool:
    """Recognise a direct recommendation coupled to rejection of the other option."""
    match = _PREFERENCE.fullmatch(query)
    if (
        not match
        or match["subject"] not in title + text[:55]
        or _AVOID.search(match["subject"])
        or _BAD.search(text)
        or _WARNING.search(text)
        or not 16 <= len(text) <= 150
        or re.search("[?？]", text)
    ):
        return False
    a, b = match["a"], match["b"]
    if a in b or b in a or _AVOID.search(a + b):
        return False
    for rejected, preferred in ((a, b), (b, a)):
        if not re.search(_DISFAVOUR + r"[一-鿿]{0,5}" + re.escape(rejected), text):
            continue
        # A contrast such as "喜微酸，忌碱性" may use a shortened
        # adjective. Require a degree modifier and a distinctive stem.
        choices = re.escape(preferred)
        if len(preferred) == 2 and preferred[0] not in rejected:
            choices += r"|(?:稍|略|较|偏|微|半)" + re.escape(preferred[0])
        affirm = re.compile(_FAVOUR + r"(?:用|在|以|于|穿|采用|选用)?(?:" + choices + r")")
        for clause in re.split("[，,。；！\n]", text):
            hit = affirm.search(clause)
            if hit and not _AVOID.search(clause[: hit.end()]):
                return True
    return False


def _completed(query: str, missing: str, text: str) -> bool:
    """Match a completed event to a visible V后 or noun-after construction."""
    if not re.fullmatch("[一-鿿](?:完|毕|败)", missing) or missing not in query:
        return False
    prefix, _, after = query.partition(missing)
    if len(prefix) < 2 or not after or _AVOID.search(prefix) or _LIMIT.search(query):
        return False
    v, n = missing[0], prefix[-1]
    if not missing.endswith("败") and re.search(v + r"(?:完毕|完)?(?:以|之)?后", text):
        return True
    # Contracted event names (e.g. "课上完" → "课后") also require
    # the underlying verb-object compound close to the time marker.
    return bool(re.search(n + r"后[^。；!?？]{0,36}" + v + n, text))


def proven_condition(query: str, title: str, preview: str) -> bool:
    """A first-party paragraph answers a compact choice or completed-event question."""
    text = preview[:150]
    if "还是" in query:
        return _preference_proof(query, title, text)
    if not re.search("[完毕败]", query):
        return False
    keys = words(query)
    if not keys or keys[0] not in normalize(title) or not _HOW.search(query):
        return False
    return any(_completed(query, w, text) for w in keys) and provides(query, title, text)


_FIELD_REQUEST = re.compile(
    r"(?P<object>[一-鿿A-Za-z0-9]{2,12}?)(?:的)?(?:适宜|适合|所需|生长|生活|饲养)?的?"
    r"(?P<field>(?:环境|空气|相对)?湿度|(?:环境)?温度|水温|室温|直径|宽度|深度|厚度|长度|高度|重量|容量)"
    r"(?:应当|一般|需要|要|为|是|控制在)?多少(?:度|厘米|毫米|克|毫升)?(?:才?合适|比较好|为宜|最好)?[？?]?"
)
_MEASURE_UNITS = {
    "温度": r"度|℃|℉|°[CcFf]",
    "水温": r"度|℃|℉|°[CcFf]",
    "室温": r"度|℃|℉|°[CcFf]",
    "湿度": r"[%％]",
    "重量": r"克|千克|公斤|[kK]?[gG]",
    "容量": r"毫升|升|[mM]?[lL]",
}


def _field_value(query: str, title: str, text: str) -> bool:
    """An explicit label, number and unit may answer a split noun phrase."""
    if "多少" not in query or not (ask := _FIELD_REQUEST.fullmatch(query)):
        return False
    subject, field = ask["object"], ask["field"]
    # The verb can occur after the object in the source, as in
    # "测 X 长度" → "X 的测量长度". Require the actual noun, action and
    # measurement as a single label, in addition to the number and unit.
    if (
        subject not in title + "\n" + text
        and len(subject) >= 3
        and subject[0] in "测泡煮煎烤蒸焖烘烫洗养种栽"
    ):
        verb, noun = subject[0], subject[1:]
        if noun in title and re.search(
            rf"{re.escape(noun)}的?(?:[冲浸饲栽喂种水蒸烹烘]?{verb}|{verb}[制量涤殖植养]){field}",
            text,
        ):
            subject = noun
    if subject not in title + "\n" + text or opposite(query, title + "\n" + text):
        return False
    if re.search(r"不|没有|禁止|不能|除了|低于|高于|超过|以下|以上", subject):
        return False
    plan = zh_qualifiers._plan(query)
    if plan.negatives or plan.quantities or plan.wanted or plan.definition:
        return False
    label = field[-2:]
    # Require the qualifier to be visible too. An unrelated use such as the
    # temperature of the bath water is not an ambient temperature reading.
    if field not in text:
        return False
    units = _MEASURE_UNITS.get(label, r"毫米|厘米|公分|米|英寸|[cm]m")
    return bool(
        re.search(
            rf"(?:{field}|(?:^|[：:。！？\n])\s*(?:适合|适宜|理想|建议|推荐)的?{label})"
            rf"(?:[：:\s]|为|是|以|在|约|保持|控制|一般|摄氏|建议|适宜|大约){{0,8}}"
            rf"[-−]?\d+(?:\.\d+)?(?:\s*[~～—–到至-]\s*[-−]?\d+(?:\.\d+)?)?\s*(?:{units})(?![A-Za-z])",
            text,
        )
    )


_RATIO_ASK = re.compile(
    r"(?:比例|配比|[一-鿿]{2}比)(?:一般|建议|大约|大概|通常)?(?:为|是|要|用|在)?"
    r"(?:多少|几比几)|(?:按|用|以)什么(?:配比|比例)|几比几"
)
_RATIO_VALUE = re.compile(
    r"(?<![\d.])(?:\d+(?:\.\d+)?\s*(?:[：:∶比]\s*\d+(?:\.\d+)?(?![\d:：分秒点])|[%％])"
    r"|[一二三四五六七八九十两]+比[一二三四五六七八九十两]+)"
)
_RATIO_LABEL = re.compile(r"([一-鿿][一-鿿](?<!配))比(?!例|较|赛|如|值|率|重|拟|起|几)")


def _ratio_visible(query: str, text: str) -> bool:
    """Require a quantity near the requested ratio, not a timestamp or a weight."""
    if not _RATIO_ASK.search(query):
        return True
    named = _RATIO_LABEL.search(query)
    for value in _RATIO_VALUE.finditer(text):
        if re.match(r"(?:吗|么|呢|行吗|可以吗|合适吗)?[？?]", text[value.end() :]):
            continue
        near = text[max(0, value.start() - 36) : value.start()]
        near = re.split(r"[。！？；\n]", near)[-1]
        if re.search(r"(?:时间|早上|下午|上午|晚上|开始于|截至|开赛|比分|得分).{0,6}$", near):
            continue
        if re.search(r"[，、,]\s*(?:水温|温度|湿度|通过率|浓度|含量|折扣|得率)", near):
            continue
        if named and (other := _RATIO_LABEL.search(near)) and other[1] != named[1]:
            continue
        if re.search(r"配比|比例|比值|[一-鿿]{2}比", near) or (
            named and named[1] in near and "比" in value[0]
        ):
            return True
    return False


_CATEGORY_QUERY = re.compile(
    r"(?:种类|类型|品类|品种|类别)(?:都有|有|包括|分为)?(?:哪些|哪几种|什么)"
    r"|(?:有|分为|包括)(?:哪几种|什么类型|哪些种类|哪些品种)"
)
_ENUMERATION = re.compile(
    r"(?:种类|类型|品类|品种|类别|分为|包括|例如|比如|常见|通常有)"
    r"[^。！？\n、；]{0,24}、[^。！？\n、；]{1,16}、[^。！？\n、；]{1,16}"
)


def _listed_categories(query: str, title: str, text: str, keys: tuple[str, ...]) -> bool:
    """A category and its object need not be adjacent in the source's prose."""
    if not _CATEGORY_QUERY.search(query) or len(keys) < 2:
        return False
    nouns = [w for w in keys if w not in ("种类", "类型", "品类", "品种", "类别")]
    if not nouns or opposite(query, title + text):
        return False
    if not all(w in normalize(title + "\n" + text) for w in nouns):
        return False
    plan = zh_qualifiers._plan(query)
    if plan.negatives or plan.quantities or plan.wanted or plan.definition:
        return False
    # Never waive an unsegmented condition like a location or a material.
    if not all(word in "".join(keys) or word in title + text for word in plan.terms):
        return False
    return any(
        nouns[-1] in sentence and _ENUMERATION.search(sentence)
        for sentence in re.split(r"[。！？\n；]", text[:150])
    )


_DIFFERENCE = re.compile(r"区别|差别|对比|差异|有[什何啥]么?不同|怎么区分")
_CONNECT = re.compile(r"和|与|跟|及|、|vs\.?", re.I)


def _alternatives(query: str, keys: tuple[str, ...], context: str) -> tuple[str, str] | None:
    """Two named alternatives, not the last two words (often attributes)."""
    if not _DIFFERENCE.search(query):
        return None
    text = query.casefold().replace(" ", "")
    for left, right in zip(keys, keys[1:]):
        if left in right or right in left:
            continue
        gap = text.partition(left)[2].partition(right)
        if gap[1] and _CONNECT.fullmatch(gap[0]):
            return left, right
    # A compressed request can omit the separator. Confirm the boundary
    # in the source before separating adjacent noun phrases.
    for group in keys + tuple(a + b for a, b in zip(keys, keys[1:]) if a + b in text):
        if not 4 <= len(group) <= 10:
            continue
        for offset in range(2, len(group) - 1):
            left, right = group[:offset], group[offset:]
            if left in right or right in left:
                continue
            if any(left + sep + right in context for sep in ("、", "和", "与", "或", "，")):
                return left, right
    return None


def _paired_details(pair: tuple[str, str], excerpt: str) -> bool:
    """Require a descriptive clause for each term in the visible window."""
    left, right = pair
    seen = set()
    visible = excerpt[:150].casefold()
    # HTML tables / compact procedure lists may separate cells by only a space.
    labels = re.split(r"\s+(?=[一-鿿a-z0-9]{2,10}[:：])", visible)
    if len(labels) > 1 and all(
        any(re.match(re.escape(key) + r"[:：]\s*[^：:。？]{3,}", part) for part in labels)
        for key in pair
    ):
        return True
    for part in re.split(r"[，,。；;！\n…]+", visible):
        if "？" in part or "?" in part or (left in part) == (right in part):
            continue
        term = left if left in part else right
        if part.partition(term)[0].endswith(("接近", "类似", "好像", "例如", "比如", "仿佛")):
            continue
        other = part.replace(term, "").strip("：: 及和与或、")
        if 4 <= len(other) <= 54 and "、" not in other:
            seen.add(term)
    return len(seen) == 2 or _parallel_choices(pair, excerpt)


def _parallel_choices(pair: tuple[str, str], excerpt: str) -> bool:
    # A list can put each label after the condition: "...选 A；...选 B".
    if "；" not in excerpt and ";" not in excerpt:
        return False
    left, right = pair
    for line in re.split(r"[。！？\n]", excerpt[:150].casefold()):
        parts = re.split(r"[；;]", line)
        if len(parts) < 2:
            continue
        for a, b in ((left, right), (right, left)):
            for one, two in zip(parts, parts[1:]):
                if a not in one or b not in two or a in two:
                    continue
                prev = one.rpartition(a)[0].rstrip()
                nxt = two.rpartition(b)[0].rstrip()
                if (
                    len(prev) >= 4
                    and len(nxt) >= 4
                    and prev[-1] == nxt[-1]
                    and prev[-1] in "用选看挑配"
                ):
                    return True
    return False


def provides(query: str, title: str, preview: str, *, keys: tuple[str, ...] = ()) -> bool:
    """Require both subject coverage and a visible response to the stated intent."""
    text = preview[:150]
    if len(text) < 16 or _BAD.search(text) or not _ratio_visible(query, text):
        return False
    visible = normalize(title + "\n" + text)
    keys = keys or words(query)
    if not keys or not directed(query, visible):
        return False
    if _field_value(query, title, text):
        return True
    if _tool_list(query, title, text):
        return True
    if _listed_categories(query, title, text, keys):
        return True
    if any(phase in query for phase in ("开始", "停止", "结束")):
        from guanlan.web import zh_intent

        if zh_intent.trigger_clause(query, title, text) and conditions_met(query, title, text):
            return True
    if "还是" in query and _preference_proof(query, title, text):
        return True
    alternatives = _alternatives(query, keys, title + "\n" + text)
    if alternatives:
        if not all(t in normalize(text) for t in alternatives):
            return False
        compact = "".join(alternatives)
        if compact in keys:
            keys = tuple(k for k in keys if k != compact) + alternatives
    missing = [k for k in keys if not _covers(k, visible)]
    if missing and (
        len(missing) != 1
        or len(keys) < 2
        or not (_implicit_step(query, missing[0], text) or _completed(query, missing[0], text))
        or _WARNING.search(text)
        or opposite(query, visible)
    ):
        return False
    # A dictionary phrase may straddle the title and body ("object + season").
    # Never waive a negative, location/amount condition or a definition gate.
    if zh_qualifiers.adjustment(query, title, text) < 0:
        plan = zh_qualifiers._plan(query)
        if plan.negatives or plan.quantities or plan.wanted or plan.definition or len(keys) < 2:
            return False
    if (action := short_action(query)) and not _action_hit(action, text):
        return False
    if (obj := single_object(query)) and (obj not in text or not _ADVICE.search(text)):
        return False
    if (pair := _scoreline(query)) and not pair.search(text):
        return False
    if _missing_counts(query, visible):
        return False
    if frequency := zh_qualifiers.interval_action(query):
        return bool(_PERIOD.search(text)) and all(word in visible for word in frequency)
    if _CAPACITY.search(query):
        return capacity_matches(query, text)
    if (request := _COUNTER_REQUEST.search(query)) and not re.search(
        r"[0-9一二三四五六七八九十两百千]\s*" + request["counter"], text
    ):
        return False
    if not request and _AMOUNT.search(query):
        unit = measure_for(query)
        if unit in (_THERMAL_VALUE, _ANGLE_VALUE, _LIQUID):
            delta = unit is _THERMAL_VALUE and _difference(query)
            if not any(
                _unit_fit(unit, value, text, difference=delta) >= 0 for value in unit.finditer(text)
            ):
                return False
        elif not (_NUMBER.search(text) or (_YEARS.search(query) and _YEARS_VALUE.search(text))):
            return False
    if _REASON.search(query) and not _CAUSE.search(text):
        return False
    if _HOW.search(query) and not (_STEP.search(text) or _DO.search(text)):
        return False
    if _MEANING.search(query) and not any(_covers(k, normalize(text)) for k in keys):
        return False
    if alternatives:
        if _paired_details(alternatives, text):
            return True
        # A list and a generic recommendation do not explain the difference.
        if not re.search(
            r"相比|前者|后者|分别|比.{1,12}(?:更|少|多|高|低)|而|相反|不同在|区别在", text
        ):
            return False
    if zh_qualifiers.asks_definition(query) and not _COMPARE.search(query):
        from guanlan.web import zh_intent

        if not zh_intent.definition_pattern(keys[-1]).search(text):
            return False
    if pair and _POSITION.search(query):
        m = pair.search(text[:60])
        if m and re.search(
            r"(?:从|在|靠|到|^)[左右](?:边|侧|半|区|[一-鿿]{0,3}区)", text[m.end() : m.end() + 24]
        ):
            return True
    if _COMPARE.search(query) and all(k in normalize(text) for k in keys[-2:]):
        if (
            len(keys) > 1
            and len(
                re.findall(
                    r"(?:^|[。… ]+)[一-鿿a-zA-Z]{2,14}(?:（[^：]{1,34}）)?：",
                    text.replace(" 相关检索词：", " "),
                )
            )
            >= 2
        ):
            return True
    return _grade(query, text, first=text[:80]) >= 3.0


def explains_action(query: str, title: str, preview: str) -> bool:
    """An identifiable subject plus concrete instructions, without a verbatim action."""
    text = preview[:150]
    keys = words(query)
    if len(keys) < 2 or not _implicit_step(query, keys[-1], text):
        return False
    plan = zh_qualifiers._plan(query)
    return (
        not (plan.negatives or plan.wanted or plan.quantities or plan.definition)
        and any(w in normalize(title) for w in keys[:-1])
        and provides(query, title, text, keys=keys)
    )


def _importance(word: str) -> int:
    if word.isascii():
        return 3
    _, tag = zh_terms._entry(word)
    if tag.startswith("n"):
        return 3
    if not tag:
        return 2
    if tag.startswith(("v", "a", "l", "i")):
        return 1
    return 0


@lru_cache(maxsize=256)
def anchors(query: str) -> tuple[str, ...]:
    keys = words(query)
    # Unknown compounds are common in hobby names. Keep them ahead of common
    # nouns, but avoid treating the opening season or a verb as the subject.
    nouns = [w for w in keys if _importance(w) >= 2]
    if match := _instrument(normalize(query)):
        goals = [w for w in nouns if w in match["goal"]]
        tools = [w for w in nouns if w in match["tools"] and w not in goals]
        if goals and tools:
            return goals[-1], tools[-1]
    # In "if/when X, Y's Z ...", a room, appliance or season in the
    # premise is context, not a substitute for the named subject Y.
    parts = re.split(r"[，,。]", normalize(query), maxsplit=1)
    if len(parts) == 2 and re.search(
        r"^(?:如果|要是|当|[春夏秋冬][季天]|在家|家中|家里|室[内外]|天气|遇到)|(?:时候|期间|情况下|时)$",
        parts[0],
    ):
        head = parts[1].split("的", 1)[0]
        subjects = [
            k
            for k in nouns
            if k in head
            and k not in parts[0]
            and (
                zh_terms._entry(k)[1] in {"n", "nz"} or (len(k) >= 3 and not zh_terms._entry(k)[1])
            )
        ]
        # Retain the leading subject when it is a specific noun, not a
        # proposition or an introductory circumstance.
        specific = any(
            k in parts[0] and (len(k) >= 3 or 0 < zh_terms._entry(k)[0] < 300) for k in nouns
        )
        if subjects and not specific:
            core = subjects[-1] if "的" in parts[1] else subjects[0]
            nouns = [core, *[k for k in subjects if k != core]]
    return tuple((nouns or list(keys))[:2])


_COUNT = re.compile(
    r"(?<![零一二两三四五六七八九十百千万\d])([一二两三四五六七八九十]|[0-9]{1,4})\s*(张|个月|个|块|颗|支|只|件|米|天|人|克|层|杯|岁|次|圈|段|组|步|小时|分钟|秒|度|号|双|套|级|片|轮|份|本|种|遍|条|分|点|回合)"
)
_DIGITS = {w: str(i) for i, w in enumerate("零一二三四五六七八九十")}
_DIGITS["两"] = "2"
_LIMIT = re.compile(
    r"超过|不超过|大于|小于|至少|至多|以上|以下|起算|少于|多于|达到|不足|必须|允许|不得|不能|最多|最少"
)
_START_STEP = re.compile(r"^(?:第[一1]步|首先|[1一][、.）)]\s*[^0-9]|①|步骤[一1]|[（(][一1][）)])")
_OTHER_STEP = re.compile(
    r"^(?:第[二三四五六七八九2-9]步|[二三四五六七八九2-9][、.）)]\s*[^0-9]|[②-⑨])"
)
_WARNING = re.compile(r"常见(?:错误|误区)|错误示范|反面示范|错误动作|易犯错误")
_DO = re.compile(
    r"主要(?:运用|靠|用)|通过.{1,8}来|需要|使用|动作|握住|握紧|控制|保持|放松|"
    r"依次|重复|按住|点击|选择|向[前后左右上下内外]|逐渐|缓慢|靠.{1,7}[把将使]|"
    r"(?:手|脚|身体|两侧|重心|手腕|力度|角度)[向要先应不]|取出|放[入在置到]|切成|顺着|"
    r"尽量|不[要宜能]|必须|先[把将用放做从]|然后|再[把将用做在]|直到|即可|可以[把将用让]"
)
_LEADIN = re.compile(
    r"为(?:了)?(?:帮助|指导|引导|方便|便于|进一步)|现将|对.{2,18}(?:至关重要|十分重要)|"
    r"(?:关系到|涉及到).{1,15}(?:健康|安全|福祉)|发布.{0,20}(?:指南|提示)|"
    r"接下来|下面[我来为给就]|总结了|本[文篇期]|首先.{0,3}知道|众所周知|分享[一下给]|"
    r"众多|许多[人朋友]|大家都|不是很|还不[会懂]|[一很有许]多.{1,4}(?:会问|不懂|以为|问我)|"
    r"希望.{0,7}(?:帮助|大家|有用)|让我们|一起来看|今天[就来我]|带大家|经常有人|(?:你|您)知道"
)
_DIRECTIVE = re.compile(
    r"(?:必须|务必|注意|切勿|应当|建议|不可|不要|不宜|避免|应|请)(?:先|及时|再|仔细|认真|正确|尽量)?"
    r"(?:把|将|让|在|用|以|选|按|检|看|查|核|确|放|调|保|避|做|使|取|清|穿|固|带|留|戴|读|装|插|拧|控|从|向|关|开|等|停|超|直)"
    r"|(?:^|[。，：；\s])(?:一看|二看|三看|先看|第一步)"
)
_TECHNIQUE = re.compile(
    r"主要(?:靠|用|运用|是)|关键在|重点在|要点|只需|要领|需要注意|务必|控制|切忌|靠.{1,10}(?:手|力|带动)"
)
_TRAIN = re.compile(r"练习[：:]|训练[：:]")
_PREFIX = re.compile(
    r"^(?:前言|小结|目录|结语|注意事项|总结|参考资料|更多内容|相关阅读|以上就是|综上所述|至此|接上文)"
)
_DIRECTIONS = (
    ("正手", "反手"),
    ("左手", "右手"),
    ("单打", "双打"),
    ("单板", "双板"),
    ("室内", "室外"),
    ("上坡", "下坡"),
    ("夏天", "冬天"),
    ("夏季", "冬季"),
)


def _age_range(text: str) -> tuple[int, int] | None:
    """Recognise an explicit interval, a single age or adjacent ages like 三四岁."""
    match = _AGE_REQUEST.search(text)
    if not match:
        return None
    first, last = match.groups()
    digits = {**_DIGITS, "〇": "0"}

    def number(value: str) -> int | None:
        if value.isdigit():
            return int(value)
        if value in digits:
            return int(digits[value])
        if re.fullmatch(r"[一二两三四五六七八九]?十[一二三四五六七八九]?", value):
            tens, ones = value.split("十")
            return int(digits.get(tens, "1")) * 10 + int(digits.get(ones, "0"))
        return None

    if not last and len(first) == 2 and not first.isdigit() and "十" not in first:
        first, last = first[0], first[1]
    a, b = number(first), number(last or first)
    return (a, b) if a is not None and b is not None and a <= b else None


_MONTHS = re.compile(
    rf"(?<![〇零一二两三四五六七八九十\d])({_AGE_NUMBER})(?:\s*(?:个月)?\s*[～~至到－—-]\s*({_AGE_NUMBER}))?\s*(?:个月(?:大|龄)?|月龄)"
)
_CHILD = re.compile("小?宝宝|婴幼?儿|幼儿|亲子|儿童|孩子|小孩|小朋友|共读|月龄|个月大")
_YEAR_POINT = rf"(?:半岁|{_AGE_NUMBER}\s*周?岁(?:\s*(?:半(?!个?月)|零?{_AGE_NUMBER}\s*个月))?)"
_YEAR_SPAN = re.compile(
    rf"(?<![〇零一二两三四五六七八九十\d])({_YEAR_POINT})(?:\s*[～~至到－—-]\s*({_YEAR_POINT}))?"
)


def _point_months(value: str) -> int | None:
    if value == "半岁":
        return 6
    if not (years := _age_range(value)) or years[0] != years[1]:
        return None
    tail = value.partition("岁")[2].strip()
    if tail.endswith("个月"):
        months = _age_range(tail[:-2].removeprefix("零").strip() + "岁")
        if not months or months[0] != months[1] or months[0] >= 12:
            return None
        return years[0] * 12 + months[0]
    return years[0] * 12 + (6 if tail == "半" else 0)


def _age_months(text: str) -> tuple[int, int] | None:
    """Compare labelled ages in months. Callers distinguish age from duration."""
    # Read the whole age before looking for a standalone month count.
    # Otherwise 2岁3个月 is mistaken for 3 months, and a duration elsewhere
    # in a sentence can override the child's age.
    if (
        ("半岁" in text or ("岁" in text and ("半" in text or "个月" in text)))
        and (points := _YEAR_SPAN.search(text))
        and ("半" in points[0] or "个月" in points[0])
    ):
        start = _point_months(points[1])
        end = _point_months(points[2]) if points[2] else start
        if start is None or end is None or end < start:
            return None
        span = (start, end)
        suffix = text[points.end() :]
    elif year := _AGE_REQUEST.search(text):
        years = _age_range(year[0])
        if not years:
            return None
        span = (years[0] * 12, years[1] * 12)
        suffix = text[year.end() :]
    elif month := _MONTHS.search(text):
        span = _age_range(month[1] + ("～" + month[2] if month[2] else "") + "岁")
        suffix = text[month.end() :]
    else:
        return None
    if span and suffix.startswith(("以上", "起")):
        return span[0], 1200
    if span and suffix.startswith("以下"):
        return 0, span[1]
    return span


def _matches_age(query: str, heading: str) -> bool:
    if _CHILD.search(query) or _CHILD.search(heading):
        bracket, age = _age_months(heading), _age_months(query)
    else:
        bracket, age = _age_range(heading), _age_range(query)
    if not bracket or not age:
        return True
    return bracket[0] <= age[0] <= age[1] <= bracket[1]


_AGE_SUBJECT = re.compile(
    r"(?:年龄(?:段)?|月龄|(?:周?岁)?(?:婴(?:幼)?儿|幼儿|儿童|小孩|孩子|小?宝宝|小朋友))"
)


# Scores are ordered pairs, not countable quantities. Only use hyphens as
# score separators in a sporting context; elsewhere they may mean a range.
_SCORE_NUM = r"(?:\d{1,3}|[零一二两三四五六七八九十]{1,3})"
_SCORE_QUERY = re.compile(
    rf"(?<![\d.])({_SCORE_NUM})\s*(?:比|[:：\-])\s*({_SCORE_NUM})(?![\d.]|分钟|秒|小时|次|步|个|球|组|轮|拍|米|月|年|天|场)"
)
_SCORE_CONTEXT = re.compile(r"比分|发球|接发|[单双]打|球局|局点|赛点|抢七|暂停|换边|决胜局")


def _small_number(s: str) -> int:
    if s.isdigit():
        return int(s)
    if s in _DIGITS:
        return int(_DIGITS[s])
    if s.count("十") == 1:
        lead, tail = s.split("十")
        if len(lead) < 2 and len(tail) < 2:
            return int(_DIGITS.get(lead, "1")) * 10 + int(_DIGITS.get(tail, "0"))
    return -1


def _spell_score(n: int) -> str:
    digits = "零一二三四五六七八九"
    if 0 <= n < 10:
        return f"(?:{n}|{digits[n]})"
    if 10 <= n < 100:
        tens = "" if n < 20 else digits[n // 10]
        ones = digits[n % 10] if n % 10 else ""
        return f"(?:{n}|{tens}十{ones})"
    return str(n)


@lru_cache(maxsize=256)
def _scoreline(query: str) -> re.Pattern[str] | None:
    if _SCORE_CONTEXT.search(query) and (pair := _SCORE_QUERY.search(query)):
        a, b = (_small_number(s) for s in pair.groups())
        if min(a, b) >= 0:
            return re.compile(
                rf"(?<![\d一二三四五六七八九十]){_spell_score(a)}\s*(?:比|[:：—\-])\s*"
                rf"{_spell_score(b)}(?![\d一二三四五六七八九十])"
            )
    return None


def _counts(text: str) -> set[tuple[str, str]]:
    # In comparisons, 一点 is a degree modifier. Keep actual times, scores
    # and decimal quantities, including e.g. 下午一点 and 一点五.
    text = re.sub(
        r"(?<!正好)(?<=[深浅松紧粗细多少高低宽窄长短快慢轻重厚薄大小软硬冷热远近前后亮暗强弱好差])"
        r"一点儿?(?![钟半几零一二三四五六七八九十\d])|(?<=这)一分(?![钟半一二三四五六七八九十\d])",
        " ",
        text,
    )
    return {
        (_DIGITS.get(n, n), unit) for n, unit in _COUNT.findall(re.sub(r"哪一|每一", " ", text))
    }


def _missing_counts(query: str, text: str) -> set[tuple[str, str]]:
    missing = _counts(query) - _counts(text)
    if ("1", "次") in missing and zh_qualifiers.interval_action(query):
        missing.discard(("1", "次"))
    if (
        missing
        and _CHILD.search(query)
        and _age_months(query)
        and _age_months(text)
        and _matches_age(query, text)
    ):
        missing = {(n, u) for n, u in missing if u not in {"岁", "个月"}}
    elif missing and "岁" in query and "岁" in text:
        if _age_range(query) and _age_range(text) and _matches_age(query, text):
            missing = {(n, u) for n, u in missing if u != "岁"}
    return missing


def directed(query: str, visible: str) -> bool:
    """Explicit directions are mandatory when promoting step-by-step material."""
    return all(_covers(term, visible) for pair in _DIRECTIONS for term in pair if term in query)


@lru_cache(maxsize=256)
def _actions(query: str) -> tuple[str, ...]:
    # Short transitive verbs are frequently split off by segmentation. Keep
    # them in procedural scoring even when the nouns dominate the IDF score.
    return tuple(
        w
        for w in re.findall(
            r"(?:怎么|如何|怎样|[从在]哪[里儿])(?:样|才能|正确|来|再)?([一-鿿])", query
        )
        if w not in "好才也让能不的就用在从把给样将办拿"
    )


@lru_cache(maxsize=256)
def short_action(query: str) -> str:
    """A one-character instruction cannot appear in the bigram index."""
    match = re.search(
        r"(?:[从在]哪[里儿]|如何|怎么|怎样|用什么)([一-鿿])(?:好|呢|才好)?[?？ ]*$", query
    )
    if (
        match
        and zh_terms._entry(match[1])[1].startswith("v")
        and match[1] not in "做办弄用选是好行放"
    ):
        return match[1]
    return ""


_METHOD_LABELS = {
    "写": re.compile(r"(?:笔法|书写)(?:要领|步骤|方法)[：:]|起笔.{0,25}(?:顿|转|提|收笔|行笔)"),
    "玩": re.compile(
        r"(?:游戏(?:说明|玩法|方法|规则|过程|步骤|流程)?|活动(?:玩法|规则|过程|步骤)|胜利条件|回合流程)[：:]"
    ),
    "练": re.compile(r"(?:动作要领|动作分解|基本动作|训练方法|训练步骤)[：:]"),
    "装": re.compile(
        r"组装|装配|安装|(?:挂钩|卡扣|螺丝|夹具|接头|零件).{0,24}(?:挂|勾|扣|固定|拧|卡入|对准)"
    ),
    "读": re.compile(r"(?:发音|拼音|音标|注音)[：:]"),
}


# A drill may be written as a count sheet or a sequence of movements.
# A lone "拍" (a racquet, or a photo) or a list of prices is not an exercise.
_COUNTED_MOTION = re.compile(
    r"(?:第?\s*[0-9一二三四五六七八九十]{1,2}\s*(?:[-—~～至到]\s*[0-9一二三四五六七八九十]{1,2}\s*)?"
    r"(?:拍|小节|组|步|个八拍)\s*[:：、，,]|预备姿势[:：]|起始姿势[:：])"
)
_MOVEMENT = re.compile(
    r"(?:手[掌腕臂指背肘]|脚[跟尖掌踝步]|[左右双][手腿脚臂膝肩]|重心|膝盖|前臂|指[尖腹])"
)
_MOTION_VERB = re.compile(
    r"向[前后左右上下内外]|伸[直展出]|弯曲|下蹲|抬起|用力|屈[膝肘]|微屈|带动|发力|转动|按[住弦下]|拨[动弦]|交替|收回|外展|内收"
)


def _drill(text: str) -> bool:
    return bool(
        _COUNTED_MOTION.search(text) and _MOVEMENT.search(text) and _MOTION_VERB.search(text)
    )


def _action_hit(action: str, text: str) -> bool:
    return (
        action in text
        or (action in _METHOD_LABELS and bool(_METHOD_LABELS[action].search(text)))
        or (action == "练" and _drill(text))
    )


_MODIFIERS = ("大小", "长短", "左右", "高低", "内外", "前后", "深浅", "冷热", "粗细", "上下")
_LINK = r"(?:的|在|经常|总是|经常会|主动|突然|反复|会|一直|正在|刚|先|还|不小心){0,3}"


@lru_cache(maxsize=256)
def _relations(query: str) -> tuple[tuple[re.Pattern[str], ...], tuple[tuple[str, str], ...]]:
    """Keep subject/verb pairs and bound modifiers that segmentation loses.

    For instance a page can describe both a guest inviting the host and
    the host inviting a guest. A shared verb is insufficient to choose a
    passage. Only adjacent words in the question create such a relation.
    """
    core = subject_text(normalize(query))
    tokens = zh_phrases.segment(core)
    pairs = []
    for a, b in zip(tokens, tokens[1:]):
        if (
            a + b in core
            and zh_terms._entry(a)[1].startswith("n")
            and zh_terms._entry(b)[1].startswith("v")
        ):
            pairs.append(re.compile(re.escape(a) + _LINK + re.escape(b)))
    bound = []
    for word in tokens:
        if len(word) < 2 or not zh_terms._entry(word)[1].startswith("n"):
            continue
        i = core.find(word)
        if i <= 0:
            continue
        mod = core[i - 1]
        if any(t.endswith(mod) and len(t) > 1 for t in tokens):
            continue
        for pair in _MODIFIERS:
            if mod in pair:
                bound.append((mod + word, pair.replace(mod, "") + word))
    return tuple(pairs), tuple(bound)


@lru_cache(maxsize=256)
def _compounds(query: str) -> tuple[str, ...]:
    """Terms touching in the question convey more than isolated bigrams."""
    keys = words(query)
    return tuple(a + b for a, b in zip(keys, keys[1:]) if a + b in normalize(query))


_POSITION = re.compile(r"哪一?[边侧]|左[边侧面]?还是右|右[边侧面]?还是左")
_COORDINATE = re.compile(
    r"(?<![上以往])(?:左|右)(?:边|侧|方|面|手|半|下|上|前|后|脚|端|移|转|[，。 ])|(?:往|从|靠|向|偏)(?:左|右)"
)
_PARITY = re.compile(r"单数|双数|奇数|偶数")
_PARITY_GROUPS = (("单数", "奇数"), ("双数", "偶数"))


def _relation_score(query: str, lead: str) -> float:
    pairs, bound = _relations(query)
    score = sum(20 if p.search(lead[:85]) else 0 for p in pairs)
    for wanted, other in bound:
        if wanted in lead[:85]:
            score += 10
        elif other in lead[:85]:
            score -= 14
    for pair in _DIRECTIONS:
        if any(t in query and t in lead[:42] for t in pair):
            score += 9
    if _POSITION.search(query):
        score += 10 if _COORDINATE.search(lead[:105]) else -4
        if _PARITY.search(query):
            for pair in _PARITY_GROUPS:
                if any(t in query for t in pair) and any(t in lead[:105] for t in pair):
                    score += 9
    return min(30.0, score)


def opposite(query: str, visible: str) -> bool:
    """Don't substitute the opposite technique for a requested one."""
    return any(
        a in query and b not in query and b in visible and a not in visible
        for pair in _DIRECTIONS
        for a, b in (pair, pair[::-1])
    )


@lru_cache(maxsize=256)
def detail(query: str, anchor: str) -> frozenset[str]:
    # Crossing a word boundary often invents another Chinese noun.
    return frozenset(
        t for w in words(query) if w != anchor for t in grams(w) if not _WEAK.fullmatch(t)
    ) - grams(anchor)


_OBJECT_SPLIT = re.compile(
    r"哪些|哪种|什么样的|怎么|如何|怎样|为什么|为何|用什么|要不要|能不能|需要|可以|适合|里的|说的|叫做|指的是|的"
)
_DIMENSION = re.compile(
    r"几.+|哪.+|什么.+|方式|时候|时间|地方|注意事项|材料|好处|年龄|味道|要求|条件|方法|含义|原因|技巧|效果|用途|长度|宽度|高度|尺寸|大小|数量|颜色|区别|位置|步骤|过程|顺序|方向|问题|说法"
)


@lru_cache(maxsize=256)
def object_terms(query: str) -> frozenset[str]:
    """Distinguish the noun being asked about from a multiword subject.

    A long category name easily satisfies several adjacent postings by
    itself. Don't treat verbs or dimensions as mandatory literal evidence:
    a useful answer can express an action by describing its steps.
    """
    core = normalize(query)
    keys = words(query)
    if len(keys) < 2:
        return frozenset()
    for m in _OBJECT_SPLIT.finditer(core):
        prefix, suffix = core[: m.start()], core[m.end() :]
        if len(suffix) < 2 or not any(k in prefix for k in keys):
            continue
        if m[0] not in ("哪些", "哪种") and not any(
            left + right in prefix for left, right in zip(keys, keys[1:])
        ):
            continue
        terms = frozenset(
            t
            for k in keys
            if 2 <= len(k) <= 7
            and k in suffix
            and k not in prefix
            and not _WEAK.fullmatch(k)
            and not _DIMENSION.fullmatch(k)
            and (zh_terms._entry(k)[1] == "n" or re.fullmatch(r"[a-z]+[0-9][a-z0-9]*", k))
            for t in grams(k)
            if t not in prefix
        )
        if terms:
            return terms
    return frozenset()


@lru_cache(maxsize=256)
def _leading_object(query: str) -> frozenset[str]:
    """Preserve an opening name in 'name + tool' or 'name + category'.

    Recognizers often leave a previously unseen name untagged. A material,
    temperature or category after it does not establish the same subject.
    Exempt contextual clauses, quantities and verb-led phrases.
    """
    names = anchors(query)
    if len(names) < 2 or _CONTEXT.search(query):
        return frozenset()
    name = names[0]
    text = normalize(query)
    if not text.startswith(name) or not re.fullmatch("[一-鿿]{3,}", name):
        return frozenset()
    if re.match(
        r"^(?:[一二三四五六七八九十两几多][个件只台根条种位次]|[穿买带用拿养做有把想])", name
    ):
        return frozenset()
    if not text.startswith((names[1], "用", "配", "拿", "能不能", "可以", "需不需要"), len(name)):
        return frozenset()
    return frozenset(grams(name))


def subject_visible(query: str, hits: set[str], heading: str) -> bool:
    """Check a named subject independently of a high-scoring action or comparison."""
    opening = _leading_object(query)
    if not opening:
        return True
    if opening.isdisjoint(hits):
        return False
    name, category = anchors(query)[:2]
    if name in heading or category in heading or not normalize(query).startswith(name + category):
        return True
    # A passing reference to a different game/product in a broad article
    # cannot answer a longer question about one of its particular rules.
    extra = terms(query) - grams(name + category)
    return len(extra) < 2 or not extra.isdisjoint(hits)


def relevant(query: str, present: set[str] | frozenset[str], *, heading: str = "") -> bool:
    """Reject generic overlap and an attribute shared with a different subject."""
    if not present:
        return False
    objects = object_terms(query)
    if objects and not objects & present and not any(t in heading for t in objects):
        return False
    names = anchors(query)
    if not names:
        return len(present) >= 2

    def covered(w: str) -> bool:
        if (
            "岁" in heading
            and _AGE_SUBJECT.fullmatch(w)
            and _age_range(heading)
            and (w.startswith("年龄") or (_age_range(query) and _matches_age(query, heading)))
        ):
            return True
        if w in heading:
            return True
        parts = grams(w)
        if not parts:
            return False
        return len(present & parts) >= max(
            1, min(3, len(parts)) if _importance(w) == 3 else min(2, len(parts))
        )

    primary = names[0]
    if covered(primary):
        # A one-word category cannot establish that a different object or
        # action in the same domain is relevant.
        target = detail(query, primary)
        if target and not target & present:
            return False
        return True
    if len(names) < 2 or not covered(names[1]):
        return False
    if opening := _leading_object(query):
        if not opening & present and not any(part in heading for part in opening):
            return False
    # When someone teaches an actor to manipulate an object, an article
    # about the same action with a different actor is not useful.
    if re.search(
        r"(?:教(?:会)?|让|帮(?:助)?|训练|指导)\s*" + re.escape(primary) + r"(?:把|将|学|去|做)",
        normalize(query),
    ):
        return False
    # Compounds often split incorrectly, or have a leading context clause.
    # Require independent evidence for content beyond the second word.
    return bool(
        (present & detail(query, names[1]))
        and len(present) >= 3
        and (
            len(primary) > 3
            or _importance(primary) <= 2
            or (len(words(query)) >= 4 and _CONTEXT.search(query))
        )
    )


def _starts(body: str) -> list[int]:
    starts = [0]
    for stop in _BOUNDARY.finditer(body):
        if stop.start() - starts[-1] > 104:
            starts.extend(m.end() for m in _CLAUSE.finditer(body, starts[-1], stop.start()))
        starts.append(stop.end())
    if len(body) - starts[-1] > 104:
        starts.extend(m.end() for m in _CLAUSE.finditer(body, starts[-1]))
    return starts


def _with_heading(body: str, pos: int, query_terms: set[str]) -> int:
    """Keep a condition in the immediately preceding heading with its list."""
    if not pos or "\n" not in body[max(0, pos - 3) : pos]:
        return pos
    end = pos
    while end and end > pos - 4 and body[end - 1].isspace():
        end -= 1
    start = body.rfind("\n", max(0, end - 36), end) + 1
    if end - start > 32:
        return pos
    previous = body[start:end].strip()
    if not previous or _BAD.search(previous) or re.search(r"[，。；！…]|[.]\s*$", previous):
        return pos
    here = normalize(body[pos : pos + 80])
    previous = normalize(previous)
    if not any(t in previous and t not in here for t in query_terms):
        return pos
    if re.match(r"^(?:[0-9一二三四五六七八九十]+[.、）)]|[（(]1[)）]|①|[-*•])", here):
        return start
    return pos


_CHOOSING = re.compile(
    r"(?:选购|挑选|选取|选用|选择|怎么选|怎样选|如何选|选哪|哪种|买哪|买什么|挑什么|"
    r"(?:如何|怎么|怎样)(?:为|给|帮|替).{1,14}[选挑买])"
)
_CRITERION = re.compile(
    r"应(?:当|该)?(?:尽量|优先|尽可能)?[选挑买]|[选挑买](?:择|选|购|用)?[^。？！?]{0,15}(?:时|注意|宜|建议|最好|尽量|可以|考虑|关键)|"
    r"(?:避免|不宜|优先|最好|尽量|建议|可以|可|不要|宜)(?:先)?(?:选|挑|买)|更适合"
)
_BODY_TIP = re.compile(
    r"建议|可以|最好|应(?:当|该)|可[将把用先在]|(?:要|需)注意|选择|避免|尽量|不宜|不妨|首先"
)
_EDITORIAL = re.compile(
    r"(?:今天|这一期|下面|接下来|本[节期文]|小编|咱们).{0,14}(?:跟大家|给大家|我们|大家).{0,8}(?:讲|聊|分享|来看看|介绍|看看)|"
    r"大家(?:知道|了解).{0,15}(?:怎么|如何|什么|哪些).{0,14}[吗？?]|(?:^|\s)名称[：:].{1,35}\s(?:艺术家|作者|出处)[：:]|"
    r"(?:本[次节期课]|这[次节课]|今天|课程|主要).{0,20}?(?:分[为成]|有|包含|包括)[一二三四五六七八九十\d]{1,2}(?:大?[块节堂个项])?(?:内容|部分|章节|主题)|"
    r"欢迎(?:大家|各位)?(?:来)?(?:阅读|尝试|参考|收藏|借鉴|分享)|以下是.{0,10}(?:整理|收集)|"
    r"下面.{0,10}(?:一起|小编).{0,7}(?:了解|学习|介绍|来看)|希望(?:能)?对大家有所帮助"
)
_PROMO = re.compile(
    r"本[文篇期].{0,12}(?:介绍|讲解|分享)|请[看听]|下面.{0,12}(?:介绍|推荐|带来|一起.{0,4}了解)|本文目录|接下来.{0,8}一起|书单|内容简介|版权声明"
)


def _grade(query: str, visible: str, *, first: str) -> float:
    score = min(2.0, len(visible) / 65)
    if _BAD.search(visible):
        return -25.0
    if _PREFIX.match(first) or (
        not re.search("收尾|最后|注意|禁忌", query)
        and re.search("大功告成|注意事项|不良后果|常见误区|注意什么", first)
    ):
        score -= 5
    if not re.search("错误|误区|错在哪|不对", query):
        if _WARNING.search(first):
            score -= 12
        score -= min(12, 5 * len(_WARNING.findall(visible)))
    if _TRAIN.search(first) and not re.search("训练|练习|怎么练", query):
        score -= 3
    if _QUESTION_END.search(first):
        score -= 4 if len(first) > 18 else 1
    if _MEANING.search(query):
        score += 4 * bool(_DEF.search(visible)) + 3 * bool(_DEF.search(first))
        # Give the subject's own heading or definition precedence over a
        # neighbouring definition that merely mentions it at the end.
        if keys := words(query):
            name = keys[-1]
            if zh_qualifiers.asks_definition(query):
                from guanlan.web import zh_intent

                score += 14 if zh_intent.definition_pattern(name).search(visible) else -3
            sentence = normalize(first).strip(" 《【（）】》“”‘’：:、()")
            if sentence == name:
                score += 12
            elif sentence.startswith(name) and re.match(
                r"^[”’）】》 ]*[:：](?![？?])\s*\S", sentence[len(name) :]
            ):
                # A labelled entry is stronger than an introductory list of terms.
                score += 18
            elif name in sentence:
                score += 4
                tail = sentence.partition(name)[2].lstrip("”）:， ")
                if _DEF.match(tail) or tail.startswith(("是", "指", "即", "跟", "又名", "也叫")):
                    score += 6
            elif name in normalize(visible):
                score -= 5
    if _AMOUNT.search(query):
        score += min(5, 2.5 * len(_NUMBER.findall(visible))) + 3 * bool(_NUMBER.search(first))
    if _REASON.search(query):
        score += 4 * bool(_CAUSE.search(visible)) + 2 * bool(_CAUSE.search(first))
    if "怎么办" in query or "如何处理" in query or "怎么解决" in query:
        if re.search(
            r"可以先|要(?:学会|及时|先|注意)|应当|应该|先(?:将|把|用)|改用|换成|尝试|建议|避免|尽量|切忌|不妨",
            visible[:95],
        ):
            score += 6
    if obj := single_object(query):
        # Prefer the recommendation adjacent to the actual object. General
        # talk about the subject can contain incidental mentions of it.
        if obj not in visible:
            return -25.0
        score += min(8, 3 * visible[:105].count(obj)) + 5 * (obj in first)
        for clause in _BOUNDARY.split(visible[:117]):
            if obj in clause and _ADVICE.search(clause):
                score += 12 + 6 * (clause in first and len(clause) > 8)
                break
    if _CHOOSING.search(query):
        if _CRITERION.search(visible[:94]):
            score += 14 + 4 * bool(_CRITERION.search(first))
        if _QUESTION_END.search(first) and not _BODY_TIP.search(visible[:120]):
            score -= 7
    if _HOW.search(query) and _PROMO.search(visible[:115]) and not _BODY_TIP.search(first):
        score -= 11
    if _COMPARE.search(query):
        score += min(5, 2 * len(_SIDE.findall(visible)))
    if _HOW.search(query):
        for action in _actions(query):
            score += min(6, visible.count(action) * 2.5) + 2.5 * (action in first)
        score += min(6, len(_STEP.findall(visible)) * 1.25) + 2 * bool(_STEP.search(first))
        if not re.search("最后|收尾|之后|接着|下一步|第.{1,3}步", query):
            if _START_STEP.match(first):
                score += (
                    -3
                    if re.search("作用|含义|是什么|概述|介绍|简介|定义|分类|原理|特点", first)
                    else 4
                )
            if _OTHER_STEP.match(first):
                score += 1.5 if _DO.search(visible[:75]) else -2
        score += min(8, 2.1 * len(set(_DO.findall(visible[:110]))))
        score += min(8, 3.5 * len(_TECHNIQUE.findall(visible[:105])))
        # A concrete recommendation close to the start is better evidence
        # than the subject repeated in a notice announcing the guide.
        score += 6 * bool(_DIRECTIVE.search(visible[:65]))
        score -= 9 * bool(_LEADIN.search(first))
        score -= 3 * bool(_LEADIN.search(visible[:65]))
        if not _STEP.search(visible) and _QUESTION_END.search(visible):
            score -= 4
    return score


# A number governed by an action is a condition, not an answer. Distinguish
# it from a model name, a section number and other figures on the same page.
_EVENT_GROUPS = (
    r"(?:[掷抛摇投](?:出|了|到|中)|点数(?:为|是)|总和(?:为|是))",
    r"(?:[抽抓翻摸拿发](?:出|到|了))",
    r"(?:达(?:到)?|累计|累积|满|合计|凑齐|积到|得到)",
    r"(?:升至|升到|升高到|加热到|加热至)",
    r"(?:降至|降到|降低到|冷却至|冷却到)",
)
_EVENT = re.compile(
    "(?P<verb>" + "|".join(_EVENT_GROUPS) + r")[『「“ ]*(?P<num>[0-9]{1,4})(?![\da-zA-Z.])"
)
_DIMENSION_LABEL = (
    r"(?:长度|宽度|高度|厚度|深度|距离|间距|尺寸|口径|直径|周长|半径|"
    r"水深|水位|体长|全长|身高|株高|层高|座高|肩宽|胸围|腰围|脚长|行距|株距)"
)
_NUM_LABEL = re.compile(
    r"温度|湿度|时长|水温|速度|重量|间隔|周期|频率|浓度|比例|用量|时间|" + _DIMENSION_LABEL
)
# A phase-specific value must not answer a different phase. Only inspect
# the local label, not a mention elsewhere in a narrative or list.
_STAGE = re.compile(
    r"(预热|烘烤|烘焙|冷冻|冷藏|解冻|醒发|发酵|冲泡|烹调|浸泡|焖蒸|闷蒸|"
    r"清洗|消毒|储存|存放|晾晒|保存|运输|工作|充电|放电|"
    r"育苗|催芽|发芽|生长|开花|休眠|越冬|冬眠|繁殖|育雏|孵化|饲养|喂食|喂养|"
    r"训练|热身|冷身|比赛|试用|使用|安装|拆卸|制动|起飞|降落)"
    r"(?:过程|阶段|时|期)?(?:适宜|最适|的|所需|环境)?"
    r"(?=温度|湿度|时长|水温|速度|高度|距离|重量|尺寸|间隔|周期|频率|浓度|比例|用量|时间)"
)


@lru_cache(maxsize=512)
def _event_number(q: str) -> re.Pattern[str] | None:
    if not any(ch.isdigit() for ch in q):
        return None
    event = _EVENT.search(q)
    if not event:
        return None
    pattern = next(v for v in _EVENT_GROUPS if re.fullmatch(v, event["verb"]))
    return re.compile(pattern + r"[『「“ ]*" + event["num"] + r"(?![\da-zA-Z.])")


_SWITCH = re.compile(
    r"(?:不妨|可以|再|也可|还可|建议)(?:试试|尝试|换用|试|换成|考虑|改用)(?!着)|"
    r"(?:另外一?|另一|换一)[个种款只型号]|对比之下|相比之下"
)


def _label_binding(
    query: str,
    keys: tuple[str, ...],
    header: str,
    lead: str,
    first: str,
) -> float:
    """A number under its own subheading beats one in a digression."""
    sentences = _BOUNDARY.split(lead)
    last = sentences[-1]
    labels = _NUM_LABEL.findall(query)
    if axis := measurement_tail(query):
        labels.append(axis[1])
    points = 0.0
    # A document may state several measurements with the same unit.
    # Associate each value with the closest preceding dimension, even
    # when the subject is already given by the page title.
    local = _NUM_LABEL.findall(last)
    if labels and local:
        if local[-1] in labels:
            points += 15
        elif any(re.fullmatch(_DIMENSION_LABEL, w) for w in labels) and re.fullmatch(
            _DIMENSION_LABEL, local[-1]
        ):
            points -= 24
    if len(sentences) == 2 and 2 <= len(first) <= 25 and len(last) <= 54:
        if any(label in first for label in labels) and re.match(r"^[^。；]{1,25}[？?\n]", lead):
            points += 14
    # A named item in a preceding sentence need not govern the number
    # that follows. Give credit only in the local clause.
    names = [k for k in keys if len(k) >= 3 and k in header and not _NUM_LABEL.search(k)]
    if names:
        if any(name in last for name in names):
            points += 10
        elif _SWITCH.search(last):
            points -= 20
    return points


def _different_stage(query: str, local: str) -> bool:
    if not _NUM_LABEL.search(local):
        return False
    phases = {m[1] for m in _STAGE.finditer(local)}
    return bool(phases and not any(t in query for t in phases))


# Answer types distinguish dimensions in a guide full of unrelated numbers.
# The query gives us a kind of evidence to look for, never a value to inject.
_VALUE_END = r"[\d零〇一二两三四五六七八九十百千万半]\s*"
# A qualitative question calls for a grade, comparison or tactile cue.
# Isolated characters (e.g. “细” in “仔细”) are not evidence of a grade.
_SCALES = tuple(
    (
        re.compile(rf"多[{pair}]|{pair}|{pair[::-1]}|[{pair}](?:一点)?还是[{pair}]"),
        re.compile(
            rf"(?:适中|中等|较|偏|略|稍|极|很|过|宜|选用?|使用|用|要|不能太|尽量)[{pair}]"
            rf"|(?:{pair}|{pair[::-1]})(?:要|宜|以|应|程度|适中|相当|均匀|一致)"
            rf"|[{pair}](?:一点|一些|为宜|些|到|的|如)"
        ),
    )
    for pair in ("粗细", "软硬", "松紧", "稀稠", "干湿", "厚薄", "浓淡", "疏密")
)


_YEARS_VALUE = re.compile(_VALUE_END + r"(?:" + _YEAR_UNIT + r")")
# A one-character verb in a question may not share a single bigram with
# the value. Use positive descriptions, never topic words on their own.
_VALUE_FIELDS = (
    (
        re.compile(r"(?:吃|喂|喂食)(?:什么|啥|哪些)(?:食物|饲料|饵料)?(?:为主|好|合适)?[呢?？ ]*$"),
        re.compile(
            r"以[^，。；？\n]{1,22}为(?:主)?食|"
            r"(?:主食|食物|食性|饮食|饲料|活饵|饵料)(?:部分|方面)?"
            r"(?:主要|一般|通常)?(?:可(?:以)?选[择用]?|包括|以|有|是|为|[：:])\s*(?!什么|哪些|否|无|没有|不是|了)[一-鿿]{2}|"
            r"(?:主要|平时|通常|喜欢)(?:吃|取食)[一-鿿]{2}"
        ),
    ),
    (
        re.compile(r"穿(?:什么|啥)(?:衣服|服装|衣裤)?(?:好|合适)?[呢?？ ]*$"),
        re.compile(
            r"(?:穿着?|着装(?:建议)?[：:]|服装(?:建议)?[：:])[^。；？?]{0,18}"
            r"(?:衣|裤|鞋|服|裙|袜|外套|背心|短袖|长袖)"
        ),
    ),
    (
        re.compile(r"寿命|活(?:多久|几年|多少年|到几岁)"),
        re.compile(
            r"(?:寿命|长寿|能活|可活|可以活)[^。，；\n]{0,14}"
            + _VALUE_END + r"(?:多|余|周)?(?:岁|年)"
        ),
    ),
)


@lru_cache(maxsize=512)
def _property_pattern(query: str) -> re.Pattern[str] | None:
    for ask, cue in _VALUE_FIELDS:
        if match := ask.search(query):
            prefix = query[max(0, match.start() - 5) : match.start()]
            if not re.search(r"不(?:可[以能]?|适合|能|该|宜|要|可以再)?$|别$|忌$|禁[止忌]?$", prefix):
                return cue
    return None


_INCLINATION = re.compile(r"角度|夹角|坡度|倾角|仰角|俯角|(?:转角|旋转).{0,3}(?:多少|几)度")
_THERMAL = re.compile(r"温度|水温|气温|室温|体温|摄氏")
_WATER_AMOUNT = re.compile(
    r"(?:多少|几(?:毫?升|克|公斤|斤))(?:的)?[冷热清温开冰盐]?水(?![温果平费压位深分杯桶瓶壶])|(?:加|注|用|需|浇)水量"
)
_LIQUID = re.compile(
    _VALUE_END + r"(?:毫升|公升|升|ml|l|千克|公斤|克|斤|kg|g|倍|杯|勺|碗|桶)(?![a-z])", re.I
)
_TOLERANCE = re.compile(r"误差|温差|精度|偏差|温降|温升|公差|相差|差值|涨幅|降幅|波动")
_CHANGE = re.compile(
    r"(?:升高|提高|降低|下降|上升|下调|上调|调高|调低|增加|减小|减少|相差|高出|低了|高了|降了|升了)(?![至到])"
)
_ANGLE_VALUE = re.compile(_VALUE_END + r"(?:度|°(?![CF]))", re.I)
_THERMAL_VALUE = re.compile(_VALUE_END + r"(?:℃|°C|度|摄氏度|°(?![a-z]))", re.I)


def _unit_fit(unit: re.Pattern[str], match: re.Match[str], text: str, *, difference: bool) -> int:
    """Resolve the role of a local quantity, without inferring a missing value."""
    before = text[max(0, match.start() - 26) : match.start()]
    clause = re.split(r"[。！？；\n，,]", before)[-1]
    after = text[match.end() : match.end() + 6]
    if unit is _LIQUID:
        if re.match(r"\s*(?:的)?[冷热清温开冰盐]?水", after):
            return 22
        if re.search(r"水量|[加注用倒浇兑]入?[冷热清温开冰盐]?水|水[为约是]", clause):
            return 16
        if re.match(r"\s*(?:的)?(?:容量|体积|容积)", after):
            return -32
        # A bare mass is not a water quantity without a water label.
        if re.search(r"(?:克|斤|g)$", match[0], re.I) and "水" not in clause:
            return -32
        return 0
    if unit is _ANGLE_VALUE:
        return -45 if _THERMAL.search(clause) else 14 * bool(_INCLINATION.search(clause))
    if unit is _THERMAL_VALUE:
        if _INCLINATION.search(clause) and not _THERMAL.search(clause):
            return -45
        relative = bool(
            _TOLERANCE.search(clause) or _CHANGE.search(clause) or re.search(r"±\s*[\d.]*$", clause)
        )
        if relative != difference:
            return -54
        return 16 * relative
    return 0


def _measure(intent: str, units: str) -> tuple[re.Pattern[str], re.Pattern[str]]:
    return re.compile(intent, re.I), re.compile(_VALUE_END + r"(?:" + units + r")(?![a-z])", re.I)


_SI_MEASURES = (
    _measure(r"电压|伏特|多少伏", r"毫?伏(?:特)?|[mk]?v"),
    _measure(r"电流|安培|多少安", r"毫?安(?:培)?|[mμ]?a"),
    _measure(r"电阻|多少欧", r"千?欧(?:姆)?|[km]?Ω"),
    _measure(r"功率|多少瓦", r"[千毫]?瓦(?:特)?|[mk]?w"),
    _measure(r"频率.{0,6}(?:赫兹|hz)|主频|多少赫", r"[千兆吉]?赫(?:兹)?|[kmg]?hz"),
    _measure(r"转速|每分钟多少转", r"转|rpm|r/min"),
    _measure(
        r"扭矩|力矩|扭力|多少牛(?:顿)?米",
        r"牛(?:顿)?[· .]?米|n[· .]?m|kgf?[· .]?c?m|磅[· .]?英尺",
    ),
    _measure(r"压强|气压|胎压", r"[千兆]?帕(?:斯卡)?|[mk]?pa|psi|巴|bar"),
    _measure(r"电池容量", r"毫?安时|[m]?ah|wh|瓦时"),
)

_QUANTIFIED = re.compile(
    r"^(?:正常|通常|一般|大约|标准|额定|应该|需要|大概|合适|为|值|设|调|是|要|有|用){0,5}(?:多少|几)"
)


@lru_cache(maxsize=256)
def _electrical_or_mechanical(query: str) -> re.Pattern[str] | None:
    if "多少" in query or "几" in query:
        for label, unit in _SI_MEASURES:
            for key in label.finditer(query):
                if "多少" in key[0] or _QUANTIFIED.match(query[key.end() :]):
                    return unit
    return None


def wrong_dimension(query: str, passage: str) -> bool:
    """A dimension explicitly requested in a specification must be present."""
    expected = _electrical_or_mechanical(query)
    return bool(expected and not expected.search(passage[:150]))


_MEASURES = (
    # Avoid treating a date in a byline as a measured interval.
    _measure(_YEARS.pattern, _YEAR_UNIT),
    _measure(
        r"多长时间|多久|几分钟|几小时|多少(?:时|秒|分钟)|几(?:个?月|周|天)|时长",
        r"秒|分钟?|小时|天|个月|周|[hs]",
    ),
    _measure(
        r"多大(?:的)?(?:孩子|宝宝|小孩|儿童|婴儿|幼儿)|几岁|多大年龄|月龄", r"岁|周岁|个月|月龄"
    ),
    _measure(r"多重|重量|多少(?:千?克|公斤|斤)|几克", r"克|千克|公斤|斤|kg|g"),
    _measure(
        r"多少分(?!钟|钟头|米|贝|之一)|几分(?:结束|获胜|赢|封顶)|得分|积分", r"分(?!钟|米|贝)"
    ),
    _measure(r"湿度|浓度|百分比", r"[%％]"),
    (_INCLINATION, _ANGLE_VALUE),
    (_WATER_AMOUNT, _LIQUID),
    (re.compile(r"温度|水温|摄氏|[气室体]温.{0,5}(?:多少|多高|几度)"), _THERMAL_VALUE),
    _measure(r"几度|多少度", r"℃|°[Cc]|度|摄氏度"),
    _measure(r"几毫升|多少(?:升|毫升)|容量", r"毫升|升|ml|l"),
    _measure(
        r"多[长高宽厚深远]|多大|几寸|多少(?:厘米|毫米|米|公分)|" + _DIMENSION_LABEL,
        r"(?:平方|立方)?(?:米|毫米|厘米|公分|公里|英?寸)|[cmk]?m[²³]?|码|号",
    ),
)


_TAIL_DIMENSION = re.compile(
    r"(?<=..)(?:一般|通常)?(?:需要|应该|应当|要|能)?(?:最(?P<limit>[长宽厚高深重]))?"
    r"有?多(?P<axis>[长宽厚高深重])(?:才?合适|左右)?[呢？? ]*$"
)
_OTHER_SCALE = re.compile(
    r"(?:[率度价额薪分级浓]|气温|体温|水温|成本|收入|海拔|血压|水平|风险|声音|音量|要求)$"
)
# A width or height needs a linear unit. The broader "多大" matcher also
# accepts areas, capacity and clothing sizes, which are ambiguous here.
_LINEAR = re.compile(
    _VALUE_END
    + r"(?:毫米|厘米|公分|千米|公里|米|英?寸|[cmk]?m)"
    r"(?![a-z0-9²³]|\s*(?:[/／^]|每秒|每小时|[平立]方))",
    re.I,
)


@lru_cache(maxsize=512)
def measurement_tail(query: str) -> tuple[str, str] | None:
    """Separate a physical measure from the preceding name in a short question."""
    if "多" not in query or not (match := _TAIL_DIMENSION.search(query)):
        return None
    axis = match["axis"]
    if match["limit"] and match["limit"] != axis:
        return None
    subject = query[: match.start()].rstrip(" 的")
    label = "重量" if axis == "重" else axis + "度"
    if axis == "高" and not subject.endswith(label) and _OTHER_SCALE.search(subject):
        return None
    return subject, label


def measurement_shown(query: str, heading: str, text: str) -> bool:
    """Bind a measurement to its closest label, not just a number in the article."""
    tail = measurement_tail(query)
    if not tail:
        return False
    label = tail[1]
    unit = measure_for("多重") if label == "重量" else _LINEAR
    if unit is None:
        return False
    for number in unit.finditer(text):
        before = text[: number.start()]
        bare = re.search(r"([长宽厚高深重])(?:为|约|达|不超过|最多)?\s*[\d.]*$", before)
        if bare:
            if bare[1] == label[0]:
                return True
            continue
        labels = _NUM_LABEL.findall(before)
        if labels:
            if label == labels[-1] or label[0] == labels[-1][-1]:
                return True
        elif label in heading:
            return True
    return False


@lru_cache(maxsize=512)
def measure_for(query: str) -> re.Pattern[str] | None:
    return _electrical_or_mechanical(query) or next(
        (answer for intent, answer in _MEASURES if intent.search(query)), None
    )


def _difference(query: str) -> bool:
    return bool(_TOLERANCE.search(query) or _CHANGE.search(query))


_NAMED_ROW = re.compile(
    r"(?m)^(?P<family>\d{1,2}[、.．]\s*|[一-鿿]{2,5}[：:])"
    r"(?P<name>[一-鿿]{2,12})(?=[（(、\n：:])"
)


_LIST_ITEM = re.compile(
    r"^([一-鿿A-Za-z0-9·_-]{2,14})(?:（[^，。：\n]{2,34}）)?：.{8,134}[。！）]$"
)


_ANALOGY = re.compile(
    r"(?:类似于?|仿照|参照|好比|如同|借鉴了?|模仿了?|酷似|就像)(?:以往|曾经|过去|早期|以前|传统)?的?$"
)


def _analogy_only(query: str, title: str, snippet: str) -> bool:
    """An item used only as an analogy is not the subject of the instructions."""
    names = anchors(query)
    if not names or _COMPARE.search(query):
        return False
    name = names[0]
    if name in title or name not in snippet or not query.startswith(name):
        return False
    return all(_ANALOGY.search(part[-12:]) for part in snippet.split(name)[:-1])


_TOOLS = re.compile(
    r"([一-鿿]{2,10}?)(?:的)?([一-鿿]{2})(?:时)?(?:需要|要用|用|需要用|要)"
    r"(?:什么|哪些|哪几种)(工具|材料|器材|用品)[？?]?"
)


def _tool_list(query: str, title: str, text: str) -> bool:
    """Bind an equipment list to the named object and the same operation."""
    if not (m := _TOOLS.fullmatch(query)) or m[1] not in title or opposite(query, text):
        return False
    plan = zh_qualifiers._plan(query)
    if plan.negatives or plan.quantities or plan.wanted or plan.definition:
        return False
    obj, op, field = m.groups()
    action = next((v.pattern for v, _ in _OPERATIONS if v.fullmatch(op)), op)
    sentence = re.sub(r"\s+", "", text[:150])
    return bool(
        re.search(
            rf"(?:(?:{action}){obj}|{obj}的?(?:{action}))(?:(?![或不和与])[一-鿿]){{0,6}}{field}"
            r"[^？?。！；]{0,28}(?:有|需|准备|是|包括|[：:])[^。；？！]{2,24}、[^，。；！？]{2,}",
            sentence,
        )
    )


def _joined_label(query: str, title: str, text: str) -> bool:
    """A topic in a real title and an exact subheading can span a token."""
    if match := re.fullmatch(r"([一-鿿]{4,12})(?:怎么|如何|怎样)([一-鿿]{2,5})[？?]?", query):
        subject, task = match.groups()
        lead = re.sub(r"^[\s①-⑨\d.、（）()]+", "", text)
        for cut in range(2, len(subject) - 1):
            topic, part = subject[:cut], subject[cut:]
            if not lead.startswith(part + task) or not _STEP.search(lead):
                continue
            if topic in title:
                return True
            # In "A B 时 C 怎么 D", require A in the title, CD in
            # the heading and B in the immediately following instruction.
            if topic.endswith("时") and any(
                topic[:i] in title and topic[i:-1] in lead[:60]
                for i in range(2, len(topic) - 2)
            ):
                return True
    # An inserted possessive particle does not change a noun compound.
    if ask := re.fullmatch(r"([一-鿿]{4,12})的([一-鿿]{2,5})(?:有何|有什么)(?:用|作用)[？?]?", query):
        subject, part = ask.groups()
        return any(
            subject[:i] + "的" + subject[i:] + part in text for i in range(2, len(subject) - 1)
        )
    return False


def conditions_met(query: str, title: str, snippet: str) -> bool:
    """Do not treat a joined domain and a term as one missing literal noun."""
    if not _ratio_visible(query, snippet[:150]) or _analogy_only(query, title, snippet[:150]):
        return False
    # A compound ending in a container can be segmented as an action
    # plus a one-character noun. Do not let geography or body length
    # stand in for the dimensions of that container.
    if target := re.search(
        r"([一-鿿]{1,2}[箱缸盒盆桶柜包袋笼罩架瓶])(?:要|买|用|选|一般|需要|适合)?"
        r"(?:多[大长宽高深]|什么尺寸|尺寸|直径|容量)",
        query,
    ):
        if target[1][-2:] not in title + snippet:
            return False
    if (pair := _scoreline(query)) and not pair.search(snippet):
        return False
    if zh_qualifiers.adjustment(query, title, snippet) >= -1:
        return True
    if _field_value(query, title, snippet):
        return True
    if _CATEGORY_QUERY.search(query) and _listed_categories(query, title, snippet, words(query)):
        return True
    plan = zh_qualifiers._plan(query)
    if plan.negatives or plan.quantities or plan.wanted or plan.definition:
        return False
    keys = words(query)
    if _tool_list(query, title, snippet):
        return True
    if (
        _joined_label(query, title, snippet[:150])
        and not opposite(query, title + snippet)
        and provides(query, title, snippet, keys=keys)
    ):
        return True
    # A named record starts with its subject and field. Require the complete
    # parent in the heading, that exact record at the start, and every other
    # qualifier inside the first value. Never concatenate arbitrary fragments.
    if (
        len(plan.terms) >= 2
        and (label := _RECORD_LEAD.match(snippet))
        and (parent := normalize(query).partition(normalize(label[1]))[0])
        and len(parent) >= 2
        and normalize(title).startswith(parent)
        and normalize(query)[len(parent) :]
        .replace("的", "", 1)
        .startswith(normalize(label[1] + label[2]).replace("的", "", 1))
        and all(t in normalize(snippet[:80].split(" ", 2)[1]) for t in plan.terms[1:])
        and not opposite(query, title + snippet)
        and provides(query, title, snippet, keys=keys)
    ):
        return True
    # Joining an object, a generic verb and the first comparison term into
    # one token must not reject two explicit parallel sentences. Never
    # relax a named condition, or let the title supply both answers.
    if " … " in snippet and len(set(keys)) >= 3 and not opposite(query, title + snippet):
        shown = normalize(title + "\n" + snippet)
        pieces = [normalize(s) for s in snippet.split(" … ")]
        if (
            all(key in shown for key in keys)
            and sum(key in normalize(snippet) for key in set(keys)) >= 2
            and (not _COMPARE.search(query) or all(any(k in p for k in keys) for p in pieces))
        ):
            return True
    if (
        re.search(r"不同年龄|各年龄|按年龄|分年龄|年龄段|分龄", query)
        and len(set(_AGE_REQUEST.findall(snippet))) >= 2
        and _CRITERION.search(snippet)
        and any(k in title and k in snippet and not _AGE_SUBJECT.fullmatch(k) for k in keys)
    ):
        return True
    # A genuine category or section heading and a separate, intact technique
    # can be tokenized as a single compound. Never infer an object from
    # scattered bigrams, or let a category substitute for any named part.
    if (
        len(keys) >= 2
        and plan.terms
        and len(plan.terms[0]) >= 5
        and plan.terms[0].startswith(keys[0] + keys[1])
        and keys[0] in normalize(title)
        and plan.terms[0][len(keys[0]) :] in normalize(title + "\n" + snippet)
        and _HOW.search(query)
        and not _COMPARE.search(query)
        and not opposite(query, title + snippet)
        and provides(query, title, snippet, keys=keys)
    ):
        return True
    # Only relax the proximity penalty for an explicit comparison: both
    # operands must be visible verbatim and there must be a genuine heading.
    if not _COMPARE.search(query) or len(keys) < 3 or keys[0] not in normalize(title):
        return False
    text = normalize(snippet)
    return all(k in text for k in keys[1:]) and any(
        p.startswith(keys[0]) and p[len(keys[0]) :] in keys[1:] for p in plan.terms
    )


# Some procedural queries specify both a tool and the resulting state. A
# different verb with the same result can be relevant, but only if the tool,
# object and result are actually together in a short affirmative instruction.
_RESULT = re.compile(
    r"[揉研磨敲砸捣捏压推擀拍打拧调夹系拌搅翻挖弄整卷铺抹摊晾晒吹烘拉扯绑扎收扣绷熨][松匀平碎干直细软紧牢稳]"
)
_AVOID = re.compile(r"不|[没无勿别忌莫禁未]|避免|切勿|错误|切忌|反例|失败|容易导致|[?？]")


def body_support(query: str, title: str, excerpt: str) -> bool:
    """Guard against losing a well-supported excerpt just for its page title."""
    text = excerpt[:150]
    if len(text) < 16 or _BAD.search(text) or _WARNING.search(text):
        return False
    keys = words(query)
    if len(keys) < 2 or not conditions_met(query, title, text) or opposite(query, title + text):
        return False
    if not directed(query, text) or _missing_counts(query, text):
        return False
    if not re.search(r"怎么|怎样|如何", query) or _REASON.search(query) or _COMPARE.search(query):
        return False
    if (
        _AVOID.search(query.strip("？? "))
        or short_action(query)
        and not _action_hit(short_action(query), text)
    ):
        return False
    independent = [k for k in keys if not any(k != other and k in other for other in keys)]
    if len(independent) < 2:
        return False
    plan = zh_qualifiers._plan(query)
    if plan.negatives or plan.quantities or plan.wanted or plan.definition or _LIMIT.search(query):
        return False
    for sentence in _BOUNDARY.split(text):
        if len(sentence) > 90 or _AVOID.search(sentence):
            continue
        visible = normalize(sentence)
        if all(k in visible for k in independent) and provides(query, "", sentence, keys=keys):
            return True
        if (
            len(independent) < 3
            or not _RESULT.fullmatch(keys[-1])
            or not query.rstrip("？? ").endswith(keys[-1])
        ):
            continue
        if (
            _AMOUNT.search(query)
            or _NUMBER.search(query)
            or not all(k in visible for k in keys[:-1])
        ):
            continue
        if re.search(r"用|拿|将|把", sentence) and any(
            m[0][-1] == keys[-1][-1]
            and all(k in visible[max(0, m.start() - 38) : m.end() + 26] for k in keys[:-1])
            for m in _RESULT.finditer(visible)
        ):
            return True
    return False


def labeled_items(query: str, title: str, body: str) -> str:
    """Select complete, unambiguous definitions in a single original list.

    A gap between two requested entries is always marked. Never stitch
    together arbitrary sentences or passages from unrelated documents.
    """
    if "\n" not in body or "：" not in body:
        return ""
    compare = bool(
        (_COMPARE.search(query) or _MEANING.search(query))
        and re.search(r"和|与|跟|及|、|还是|vs", query, re.I)
    )
    if not compare and not (_MEANING.search(query) or _HOW.search(query)):
        return ""
    rows: dict[str, list[int]] = {}
    lines = body.splitlines()
    for i, line in enumerate(lines):
        if not (match := _LIST_ITEM.fullmatch(line)):
            continue
        rows.setdefault(match[1].casefold(), []).append(i)
        # Explicit search tags for a named entry in a licensed manual.
        if " 相关检索词：" in line:
            for tag in line.partition(" 相关检索词：")[2].rstrip("。").split("、"):
                if len(tag) >= 2:
                    rows.setdefault(tag.casefold(), []).append(i)
    if len(rows) < 3:
        return ""
    lower = query.casefold()
    found = [term for term in rows if term in lower]
    matched = [term for term in found if not any(term != f and term in f for f in found)]
    if any(len(set(rows[t])) != 1 for t in matched):
        return ""
    indices = sorted({rows[t][0] for t in matched})
    if len(indices) != (2 if compare else 1):
        return ""
    if compare:
        left, right = indices
        result = lines[left] + (" " if right == left + 1 else " … ") + lines[right]
    else:
        result = lines[indices[0]]
    if not 16 <= len(result) <= 150 or _BAD.search(result):
        return ""
    visible = normalize(title + "\n" + result)
    keys = words(query)
    if not keys or any(not _covers(w, visible) for w in keys):
        return ""
    if _counts(query) - _counts(visible) or not directed(query, visible):
        return ""
    if not conditions_met(query, title, result):
        return ""
    return result


_ITEM_HEADER = re.compile(
    r"(?m)^(?:[0-9一二三四五六七八九十]{1,3})[.、．]\s{0,2}"
    r"(?:[一-鿿]{2,8}[:：] *)?(?P<name>[^，。；！：:\n]{2,26})\n"
    r"(?= *(?:[一-鿿]{2,5})?(?:材料|用具|准备|器材|工具|人数|玩法|目标|适合年龄|适用人数|配料|做法|原料|要领)[：:])"
)


_SHORT_HEADING = re.compile(
    r"(?m)^(?P<names>[一-鿿]{2,9}(?:[ \t]*[/／][ \t]*(?:[一-鿿]{2,9}|[A-Za-z -]{2,15}))?)"
    r"(?:[（(][^()（）\n]{1,8}[）)])?\n(?=[^\n]{16})"
)


_ENUM_LABEL = re.compile(
    r"(?m)^(?P<marker>[①-⑳]|[0-9一二三四五六七八九十]{1,3}[、.．]|[1-9][0-9]?(?=\n))"
    r"[ \t]{0,5}(?:\n[ \t]{0,5})?(?P<label>[一-鿿]{2,9})[。:：]"
)


def _enumerated_definition(query: str, body: str) -> str:
    """Separate named variants from an introduction that lists all of them.

    A short first sentence in an ordered procedure can also resemble a
    heading. Require parallel labels AND a definition or an introduction
    that explicitly names the alternatives. Do not isolate a comparison.
    """
    if len(body) < 120 or not _HOW.search(query):
        return ""
    labels = list(_ENUM_LABEL.finditer(body))
    if len(labels) < 2:
        return ""
    named = [i for i, m in enumerate(labels) if m["label"] in query]
    if len(named) != 1:
        return ""
    i = named[0]
    match = labels[i]
    siblings = [
        m
        for m in labels
        if m["marker"][-1] == match["marker"][-1]
        or (m["marker"].isdecimal() and match["marker"].isdecimal())
        or ("①" <= m["marker"] <= "⑳" and "①" <= match["marker"] <= "⑳")
    ]
    if len(siblings) < 2:
        return ""
    intro = body[max(0, match.start() - 650) : match.start()]
    # Some tutorials repeat a compact table of contents at the *end*.
    # A bare step number alone is never enough to split a procedure.
    if match["marker"].isdecimal():
        outline = body[-300:].split("\n")[-1]
        if len({m["label"] for m in siblings if m["label"] in outline}) < 2:
            return ""
        intro = outline
    if not (
        body[match.end() :].lstrip().startswith(match["label"])
        or (
            match["label"] in intro
            and any(m["label"] != match["label"] and m["label"] in intro for m in siblings)
        )
    ):
        return ""
    end = labels[i + 1].start() if i + 1 < len(labels) else len(body)
    if match["marker"].isdecimal():
        following = re.search(r"\n[1-9][0-9]?\n", body[match.end() : end])
        if following:
            end = match.end() + following.start()
    section = body[match.start("label") : end].strip()
    return section if 32 <= len(section) <= 1300 else ""


def _named_instruction(query: str, body: str) -> str:
    """An exact heading followed by an instruction beats a passing mention.

    Require parallel, short labels. Numbered steps in a single procedure
    cannot be isolated this way. Reject ambiguous labels and requests for
    multiple items.
    """
    if not _HOW.search(query) or len(body) < 135:
        return ""
    heads = list(_SHORT_HEADING.finditer(body))
    if len(heads) < 2:
        return ""
    named = [
        (i, m)
        for i, m in enumerate(heads)
        if any(w.strip() in query for w in re.split("[/／]", m["names"]))
    ]
    if len(named) != 1:
        return ""
    i, m = named[0]
    end = heads[i + 1].start() if i + 1 < len(heads) else len(body)
    section = body[m.start() : end].strip()
    if not 26 <= len(section) <= 640:
        return ""
    if not re.search(r"[。；！]", section[:130]):
        return ""
    return section


_LABELED_SKILL = re.compile(
    r'(?m)^["“「【]?(?P<label>[一-鿿]{1,8}?)["“”」】]?(?:的)?'
    r"(?:动作|技术|操作|练习|笔法|书写|训练)?(?:要领|要点|做法|技巧|步骤)[：:][ \t]*(?P<tip>[^\n]{12,160})$"
)


def _instruction_lines(query: str, body: str) -> str:
    """Match repeated labels with their own tips, including single-character names."""
    if not _HOW.search(query) or not re.search(r"要领|要点|做法|技巧|步骤", body):
        return ""
    labels = list(_LABELED_SKILL.finditer(body))
    if len(labels) < 2:
        return ""
    requested = re.search(r'(?:的|[“"「【])([一-鿿])["”」】]?(?:如何|怎么|怎样)', query)
    if requested:
        key = requested[1]
        matches = [m for m in labels if m["label"] == key]
        if not matches:
            # Keep each original label and its own instruction visible, including
            # when there are two variants of the same short name.
            matches = [m for m in labels if m["label"].endswith(key)]
    else:
        matches = [m for m in labels if len(m["label"]) >= 2 and m["label"] in query]
        matches = [
            m
            for m in matches
            if not any(
                m["label"] != other["label"] and m["label"] in other["label"] for other in matches
            )
        ]
    if not 1 <= len(matches) <= 2 or len({m["label"] for m in matches}) != len(matches):
        return ""
    if any(re.search(r"同上|如上|参考上|如前|见图", m["tip"]) for m in matches):
        return ""
    result = " … ".join(m.group() for m in matches)
    return result if len(result) <= 150 and not _BAD.search(result) else ""


_PROCEDURE = re.compile(
    r"(?m)^(?P<label>[一-鿿A-Za-z0-9 ]{0,17}?"
    r"(?:安装|组装|装配|拆卸|操作|训练|练习|使用|调节|清洗|制作|清洁|游戏|处理|具体)"
    r"(?:步骤|方法|流程|方式|教程|做法|顺序)[\s：:（(一二三四五六0-9)）]{0,6})\n"
    r"(?=[ （(]*[1一][、.．)）])"
)
_NUMBERED = re.compile(r"(?m)^[ （(]*([1-9一二三四五六七八九])[、.．)）]\s*[^\n]{5,}")


_EXPLICIT_STEP = re.compile(r"(?m)^步骤[ \t]*([1-9一二三四五六七八九])[：:][^\n]{5,}")
_ORDINAL_STEP = re.compile(
    r"(?m)^(?:[^\n。！？]{2,14}?是)?第([一二三四五六七八九1-9])(?:个)?步(?:骤)?(?=[：:、，。是为 \t\n])"
)
_STAGE_TITLE = re.compile(
    r"(?m)^(?:第[ \t]*([1-9]\d?|[一二三四五六七八九十]{1,3})[ \t]*步(?:骤)?|"
    r"步骤[ \t]*([1-9]\d?|[一二三四五六七八九十]{1,3}))[ \t]*[·、：:][ \t]*([^\n。！？?]{1,23})"
)
_DO_THIS = re.compile(
    r"把|将|然后|再[把用将]|先[从在把将用]|对[准齐]|依次|保持|固定|必须|需要|直到|沿着|依照|"
    r"从.{1,9}(?:向|到|往)|用.{1,12}(?:在|向|从|把|将)|[0-9][ \t]*(?:mm|cm|毫米|厘米|分钟|秒)"
)


def _named_stages(query: str, body: str, keys: tuple[str, ...], header: str) -> dict[int, float]:
    """Prefer a requested subtask to a tutorial's overview or its FAQ.

    Keep the step number with its directions. A single verb is too weak
    outside a numbered series. A bare label needs the full requested phrase.
    """
    if not header or not keys or keys[0] not in header or len(body) < 180:
        return {}
    question = re.search(r"(?:怎么|如何|怎样)([^？?，。,\s]{1,12})[?？ ]*$", query)
    if not question or re.search(r"第|多少|为什么|不[能要想用]|还是|区别|分别|几[次步]", query):
        return {}
    task = question[1].removesuffix("呢")
    scores: dict[int, float] = {}
    if len(task) >= 3 and (found := re.fullmatch(r"(?:看|读|辨认|确定|判断)(.{2,10})", task)):
        key = found[1]
        if key not in header and key in body:
            title = re.compile(r"(?m)^" + re.escape(key) + r"[：:][^？?\n]{0,23}$")
            labels = list(title.finditer(body))
            if len(labels) == 1:
                start = labels[0].start()
                detail = body[labels[0].end() : start + 144]
                if _DO_THIS.search(detail) and not _PROMO.search(detail):
                    scores[start] = 25.0
    if not (short_action(query) or task in keys or task in header) or "步" not in body:
        return scores
    stages = list(_STAGE_TITLE.finditer(body))
    if len(stages) < 2:
        return scores
    indices = [_small_number(x[1] or x[2]) for x in stages]
    if indices[0] < 1 or not all(b == a + 1 for a, b in zip(indices, indices[1:])):
        return scores
    hits = [i for i, x in enumerate(stages) if x[3].startswith(task)]
    if len(hits) == 1:
        i = hits[0]
        start = stages[i].start()
        end = stages[i + 1].start() if i + 1 < len(stages) else len(body)
        detail = body[stages[i].end() : min(start + 144, end)].strip()
        if len(detail) >= 14 and _DO_THIS.search(detail) and not _PROMO.search(detail):
            scores[start] = 39.0
    return scores


def _procedure_scores(
    query: str, body: str, keys: tuple[str, ...], header: str = ""
) -> dict[int, float]:
    """Find the beginning of a procedure, away from shopping or preparation text.

    Only trust a heading tied to the requested object and two consecutive
    numbered instructions. Keep all later checks on actions and constraints.
    """
    if not _HOW.search(query) or _MEANING.search(query):
        return {}
    scores = _named_stages(query, body, keys, header)
    # In running text a step can lead or follow its label. Require a unique
    # start, two visible actions and a matching heading before using that lead.
    if (
        ("第一步" in body or "第1步" in body or "第一个步骤" in body)
        and len(keys) >= 2
        and all(word in header for word in keys)
        and not re.search(
            r"第|哪步|步骤[一二三四五六七八九0-9]|多少|几[次步]|为什么|还是|区别", query
        )
    ):
        labels = list(_ORDINAL_STEP.finditer(body))
        if (
            len(labels) >= 2
            and labels[0][1] + labels[1][1] in {"一二", "12"}
            and sum(m[1] in "一1" for m in labels) == 1
            and labels[1].end() - labels[0].start() < 125
        ):
            lead = body[labels[0].start() : labels[0].start() + 150]
            if (
                not _PROMO.search(lead)
                and len(
                    set(re.findall(r"将|把|先|放|再|然后|沿|按照|对准|拿|用|进行|取|加入", lead))
                )
                >= 2
                and any(word in lead for word in keys)
            ):
                scores[labels[0].start()] = 36.0
    if (
        "步骤" in body
        and keys
        and all(word in header for word in keys)
        and not re.search(
            r"第|哪步|步骤[一二三四五六七八九0-9]|多少|几[次步]|为什么|还是|区别", query
        )
    ):
        steps = list(_EXPLICIT_STEP.finditer(body))
        if (
            "".join(m[1] for m in steps)[:3] in {"123", "一二三"}
            and sum(m[1] in "1一" for m in steps) == 1
            and steps[2].start() - steps[0].start() < 150
            and not _PROMO.search(body[steps[0].start() : steps[2].end()])
            and any(word in body[steps[0].start() : steps[2].end()] for word in keys)
        ):
            scores[steps[0].start()] = 36.0
    for match in _PROCEDURE.finditer(body):
        label = match["label"]
        if not any(len(k) > 1 and k in label for k in keys):
            continue
        part = body[match.end() : match.end() + 200]
        steps = list(_NUMBERED.finditer(part))
        if len(steps) < 2 or steps[0][1] + steps[1][1] not in {"12", "一二"}:
            continue
        if not re.search("将|把|先|放|再|后|并|沿|然后|按照|对准|拿起|最后", part[:105]):
            continue
        if _EDITORIAL.search(label) or _PROMO.search(part[:100]):
            continue
        scores[match.start()] = 26.0 + min(5, len(steps))
    return scores


_TERM_HEADER = re.compile(r"(?m)^[A-Za-z][A-Za-z0-9+ -]{2,29}\n(?=[^\n]{22})")
_RECORD_HEADER = re.compile(
    r"(?m)^(?P<label>[一-鿿A-Za-z0-9]{2,12})\n(?=(?P<field>[一-鿿]{2,8})[：:][^\s])"
)
_RECORD_LEAD = re.compile(r"^([一-鿿A-Za-z0-9]{2,12}) ([一-鿿]{2,8})[：:]\S")
_FIELD_HEADER = re.compile(
    r"(?m)^(?:[1-9]\d?|[一二三四五六七八九十]{1,3})[、.．)）][ \t]*"
    r"(?P<label>[^，。：:；！？\n]{2,22})\n(?=(?P<field>(?:游戏)?玩法|材料|准备|用具|做法|"
    r"操作|器材|规则|目标|适用范围)[：:])"
)


def _parallel_entry(query: str, body: str, keys: tuple[str, ...], title: str = "") -> str:
    """Keep a definition or activity with its own heading, never a sibling's."""
    if len(body) < 64 or re.search(r"哪些|分别|各自|同时|一共|和|以及|或是|配合", query):
        return ""
    latin = bool(re.search(r"[A-Za-z]{3}", query))
    headers = list((_TERM_HEADER if latin else _FIELD_HEADER).finditer(body))
    records = not latin and len(headers) < 2 and ("：" in body or ":" in body)
    if records:
        headers = list(_RECORD_HEADER.finditer(body))
    elif not latin and not _HOW.search(query):
        return ""
    if len(headers) < 2:
        return ""
    subject = normalize(query)
    matched = []
    for i, m in enumerate(headers):
        if latin:
            word = normalize(m[0].strip())
            if not re.search(r"(?<![a-z0-9])" + re.escape(word) + r"(?![a-z0-9])", subject):
                continue
        else:
            label = normalize(m["label"])
            if records and label not in subject:
                continue
            if not any(len(k) >= 2 and k in label and not _WEAK.fullmatch(k) for k in keys):
                continue
        matched.append(i)
    if len(matched) != 1:
        return ""
    i = matched[0]
    found = headers[i]
    if not latin and sum(m["field"] == found["field"] for m in headers) < 2:
        return ""
    end = headers[i + 1].start() if i + 1 < len(headers) else len(body)
    section = body[found.start() : end].strip()
    if records:
        # The final record may be followed by a new chapter. Only keep
        # consecutive fields, never unrelated prose that mentions a sibling.
        fields = []
        for line in section.splitlines()[1:]:
            if not re.match(r"^[一-鿿]{2,8}[：:]\S", line):
                break
            fields.append(line)
        if not fields:
            return ""
        section = " ".join([found[0].strip(), *fields])
        if _missing_counts(query, title + "\n" + section):
            return ""
    if not 28 <= len(section) <= 900 or (not records and not re.search("[。；！]", section)):
        return ""
    # A compound request can name one heading but require a second field
    # that appears only in another section. Do not silently drop that field.
    whole, local = normalize(body), normalize(section)
    if records:
        local += "\n" + normalize(title)
    if any(k in whole and k not in local and not _WEAK.fullmatch(k) for k in keys[1:]):
        return ""
    if latin and zh_qualifiers.asks_definition(query) and len(keys) <= 2:
        # Keep the term and its description together. A later historical
        # footnote with a date and a repeated label is not the definition.
        start = section.split("\n", 1)[0]
        if len(section) > 150 and start.casefold() in keys:
            boundary = re.search(r"[。；！](?=[^\n])", section[35:150])
            if boundary:
                return section[: 36 + boundary.start()]
    return section


def _section_text(query: str, body: str, keys: tuple[str, ...], title: str = "") -> str:
    """Do not attribute a sibling subject's instructions to a named item."""
    if len(body) < 64 or "\n" not in body or _COMPARE.search(query):
        return body
    if heading := _parallel_entry(query, body, keys, title):
        return heading
    # Labelled procedure followed by learning outcomes or commentary. Only
    # isolate it when the question asks how to play, and the field is unique.
    if re.search(r"(?:怎么玩|如何玩|怎样玩|玩法|游戏规则)", query) and not re.search(
        r"材料|器材|准备|年龄|人数|优点|好处|目标|价值|锻炼|需要什么|用什么", query
    ):
        labels = list(
            re.finditer(
                r"(?m)^(?:玩法|游戏(?:说明|玩法|方法|过程|步骤)|活动(?:过程|步骤|玩法))[：:]", body
            )
        )
        if len(labels) == 1:
            match = labels[0]
            content = re.split(
                r"(?m)^(?:游戏|活动)?(?:价值|意义|目的|目标|建议|反思|延伸|效果)[：:]",
                body[match.end() :],
                maxsplit=1,
            )[0].strip()
            if len(content) >= 36:
                return match.group() + content
    if lines := _instruction_lines(query, body):
        return lines
    if section := _enumerated_definition(query, body):
        return section
    if section := _named_instruction(query, body):
        return section
    # A numbered list of independent recipes or exercises has repeated
    # metadata fields. Keep ordinary numbered procedural steps together.
    items = list(_ITEM_HEADER.finditer(body))
    if len(items) > 1:
        named = [(i, m) for i, m in enumerate(items) if m["name"].strip() in query]
        if len(named) == 1:
            i, match = named[0]
            section = body[
                match.start() : items[i + 1].start() if i + 1 < len(items) else len(body)
            ]
            if 32 <= len(section) <= 1600:
                return section
    if len(body) < 200:
        return body
    groups: dict[str, list[re.Match[str]]] = {}
    for m in _NAMED_ROW.finditer(body):
        family = m["family"]
        # Numbered procedural steps must stay together. Require a parallel
        # identifier (Latin name, model, acronym) on each numbered heading.
        if family[0].isdigit():
            if not re.match(r"[（(][A-Za-z]", body[m.end() : m.end() + 3]):
                continue
            family = "#"
        groups.setdefault(family, []).append(m)
    for rows in groups.values():
        if len(rows) < 2:
            continue
        matching = [i for i, m in enumerate(rows) if m["name"] in query or m["name"] in keys]
        if len(matching) == 1:
            i = matching[0]
            start = rows[i].start()
            end = rows[i + 1].start() if i + 1 < len(rows) else len(body)
            if stop := re.search(r"(?m)^[一二三四五六七八九十]{1,3}、", body[start:end]):
                end = start + stop.start()
            if end - start >= 24:
                return body[start:end]
    return body


def _specifics(
    query: str, keys: tuple[str, ...], body: str, context: str
) -> tuple[set[str], set[str]]:
    """Separate a recurring subject from concrete details in a long document.

    Count complete terms in this document, not generic popularity on the web.
    A tokenizer can leave an object joined to a particle and verb. Only use
    a shorter prefix at a grammatical boundary, not arbitrary substrings.
    """
    if len(keys) < 2 or len(body) < 240:
        return set(), set()
    if _counts(query) or _MEANING.search(query) or _COMPARE.search(query) or _REASON.search(query):
        return set(), set()
    present: dict[str, int] = {}
    for word in keys:
        if word not in body:
            if len(word) < 4:
                continue
            noun = re.split(
                r"(?<=..)(?:上|里|中|的|又|被|要|总|时|后|前|有|了|能|会|很|不|太)",
                word,
                maxsplit=1,
            )[0]
            if noun == word or noun not in body or _WEAK.fullmatch(noun):
                continue
            word = noun
        present[word] = body.count(word)
    high = max(present.values(), default=0)
    if high < 4:
        return set(), set()
    bound = {
        word
        for compound in _compounds(query)
        if body.count(compound) >= 3
        for word in keys
        if word in compound
    }
    rare = {
        w
        for w, n in present.items()
        if n <= 6
        and n * 3 <= high
        and w not in context
        and w not in bound
        and _importance(w) >= 2
        and zh_terms._entry(w)[1] not in ("ns", "nr")
        and not re.search(r"^(?:正好|一[各本])|[时了是的在]$", w)
    }
    if not rare:
        return set(), set()
    background = bound | {w for w, n in present.items() if n >= 4 and n * 3 >= high}
    # Adjacent modifiers of the recurring subject often repeat as a unit.
    for w in present.keys() - rare:
        if any(w + b in body or b + w in body for b in background):
            background.add(w)
    return rare, background


def _age_choices(query: str, body: str) -> str:
    """Keep each recommendation under its own printed age heading."""
    if not (
        "岁" in body
        and re.search(r"不同年龄|各年龄|按年龄|分年龄|年龄段|分龄", query)
        and _CHOOSING.search(query)
        and not _age_range(query)
    ):
        return ""
    spans = [
        m
        for m in _AGE_REQUEST.finditer(body)
        if m[0] == body[body.rfind("\n", 0, m.start()) + 1 : m.end()].strip()
        and body[m.end() : m.end() + 1] == "\n"
    ]
    if not 2 <= len(spans) <= 14:
        return ""
    seen: set[str] = set()
    quotes: list[str] = []
    for i, heading in enumerate(spans):
        limit = spans[i + 1].start() if i + 1 < len(spans) else len(body)
        block = body[heading.end() : min(limit, heading.end() + 600)]
        if heading[0] in seen:
            return ""
        seen.add(heading[0])
        # Only quote complete, affirmative suggestions in this section.
        for sentence in re.findall(r"(?<![^。\n；？！])[^。\n；？！]{12,100}[。；！]", block):
            if (
                _CRITERION.search(sentence)
                and not _BAD.search(sentence)
                and not _AGE_REQUEST.search(sentence)
            ):
                quotes.append(heading[0] + " … " + sentence)
                break
    if len(quotes) >= 2 and len(" … ".join(quotes[:2])) <= 150:
        return " … ".join(quotes[:2])
    return ""


_LIST_REQUEST = re.compile(
    r"(?:什么|哪些|哪几[种样件个款])(?:必备的?|合适的?|基础的?)?"
    r"(?P<key>工具|材料|原料|用品|装备|配件|器材|食材|调料|道具|物品|用具|耗材|设备|零件|配料|乐器)"
    r"(?:(?:和|及|、|或)[一-鿿]{2,4})?(?:呢|啊)?[？? ]*$"
)
_LIST_MARKERS = re.compile(
    r"包括|分别是|有[：:]?|例如|比如|如下|准备|需要|必备|常用|通常|一般|如|[：:]"
)


def _inventory_score(noun: str, visible: str, keys: tuple[str, ...]) -> float:
    """Prefer a concrete list close to its own label over meta-discussion."""
    for hit in re.finditer(noun, visible[:93]):
        tail = re.split(r"[。！；!?？\n]", visible[hit.end() : hit.end() + 85])[0]
        items = re.split(r"、|以及|还有|和|或者", tail)
        if len(items) < 2 or len(items[0]) > 23 or not 1 < len(items[1]) <= 35:
            continue
        if len(items) < 3 and not _LIST_MARKERS.search(items[0]):
            continue
        if _QUESTION_END.search(tail[:22]) or _AVOID.search(tail[:14]):
            continue
        label = visible[: hit.start()].rstrip("的 ")
        specific = any(label.endswith(key) for key in keys if key != noun)
        return 23.0 + 12 * (hit.start() < 19) + 5 * (len(items) >= 3) + 11 * specific
    return 0.0


_SELECT_REQUEST = re.compile(
    r"(?:挑选|选择|选用|使用|采用|选|用|配|搭配|穿|买|换|装|加)"
    r"(?:什么样的|什么|哪(?:种|个|类|款))([一-鿿]{1,7}?)(?:比较|更|最|才)?(?:好|合适|方便|适合|为宜)?(?:呢|啊)?[?？ ]*$"
)
_SELECT_GENERIC = re.compile(
    r"^(?:样|样的|颜色的|样子|东西|方法|办法|方式|时候|作用|好处|要求|影响|区别|问题|效果|情况)$"
)
_SELECT_VERB = re.compile(
    r"(?:采用|选用|选择|建议用|建议使用|优先用|推荐用|适合用|可以用|可用|可选|推荐|使用|换成|设为|调至|搭配|穿上|改用)"
)


def _selection_score(noun: str, visible: str) -> float:
    """A concrete selection in the same clause beats a list of questions."""
    points = 0.0
    for hit in re.finditer(re.escape(noun), visible[:128]):
        before = visible[max(0, hit.start() - 28) : hit.start()]
        clause = re.split(r"[。？?！!，,；;\n]", before)[-1]
        if _QUESTION_END.search(clause) or re.search(r"[?？]", visible[hit.end() : hit.end() + 3]):
            points = min(points, -13.0)
            continue
        actions = list(_SELECT_VERB.finditer(clause))
        if not actions:
            continue
        act = actions[-1]
        value = clause[act.end() :].strip(" 了的为：:“”「」")
        if not 1 <= len(value) <= 14 or _AVOID.search(clause[: act.start()]):
            continue
        if re.fullmatch(
            r"(?:一[个种款套张支条])?(?:合适|适合|适当|适宜|相应|不同|正确|恰当|自己|现有|这种|那个|这个|需要|普通|所需|其他|上述|怎么|好)?(?:的|你的|自己的)?",
            value,
        ):
            continue
        return 27.0 + 7 * (hit.end() < 67)
    return points


def window(query: str, title: str, body: str, *, topic: str = "", budget: int = 45) -> tuple[float, str]:
    """Pick a passage or clearly separated definitions from the same document."""
    if len(body) < 12:
        return -100.0, ""
    body = body[:60000]
    keys = words(query)
    original = body
    body = _section_text(query, body, keys, title)
    query_terms = terms(query)
    if not query_terms:
        return -100.0, ""
    header = normalize(title)
    subject = normalize(topic)
    titled = {t for t in query_terms if t in header or t in subject}
    all_text = normalize(body)
    body_hits = {t for t in query_terms if t in all_text}
    equivalents = operation_names(query)
    if equivalents and any(name in all_text for name in equivalents[1:]):
        body_hits.add(equivalents[0])
    action = short_action(query)
    if not relevant(query, body_hits | titled, heading=header + "\n" + subject):
        if not (
            action
            and keys
            and len(keys[0]) >= 3
            and keys[0] in header
            and not any(
                k not in all_text
                and k not in header
                and not _WEAK.fullmatch(k)
                and zh_terms._entry(k)[1] == "n"
                for k in keys[1:]
            )
            and _action_hit(action, all_text)
        ):
            return -100.0, ""
    if choices := _age_choices(query, body):
        return 38.0 + _grade(query, choices, first=choices[:80]), choices
    obj = single_object(query)
    if obj and obj not in all_text:
        return -100.0, ""
    if (
        body != original
        and len(body) <= 150
        and (record := _RECORD_LEAD.match(body))
        and record[1] in query
    ):
        return 28.0 + _grade(query, body, first=body[:80]), body
    # A verified subheading can inherit the action from its parent title.
    # The visible text must still give the method for that exact item.
    if (
        action
        and action in header
        and body != original
        and (label := re.match(r"([一-鿿]{2,9})[。:：]", body))
        and label[1] in query
        and re.search(
            r"首先|然后|接着|再将|方法是|具体要求|综合运用|用.{1,12}(?:做|在|将|把|向|对|从)|通过.{1,30}(?:使|达到)",
            body[:148],
        )
    ):
        action = ""
    if definitions := labeled_items(query, title + "\n" + subject, body):
        return (32.0 + _grade(query, definitions, first=definitions[:80]), definitions)
    if _MEANING.search(query) and keys and keys[-1] in all_text:
        from guanlan.web import zh_intent

        if gloss := zh_intent.gloss(query, title, body):
            return (34.0 + _grade(query, gloss, first=gloss[:80]), gloss)
    # Reduce extremely long pages to a small, bounded set of windows. Leave
    # location and quantity checks to the existing joint constraint scorer.
    components = {g for key in keys for g in grams(key)}
    weights = {t: (1.0 if t in titled else 3.3) if t in components else 0.6 for t in body_hits}
    for key in keys:
        for g in grams(key) & body_hits:
            weights[g] += 1 if g in titled else 1.8
    rare, background = _specifics(query, keys, all_text, header + "\n" + subject)
    if background:
        repeated = {g for w in background for g in grams(w)}
        weights = {t: (w * 0.35 if t in repeated else w) for t, w in weights.items()}
    # Resolve each specified condition *in* the clause. Score only those
    # recoverable from this document. A worked example which lacks the
    # condition must not override a rule which names it explicitly.
    required: list[tuple[str, ...]] = [
        (t,) for pair in _DIRECTIONS for t in pair if t in query and t in all_text
    ]
    if _POSITION.search(query):
        required.extend(
            pair
            for pair in _PARITY_GROUPS
            if any(t in query for t in pair) and any(t in all_text for t in pair)
        )
    adjacent = tuple(
        t for t in _compounds(query) if t not in header and t not in subject and t in all_text
    )
    adjacent = tuple(
        w
        for w in adjacent
        if not any(w.startswith(k) and w[len(k) :] in background for k in background)
    )
    counts = _counts(normalize(query))
    age = _age_range(query) if "岁" in query else None
    # The title already identifies the object. A condition appearing just
    # before the cutoff usually leaves no room for the answer itself.
    details = [
        k
        for k in keys
        if k not in background and k not in header and k not in subject and k in all_text
    ]
    starts = _starts(body)
    objects = object_terms(query) - titled
    capacity = bool(titled and _CAPACITY.search(query))

    measure = measure_for(query)
    ratio = bool(_RATIO_ASK.search(query))
    if ratio:
        measure = _RATIO_VALUE
    difference = measure is _THERMAL_VALUE and _difference(query)

    scale = next((cue for ask, cue in _SCALES if ask.search(query)), None)
    field = _property_pattern(query)

    if not measure and (request := _COUNTER_REQUEST.search(query)):
        measure = re.compile(r"[0-9一二三四五六七八九十两百千]\s*" + request["counter"])

    measure_keys = (
        [
            k
            for k in details
            if not k.isascii()
            and not re.fullmatch(r"厘米|毫米|公分|毫升|分钟|小时|公斤|千克|英寸|年龄", k)
        ]
        if measure
        else []
    )

    inventory = _LIST_REQUEST.search(query)
    alternatives = (
        _alternatives(query, keys, title + "\n" + body) if _DIFFERENCE.search(query) else None
    )
    categories = _CATEGORY_QUERY.search(query)
    choice_match = _SELECT_REQUEST.search(query)
    selection = (
        choice_match[1] if choice_match and not _SELECT_GENERIC.match(choice_match[1]) else ""
    )
    pair = _scoreline(query)
    event = _event_number(query)
    if event and not event.search(body):
        event = None
    dimensional = measure is not None and bool(_NUM_LABEL.search(query))
    duration = bool(_YEARS.search(query))
    expected_label = _LIFE_LABEL.search(query)

    def quick(pos: int) -> float:
        visible = body[pos : pos + 150].casefold()
        numeric = 9 * len(counts & _counts(visible)) if counts else 0
        if age and "岁" in visible[:64]:
            age_span = _age_range(visible[:64])
            if age_span and age_span[0] <= age[0] <= age[1] <= age_span[1]:
                numeric += 20
        if objects and any(k in visible[:110] for k in objects):
            numeric += 12
        if pair and pair.search(visible[:96]):
            numeric += 80
        if action == "练" and _drill(visible):
            numeric += 24
        if event and event.search(visible[:96]):
            numeric += 40
        if measure and measure.search(visible):
            numeric += 15
        if scale and scale.search(visible[:100]):
            numeric += 22
        if field and field.search(visible[:115]):
            numeric += 36
        if capacity and re.search(r"\d+\s*人", visible):
            numeric += 14
        if action and _action_hit(action, visible):
            numeric += 12
        if obj:
            numeric += 12 * min(3, visible[:110].count(obj)) + 8 * bool(
                _ADVICE.search(visible[:110])
            )
        numeric += 12 * sum(w in visible[:112] for w in rare)
        return (
            numeric
            + sum(w for t, w in weights.items() if t in visible)
            + 1.2 * sum(k in visible for k in keys)
        )

    if len(starts) > budget + 3:
        starts = sorted({0, *heapq.nlargest(budget, starts, key=quick)})
    procedures = _procedure_scores(query, body, keys, header)
    if procedures:
        starts = sorted(set(starts).union(procedures))
    choice = (-100.0, -1)
    reviewed: set[int] = set()
    for start in starts:
        if start not in procedures:
            start = _with_heading(body, start, query_terms)
        if start in reviewed:
            continue
        reviewed.add(start)
        visible = _GAP.sub(" ", body[start : start + 158]).strip()[:150]
        # Score exactly what survives the boilerplate cut. A promotional
        # introduction cannot win on terms that will never be displayed.
        if bad := _BAD.search(visible):
            visible = visible[: bad.start()].rstrip()
        if len(visible) < 12:
            continue
        lower = normalize(visible)
        hits = {t for t in weights if t in lower}
        score_at = pair.search(lower) if pair else None
        if pair and not score_at:
            continue
        measured = counts & _counts(lower) if counts else set()
        people = bool(capacity and re.search(r"\d+\s*人", visible))
        if action and not _action_hit(action, lower):
            continue
        event_hit = event.search(visible[:110]) if event else None
        if event and not event_hit:
            continue
        unit_match = measure.search(visible) if measure else None
        field_value = field.search(visible[:125]) if field else None
        if ratio and (not unit_match or not _ratio_visible(query, visible[:150])):
            continue
        if obj and obj not in visible[:125]:
            continue
        if (
            not action
            and not hits
            and not measured
            and not people
            and not event_hit
            and not ((unit_match or obj or field_value) and titled)
            and len(body) > 200
        ):
            continue
        end = _BOUNDARY.search(body, start)
        first = body[start : min(end.start() if end else len(body), start + 95)].strip()
        first = first[: len(visible)]
        early = normalize(first)
        score = sum(weights[t] + (1.4 if t in early else 0) for t in hits)
        if field_value:
            score += 31 + 10 * (field_value.start() < len(first)) + 7 * (field_value.start() < 35)
        if categories and _listed_categories(query, title, visible[:150], keys):
            score += 25 + 18 * bool(_ENUMERATION.search(first))
        if ratio and unit_match:
            lead = visible[: unit_match.start()]
            if re.search(r"一般|通常|常用|建议|推荐|常见|标准", lead[-22:]):
                score += 28
            if re.search(r"小于|大于|不到|能否|可不可以|[？?]", lead[-12:]):
                score -= 25
        score += sum((2.4 if k in lower else 0) + (1.1 if k in early else 0) for k in keys)
        if objects and objects & hits:
            score += 13 if objects & grams(lower[:95]) else 3
        if rare:
            for w in rare:
                at = lower.find(w)
                score += (19 - min(25, at * 0.18)) if at >= 0 else -5
        if details:
            score += sum(
                5 if k in lower[:70] else 2 if k in lower[:105] else -5 if k in lower else 0
                for k in details
            )
        if action:
            # A verb in the very last clause usually means that only the
            # heading is on screen, with the actual instructions below it.
            # A compound split or reordered by the author can still supply
            # both of its characters alongside the verb in one short clause.
            if action in early:
                score += 5 * sum(
                    len(g) == 2
                    and not g.isascii()
                    and g not in weights
                    and all(c in early for c in g)
                    for g in query_terms
                )
            score += (
                9 * _action_hit(action, early)
                + 5 * _action_hit(action, lower[:65])
                - 14 * (not _action_hit(action, lower[:100]))
            )
        if score_at:
            score += 58 - min(score_at.start(), 80)
        if action == "练" and _drill(lower):
            first_move = _COUNTED_MOTION.search(lower[:52])
            score += 16 + 8 * bool(first_move)
            if first_move and re.match(r"(?:第?\s*[1一](?!\d)|预备|起始)", first_move[0]):
                score += 13
        if event_hit:
            score += 16 + 16 * (event_hit.start() < 36) + 10 * (event_hit.start() < 12)
        if scale and (cue := scale.search(visible[:110])):
            sentence = _BOUNDARY.split(visible[: cue.start()])[-1]
            score += 17 + 8 * (cue.start() < 58) + 7 * (cue.start() < len(first))
            score += 7 * any(k in sentence for k in keys)
        if unit_match and unit_match.start() < 126:
            if measure is _THERMAL_VALUE or measure is _ANGLE_VALUE or measure is _LIQUID:
                score += _unit_fit(measure, unit_match, visible, difference=difference)
            if duration:
                clause = _BOUNDARY.split(visible[: unit_match.start()])[-1]
                labels = list(_LIFE_LABEL.finditer(clause))
                if labels:
                    if expected_label and labels[-1].lastgroup != expected_label.lastgroup:
                        score -= 20
                    else:
                        score += 15 + 9 * (unit_match.start() < len(first))
            # A limit followed by an outcome differs from a bonus or
            # incidental duration in another clause with the same unit.
            if re.search(r"结束|截止|达标|获胜|合格|上限|封顶", query) and unit_match.start() < len(
                first
            ):
                if re.search(
                    r"(?:达到?|累计|超过|不少于|至少|满|够)\s*\d+$", first[: unit_match.start() + 1]
                ):
                    score += 12
            if dimensional:
                lead = visible[: unit_match.end()]
                score += _label_binding(query, keys, header, lead, first)
                if _different_stage(query, _BOUNDARY.split(lead)[-1][-38:]):
                    if _STAGE.search(query):
                        continue
                    score -= 22
            score += 18 + 6 * (unit_match.start() < 82) + 5 * (unit_match.start() < len(first))
            # Associate a size with its subject in the same sentence, not
            # the dimensions of another item later in the paragraph.
            if measure_keys and measure:
                dimension = measure_keys[-1]
                same = any(
                    dimension in sentence and measure.search(sentence)
                    for sentence in re.split(r"[。！？；\n]", visible[:135])
                )
                if same:
                    score += 10
                    if dimension in early and unit_match.start() < len(first):
                        score += 11
                else:
                    score -= 9
        if people:
            score += 18 + 8 * bool(re.search(r"\d+\s*人", first))
        if measured:
            score += (
                11 * len(measured)
                + 4 * bool(_LIMIT.search(lower))
                + 4 * bool(measured & _counts(early))
            )
        if opposite(query, header + "\n" + lower):
            continue
        # Keep the actual instruction (and its object) above a general
        # introduction or a later reference in the exercises.
        if _HOW.search(query):
            if _EDITORIAL.search(visible[:124]):
                score -= 40
            specific = {t for t in hits if t in components and t in titled and t not in subject}
            score += sum(4 * (t in lower[:105]) + 3 * (t in lower[:75]) for t in specific)
            # A numbered subheading followed by an instruction often
            # contains a task verb but omits the subject of the page.
            if (_OTHER_STEP.match(first) or _START_STEP.match(first)) and len(first) <= 22:
                if any(k in early and k not in header for k in keys):
                    score += 6 * bool(
                        _DIRECTIVE.search(visible[:72]) or _STEP.search(visible[len(first) : 85])
                    )
            if "步骤" not in query:
                score += min(6, 1.5 * len(_STEP.findall(lower[:80])))
            # A heading such as “动作名：…” inside a multi-action note is
            # more specific than an introduction containing the same words.
            headings = {t for t in specific if t + "：" in lower[:110] or t + ":" in lower[:110]}
            if headings:
                score += 6 + 6 * any(t + "：" in early or t + ":" in early for t in headings)
                score += 9 * any(early.startswith((t + "：", t + ":")) for t in headings)
            if len(first) > 7 and not _QUESTION_END.search(first):
                score += 2 * (first.count("：") == 1 and len(first.split("：")[0]) <= 8)
        if age and "岁" in visible:
            age_match = _AGE_REQUEST.search(visible)
            if age_match and (age_span := _age_range(visible)):
                if age_span[0] <= age[0] <= age[1] <= age_span[1]:
                    score += 20 if age_match.start() < 20 else 8 if age_match.start() < 65 else 0
                    # An age in a list heading governs the advice below,
                    # a passing mention in an introductory anecdote does not.
                    if len(first) <= 18 and "岁" in first and _BODY_TIP.search(visible[:115]):
                        score += 16
                else:
                    score -= 18
        score += procedures.get(start, 0.0)
        if inventory and inventory["key"] in visible:
            score += _inventory_score(inventory["key"], visible, keys)
        if selection and selection in visible:
            score += _selection_score(selection, visible)
        if alternatives and _paired_details(alternatives, visible):
            score += 12 + 5 * _paired_details(alternatives, visible[:100])
            score += 14 * _parallel_choices(alternatives, visible)
        if equivalents and _implicit_step(query, equivalents[0], visible[:125]):
            score += 24 + 6 * _implicit_step(query, equivalents[0], visible[:75])
        score += _grade(query, visible, first=first)
        score += _relation_score(query, lower)
        for group in required:
            if not any(t in lower[:105] for t in group):
                score -= 14
        if adjacent:
            score += max(10 if t in early else 4 if t in lower[:95] else 0 for t in adjacent)
        if score < 0:
            continue
        if start == 0:
            score += 1.5
        score += max(-4, min(3, zh_passages.lead(query, visible)))
        score += zh_qualifiers.adjustment(query, title, visible)
        if score > choice[0]:
            choice = (score, start)
    score, pos = choice
    if pos < 0:
        return -100.0, ""
    raw = body[pos : pos + 245]
    if pos + len(raw) < len(body):
        last_stop = max((m.end() for m in _BOUNDARY.finditer(raw)), default=0)
        if last_stop >= 145:
            raw = raw[:last_stop]
    if measure and not re.search(r"还是|区别|对比|相比|分别|各自|不同|与|和", query):
        # Avoid printing specifications for an alternative in the same card.
        for boundary in _BOUNDARY.finditer(raw):
            before, after = raw[: boundary.end()], raw[boundary.end() :]
            if (
                len(before.strip()) >= 28
                and _SWITCH.match(after)
                and measure.search(before)
                and measure.search(after)
            ):
                raw = before
                break
    text = _GAP.sub(" ", raw).strip()
    if bad := _BAD.search(text):
        text = text[: bad.start()].rstrip()
    if len(text) < 12:
        return -100.0, ""
    return score, text


def requested_definition(query: str, title: str, snippet: str) -> bool:
    """Distinguish a requested definition from a detour to a dictionary."""
    if not zh_qualifiers.asks_definition(query) and not (
        re.search(r"(?:指|量|算|取)(?:的?是)?哪一?[侧圈段边端块处部点个]", query)
        and _DEF.search(snippet[:150])
    ):
        return False

    keys = words(query)
    shown = snippet[:150]
    text = normalize(title + "\n" + shown)
    return bool(
        keys
        and all(k in text for k in keys)
        and provides(query, title, shown, keys=keys)
        and conditions_met(query, title, shown)
    )
