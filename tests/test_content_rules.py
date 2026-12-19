"""기준 v2 안전 규칙·B 형식 전환·프롬프트 예시·링크 연결 테스트 (네트워크 없음).

Run from the repository root:
    python3 -m unittest tests.test_content_rules -v
"""

import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import content_rules  # noqa: E402
import content_standard_v3  # noqa: E402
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


class ExaggerationTests(unittest.TestCase):
    """기준 v3 (2026-12-19): 과장·공포 표현은 검사기에서 막는다."""

    def test_exaggeration_terms_are_flagged(self):
        cases = [
            ("발바닥이 찢어진다", ["찢어진다"]),
            ("무릎이 찢어져요", ["찢어진다"]),
            ("엄지가 뜨면 첫 스텝도 날아간다", ["날아간다"]),
            ("엉덩이가 잠들면 무릎이 무너진다", ["무너진다"]),
            ("허리가 부러질 것 같아요", ["부러진다"]),
            ("가슴이 터진다", ["터진다"]),
            ("고관절이 박살난다", ["박살"]),
        ]
        for text, expected in cases:
            self.assertEqual(content_rules.find_exaggerations(text), expected, text)

    def test_plain_or_negative_phrasing_passes(self):
        for text in ("무릎이 안쪽으로 무너지지 않게 버텨요",
                     "찢어지지 않게 조심해요",
                     "무너진 뒤에 다시 서는 팀",
                     "발목이 잘 버텨요"):
            self.assertEqual(content_rules.find_exaggerations(text), [], text)

    def test_problems_shape_and_prompt_rule(self):
        problems = content_rules.exaggeration_problems("발바닥이 찢어진다")
        self.assertTrue(any("과장·공포" in p and "찢어진다" in p for p in problems))
        for word in ("찢어진다", "날아간다", "무너진다"):
            self.assertIn(word, content_rules.EXAGGERATION_RULE)


