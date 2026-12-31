"""Constrained article discovery and first-party reading for the Chinese directory.

The offline artefact contains citations and a word index. Unlicensed page prose is
only used while processing the current response. The same allowlist and parser
are applied to the build, live articles and directory updates.
"""

from __future__ import annotations

import hashlib
import html
import re
from dataclasses import dataclass, field
from functools import lru_cache
from typing import TYPE_CHECKING, Any
from urllib.parse import quote, urljoin, urlsplit

from guanlan.web import zh_evidence
from guanlan.web.zh_normalize import normalize

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator

    from bs4 import BeautifulSoup, Tag


@dataclass(frozen=True)
class Site:
    article: str
    directory: str
    link: str
    content: str
    topic: str = ""
    summary: str = ""
    container: str = ""
    discover_related: bool = True
    separate_answers: bool = False
    encoded_html: bool = False
    chapters: str = ""
    page_heading: str = ""
    page_topic: str = ""
    link_title: str = ""
    inline_posts: bool = False
    literal_body: bool = False
    allow_direct: bool = False
    listing_title: str = ""
    listing_limit: int = 160
    named_chapters: bool = False
    author_only: bool = False
    standalone_faq: bool = False
    traditional: bool = False
    guide_parent_label: bool = False
    inline_related: bool = False

    @property
    def accepts_article_seed(self) -> bool:
        return not self.directory or self.allow_direct


def _traditional(path: str, content: str, topic: str = "", *, heading: str = "h1") -> Site:
    """Single, reviewed articles. Never infer a subject from a multi-topic host."""
    return Site(
        path, "", "", content, topic,
        discover_related=False, page_heading=heading, traditional=True,
    )


@lru_cache(maxsize=1)
def _converter() -> Any:
    from opencc import OpenCC

    return OpenCC("t2s")


def _simplify(text: str) -> str:
    """Bound work on punctuation-free text, leaving URLs and markup untouched."""
    converter = _converter()
    return "".join(converter.convert(text[i:i + 512]) for i in range(0, len(text), 512))


_HAN_PATH = r"(?:%E[4-9](?:%[89AB][0-9A-F]){2})"

