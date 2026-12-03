import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

from xdigest.source import SourceError, parse_inbox

TZ = ZoneInfo("Asia/Shanghai")


def _item(**overrides):
    base = {
        "id": "a",
        "url": "https://x.com/a/status/a",
        "author": "纪衡",
        "username": "@jiheng",
        "text": "技能：样本技能。说明文字。",
        "created_at": "2026-11-25T16:30:00Z",
        "like_count": 1,
        "repost_count": 0,
        "reply_count": 0,
        "quote_count": 0,
        "skill_name": "样本技能",
        "skill_url": "https://x.ai/bot/sample",
        "skill_kind": "skill",
    }
    base.update(overrides)
    return base


class ParseInboxTest(unittest.TestCase):
    def test_utc_instant_lands_on_shanghai_calendar(self):
        parsed = parse_inbox({"items": [_item()]})
        self.assertEqual(parsed.errors, ())
        self.assertEqual(parsed.items[0].created_at, datetime(2026, 11, 26, 0, 30, tzinfo=TZ))
        self.assertEqual(parsed.items[0].username, "jiheng")
        self.assertEqual(parsed.items[0].skill_name, "样本技能")
        self.assertIsNone(parsed.items[0].bookmark_count)
        self.assertIsNone(parsed.window_start)

    def test_naive_clock_is_read_as_shanghai(self):
        parsed = parse_inbox({"items": [_item(created_at="2026-12-02T08:15:00")]})
        self.assertEqual(parsed.items[0].created_at, datetime(2026, 12, 2, 8, 15, tzinfo=TZ))

    def test_bookmark_skill_fields_and_window_dates(self):
        parsed = parse_inbox(
            {
                "window_start": "2026-11-26",
                "window_end": "2026-12-02",
                "generated_at": "2026-12-02T21:00:00+08:00",
                "items": [
                    _item(
                        bookmark_count=2.5,
                        skill_kind="template",
                        example=True,
                        media={"type": "photo", "url": "https://example.com/a.png", "alt": "开关"},
                    )
                ],
            }
        )
        item = parsed.items[0]
        self.assertEqual(item.bookmark_count, 2.5)
        self.assertEqual(item.skill_kind, "template")
        self.assertTrue(item.example)
        self.assertEqual(item.media[0].alt, "开关")
        self.assertEqual(parsed.window_start.isoformat(), "2026-11-26")
        self.assertEqual(parsed.window_end.isoformat(), "2026-12-02")

    def test_missing_bookmark_stays_absent_and_topic_is_ignored(self):
        parsed = parse_inbox({"items": [_item(topic="科技与AI")]})
        self.assertIsNone(parsed.items[0].bookmark_count)
        self.assertEqual(parsed.errors, ())

    def test_author_can_be_omitted(self):
        payload = _item()
        del payload["author"]
        del payload["username"]
        parsed = parse_inbox({"items": [payload]})
        self.assertEqual(parsed.items[0].author, "")
        self.assertEqual(parsed.items[0].username, "")

    def test_empty_text_is_skipped_without_rejecting_the_file(self):
        parsed = parse_inbox({"items": [_item(id="bad", text="  "), _item(id="ok")]})
        self.assertEqual([item.id for item in parsed.items], ["ok"])
        self.assertEqual(len(parsed.errors), 1)
        self.assertIn("bad", parsed.errors[0])

    def test_bool_count_is_rejected(self):
        parsed = parse_inbox({"items": [_item(like_count=True)]})
        self.assertEqual(parsed.items, ())
        self.assertIn("like_count", parsed.errors[0])

    def test_bad_bookmark_is_rejected(self):
        parsed = parse_inbox({"items": [_item(bookmark_count=True)]})
        self.assertEqual(parsed.items, ())
        self.assertIn("bookmark_count", parsed.errors[0])

    def test_null_bookmark_is_absent(self):
        parsed = parse_inbox({"items": [_item(bookmark_count=None)]})
        self.assertIsNone(parsed.items[0].bookmark_count)

    def test_bare_array_is_rejected(self):
        with self.assertRaises(SourceError):
            parse_inbox([_item()])

    def test_bad_window_field_rejects_the_file(self):
        with self.assertRaises(SourceError):
            parse_inbox({"window_start": "12月2日", "items": [_item()]})


if __name__ == "__main__":
    unittest.main()