class ContentStandardV3Tests(unittest.TestCase):
    """기준 v3 (2026-12-19): 엄지 축·4기둥·실물 양말 스펙·프레이밍·폴백."""

    def test_axis_and_pillars(self):
        self.assertEqual(content_standard_v3.PILLARS, ("제품", "이론", "운동법", "팀"))
        rule = content_standard_v3.THUMBS_AXIS_RULE
        for word in ("사소한 1초 공감(POV)", "3초 체감 원리", "대화체 존댓말 구어",
                     "axis_link", "4기둥", "섞지 않는다", "지어내지 않는다"):
            self.assertIn(word, rule)
        # 영문 브랜드 표기는 내부 참고일 뿐 — 프롬프트에도 넣지 않고 한국어로만 쓴다
        self.assertNotRegex(rule, r"(?i)thumbs")
        self.assertNotRegex(content_standard_v3.BRAND_AXIS, r"(?i)thumbs")
        self.assertIn("엄지", rule)
        self.assertIn("유엠스포츠", rule)

    def test_brand_english_spelling_is_kept_internal_and_blocked_on_surface(self):
        self.assertIn("thumbs", content_standard_v3.INTERNAL_BRAND_PHILOSOPHY.lower())
        self.assertTrue(content_standard_v3.brand_spelling_problems("thUMbs 엄지에서 시작"))
        self.assertTrue(content_standard_v3.brand_spelling_problems(["제목", ["자막 thumbs"]]))
        self.assertEqual(content_standard_v3.brand_spelling_problems(
            "엄지발가락으로 바닥을 눌러요", ["유엠스포츠"]), [])
        self.assertTrue(make_short.script_brand_spelling(
            {"title": "thUMbs", "body_lines": [["한 줄"]]}))
        self.assertEqual(make_short.script_brand_spelling(
            {"title": "엄지로 버텨요", "body_lines": [["한 줄"]]}), [])
        for prompt in (make_short.CLAUDE_PRACTICAL_SYSTEM_PROMPT,
                       make_short.CLAUDE_ACTION_SYSTEM_PROMPT,
                       make_short.CLAUDE_SYSTEM_PROMPT,
                       make_short.CLAUDE_LEAN_SYSTEM_PROMPT):
            self.assertNotRegex(prompt, r"(?i)thumbs")

    def test_sock_spec_follows_the_real_photos(self):
        spec = content_standard_v3.TAVISPORTS_SOCK_SPEC
        self.assertIn("1:4", spec["toe_split"])
        self.assertIn("3중 곡선 아치", spec["instep_symbol"])
        self.assertIn("가로", spec["ankle_logo"])
        self.assertIn("back ankle cuff", spec["ankle_logo"])
        self.assertIn("태극", spec["ankle_logo"])
        self.assertIn("세로", spec["ankle_logo"])
        self.assertIn("4구역", spec["sole"])
        self.assertIn("실리콘", spec["sole"])

    def test_cut_prompt_separates_close_up_and_action_framing(self):
        first = content_standard_v3.build_cut_prompt(1, "턴할 때 발이 밀려요", "plants big toe")
        self.assertIn("low-angle real product close-up", first)
        self.assertIn("back ankle cuff bottom", first)
        self.assertIn("taegeuk", first)
        self.assertIn("script line this cut must match", first)
        second = content_standard_v3.build_cut_prompt(2, "둘째 컷", "turns left")
        self.assertIn("waist-down", second)
        self.assertIn("feet always in frame", second)

    def test_vertical_calf_logo_is_flagged_but_corrected_prompt_passes(self):
        wrong = ("[Subject] Korean amateur futsal player, black tabi socks (big toe separated only, "
                 "arch logo on instep, blank ankle front, UM SPORTS vertical on back calf, "
                 "silicone grip dots on sole, NO sole logo, NO five-toe)")
        self.assertTrue(content_standard_v3.sock_prompt_problems(wrong))
        good = content_standard_v3.build_cut_prompt(1, "자막", "action")
        self.assertEqual(content_standard_v3.sock_prompt_problems(good), [])
        self.assertEqual(content_standard_v3.sock_prompt_warnings(good), [])
        self.assertEqual(content_standard_v3.pillar_problems("제품"), [])
        self.assertTrue(content_standard_v3.pillar_problems("명언"))

    def test_fallback_rule_lists_photo_and_card_news(self):
        self.assertIn("고화질 실사 사진", content_standard_v3.FALLBACK_RULE)
        self.assertIn("카드뉴스", content_standard_v3.FALLBACK_RULE)
        self.assertEqual(content_standard_v3.FALLBACK_LADDER[-1], "카드뉴스(4컷 정지 카드)")

    def test_prompts_carry_v3_axis_and_exaggeration_rule(self):
        for prompt in (make_short.CLAUDE_PRACTICAL_SYSTEM_PROMPT,
                       make_short.CLAUDE_ACTION_SYSTEM_PROMPT):
            self.assertIn("사소한 1초 공감(POV)", prompt)
            self.assertIn(content_rules.EXAGGERATION_RULE, prompt)
        for prompt in (make_short.CLAUDE_SYSTEM_PROMPT,
                       make_short.CLAUDE_LEAN_SYSTEM_PROMPT):
            self.assertIn(content_rules.EXAGGERATION_RULE, prompt)

    def test_exaggeration_is_refused_by_script_checks_and_main_gate(self):
        quote, problems = make_short.gureum_from_payload(
            {"cuts": ["엉덩이가 잠들면 무릎이 무너진다", "엉덩이 힘을 못 써서 그래요",
                       "밴드 걸고 15회 밀어내요", "엉덩이로 버텨요"],
             "caption": ["한 줄", "두 줄", "#유엠스포츠"]},
            day=make_short.datetime.date(2026, 12, 19), slot="pm")
        self.assertTrue(any("과장·공포" in p and "무너진다" in p for p in problems), problems)
        self.assertEqual(make_short.script_exaggerations(
            {"title": "무릎이 무너진다", "body_lines": [["한 줄"]]}), ["무너진다"])
        self.assertEqual(make_short.script_banned_words(
            {"title": "무릎이 무너진다"}), [])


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
    # 2026-12-16 개편 — B 형식은 6컷(cuts)이다: ①상황 ②왜 ③무엇을 ④어떻게 ⑤오늘 ⑥내일.
    PAYLOAD = {
        "topic": "발목 접질림 반복",
        "hook": ["발목이 접질리면", "한 발로 20초"],
        "cuts": [
            ["발목이 자꾸 접질리면", "걷기가 불편해져요."],
            ["접질린 뒤에는 발목이", "감각이 조금 둔해요."],
            ["한 발로 서는 연습부터", "다시 해 보세요."],
            ["벽을 잡고 한 발 들고", "20초만 버텨요."],
            ["하루에 한 번만 해도", "발목이 덜 흔들려요."],
            ["내일은 무릎에서 봐요."],
        ],
        "title": "발목 자주 접질릴 때, 한 발로 20초",
        "mood": "quiet_grit",
        "keywords": ["발목", "한발서기"],
        "queries": ["close up ankle sock", "athlete gym training",
                    "runner stretching gym", "athlete single leg",
                    "runner track training", "athlete stretching mat"],
    }

    def test_slot_format_is_quote_in_the_morning_and_practical_in_the_evening(self):
        """2026-12-15 확정: 오전 08:30 은 Q(짧은 명언), 저녁 20:00 은 B(실용 정보)."""
        with mock.patch.dict(os.environ, {"SHORTS_FORMAT": ""}):
            self.assertEqual(make_short.slot_format("morning"), "M")     # 12초 한 동작
            self.assertEqual(make_short.slot_format("evening"), "B")
            # 슬롯을 모르는 수동 실행(대본만 보기)은 예전처럼 실용 정보로 둔다.
            self.assertEqual(make_short.slot_format(""), "B")

    def test_slot_format_can_be_forced_to_the_short_quote(self):
        with mock.patch.dict(os.environ, {"SHORTS_FORMAT": "q"}):
            self.assertEqual(make_short.slot_format("evening"), "Q")

    def test_slot_format_can_be_forced_for_a_manual_run(self):
        with mock.patch.dict(os.environ, {"SHORTS_FORMAT": "a"}):
            self.assertEqual(make_short.slot_format("morning"), "A")
        with mock.patch.dict(os.environ, {"SHORTS_FORMAT": "B"}):
            self.assertEqual(make_short.slot_format("evening"), "B")

    def test_practical_payload_builds_b_script(self):
        quote, problems = make_short.practical_from_payload(self.PAYLOAD)
        self.assertEqual(problems, [])
        script = make_short.quote_script(quote)
        self.assertEqual(script["format"], "B")
        # 2026-12-16: ①상황 + 본론 4컷 + ⑥내일 = 6컷 · 약 30초.
        self.assertEqual(script["beats"],
                         ["intro", "body_1", "body_2", "body_3", "body_4", "kill"])
        self.assertAlmostEqual(sum(make_short.beat_weights(script["beats"], "B")), 26.2,
                               places=3)
        caption = make_short.build_caption(script)
        # 캡션은 ①~⑤ 5줄 + 프로필 링크 + 해시태그 3개 — 설명란만 읽어도 해결법을 안다.
        lines = [line for line in caption.splitlines() if line.strip()]
        self.assertEqual(len(lines), 7)
        self.assertNotIn("핵심 답", caption)
        self.assertNotIn("자세·동작 이름", caption)
        self.assertNotIn("관련 근육", caption)
        self.assertNotIn("사진:", caption)
        self.assertNotIn(make_short.DISCLAIMER, caption)
        self.assertEqual(lines[0], "발목이 자꾸 접질리면 걷기가 불편해져요.")
        self.assertEqual(lines[3], "벽을 잡고 한 발 들고 20초만 버텨요.")
        self.assertEqual(lines[5], make_short.PROFILE_LINK_LINE)
        self.assertLessEqual(len(lines[6].split()), 3)
        for tag in lines[6].split():
            self.assertTrue(tag.startswith("#"))
        # 사진 출처·면책은 유튜브 설명란 맨 아래에만 붙는다.
        description = make_short.build_description(dict(script, images=[
            {"credit": "사진: Pexels / Jane"}]))
        self.assertIn(make_short.DISCLAIMER, description)
        self.assertIn("사진: Pexels / Jane", description)
        self.assertTrue(description.index("사진: Pexels / Jane")
                        > description.index(make_short.PROFILE_LINK_LINE))
        self.assertEqual(make_short.script_banned_words(script), [])

    def test_caption_has_no_fake_testimonial_or_hospital_line(self):
        """지어낸 체험담·병원 이야기는 이제 대본 검사기(ai_quote_check)가 잡는다."""
        cuts = [list(cut) for cut in self.PAYLOAD["cuts"]]
        cuts[0] = ["저는 이틀 해보니", "발목이 편해졌어요."]
        _quote, problems = make_short.practical_from_payload(dict(self.PAYLOAD, cuts=cuts))
        self.assertTrue(any("체험담" in problem for problem in problems), problems)
        cuts2 = [list(cut) for cut in self.PAYLOAD["cuts"]]
        cuts2[5] = ["오늘은 여기까지. 병원에 가 보세요."]
        _quote2, problems2 = make_short.practical_from_payload(dict(self.PAYLOAD, cuts=cuts2))
        self.assertTrue(any("병원" in problem for problem in problems2), problems2)
        prompt = make_short.CLAUDE_PRACTICAL_SYSTEM_PROMPT
        self.assertNotIn("병원에 가 보라는", prompt)
        self.assertIn("지어낸 체험담", prompt)
        self.assertIn("병원·약·수술 이야기를 넣지 않는다", prompt)

    def test_practical_payload_rejects_banned_word(self):
        cuts = [list(cut) for cut in self.PAYLOAD["cuts"]]
        cuts[0] = ["균형 잡는 법부터", "천천히 봐요."]
        _quote, problems = make_short.practical_from_payload(dict(self.PAYLOAD, cuts=cuts))
        self.assertTrue(any("금지 단어" in p for p in problems), problems)

    def test_practical_videos_do_not_carry_quote_tags(self):
        quote, _problems = make_short.practical_from_payload(self.PAYLOAD)
        script = make_short.quote_script(quote)
        self.assertNotIn("운동명언", script["tags"])
        self.assertIn("유엠스포츠", script["tags"])
        # A 형식(점검용)은 예전 태그를 그대로 둔다.
        a_script = make_short.quote_script(make_short.find_quote("hugo-night"))
        self.assertIn("운동명언", a_script["tags"])