# Only origin-relative, public paths. No open redirects, search pages,
# parameters copied from a query, user profiles or account APIs.
SITES = {
    "www.spca.org.tw": _traditional(
        r"/post/[a-z-]{4,70}", ".post-full-content", heading="h1.post-full-title",
    ),
    "www.jurassiceah.tw": _traditional(
        r"/article-detail\.php\?id=[0-9]{1,6}", "article.page-block",
    ),
    "royalveterinarycenter.com": _traditional(
        r"/zh/care-sheets/[a-z-]{3,55}", "main .section-padding",
    ),
    "www.rmzxw.com.cn": Site(
        r"/c/20\d\d-\d\d-\d\d/\d{4,9}\.shtml", "", "", ".text_box", "文玩",
        discover_related=False, page_heading="#hh.Content_title",
    ),
    "www.shufa.org.cn": Site(
        r"/ketang/\d{2,6}\.html", "", "", ".cqn-cimg", "书法",
        discover_related=False, page_heading=".cqn-t h1",
    ),
    "kyzq.gov.cn": Site(
        r"/kyzq/20\d\d-\d\d/\d\d/article_\d+\.html", "", "", "#mainText", "婴儿用品",
        discover_related=False, page_heading="h1",
    ),
    "xingfuzhuazhua.com": Site(
        r"/(?:gecko|parrot|turtle|exotic-pet[s]?|tortoise|pet-winter)-[a-z0-9-]{8,96}/",
        "", "", ".entry-content", "异宠", discover_related=False, page_heading="h1.entry-title",
        inline_related=True,
    ),
    "careforbirds.com": _traditional(
        rf"/20[0-9]{{2}}/[01][0-9]/[0-3][0-9]/{_HAN_PATH}{{3,17}}(?:%EF%BC%9F)?/",
        ".entry-content", heading="h1.entry-title",
    ),
    "www.owlgeckonotes.com": _traditional(
        rf"/{_HAN_PATH}{{4,18}}/", ".post-entry", heading="h1.entry-title",
    ),
    "taiwan.insect.tw": _traditional(
        r"/web/service/qa_in\.jsp\?cp_no=CP[0-9]{13}&dm_no=DM[0-9]{13}",
        ".qa_list_area", heading="title",
    ),
    "www.dancesoul.com.tw": _traditional(r"/[a-z-]{6,70}/", ".entry-content", "街舞"),
    "totemker.weebly.com": _traditional(
        r"/firsthand-experience/[0-9]{1,4}", ".blog-content", heading="title",
    ),
    "style.sina.com.cn": Site(
        r"/col/collectibles/20[0-9]{2}-[01][0-9]-[0-3][0-9]/[0-9]{6,15}\.shtml",
        "", "", "#artibody", page_heading="h2", discover_related=False,
    ),
    "guitar.rothcold.me": Site(
        r"/lessons/[0-9]{2}[ab]?", "", "", "article.prose", "吉他",
        chapters="guide", guide_parent_label=True, page_heading="h1", discover_related=False,
    ),
    "twtagcoffee.com": Site(
        r"/20[0-9]{2}/[01][0-9]/[0-3][0-9]/[a-z0-9-]{3,90}/", "", "", ".tc-grind", "咖啡",
        page_heading="h1", chapters="guide", discover_related=False, traditional=True,
    ),
    "wataaaame.github.io": Site(
        r"/posts/learn/coffee/brew/[a-z_]{2,60}/", "", "", ".post-content", "咖啡",
        page_heading="header.post-header h1", chapters="guide", guide_parent_label=True,
        discover_related=False,
    ),
    "mono.windmori.com": Site(
        r"/zh/journal/[a-z0-9-]{4,95}/", "", "", "main.journal-article .journal-body",
        page_heading="h1", chapters="guide", discover_related=False,
    ),
    "www.funcinating.com": Site(
        r"/zh-[a-z]{2}/blogs/guides/[a-z0-9-]{4,90}", "", "", ".funcinating-article__body",
        page_heading="h1", chapters="guide", guide_parent_label=True, discover_related=False,
    ),
    "www.cometrue-coffee.com": _traditional(
        r"/blog/[a-z0-9-]{3,70}\.amp", ".s-blog-body", "咖啡", heading="title",
    ),
    "blog.pinkoi.com": _traditional(
        r"/tw/[a-z-]{2,35}/[0-9]{3,8}-[a-z0-9-]{2,85}/", ".entry-content",
    ),
    "www.ylanzi.com": Site(
        r"/story/[1-9][0-9]{1,6}", "", "", "#story-detail .content",
        page_heading="h1", discover_related=False,
    ),
    "www.sheygo.com": Site(
        rf"/blogs/{_HAN_PATH}{{2,12}}/{_HAN_PATH}{{2,15}}(?:-{_HAN_PATH}{{1,10}})?",
        "", "", ".article-template__content", discover_related=False, page_heading="h1",
    ),
    "web.ntpu.edu.tw": _traditional(
        r"/~jasonchen/sports_classroom/badminton_classroom/bt_[a-z_]{3,50}\.htm",
        "body", "羽毛球", heading="title",
    ),
    "www.montbell.com.tw": _traditional(
        rf"/pages/{_HAN_PATH}{{2}}[0-9]{{3}}", ".custom_page", heading="title",
    ),
    "blog.decathlon.tw": _traditional(
        r"/deng-shan(?:-[a-z0-9]{1,12}){2,28}", ".sphere-content-renderer", "登山",
    ),
    "www.crazyforsnow.com": Site(
        rf"/ski-journal/{_HAN_PATH}{{2,16}}(?:[a-z]+(?:-[a-z]+)?|%EF%BC%9F)?",
        r"/ski-journal",
        'a[href*="ski-journal/"]',
        # Only the first of adjacent responsive copies, plus regular sections.
        '[data-framer-name="Testimonials"] > div:not(.ssr-variant + .ssr-variant)',
        "滑雪",
        link_title="h2",
        page_heading='[data-framer-name="Hero"] h1',
        discover_related=False,
        traditional=True,
    ),
    "www.lanling.gov.cn": Site(
        r"/info/[1-9][0-9]{2,5}/[1-9][0-9]{3,7}\.htm",
        "", "", "#vsb_content_2", discover_related=False, page_heading="title",
    ),
    "tyj.xinjiang.gov.cn": Site(
        r"/xjtyj/c[0-9]{6}/20[0-9]{4}/[0-9a-f]{32}\.shtml",
        "", "", ".conTxt", discover_related=False, page_heading="h1",
    ),
    "www.hp.gov.cn": Site(
        r"/gzjg/jz/[a-z]{3,16}/xxgk/content/post_[1-9][0-9]{4,8}\.html",
        "", "", "#zhengwen", discover_related=False, page_heading="h1",
    ),
    "www.sanguosha.com": Site(
        r"/news/20[0-9]{6}_[0-9]{3,6}_[0-9]{3,6}",
        "", "", ".detai-content", "三国杀", discover_related=False, page_heading=".detail-title",
    ),
    "www.smkfh.com": Site(
        r"/[a-z0-9]+(?:-[a-z0-9]+){5,32}/",
        r"/category/shou-chong-ka-fei/(?:much/[1-9][0-9]?/)?",
        "article h2 a[href]",
        ".main-article",
        "手冲咖啡",
        discover_related=False,
        allow_direct=True,
    ),
    "www.uganda-coffee.com": Site(
        r"/blogDetail/[1-9][0-9]{2,4}", "", "", ".blogDetail-html",
        discover_related=False, page_heading="h1",
    ),
    "finance.sina.com.cn": Site(
        r"/tech/roll/20[0-9]{2}-[01][0-9]-[0-3][0-9]/doc-[a-z0-9]{10,20}\.shtml",
        "", "", "#artibody", discover_related=False, page_heading="h1",
    ),
    "msn.finance.sina.com.cn": Site(
        r"/ssxf/20[0-9]{6}/[0-9]{9,12}\.html", "", "", "#artibody",
        discover_related=False, page_heading="h1",
    ),
    "chanshi123.com": Site(
        r"/yingwu/[1-9][0-9]{2,6}",
        r"/yingwu(?:/page/[1-9][0-9]?)?",
        "article h2.entry-title a[rel~=bookmark]",
        "div.entry-content",
        "鹦鹉",
        summary=".entry-excerpt",
        container="article",
        page_heading="h1.page-title",
        listing_title=(
            r"^(?!.*(?:百科|视频|价格|行情|值钱|图鉴|品种介绍|疾病|生病|感染|用药|治疗|风水|说法|交易))"
            r".*(?:饲养|怎么|如何|训练|方法|指南|技巧|互动|叫声|行为|环境|笼子|安家|禁忌|注意|新手)"
        ),
        discover_related=False,
    ),
    "pigeon.cn": Site(
        r"/faq/qadetail\.html\?id=[1-9][0-9]{0,5}",
        "",
        "",
        "div.content-main > div[data-gs-group]",
        "贝亲",
        page_heading="div.content-main > h2",
        standalone_faq=True,
        discover_related=False,
    ),
    "m.airmb.com": Site(
        r"/(?:html|xingyue)/[1-9][0-9]{3,6}\.html",
        "",
        "",
        ".article-detail .content",
        "文玩",
        page_heading="h1",
        discover_related=False,
    ),
    "onj.lccmw.com": Site(
        r"/[a-z]{3,12}\.html",
        "",
        "",
        "div.content",
        page_heading="h1",
        discover_related=False,
    ),
    "www.huaihua.gov.cn": Site(
        r"/nyncj/c[0-9]{6}/[0-9]{6}/[a-f0-9]{32}\.shtml",
        "",
        "",
        "div.p_box",
        "养鸟",
        page_heading=".article_box h2",
        discover_related=False,
    ),
    "www.chen-xiang.com": Site(
        r"/zhishi/[1-9][0-9]{0,5}\.html",
        r"/zhishi/(?:index_[1-9][0-9]{0,2}\.html)?",
        "ul.articleCon h2 a[title]",
        "div.art_area",
        "沉香",
        "p.info",
        "li",
        listing_title=r"^(?!.*(?:升值|功效|价格|疗效|风水)).*(?:炉|熏|焚|香粉|打篆|隔火|香灰|用法|保养|保存|养护|盘玩|佩戴|清理|防潮)",
        discover_related=False,
    ),
    "www.starbucks.com.cn": Site(
        r"/coffee-blog/[a-z-]+/",
        "",
        "",
        "section.body",
        "咖啡",
        page_heading="h1",
        discover_related=False,
    ),
    "beiyecoffee.com": Site(
        r"/learning-center/map/[a-z-]+\.html",
        "",
        "",
        "article.map-reading,article.concept-text",
        "咖啡",
        page_heading="h1",
        discover_related=False,
    ),
    "i.ifeng.com": Site(
        r"/c/[a-zA-Z0-9]{11}",
        "",
        "",
        "article .articleText",
        page_heading="h1",
        discover_related=False,
    ),
    "www.hanfuge.com": Site(
        r"/[1-9][0-9]{1,6}\.html",
        # 手作学院、汉服搭配
        r"/category/(?:%e6%89%8b%e4%bd%9c%e5%ad%a6%e9%99%a2|%e6%b1%89%e6%9c%8d%e6%90%ad%e9%85%8d)",
        "h2.item-heading a[href]",
        ".wp-posts-content",
        "汉服",
        ".item-excerpt",
        "posts",
        page_heading="h1.article-title",
        discover_related=False,
    ),
    "www.imuyi.com": Site(
        r"/c/[0-9]{5,11}\.html",
        r"/ciwei/",
        "ul.muyi-list h2 a",
        ".muyi-article",
        "刺猬",
        listing_title=r"非洲|迷你|宠物",
        discover_related=False,
    ),
    "www.shufawang.cn": Site(
        r"/ybjx/[a-f0-9]{32}\.html",
        r"/ybjx/",
        'a[rel~="bookmark"][title]',
        "article#content",
        "硬笔书法",
    ),
    "edu.sdnews.com.cn": Site(
        r"/subject/[0-9]{1,4}-[a-z0-9]{3,12}\.html",
        "",
        "",
        "div.news-detail",
        page_heading="h1.news-name",
        discover_related=False,
    ),
    "shexam.xawl.edu.cn": Site(
        r"/info/[0-9]{4}/[0-9]{3,7}\.htm",
        "",
        "",
        "#vsb_content .v_news_content",
        "书法",
        page_heading=".title_box",
        discover_related=False,
    ),
    "finance.sina.cn": Site(
        r"/[0-9]{4}-[0-9]{2}-[0-9]{2}/detail-[a-z0-9]{12,24}\.d\.html",
        "",
        "",
        "article.art_box .art_content",
        page_heading="h1",
        discover_related=False,
    ),
    "www.turtle-sir.com": Site(
        r"/technology/siyang/[1-9][0-9]{0,5}\.html",
        r"/technology/0-[1-9][0-9]{0,2}\.html",
        ".news h4 a[title]",
        ".content_text",
        "养龟",
        listing_title=r"造景|喂食|换水|环境|冬眠|饲养|养殖|养护|温度|过滤|开食|水质|食物|水深|晒台|搭建",
    ),
    "www.thepaper.cn": Site(
        r"/news[Dd]etail_forward_[1-9][0-9]{4,9}",
        "",
        "",
        "div[class^=cententWrap__]",
        page_heading="h1[class^=title__]",
        discover_related=False,
    ),
    "bbs.newwise.com": Site(
        r"/thread-[1-9][0-9]{3,9}-1-1\.html",
        "",
        "",
        # Direct link on the original post. Replies use redirect links.
        "#postlist > div[id^=post_]:has(div.pi strong a[href^='thread-']) td.t_f",
        "模型",
        page_heading="#thread_subject",
        discover_related=False,
        author_only=True,
    ),
    "www.youjiao.com": Site(
        r"/e/[0-9]{8}/[0-9a-f]{13}\.shtml",
        r"/(?:kjja/jiaoan/(?:[xzd]bqtja|tbja)|sejy/(?:zaojiao|jtjy))/(?:index_\d{1,2}\.shtml)?",
        ".bk-item .ft16 a[title]",
        "div.content",
        "幼儿教育",
        listing_title=r"亲子活动|游戏|阅读|绘本|共读",
        discover_related=False,
        allow_direct=True,
        page_heading="h1.ft20",
    ),
    "cunlema.cn": Site(
        r"/game/[a-z0-9-]{2,118}",
        "",
        "",
        "main.read",
        "桌游规则",
        page_heading="main.read h1",
        chapters="details",
        named_chapters=True,
        discover_related=False,
    ),
    "www.zhibojiaoshi.com": Site(
        r"/guides/[a-z0-9][a-z0-9-]{2,110}",
        r"/guides",
        'a.article-card:not([data-category="吉他谱"])',
        ".prose-custom",
        "吉他",
        discover_related=False,
        link_title="h2",
        listing_limit=300,
    ),
    "i.lvshiminglu.com": Site(
        r"/blog/[1-9]\d{2,5}\.html",
        r"/archives/",
        ".archives-group article a[href^='/blog/']",
        "section.article-content",
        "羽毛球",
        discover_related=False,
        listing_title=r"羽毛球|羽球|球拍",
    ),
    "www.joiebaby.com.cn": Site(
        r"/knowledge/[a-z][a-z0-9-]{12,140}/",
        r"/knowledge/(?:anquanzuoyi|canyi|yaoyi|yingertilan|yingertuiche|youxichuang)/(?:page/[2-9]/)?",
        "h3.entry-title a",
        ".td-post-content",
        "婴儿用品",
        discover_related=False,
        listing_title=r"推车|童车|座椅|餐椅|摇椅|婴儿车|安全椅|提篮|婴儿床|游戏床|婴儿背带",
    ),
    "hetaobiaomei.com": Site(
        r"/faq/(?:care|selection|beginner|risks)(?:\?page=(?:[2-9]|[1-9][0-9]))?",
        "",
        "",
        "main",
        "文玩核桃",
        discover_related=False,
        chapters="details",
        page_heading="main h1",
    ),
    "www.jsmsj.org.cn": Site(
        r"/m/view\.php\?aid=[1-9][0-9]{0,7}",
        "",
        "",
        ".blog-content",
        "文玩",
        discover_related=False,
        page_heading="h3.am-article-title",
    ),
    "guzi.acgfuns.net": Site(
        r"/zh/glossary",
        "",
        "",
        "main#main",
        "谷圈",
        discover_related=False,
        page_heading="h1",
    ),
    "age06.edu.sh.cn": Site(
        r"/age06web/home/content/20[0-9]{2}/[1-9][0-9]{17,19}\.html",
        "",
        "",
        ".details-content",
        discover_related=False,
        literal_body=True,
        page_heading=".center-title",
    ),
    "shufa.pku.edu.cn": Site(
        r"/btwf/[a-z0-9]{6,24}\.htm",
        "",
        "",
        ".div_19",
        "书法",
        discover_related=False,
        page_heading="h2.h_3",
    ),
    "www.sfrx.cn": Site(
        r"/html/20[0-9]{2}/[a-z]{2,10}_[0-9]{4}/[1-9][0-9]{1,6}\.html",
        "",
        "",
        ".Article_Content",
        "书法",
        discover_related=False,
        page_heading="h1",
    ),
    "m.21jingji.com": Site(
        r"/article/20[0-9]{6}/herald/[a-f0-9]{32}\.html",
        "",
        "",
        ".txtContent .main_content",
        discover_related=False,
        page_heading="h1",
    ),
    "www.51ldb.com": Site(
        r"/shsldb/ms/content/[a-f0-9]{32}\.html",
        "",
        "",
        ".article_content .content",
        discover_related=False,
        page_heading=".article_title",
    ),
    "collection.sina.com.cn": Site(
        r"/wwzx/(?:[0-9]{8}/[0-9]{10,13}|20[0-9]{2}-[0-9]{2}-[0-9]{2}/doc-[a-z]{3,14}[0-9]{5,13})\.shtml",
        "",
        "",
        "#artibody",
        discover_related=False,
        page_heading="#J_Article_Wrap h2",
    ),
    "m.cnacs.net.cn": Site(
        r"/[0-9]{1,3}/20[0-9]{4}/[0-9]{1,6}\.html",
        "",
        "",
        ".NewsText",
        "香道",
        discover_related=False,
        page_heading=".NewsTit h5",
    ),
    "www.shufaedu.com": Site(
        r"/html/[0-9]{12,15}\.html",
        "",
        "",
        ".new_text",
        "书法",
        discover_related=False,
        page_heading="h1.title",
    ),
    "m.guokr.com": Site(
        r"/article/[0-9]{5,8}",
        "",
        "",
        "#js_content",
        discover_related=False,
        page_heading="h1",
    ),
    "rule.zhibinai.cn": Site(
        r"/games/bga/[a-z0-9-]{1,72}\.html",
        r"/assets/js/bga-index\.js",
        "",
        "article .rule-body",
        "桌游规则",
        discover_related=False,
        page_heading="article h1",
    ),
    "www.dansewudao.com": Site(
        r"/(?:hop/knowledge|content)/[1-9][0-9]{2,6}\.html",
        "",
        "",
        ".news_nr_con",
        discover_related=False,
        page_heading=".news_content h3, h1",
    ),
    "pinaland.cn": Site(
        r"/archives/[a-z0-9][a-z0-9-]{3,96}\.html",
        "",
        "",
        "div.articleBody",
        "摄影",
        discover_related=False,
        page_heading="h1.post-title",
    ),
    "www.enjoying3d.com": Site(
        r"/wenda\.php\?id=[1-9][0-9]{0,5}",
        r"/wenda\.php\?(?:p=[2-9][0-9]?&)?sid=[12]",
        ".wenda-box .box-con a[href*='wenda.php?id=']",
        ".wenda-detail-box .result",
        "模型手办",
        discover_related=False,
        page_heading=".wenda-detail-box h1",
        listing_title=(
            r"^(?!.*(?:多少钱|价格|贵吗|推荐|能买|哪里|行业|赚钱|电商|市场|代工|"
            r"头条|[Bb]站|加盟|费用)).*(?:养护|保养|维护|保存|存放|护理|制作|材料|工具|"
            r"打包|打磨|雕刻|上色|修复|防尘|防潮|清洗|清洁|胶水|原型|暴晒|变色|发黄|掉色|"
            r"老化|保质|打印|携带|涂装|区别|定制|比例|手工|油漆|喷涂|变形|改色|发粘|"
            r"修补|补色|除尘|拼装|寿命|摆放|色差|组装|保管|运输)"
        ),
    ),
    "www.yjbys.com": Site(
        r"/edu/(?:jiewu|jazz|yumaoqiu|yizhikecheng|huwai|shengyueqiyue|yueqi)/[1-9][0-9]{3,6}\.html",
        r"/edu/(?:jiewu|jazz|yumaoqiu|yizhikecheng|huwai|shengyueqiyue|yueqi)/",
        ".main-left a[href]",
        ".article .content",
        allow_direct=True,
        listing_title=(
            r"^(?!.*(?:论文|开题|说课|学校|可行性|受伤|危险|空翻|头转|损伤|疾病|骨折|计划书|致辞|策划))"
            r".*(?:街舞|舞步|爵士舞|机械舞|地板舞|舞蹈|羽毛球|吉他|游戏|亲子|登山|徒步|滑雪)"
        ),
    ),
    "www.chongwunet.com": Site(
        r"/(?:qita/cwhd|cwxy/shougong|cwn/(?:hpyw|xfyw|afxyw)|cwshe/ymshe)/(?:wd|zs)/[1-9][0-9]{2,6}",
        r"/(?:qita/cwhd|cwxy/shougong|cwn/(?:hpyw|xfyw|afxyw)|cwshe/ymshe)/(?:wd|zs)(?:/new_[1-9][0-9]?)?",
        "li.item .info p.title a[href]",
        # Each recommendation below the article repeats .content-detail.
        "h1.content-title + .content-detail",
        "宠物",
        "p.desc",
        ".info",
        discover_related=False,
        listing_title=(
            r"^(?!.*(?:价格|钱|买卖|商家|交易|抓捕|抓野|捕捉|中毒|危险|咬|红肿|拉稀|积食|"
            r"药|病|毒|感染|症状|受伤|急救|呕吐|死|流血|冬眠|法律|犯法|保护动物))"
            r"(?=.*(?:守宫|鹦鹉|玉米蛇|迷你刺猬|宠物刺猬|非洲刺猬)).*"
            r"(?:训练|上手|饲养|温度|饲育|手养|活跃|环境|布置|笼|互动|学说话|躲避|栖木|垫材|"
            r"区别|区分|分辨|辨别|性格|习性|挑选|新手|入门|喜欢|亲人|洗澡|玩具|好养|怎么养|寿命)"
        ),
    ),
    "www.vso.com.cn": Site(
        r"/(?:huodong/(?:niandushengdian|chongwudian|top)|richang/(?:xunyang|qingjie|ceping)|"
        r"news/(?:kandian|kuaibao|roll)|zixun/quwen|chengshi/guangxi|wenda/niaolei)"
        r"/(?:20[0-9]{2}-[0-9]{2}-[0-9]{2}/)?[0-9]{5,8}\.html",
        "",
        "",
        ".entry-content",
        discover_related=False,
        page_heading="h1",
    ),
    "www.qingdaonews.com": Site(
        r"/wap/20[0-9]{2}-[0-9]{2}/[0-9]{2}/content_[0-9]{6,9}\.htm",
        "",
        "",
        "#text.article",
        discover_related=False,
        page_heading="h1.title",
    ),
    "www.shufazi.cn": Site(
        r"/blog/\?id=[1-9][0-9]{0,5}",
        r"/blog/\?cate=4(?:&page=[1-9][0-9]?)?",
        "h3 a[href*='?id=']",
        ".article-content",
        "书法",
        discover_related=False,
        page_heading="h2.article-title",
        listing_title=(
            r"^(?!.*(?:每日一字|题画|国画)).*"
            r"(?:入门|书法|毛笔|写字|笔法|临帖|楷书|行书|书写|草书|隶书|用笔|落款|用墨|学书|运笔|章法|执笔|题款|篆刻|线条)"
        ),
    ),
    "www.hzpt.edu.cn": Site(
        r"/Education/[a-f0-9]{2}/[a-f0-9]{2}/c(?:2855|2860|2875)a[0-9]{4,8}/page\.htm",
        r"/Education/(?:qzhdal|jklyhdal|hwhdsyhdal)/list\.htm",
        "span.news_title a[href*='/page.htm']",
        ".wp_articlecontent",
        "亲子游戏",
        discover_related=False,
        page_heading="h1.arti_title",
    ),
    "yjzx.hdyz.edu.cn": Site(
        r"/info/\d+/\d+\.htm",
        "",
        "",
        ".v_news_content",
        "亲子游戏",
        discover_related=False,
        chapters="numbered",
        page_heading="h1.c-title",
    ),
    "sub3.dlust.edu.cn": Site(
        r"/kjtyb/detail\.html\?id=\d+",
        "",
        "",
        "#detail_content",
        "羽毛球",
        discover_related=False,
        page_heading="h2",
    ),
    "tyb.xisu.edu.cn": Site(
        r"/info/[0-9]{4}/[0-9]{4,6}\.htm",
        "",
        "",
        "#vsb_content .v_news_content",
        discover_related=False,
        page_heading="h3",
    ),
    "www.shcn.gov.cn": Site(
        r"/col[0-9]{2,7}/20[0-9]{6}/[0-9]{5,11}\.html",
        "",
        "",
        "#ivs_content",
        "亲子阅读",
        discover_related=False,
        page_heading="h4.text-center",
    ),
    "sdmh.sdnu.edu.cn": Site(
        r"/info/[0-9]{4}/[0-9]{4,6}\.htm",
        "",
        "",
        ".v_news_content",
        "亲子阅读",
        discover_related=False,
        page_heading="h4",
    ),
    "zdyey.zju.edu.cn": Site(
        r"/20[0-9]{2}/[0-9]{4}/c[0-9]{2,8}a[0-9]{4,9}/page\.htm",
        "",
        "",
        "#Contents",
        "亲子阅读",
        discover_related=False,
        page_heading="h1.arti_title",
    ),
    "gh.scnu.edu.cn": Site(
        r"/redbud/a/20[0-9]{6}/[0-9]{2,6}\.html",
        "",
        "",
        "#cont",
        "亲子阅读",
        discover_related=False,
        page_heading="h1",
    ),
    "yey.xzyz.edu.cn": Site(
        r"/info/[0-9]{4}/[0-9]{4,6}\.htm",
        "",
        "",
        ".content-content .v_news_content",
        "亲子活动",
        discover_related=False,
        page_heading="div.content-list .content h3",
    ),
    "www.tccu.edu.cn": Site(
        r"/tyb/20[0-9]{2}/[0-9]{4}/c[0-9]{2,8}a[0-9]{3,9}/page\.htm",
        "",
        "",
        ".wp_articlecontent",
        discover_related=False,
        page_heading="h1",
    ),
    "www.tsvc.edu.cn": Site(
        r"/tyb/info/[0-9]{4}/[0-9]{4,6}\.htm",
        "",
        "",
        "#vsb_content_2 .v_news_content",
        discover_related=False,
        page_heading="h2",
    ),
    "m.thepaper.cn": Site(
        r"/newsDetail_forward_[0-9]{6,9}",
        "",
        "",
        "div[class^='cententWrap__']",
        discover_related=False,
        page_heading="h1",
    ),
    "www.zhuoyouku.com": Site(
        r"/rulebook/rule_[a-z0-9_]{2,80}",
        r"/rulebook",
        "main li a[href^='/rulebook/rule_']",
        "article > div:has(h1), article > section > div",
        "桌游规则",
        discover_related=False,
        link_title="strong + span, strong",
    ),
    "www.beijing.gov.cn": Site(
        r"/renwen/sy/whkb/20[0-9]{4}/t20[0-9]{6}_[0-9]{6,9}\.html",
        "",
        "",
        "#mainText",
        "亲子游戏",
        discover_related=False,
        page_heading="h1",
    ),
    "www.xiongan.gov.cn": Site(
        r"/20[0-9]{2}-[01][0-9]/[0-3][0-9]/c_[0-9]{9,13}\.htm",
        "",
        "",
        ".main-content-box",
        discover_related=False,
        page_heading="title",
    ),
    "www.bjmy.gov.cn": Site(
        r"/zwgk/ztbd/myqscztxyjg/ztfxts/20[0-9]{4}/t20[0-9]{6}_[0-9]{5,9}\.html",
        "",
        "",
        ".wz_article .TRS_UEDITOR",
        "消费提示",
        discover_related=False,
        page_heading="title",
    ),
    "blog.sina.com.cn": Site(
        r"/s/blog_[0-9a-z]{16,19}\.html",
        "",
        "",
        "#articlebody .articalContent",
        discover_related=False,
        page_heading="h2.titName",
    ),
    "www.sichongbao.cn": Site(
        r"/blog/(?!care)[a-z][a-z0-9-]{4,88}",
        "",
        "",
        ".blog-show__body",
        discover_related=False,
        page_heading="h1.blog-show__title",
    ),
    "www.pwsannong.com": Site(
        r"/booklib/wenda/detail\?ID=[1-9][0-9]{3,6}&SiteID=123",
        "",
        "",
        ".txt-answer .con",
        page_heading=".m-answer .tit h3 a",
        page_topic=".m-answer .tit span",
        discover_related=False,
    ),
    "www.9610.com": Site(
        r"/xiezi/(?!index\.)[a-z]{3,12}\.htm",
        r"/xiezi/zuozi\.htm",
        ".wrap a",
        ".wrap > p:nth-of-type(2)",
        "书法",
        discover_related=False,
        page_heading='.wrap p font[size="6"]',
    ),
    "games.sina.com.cn": Site(
        r"/zysj/news/[0-9]{8}/[1-9][0-9]{0,6}\.html",
        "",
        "",
        ".tex_a",
        "桌游",
        discover_related=False,
        page_heading="h2",
    ),
    "wglj.gz.gov.cn": Site(
        r"/ggfw/whl/whcgylb/content/post_[0-9]{7,9}\.html",
        r"/ggfw/whl/whcgylb/",
        ".page-list li a[title$='文化馆情况一览表'], .page-list li a[title$='公共文化设施目录']",
        ".listpage .content",
        "广州公共文化设施",
        discover_related=False,
        chapters="table",
    ),
    "www.samr.gov.cn": Site(
        r"/xw/(?:sj|zj|mtjj)/art/20[0-9]{2}/art_[a-f0-9]{32}\.html",
        "",
        "",
        ".Three_xilan_07#zoom",
        "消费提示",
        page_heading=".Three_xilan_03",
        discover_related=False,
    ),
    "scjg.hubei.gov.cn": Site(
        r"/zfxxgk/fdzdgknr/zdly/cpzl/20[0-9]{4}/t20[0-9]{6}_[0-9]{5,9}\.shtml",
        r"/zfxxgk/fdzdgknr/zdly/cpzl/(?:index_[1-9][0-9]?\.shtml)?",
        ".info-list li a[title*='消费']",
        "#article-box",
        "消费提示",
        page_heading=".article h2",
        discover_related=False,
        allow_direct=True,
    ),
    "scjgj.gz.gov.cn": Site(
        r"/zmhd/cjwt/kpxc/content/post_[1-9][0-9]{5,8}\.html",
        r"/zmhd/cjwt/kpxc/(?:index_[1-9][0-9]?\.html)?",
        ".news_list li a[title*='提示'], .news_list li a[title*='选购']",
        "#zoomcon",
        "消费提示",
        page_heading=".content_title",
        discover_related=False,
        allow_direct=True,
    ),
    "www.shhk.gov.cn": Site(
        r"/xwzx/[0-9]{6}/[0-9]{9}/20[0-9]{6}/[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}\.html",
        "",
        "",
        "#ivs_content",
        "",
        page_heading="h1#title",
        discover_related=False,
    ),
    "scjgj.wuhan.gov.cn": Site(
        r"/zwgk_65/fdzdgk/gysyjs/cpzl/jdjc/[0-9]{6}/t[0-9]{8}_[0-9]{5,9}\.shtml",
        r"/zwgk_65/fdzdgk/gysyjs/cpzl/jdjc/(?:index_[1-9][0-9]?\.shtml)?",
        ".info-list li a[title*='消费提示']",
        "#bfArticleContent",
        "消费提示",
        discover_related=False,
    ),
    "www.frontstreetcoffee.com.cn": Site(
        r"/a[1-9][0-9]{0,6}",
        r"/list-(?:2|6|9)(?:-[1-9][0-9]{0,2})?",
        ".qj-news-list .qj-news-body h3 a",
        ".qj-detail-content",
        "咖啡",
        "p",
        ".qj-news-body",
    ),
    "www.8264.com": Site(
        r"/wenda/[1-9][0-9]{1,6}\.html",
        r"/wenda/list-0-10000[0-9]{3}-[1-9][0-9]{0,2}\.html",
        ".answerlistbox > .asklist .al-hd > a",
        ".answerone .answer_r_box .editable_content.bigyw",
        summary=".answergoodcon .editable_content",
        container=".asklist",
        discover_related=False,
        separate_answers=True,
    ),
    "www.meipian.cn": Site(
        r"/[a-z0-9]{7,10}",
        "",
        "",
        "article section",
        discover_related=False,
        encoded_html=True,
    ),
    "www.maigoo.com": Site(
        r"/goomai/[1-9][0-9]{2,8}\.html",
        r"/goomai/list_[1-9][0-9]{0,6}\.html",
        ".articlelist a.title",
        ".articlecont",
        "",
        ".description",
        "div",
    ),
    "news.wtu.edu.cn": Site(
        r"/info/[1-9][0-9]{3}/[1-9][0-9]{3,6}\.htm",
        "",
        "",
        ".v_news_content",
        "汉服",
        discover_related=False,
        page_heading="h1",
    ),
    "www.aihanfu.com": Site(
        r"/wen/[1-9][0-9]{0,7}/",
        r"/zhishi/(?:jianjie|zhizuo|xuangou)(?:-[0-9]{1,3})?/",
        "article h3 a",
        "#main_article .arc_body",
        "汉服",
        ".news_txt",
        "article",
    ),
    "bbs.badmintoncn.com": Site(
        r"/thread-[1-9][0-9]{1,9}-1-1\.html",
        r"/forum\.php\?mod=forumdisplay&fid=18&filter=digest&digest=1(?:&page=[1-9][0-9]{0,2})?",
        "a.xst",
        "td.t_f",
        "羽毛球",
    ),
    "sspai.com": Site(
        r"/post/[1-9][0-9]{3,6}",
        "",
        "",
        "article.normal-article .article__main__content",
        page_heading="article.normal-article h1.article__header__title",
        discover_related=False,
    ),
    "www.fobao.cn": Site(
        r"/xiangdao/show-[1-9][0-9]{0,7}\.html",
        r"/xiangdao/list-(?:890|886|1124)(?:-[1-9][0-9]{0,2})?\.html",
        "a",
        "#content #article",
        "香道",
        allow_direct=True,
    ),
    "www.xiaokeai.com": Site(
        r"/other/(?:bird|crawl)/[1-9][0-9]{2,7}\.html",
        r"/other/(?:bird|crawl)/(?:list_[0-9]{1,3}\.html)?",
        ".result-list .ptit a",
        ".novel-text",
        "宠物",
        ".ptxt",
        "dd",
    ),
    "haha4.com": Site(
        r"/html/[1-9][0-9]{1,7}\.html",
        r"/(?:hetao|shouchuan|hulu|yuzhu|zhishi|shoubajian|peishi)/(?:index_[0-9]{1,3}\.html)?",
        "article.post .post-title a",
        "#article .post-body",
        "文玩",
        ".umInfo",
        "div",
    ),
    "www.cnfirst.net": Site(
        r"/(?:youeryuanjiaoan|html_new)/[0-9]{10,20}\.html",
        r"/youeryuan(?:dabanjiaoan/dabanyouxijiaoan|zhongbanjiaoan/zbyxja|"
        r"xiaobanjiaoan/xiaobanyouxijiaoan|tuobanjiaoan/tuobanyouxijiaoan)/(?:index_[0-9]{1,3}\.html)?",
        "a",
        "#newsnr",
        "亲子游戏",
        chapters="h3",
    ),
    "lunuo.cn": Site(
        r"/wumo/pages/calligraphy/(?:guide|kaishu|xingshu|lishu|zhuanshu|caoshu|tools)\.html",
        "",
        "",
        "section",
        "书法",
    ),
    "www.guitarworld.com.cn": Site(
        r"/tech/article/[1-9][0-9]{0,6}",
        r"/tech/article(?:\?page=[1-9][0-9]{0,2})?",
        "a",
        ".wenzhang-box",
        "吉他",
    ),
    "wiki.vrast.cn": Site(
        r"/d/[1-9][0-9]{0,6}",
        r"/(?:all\?page=[1-9][0-9]{0,2})?",
        "#flarum-content li a",
        "",
        "宝藏工坊",
        discover_related=False,
        inline_posts=True,
    ),
    "www.yaxiaodong.com": Site(
        r"/(?:answers|wiki)/[1-9][0-9]{1,7}\.html",
        r"/tag/%e8%b0%b7%e5%9c%88(?:%e6%9c%af%e8%af%ad)?",
        ".list-lf dl dd h3 a",
        ".news-detail",
        "谷圈",
        "dd p",
        "dl",
        False,
    ),
    "yllhj.beijing.gov.cn": Site(
        r"/ztxx/bjhx/hhzs/[0-9]{6}/t[0-9]{8}_[0-9]+\.shtml",
        r"/ztxx/bjhx/hhzs/(?:index_[0-9]{1,2}\.shtml)?",
        "a",
        ".article .view.font-box",
        "花卉",
    ),
    "nyncw.sh.gov.cn": Site(
        r"/bwbdzzl/[0-9]{8}/(?:[a-f0-9]{32}|[0-9-]{5,20})\.html",
        r"/bwbdzzl/(?:index_[0-9]{1,3}\.html)?",
        "a",
        ".Article",
        "种植",
    ),
    "www.gdmoa.org": Site(r"/visitor_guide/", "", "", ".bg-white", "广东美术馆"),
    "www.zslib.com.cn": Site(
        r"/userhelp/02/fwsj\.html", "", "", ".hp_content", "广东省立中山图书馆"
    ),
}


