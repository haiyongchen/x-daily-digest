import unittest
from datetime import date, datetime
from html.parser import HTMLParser
from zoneinfo import ZoneInfo

from tests.helpers import config, item
from xdigest.models import RankedSkill
from xdigest.rank import prepare, resolve_window
from xdigest.render import (
    EMPTY_STATE,
    FOOTER,
    SUBTITLE_DEFAULT,
    render_ranking,
    subtitle_for,
)

DAY = date(2026, 12, 2)
START = date(2026, 11, 26)
TZ = ZoneInfo("Asia/Shanghai")
WHEN = datetime(2026, 12, 2, 21, 5, tzinfo=TZ)

COLORS = (
    "#F6F5F1",
    "#FFFFFF",
    "#111827",
    "#374151",
    "#6B7280",
    "#1D4ED8",
    "#1E40AF",
    "#EFF6FF",
    "#E5E4DE",
    "#D1CFC7",
    "#4B5563",
)


class _Tags(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.tags = []
        self.attrs = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.attrs.append((tag, dict(attrs)))

    def handle_startendtag(self, tag, attrs):
        self.tags.append(tag)
        self.attrs.append((tag, dict(attrs)))


def _render(skills, cfg=None, *, explicit=True):
    current = cfg or config(date=DAY, title="Grok Bot 热门技能")
    if explicit:
        current = config(
            date=current.date,
            title=current.title,
            window_start=START,
            window_end=DAY,
            max_items=current.max_items,
            weights=current.weights,
            spam_terms=current.spam_terms,
        )
    window = resolve_window(current, inbox_start=None, inbox_end=None, now=WHEN)
    return render_ranking(skills, current, window), window


class HtmlRenderTest(unittest.TestCase):
    def test_layout_tokens_and_single_column(self):
        skill = _skill()
        rendered, window = _render([skill])
        html = rendered.html
        self.assertTrue(html.startswith("<!DOCTYPE html>"))
        self.assertIn('lang="zh-CN"', html)
        self.assertIn('name="viewport"', html)
        self.assertIn("max-width: 680px", html)
        self.assertIn("padding: 20px 16px 48px", html)
        self.assertIn("padding: 32px 24px 64px", html)
        self.assertIn("PingFang SC", html)
        self.assertIn("@media (min-width: 640px)", html)
        for color in COLORS:
            self.assertIn(color, html)
        self.assertIn("Grok Bot 热门技能", html)
        self.assertIn("Top 10", html)
        self.assertIn(subtitle_for(window), html)
        self.assertIn("统计周期：2026年11月26日至2026年12月2日（上海时区，近7天）", html)
        self.assertIn(FOOTER, html)
        self.assertIn('class="digest-shell"', html)
        self.assertIn('class="masthead"', html)
        self.assertIn('class="brief-card"', html)
        self.assertIn('class="digest-footer"', html)
        self.assertNotIn("<link", html)
        self.assertNotIn("<script", html.lower())
        self.assertNotIn("fonts.googleapis", html)
        self.assertNotIn("cdn.", html)
        self.assertNotIn("nav-pill", html)
        self.assertNotIn("科技与AI", html)
        self.assertNotIn("国内外要闻", html)
        self.assertNotIn("当天高互动讨论", html)
        self.assertNotIn("demo", html.lower())
        self.assertNotIn("draft", html.lower())
        self.assertNotIn("示例", html)

    def test_default_subtitle_when_the_window_is_not_an_explicit_pair(self):
        rendered, window = _render([_skill()], explicit=False)
        self.assertFalse(window.explicit)
        self.assertIn(SUBTITLE_DEFAULT, rendered.html)
        self.assertNotIn("统计周期：", rendered.html)
        self.assertNotIn("2026年", rendered.html)

    def test_empty_state(self):
        rendered, _window = _render([])
        html = rendered.html
        self.assertIn(EMPTY_STATE, html)
        self.assertIn("Grok Bot 热门技能", html)
        self.assertIn(FOOTER, html)
        self.assertNotIn('class="brief-card"', html)
        self.assertNotIn("待确认", html)

    def test_card_fields_links_and_omissions(self):
        full = _skill(
            name="会议纪要整理",
            blurb="将会议记录整理为议题、决定事项和后续任务。",
            author="纪衡",
            username="jiheng",
            like_count=100,
            repost_count=25,
            reply_count=14,
            quote_count=5,
            bookmark_count=10,
            post_url="https://x.com/jiheng/status/1",
            share_url="https://x.ai/bot/meeting-notes",
            share_label="添加技能",
            example=True,
        )
        template = _skill(
            name="文本分类模板",
            blurb="",
            author="",
            username="",
            bookmark_count=None,
            post_url="javascript:alert(1)",
            share_url="https://x.ai/bot-template/text-labels",
            share_label="查看模板",
            example=False,
            score=40,
        )
        grok = _skill(
            name="行程草拟",
            blurb="根据日期和城市列出交通与停留点。",
            share_url="grokbot://skill/itinerary-draft",
            share_label="添加技能",
            post_url="https://x.com/helin/status/2",
            bookmark_count=None,
            score=20,
        )
        rendered, _window = _render([full, template, grok])
        html = rendered.html
        self.assertLess(html.index("会议纪要整理"), html.index("文本分类模板"))
        self.assertLess(html.index("文本分类模板"), html.index("行程草拟"))
        self.assertIn("作者：", html)
        self.assertIn("纪衡", html)
        self.assertIn("@jiheng", html)
        self.assertIn("互动：", html)
        self.assertIn(">赞<", html)
        self.assertIn("转发", html)
        self.assertIn("评论", html)
        self.assertIn("引用", html)
        self.assertEqual(html.count(">收藏<"), 1)
        self.assertIn("查看原帖", html)
        self.assertIn("添加技能", html)
        self.assertIn("查看模板", html)
        self.assertIn("https://x.ai/bot/meeting-notes", html)
        self.assertIn("grokbot://skill/itinerary-draft", html)
        self.assertIn("示例", html)
        self.assertEqual(html.count("示例"), 1)
        self.assertNotIn("javascript:", html.lower())
        self.assertNotIn("原文链接已省略", html)
        template_at = html.index("文本分类模板")
        next_card = html.index("行程草拟")
        template_html = html[template_at:next_card]
        self.assertNotIn("brief-summary", template_html)
        self.assertNotIn("作者：", template_html)
        self.assertNotIn("查看原帖", template_html)
        self.assertNotIn("收藏", template_html)
        parser = _Tags()
        parser.feed(html)
        self.assertNotIn("script", parser.tags)
        hrefs = [attrs["href"] for tag, attrs in parser.attrs if tag == "a"]
        self.assertIn("https://x.ai/bot/meeting-notes", hrefs)
        self.assertIn("grokbot://skill/itinerary-draft", hrefs)
        self.assertTrue(all(href.startswith(("https://", "http://", "grokbot://")) for href in hrefs))

    def test_injected_text_is_escaped(self):
        nasty = _skill(
            name='<script>alert("x")</script>',
            blurb='导语 & "引号"',
            author="<img src=x onerror=alert(1)>",
            username="a<b>",
            post_url="https://x.com/a/status/1",
            share_url="https://x.ai/bot/a",
            share_label="添加技能",
        )
        rendered, _window = _render([nasty])
        html = rendered.html
        self.assertNotIn("<script>", html.lower())
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("&amp;", html)
        self.assertIn("&quot;引号&quot;", html)
        self.assertIn("&lt;img src=x onerror=alert(1)&gt;", html)
        self.assertIn("@a&lt;b&gt;", html)
        parser = _Tags()
        parser.feed(html)
        self.assertNotIn("script", parser.tags)

    def test_rendered_blurb_is_an_excerpt_of_the_post(self):
        post = item(text="技能：样本技能。这是一条足够具体的技能说明。")
        cfg = config(date=DAY, window_start=START, window_end=DAY)
        window = resolve_window(cfg, inbox_start=None, inbox_end=None, now=WHEN)
        selected, _drops = prepare([post], cfg, window)
        rendered = render_ranking(selected, cfg, window)
        self.assertIn("这是一条足够具体的技能说明。", rendered.html)
        self.assertNotIn("待确认", rendered.html)
        self.assertNotIn("最火", rendered.html)
        self.assertNotIn("人人都在用", rendered.html)


def _skill(**overrides) -> RankedSkill:
    base = dict(
        name="样本技能",
        blurb="这是一条足够具体的技能说明。",
        author="纪衡",
        username="jiheng",
        score=128,
        like_count=80,
        repost_count=20,
        reply_count=10,
        quote_count=4,
        bookmark_count=8,
        post_url="https://x.com/jiheng/status/1",
        share_url="https://x.ai/bot/sample",
        share_label="添加技能",
        example=False,
        created_at=WHEN,
    )
    base.update(overrides)
    return RankedSkill(**base)


if __name__ == "__main__":
    unittest.main()