class PracticalPromptTests(unittest.TestCase):
    """2026-12-14 개편한 B 형식 프롬프트 — 예시가 실제 규격 검사를 통과해야 한다."""

    QUERIES = ["athlete training gym %d" % index for index in range(1, 7)]

    def test_prompt_examples_pass_the_same_checks_as_a_real_script(self):
        self.assertEqual(len(make_short.PRACTICAL_PROMPT_EXAMPLES), 3)
        for index, example in enumerate(make_short.PRACTICAL_PROMPT_EXAMPLES, start=1):
            payload = dict(example, queries=list(self.QUERIES))
            quote, problems = make_short.practical_from_payload(payload)
            self.assertEqual(problems, [], "예시 %d: %s" % (index, problems))
            script = make_short.quote_script(quote)
            self.assertEqual(script["format"], "B")
            self.assertEqual(len(make_short.top_title_lines(script)), 2)   # 상단 제목 두 줄

    def test_prompt_shows_the_three_examples_verbatim(self):
        prompt = make_short.CLAUDE_PRACTICAL_SYSTEM_PROMPT
        for index, example in enumerate(make_short.PRACTICAL_PROMPT_EXAMPLES, start=1):
            self.assertIn("[예시 %d" % index, prompt)
            for cut in example["cuts"]:
                for line in cut:
                    self.assertIn(line, prompt)

    def test_prompt_keeps_the_hard_lines(self):
        prompt = make_short.CLAUDE_PRACTICAL_SYSTEM_PROMPT
        for word in content_rules.BANNED_WORDS + ("Gear",):
            self.assertIn(word, prompt)
        self.assertIn("지어내지 않는다", prompt)
        self.assertIn("30초 세로 영상, 여섯 컷", prompt)

    def test_prompt_is_examples_not_a_rule_checklist(self):
        prompt = make_short.CLAUDE_PRACTICAL_SYSTEM_PROMPT
        for gone in ("[주제 고르기]", "[컷 구성", "[내보내기 전 자체 검수",
                     "[말투 — A 형식과 같은 규칙]"):
            self.assertNotIn(gone, prompt)
        # 예시를 빼면 규칙은 짧아야 한다(예전 프롬프트는 금지·검수 규칙만 20줄이 넘었다).
        rules_only = prompt.replace(make_short.practical_examples_text(), "")
        bullets = [line for line in rules_only.splitlines() if line.startswith("- ")]
        self.assertLessEqual(len(bullets), 16)