@dataclass(frozen=True)
class Entry:
    url: str
    title: str
    topic: str
    origin: str
    # Transient index input only. Never use a directory blurb as answer evidence.
    description: str = ""
    # For a multi-article page, cite the actual subheading and retain its parent.
    parent: str = ""
    # Coarse signals for recently discovered links only. Never answer text.
    passage_bits: bytes = field(default=b"", compare=False, repr=False)


def site_for(url: str, *, directory: bool = False) -> Site | None:
    if not isinstance(url, str) or not url.startswith("https://") or len(url) > 200:
        return None
    host = url[8:].split("/", 1)[0]
    site = SITES.get(host)
    if not site:
        return None
    pattern = site.directory if directory else site.article
    return site if pattern and re.fullmatch(pattern, url[8 + len(host) :]) else None


def seed_site(url: str) -> Site | None:
    """An approved section or a separately verified, public article path."""
    if spec := site_for(url, directory=True):
        return spec
    if (spec := site_for(url)) and spec.accepts_article_seed:
        return spec
    return None


def updatable(entry: Entry) -> bool:
    """Only query-independent pages or named sections with a verifiable origin."""
    spec = site_for(entry.url)
    return bool(
        spec
        and bool(entry.parent) == bool(spec.chapters)
        and not spec.separate_answers
        and (
            site_for(entry.origin, directory=True) is spec
            # A reviewed standalone page has no listing to verify its identity.
            # article() must revalidate its exact heading and topic on every read.
            or (spec.accepts_article_seed and spec.page_heading and entry.origin == entry.url)
        )
    )


