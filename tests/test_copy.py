import unittest

from tests.helpers import item
from xdigest.copy import HYPE_PREFIX, clean_text, excerpt_inside, title_and_lead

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
)


class CopyTemplateTest(unittest.TestCase):
    def test_colon_title_and_lead_are_slices_of_the_post(self):
        post = item(
            text="开源模型北辰-7B发布：在公开的中文指令集上，7B版本超过了上一版9B。权重与评测脚本已放在仓库。"
        )
        title, lead = title_and_lead(post)
        self.assertEqual(title, "开源模型北辰-7B发布")
        excerpt = excerpt_inside(lead)
        self.assertEqual(
            excerpt,
            "在公开的中文指令集上，7B版本超过了上一版9B。权重与评测脚本已放在仓库。",
        )
        self.assertNotIn("据悉", lead)
        cleaned = clean_text(post.text)
        self.assertIn(title, cleaned)
        self.assertIn(excerpt, cleaned)

    def test_comma_clause_becomes_the_title_without_new_words(self):
        post = item(text="样本国央行宣布维持政策利率不变，并在声明里重申以国内需求和物价为目标。")
        title, lead = title_and_lead(post)
        self.assertEqual(title, "样本国央行宣布维持政策利率不变")
        self.assertIn("以国内需求和物价为目标", excerpt_inside(lead))
        self.assertIn(excerpt_inside(lead).replace("…", ""), clean_text(post.text))

    def test_hype_prefix_is_not_copied_into_the_title(self):
        post = item(text="震惊！样本实验室今天公开了评测脚本，仓库地址写在帖子后半句。")
        title, lead = title_and_lead(post)
        self.assertNotIn("震惊", title)
        self.assertNotIn("震惊", lead)
        self.assertIn("样本实验室今天公开了评测脚本", title + lead)

    def test_templates_do_not_introduce_avoid_list_words(self):
        post = item(text="样本机场发布改降通知：受强对流影响，两个航班改降邻市。")
        title, lead = title_and_lead(post)
        for word in HYPE_WORDS:
            self.assertNotIn(word, post.text)
            self.assertNotIn(word, title)
            self.assertNotIn(word, lead)

    def test_urls_and_emoji_are_removed_before_the_template(self):
        post = item(text="🔥 样本库更新了许可字段。详情 https://example.com/card")
        title, lead = title_and_lead(post)
        self.assertNotIn("http", title)
        self.assertNotIn("http", lead)
        self.assertNotIn("🔥", title)
        self.assertNotIn("🔥", lead)
        self.assertIn("样本库更新了许可字段", excerpt_inside(lead))

    def test_second_sentence_lead_does_not_keep_the_previous_period(self):
        post = item(text="样本国央行宣布维持政策利率不变。声明里重申以国内需求和物价为目标。")
        title, lead = title_and_lead(post)
        self.assertEqual(title, "样本国央行宣布维持政策利率不变")
        self.assertEqual(excerpt_inside(lead), "声明里重申以国内需求和物价为目标。")
        self.assertNotIn("「。", lead)

    def test_question_mark_in_the_source_is_kept(self):
        post = item(text="现有产品里哪些功能要下线？欢迎只讲自己用过的例子。")
        title, lead = title_and_lead(post)
        self.assertIn("？", title + lead)

    def test_hype_expression_covers_the_avoid_list(self):
        for word in ("震惊", "重磅", "刚刚", "据悉", "yyds"):
            self.assertIsNotNone(HYPE_PREFIX.match(word + "！后面还有事实"))


if __name__ == "__main__":
    unittest.main()
