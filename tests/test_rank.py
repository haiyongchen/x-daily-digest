import unittest
from datetime import date, datetime
from zoneinfo import ZoneInfo

from tests.helpers import config, item
from xdigest.columns import COLUMNS
from xdigest.rank import is_spam, prepare

DAY = date(2026, 12, 2)
TZ = ZoneInfo("Asia/Shanghai")


class FilterRankTest(unittest.TestCase):
    def test_drops_spam_ads_and_symbol_spam(self):
        cfg = config(date=DAY, min_items=1, max_items=12)
        posts = [
            item(id="ok", text="样本实验室发布了评测脚本，仓库里可以复现。", like_count=20),
            item(id="ad", text="加微信领优惠码，私信我即可免费领取。", like_count=999),
            item(id="draw", text="关注抽奖，转发这条即可。", like_count=999),
            item(id="tags", text="今天只是在堆标签 #a #b #c #d #e #f", like_count=50),
            item(id="yell", text="哈哈哈哈哈哈哈哈哈哈看这里", like_count=50),
        ]
        selected, drops = prepare(posts, cfg, DAY)
        self.assertEqual([post.id for post in selected], ["ok"])
        self.assertEqual(drops["spam"], 4)

    def test_dedupe_keeps_the_higher_engagement_copy(self):
        text = "同一条样本消息，只应该留下互动更高的那一份。"
        cfg = config(date=DAY, min_items=1, max_items=12)
        posts = [
            item(id="low", url="https://x.com/a/status/low", text=text, like_count=5, repost_count=0),
            item(
                id="high",
                url="https://twitter.com/a/status/high",
                text=text + " https://example.com/same",
                like_count=40,
                repost_count=10,
                created_at=datetime(2026, 12, 2, 8, 0, tzinfo=TZ),
            ),
        ]
        selected, drops = prepare(posts, cfg, DAY)
        self.assertEqual([post.id for post in selected], ["high"])
        self.assertEqual(drops["duplicate"], 1)

    def test_near_duplicate_collapses_and_unrelated_text_does_not(self):
        cfg = config(date=DAY, min_items=1, max_items=12)
        original = "样本芯片公司把加速卡量产定在明年一季度，当前订单以云厂商为主，合同已经签完。"
        close = "样本芯片公司把加速卡量产定在明年一季度，当前订单以云厂商为主，合同已经签完了。"
        other = "样本港清晨恢复了两条货运通道，旅客通道仍按昨日安排运行。"
        posts = [
            item(id="a", text=original, like_count=30, topic="科技与AI"),
            item(id="b", url="https://x.com/b/status/b", text=close, like_count=10, topic="科技与AI"),
            item(id="c", url="https://x.com/c/status/c", text=other, like_count=12, topic="国内外要闻"),
        ]
        selected, drops = prepare(posts, cfg, DAY)
        self.assertEqual({post.id for post in selected}, {"a", "c"})
        self.assertEqual(drops["duplicate"], 1)

    def test_window_uses_shanghai_calendar_not_utc_date(self):
        cfg = config(date=DAY, min_items=1, max_items=12)
        posts = [
            item(
                id="late-utc",
                text="UTC 前一晚，上海已经是 12 月 2 日凌晨。",
                created_at=datetime(2026, 12, 1, 16, 30, tzinfo=ZoneInfo("UTC")),
                like_count=15,
            ),
            item(
                id="next-day",
                text="这条在上海已经是 12 月 3 日。",
                created_at=datetime(2026, 12, 2, 16, 0, tzinfo=ZoneInfo("UTC")),
                like_count=900,
            ),
            item(
                id="yesterday",
                text="完全是前一天的帖子。",
                created_at=datetime(2026, 12, 1, 10, 0, tzinfo=TZ),
                like_count=900,
            ),
        ]
        selected, drops = prepare(posts, cfg, DAY)
        self.assertEqual([post.id for post in selected], ["late-utc"])
        self.assertEqual(drops["window"], 2)

    def test_unknown_topic_is_dropped_instead_of_guessed(self):
        cfg = config(date=DAY, min_items=1, max_items=12)
        posts = [
            item(id="alias", topic="AI", text="别名应归入科技与 AI。", like_count=8),
            item(id="sport", topic="体育", text="没有这个栏目，不能自己安放。", like_count=800),
        ]
        selected, drops = prepare(posts, cfg, DAY)
        self.assertEqual([post.id for post in selected], ["alias"])
        self.assertEqual(selected[0].topic, "科技与AI")
        self.assertEqual(drops["topic"], 1)

    def test_balances_columns_then_caps_at_twelve(self):
        cfg = config(date=DAY)
        posts = []
        for column in COLUMNS:
            for n in range(6):
                posts.append(
                    item(
                        id=f"{column}-{n}",
                        url=f"https://x.com/u/status/{column}-{n}",
                        text=f"{column}的第{n}条独立消息，内容和编号不同。",
                        topic=column,
                        like_count=1000 - n * 100,
                        repost_count=0,
                        reply_count=0,
                        quote_count=0,
                        created_at=datetime(2026, 12, 2, 8, n, tzinfo=TZ),
                    )
                )
        selected, drops = prepare(posts, cfg, DAY)
        self.assertEqual(len(selected), 12)
        self.assertEqual(drops["cap"], 6)
        self.assertEqual([post.topic for post in selected], [name for name in COLUMNS for _ in range(4)])
        self.assertEqual(selected[0].id, "科技与AI-0")
        self.assertEqual(selected[3].id, "科技与AI-3")

    def test_short_column_is_filled_from_stronger_leftovers(self):
        cfg = config(
            date=DAY,
            min_items=8,
            max_items=12,
            column_targets={"科技与AI": 4, "国内外要闻": 4, "当天高互动讨论": 4},
        )
        posts = [
            item(id="tech", text="科技栏只有这一条足够具体的消息。", topic="科技与AI", like_count=50),
            item(id="news", text="要闻栏也只有这一条。", topic="国内外要闻", like_count=40, url="https://x.com/n/status/1"),
        ]
        for n in range(8):
            posts.append(
                item(
                    id=f"talk-{n}",
                    url=f"https://x.com/t/status/{n}",
                    text=f"讨论区第{n}条，每条都在说不同的样本问题。",
                    topic="当天高互动讨论",
                    like_count=200 - n,
                    repost_count=0,
                    reply_count=0,
                    quote_count=0,
                )
            )
        selected, _drops = prepare(posts, cfg, DAY)
        self.assertGreaterEqual(len(selected), 8)
        self.assertLessEqual(len(selected), 12)
        ids = {post.id for post in selected}
        self.assertIn("tech", ids)
        self.assertIn("news", ids)
        self.assertGreaterEqual(sum(1 for post in selected if post.topic == "当天高互动讨论"), 6)

    def test_recency_breaks_a_close_engagement_tie_toward_the_newer_post(self):
        cfg = config(date=DAY, min_items=1, max_items=1, column_targets={name: 1 for name in COLUMNS})
        posts = [
            item(
                id="early",
                text="早上的一条，互动和晚上那条一样。",
                like_count=10,
                repost_count=0,
                reply_count=0,
                quote_count=0,
                created_at=datetime(2026, 12, 2, 1, 0, tzinfo=TZ),
            ),
            item(
                id="late",
                url="https://x.com/someone/status/2",
                text="晚上的一条，互动和早上那条一样。",
                like_count=10,
                repost_count=0,
                reply_count=0,
                quote_count=0,
                created_at=datetime(2026, 12, 2, 22, 0, tzinfo=TZ),
            ),
        ]
        selected, _drops = prepare(posts, cfg, DAY)
        self.assertEqual([post.id for post in selected], ["late"])

    def test_spam_helper_ignores_a_post_that_merely_mentions_policy(self):
        post = item(text="平台更新了广告标识的展示位置，公告写在帮助中心。")
        self.assertFalse(is_spam(post, config().spam_terms))


if __name__ == "__main__":
    unittest.main()