def body_stamp(body: str) -> bytes:
    """Detect changes, including same-length edits. Never use this as evidence."""
    return hashlib.sha256(body.encode("utf-8")).digest()[:8]


def valid_entry(entry: Entry) -> bool:
    spec = site_for(entry.url)
    return bool(
        spec
        and all(isinstance(x, str) for x in (entry.title, entry.topic, entry.origin, entry.parent))
        and not re.search(r"[\x00-\x1f<>]|\ufffd|https?://", entry.topic)
        and (not spec.topic or entry.topic == spec.topic)
        and 3 <= len(entry.title) <= 140
        and len(entry.topic) <= 40
        and not _NOISE.search(entry.title)
        and (
            not entry.parent
            or bool(
                spec.chapters and 3 <= len(entry.parent) <= 140 and not _NOISE.search(entry.parent)
            )
        )
        and (
            site_for(entry.origin, directory=True) is spec
            or (spec.accepts_article_seed and entry.origin == entry.url)
        )
    )


_NOISE = re.compile(
    r"抽奖|求购|代购|开箱|招商加盟|出售|招聘|微信号|二维码|投票|优惠券|人气榜|排行榜|十大品牌|"
    r"品牌榜|选购平台|优惠活动|旗舰店|品牌推荐|批发市场|新品发布|广告位|推广链接|软件下载|"
    r"歌词全文|[弹吉]唱谱|独奏谱|(?:简|吉他|钢琴)谱下载|曲谱下载|原曲伴奏|"
    r"系列视频|视频(?:教学|教程)|视频合集|精彩视频|写真集|壁纸下载|(?:看|详见)视频|"
    r"用药|处方|治疗|偏方|中毒|急救|就医|诊断|药物|每次服用|用法用量|发烧(?!友)|冻伤|失温|骨折|救援|高反|高原反应|雪崩|溺水|疫苗|有疗效|"
    r"[\x00-\x1f<>]|\ufffd|https?://",
    re.I,
)
_SPACE = re.compile(r"\s+")
_FIELDS = re.compile(r"[一-鿿]{2,}|[a-z0-9]+")
_STOP = re.compile(
    r"是什么|是什么意思|为什么|怎么办|怎么样|怎样|如何|怎么|请问|想问|有没有|什么(?:意思)?|是不是|能不能|"
    r"可不可以|的区别|有啥|的话|要不要|一般|应该|需要|时候|哪些|多少|哪里|哪里有|哪儿|"
    r"是不是|可以|比较|还有|影响吗|干什么|适合吗|会不会|有人知道|两个|一个|或者|教程|方法|"
    r"步骤|做法|技巧|这么|这样|然后|是否|还是|以及|一定要|能否|问题|必须|了解|知识"
)


