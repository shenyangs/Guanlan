"""Read public transit tables and station topology. No accounts, tickets or live predictions."""

from __future__ import annotations

import heapq
import json
import re
from collections import defaultdict
from datetime import date
from typing import TYPE_CHECKING, Callable

from guanlan.web.zh_local import LocalQuery, normalize_lines

if TYPE_CHECKING:
    from guanlan.web.search_types import SearchResult

_MAP = "https://map.amap.com/service/subway?srhdata="
SOURCES = {"amap_metro", "ctrip_bus", "trip_rail", "metroman"}


def indexes(query: str, local: LocalQuery) -> list[str]:
    if local.regions and re.search("地铁|轨道交通|号线", query):
        if re.search("首班|末班|首末|最晚|最早|时刻|几点|运营时间|收车", query):
            return ["metroman"]
        if re.search("首班|末班|票价|多少钱|最晚|最早|时间|时刻|几点|多久|耗时|运营|收费", query):
            return []
        return ["amap_metro"] if local.lines or local.route else []
    if len(local.route) != 2 or not all(
        re.fullmatch(r"[\u3400-\u9fff]{2,8}", s) for s in local.route
    ):
        return []
    if re.search("长途|客车|汽车票|大巴|班车|客运", query) and not re.search(
        "机场|航站楼|景区|公交", query
    ):
        return ["ctrip_bus"]
    if re.search("高铁|动车|火车|列车|铁路", query) and len(local.regions) >= 2:
        return ["trip_rail"]
    return []


def _result(title: str, url: str, snippet: str, source: str) -> list[SearchResult]:
    from guanlan.web.search_types import SearchResult

    origin = "route_derived" if source == "amap_metro" else "schedule_table"
    return [
        SearchResult(
            title,
            url,
            snippet,
            source=source,
            rank=1,
            trace={"snippet_origin": origin, "organic_rank": 1},
        )
    ]


def _station(value: str, city: str) -> set[str]:
    names = {value, value.removeprefix(city + "市").removeprefix(city)}
    names.update(s.removesuffix("站") for s in list(names))
    return {s for s in names if len(s) >= 2}


def _metro(local: LocalQuery, city: str, lines: list, url: str) -> list[SearchResult]:
    # Connect only adjacent operating stations. Transfer edges require a common POI id.
    nodes: dict[str, str] = {}
    graph: dict[str, list[tuple[str, str]]] = defaultdict(list)
    connections: dict[str, set[str]] = defaultdict(set)
    segments = []
    for line in lines[:120]:
        if (
            not isinstance(line, dict)
            or line.get("su") != "1"
            or not isinstance(line.get("st"), list)
        ):
            continue
        label = normalize_lines(str(line.get("ln", "")))
        if not label:
            continue
        prev = first = ""
        sequence = []
        for stop in line["st"][:200]:
            if (
                not isinstance(stop, dict)
                or stop.get("su") != "1"
                or not stop.get("poiid")
                or not stop.get("n")
            ):
                prev = ""
                continue
            uid = str(stop["poiid"])
            nodes[uid] = str(stop["n"])
            connections[uid].add(label)
            sequence.append(nodes[uid])
            first = first or uid
            if prev:
                graph[prev].append((uid, label))
                graph[uid].append((prev, label))
            prev = uid
        if prev and first and line.get("lo") == "1" and first != prev:
            graph[prev].append((first, label))
            graph[first].append((prev, label))
        if label in local.lines and sequence:
            segments.append(label + "沿线站点（节选）" + "、".join(sequence[:24]))
    if not local.route:
        requested = set(local.lines)
        if not segments or not requested:
            return []
        interchanges = [
            nodes[key] + "（" + "、".join(sorted(labels - requested)) + "）"
            if len(requested) == 1
            else nodes[key]
            for key, labels in connections.items()
            if len(labels) > 1 and requested <= labels
        ]
        if interchanges:
            segments.insert(0, "换乘站（按站点编号匹配）" + "、".join(interchanges[:12]))
        elif len(requested) > 1:
            return []
        return _result(
            city + "地铁" + "与".join(dict.fromkeys(local.lines)) + "线路图",
            url,
            "高德地铁图，未含实时班次。" + "。".join(segments[:2]),
            "amap_metro",
        )
    endpoints = []
    for name in local.route:
        matches = [k for k, s in nodes.items() if s == name] or [
            k for k, s in nodes.items() if _station(name, city) & _station(s, city)
        ]
        if not matches and name == city + "站":
            matches = [k for k, s in nodes.items() if s == city + "火车站"]
        if len(matches) != 1:
            return []
        endpoints.append(matches[0])
    start, end = endpoints
    if start == end:
        return []
    # Lexicographic cost favours fewer transfers, then fewer stops.
    queue: list[tuple[int, int, str, str, tuple[tuple[str, str], ...]]] = [(0, 0, start, "", ())]
    visited = set()
    while queue:
        changes, steps, here, line, parts = heapq.heappop(queue)
        if (here, line) in visited:
            continue
        visited.add((here, line))
        if here == end and parts:
            if set(local.lines) - {label for _, label in parts}:
                return []
            journey = "，".join(
                place + ("乘" if i == 0 else "换乘") + label
                for i, (place, label) in enumerate(parts)
            )
            return _result(
                f"{city}地铁 · {local.route[0]}到{local.route[1]}线路图",
                url,
                f"按高德地铁图推算，{journey}，到{nodes[end]}，共{steps}站，换乘{changes}次。仅供线路参考，不含实时班次或运营调整。",
                "amap_metro",
            )
        for there, via in graph[here]:
            if (there, via) not in visited:
                hops = parts if line == via else parts + ((nodes[here], via),)
                heapq.heappush(
                    queue, (changes + int(bool(line and line != via)), steps + 1, there, via, hops)
                )
    return []


