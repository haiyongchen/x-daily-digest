import unittest
from datetime import date, datetime
from zoneinfo import ZoneInfo

from tests.helpers import config, item
from xdigest.config import Weights
from xdigest.links import canonical_post_url, extract_share_urls, is_share_url
from xdigest.rank import WindowError, engagement, in_scope, is_spam, prepare, recency_bonus, resolve_window

DAY = date(2026, 12, 2)
START = date(2026, 11, 26)
TZ = ZoneInfo("Asia/Shanghai")
WHEN = datetime(2026, 12, 2, 21, 0, tzinfo=TZ)


def _window(cfg=None, *, inbox_start=None, inbox_end=None, now=WHEN, ignore_explicit=False):
    return resolve_window(
        cfg or config(date=DAY),
        inbox_start=inbox_start,
        inbox_end=inbox_end,
        now=now,
        ignore_explicit=ignore_explicit,
    )


class WindowTest(unittest.TestCase):
    def test_inbox_pair_is_explicit_and_seven_days(self):
        window = _window(inbox_start=START, inbox_end=DAY)
        self.assertTrue(window.explicit)
        self.assertEqual(window.start_date, START)
        self.assertEqual(window.end_date, DAY)
        self.assertEqual((window.end_date - window.start_date).days, 6)

    def test_config_pair_is_used_when_inbox_has_no_pair(self):
        cfg = config(date=date(2026, 12, 3), window_start=START, window_end=DAY)
        window = _window(cfg)
        self.assertTrue(window.explicit)
        self.assertEqual(window.end_date, DAY)

    def test_partial_inbox_field_does_not_become_a_dated_window(self):
        window = _window(config(date=DAY), inbox_start=START, inbox_end=None)
        self.assertFalse(window.explicit)
        self.assertEqual(window.end_date, DAY)
        self.assertEqual(window.start_date, START)

    def test_date_alone_filters_seven_days_without_marking_the_window_explicit(self):
        window = _window(config(date=DAY))
        self.assertFalse(window.explicit)
        self.assertEqual(window.start_date, START)
        self.assertEqual(window.end_date, DAY)

    def test_clock_is_used_when_no_date_field_exists(self):
        window = _window(config(), now=WHEN)
        self.assertFalse(window.explicit)
        self.assertEqual(window.end_date, DAY)

    def test_date_override_ignores_an_explicit_pair(self):
        cfg = config(date=date(2026, 12, 3), window_start=START, window_end=DAY)
        window = _window(cfg, inbox_start=START, inbox_end=DAY, ignore_explicit=True)
        self.assertFalse(window.explicit)
        self.assertEqual(window.end_date, date(2026, 12, 3))
        self.assertEqual(window.start_date, date(2026, 11, 27))

    def test_span_other_than_seven_days_is_rejected(self):
        with self.assertRaises(WindowError):
            _window(inbox_start=date(2026, 12, 1), inbox_end=DAY)