_SERIES = re.compile(r"([a-z]{1,5})[0-9]{1,4}(?:\1[0-9]{1,4}){1,6}")
_SUFFIX_SERIES = re.compile(r"[0-9]{1,4}([a-z]{1,5})(?:[0-9]{1,4}\1){1,6}")


def codes(word: str) -> tuple[str, ...]:
    """Read compact lists like x20x30 and 3mm4mm. Never split a single model."""
    if 4 <= len(word) <= 24:
        if _SERIES.fullmatch(word):
            return tuple(re.findall(r"[a-z]+[0-9]+", word))
        if _SUFFIX_SERIES.fullmatch(word):
            return tuple(re.findall(r"[0-9]+[a-z]+", word))
    return ()


def grams(text: str) -> set[str]:
    """Recognise previously unseen names without relying on a domain lexicon."""
    result: set[str] = set()
    for word in _FIELDS.findall(_STOP.sub(" ", normalize(text))):
        if word.isascii():
            if 1 < len(word) <= 24 and not re.search("[0-9]{7,}", word):
                result.add(word)
                result.update(codes(word))
        else:
            result.update(word[i : i + 2] for i in range(len(word) - 1))
    return result


def _clean(tag: Tag | None) -> str:
    return _SPACE.sub(" ", tag.get_text(" ", strip=True)) if tag else ""


_DROP_TAGS = (
    "script style noscript iframe nav footer input textarea select template video audio button svg canvas"
).split()
_DROP_AREAS = (
    ".md_product, .dpro_title, "
    ".quote, .aimg_tip, .pstatus, .postattachlist, .signature, .pattl, .locked, "
    ".related, .share, .advert, .pagination, .copyright, .comment, .comments, "
    ".hide, .hidden, .vso-hot-link, .result .manyi, .result .result-footer, .recommend, .nextpage, .floatad, #comment, #related"
)


def _parse(page: str, *, forum_links: bool = False) -> BeautifulSoup | None:
    from bs4 import BeautifulSoup

    if not 64 <= len(page) <= 1_800_000:
        return None
    soup = BeautifulSoup(page, "html.parser")
    if zh_evidence._gate(soup):
        return None
    zh_evidence.remove_invisible(soup, page)
    if forum_links and (toc := soup.find("noscript", id="flarum-content")):
        toc.name = "div"
    for tag in soup.find_all(_DROP_TAGS):
        tag.decompose()
    return soup


def _link(origin: str, href: str) -> str:
    if not href or len(href) > 240 or href[0] == "#" or any(c in href for c in "\n\r\\\t"):
        return ""
    try:
        # 8264 publishes site-relative links below <base href=".../">.
        # Never follow a page-supplied base across hosts.
        if origin.startswith("https://www.8264.com/") and href.startswith("wenda/"):
            href = "/" + href
        target = urljoin(origin, href).split("#", 1)[0]
        # Rendered Chinese links and their percent-encoded forms must resolve
        # to the same URL. Preserve existing escapes and validate the final path.
        if not target.isascii():
            target = quote(target, safe=":/%?&=")
    except ValueError:
        return ""
    if target.startswith("http://"):
        target = "https://" + target[7:]
    if site_for(target) and urlsplit(target).netloc == urlsplit(origin).netloc:
        return target
    return ""


def _forum_blurbs(page: str) -> dict[str, str]:
    """Use the public first-post preview for *discovery* only, never for display."""
    import json

    from bs4 import BeautifulSoup

    soup = BeautifulSoup(page, "html.parser")
    script = soup.find("script", id="flarum-json-payload", type="application/json")
    if not script or script.has_attr("src"):
        return {}
    try:
        doc = json.loads(str(script.string))["apiDocument"]
        hidden = zh_evidence._document_hidden(soup)
        first = {
            t["relationships"]["firstPost"]["data"]["id"]: t["id"]
            for t in doc["data"][:100]
            if t.get("type") == "discussions"
            and t["attributes"].get("isApproved") is True
            and not zh_evidence._restricted(t["attributes"])
            and t["relationships"].get("firstPost", {}).get("data")
            and t["relationships"]["firstPost"]["data"]["type"] == "posts"
        }
        result = {}
        for item in doc["included"][:1000]:
            if item.get("type") != "posts" or item.get("id") not in first:
                continue
            fields = item["attributes"]
            if (
                fields.get("number") == 1
                and fields.get("contentType") == "comment"
                and fields.get("renderFailed") is False
                and fields.get("isApproved", True) is True
                and not zh_evidence._restricted(fields)
            ):
                result[first[item["id"]]] = zh_evidence._fragment_text(
                    fields.get("contentHtml"), hidden
                )[:12000]
        return result
    except (TypeError, AttributeError, KeyError, ValueError, RecursionError):
        return {}


def _page_title(soup: BeautifulSoup, spec: Site) -> tuple[str, str]:
    topic = spec.topic
    if spec.page_topic:
        source = _clean(soup.select_one(spec.page_topic))
        if ">" not in source:
            return "", ""
        topic = source.rsplit(">", 1)[1].strip()
        if not 2 <= len(topic) <= 40:
            return "", ""
    title = (
        _clean(soup.select_one(spec.page_heading)).lstrip(". ")
        if spec.page_heading
        else _clean(soup.title).split("—")[0].strip()
    )
    if spec.traditional:
        title = _simplify(title[:256])
    if topic and topic not in title and title:
        title = topic + " · " + title
    return title, topic


_GAME_LIST = "https://rule.zhibinai.cn/assets/js/bga-index.js"


def is_data_index(url: str) -> bool:
    """One reviewed public data asset, never arbitrary page scripts."""
    return url == _GAME_LIST


def _game_links(page: str) -> Iterator[Entry]:
    """Read the site's literal JSON list. No evaluation, remote href or user-supplied host."""
    import json

    if not 32 <= len(page) <= 1_000_000:
        return
    start = re.match(r"\A(?:\ufeff)?(?:[ \t]*//[^\n]{0,200}\n)?\s*window\.BGA_GAMES\s*=\s*", page)
    if not start:
        return
    try:
        games, end = json.JSONDecoder().raw_decode(page, start.end())
    except (ValueError, RecursionError):
        return
    if not isinstance(games, list) or len(games) > 6000 or page[end:].strip() not in ("", ";"):
        return
    used = set()
    for game in games:
        if not isinstance(game, dict) or "href" in game:
            continue
        key, name = game.get("id"), game.get("name")
        if not isinstance(key, str) or not re.fullmatch("[a-z0-9-]{1,72}", key) or key in used:
            continue
        if not isinstance(name, str) or not re.search("[一-鿿]", name) or len(name.strip()) < 2:
            continue
        url = urljoin(_GAME_LIST, f"/games/bga/{key}.html")
        entry = Entry(url, "桌游规则 · " + name.strip(), "桌游规则", _GAME_LIST)
        if valid_entry(entry):
            used.add(key)
            yield entry


