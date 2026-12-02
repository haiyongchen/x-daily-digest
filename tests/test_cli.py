import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from xdigest.cli import main
from xdigest.copy import clean_text, excerpt_inside, title_and_lead
from xdigest.source import parse_inbox

ROOT = Path(__file__).resolve().parents[1]


class CliSampleTest(unittest.TestCase):
    def test_sample_inbox_writes_a_twelve_item_digest(self):
        with TemporaryDirectory() as tmp:
            output = Path(tmp) / "digest.html"
            code = main(
                [
                    "--config",
                    str(ROOT / "config.json"),
                    "--inbox",
                    str(ROOT / "samples" / "inbox.json"),
                    "--output",
                    str(output),
                ]
            )
            self.assertEqual(code, 0)
            html = output.read_text(encoding="utf-8")

        self.assertIn("#F6F5F1", html)
        self.assertIn("max-width: 680px", html)
        self.assertNotIn("<script", html.lower())
        self.assertLess(html.index('id="tech"'), html.index('id="news"'))
        self.assertLess(html.index('id="news"'), html.index('id="talk"'))
        self.assertEqual(html.count("<article"), 12)
        self.assertIn("星期三", html)
        self.assertIn("浏览器设置页里的本地模型开关", html)
        self.assertIn("&quot;2027-Q1&quot;", html)
        self.assertIn("未写入版面：广告或垃圾 3 · 重复 2 · 非当日 1 · 栏目不符 1 · 超出篇幅 5 · 无法解析 1", html)

        for snippet in (
            "开源模型北辰-7B发布",
            "本地推理接口",
            "61%升到79%",
            "维持政策利率不变",
            "样本县发生4.8级地震",
            "季度能源对话",
            "改降邻市",
            "每周四天办公",
            "哪些功能要下线",
            "贵了两毛",
            "禁止军用",
        ):
            self.assertIn(snippet, html)

        for absent in (
            "仓库级改写",
            "许可字段",
            "校外培训",
            "通关提示",
            "番茄炒蛋",
            "昨日的记者会",
            "没有对应栏目",
            "优惠码",
            "转发抽奖",
            "免费领取",
        ):
            self.assertNotIn(absent, html)

        self.assertEqual(html.count("开源模型北辰-7B发布"), 1)

    def test_every_sample_title_and_lead_is_a_slice_of_its_post(self):
        import json

        payload = json.loads((ROOT / "samples" / "inbox.json").read_text(encoding="utf-8"))
        parsed = parse_inbox(payload)
        self.assertEqual(len(parsed.errors), 1)
        for post in parsed.items:
            title, lead = title_and_lead(post)
            cleaned = clean_text(post.text)
            self.assertIn(title.replace("…", ""), cleaned, post.id)
            excerpt = excerpt_inside(lead).replace("…", "")
            self.assertIn(excerpt, cleaned, post.id)
            self.assertTrue(lead.startswith("「") and lead.endswith("」"), post.id)

    def test_missing_inbox_exits_with_code_2(self):
        with TemporaryDirectory() as tmp:
            code = main(
                [
                    "--config",
                    str(ROOT / "config.json"),
                    "--inbox",
                    str(Path(tmp) / "missing.json"),
                    "--output",
                    str(Path(tmp) / "out.html"),
                ]
            )
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