class FilterRankTest(unittest.TestCase):
    def _prepare(self, posts, **overrides):
        cfg = config(date=DAY, window_start=START, window_end=DAY, **overrides)
        window = _window(cfg)
        return prepare(posts, cfg, window), cfg, window

    def test_seven_day_window_uses_shanghai_not_utc(self):
        posts = [
            item(
                id="inside-edge",
                text="技能：窗口内。上海已经是11月26日。",
                skill_name="窗口内",
                skill_url="https://x.ai/bot/inside",
                created_at=datetime(2026, 11, 25, 16, 30, tzinfo=ZoneInfo("UTC")),
                like_count=15,
            ),
            item(
                id="before",
                text="技能：窗口前。上海仍是11月25日。",
                skill_name="窗口前",
                skill_url="https://x.ai/bot/before",
                url="https://x.com/a/status/before",
                created_at=datetime(2026, 11, 25, 15, 30, tzinfo=ZoneInfo("UTC")),
                like_count=900,
            ),
            item(
                id="after",
                text="技能：窗口后。上海已经是12月3日。",
                skill_name="窗口后",
                skill_url="https://x.ai/bot/after",
                url="https://x.com/a/status/after",
                created_at=datetime(2026, 12, 2, 16, 30, tzinfo=ZoneInfo("UTC")),
                like_count=900,
            ),
        ]
        (selected, drops), _cfg, _window = self._prepare(posts)
        self.assertEqual([skill.name for skill in selected], ["窗口内"])
        self.assertEqual(drops["window"], 2)

    def test_news_post_and_third_party_link_are_out_of_scope(self):
        posts = [
            item(id="news", skill_name="", skill_url="", text="样本市今天发布了一则通知。", like_count=50),
            item(
                id="board",
                skill_name="",
                skill_url="https://example.com/top-skills",
                text="第三方榜单 https://example.com/top-skills",
                url="https://x.com/a/status/board",
                like_count=80,
            ),
        ]
        (selected, drops), _cfg, _window = self._prepare(posts)
        self.assertEqual(selected, [])
        self.assertEqual(drops["scope"], 2)
        self.assertFalse(in_scope(posts[1]))

    def test_spam_skill_is_dropped(self):
        post = item(text="技能：优惠领取。加微信领优惠码。", skill_name="优惠领取", like_count=999)
        (selected, drops), cfg, _window = self._prepare([post])
        self.assertEqual(selected, [])
        self.assertEqual(drops["spam"], 1)
        self.assertTrue(is_spam(post, cfg.spam_terms))
        self.assertFalse(is_spam(item(text="平台更新了广告标识的展示位置。", skill_name="广告标识"), cfg.spam_terms))

    def test_merge_sums_engagement_and_does_not_double_count_the_same_post(self):
        text = "技能：会议纪要整理。将会议记录整理为议题、决定事项和后续任务。"
        posts = [
            item(
                id="low",
                text=text,
                skill_name="会议纪要整理",
                skill_url="https://x.ai/bot/meeting-notes",
                like_count=10,
                repost_count=0,
                reply_count=0,
                quote_count=0,
                bookmark_count=5,
                created_at=datetime(2026, 12, 1, 9, 0, tzinfo=TZ),
            ),
            item(
                id="high",
                url="https://x.com/a/status/high",
                text=text,
                skill_name="会议纪要整理",
                skill_url="https://www.x.ai/bot/meeting-notes?ref=1",
                like_count=3,
                repost_count=0,
                reply_count=0,
                quote_count=0,
                bookmark_count=None,
                author="宋麦",
                username="songmai",
            ),
            item(
                id="dup",
                url="https://twitter.com/a/status/high",
                text=text,
                skill_name="会议纪要整理",
                skill_url="https://x.ai/bot/meeting-notes",
                like_count=1,
                repost_count=0,
                reply_count=0,
                quote_count=0,
                bookmark_count=0,
            ),
        ]
        cfg = config(
            date=DAY,
            window_start=START,
            window_end=DAY,
            weights=Weights(recency=0),
        )
        selected, drops = prepare(posts, cfg, _window(cfg))
        self.assertEqual(len(selected), 1)
        skill = selected[0]
        self.assertEqual(skill.name, "会议纪要整理")
        self.assertEqual(skill.like_count, 13)
        self.assertEqual(skill.bookmark_count, 5)
        self.assertEqual(skill.score, 18)
        self.assertEqual(drops["duplicate"], 1)
        self.assertEqual(skill.author, "纪衡")
        self.assertEqual(skill.share_url, "https://x.ai/bot/meeting-notes")
        self.assertEqual(skill.share_label, "添加技能")

    def test_same_name_without_a_url_merges_with_the_linked_post(self):
        posts = [
            item(
                id="linked",
                skill_name="",
                skill_url="",
                text="技能：阅读清单。把链接按主题收成一份清单。 https://x.ai/bot/reading",
                like_count=4,
                repost_count=0,
                reply_count=0,
                quote_count=0,
            ),
            item(
                id="named",
                url="https://x.com/a/status/named",
                skill_name="阅读清单",
                skill_url="",
                text="技能：阅读清单。另一条没有分享链接。",
                like_count=6,
                repost_count=0,
                reply_count=0,
                quote_count=0,
                bookmark_count=1,
            ),
        ]
        cfg = config(date=DAY, window_start=START, window_end=DAY, weights=Weights(recency=0))
        selected, drops = prepare(posts, cfg, _window(cfg))
        self.assertEqual(len(selected), 1)
        self.assertEqual(selected[0].like_count, 10)
        self.assertEqual(selected[0].bookmark_count, 1)
        self.assertEqual(selected[0].score, 11)
        self.assertEqual(selected[0].share_label, "添加技能")
        self.assertEqual(drops["unnamed"], 0)

    def test_link_without_a_name_is_not_published(self):
        post = item(
            skill_name="",
            skill_url="https://x.ai/bot/mystery",
            text="看看这个链接 https://x.ai/bot/mystery",
            like_count=500,
        )
        (selected, drops), _cfg, _window = self._prepare([post])
        self.assertEqual(selected, [])
        self.assertEqual(drops["unnamed"], 1)

    def test_template_link_is_labeled_as_a_template(self):
        post = item(
            skill_name="文本分类模板",
            skill_url="https://x.ai/bot-template/text-labels",
            skill_kind="template",
            text="模板：文本分类模板。按主题为输入文本添加分类标签。",
        )
        (selected, _drops), _cfg, _window = self._prepare([post])
        self.assertEqual(selected[0].share_label, "查看模板")

    def test_grokbot_link_is_a_skill_share(self):
        post = item(
            skill_name="行程草拟",
            skill_url="grokbot://skill/itinerary-draft",
            text="技能：行程草拟。根据日期和城市列出交通与停留点。",
        )
        (selected, _drops), _cfg, _window = self._prepare([post])
        self.assertEqual(selected[0].share_url, "grokbot://skill/itinerary-draft")
        self.assertEqual(selected[0].share_label, "添加技能")

    def test_missing_bookmark_is_not_treated_as_zero(self):
        with_bookmark = item(
            id="with",
            skill_name="甲",
            skill_url="https://x.ai/bot/a",
            like_count=1,
            repost_count=0,
            reply_count=0,
            quote_count=0,
            bookmark_count=4,
            url="https://x.com/a/status/a",
        )
        without = item(
            id="without",
            skill_name="乙",
            skill_url="https://x.ai/bot/b",
            like_count=1,
            repost_count=0,
            reply_count=0,
            quote_count=0,
            bookmark_count=None,
            url="https://x.com/a/status/b",
        )
        cfg = config(date=DAY, weights=Weights(recency=0))
        self.assertEqual(engagement(with_bookmark, cfg), 5)
        self.assertEqual(engagement(without, cfg), 1)
        selected, _drops = prepare([with_bookmark, without], cfg, _window(cfg))
        by_name = {skill.name: skill for skill in selected}
        self.assertEqual(by_name["甲"].bookmark_count, 4)
        self.assertIsNone(by_name["乙"].bookmark_count)

    def test_recency_does_not_outrank_a_much_stronger_post(self):
        older = item(
            id="older",
            skill_name="高互动",
            skill_url="https://x.ai/bot/high",
            like_count=100,
            repost_count=0,
            reply_count=0,
            quote_count=0,
            created_at=datetime(2026, 11, 26, 0, 30, tzinfo=TZ),
        )
        newer = item(
            id="newer",
            url="https://x.com/a/status/newer",
            skill_name="低互动",
            skill_url="https://x.ai/bot/low",
            like_count=10,
            repost_count=0,
            reply_count=0,
            quote_count=0,
            created_at=datetime(2026, 12, 2, 23, 0, tzinfo=TZ),
        )
        (selected, _drops), _cfg, _window = self._prepare([older, newer])
        self.assertEqual([skill.name for skill in selected], ["高互动", "低互动"])
        self.assertLess(selected[1].score - 10, 36.01)
        self.assertGreater(selected[0].score, selected[1].score)

    def test_recency_breaks_an_engagement_tie_toward_the_newer_post(self):
        early = item(
            id="early",
            skill_name="早",
            skill_url="https://x.ai/bot/early",
            like_count=10,
            repost_count=0,
            reply_count=0,
            quote_count=0,
            created_at=datetime(2026, 11, 26, 1, 0, tzinfo=TZ),
        )
        late = item(
            id="late",
            url="https://x.com/a/status/late",
            skill_name="晚",
            skill_url="https://x.ai/bot/late",
            like_count=10,
            repost_count=0,
            reply_count=0,
            quote_count=0,
            created_at=datetime(2026, 12, 2, 22, 0, tzinfo=TZ),
        )
        (selected, _drops), cfg, window = self._prepare([early, late])
        self.assertEqual([skill.name for skill in selected], ["晚", "早"])
        self.assertEqual(selected[0].score, selected[1].score)
        self.assertGreater(
            recency_bonus(selected[0].created_at, window, cfg),
            recency_bonus(selected[1].created_at, window, cfg),
        )

    def test_top_10_does_not_invent_items(self):
        posts = []
        for index in range(12):
            posts.append(
                item(
                    id=f"s{index}",
                    url=f"https://x.com/a/status/{index}",
                    skill_name=f"技能{index}",
                    skill_url=f"https://x.ai/bot/skill-{index}",
                    text=f"技能：技能{index}。这是第{index}条独立说明。",
                    like_count=100 - index,
                    repost_count=0,
                    reply_count=0,
                    quote_count=0,
                    created_at=datetime(2026, 12, 2, 12, 0, tzinfo=TZ),
                )
            )
        (selected, drops), _cfg, _window = self._prepare(posts)
        self.assertEqual(len(selected), 10)
        self.assertEqual(drops["cap"], 2)
        self.assertEqual(selected[0].name, "技能0")
        self.assertEqual(selected[-1].name, "技能9")

    def test_fewer_than_ten_stays_short(self):
        post = item(like_count=3, repost_count=0, reply_count=0, quote_count=0)
        (selected, drops), _cfg, _window = self._prepare([post], max_items=10)
        self.assertEqual(len(selected), 1)
        self.assertEqual(drops["cap"], 0)

    def test_official_name_beats_a_different_text_label(self):
        post = item(skill_name="CodeReview", text="技能：别的叫法。这里是说明。")
        (selected, _drops), _cfg, _window = self._prepare([post])
        self.assertEqual(selected[0].name, "CodeReview")
        self.assertIn("这里是说明", selected[0].blurb)