def matches_named_guide(query: str, entry: Entry) -> bool:
    """Keep a rule in the game it belongs to, even when two rulebooks share verbs."""
    if is_data_index(entry.origin):
        parent = entry.title
    elif entry.parent and (site := site_for(entry.url)) and site.named_chapters:
        parent = entry.parent
    else:
        return True
    name = normalize(parent.partition(" · ")[-1]).strip()
    if not name or name not in query:
        return False
    return len(name) > 2 or bool(
        re.search(
            r"桌游|规则|玩家|轮到|回合|对局|牌|棋|输赢|得分|获胜|几人|怎么玩|怎么[走下赢算玩]",
            query,
        )
    )


def entries(origin: str, page: str) -> Iterator[Entry]:
    """Read only links actually present in the listed public section."""
    if is_data_index(origin):
        yield from _game_links(page)
        return
    spec = site_for(origin, directory=True)
    if not spec:
        if (single := site_for(origin)) and single.accepts_article_seed:
            soup = _parse(page)
            if soup is not None:
                text = (
                    zh_evidence.public_template(page)
                    if single.literal_body
                    else _content(soup, single)
                )
                title, topic = _page_title(soup, single)
                minimum = 28 if single.standalone_faq else 48 if single.chapters else 60
                if len(text) >= minimum and valid_entry(
                    row := Entry(
                        origin, title, topic, origin, "" if single.chapters else text[:48000]
                    )
                ):
                    yield row
        return
    soup = _parse(page, forum_links=spec.inline_posts)
    if soup is None:
        return
    forum = _forum_blurbs(page) if spec.inline_posts else {}
    topic = spec.topic or re.split(r"问答列表|知识|百科|-", _clean(soup.title))[0][:22].strip()
    used = set()
    series = set()
    for node in soup.select(spec.link):
        url = _link(origin, str(node.get("href", "")))
        if not url or url in used:
            continue
        title = re.sub(r"\s+[0-9]{4}-[0-9]{2}-[0-9]{2}$", "", _clean(node))
        if spec.listing_title and not re.search(spec.listing_title, title):
            continue
        if spec.link_title:
            # Bind each edition to the same link as the work's title.
            parts = [_clean(t) for t in node.select(spec.link_title)]
            if not parts or not parts[0]:
                continue
            title = " ".join(parts)
            if spec.traditional:
                title = _simplify(title[:256])
            if not spec.page_heading or topic not in title:
                title = topic + " · " + title
        if spec.chapters == "table":
            # The official directory lists editions newest first.
            if title in series:
                continue
            series.add(title)
        if spec.page_heading and title:
            if len(title) < 3:
                continue
            if topic and topic not in title:
                title = topic + " · " + title
        summary = forum.get(url.rsplit("/", 1)[-1], "")
        if spec.summary:
            section = (
                node.find_parent(class_=spec.container[1:])
                if spec.container.startswith(".")
                else node.find_parent(spec.container)
            )
            if section:
                summary = _clean(section.select_one(spec.summary))[:320]
        row = Entry(url, title, topic, origin, summary)
        if valid_entry(row):
            yield row
            used.add(url)
            if len(used) >= spec.listing_limit:
                break


# Opt-in for templates where linked paragraphs and lists are inserted teasers.
# Removing just the links would leave incomplete, potentially misleading advice.
_INLINE_RELATED = "p:has(a[href]),li:has(a[href]),aside"


def _content(soup: BeautifulSoup, spec: Site, *, query: str = "", title: str = "") -> str:
    for e in soup.select(_DROP_AREAS):
        e.decompose()
    blocks = soup.select(spec.content) if spec.content else []
    if spec.inline_related:
        for block in blocks:
            for element in block.select(_INLINE_RELATED):
                element.decompose()
    if spec.chapters:
        # Seed discovery validates that at least one usable section exists.
        return next(iter(_sections(soup, spec).values()), "")
    if spec.standalone_faq:
        # A short, complete answer is common on manufacturers' support sites.
        # Require a unique question and its own text block. Lists, redirects
        # to a manual and JSON fallback from elsewhere on the page don't qualify.
        if (
            not spec.page_heading
            or len(soup.select(spec.page_heading, limit=2)) != 1
            or len(blocks) != 1
            or blocks[0].select_one("a[href],h1,h2,details")
        ):
            return ""
        answer = _lines(blocks)
        if re.search(r"详见|请参阅|点击查看|请查看|请咨询客服|请移步", answer):
            return ""
        return answer if len(answer) >= 60 or re.search(r"[。！？.!?]$", answer) else ""
    if spec.separate_answers:
        # An answer is a document boundary. Never join several authors, or
        # fill a partial reply with the question or a neighbouring reply.
        answers = [_lines([block]) for block in blocks[:32]]
        answers = [
            t
            for t in answers
            if len(t) >= 48
            and not _NOISE.search(t[:80].replace("\n", " "))
            and not re.search(
                r"^回复|^谢谢|^感谢|^同问|^\S{1,12}[:：] ?谢谢|品牌推广|店铺|旗舰店|限时|进店|折扣|天猫|淘宝|代理商|官网链接|在出 |自用转|出一件|清仓",
                t,
            )
        ]
        if not query:
            return max(answers, key=lambda t: min(len(t), 800), default="")
        from guanlan.web import zh_focus

        return max(answers, key=lambda t: zh_focus.window(query, title, t)[0], default="")
    if spec.encoded_html and blocks:
        encoded = _clean(blocks[0])
        if re.search(r"<(?:p|div|h[1-6])\b", encoded):
            value = zh_evidence._fragment_text(encoded, frozenset())
            return _public_lines(value.splitlines())
    if spec.author_only and len(blocks) != 1:
        return ""
    if spec.directory and not spec.link_title:
        blocks = blocks[:1]  # In particular, never include replies to a forum author.
    text = _lines(blocks)
    return _simplify(text[:60000]) if spec.traditional else text


def _table_rows(block: Tag, published: str) -> dict[str, str]:
    """One facility per document. Read only labelled columns from rectangular rows."""
    if not published:
        return {}
    names = {"名称", "文化馆名称", "场馆名称"}
    places = {"地址", "详细地址", "场馆地址"}
    times = {"服务时间段", "开放时间", "服务时间"}
    keep = names | places | times | {"是否正常开放"}
    docs: dict[str, str] = {}
    repeated: set[str] = set()
    for table in block.select("table")[:3]:
        header: list[str] = []
        for tr in table.find_all("tr", limit=400):
            cells = tr.find_all(["th", "td"], recursive=False)
            if any(str(t.get(k, "1")) != "1" for t in cells for k in ("rowspan", "colspan")):
                header = []
                continue
            values = [_clean(t) for t in cells]
            compact = [re.sub(r"\s+", "", s) for s in values]
            if all(group.intersection(compact) for group in (names, places, times)):
                header = compact
                continue
            if not header or len(values) != len(header):
                continue
            row = {key: v for key, v in zip(header, values) if key in keep and v}
            title = next((v for key, v in row.items() if key in names), "")
            if not (3 <= len(title) <= 64 and places.intersection(row) and times.intersection(row)):
                continue
            if title in docs:
                repeated.add(title)
            text = "｜".join(f"{k}：{v}" for k, v in row.items() if k not in names)
            if _NOISE.search(title + text) or re.search(
                r"(?:手机|电话|联系)[：:]|\b1[3-9][0-9]{9}\b", text
            ):
                continue
            docs[title] = f"发布于{published}｜{title}｜{text}"[:900]
    return {t: v for t, v in docs.items() if t not in repeated}


_CHINESE_NUMBERED = re.compile(
    r"(?m)^[一二三四五六七八九十百]{1,4}、[ \t]*([^，。：；！？\n]{2,24})$"
)
_PROCEDURE_FIELD = re.compile(
    r"(?m)^(?:[一-鿿]{1,5})?(?:材料|用具|准备|器材|工具|人数|玩法|配料|做法|要领|步骤)[：:]"
)


def _numbered(block: Tag) -> dict[str, str]:
    """Bound each exercise or recipe by its own heading, even across an introduction."""
    text = _lines([block])
    marks = list(_CHINESE_NUMBERED.finditer(text))
    if not 2 <= len(marks) <= 120:
        return {}
    sections: dict[str, tuple[str, str]] = {}
    seen = set()
    for i, mark in enumerate(marks):
        name = mark.group(1).strip()
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        part = re.split(
            r"(?m)^(?:第[一二三四五六七八九十\d]+(?:篇|章|部分)|【[^\n】]{2,22}】$)",
            text[mark.end() : end],
            maxsplit=1,
        )[0].strip()
        if name in seen:
            # Repeated headings belong to different articles. Never guess which one.
            sections.pop(name, None)
            continue
        seen.add(name)
        if (
            48 <= len(part) <= 5000
            and _PROCEDURE_FIELD.search(part[:420])
            and not _NOISE.search(name + " " + part[:80].replace("\n", " "))
        ):
            sections[name] = (mark.group(), part)
    return dict(sections.values()) if len(sections) >= 2 else {}


def _guide_sections(block: Tag, spec: Site, label: str) -> dict[str, str]:
    """Split sibling sections without bringing a peer's example into a procedure."""
    from bs4 import Tag

    for node in block.select(_DROP_AREAS + ",[hidden],[aria-hidden=true],aside"):
        node.decompose()
    sections: dict[str, str] = {}
    seen = set()
    for heading in block.find_all("h2", recursive=False, limit=80):
        name = _clean(heading)
        if spec.traditional:
            name = _simplify(name[:256])
        if not name:
            continue
        if label and label not in name:
            name = label + " · " + name
        if not 3 <= len(name) <= 140 or _NOISE.search(name):
            continue
        # An indexed heading must resolve to one piece of the current page.
        if name in seen:
            sections.pop(name, None)
            continue
        seen.add(name)
        children = []
        for child in heading.next_siblings:
            if not isinstance(child, Tag):
                continue
            if child.name in {"h1", "h2"}:
                break
            if child.name in {"p", "ol", "ul", "h3", "h4", "blockquote", "dl"}:
                children.append(child)
        text = _lines(children)
        if spec.traditional:
            text = _simplify(text[:60000])
        if len(text) >= 48 and not _NOISE.search(text[:80].replace("\n", " ")):
            sections[name] = text[:60000]
    return sections


