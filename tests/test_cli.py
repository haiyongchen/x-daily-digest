import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from xdigest.cli import main
from xdigest.config import load_config
from xdigest.copy import clean_text
from xdigest.rank import prepare, resolve_window
from xdigest.render import EMPTY_STATE, FOOTER, SUBTITLE_DEFAULT
from xdigest.source import parse_inbox

ROOT = Path(__file__).resolve().parents[1]
ORDER = (
    "会议纪要整理",
    "文本分类模板",
    "行程草拟",
    "邮件摘要",
    "阅读清单",
    "代码评审提示",
    "表格清洗",
    "周报草稿",
    "字幕校对",
    "术语表",
)


class CliSampleTest(unittest.TestCase):
    def test_sample_inbox_writes_a_top_10_ranking(self):
        with TemporaryDirectory() as tmp:
            output = Path(tmp) / "ranking.html"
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
        self.assertEqual(html.count("<li class=\"brief-card\">"), 10)
        self.assertEqual([name for name in ORDER if name in html], list(ORDER))
        for earlier, later in zip(ORDER, ORDER[1:]):
            self.assertLess(html.index(earlier), html.index(later))

        self.assertIn("Grok Bot 热门技能", html)
        self.assertIn("统计周期：2026年11月26日至2026年12月2日（上海时区，近7天）", html)
        self.assertIn(FOOTER, html)
        self.assertIn("Top 10", html)
        self.assertEqual(html.count("示例"), 10)
        self.assertIn("将会议记录整理为议题、决定事项和后续任务。", html)
        self.assertIn("按主题为输入文本添加分类标签。", html)
        self.assertIn("根据日期和城市列出交通与停留点。", html)
        self.assertIn("把链接按主题收成一份清单。", html)
        self.assertIn("按风险列出改动和需要补的测试。", html)
        self.assertIn("去掉空行并统一日期格式。", html)
        self.assertIn("对照时间轴改正错字。", html)
        self.assertIn("https://x.ai/bot/meeting-notes", html)
        self.assertIn("https://x.ai/bot-template/text-labels", html)
        self.assertIn("grokbot://skill/itinerary-draft", html)
        self.assertIn("https://x.ai/bot/captions", html)
        self.assertIn("查看模板", html)
        self.assertIn("添加技能", html)
        self.assertIn("查看原帖", html)
        self.assertIn("@jiheng", html)
        self.assertNotIn("@songmai", html)
        self.assertEqual(html.count(">收藏<"), 7)

        for absent in (
            "不应单独占一行",
            "发票整理",
            "前日边界",
            "次日边界",
            "优惠码",
            "优惠领取",
            "无关的通知",
            "mystery-skill",
            "分享一下",
            "大家好",
            "科技与AI",
            "国内外要闻",
            "当天高互动讨论",
            "nav-pill",
            "待确认",
            "最火",
            "爆款",
            "人人都在用",
            "全网热议",
            "已安装",
            "已启用",
        ):
            self.assertNotIn(absent, html, absent)

        self.assertEqual(html.count("会议纪要整理"), 1)
        reading = html.split("阅读清单", 1)[1].split("代码评审提示", 1)[0]
        self.assertNotIn("添加技能", reading)
        self.assertNotIn("查看模板", reading)
        mail = html.split("邮件摘要", 1)[1].split("阅读清单", 1)[0]
        self.assertNotIn("brief-summary", mail)

    def test_sample_blurbs_are_slices_of_a_real_post(self):
        payload = json.loads((ROOT / "samples" / "inbox.json").read_text(encoding="utf-8"))
        parsed = parse_inbox(payload)
        self.assertEqual(len(parsed.errors), 1)
        cfg = load_config(ROOT / "config.json")
        window = resolve_window(
            cfg,
            inbox_start=parsed.window_start,
            inbox_end=parsed.window_end,
            now=parsed.items[0].created_at,
        )
        selected, drops = prepare(parsed.items, cfg, window)
        self.assertEqual([skill.name for skill in selected], list(ORDER))
        self.assertEqual(selected[0].like_count, 100)
        self.assertEqual(selected[0].bookmark_count, 10)
        self.assertEqual(selected[0].share_label, "添加技能")
        self.assertEqual(selected[1].share_label, "查看模板")
        reading = next(skill for skill in selected if skill.name == "阅读清单")
        self.assertEqual(reading.share_label, "")
        self.assertEqual(reading.bookmark_count, 0)
        self.assertEqual(drops["duplicate"], 1)
        self.assertEqual(drops["cap"], 1)
        self.assertGreaterEqual(drops["window"], 2)
        self.assertGreaterEqual(drops["spam"], 1)
        self.assertGreaterEqual(drops["scope"], 1)
        self.assertGreaterEqual(drops["unnamed"], 1)
        cleaned = [clean_text(post.text) for post in parsed.items]
        names = {post.skill_name for post in parsed.items}
        for skill in selected:
            self.assertTrue(skill.name in names or any(skill.name in post.text for post in parsed.items))
            if skill.blurb:
                self.assertTrue(any(skill.blurb in text for text in cleaned), skill.name)
            for word in ("待确认", "最火", "人人都在用", "已安装"):
                self.assertNotIn(word, skill.name)
                self.assertNotIn(word, skill.blurb)

    def test_checked_in_sample_matches_the_cli(self):
        with TemporaryDirectory() as tmp:
            output = Path(tmp) / "ranking.html"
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
            fresh = output.read_text(encoding="utf-8")
        checked = (ROOT / "samples" / "ranking.html").read_text(encoding="utf-8")
        self.assertEqual(checked, fresh)

    def test_date_flag_hides_inferred_dates_and_shifts_the_window(self):
        payload = {
            "window_start": "2026-11-26",
            "window_end": "2026-12-02",
            "items": [
                {
                    "id": "late",
                    "url": "https://x.com/a/status/late",
                    "author": "纪衡",
                    "username": "jiheng",
                    "text": "技能：次日技能。这条说明只在新的结束日进入窗口。",
                    "created_at": "2026-12-03T10:00:00+08:00",
                    "like_count": 9,
                    "repost_count": 0,
                    "reply_count": 0,
                    "quote_count": 0,
                    "skill_name": "次日技能",
                    "skill_url": "https://x.ai/bot/next-day",
                }
            ],
        }
        with TemporaryDirectory() as tmp:
            inbox = Path(tmp) / "inbox.json"
            inbox.write_text(json.dumps(payload), encoding="utf-8")
            output = Path(tmp) / "out.html"
            code = main(
                [
                    "--config",
                    str(ROOT / "config.json"),
                    "--inbox",
                    str(inbox),
                    "--output",
                    str(output),
                    "--date",
                    "2026-12-03",
                ]
            )
            self.assertEqual(code, 0)
            html = output.read_text(encoding="utf-8")
        self.assertIn("次日技能", html)
        self.assertIn(SUBTITLE_DEFAULT, html)
        self.assertNotIn("统计周期：", html)

    def test_missing_window_fields_use_the_default_subtitle(self):
        bare = {
            "timezone": "Asia/Shanghai",
            "date": "2026-12-02",
            "title": "Grok Bot 热门技能",
            "max_items": 10,
        }
        payload = {"items": []}
        with TemporaryDirectory() as tmp:
            config_path = Path(tmp) / "config.json"
            inbox = Path(tmp) / "inbox.json"
            config_path.write_text(json.dumps(bare), encoding="utf-8")
            inbox.write_text(json.dumps(payload), encoding="utf-8")
            output = Path(tmp) / "out.html"
            code = main(
                ["--config", str(config_path), "--inbox", str(inbox), "--output", str(output)]
            )
            self.assertEqual(code, 0)
            html = output.read_text(encoding="utf-8")
        self.assertIn(EMPTY_STATE, html)
        self.assertIn(SUBTITLE_DEFAULT, html)
        self.assertIn(FOOTER, html)
        self.assertNotIn("统计周期：", html)
        self.assertNotIn("示例", html)

    def test_bad_window_span_exits_with_code_2(self):
        payload = {
            "window_start": "2026-12-01",
            "window_end": "2026-12-02",
            "items": [],
        }
        with TemporaryDirectory() as tmp:
            inbox = Path(tmp) / "inbox.json"
            inbox.write_text(json.dumps(payload), encoding="utf-8")
            code = main(
                [
                    "--config",
                    str(ROOT / "config.json"),
                    "--inbox",
                    str(inbox),
                    "--output",
                    str(Path(tmp) / "out.html"),
                ]
            )
        self.assertEqual(code, 2)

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
