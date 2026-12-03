import unittest

from tests.helpers import item
from xdigest.copy import blurb_for, clean_text, skill_name_from_text

HYPE_WORDS = (
    "震惊",
    "重磅",
    "炸裂",
    "刷屏",
    "刚刚",
    "独家",
    "突发",
    "紧急",
    "据悉",
    "据报道",
    "绝绝子",
    "破防",
    "全网热议",
    "最火",
    "爆款",
    "人人都在用",
    "待确认",
)


class CopyTemplateTest(unittest.TestCase):
    def test_label_name_keeps_spelling_and_blurb_is_the_remainder(self):
        text = "技能：会议纪要整理。将会议记录整理为议题、决定事项和后续任务。"
        name, kind = skill_name_from_text(text)
        blurb = blurb_for(text, name)
        self.assertEqual(name, "会议纪要整理")
        self.assertEqual(kind, "skill")
        self.assertEqual(blurb, "将会议记录整理为议题、决定事项和后续任务。")
        self.assertIn(blurb, clean_text(text))

    def test_template_label_marks_a_template(self):
        text = "模板：文本分类模板。按主题为输入文本添加分类标签。"
        name, kind = skill_name_from_text(text)
        self.assertEqual((name, kind), ("文本分类模板", "template"))
        self.assertEqual(blurb_for(text, name), "按主题为输入文本添加分类标签。")

    def test_greeting_and_hype_are_not_copied_into_the_blurb(self):
        text = "震惊！大家好，技能：行程草拟。根据日期和城市列出交通与停留点。"
        name, _kind = skill_name_from_text(text)
        blurb = blurb_for(text, name)
        self.assertEqual(name, "行程草拟")
        self.assertEqual(blurb, "根据日期和城市列出交通与停留点。")
        self.assertNotIn("震惊", blurb)
        self.assertNotIn("大家好", blurb)
        self.assertIn(blurb, clean_text(text))

    def test_urls_hashtags_and_emoji_are_removed_before_the_excerpt(self):
        text = "🔥 技能：字幕校对。对照时间轴改正错字。 #校对 https://x.ai/bot/captions"
        blurb = blurb_for(text, "字幕校对")
        self.assertEqual(blurb, "对照时间轴改正错字。")
        self.assertNotIn("http", blurb)
        self.assertNotIn("#", blurb)
        self.assertNotIn("🔥", blurb)

    def test_name_only_post_has_no_blurb(self):
        self.assertEqual(blurb_for("技能：邮件摘要。", "邮件摘要"), "")

    def test_explicit_field_is_not_replaced_by_a_guess(self):
        post = item(skill_name="CodeReview", text="看看这个，也许有用。")
        self.assertEqual(skill_name_from_text(post.text), ("", ""))
        self.assertEqual(post.skill_name, "CodeReview")

    def test_mid_sentence_mention_is_not_treated_as_a_name(self):
        text = "今天的通知里顺便写了技能：别的东西。这不是一条分享。"
        self.assertEqual(skill_name_from_text(text), ("", ""))

    def test_long_sentence_stops_on_a_clause_boundary(self):
        body = "按" + ("步骤" * 50) + "，" + ("后面" * 30) + "。"
        text = f"技能：长说明。{body}"
        blurb = blurb_for(text, "长说明")
        self.assertTrue(blurb.endswith("步骤"))
        self.assertNotIn("后面", blurb)
        self.assertNotIn("…", blurb)
        self.assertLessEqual(len(blurb), 120)

    def test_two_sentences_are_kept_and_a_third_is_left_out(self):
        text = "技能：周报草稿。按本周完成来写。阻塞单独成段。下周计划不放进简介。"
        blurb = blurb_for(text, "周报草稿")
        self.assertEqual(blurb, "按本周完成来写。阻塞单独成段。")

    def test_templates_do_not_introduce_avoid_list_words(self):
        text = "技能：样本技能。这是一条足够具体的技能说明。"
        name, _kind = skill_name_from_text(text)
        blurb = blurb_for(text, name)
        for word in HYPE_WORDS:
            self.assertNotIn(word, name)
            self.assertNotIn(word, blurb)

    def test_unbroken_long_sentence_is_omitted_instead_of_cut_midway(self):
        text = "技能：长名。" + ("说明" * 80)
        self.assertEqual(blurb_for(text, "长名"), "")


if __name__ == "__main__":
    unittest.main()