def _map(local: LocalQuery, get: Callable[[str], str]) -> list[SearchResult]:
    index = json.loads(get(_MAP + "citylist.json"))
    if not isinstance(index, dict) or not isinstance(index.get("citylist"), list):
        return []
    cities = [
        c
        for c in index["citylist"]
        if isinstance(c, dict) and str(c.get("cityname", "")).removesuffix("市") in local.regions
    ]
    if len(cities) != 1:
        return []
    item = cities[0]
    city = str(item["cityname"]).removesuffix("市")
    code, spell = str(item.get("adcode", "")), str(item.get("spell", ""))
    if not re.fullmatch(r"[0-9]{4,6}", code) or not re.fullmatch("[a-z]+", spell):
        return []
    url = f"{_MAP}{code}_drw_{spell}.json"
    data = json.loads(get(url))
    if (
        not isinstance(data, dict)
        or data.get("i") != code
        or city not in str(data.get("s"))
        or not isinstance(data.get("l"), list)
    ):
        return []
    return _metro(local, city, data["l"], url)


_METRO_HOST = "https://www.metroman.cn"


def _timetable(query: str, local: LocalQuery, get: Callable[[str], str]) -> list[SearchResult]:
    """Use a station's own published service-day table, never extrapolate from a terminal."""
    from bs4 import BeautifulSoup, SoupStrainer
    from pypinyin import lazy_pinyin

    city = next(
        (
            name
            for name in local.regions
            if re.search(re.escape(name) + r"市?(?:地铁|轨道交通)", query)
        ),
        local.regions[-1],
    )
    slug = "".join(lazy_pinyin(city))
    if not re.fullmatch("[a-z]{2,45}", slug):
        return []
    root = f"/cities/{slug}/stations"
    raw = get(_METRO_HOST + root)
    listing = BeautifulSoup(raw, "html.parser", parse_only=SoupStrainer(["a", "h1"]))
    if not listing.h1 or not listing.h1.get_text(strip=True).startswith(city):
        return []
    names: dict[str, set[str]] = defaultdict(set)
    target = local.route[0] if local.route else query
    for anchor in listing.select("a[href]"):
        name, path = anchor.get_text(strip=True), str(anchor["href"])
        if len(name) >= 2 and name in target and re.fullmatch(root + r"/[a-z0-9-]+", path):
            names[name].add(path)
    matches = [
        name for name in names if not any(name != other and name in other for other in names)
    ]
    explicit = [name for name in matches if name + "站" in target]
    if len(explicit) == 1:
        matches = explicit
    if len(matches) != 1 or len(names[matches[0]]) != 1:
        return []
    station = matches[0]
    url = _METRO_HOST + next(iter(names[station]))
    soup = BeautifulSoup(
        get(url), "html.parser", parse_only=SoupStrainer(["title", "h1", "article", "time"])
    )
    if (
        not soup.title
        or city not in soup.title.get_text()
        or not soup.h1
        or not soup.h1.get_text(strip=True).startswith(station)
    ):
        return []
    stamp = soup.select_one("time[datetime^='20'][datetime*='-']")
    day = str(stamp.get("datetime"))[:10] if stamp else ""
    snippets = []
    for card in soup.select("article.city-timetable-card"):
        if not card.h3:
            continue
        label = normalize_lines(card.h3.get_text(strip=True))
        if not label or (local.lines and re.split(r"[\s(（]", label)[0] not in local.lines):
            continue
        for table in card.select("table[aria-label]"):
            direction = str(table["aria-label"])
            if (
                not direction.endswith(("方向", "内环", "外环", "内圈", "外圈"))
                or len(direction) > 35
            ):
                continue
            for row in table.select("tbody tr"):
                if not row.th:
                    continue
                period = row.th.get_text(strip=True)
                clocks = []
                for t in row.select("td time[datetime]"):
                    stamp_text = str(t["datetime"])
                    offset = str(t.get("data-service-day-offset", "0"))
                    if re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", stamp_text) and offset in (
                        "0",
                        "1",
                    ):
                        clocks.append(("次日" if offset == "1" else "") + stamp_text)
                if not period or len(clocks) != 2:
                    continue
                priority = (direction.removesuffix("方向") in query, period in query)
                snippets.append(
                    (priority, f"{label}{direction}{period}首班{clocks[0]}、末班{clocks[1]}")
                )
    if not snippets:
        return []
    snippets.sort(key=lambda pair: pair[0], reverse=True)
    note = f"（{day}版）" if re.fullmatch(r"20\d\d-\d\d-\d\d", day) else ""
    return _result(
        f"{city}地铁{''.join(local.lines)}{station}站首末班车时刻表",
        url,
        "地铁通" + note + "，非实时。" + "。".join(text for _, text in snippets[:6]),
        "metroman",
    )