class LinkTest(unittest.TestCase):
    def test_share_urls(self):
        self.assertTrue(is_share_url("https://x.ai/bot/meeting-notes"))
        self.assertTrue(is_share_url("https://www.x.ai/bot-template/text-labels"))
        self.assertTrue(is_share_url("grokbot://skill/itinerary-draft"))
        self.assertTrue(is_share_url("https://x.ai/bot/captions。"))
        self.assertFalse(is_share_url("https://x.com/someone/status/1"))
        self.assertFalse(is_share_url("https://example.com/rankings"))
        self.assertFalse(is_share_url("javascript:alert(1)"))

    def test_extracts_a_share_link_from_prose(self):
        found = extract_share_urls("对照时间轴改正错字。 https://x.ai/bot/captions")
        self.assertEqual(found, ["https://x.ai/bot/captions"])

    def test_post_urls_collapse_twitter_and_x(self):
        self.assertEqual(
            canonical_post_url("https://twitter.com/a/status/1?s=20"),
            canonical_post_url("https://x.com/a/status/1"),
        )


class EngagementGapTest(unittest.TestCase):
    def test_reply_weight_uses_one_and_a_half(self):
        post = item(like_count=0, repost_count=0, reply_count=2, quote_count=0, bookmark_count=None)
        self.assertEqual(engagement(post, config()), 3)


if __name__ == "__main__":
    unittest.main()
