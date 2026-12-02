import unittest
from collections import Counter
from datetime import date, datetime
from html.parser import HTMLParser
from zoneinfo import ZoneInfo

from tests.helpers import config, item
from xdigest.copy import clean_text, excerpt_inside, title_and_lead
from xdigest.render import render_digest

DAY = date(2026, 12, 2)
TZ = ZoneInfo("Asia/Shanghai")
WHEN = datetime(2026, 12, 2, 21, 5, tzinfo=TZ)


class _Tags(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.tags = []
        self.attrs = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.attrs.append((tag, dict(attrs)))


class HtmlRenderTest(unittest.TestCase):
    def test_layout_skeleton_and_palette(self):
        posts = [
            item(id="t", topic="科技与AI", text="开源模型北辰-7B发布：权重已经放进仓库。"),
            item(
                id="n",
                topic="国内外要闻",
                url="https://x.com/n/status/n",
                text="样本国央行宣布维持政策利率不变，声明同时重申了物价目标。",
            ),
            item(
                id="d",
                topic="当天高互动讨论",
                url="https://x.com/d/status/d",
                text="每周四天办公试运行一个月后，组里交付没有下降。",
            ),
        ]
        cfg = config(date=DAY, note="样本 inbox，只用于验证流程。")
        rendered = render_digest(posts, cfg, DAY, generated_at=WHEN, drops=Counter())
        html = rendered.html
        self.assertTrue(html.startswith("<!DOCTYPE html>"))
        self.assertIn("lang=\"zh-CN\"", html)
        self.assertIn('name="viewport"', html)
        self.assertIn("#F6F5F1", html)
        self.assertIn("max-width: 680px", html)
        self.assertIn("--ink: #1c1b19", html)
        self.assertIn("--cobalt: #1e4ed8", html)
        self.assertIn('class="masthead"', html)
        self.assertIn('class="colophon"', html)
        self.assertLess(html.index('id="tech"'), html.index('id="news"'))
        self.assertLess(html.index('id="news"'), html.index('id="talk"'))
        self.assertIn("科技与AI", html)
        self.assertIn("国内外要闻", html)
        self.assertIn("当天高互动讨论", html)
        self.assertIn("星期三", html)
        self.assertNotIn("<link", html)
        self.assertNotIn("<script", html.lower())
        self.assertNotIn("fonts.googleapis", html)
        self.assertNotIn("cdn.", html)

    def test_injected_text_is_escaped_and_unsafe_urls_are_not_hrefs(self):
        from xdigest.models import Media

        nasty = '<script>alert("x")</script> & "quotes"'
        post = item(
            id="nasty",
            author="<img src=x onerror=alert(1)>",
            username="a<b>",
            url="javascript:alert(1)",
            text=nasty,
            media=(Media(type="photo", url='https://example.com/a.png?q="1"', alt="<b>说明</b>"),),
        )
        rendered = render_digest([post], config(date=DAY), DAY, generated_at=WHEN)
        html = rendered.html
        self.assertNotIn("<script>", html.lower())
        self.assertNotIn("javascript:", html.lower())
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("&amp;", html)
        self.assertIn("&quot;quotes&quot;", html)
        self.assertIn("&lt;img src=x onerror=alert(1)&gt;", html)
        self.assertIn("@a&lt;b&gt;", html)
        self.assertIn("&lt;b&gt;说明&lt;/b&gt;", html)
        self.assertIn("原文链接已省略", html)
        parser = _Tags()
        parser.feed(html)
        self.assertNotIn("script", parser.tags)
        for tag, attrs in parser.attrs:
            if tag == "a":
                self.assertTrue(attrs["href"].startswith("https://"))
        self.assertIn("q=&quot;1&quot;", html)

    def test_rendered_copy_does_not_add_words_outside_the_post(self):
        post = item(text="样本芯片公司把加速卡量产定在明年一季度，当前订单以云厂商为主。")
        title, lead = title_and_lead(post)
        cleaned = clean_text(post.text)
        self.assertIn(title.replace("…", ""), cleaned)
        excerpt = excerpt_inside(lead)
        self.assertIn(excerpt.replace("…", ""), cleaned)
        rendered = render_digest([post], config(date=DAY), DAY, generated_at=WHEN)
        self.assertIn("样本芯片公司把加速卡量产定在明年一季度", rendered.html)


if __name__ == "__main__":
    unittest.main()
