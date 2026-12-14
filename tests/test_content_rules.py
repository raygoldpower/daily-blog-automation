"""기준 v2 안전 규칙·A/B 이원화·링크 연결 테스트 (네트워크 없음).

Run from the repository root:
    python3 -m unittest tests.test_content_rules -v
"""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import content_rules  # noqa: E402
import main  # noqa: E402
import make_short  # noqa: E402


class BannedWordTests(unittest.TestCase):
    def test_finds_each_banned_word(self):
        cases = [
            ("진단·치료를 대신하지 않습니다", ["치료"]),
            ("완치 약속", ["완치"]),
            ("자세 교정 운동", ["자세교정", "교정"]),
            ("밸런스 운동", ["밸런스"]),
            ("발목 균형 감각", ["균형"]),
            ("안정성 강화", ["안정성"]),
            ("부상  예방 스트레칭", ["부상 예방"]),
            ("새 Gear 소개", ["기어"]),
            ("기어 추천", ["기어"]),
        ]
        for text, expected in cases:
            self.assertEqual(content_rules.find_banned_words(text), expected, text)

    def test_clean_text_passes(self):
        self.assertEqual(
            content_rules.find_banned_words("발목 한 번 삐면 계속 삡니다"), [])
        self.assertEqual(
            content_rules.find_banned_words("의학적 판단을 대신하지 않습니다"), [])
        # 영문 Gear 는 단어 경계로만 잡는다.
        self.assertEqual(content_rules.find_banned_words("gearbox 수리"), [])

    def test_backup_pool_has_no_banned_words(self):
        for quote in make_short.QUOTES:
            self.assertEqual(make_short.script_banned_words(quote), [],
                             quote.get("id"))

    def test_disclaimer_and_caption_are_clean(self):
        self.assertEqual(content_rules.find_banned_words(make_short.DISCLAIMER), [])
        caption = make_short.build_caption({"title": "제목", "quote": "명언"})
        self.assertTrue(caption.endswith(make_short.PROFILE_LINK_LINE))
        self.assertEqual(content_rules.find_banned_words(caption), [])


class BlogGateTests(unittest.TestCase):
    TOPIC = {"labels": ["생활 통증", "발목"], "area": "발목",
             "title": "발목 이야기", "keyword": "발목", "signal": "",
             "hook": "", "check": "", "fix": [], "sport": "생활 통증"}

    def test_prompt_carries_banned_rule(self):
        prompt = main.build_article_prompt(self.TOPIC)
        self.assertIn("절대 금지 단어", prompt)

    def test_validate_post_flags_banned_and_structure(self):
        problems = main.validate_post("균형 잡는 법", "짧은 본문", self.TOPIC)
        joined = " / ".join(problems)
        self.assertIn("균형", joined)
        self.assertIn("소제목", joined)
        self.assertIn("운동 표", joined)

    def test_related_product_mapping(self):
        ankle = main.related_product(self.TOPIC)
        self.assertIn("product_no=153", ankle["url"])
        knee = main.related_product({"area": "무릎", "title": "무릎", "keyword": "무릎"})
        self.assertIn("product_no=115", knee["url"])
        self.assertIsNone(main.related_product(
            {"area": "어깨", "title": "어깨", "keyword": "어깨"}))
        self.assertIn("관련된 제품", main.related_product_html(self.TOPIC))
        self.assertEqual(main.related_product_html({"area": "어깨"}), "")


class PracticalFormatTests(unittest.TestCase):
    PAYLOAD = {
        "topic": "발목 접질림 반복",
        "ko": "발목 한 번 삐면 계속 삡니다.",
        "hook": ["발목을 자꾸 삐는 이유", "한 발로 20초면 돼요"],
        "story": [["접질린 뒤에는 발목 감각이", "한 박자 늦게 반응해요."],
                  ["그래서 평지에서도 발목이", "자꾸 꺾이는 거예요."],
                  ["한 발로 20초씩 버티는 연습을", "양쪽 세 번씩 해 보세요."]],
        "kill": ["오늘부터 한 발로", "20초씩 버텨 보세요."],
        "title": "발목 자주 접질리는 이유",
        "answer": "감각 반응이 늦어져서예요. 한 발 서기로 되살리세요.",
        "pose": "싱글 레그 스탠스",
        "muscles": "비골근·전경골근",
        "mood": "quiet_grit",
        "keywords": ["발목", "접질림", "한발서기"],
        "queries": ["runner ankle training", "athlete gym training",
                    "runner stretching gym", "athlete single leg",
                    "runner track training", "athlete gym workout"],
    }

    def test_slot_format_alternates(self):
        self.assertEqual(make_short.slot_format("morning"), "A")
        self.assertEqual(make_short.slot_format("evening"), "B")

    def test_practical_payload_builds_b_script(self):
        quote, problems = make_short.practical_from_payload(self.PAYLOAD)
        self.assertEqual(problems, [])
        script = make_short.quote_script(quote)
        self.assertEqual(script["format"], "B")
        caption = make_short.build_caption(script)
        self.assertIn("핵심 답", caption)
        self.assertIn(make_short.DISCLAIMER, caption)
        self.assertTrue(caption.endswith(make_short.PROFILE_LINK_LINE))
        self.assertEqual(make_short.script_banned_words(script), [])

    def test_practical_payload_rejects_banned_word(self):
        payload = dict(self.PAYLOAD, ko="균형 잡는 법부터 봅니다.")
        _quote, problems = make_short.practical_from_payload(payload)
        self.assertTrue(any("금지 단어" in p for p in problems))


if __name__ == "__main__":
    unittest.main()