def _sections(soup: BeautifulSoup, spec: Site) -> dict[str, str]:
    """A numbered anthology is many separate articles, even on a single URL."""
    from bs4 import Tag

    sections: dict[str, str] = {}
    block = soup.select_one(spec.content)
    if block is None:
        return {}
    if spec.chapters == "guide":
        label = _page_title(soup, spec)[0] if spec.guide_parent_label else spec.topic
        return _guide_sections(block, spec, label)
    if spec.chapters == "numbered":
        return _numbered(block)
    if spec.chapters == "table":
        date = re.search(r"发布时间\s*[:：]\s*(\d{4}-\d{2}-\d{2})", _clean(soup)[:2200])
        return _table_rows(block, date.group(1) if date else "")
    if spec.chapters == "details":
        # Nested explanations belong to the same answer. Linked questions,
        # duplicate headings and neighbouring product cards are not evidence.
        name = _clean(block.select_one("h1")) if spec.named_chapters else ""
        if spec.named_chapters and not name:
            return {}
        seen_questions: set[str] = set()
        for item in block.select("details", limit=120):
            if item.find_parent("details"):
                continue
            title = _clean(item.find("summary", recursive=False))
            if title and name and name not in title:
                title = name + " · " + title
            if not 3 <= len(title) <= 140 or _NOISE.search(title):
                continue
            if title in seen_questions:
                sections.pop(title, None)
                continue
            seen_questions.add(title)
            body = _lines(item.select("p, li" if spec.named_chapters else "p"))
            if len(body) >= 48 and not _NOISE.search(body[:80].replace("\n", " ")):
                sections[title] = body
        return sections
    headings: set[str] = set()
    for heading in block.find_all(spec.chapters, recursive=False, limit=80):
        title = _clean(heading)
        if not 3 <= len(title) <= 140 or _NOISE.search(title):
            continue
        if title in headings:
            sections.pop(title, None)
            continue
        headings.add(title)
        siblings = []
        for s in heading.next_siblings:
            if isinstance(s, Tag):
                if s.name == spec.chapters:
                    break
                if s.name in {"p", "ol", "ul", "blockquote"}:
                    siblings.append(s)
        body = _lines(siblings)
        if len(body) >= 48 and not _NOISE.search(body[:80].replace("\n", " ")):
            sections[title] = body
    return sections


def chapters(entry: Entry, page: str) -> dict[str, str]:
    """Use the same heading boundaries for the index and live reads."""
    spec = site_for(entry.url)
    if not spec or not spec.chapters or not valid_entry(entry):
        return {}
    soup = _parse(page)
    if soup is None or not _matches_heading(entry, soup, spec):
        return {}
    for node in soup.select(_DROP_AREAS):
        node.decompose()
    return _sections(soup, spec)


def _matches_heading(entry: Entry, soup: BeautifulSoup, spec: Site) -> bool:
    if spec.page_heading:
        heading, topic = _page_title(soup, spec)
        expected = entry.parent or entry.title
        if spec.traditional and spec.link_title:
            # A journal can render the subtitle on a new line instead of
            # retaining the list's punctuation. Require every word, in order.
            heading = re.sub(r"[｜？\s]+", " ", heading)
            expected = re.sub(r"[｜？\s]+", " ", expected)
        return bool(heading and heading == expected and topic == entry.topic)
    if spec.chapters:
        return (entry.parent or entry.title) == _clean(soup.title)
    return _same_page(entry, _clean(soup.title))


def _same_page(entry: Entry, heading: str) -> bool:
    promised = grams(entry.parent or entry.title)
    return bool(
        heading and (not promised or len(promised & grams(heading)) >= min(3, len(promised) * 0.45))
    )


_PARAGRAPHS = frozenset("br div p li section tr h1 h2 h3 h4 h5 h6".split())


def _label_table(table: Tag) -> str:
    """Keep each value with its own axis when a result shows just one row."""
    if table.find_parent("table") or table.find("table") or not table.find("th"):
        return ""
    if table.select_one('[rowspan]:not([rowspan="1"]), [colspan]:not([colspan="1"])'):
        return ""
    rows = table.find_all("tr", limit=202)
    if not 2 <= len(rows) <= 201:
        return ""
    heads = rows[0].find_all(["th", "td"], recursive=False)
    if not 2 <= len(heads) <= 8 or any(h.name != "th" for h in heads):
        return ""
    labels = [_clean(h).rstrip(":：") for h in heads]
    if len(set(labels)) != len(labels) or not all(0 < len(k) <= 22 for k in labels):
        return ""
    parts = [_clean(table.find("caption"))]
    for row in rows[1:]:
        cells = row.find_all(["th", "td"], recursive=False)
        if len(cells) != len(labels) or any(c.name != "td" for c in cells[1:]):
            return ""
        values = [_clean(c) for c in cells]
        if not values[0] or not any(values[1:]) or sum(map(len, values)) > 240:
            return ""
        parts.append("；".join(f"{k}：{v}" for k, v in zip(labels, values) if v))
    return "\n".join(parts).strip()


def _lines(blocks: list[Tag]) -> str:
    parts = []
    seen = set()
    for block in blocks:
        if any(id(parent) in seen for parent in block.parents):
            continue
        seen.add(id(block))
        for table in block.find_all("table"):
            if lines := _label_table(table):
                table.replace_with(f"\n{lines}\n")
        # Keep each dictionary headword next to its own definition. Transliteration
        # and English glosses in separate spans can otherwise split the pair.
        for term in block.select("li.term"):
            head = _clean(term.select_one(".head .zh"))
            definition = _clean(term.find("p", recursive=False))
            if head and definition:
                term.replace_with(f"\n{head}：{definition}\n")
        for el in block.find_all(_PARAGRAPHS):
            el.insert_before("\n")
        for el in block.find_all(["td", "th"]):
            el.insert_after(" ")
        parts.extend(block.get_text().splitlines())
    return _public_lines(parts)


_RELATED_HEADING = re.compile(
    r"(?:相关阅读|扩展阅读|延伸阅读|推荐阅读|小编推荐|资料依据|参考链接|延伸閱讀|"
    r"站内继续读|继续看相关主题)[：:]?"
)


def _public_lines(lines: list[str]) -> str:
    parts: list[str] = []
    for text in lines:
        line = _SPACE.sub(
            " ", re.sub(r"https?://[a-z0-9.]+/[A-Za-z0-9/_.%?=&:+~-]*", " ", text)
        ).strip()
        # A "recommended reading" label can precede the actual introduction.
        # Stop only after substantial prose. A standalone heading starts a new
        # list of documents, even if their teasers look like instructions.
        if _RELATED_HEADING.fullmatch(line) and sum(map(len, parts)) >= 150:
            break
        # Do not index the titles of cited pages as instructions on this one.
        # Match standalone reference headings only, never inline phrases.
        if parts and re.fullmatch(r"(?:引用来源|参考资料|参考文献|参考来源)[：:]?", line):
            break
        if re.match(
            r"^相关推荐[：:]?$|^【.{2,100}】相关文章[：:]?$|原标题：|通讯员：|阅读原文|教程视频|专业.{1,14}知识交流|更多.{0,12}请加私人|现在已可以在淘宝|.{1,10}淘宝店链接",
            line,
        ):
            break
        if line and not re.search(
            r"加入收藏|转载请|点击查看|相关链接|扫描二维码|下载次数|编辑于|发表于|本帖最后|^https?://|^上一篇|^下一篇|"
            r"微信群|关注.{0,12}微信|微信[号群]|公众号|交流群|私人微信|加.{0,6}微信|个人主页|添加好友|"
            r"(?:咨询|联系|手机|电话|QQ|私聊)[：: ]|\b1[3-9][0-9]{9}\b",
            line,
        ):
            parts.append(line)
    if len(parts) >= 7:
        _format_glossaries(parts)
    return "\n".join(parts)[:60000]