def _bus_state(raw: str, start: str, end: str) -> list[str]:
    """Use only public timetable fields. Adjacent towns can appear on the same page."""
    if not raw or len(raw) > 850_000:
        return []
    try:
        state = json.loads(raw)["props"]["pageProps"]["initialState"]
    except (KeyError, ValueError, TypeError, RecursionError):
        return []

    def matches(name: object, city: str) -> bool:
        return isinstance(name, str) and name in (city, city + "市", city + "镇", city + "县")

    if (
        not isinstance(state, dict)
        or not matches(state.get("fromCity"), start)
        or not matches(state.get("toCity"), end)
        or not isinstance(state.get("list"), list)
    ):
        return []
    rows: list[str] = []
    for trip in state["list"][:200]:
        if not isinstance(trip, dict):
            continue
        day, stamp, dep, arr = (
            str(trip.get(key) or "")
            for key in ("fromDate", "fromTime", "fromStationName", "toStationName")
        )
        if not re.fullmatch(r"\d{4}-\d\d-\d\d", day) or not re.fullmatch(
            r"(?:[01]\d|2[0-3]):[0-5]\d", stamp
        ):
            continue
        try:
            date.fromisoformat(day)
        except ValueError:
            continue
        if not all(re.fullmatch(r"[\w ()·（）\-]{2,36}", label) for label in (dep, arr)):
            continue
        if not all(
            matches(name, city) or (name == station and station.startswith(city))
            for name, city, station in (
                (trip.get("fromCityName"), start, dep),
                (trip.get("toCityName"), end, arr),
            )
        ):
            continue
        price = str(trip.get("fullPrice", ""))
        amount = f" 全价{price}元" if re.fullmatch(r"[1-9]\d{0,3}(?:\.\d{1,2})?", price) else ""
        line = f"{day} {stamp} {dep} 到 {arr}{amount}"
        if line not in rows:
            rows.append(line)
        if len(rows) >= 3:
            break
    return rows


