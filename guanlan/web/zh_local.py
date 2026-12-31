"""Geographic and journey constraints from the user's words, independent of the provider."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from importlib.resources import files

_TRAVEL = re.compile(
    r"景区|景点|几站|换几次|轻轨|轨道交通|号线|航站|机场巴士|摆渡|接驳|客船|船票|公共交通|登船|住宿|山顶|日出|过江|旅游|游览|游玩|夜游|夜爬|徒步|游客|出行|登山|路线|自驾|停车|通行|门票|票价|"
    r"机场|车站|地铁|公交|火车|高铁|动车|大巴|汽车站|火车站|航站楼|航班|换乘|转乘|班车|"
    r"码头|轮渡|坐船|乘船|渡轮|索道|缆车|直达|首班|末班|首末|乘车|坐车|坐几|怎么走|怎么去(?!掉|除(?!夕)|水印|[味污皮腥胶油锈渍毛色噪](?:道|渍|呢|吗|[？?]|$))|怎么到|怎么坐|"
    r"骑行|步行|爬山|上山|下山|登顶|步道|游船|列车|长途汽车|汽车票|客车|客运|客轮|航线|停车场|换车|免票|购票|买票|售票"
)
# A sport and a journey may share the same verb. Require a concrete
# non-travel use before dropping a route, and keep named destinations.
_SPORT = frozenset(("登山", "徒步", "骑行", "爬山"))
_PRACTICE = re.compile(
    r"(?:登山|徒步|骑行|爬山)(?:鞋|靴|包|背包|杖|服|裤|手套|头盔|装备|袜|帽|眼镜|护具|外套|水壶|手表)|"
    r"什么(?:意思|装备)|是指什么|说的|要穿|怎么穿|怎么调|如何调|姿势|技巧|拉伸|踏频|换挡|"
    r"(?:鞋带|肩带|腰带|胸带|绑带|背带|腰封|搭扣|绑腿|松紧带|头盔|手套|护膝|雨衣|冲锋衣|登山包|背包|鞋底)"
    r"[^，。？!?]{0,12}(?:系|绑|紧|松|调|扣|磨|滑|打结|穿|戴|选|折|清洁|修|洗)"
)
_DESTINATION = re.compile(
    r"出发|前往|去往|往返|沿途|入口|出口|方向|攻略|起点|终点|沿线|全程|"
    r"(?:从|由).{1,16}(?:到|去|往|至)|[山岭峰谷湖岛园街路桥村镇站口]附近"
)


def _travel_use(query: str, located: bool) -> bool:
    first = _TRAVEL.search(query)
    if first is None:
        return False
    if located or _DESTINATION.search(query):
        return True
    if first[0] in _SPORT and _PRACTICE.search(query):
        return any(term not in _SPORT for term in _TRAVEL.findall(query))
    if first[0] == "怎么走" and re.search(r"象棋|围棋|棋[局盘子谱]|开局|走棋|残局", query):
        return bool(_TRAVEL.search(query, first.end()))
    return True


_SERVICE = re.compile(
    r"办事|办理|补办|换领|申领|申请|过户|续签|身份证|居住证|入学|落户|通行证|限行|"
    r"政策|补贴|公积金|社保|医保|公寓|退租|报停|租赁|报考|入户|迁入|迁出|通办|政务|消费券|摇号|缴费|租房|预约|开放|闭馆|门诊|医院|场馆|博物|图书馆|美术馆|公园|大学|科技馆|景区|年卡|收费|服务中心|"
    r"启用|领取|发放|办理点|停车费|换证|续期|证明|签注|申办|申报|转学|幼儿园|居住登记|学区|供热|暖气|水费|电费|电价|燃气|垃圾分类|网签|公租房|安居房|廉租房|引进|档案|办理处|迁移|贷款|生育津贴|接种|年检|上牌|市民卡|登记|户口|过期|到期|缴纳|提取|报销|积分|领证|车管所|年审|办卡|营业厅|营业时间|服务网点|回收"
)
# The trigger is narrower than the answer vocabulary. For example, a fare is
# relevant to a price query but does not support a journey-duration question.
_INTENTS = tuple(
    (re.compile(q), re.compile(evidence))
    for q, evidence in [
        (
            r"多久|多长时间|多少分钟|几个小时|耗时|多长时[间长]",
            r"分钟|小时|钟头|半天|时长|耗时|用时|车程|航程|多久|多长时间",
        ),
        (r"末班|最后一班|最晚|收车", r"末班|最晚|最后一班|收车|停运时间|首末"),
        (r"排队|等候|等车", r"排队|等候|等车|队伍|排了|客流|等了|等候时间"),
        (r"哪(?:个|一)?站|哪里下", r"下车|下站|到站|车站|站下|高铁站|抵达.{1,10}站|到.{1,10}站"),
        (r"首班|第一班|最早|发车时间", r"首班|最早|第一班|首末|发车时间"),
        (
            r"开放时间|几点|营业时间|时间表|时刻表|开门|关门|几点钟",
            r"时刻|时间表|营业时间|开放时间|开门|闭馆|发车|运营时间|\d{1,2}\s*(?:点|时|[:：]\d\d)",
        ),
        (
            r"周[一二三四五六日天]|星期[一二三四五六日天]|闭馆",
            r"周[一二三四五六日天]|星期[一二三四五六日天]|闭馆|休馆|休息日|开放日期",
        ),
        (
            r"票价|多少钱|费用|收费|免费|免票|价格|几元|多钱|半价",
            r"票价|价格|费用|收费|免费|多少钱|停车费|全价|半价|免票|\d+元",
        ),
        (r"预约|预订|购票|买票", r"预约|预订|购票|买票|订票|放票|免约|售票"),
        (r"材料|证件|资料", r"材料|资料|证件|原件|复印件|携带|身份证明|清单"),
        (r"提前|几天|放票", r"提前|天内|日前|放票|预约时间|可约"),
        (r"几号线|哪条线|几路车|哪路车", r"\d+\s*(?:号线|路)|线路|几号线"),
        (r"条件|资格|要求", r"条件|满足|资格|符合|要求|对象|范围|人员"),
        (
            r"换乘|转乘|怎么走|怎么[去坐到]|哪个站|哪一?站|如何[去到坐]|乘车",
            r"乘坐|搭乘|换乘|转乘|直达|下车|乘车|怎么[去到走坐]|接驳|路线|线路|号线|上车|到达|出站|站下",
        ),
        (r"地铁|轨道交通", r"地铁|轨道交通|号线"),
        (r"公交|巴士|大巴|班车", r"公交|大巴|巴士|班车|公交车|专线|客运"),
        (r"动车|高铁", r"动车|高铁|铁路|列车"),
        (r"轮渡|渡轮|坐船|乘船|的船", r"轮渡|渡轮|客轮|客船|坐船|乘船|码头|航程|航线|客运港"),
        (r"停车|自驾", r"停车|自驾|开车|车位|车场"),
        (
            r"办理|办证|申领|申请|补办|换领|怎么办",
            r"指南|流程|办理|办证|申领|申请|补办|换领|手续|步骤|操作|入口|携带",
        ),
    ]
)
_LINE = re.compile(r"(?<!\d)\d+(?:号线|路(?!口|段))")
_NUMERALS = "零一二三四五六七八九"
_SUBWAY = re.compile(
    r"(?<![零一二三四五六七八九十百千万])([一二三四五六七八九]?十[一二三四五六七八九]?|[一二三四五六七八九])(?=号线)"
)


def normalize_lines(text: str) -> str:
    """Canonicalize subway line numbers for matching only, keeping source text intact."""
    if "号线" not in text:
        return text

    def number(m: re.Match[str]) -> str:
        tens, sep, ones = m[1].partition("十")
        if not sep:
            return str(_NUMERALS.index(tens))
        return str(10 * _NUMERALS.index(tens or "一") + _NUMERALS.index(ones or "零"))

    return _SUBWAY.sub(number, text)


_ROUTE = re.compile(
    r"(?:从|由)?([\u3400-\u9fff]{2,13}?)(?:出发)?(?:前往|去往|去|至|到)([\u3400-\u9fff]{2,16})"
)
_TAIL = re.compile(
    r"(?:有无|是否有|有没有|能否|能|可以|有|可)?(?:直达|最早|最晚|首班|末班|第一班|最后一班|班次|公共交通)|"
    r"(?:共|坐|经过|一共|有)?几站|换几次|坐多少站|要换|怎么|如何|坐什么|坐几|乘什么|需要|多长|要?多久|哪[个里]|有没有|的|打车|坐车|乘坐|最[快好方便]|大约|方便|多少钱|"
    r"(?:有|乘|坐)?(?:公交|地铁|高铁|动车|火车|长途|客车|列车|汽车票|大巴|班车|轮渡|客船)|坐船|乘船|票价|要多少|几号线|有多远|要几|乘哪|换乘|坐哪|步行(?!街)|从哪|在哪|哪路|发车|乘车"
)
_AMBIGUOUS = frozenset("朝阳 大同 吉林 日照 和田 白银 黄山 大庆 长治 安顺 普洱 海口 安康".split())


@lru_cache(maxsize=1)
def _gazetteer() -> tuple[re.Pattern[str], dict[str, str]]:
    hierarchy = json.loads(files("guanlan").joinpath("data/zh_regions.json").read_text("utf8"))
    parents = {name: name for name in ("香港", "澳门", "台湾")}
    for province, cities in hierarchy.items():
        region = re.sub(r"(?:维吾尔|壮族|回族)?自治区$|[省市]$", "", province)
        parents[region] = region
        for name in cities:
            short = re.sub(r"(?:市|地区|盟)$", "", name)
            if short.endswith("自治州"):
                short = re.split(
                    r"朝鲜|土家|布依|苗族|藏族|彝族|哈尼|壮族|傣族|景颇|傈僳|回族|蒙古|柯尔克孜|哈萨克",
                    short,
                )[0]
            if len(short) >= 2:
                parents.setdefault(short, region)
    return re.compile("|".join(sorted(parents, key=len, reverse=True))), parents


def places(text: str) -> tuple[str, ...]:
    return tuple(dict.fromkeys(_gazetteer()[0].findall(text)))


@dataclass(frozen=True)
class LocalQuery:
    regions: tuple[str, ...]
    route: tuple[str, ...]
    intents: tuple[re.Pattern[str], ...]
    travel: bool
    lines: tuple[str, ...] = ()
    district: str = ""


@lru_cache(maxsize=1)
def _county_index() -> dict[str, set[str]]:
    """Keep all possible parents. Several cities can have a district with the same name."""
    hierarchy = json.loads(files("guanlan").joinpath("data/zh_districts.json").read_text("utf8"))
    result: dict[str, set[str]] = {}
    for city, counties in hierarchy.items():
        for county in counties:
            result.setdefault(county, set()).add(city)
    return result


def _counties(text: str) -> tuple[str, ...]:
    # Look back only at administrative suffixes, avoiding a large alternation on each card.
    index = _county_index()
    found = []
    for end in re.finditer(r"[区县旗市]", text):
        for start in range(max(end.end() - 15, 0), end.end() - 2):
            name = text[start : end.end()]
            if name in index:
                found.append(name)
                break
    return tuple(dict.fromkeys(found))


def _district(text: str, regions: tuple[str, ...]) -> str:
    known = _counties(text)
    for name in known:
        if _county_index()[name].intersection(regions):
            return name
    if known:
        return known[0] if len(known) == 1 else ""
    for name in regions:
        if match := re.search(re.escape(name) + r"市?\s*([\u3400-\u9fff]{2,5}?[区县旗])", text):
            if not re.search(
                r"景区|园区|校区|小区|市区|社区|城区内|服务区|片区|地区|停车区|展区|保护区|山区内|学区",
                match[1],
            ):
                return match[1]
    return ""


@lru_cache(maxsize=256)
def analyze(query: str) -> LocalQuery | None:
    if len(query) > 120 or not re.search(r"[\u3400-\u9fff]", query):
        return None
    regions = places(query)
    counties = _counties(query)
    if len(counties) == 1:
        # A county name may itself contain the short name of an unrelated prefecture.
        rest = places(query.replace(counties[0], " "))
        parents = _county_index()[counties[0]]
        if parents.intersection(rest):
            regions = rest
        elif len(parents) == 1 and not rest:
            regions = tuple(parents)
        elif not rest:
            regions = ()
    travel = bool(
        _travel_use(query, bool(regions or counties))
        or (len(regions) >= 2 and _ROUTE.search(query))
        or re.search(r"博物[馆院]|科技馆|美术馆|纪念馆|动物园|植物园|展览馆", query)
    )
    if not travel and not ((regions or counties) and _SERVICE.search(query)):
        return None
    route: tuple[str, ...] = ()
    journey = re.sub(r"(?<=[\u3400-\u9fff])\s+(?=到|至|去|出发)", "", query)
    journey = re.sub(r"(?<=[到至去])\s+", "", journey)
    journey = re.sub(
        r"^(?:请问|我想问|想知道|想问一下|乘坐|坐)?(?:地铁|高铁|火车|大巴|长途汽车)?(?=从)",
        "",
        journey,
    )
    if travel and (match := _ROUTE.search(journey)):
        start = re.sub(r"^.{2,8}从(?=..)", "", match[1])
        start = re.sub(r"^(?:请问|想问|我想|从|由|在)+", "", start)
        start = re.sub(r"(?:如何|怎么|怎样|可以|能|有没有|是否有|还有|有)$", "", start)
        start = re.sub(r"(?:早上|晚上|早晨|下午|夜间|半夜)$", "", start)
        start = re.sub(
            r"(?:怎么|如何)?(?:乘坐|坐|乘|搭乘|搭)(?:公交|地铁|高铁|大巴|动车|船|车)(?:几号线|几路)?$",
            "",
            start,
        )
        start = re.sub(
            r"(?:坐|乘|搭)?(?:地铁|公交车?|高铁|动车|大巴|班车|长途汽车|火车)$", "", start
        )
        end = re.sub(
            r"(?:要|得|能|想|有|应该|可以|可以坐|乘坐|怎么坐|坐|乘|要坐|要乘|有没有|是否有)$",
            "",
            _TAIL.split(match[2])[0],
        )
        if len(start) > 1 and len(end) > 1:
            route = start, end
    return LocalQuery(
        regions,
        route,
        tuple(e for q, e in _INTENTS if q.search(query)),
        travel,
        tuple(_LINE.findall(normalize_lines(query))) if travel else (),
        _district(query, regions),
    )


def _reverse(route: tuple[str, ...], text: str) -> bool:
    if not route or re.search(r"来回|双向|往返|双程|双向对开", text):
        return False
    a, b = map(re.escape, route)
    connector = (
        r"\s*(?:出发|怎么|如何)?\s*(?:(?:乘坐|搭乘|坐|乘)(?:地铁|高铁|大巴|动车|火车|公交|车|船))?"
        r"\s*(?:到|去|至|前往|→|开往|直达)\s*"
    )
    return bool(re.search(b + connector + a, text) and not re.search(a + connector + b, text))


def covers_local(local: LocalQuery, title: str, excerpt: str) -> bool:
    """An isolated transport mode or the wrong direction should not stop retrieval."""
    text = normalize_lines(title + " " + excerpt)
    return (
        (
            all(p in text for p in local.regions)
            or (
                local.district in text
                and len(local.regions) == 1
                and _county_index().get(local.district) == set(local.regions)
                and not mismatch(local, title, excerpt)
            )
        )
        and (not local.district or local.district in text)
        and all(endpoint in text for endpoint in local.route)
        and not _reverse(local.route, text)
        and set(local.lines).issubset(_LINE.findall(text))
        and all(intent.search(text) for intent in local.intents)
    )


def mismatch(local: LocalQuery | None, title: str, excerpt: str) -> bool:
    if (
        local
        and local.route
        and (_reverse(local.route, title) or _reverse(local.route, title + " " + excerpt))
    ):
        return True
    if local and local.district and local.district not in title + excerpt:
        if _district(title, local.regions):
            return True
    if local and local.lines:
        named = set(_LINE.findall(normalize_lines(title + " " + excerpt)))
        if (
            named
            and not named.intersection(local.lines)
            and any(
                kind in key and kind in target
                for key in named
                for target in local.lines
                for kind in ("号线", "路")
            )
        ):
            return True
    if not local or not local.regions:
        return False
    parents = _gazetteer()[1]

    # A city explicitly in the query takes precedence over a shared province.
    def specific(names: tuple[str, ...]) -> set[str]:
        return set(names) - {parents[n] for n in names if parents[n] != n} - _AMBIGUOUS

    wanted = specific(local.regions)
    if local.district:
        title = title.replace(local.district, " ")
        excerpt = excerpt.replace(local.district, " ")
    mentioned = specific(places(title)) or specific(places(excerpt))
    if not wanted or not mentioned or wanted & mentioned:
        return False
    if local.travel and wanted.intersection(places(excerpt)):
        return False
    return not any(parents[t] in wanted or t in {parents[w] for w in wanted} for t in mentioned)


def local_fit(local: LocalQuery | None, title: str, excerpt: str) -> float:
    if not local:
        return 0.0
    text = title + " " + excerpt
    score = 0.0
    if local.regions:
        score += sum(
            2.6 if p in title else 1.4 if p in excerpt else -3.2 for p in local.regions
        ) / len(local.regions)
    if local.district:
        score += 4.0 if local.district in title else 2.7 if local.district in excerpt else -4.0
        if local.district in text and len(_county_index().get(local.district, ())) == 1:
            # The county can identify its city even if a local site omits the city name.
            if not any(city in text for city in local.regions):
                score += 2.8
    if local.route:
        start, end = local.route
        if start in text and end in text:
            score += 2.4
            if _reverse(local.route, text):
                score -= 8.0
        elif start in text or end in text:
            score -= 2.2
    if local.lines:
        title, excerpt = normalize_lines(title), normalize_lines(excerpt)
        text = title + " " + excerpt
        requested = set(local.lines)
        hits = requested.intersection(_LINE.findall(text))
        if hits:
            score += 2.5 * len(hits) / len(requested)
        elif _LINE.search(title):
            score -= 5.0
        else:
            score -= 2.8
    if local.intents:
        score += sum(
            2.1 if e.search(excerpt) else 1.3 if e.search(title) else -2.7 for e in local.intents
        ) / len(local.intents)
        if not any(e.search(text) for e in local.intents):
            score -= 1.5
        for intent, value in _VALUES:
            if intent not in local.intents:
                continue
            if value.search(excerpt):
                score += 2.4
            elif not intent.search(text):
                score -= 2.0
    return score


# Associate quantities with the requested property, not just any digit in a snippet.
_VALUES = tuple(
    (next(e for q, e in _INTENTS if q.fullmatch(label)), re.compile(value))
    for label, value in (
        ("多久", r"(?:\d+|[半一二两三四五六七八九十]+)\s*(?:分钟|小时|钟头)"),
        ("几点", r"\d{1,2}\s*(?:点|时|[:：]\d\d)"),
        ("票价", r"免票|免费|\d+(?:\.\d+)?\s*元"),
        ("几号线", r"\d+\s*(?:号线|路(?!口|段))"),
        ("提前", r"(?:\d+|[一二两三四五六七八九十]+)\s*(?:天|日内|小时)"),
    )
)


def keywords(query: str, local: LocalQuery) -> str:
    """Separate route endpoints. Preserve negation, modes, dates and amounts."""
    terms = re.sub(r"^(?:请问|想问一下|请教一下|我想知道|我想问)", "", query.strip().rstrip("?？"))
    if local.regions and not local.route:
        for name in local.regions:
            terms = re.sub(
                rf"^((?:在)?{re.escape(name)}(?:省|市(?!民|南区|北区|中区|辖区))?)(?=[\u3400-\u9fff])",
                r"\1 ",
                terms,
            )
        terms = re.sub(r"^(?:在)(?=\S+ )", "", terms)
        terms = re.sub(r"(?:需不需要|要不要|是否需要)(?=预约)", " 是否需要 ", terms)
        terms = re.sub(r"(?:需要|要)?(?:带|准备|提交)(?:什么|哪些)(?=材料|资料|证件)", " ", terms)
        terms = re.sub(
            r"(?<=[\u3400-\u9fff])(?=补贴|条件|手续|流程|网点|指南|窗口|材料|期限)", " ", terms
        )
    if local.travel:
        terms = re.sub(r"最早(?:一班)?(?=车|船|几点|发车|的|$)|第一班", " 首班", terms)
        terms = re.sub(r"最晚(?:一班)?(?=车|船|几点|发车|的|$)|最后一班", " 末班", terms)
        terms = re.sub(r"(?:有无|有没有|是否有|有)(?=直达)", " ", terms)
        terms = re.sub(r"(?:坐|乘)?哪(?:一)?路公交车?", " 公交线路 ", terms)
        terms = re.sub(r"(大巴|巴士|客车|班车)(?:在|从)?哪[儿里]坐", r"\1 乘车点", terms)
    if local.route:
        terms = re.sub(r"^(?:从|由)", "", terms)
        terms = re.sub(r"(?:有没有|是否有|还有)(?=去|到|前往)", " ", terms)
        terms = _ROUTE.sub(r"\1 \2", terms, count=1)
        terms = re.sub(r"的船(?=在|从|去|怎么|哪|票|$)", " 客船 ", terms)
        terms = re.sub(r"(?:几号线|哪条线)", " 号线 ", terms)
        terms = re.sub(r"(?<=[\u3400-\u9fff])(?=坐车|搭车|打车|步行)", " ", terms)
    terms = re.sub(r"(?:怎么|如何)(?:走|去|坐|到)(?=$|[，, ])", " 路线", terms)
    terms = re.sub(
        r"(?:从哪[里儿]|在哪[里儿])(?:开始|出发|走|上车|下车)*$",
        " 路线" if local.travel else " 办理地点",
        terms,
    )
    terms = re.sub(r"(?:需要|要)?(?:哪些|什么)(?=证件|材料|资料|手续)", " ", terms)
    terms = re.sub(r"(?:要|得)?多少钱", " 价格", terms)
    terms = re.sub(r"(?:需要|要)?(?:多久|多长时间|几个小时)", " 时间", terms)
    terms = re.sub(r"(?:坐到|坐|到|在)?哪(?:个|一)?站(?:下车|下)?$", " 车站", terms)
    terms = re.sub(r"(?:怎么|如何)办(?:理)?$", " 办理", terms)
    terms = re.sub(r"(?:怎么|如何|怎样)?(?:乘坐|坐|乘)(?=地铁|公交|大巴|高铁|动车)", " ", terms)
    terms = re.sub(
        r"(?<=[\u3400-\u9fff])(?=坐船|乘船|轮渡|索道|排队|申领|周[一二三四五六日天]|星期|闭馆|补办|换领|网上|需要)",
        " ",
        terms,
    )
    terms = re.sub(
        r"(?:怎么|如何|怎样|[，,？?]|(?<=[\u3400-\u9fff])的(?=[\u3400-\u9fff]))", " ", terms
    )
    terms = re.sub(r"(?:[吗呢呀啊])$", "", terms)
    terms = re.sub(
        r"(?<=[\u3400-\u9fff])(?=地铁|公交|(?<!门)票价|时刻表|首班|末班|高铁|大巴|开放时间|预约|收费|申请|办理)",
        " ",
        terms,
    )
    terms = re.sub(
        r"(?<=[\u3400-\u9fff])(?=几点|末班|首班|夜爬|开放|停车|自驾|怎么|换乘|门票|乘车|排队|时刻)",
        " ",
        terms,
    )
    if local.regions and not local.route:
        terms = re.sub(
            r"(?<=[\u3400-\u9fff])(?=补缴|申办|停保|续签|签注|缴存|提取|社保|公积金|医保|缴费|报销|报备|申报|申领|限额|收费标准|可以|能否|还可以)",
            " ",
            terms,
        )
        terms = re.sub(
            r"(?<=\s)(?:需要|可以|应该|是否可以|能否|还能|能在|要带|要去)(?=\S{2}| )", " ", terms
        )
        terms = re.sub(
            r"(?<=\s)(?:哪些|什么|要什么|有何|有什么)(?=条件|要求|手续|时间|费用|规定)", " ", terms
        )
        terms = re.sub(r"(?:哪里|哪儿)(?=办|查|领|购|申请|预约|交)", " ", terms)
    if local.district and not local.route:
        if local.district.endswith("市") and local.district + "民卡" in query:
            terms = terms.replace(local.district + "民卡", local.district[:-1] + " 市民卡")
        else:
            terms = terms.replace(local.district, " " + local.district + " ")
    terms = re.sub(
        r"(?<=[\u3400-\u9fff])(?:能当|能作为|可作为|用作|在什么地方|上哪儿|要交哪些|一共要|要交什么|在哪里|有没有|有哪些|要怎么|一般要)",
        " ",
        terms,
    )
    terms = re.sub(r"(?:^|\s)办(?=居住证|通行证|护照|身份证)", " ", terms)
    terms = re.sub(
        r"(?<=[\u3400-\u9fff])(?=地址|电话|上车|下车|在线|晚上|周末|工作日|首末班车|服务时间|有效期|几点|大约|一共|需要|能不能)",
        " ",
        terms,
    )
    return normalize_lines(" ".join(terms.split()) or query)


@lru_cache(maxsize=256)
def service_terms(query: str) -> tuple[str, ...]:
    """A district name and an opening time alone do not identify the service."""
    local = analyze(query)
    if not local or not local.district or local.travel:
        return ()
    terms = keywords(query, local)
    for area in (*local.regions, local.district):
        terms = terms.replace(area, " ")
    terms = re.sub(
        r"周[一二三四五六日天末]|工作日|星期.|办理地点|办理|申请|需要|开放|时间|几点|材料|"
        r"预约|条件|补办|周末|服务|流程|网点|地址|电话|是否|可以|哪些|什么|哪里|怎么|收费|标准",
        " ",
        terms,
    )
    return tuple(dict.fromkeys(re.findall(r"(?=([\u3400-\u9fff]{2}))", terms)))


def discovery_terms(query: str, local: LocalQuery) -> str:
    """Keep all names, amounts and negations. Drop filler in long service and route questions."""
    terms = keywords(query, local)
    if not local.travel:
        terms = re.sub(
            r"(?:该|要|可以)?(?:去哪里|到哪里|去哪个地方|在哪儿)(?=\s*(?:补办|办理|续签|更换|申请|领取|换领))",
            " ",
            terms,
        )
        terms = re.sub(r"(?<=\s)(?:哪些|什么)(?=\s*(?:条件|材料|手续|证件|资料))", "", terms)
        terms = re.sub(r"(?<=地点)\s*办理地点", "", terms)
    if not local.route and len(terms.split()) >= 5:
        terms = re.sub(r"(?<!\S)(?:办理|人员|使用|在线办理)(?=\s)", "", terms)
    # Split service and route phrases without removing dates, negation, or named places.
    terms = re.sub(r"(?<=号线)(?=[\u3400-\u9fff])|(?<=[\u3400-\u9fff])(?=\d+号线)", " ", terms)
    terms = re.sub(
        r"(?<=[\u3400-\u9fff])(?:要什么|需要哪些|要满足哪些|有哪些)(?=\s*(?:条件|手续|材料|要求))",
        " ",
        terms,
    )
    terms = re.sub(
        r"(?<=\s)(办理点|办理|申请|申领|补办|续签|在线)(?!地点|地址|流程)(?=\S{2})", r"\1 ", terms
    )
    terms = re.sub(r"(?<=[\u3400-\u9fff])(?:去哪里|在哪儿|在哪里|到哪办)$", " 办理地点", terms)
    terms = re.sub(r"(?<=站)(?:早上|晚上|早晨)(?=\s*(?:首|末)班)", " ", terms)
    if local.district and len(local.regions) == 1 and local.regions[0] not in terms:
        terms = local.regions[0] + " " + terms
    if local.route:
        terms = re.sub(r"^(?:乘坐|坐|搭乘)?(高铁|火车|地铁|动车|大巴)从", r"\1 ", terms)
        terms = re.sub(r"(?<=[\u3400-\u9fff])(?=坐几路|乘公共交通|最快|几班|几站|直达)", " ", terms)
        terms = re.sub(r"(?<=\S)从哪站(?:下车|出站|下)?(?:比较近|最近)?", " 下车站", terms)
        terms = re.sub(r"(?<=[\u3400-\u9fff])(?=还有|早上|夜间)", " ", terms)
    return " ".join(terms.split()) or query


# Match a concrete indication of the requested property, not a restatement of the question.
_CLUES = tuple(
    (re.compile(q), re.compile(e))
    for q, e in (
        (
            r"第几|哪一?[集章节期场卷部季话回册轮位名届代层步段]|多少[集章节期场卷部季话回册轮位名届代层步段]",
            r"(?:第\s*)?[0-9零〇一二两三四五六七八九十百千]+(?:\s*[-—~至到]\s*\d+)?\s*[集章节期场卷部季话回册轮位名届代层步段]",
        ),
        (
            r"几岁|多少岁|年龄|年满",
            r"(?:年满|满)?(?:\d+|[一二三四五六七八九十]+)周?岁",
        ),
        (
            r"几[天日]|多久|提前|多长时间|期限|有效期|何时",
            r"(?:\d+|[半一二两三四五六七八九十]+)\s*(?:个?工作日|个?月|天|年内|日内|小时|分钟|周)",
        ),
        (
            r"几点|首班|末班|收车|开门|关门|开放|时刻|最早|最晚|闭馆",
            r"\d{1,2}\s*(?:点|时|[:：]\d\d)|每周[一二三四五六日天].{0,4}[闭休]",
        ),
        (
            r"多少钱|收费|费用|票价|价格|补贴|上限|额度|比例|几折|标准|多少元|封顶",
            r"\d+(?:\.\d+)?\s*(?:万?元|块|折|%|％)|不收费|免收|免费[开乘使停]",
        ),
        (
            r"乘|怎么[坐走去到]|哪[站路]|几[站路]|几号线|公共交通|公交|地铁",
            r"\d+\s*(?:号线|路车?|站|次换乘)|在.{2,10}站.{0,3}(?:下车|换乘)|[A-H]\d?出?口",
        ),
        (
            r"地点|地址|在哪|到哪|哪里|哪儿|网点",
            r"[\u3400-\u9fff]{2,6}(?:路|街|大道|巷)\d+号|服务大厅|服务中心|办事处|窗口|[东西南北]门",
        ),
        (
            r"什么材料|哪些材料|带什么|证件|资料|手续|材料|证明",
            r"原件|复印件|户口簿|身份证(?!明)|申请表|居住证明|登记表|书面|[一二三1-3][、.].{2,10}(?:证明|证|书|照)",
        ),
        (
            r"资格|条件|要求|能不能|是否|可以|允许|能否|要不要|需要|[能可行对好]吗|吗[？?]?$",
            r"须[在为持符合]|需[在持携提满]|年满|连续.{1,10}(?:月|年)|不(?:能|可|得|予|需)|无需|限于|方可|免于|仅限|禁止|允许|只要",
        ),
        (
            r"怎么|如何|怎样|办理|预约|购票|申请|操作|流程|步骤|方式|渠道|入口",
            r"点击|登录|选择|输入|提交|关注.{1,20}号|小程序|微信公众号|依次|进入|找到|打开|先将|再用|然后|第一步|即可|设置为|按下",
        ),
        (
            r"为何|为什么|原理|原因|怎么回事|有什么用",
            r"由于|因为|使得|从而|导致|造成|引起|取决于|作用是|通过.{2,12}使|主要是|这是.{1,6}的结果",
        ),
        (
            r"是什么|意思|什么是|叫做|指什么|是啥|全称|定义",
            r"是指|指的是|称为|全称|简称|俗称|又称|也叫|是一[种类项个]|代表的?是|意思是|[A-Za-z]{2,}\s*(?:是|指|即|代表|[：:])",
        ),
        (
            r"多少|多大|多高|几[个次克米度张组毫米分钟]|多[长宽厚重深]",
            r"\d+(?:[.~至到-]\d+)?\s*(?:[毫厘千公]?[升米克斤]|[度次张个套片组圈秒天成倍年岁]|分钟|小时|cm|mm|kg|ml|℃|%)",
        ),
        (
            r"怎么|如何|怎样|哪[款个种]|能用|可以用|适合|推荐|要不要|选[什么哪]",
            r"建议|优先|适合|不宜|应当|最好|避免|可以[用将把在先]|不要|尽量|推荐|保持|分为|调整|改用|防止|而非",
        ),
        (r"不同|区别|差别|对比|比较", r"而|相比|前者|后者|分别是|不同于|相对于|则是|相比之下"),
    )
)


@lru_cache(maxsize=256)
def _clue_patterns(query: str) -> tuple[re.Pattern[str], ...]:
    return tuple(e for q, e in _CLUES if q.search(query))


def answer_fit(query: str, text: str) -> float:
    if len(text) < 12 or not (patterns := _clue_patterns(query)):
        return 0.0
    return min(1.0, sum(bool(p.search(text)) for p in patterns) / min(2, len(patterns)))


# Editorial introductions describe the contents of the article. They are
# especially common on truncated search cards and often precede any evidence.
_TEASER = re.compile(
    r"本文(?:主要|将|详细|重点|系统|简要|深入)?(?:讲述|介绍|分析|探讨|阐述|分享|提供|总结|详解|解析|讲解|涵盖)|"
    r"这[篇份]文?[章节].{0,8}(?:介绍|总结|分享)|(?:接下来|下面|今天).{0,14}(?:大家|一起|介绍|分享)|"
    r"一文(?:读懂|看懂|揭秘)|一起(?:来看|看看|了解)|(?:这|以下|整理了)\d+[个条种点步].{0,8}(?:办法|方法|原因|技巧)|"
    r"到底.{0,12}(?:吗|呢|[？?])|如何.{0,14}(?:呢|[？?])"
)
_DETAIL = re.compile(
    r"一般为|通常为|建议[将用把先每]|不要[用将把让]|可以(?:先|用|将|把)|"
    r"(?:先|首先)[用将把让取按]|之后再|接着[用将把让]|从.{1,8}开始|注意(?:避免|保持)|"
    r"应(?:该)?(?:先|用|将|把|保持|控制)|至少需要|最好[在是用]|不能[用将把]|不建议|无需|"
    r"原因(?:在于|是)|是因为|导致|引起|所致|就是指|是指|指的是|"
    r"分为(?:以下)?[一二三四五六七八九十1-9]|(?:^|[；。\s])(?:[一二三四1-4][、.])"
)


def passage_signal(query: str, text: str) -> float:
    """Extra evidence signals for ranking, never used to generate text."""
    if not text or len(text) < 12:
        return 0.0
    preview = text[:150]
    detail = bool(_DETAIL.search(preview))
    teaser = bool(_TEASER.search(preview))
    return (1.6 if detail and _clue_patterns(query) else 0.0) - (
        (1.0 if answer_fit(query, preview) else 3.0) if teaser and not detail else 0.0
    )