def _format_glossaries(parts: list[str]) -> None:
    """Retain adjacent term/definition pairs split across styled paragraphs."""
    # Numbered headings also occur in how-tos. Require an explicit glossary
    # introduction, then three consecutive entries with the same layout.
    if not any("术语" in line or "名词解释" in line for line in parts):
        return
    i = 0
    while i < len(parts) - 6:
        intro = parts[i]
        i += 1
        if not re.search(r"(?:名词解释|术语(?:表|解释|释义|大全)?)[：: ]*$", intro) and not (
            "术语" in intro and parts[i].isdecimal()
        ):
            continue
        numbered = parts[i] in ("1", "01", "001")
        step = 3 if numbered else 2
        end = i
        labels = []
        while end + step <= len(parts):
            if numbered and parts[end] != str((end - i) // step + 1).zfill(len(parts[i])):
                break
            term, desc = parts[end + step - 2 : end + step]
            valid = bool(
                re.fullmatch(r"[一-鿿a-zA-Z0-9][一-鿿a-zA-Z0-9 ·]{0,13}", term)
                and not term.isdecimal()
                and len(desc) >= (4 if numbered else 8)
                and re.search(r"[。；，、]", desc)
            )
            if not numbered and not valid:
                break
            labels.append(valid)
            end += step
        if sum(labels) < 3 or sum(labels) * 2 < len(labels):
            continue
        entries = []
        for valid, start in zip(labels, range(i, end, step), strict=True):
            if not valid:
                entries.extend(parts[start : start + step])
                continue
            term, desc = parts[start + step - 2 : start + step]
            term = re.sub(r"(?<=[一-鿿]) +(?=[一-鿿])", "", term)
            prefix = parts[start] + ". " if numbered else ""
            entries.append(f"{prefix}{term}：{desc}")
        parts[i:end] = entries
        i += len(entries)


FIELD_GUIDE = re.compile(
    r"如何|怎么|教你|学会|教程|制作|步骤|入门|选择|常见问题|注意事项|解决|实战|训练|练习|动作|养护|保养|"
    r"区别|搭配|新手|初学|纠正|指南|手把手|方法|技巧|攻略|选购|清洗|清洁|收纳|适合|能不能|为什么|"
    r"能否|需要|多少|多大|多久|怎样|可以.{1,8}吗|要不要|注意什么|有哪些"
)
_UNSUITABLE_RELATED = re.compile(
    r"开幕|举办|隆重|发布会|赛事|展览|动态|出席|大赛|招商|促销|热点|新闻|优惠|活动回顾|"
    r"获奖|排行|精选\d+篇|视频|琴谱|歌曲|乐谱|吉他谱|转让|价格|(?:19|20)\d\d年"
)
_PRACTICE = re.compile(
    r"规则|要点|玩法|故障|修复|基础|教学|经验|多[深高长宽重厚远]|适宜|的[用做选练]法"
)


def practical_title(title: str) -> bool:
    """Only follow instructional links, not a site's navigation or news feed."""
    return bool(
        not _UNSUITABLE_RELATED.search(title)
        and (FIELD_GUIDE.search(title) or _PRACTICE.search(title))
    )


def _related(entry: Entry, spec: Site, links: Iterable[tuple[str, str]]) -> list[Entry]:
    related: dict[str, Entry] = {}
    for href, text in links:
        if not practical_title(text):
            continue
        if spec.listing_title and not re.search(spec.listing_title, text):
            continue
        url = _link(entry.url, href)
        if url and url != entry.url:
            candidate = Entry(url, text, spec.topic, entry.origin)
            if valid_entry(candidate) and len(grams(candidate.title)) >= 2:
                related.setdefault(url, candidate)
                if len(related) >= 24:
                    break
    return list(related.values())


def _single_block(entry: Entry, page: str, spec: Site) -> tuple[str, str, list[Entry]] | None:
    """Preselect an unambiguous article. The full reader handles all other layouts.

    Inspect access markers, styles and ancestry on the *whole* document before
    isolating the article. Use exactly the same text boundaries as the full reader.
    """
    from selectolax.lexbor import LexborHTMLParser

    # HTML5 closes open paragraphs before block elements. A positional
    # paragraph selector in legacy markup can then lose whole sections.
    if ":nth-" in spec.content:
        return None
    doc = LexborHTMLParser(page)
    headings = doc.css("title")
    nodes = doc.css(spec.content)
    if not nodes or not headings or len({el.text(strip=True) for el in headings}) != 1:
        return None
    heading = headings[0].text(strip=True)
    if zh_evidence._GATE.search(heading):
        return None
    if not spec.page_heading and not _same_page(entry, heading):
        return None
    if (not spec.directory or spec.author_only) and len(nodes) != 1:
        return None
    if doc.css_first(
        '#paywall,.paywall,[data-paywall="true"],form[action*="captcha"],input[name="captcha"]'
    ):
        return None
    if zh_evidence._WALL_TEXT.search(html.unescape(page)):
        return None
    hidden = zh_evidence._hidden_classes(el.text() for el in doc.css("style"))
    drop = {
        n.mem_id
        for n in doc.css(",".join(_DROP_TAGS) + "," + _DROP_AREAS + ",[hidden],[aria-hidden=true]")
    }
    for el in doc.css("[style]"):
        if zh_evidence._HIDDEN.search(el.attributes.get("style") or ""):
            drop.add(el.mem_id)
    if hidden:
        for el in doc.css("[class]"):
            if hidden.intersection((el.attributes.get("class") or "").split()):
                drop.add(el.mem_id)

    def visible(el: Any) -> bool:
        while el is not None:
            if el.mem_id in drop:
                return False
            el = el.parent
        return True

    # Directory entries identify the initial post, never a later forum reply.
    block = nodes[0]
    if not visible(block) or not visible(headings[0]):
        return None
    if spec.page_heading:
        heads = doc.css(spec.page_heading)
        if len(heads) != 1 or not visible(heads[0]) or spec.page_topic:
            return None
        if any(n.mem_id in drop for n in heads[0].css("*")):
            return None
        title = _SPACE.sub(" ", heads[0].text(separator=" ", strip=True)).lstrip(". ")
        if spec.traditional:
            title = _simplify(title[:256])
        if spec.topic and spec.topic not in title and title:
            title = spec.topic + " · " + title
        if title != entry.title or spec.topic != entry.topic:
            return None

    # Visit each node once. Inserting a newline before every tag on a
    # deeply nested rich-text page can otherwise consume the fetch budget.
    if block.css_first("li.term,td,th"):
        from bs4 import BeautifulSoup

        fragment = BeautifulSoup(block.html or "", "html.parser")
        zh_evidence.remove_invisible(fragment, page, inherited=hidden)
        for tag in fragment.find_all(_DROP_TAGS):
            tag.decompose()
        for tag in fragment.select(_DROP_AREAS):
            tag.decompose()
        if spec.inline_related:
            for tag in fragment.select(_INLINE_RELATED):
                tag.decompose()
        body = _lines([fragment])
    else:
        if spec.inline_related:
            drop.update(node.mem_id for node in block.css(_INLINE_RELATED))
        chunks = []
        for node in block.traverse(include_text=True):
            if node.mem_id in drop:
                continue
            if node.parent is not None and node.parent.mem_id in drop:
                drop.add(node.mem_id)
                continue
            if node.tag == "-text":
                chunks.append(node.text())
            elif node.tag in _PARAGRAPHS:
                chunks.append("\n")
        body = _public_lines("".join(chunks).splitlines())
    if spec.traditional:
        body = _simplify(body[:60000])
    if len(body) < 48 or _NOISE.search(body[:80].replace("\n", " ")):
        return None

    def anchors() -> Iterator[tuple[str, str]]:
        for a in doc.css("a[href]"):
            if visible(a) and not any(n.mem_id in drop for n in a.css("*")):
                yield (
                    a.attributes.get("href") or "",
                    _SPACE.sub(" ", a.text(separator=" ", strip=True)).strip(),
                )

    links = _related(entry, spec, anchors()) if spec.discover_related else []
    return body[:60000], "article_body", links


_KEYWORDS = re.compile(r"""<meta\s[^>]{0,160}?\bname\s*=\s*["']keywords["'][^>]{0,300}>""", re.I)
_TAG_VALUE = re.compile(r"""\bcontent\s*=\s*["']([^"']{2,160})["']""", re.I)
_TAG_LABEL = re.compile(
    r"""(?i)<(?:span|a|li|em|small)\b[^>]{0,180}>\s*([一-鿿a-z0-9-]{2,14})\s*</"""
)
_NOT_TEXT = re.compile(r"(?is)<!--.*?-->|<(script|style|noscript|template)\b[^>]*>.*?</\1\s*>")


def article_tags(title: str, page: str) -> tuple[str, ...]:
    """Use publisher labels confirmed in both the head and the displayed page.

    Ignore site-wide keyword lists, long SEO descriptions, scripts and labels
    unrelated to the headline. These provide weak discovery terms, never prose.
    """
    if not (meta := _KEYWORDS.search(page[:24000])) or not (raw := _TAG_VALUE.search(meta[0])):
        return ()
    values = re.split(r"[,，;；、\s]+", html.unescape(raw[1]).strip())
    if not 2 <= len(values) <= 12 or not any(len(t) >= 2 and t in title for t in values):
        return ()
    visible = _NOT_TEXT.sub("", page[:240000])
    if not _KEYWORDS.search(visible[:24000]):
        return ()
    labels = set(_TAG_LABEL.findall(visible))
    return tuple(
        dict.fromkeys(t for t in values if t in labels and t not in title and not t.isdigit())
    )


def tagged_title(entry: Entry, page: str, body: str, words: tuple[str, ...]) -> str:
    """Qualify a broad directory topic only with a confirmed, more specific tag."""
    title = entry.title
    topic = entry.topic
    if len(topic) < 2 or len(title) > 120 or len(words) < 2:
        return title
    for term in words[:2]:
        if not (3 <= len(term) <= 12 and topic in term and term not in title and term not in body):
            continue
        if not any(w not in term and len(w) >= 2 and w in title and w in body for w in words):
            continue
        if term in article_tags(title, page):
            return f"{term} · {title.removeprefix(topic + ' · ')}"
    return title


def chapter_text(entry: Entry, sections: dict[str, str]) -> tuple[str, str, list[Entry]]:
    """Resolve only the named section. Missing or repeated labels are not evidence."""
    spec = site_for(entry.url)
    if not entry.parent or not spec or not spec.chapters:
        return "", "", []
    body = sections.get(entry.title, "")
    if len(body) < (24 if spec.chapters == "table" else 48) or _NOISE.search(
        body[:80].replace("\n", " ")
    ):
        return "", "", []
    method = {"details": "faq_answer", "table": "table_row"}.get(spec.chapters, "article_body")
    return body[:60000], method, []


def article(entry: Entry, page: str, *, query: str = "") -> tuple[str, str, list[Entry]]:
    """Return verified text, extraction method and fresh same-site citations."""
    if not valid_entry(entry):
        return "", "", []
    spec = site_for(entry.url)
    assert spec
    if spec.chapters:
        return chapter_text(entry, chapters(entry, page))
    if (
        (spec.directory or spec.page_heading)
        and not spec.page_topic
        and not spec.standalone_faq
        and not spec.literal_body
        and not spec.inline_posts
        and not spec.separate_answers
        and not spec.link_title
        and not spec.encoded_html
        and spec.content
        and 4096 <= len(page) <= 1_800_000
    ):
        try:
            fast = _single_block(entry, page, spec)
        except (ImportError, ValueError, RuntimeError, UnicodeError):
            fast = None
        if fast is not None:
            return fast
    soup = _parse(page)
    if soup is None:
        return "", "", []
    if not _matches_heading(entry, soup, spec):
        return "", "", []
    body = _content(soup, spec, query=query, title=entry.title)
    method = "single_answer" if spec.separate_answers else "article_body"
    if spec.standalone_faq:
        if len(body) < 28:
            return "", "", []
        method = "faq_answer"
    elif spec.literal_body:
        body = zh_evidence.public_template(page)
        method = "article_state"
    elif len(body) < 48 and not (
        spec.separate_answers or spec.author_only or spec.traditional
    ):
        # The common decoder checks heading, access flags and document styles.
        from bs4 import BeautifulSoup

        body = zh_evidence.structured_body(BeautifulSoup(page, "html.parser"))
        method = "article_state"
    minimum = 28 if spec.standalone_faq else 48
    if len(body) < minimum or _NOISE.search(body[:80].replace("\n", " ")):
        return "", "", []
    related = []
    if spec.directory and spec.discover_related:
        related = _related(
            entry,
            spec,
            ((str(a.get("href", "")), _clean(a)) for a in soup.find_all("a", href=True)),
        )
    return body[:60000], method, related


# Each document contributes once per term, irrespective of repetition. The
# order of words in a source description is deliberately discarded.
TITLE = 4
TOPIC = 2
BLURB = 1
BODY = 8


def postings(row: Entry) -> dict[str, int]:
    result: dict[str, int] = {}
    for mask, text in ((TITLE, row.title), (TOPIC, row.topic), (BLURB, row.description)):
        for term in grams(text):
            result[term] = result.get(term, 0) | mask
    return result
