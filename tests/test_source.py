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
        "text": "正文",
        "created_at": "2026-12-01T16:30:00Z",
        "like_count": 1,
        "repost_count": 0,
        "reply_count": 0,
        "quote_count": 0,
        "topic": "科技与AI",
    }
    base.update(overrides)
    return base


class ParseInboxTest(unittest.TestCase):
    def test_utc_instant_lands_on_shanghai_calendar(self):
        parsed = parse_inbox({"items": [_item()]})
        self.assertEqual(parsed.errors, ())
        self.assertEqual(parsed.items[0].created_at, datetime(2026, 12, 2, 0, 30, tzinfo=TZ))
        self.assertEqual(parsed.items[0].username, "jiheng")

    def test_naive_clock_is_read_as_shanghai(self):
        parsed = parse_inbox({"items": [_item(created_at="2026-12-02T08:15:00")]})
        self.assertEqual(parsed.items[0].created_at, datetime(2026, 12, 2, 8, 15, tzinfo=TZ))

    def test_media_object_and_list(self):
        parsed = parse_inbox(
            {
                "items": [
                    _item(
                        media={
                            "type": "photo",
                            "url": "https://example.com/a.png",
                            "alt": "开关",
                        }
                    )
                ]
            }
        )
        self.assertEqual(parsed.items[0].media[0].alt, "开关")

    def test_empty_text_is_skipped_without_rejecting_the_file(self):
        parsed = parse_inbox({"items": [_item(id="bad", text="  "), _item(id="ok")]})
        self.assertEqual([item.id for item in parsed.items], ["ok"])
        self.assertEqual(len(parsed.errors), 1)
        self.assertIn("bad", parsed.errors[0])

    def test_bool_count_is_rejected(self):
        parsed = parse_inbox({"items": [_item(like_count=True)]})
        self.assertEqual(parsed.items, ())
        self.assertIn("like_count", parsed.errors[0])

    def test_bare_array_is_rejected(self):
        with self.assertRaises(SourceError):
            parse_inbox([_item()])


if __name__ == "__main__":
    unittest.main()