class PracticalBackupTests(unittest.TestCase):
    """클로드가 실패한 회차에 쓸 B 형식 백업 대본."""

    def test_backups_pass_the_script_checks(self):
        """백업 대본도 새 6컷 규격(완결성·말투·숫자·검색어 1:1)을 그대로 통과해야 한다."""
        self.assertGreaterEqual(len(make_short.PRACTICAL_BACKUPS), 3)
        for row in make_short.PRACTICAL_BACKUPS:
            self.assertEqual(make_short.ai_quote_check(row), [], row["id"])
            script = make_short.quote_script(row)
            self.assertEqual(script["format"], "B")
            self.assertEqual(make_short.script_banned_words(script), [], row["id"])
            hook = make_short.top_title_lines(script)
            self.assertEqual(len(hook), 2, row["id"])       # 상단 고정 제목 두 줄
            for line in hook:
                self.assertLessEqual(len(line), make_short.PINNED_TITLE_LINE_CHARS, row["id"])
            self.assertTrue(1 <= len(script["title"]) <= 30, row["id"])
            self.assertEqual(len(script["intro_lines"]), 2, row["id"])
            low, high = make_short.body_cut_range("B")
            self.assertTrue(low <= len(script["body_lines"]) <= high, row["id"])
            for group in script["body_lines"]:
                self.assertEqual(len(group), 2, row["id"])       # 컷마다 두 줄
                for line in group:
                    self.assertLessEqual(len(line), make_short.B_STORY_LINE_CHARS, row["id"])
            self.assertEqual(len(script["kill_lines"]), 1, row["id"])
            for line in script["kill_lines"]:
                self.assertLessEqual(len(line), make_short.B_KILL_LINE_CHARS, row["id"])
            self.assertEqual(len(script["beats"]), 6, row["id"])   # ①~⑥
            self.assertEqual(len(script["queries"]), len(script["beats"]), row["id"])
            self.assertIn("유엠스포츠", script["title"] + script["author"])

    def test_backup_selection_avoids_recent_ids(self):
        day = make_short.datetime.date(2026, 12, 14)
        first = make_short.practical_backup_for(day=day)
        second = make_short.practical_backup_for(day=day, recent=[first["id"]])
        self.assertNotEqual(first["id"], second["id"])


if __name__ == "__main__":
    unittest.main()