def search(
    source: str, query: str, local: LocalQuery, get: Callable[[str], str]
) -> list[SearchResult]:
    if source not in indexes(query, local):
        return []
    if source == "metroman":
        return _timetable(query, local, get)
    if source == "amap_metro":
        return _map(local, get)
    from bs4 import BeautifulSoup, SoupStrainer
    from pypinyin import lazy_pinyin

    start, end = (s.removesuffix("市") for s in local.route)
    bus = source == "ctrip_bus"

    def city_for(station: str) -> str:
        return next(
            (r for r in local.regions if station.startswith(r) and len(station) - len(r) <= 4),
            station,
        )

    if not bus:
        start, end = start.removesuffix("站"), end.removesuffix("站")
    dep_city, arr_city = (start, end) if bus else (city_for(start), city_for(end))
    a, b = ("".join(lazy_pinyin(s)) for s in (dep_city, arr_city))
    if a == b or not all(re.fullmatch("[a-z]{2,48}", s) for s in (a, b)):
        return []
    url = (
        f"https://m.ctrip.com/html5/bus/schedule/{a}-{b}"
        if bus
        else f"https://hk.trip.com/trains/china/route/{a}-to-{b}/"
    )
    raw = get(url)
    if re.search(r"<title[^>]*>[^<]*(?:验证|驗證|验证码|访问异常)", raw):
        raise RuntimeError("captcha_or_verification: schedule")
    tags = ["title", "article", "script"] if bus else ["h1", "table"]
    soup = BeautifulSoup(raw, "html.parser", parse_only=SoupStrainer(tags))
    rows = []
    source_format = "html"
    if bus:
        if not soup.title or start + "到" + end not in soup.title.get_text(strip=True):
            return []
        data = soup.find("script", id="__NEXT_DATA__", src=False)
        if data and (rows := _bus_state(str(data.string or ""), start, end)):
            source_format = "page_state"
        for trip in [] if rows else soup.select("article.bus-list li.bus-list-li", limit=50):
            values = [
                trip.select_one(k) for k in (".time", ".from-station", ".to-station", ".price")
            ]
            if any(x is None for x in values):
                continue
            stamp, dep, arr, price = (x.get_text("", strip=True) for x in values if x is not None)
            if (
                not re.fullmatch(r"\d{2}:\d{2}", stamp)
                or not dep.startswith(start)
                or not arr.startswith(end)
            ):
                continue
            rows.append(f"{stamp} {dep} 到 {arr} {price}")
        title = start + "到" + end + "长途汽车大巴班次与票价"
    else:
        from opencc import OpenCC

        convert = OpenCC("t2s").convert
        if not soup.h1 or not convert(soup.h1.get_text(strip=True)).startswith(
            dep_city + "去" + arr_city + "高铁"
        ):
            return []
        day = ""
        for trip in soup.select("table.train-list-table tr", limit=60):
            row = convert(trip.get_text(" ", strip=True))
            if day_label := re.match(r"^\d+月\d+日", row):
                day = day_label[0]
                continue
            if (
                not day
                or "直达" not in row
                or start not in row
                or end not in row
                or row.index(start) >= row.index(end)
            ):
                continue
            if "高铁" in query and not re.search(r"\bG\d+\b", row):
                continue
            if "动车" in query and not re.search(r"\b[CDG]\d+\b", row):
                continue
            match = re.match(r"(\d\d:\d\d.{1,85}?\b[A-Z]\d+\b)", row)
            if match:
                rows.append(day + " " + match[1])
        title = start + "到" + end + ("高铁" if "高铁" in query else "火车") + "直达班次"
    if not rows:
        return []
    result = _result(
        title, url, "页面班次示例，出行前请核对乘车日期。" + "；".join(rows[:3]), source
    )
    result[0].trace["schedule_format"] = source_format
    return result
