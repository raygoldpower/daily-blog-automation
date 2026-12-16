"""Unit tests for make_short.py (no network, no ffmpeg, no upload).

Run from the repository root:
    python3 -m pytest -q
"""

import io
import json
import os
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import make_short  # noqa: E402

SCRIPT = {
    "id": "churchill-never-give-in",
    "quote": "크든 작든, 어떤 일에도 결코 굴하지 마라. 결코, 결코, 결코.",
    "screen": "크든 작든, 어떤 일에도 결코 굴하지 마라. 결코, 결코, 결코.",
    "build": "크든 작든, 어떤 일에도 결코 굴하지 마라. 결코, 결코, 결코.",
    "story": ["전반에 두 골을 내주고도", "경기는 아직 끝나지 않았다.",
              "선수들은 유니폼을 고쳐 입고", "하프라인을 다시 밟았다.",
              "후반 45분을 버틴 팀에게", "기회는 한 번 왔다."],
    "kill": ["무너진 뒤에", "다시 서는 팀이 이긴다"],
    "author": "윈스턴 처칠",
    "author_en": "Winston Churchill",
    "role": "영국 총리 · 제2차 세계대전 지도자",
    "original": "Never give in, never give in, never, never, never.",
    "context": "1941년 10월 29일 해로우 스쿨 연설.",
    "title": "결코 굴하지 마라",
    "mood": "epic_orchestra",
    "keywords": ["버팀", "용기", "포기"],
    "tags": ["버팀", "용기", "운동명언", "유엠스포츠"],
    "queries": ["stadium tunnel empty", "athlete stair sprint",
                "boxer ring exchange", "athlete gym bar",
                "stadium floodlights night", "athlete finish line"],
}


def script_file(workdir, data=None):
    path = os.path.join(workdir, "script.json")
    payload = dict(SCRIPT)
    if data:
        payload.update(data)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False)
    return path


def fake_render(script, out_path, workdir_, **kwargs):
    with open(out_path, "wb") as handle:
        handle.write(b"video")
    return out_path


def run_capture(argv, env=None):
    """main() 를 돌리고 (종료코드, 출력) 을 돌려준다.

    기본은 수동 실행(workflow_dispatch)으로 본다. 예약 실행 게이트를 시험할 때는
    env={"GITHUB_EVENT_NAME": "schedule"} 처럼 넘긴다.
    ANTHROPIC_API_KEY 는 기본으로 지워, 테스트가 이 PC의 키로 실제 API를 부르지 않게 한다.
    클로드 경로를 시험할 때는 env={"ANTHROPIC_API_KEY": "test-key"} 로 넘긴다.
    """
    merged = {"GITHUB_EVENT_NAME": "workflow_dispatch", "ANTHROPIC_API_KEY": "",
              "SHORTS_FORMAT": "", "SHORTS_FALLBACK": ""}
    merged.update(env or {})
    buffer = io.StringIO()
    with mock.patch.dict(os.environ, merged), redirect_stdout(buffer):
        code = make_short.main(argv)
    return code, buffer.getvalue()


def flat(text):
    return re.sub(r"\s+", " ", str(text or "")).strip()


# ---------------------------------------------------------------------------
# 명언 풀: 실제 발언, 분위기·스포츠 장면이 붙어 있고, 화면 문구는 번역문에서 잘라 온다
# ---------------------------------------------------------------------------
class QuotePoolTests(unittest.TestCase):
    def test_pool_has_twenty_or_more_quotes_with_attribution(self):
        self.assertGreaterEqual(len(make_short.QUOTES), 20)
        ids = [quote["id"] for quote in make_short.QUOTES]
        self.assertEqual(len(ids), len(set(ids)), "명언 id가 겹칩니다")
        for quote in make_short.QUOTES:
            for field in ("id", "author", "role", "ko", "story", "kill", "context",
                          "title", "mood"):
                self.assertTrue(str(quote.get(field) or "").strip(),
                                "%s 에 %s 가 비었습니다" % (quote.get("id"), field))
            self.assertTrue(quote.get("themes"), quote["id"])

    def test_intro_cut_shows_the_whole_quote_in_one_piece(self):
        """1컷은 인물 이름과 함께 명언 전문을 보여 준다. 반으로 잘라 본론 컷에 나누지 않는다."""
        for quote in make_short.QUOTES:
            screen = make_short.quote_screen(quote)
            self.assertIn(flat(screen), flat(quote["ko"]),
                          "%s: 화면 문구가 번역문에 없습니다" % quote["id"])
            if not quote.get("display"):
                self.assertEqual(flat(screen), flat(quote["ko"]), quote["id"])
            # 화면 줄을 다시 이으면 명언 전문과 한 글자도 다르면 안 된다(잘림 금지).
            lines = make_short.fit_quote_lines(screen)
            self.assertEqual(flat(" ".join(lines)), flat(screen), quote["id"])

    def test_each_cut_fills_its_own_lines(self):
        for quote in make_short.QUOTES:
            script = make_short.quote_script(quote)
            build, bodies, kill = (script["build_lines"], script["body_lines"],
                                   script["kill_lines"])
            self.assertTrue(build, quote["id"])
            self.assertTrue(kill, quote["id"])
            self.assertLessEqual(len(build), make_short.MAX_BUILD_LINES, quote["id"])
            self.assertEqual(len(bodies), len(make_short.BODY_BEATS), quote["id"])
            for group in bodies:
                self.assertTrue(group, quote["id"])
                self.assertLessEqual(len(group), make_short.BODY_LINES_PER_CUT, quote["id"])
                for line in group:
                    self.assertLessEqual(len(line), make_short.STORY_LINE_CHARS,
                                         "%s: '%s'" % (quote["id"], line))
            self.assertLessEqual(len(kill), make_short.MAX_KILL_LINES, quote["id"])
            for line in build:
                self.assertLessEqual(len(line), make_short.MAX_LINE_CHARS,
                                     "%s: '%s'" % (quote["id"], line))
            for line in kill:
                self.assertLessEqual(len(line), make_short.KILL_LINE_CHARS,
                                     "%s: '%s'" % (quote["id"], line))

    def test_quotes_cover_every_mood_and_the_mood_is_known(self):
        used = {make_short.mood_of(quote) for quote in make_short.QUOTES}
        self.assertEqual(used, set(make_short.MOODS))

    def test_every_quote_names_six_sports_scenes_in_beat_order(self):
        """검색어는 여섯 컷(intro·body_1·body_2·body_3·kill·linger) 순서로 하나씩 있어야 한다."""
        for quote in make_short.QUOTES:
            queries = quote.get("queries") or []
            self.assertEqual(len(queries), len(make_short.BEATS), quote["id"])
            self.assertEqual(len(set(queries)), len(queries), quote["id"])
            for query in queries:
                self.assertTrue(str(query).strip(), quote["id"])
                # 검색어 자체가 스포츠 장면이어야 한다(도시·건물·풍경 검색어 금지).
                self.assertTrue(make_short.image_is_sports({"alt": query}),
                                "%s: 스포츠 장면이 아닙니다 '%s'" % (quote["id"], query))
            # 마지막 본론 컷에는 여운(linger) 사진이 밀려 들어오면 안 된다.
            self.assertNotEqual(
                queries[make_short.BEATS.index("body_3")],
                queries[make_short.BEATS.index("linger")], quote["id"])

    def test_every_quote_has_its_own_six_line_body_story(self):
        """본론 세 컷에 두 줄씩 — 한 편의 이야기로 이어지는 여섯 줄."""
        for quote in make_short.QUOTES:
            story = quote.get("story")
            self.assertTrue(story, quote["id"])
            self.assertEqual(len(story), make_short.MAX_STORY_LINES, quote["id"])
            for line in story:
                self.assertTrue(str(line).strip(), quote["id"])

    def test_story_and_kill_are_new_words_not_the_other_half_of_the_quote(self):
        """본론·kill 컷은 명언의 나머지 반쪽이 아니라 명언 뜻을 받아 새로 쓴 문장이다."""
        for quote in make_short.QUOTES:
            script = make_short.quote_script(quote)
            quote_text = flat(quote["ko"])
            self.assertNotIn(flat(script["kill"]), quote_text, quote["id"])
            self.assertIn(script["kill"].strip()[-1], ".!?",
                          "%s: kill 이 문장으로 끝나지 않습니다" % quote["id"])

    def test_story_has_no_forced_gym_jargon(self):
        """'테이핑·스쿼트 5세트'처럼 뜻과 상관없이 끼워 넣은 운동 단어를 막는다."""
        banned = ("테이핑", "테이프", "스쿼트", "네 바퀴", "5세트", "다섯 세트")
        for quote in make_short.QUOTES:
            script = make_short.quote_script(quote)
            text = " ".join(line for group in script["body_lines"] for line in group)
            for word in banned:
                self.assertNotIn(word, text, "%s: '%s'" % (quote["id"], word))

    def test_default_query_tables_are_sports_scenes(self):
        groups = [make_short.MOOD_QUERIES, make_short.STORY_QUERY_BY_MOOD]
        for group in groups:
            for query in (group.values() if isinstance(group, dict) else [group]):
                queries = query if isinstance(query, (tuple, list)) else [query]
                for item in queries:
                    self.assertTrue(make_short.image_is_sports({"alt": item}), item)
        for query in make_short.ACT_FALLBACK_QUERIES:
            self.assertTrue(make_short.image_is_sports({"alt": query}), query)

    def test_korean_screen_text_has_no_duplicated_particles(self):
        """'당신은 마음은', '나는 실패는'처럼 조사가 겹친 화면 문구를 막는다."""
        topics = {"당신은", "나는", "너는", "우리는", "저는", "그는", "그녀는", "사람은"}
        for quote in make_short.QUOTES:
            text = make_short.quote_screen(quote)
            for sentence in make_short.split_sentences(text):
                words = sentence.split()
                for first, second in zip(words, words[1:]):
                    if first in topics:
                        self.assertFalse(second.endswith(("은", "는")),
                                         "%s: '%s'" % (quote["id"], sentence))

    def test_no_generic_closing_line_is_left_in_the_pool(self):
        """결말 교훈 문구('오늘의 한 걸음이...')를 다시 넣지 않는다."""
        for quote in make_short.QUOTES:
            self.assertNotIn("오늘의 한 걸음", quote["ko"])
            self.assertNotIn("linger", quote)

    def test_every_mood_has_its_own_bgm_file_in_the_repo(self):
        for mood, preset in make_short.MOODS.items():
            path = os.path.join(ROOT, preset["bgm"])
            self.assertTrue(os.path.isfile(path), preset["bgm"])
            self.assertGreater(os.path.getsize(path), 100_000, preset["bgm"])
            self.assertTrue(preset["label"])
            self.assertIn("eq=", preset["eq"])
            self.assertGreater(preset["vignette"], 0)

    def test_jordan_is_still_in_the_pool_but_not_picked_right_after_use(self):
        self.assertTrue([quote for quote in make_short.QUOTES
                         if quote["author"] == "마이클 조던"])
        day = make_short.datetime.date(2026, 12, 8)
        picked = make_short.quote_for(
            day=day, recent=["jordan-accept"],
            recent_authors=["마이클 조던"], recent_moods=["epic_orchestra"])
        self.assertNotEqual(picked["author"], "마이클 조던")
        self.assertNotEqual(make_short.mood_of(picked), "epic_orchestra")


class QuoteSelectionTests(unittest.TestCase):
    def test_same_day_returns_the_same_quote(self):
        day = make_short.datetime.date(2026, 12, 8)
        self.assertEqual(make_short.quote_for(day=day)["id"],
                         make_short.quote_for(day=day)["id"])

    def test_next_day_rotates_to_another_quote(self):
        day = make_short.datetime.date(2026, 12, 8)
        self.assertNotEqual(
            make_short.quote_for(day=day)["id"],
            make_short.quote_for(day=day + make_short.datetime.timedelta(days=1))["id"])

    def test_recent_quotes_are_skipped(self):
        day = make_short.datetime.date(2026, 12, 8)
        recent = [quote["id"] for quote in make_short.QUOTES[:5]]
        self.assertNotIn(make_short.quote_for(day=day, recent=recent)["id"], recent)

    def test_recent_author_and_mood_are_avoided_when_possible(self):
        day = make_short.datetime.date(2026, 12, 8)
        quote = make_short.quote_for(day=day, recent_authors=["마이클 조던"],
                                     recent_moods=["warm_piano"])
        self.assertNotEqual(quote["author"], "마이클 조던")
        self.assertNotEqual(make_short.mood_of(quote), "warm_piano")

    def test_returns_something_even_when_everything_is_recent(self):
        day = make_short.datetime.date(2026, 12, 8)
        recent = [quote["id"] for quote in make_short.QUOTES]
        self.assertIsNotNone(make_short.quote_for(day=day, recent=recent))

    def test_quote_for_mood_stays_inside_the_mood(self):
        day = make_short.datetime.date(2026, 12, 8)
        for mood in make_short.MOODS:
            quote = make_short.quote_for_mood(mood, day=day)
            self.assertEqual(make_short.mood_of(quote), mood)

    def test_month_of_runs_does_not_repeat_an_author_on_consecutive_days(self):
        day = make_short.datetime.date(2026, 12, 8)
        author, seen = "", []
        for offset in range(30):
            quote = make_short.quote_for(day=day + make_short.datetime.timedelta(days=offset),
                                         recent=seen[-14:],
                                         recent_authors=[author],
                                         recent_moods=[])
            self.assertNotEqual(quote["author"], author)
            author = quote["author"]
            seen.append(quote["id"])
        self.assertGreaterEqual(len(set(seen)), 8)


class DisplayTests(unittest.TestCase):
    def test_wrap_lines_keeps_every_word_and_respects_the_width(self):
        text = "일이 어려워서 우리가 시작하지 못하는 것이 아니다."
        lines = make_short.wrap_lines(text)
        self.assertEqual(flat(" ".join(lines)), flat(text))
        for line in lines:
            self.assertLessEqual(len(line), make_short.MAX_LINE_CHARS)

    def test_wrap_balanced_does_not_leave_a_one_word_tail(self):
        lines = make_short.wrap_balanced("그래서 내가 결국 성공한 것이다.")
        self.assertGreaterEqual(len(lines[-1]), 4)
        self.assertEqual(flat(" ".join(lines)), "그래서 내가 결국 성공한 것이다.")

    def test_wrap_balanced_keeps_numbers_with_their_counter(self):
        lines = make_short.wrap_balanced("한 가지 발차기를 1만 번 연습한 사람이 두렵다.")
        for line in lines:
            self.assertFalse(line.endswith("한"), line)

    def test_split_display_prefers_a_sentence_boundary(self):
        part1, part2 = make_short.split_display(
            "누구나 무언가에 실패한다. 하지만 시도하지 않는 것은 받아들일 수 없다.")
        self.assertEqual([flat(line) for line in part1], ["누구나 무언가에 실패한다."])
        self.assertEqual(flat(" ".join(part2)),
                         "하지만 시도하지 않는 것은 받아들일 수 없다.")

    def test_split_display_caps_too_many_lines_with_an_ellipsis(self):
        long_text = "가나다라 마바사아 자차카타 파하가나 다라마바 사아자차 카타파하 " * 6
        part1, part2 = make_short.split_display(long_text)
        self.assertLessEqual(len(part1) + len(part2), make_short.MAX_PART_LINES * 2)
        self.assertTrue((part1 + part2)[-1].endswith("…"))


class ScriptTests(unittest.TestCase):
    def test_quote_script_carries_mood_bgm_and_queries(self):
        quote = make_short.find_quote("churchill-never-give-in")
        script = make_short.quote_script(quote)
        self.assertEqual(script["author"], "윈스턴 처칠")
        self.assertEqual(script["mood"], "epic_orchestra")
        self.assertEqual(script["bgm"], "assets/bgm_epic_orchestra.mp3")
        self.assertEqual(script["tone"]["zoom"], make_short.MOODS["epic_orchestra"]["zoom"])
        self.assertEqual(len(script["queries"]), len(make_short.BEATS))
        self.assertEqual(script["queries"], list(quote["queries"]))
        self.assertEqual(script["quote_lines"], script["build_lines"])
        self.assertEqual(script["screen"], flat(quote["ko"]))
        self.assertEqual(script["kill"], flat(" ".join(quote["kill"])))
        self.assertEqual(script["story_lines"], list(quote["story"]))
        self.assertEqual(script["body_lines"],
                         [list(quote["story"][0:2]), list(quote["story"][2:4]),
                          list(quote["story"][4:6])])

    def test_five_query_legacy_data_keeps_kill_and_linger_in_their_beats(self):
        """예전 다섯 개(intro·build·story·kill·linger)짜리 데이터는 body_3 자리에 한 장을 끼운다."""
        quote = {"id": "legacy-five", "mood": "quiet_grit",
                 "ko": "가", "kill": ("나",),
                 "queries": ("intro scene", "build scene", "story scene",
                             "kill scene", "linger scene")}
        script = make_short.quote_script(quote)
        self.assertEqual(script["queries"][:3], ["intro scene", "build scene", "story scene"])
        self.assertEqual(script["queries"][4:], ["kill scene", "linger scene"])
        self.assertTrue(script["queries"][3], "body_3 장면이 비었습니다")
        self.assertEqual(len(set(script["queries"])), 6)

    def test_four_query_legacy_data_keeps_kill_and_linger_in_their_beats(self):
        """예전 네 개( intro·build·kill·linger )짜리 데이터는 본론 두 자리에 한 장씩 끼운다."""
        quote = {"id": "legacy", "mood": "quiet_grit",
                 "ko": "가", "kill": ("나",),
                 "queries": ("intro scene", "build scene",
                             "kill scene", "linger scene")}
        script = make_short.quote_script(quote)
        self.assertEqual(script["queries"][:2], ["intro scene", "build scene"])
        self.assertEqual(script["queries"][4:], ["kill scene", "linger scene"])
        self.assertTrue(script["queries"][2] and script["queries"][3])
        self.assertEqual(len(set(script["queries"])), 6)

    def test_every_quote_script_keeps_its_six_queries_in_order(self):
        """모든 편에서 컷 순서가 그대로 유지되는지(킬·링거 밀림 없음) 확인한다."""
        for quote in make_short.QUOTES:
            script = make_short.quote_script(quote)
            self.assertEqual(script["queries"], list(quote["queries"]), quote["id"])

    def test_quote_without_queries_takes_six_mood_scenes(self):
        quote = {"id": "no-queries", "mood": "warm_piano", "ko": "가", "kill": "나"}
        script = make_short.quote_script(quote)
        self.assertEqual(script["queries"],
                         list(make_short.MOOD_QUERIES["warm_piano"][:len(make_short.BEATS)]))

    def test_a_four_cut_body_keeps_its_own_number_of_cuts(self):
        """본론이 네 컷이면 컷 이름·자막 타임라인이 그 수를 따라간다(6→7컷)."""
        cuts = 4
        groups = [["%d번째 컷 첫 줄" % index, "%d번째 컷 둘째 줄" % index]
                  for index in range(1, cuts + 1)]
        quote = {"id": "cuts-%d" % cuts, "mood": "warm_piano", "ko": "가", "kill": ("나",),
                 "body_lines": groups,
                 "queries": tuple("running scene %d" % index for index in range(cuts + 3))}
        script = make_short.quote_script(quote)
        names = ["intro"] + ["body_%d" % index for index in range(1, cuts + 1)] \
            + ["kill", "linger"]
        self.assertEqual(script["beats"], names)
        self.assertEqual([layer["name"] for layer in make_short.act_layers(script)], names)
        self.assertEqual(len(script["queries"]), cuts + 3)
        self.assertEqual(script["body_lines"], groups)
        self.assertEqual(len(script["story_lines"]), cuts * 2)

    def test_unknown_quote_id_stops_with_a_clear_message(self):
        with self.assertRaises(SystemExit):
            make_short.find_quote("no-such-quote")

    def test_youtube_title_is_the_core_line_and_the_author(self):
        self.assertEqual(make_short.youtube_title(SCRIPT), "결코 굴하지 마라 — 윈스턴 처칠")
        self.assertEqual(len(make_short.youtube_title({"title": "가" * 200})), 95)

    def test_load_script_keeps_the_quote_whole_and_reads_story_and_kill(self):
        with tempfile.TemporaryDirectory() as workdir:
            path = script_file(workdir)
            script = make_short.load_script(path)
        self.assertEqual(flat(" ".join(script["build_lines"])), flat(SCRIPT["build"]))
        self.assertEqual(script["story_lines"], SCRIPT["story"])
        self.assertEqual(script["kill_lines"], SCRIPT["kill"])
        self.assertEqual(script["quote_lines"], script["build_lines"])
        self.assertEqual(script["mood"], "epic_orchestra")
        self.assertEqual(script["bgm"], "assets/bgm_epic_orchestra.mp3")

    def test_load_script_wraps_a_scenario_written_as_one_string(self):
        with tempfile.TemporaryDirectory() as workdir:
            path = script_file(workdir, {"story": "짐을 내려놓고 다시 신발을 묶는다." * 3,
                                         "kill": "다시 서는 사람이 이긴다."})
            script = make_short.load_script(path)
        self.assertTrue(script["story_lines"])
        self.assertTrue(script["kill_lines"])
        self.assertLessEqual(len(script["story_lines"]), make_short.MAX_STORY_LINES)
        self.assertEqual(len(script["body_lines"]), len(make_short.BODY_BEATS))
        self.assertTrue(all(script["body_lines"]), script["body_lines"])

    def test_load_script_requires_a_quote(self):
        with tempfile.TemporaryDirectory() as workdir:
            path = os.path.join(workdir, "bare.json")
            with open(path, "w", encoding="utf-8") as handle:
                json.dump({"title": "x", "author": "y"}, handle)
            with self.assertRaises(ValueError):
                make_short.load_script(path)


# ---------------------------------------------------------------------------
# 자막 타이포그래피
# ---------------------------------------------------------------------------
class TypographyTests(unittest.TestCase):
    def test_font_is_shipped_with_the_repo(self):
        path = make_short.find_font_file()
        self.assertIsNotNone(path)
        self.assertTrue(os.path.isfile(path))
        self.assertIn("Pretendard-ExtraBold", path)

    def test_fit_font_size_shrinks_for_a_longer_line(self):
        short = make_short.fit_font_size(["짧은 줄"])
        long = make_short.fit_font_size(["가나다라마바사아자차카타파하가나다라"])
        self.assertEqual(short, make_short.MAX_FONT_SIZE)
        self.assertLess(long, short)
        self.assertGreaterEqual(long, make_short.MIN_FONT_SIZE)

    def test_overlay_is_a_full_frame_with_ink_around_the_requested_centre(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as workdir:
            path = os.path.join(workdir, "t.png")
            make_short.render_overlay({"lines": ["윈스턴 처칠"], "center": 0.47}, path)
            image = Image.open(path)
            box = image.split()[3].getbbox()
        self.assertEqual(image.size, (make_short.WIDTH, make_short.HEIGHT))
        self.assertAlmostEqual(((box[1] + box[3]) / 2) / make_short.HEIGHT, 0.47, delta=0.05)

    def test_overlay_rows_do_not_overlap(self):
        """SPORTS QUOTE 와 이름·소개가 겹쳐 그려지면 안 된다."""
        import numpy as np
        from PIL import Image

        layer = {"lines": ["윈스턴 처칠"], "eyebrow": "SPORTS QUOTE",
                 "sub": "영국 총리 · 제2차 세계대전 지도자", "center": 0.47,
                 "max_size": 88, "min_size": 56, "watermark": "@umsportskorea"}
        with tempfile.TemporaryDirectory() as workdir:
            path = os.path.join(workdir, "t.png")
            make_short.render_overlay(layer, path)
            alpha = np.array(Image.open(path).split()[3])
        rows = np.where(alpha.max(axis=1) > 40)[0]
        bands, start, previous = 0, None, None
        for row in rows:
            if previous is None or row - previous > 3:
                bands += 1
            previous = row
        self.assertGreaterEqual(bands, 3)

    def test_watermark_sits_in_the_bottom_right_corner(self):
        import numpy as np
        from PIL import Image

        with tempfile.TemporaryDirectory() as workdir:
            plain = os.path.join(workdir, "plain.png")
            mark = os.path.join(workdir, "mark.png")
            make_short.render_overlay({"lines": ["결코 굴하지 마라"], "center": 0.60}, plain)
            make_short.render_overlay({"lines": ["결코 굴하지 마라"], "center": 0.60,
                                       "watermark": "@umsportskorea"}, mark)
            base = np.array(Image.open(plain).split()[3])
            water = np.array(Image.open(mark).split()[3])
        extra = np.where((water > 40) & (base <= 40))
        self.assertTrue(len(extra[0]), "워터마크가 그려지지 않았습니다")
        rows, cols = extra
        self.assertGreater(min(rows), make_short.HEIGHT * 0.85)
        self.assertGreater(min(cols), make_short.WIDTH * 0.5)

    def test_overlay_needs_some_text(self):
        with tempfile.TemporaryDirectory() as workdir:
            with self.assertRaises(ValueError):
                make_short.render_overlay({}, os.path.join(workdir, "x.png"))
            # 워터마크만 있는 레이어(마지막 여운 컷)는 허용한다.
            path = make_short.render_overlay(
                {"watermark": "@umsportskorea"}, os.path.join(workdir, "w.png"))
            self.assertTrue(os.path.isfile(path))

    def test_act_layers_cover_the_six_cuts_in_order(self):
        script = make_short.quote_script(make_short.find_quote("churchill-never-give-in"))
        layers = make_short.act_layers(script)
        self.assertEqual([layer["name"] for layer in layers],
                         ["intro", "body_1", "body_2", "body_3", "kill", "linger"])
        self.assertEqual([(layer["start"], layer["end"]) for layer in layers],
                         [(0.0, 3.0), (3.0, 8.0), (8.0, 13.0),
                          (13.0, 18.0), (18.0, 23.5), (23.5, 28.5)])
        for layer in layers:
            self.assertLess(layer["fade_in_at"], layer["end"])
            self.assertLessEqual(layer["fade_out_at"], layer["end"])

    def test_intro_layer_holds_the_name_role_and_the_whole_quote(self):
        script = make_short.quote_script(make_short.find_quote("churchill-never-give-in"))
        layers = {layer["name"]: layer for layer in make_short.act_layers(script)}
        self.assertEqual(layers["intro"]["eyebrow"], "UM SPORTS")
        self.assertEqual(layers["intro"]["lines"], ["윈스턴 처칠"])
        self.assertIn("총리", layers["intro"]["sub"])
        self.assertEqual(layers["intro"]["quote_lines"], script["build_lines"])
        for name, group in zip(make_short.BODY_BEATS, script["body_lines"]):
            self.assertEqual(layers[name]["lines"], group)
        self.assertEqual(layers["kill"]["lines"], script["kill_lines"])
        self.assertGreater(layers["kill"]["max_size"], layers["body_1"]["max_size"])
        self.assertEqual(layers["linger"]["lines"], ["당신의 도전을 응원합니다."])
        self.assertEqual(layers["linger"]["eyebrow"], "UM SPORTS")
        self.assertEqual(layers["linger"]["watermark"], make_short.BRAND_HANDLE)
        for layer in layers.values():
            self.assertEqual(layer["watermark"], make_short.BRAND_HANDLE)
            for line in (layer.get("lines") or []) + (layer.get("quote_lines") or []):
                self.assertNotIn("유엠스포츠", line)

    def test_cheer_lines_drop_the_korean_wordmark_that_repeats_um_sports(self):
        """영문 UM SPORTS 아래에 한글 '유엠스포츠'가 또 나오면 안 된다."""
        self.assertEqual(
            make_short._cheer_lines({"cheer_lines": ["당신의 도전을 응원합니다.", "유엠스포츠"]}),
            ["당신의 도전을 응원합니다."])
        self.assertEqual(make_short._cheer_lines({"cheer_lines": ["유엠스포츠"]}),
                         ["당신의 도전을 응원합니다."])
        self.assertEqual(make_short._cheer_lines({"cheer_lines": ["오늘도 함께 달립시다"]}),
                         ["오늘도 함께 달립시다"])
        script = make_short.quote_script(make_short.find_quote("aurelius-mind"))
        script["cheer_lines"] = ["당신의 도전을 응원합니다.", "유엠스포츠"]
        layers = {layer["name"]: layer for layer in make_short.act_layers(script)}
        self.assertEqual(layers["linger"]["lines"], ["당신의 도전을 응원합니다."])

    def test_every_beat_sits_inside_the_photo_box(self):
        """컷 자막은 가운데 사진 박스(27~72%) 안쪽, 상단 제목과 떨어진 자리에 온다."""
        script = make_short.quote_script(make_short.find_quote("aurelius-mind"))
        layers = make_short.act_layers(script)
        self.assertEqual(len(layers), len(make_short.beats_for(script)))
        for layer in layers:
            self.assertAlmostEqual(layer["center"], make_short.SUBTITLE_CENTER_Y, places=3)
            self.assertGreater(layer["center"], make_short.PHOTO_BOX_TOP)
            self.assertLess(layer["center"],
                            make_short.PHOTO_BOX_TOP + make_short.PHOTO_BOX_HEIGHT)

    def test_rendered_text_keeps_clear_of_both_edges(self):
        """좌우 안전 여백 밖으로 글자가 나가면 우측 쇼츠 아이콘과 겹친다."""
        import numpy as np
        from PIL import Image

        script = make_short.quote_script(make_short.find_quote("aurelius-mind"))
        with tempfile.TemporaryDirectory() as workdir:
            for layer in make_short.render_text_layers(script, workdir):
                # 워터마크(오른쪽 아래)는 따로 그리는 것이므로 글자 영역만 본다.
                alpha = np.array(Image.open(layer["path"]).split()[3])
                ink = alpha[:int(make_short.HEIGHT * 0.82)]
                cols = np.where(ink.max(axis=0) > 200)[0]
                self.assertTrue(len(cols), layer["name"] + " 글자가 없습니다")
                self.assertGreaterEqual(int(cols.min()), make_short.SAFE_MARGIN_X,
                                        layer["name"] + " 왼쪽으로 넘쳤습니다")
                self.assertLessEqual(int(cols.max()),
                                     make_short.WIDTH - make_short.SAFE_MARGIN_X,
                                     layer["name"] + " 오른쪽으로 넘쳤습니다")

    def test_render_text_layers_writes_one_png_per_beat_and_the_pinned_title(self):
        script = make_short.quote_script(make_short.find_quote("hugo-night"))
        with tempfile.TemporaryDirectory() as workdir:
            layers = make_short.render_text_layers(script, workdir)
            paths = [layer["path"] for layer in layers]
            self.assertEqual(len(paths), len(make_short.BEATS) + 1)
            for path in paths:
                self.assertTrue(os.path.isfile(path))
                self.assertTrue(os.path.basename(path).startswith("text_"))
            # 상단 고정 제목은 맨 마지막에 그려 어떤 컷 위에서도 가장 위에 온다.
            self.assertEqual(layers[-1]["name"], "title_hook")
            self.assertTrue(os.path.basename(layers[-1]["path"]).startswith("text_title_hook"))


# ---------------------------------------------------------------------------
# 상단 고정 제목 (2줄 훅)
# ---------------------------------------------------------------------------
class PinnedTitleTests(unittest.TestCase):
    """2026-12-13 레퍼런스: 영상 위에 끝까지 붙는 2줄 제목 — 1줄 흰색, 2줄 시안."""

    DAY = make_short.today_kst()

    def test_pinned_title_spans_the_whole_video_at_the_top(self):
        script = make_short.quote_script(make_short.find_quote("churchill-never-give-in"))
        layer = make_short.pinned_title_layer(script, total=31)
        self.assertEqual(layer["name"], "title_hook")
        self.assertEqual((layer["start"], layer["end"]), (0.0, 31.0))
        self.assertAlmostEqual(layer["center"], make_short.PINNED_TITLE_CENTER_Y, places=3)
        self.assertEqual(layer["line_colors"][0], (255, 255, 255, 255))
        self.assertEqual(layer["line_colors"][1], make_short.PINNED_TITLE_ACCENT)
        self.assertLessEqual(layer["fade_out_at"], layer["end"])
        self.assertLess(layer["fade_in_at"], layer["end"])
        for line in layer["lines"]:
            self.assertLessEqual(len(line), make_short.PINNED_TITLE_LINE_CHARS, line)

    def test_a_pool_quote_gets_a_two_line_hook_from_its_own_words(self):
        script = make_short.quote_script(make_short.find_quote("churchill-never-give-in"))
        self.assertEqual(make_short.pinned_title_lines(script), ["결코 굴하지 마라", "처칠의 한마디"])

    def test_pool_quotes_no_longer_get_a_top_title(self):
        """2026-12-16: 명언(Q)은 자동 발행에서 빠졌고, 화면 위 제목도 쓰지 않는다."""
        for quote in make_short.LEAN_QUOTES:
            script = make_short.lean_quote_script(quote)
            self.assertEqual(make_short.top_title_lines(script), [], quote["id"])
            self.assertIsNone(make_short.pinned_title_layer(script, total=13.5))

    def test_ai_hook_becomes_the_pinned_title(self):
        quote, problems = make_short.ai_quote_from_payload(dict(CLAUDE_SCRIPT), day=self.DAY)
        self.assertEqual(problems, [])
        script = make_short.quote_script(quote)
        self.assertEqual(make_short.pinned_title_lines(script),
                         CLAUDE_SCRIPT["hook"])

    def test_a_hand_written_script_can_pin_its_own_hook(self):
        hook = ["굴하지 않는 하루", "다시 걷는 법"]
        with tempfile.TemporaryDirectory() as workdir:
            script = make_short.load_script(script_file(workdir, {"hook": hook}))
        self.assertEqual(script["hook_lines"], hook)
        self.assertEqual(make_short.pinned_title_lines(script), hook)

    def test_a_hook_line_that_breaks_the_rule_is_rejected(self):
        payload = dict(CLAUDE_SCRIPT, hook=["이 줄은 열세 자를 넘기는 아주 긴 제목 줄입니다", "둘째 줄"])
        _quote, problems = make_short.ai_quote_from_payload(payload, day=self.DAY)
        self.assertTrue([problem for problem in problems if "hook 줄" in problem], problems)

    def test_an_ai_payload_without_a_hook_asks_for_a_repair(self):
        payload = dict(CLAUDE_SCRIPT)
        payload.pop("hook")
        _quote, problems = make_short.ai_quote_from_payload(payload, day=self.DAY)
        self.assertTrue([problem for problem in problems if "hook" in problem], problems)

    def test_second_hook_line_is_drawn_in_the_accent_colour(self):
        import numpy as np
        from PIL import Image

        layer = {"lines": ["불평만 하던 내가", "생각을 바꾼 영상"],
                 "line_colors": [(255, 255, 255, 255), make_short.PINNED_TITLE_ACCENT],
                 "center": make_short.PINNED_TITLE_CENTER_Y,
                 "max_size": make_short.PINNED_TITLE_MAX_FONT,
                 "min_size": make_short.PINNED_TITLE_MIN_FONT}
        with tempfile.TemporaryDirectory() as workdir:
            path = os.path.join(workdir, "hook.png")
            make_short.render_overlay(layer, path)
            image = np.array(Image.open(path).convert("RGBA"))
        alpha = image[:, :, 3]
        rows = np.where(alpha.max(axis=1) > 200)[0]
        self.assertTrue(len(rows), "제목이 그려지지 않았습니다")
        middle = (int(rows.min()) + int(rows.max())) // 2
        top = image[rows.min():middle][alpha[rows.min():middle] > 200]
        bottom = image[middle:rows.max()][alpha[middle:rows.max()] > 200]
        self.assertTrue(len(top) and len(bottom))
        self.assertGreater(int(top[:, 2].mean()) - int(top[:, 0].mean()), -10)   # 흰색
        self.assertGreater(int(bottom[:, 2].mean()) - int(bottom[:, 0].mean()), 40)  # 시안

    def test_rendered_hook_stays_above_every_cut(self):
        """그린 뒤 픽셀로 확인: 제목은 위쪽 22% 안, 본문 글자는 45% 아래에서 시작한다."""
        import numpy as np
        from PIL import Image

        script = make_short.quote_script(make_short.find_quote("aurelius-mind"))
        with tempfile.TemporaryDirectory() as workdir:
            layers = make_short.render_text_layers(script, workdir)
            title = layers[-1]
            self.assertEqual(title["name"], "title_hook")
            alpha = np.array(Image.open(title["path"]).split()[3])
            rows = np.where(alpha.max(axis=1) > 60)[0]
            self.assertTrue(len(rows), "상단 제목이 그려지지 않았습니다")
            title_bottom = int(rows.max())
            self.assertLessEqual(title_bottom, make_short.HEIGHT * 0.22)
            for layer in layers[:-1]:
                alpha = np.array(Image.open(layer["path"]).split()[3])
                ink = np.where(alpha.max(axis=1) > 200)[0]
                self.assertTrue(len(ink), layer["name"] + " 글자가 없습니다")
                self.assertGreater(int(ink.min()), title_bottom,
                                   layer["name"] + " 가 상단 제목과 겹칩니다")


# ---------------------------------------------------------------------------
# 컷 길이 계산
# ---------------------------------------------------------------------------
class FrameMathTests(unittest.TestCase):
    def test_beat_seconds_add_up_to_the_whole_video(self):
        self.assertEqual(sum(make_short.act_seconds(31)), 31)
        self.assertEqual(make_short.act_seconds(31), (5.5, 5.0, 5.0, 5.0, 5.5, 5.0))
        self.assertEqual(sum(make_short.act_seconds(22)), 22)
        self.assertEqual(sum(make_short.act_seconds(15)), 15)

    def test_the_opening_and_kill_cuts_get_the_most_time(self):
        seconds = make_short.act_seconds(31)
        self.assertEqual(seconds[0], max(seconds))
        self.assertEqual(seconds[make_short.BEATS.index("kill")], max(seconds))
        for name in make_short.BODY_BEATS:
            self.assertLess(seconds[make_short.BEATS.index(name)], max(seconds))

    def test_act_windows_are_contiguous(self):
        windows = make_short.act_windows(31)
        self.assertEqual(windows, [(0.0, 5.5), (5.5, 10.5), (10.5, 15.5),
                                   (15.5, 20.5), (20.5, 26.0), (26.0, 31.0)])
        for (_, end), (start, _) in zip(windows, windows[1:]):
            self.assertEqual(end, start)

    def test_clip_durations_plus_crossfades_cover_the_video(self):
        seconds = make_short.act_seconds(31)
        durations = make_short.clip_durations(seconds)
        total = sum(durations) - make_short.ACT_GAP * (len(durations) - 1)
        self.assertAlmostEqual(total, 31.0, places=3)
        self.assertEqual(durations, [6.0, 5.5, 5.5, 5.5, 6.0, 5.0])

    def test_clip_offsets_account_for_the_overlap(self):
        durations = make_short.clip_durations(make_short.act_seconds(31))
        offsets = make_short.clip_offsets(durations)
        self.assertEqual(offsets[0], 0.0)
        for expected, value in zip((5.5, 10.5, 15.5, 20.5, 26.0), offsets[1:]):
            self.assertAlmostEqual(value, expected, places=3)

    def test_the_video_grows_with_the_cut_count(self):
        """6컷 31초 · 7컷 36초 — 쇼츠 60초 안에서 컷당 5초 안팍을 지킨다."""
        for cuts, seconds in ((3, 28.5), (4, 33.5)):      # 첫 컷 3초로 당겨 합이 줄었다
            beats = ("intro",) + tuple("body_%d" % index for index in range(1, cuts + 1)) \
                + ("kill", "linger")
            weights = make_short.beat_weights(beats)
            self.assertEqual(make_short.scene_total(beats), seconds)
            self.assertEqual(sum(make_short.act_seconds(None, weights)), seconds)
            self.assertLess(seconds, 60.0)
            windows = make_short.act_windows(None, weights)
            self.assertEqual(len(windows), len(beats))
            self.assertEqual(windows[0][0], 0.0)
            self.assertAlmostEqual(windows[-1][1], seconds, places=3)
            for (_, end), (start, _) in zip(windows, windows[1:]):
                self.assertEqual(end, start)
            for start, end in windows:
                self.assertAlmostEqual(end - start, seconds / len(beats), delta=2.0)

    def test_six_and_seven_cuts_keep_the_kill_and_linger_at_the_end(self):
        for cuts in (3, 4):
            groups = [["본론 %d컷 한 줄" % index, "본론 %d컷 두 줄" % index]
                      for index in range(1, cuts + 1)]
            script = make_short.quote_script({"id": "timeline-%d" % cuts, "ko": "가나다",
                                              "kill": ("라마바",), "body_lines": groups})
            layers = make_short.act_layers(script)
            self.assertEqual(len(layers), cuts + 3)
            self.assertEqual(layers[0]["name"], "intro")
            self.assertEqual(layers[-2]["name"], "kill")
            self.assertEqual(layers[-1]["name"], "linger")
            for name, group in zip([layer["name"] for layer in layers[1:-2]], groups):
                self.assertTrue(name.startswith("body_"))
            self.assertEqual([layer["lines"] for layer in layers[1:-2]], groups)
            self.assertAlmostEqual(layers[-1]["end"],
                                   make_short.scene_total(script["beats"]), places=3)
            self.assertEqual([layer["start"] for layer in layers],
                             sorted(layer["start"] for layer in layers))


# ---------------------------------------------------------------------------
# 설명란
# ---------------------------------------------------------------------------
class CaptionTests(unittest.TestCase):
    def test_caption_carries_the_real_quote_author_and_background(self):
        script = make_short.load_script(script_file(tempfile.mkdtemp()))
        script["images"] = [{"credit": "사진: Pexels / Jane"}]
        text = make_short.build_caption(script)
        self.assertIn(SCRIPT["quote"], text)
        self.assertIn("— 윈스턴 처칠 (Winston Churchill) · 영국 총리", text)
        self.assertIn("해로우 스쿨 연설", text)
        self.assertIn("핵심 키워드: 버팀 · 용기 · 포기", text)
        self.assertIn("#버팀 #용기 #운동명언 #유엠스포츠", text)
        self.assertIn("사진: Pexels / Jane", text)

    def test_pure_motivation_caption_has_no_workout_answer_block(self):
        script = make_short.load_script(script_file(tempfile.mkdtemp()))
        text = make_short.build_caption(script)
        self.assertNotIn("🎯", text)
        self.assertNotIn("자세·동작 이름", text)
        self.assertNotIn(make_short.DISCLAIMER, text)

    def test_workout_caption_keeps_the_answer_block_and_disclaimer(self):
        script = make_short.load_script(script_file(tempfile.mkdtemp(), {
            "answer": "스쿼트할 때 발목이 아프다면 배측굴곡 부족입니다.",
            "pose": "월 앤클 스트레치(Wall Ankle Stretch)",
            "muscles": "전경골근(Tibialis Anterior)"}))
        text = make_short.build_caption(script)
        self.assertTrue(text.startswith("🎯 핵심 답: 스쿼트할 때"))
        self.assertIn("🏃 자세·동작 이름: 월 앤클 스트레치", text)
        self.assertIn(make_short.DISCLAIMER, text)

    def test_caption_has_no_link_or_subscribe_bait(self):
        text = make_short.build_caption(make_short.load_script(script_file(tempfile.mkdtemp())))
        self.assertNotIn("https://", text)
        self.assertNotIn("구독", text)
        self.assertNotIn("블로그", text)

    def test_caption_lists_each_photo_credit_once(self):
        script = make_short.load_script(script_file(tempfile.mkdtemp()))
        text = make_short.build_caption(dict(script, images=[
            {"credit": "사진: Pexels / A"}, {"credit": "사진: Pexels / A"}]))
        self.assertEqual(text.count("사진: Pexels / A"), 1)

    def test_caption_lists_only_the_three_background_photos(self):
        """배경은 세 장이라 크레딧도 세 줄만 붙는다."""
        script = make_short.load_script(script_file(tempfile.mkdtemp()))
        text = make_short.build_caption(dict(script, images=[
            {"credit": "사진: Pexels / A"}, {"credit": "사진: Pexels / B"},
            {"credit": "사진: Pexels / C"}]))
        for credit in ("사진: Pexels / A", "사진: Pexels / B", "사진: Pexels / C"):
            self.assertEqual(text.count(credit), 1)

    def test_reels_caption_puts_the_title_first_and_clips_to_the_limit(self):
        caption = make_short.reels_caption("결코 굴하지 마라", "요약\n\n#버팀")
        self.assertTrue(caption.startswith("결코 굴하지 마라\n\n"))
        long = make_short.reels_caption("제목", "가" * 3000)
        self.assertEqual(len(long), make_short.IG_CAPTION_LIMIT)
        self.assertTrue(long.endswith("…"))


# ---------------------------------------------------------------------------
# 사진 고르기 (모든 명언을 스포츠 장면으로 푼다)
# ---------------------------------------------------------------------------
class PhotoSelectionTests(unittest.TestCase):
    def _photo(self, url, credit="사진: Pexels / Jane", alt="", tags=""):
        return {"url": url, "credit": credit, "alt": alt, "tags": tags, "fit": "cover"}

    def test_pick_photos_takes_one_per_query_and_skips_repeats(self):
        asked = []

        def fake_search(query, count=4, timeout=15):
            asked.append(query)
            return [self._photo("https://img/" + query.replace(" ", "-") + ".jpg",
                                alt=query)]

        with mock.patch.object(make_short, "search_stock_photos", side_effect=fake_search):
            photos = make_short.pick_photos(["runner blocks", "boxer gym"], count=1)
        self.assertEqual(len(photos), 1)
        self.assertEqual(asked, ["runner blocks"])

    def test_prepare_act_photos_picks_one_photo_per_cut(self):
        """컷이 6개면 사진도 6장 — 검색어와 사진이 1:1로 맞는다(2026-12-16)."""
        def fake_search(query, count=4, timeout=15):
            return [self._photo("https://img/" + query.replace(" ", "-") + ".jpg",
                                alt=query + " athlete training")]

        queries = ["baseball batter swing", "baseball pitcher throw",
                   "baseball runner base", "baseball catcher gear",
                   "baseball dugout bench", "baseball stadium night",
                   "baseball coach talk"]
        with mock.patch.object(make_short, "search_stock_photos", side_effect=fake_search):
            photos = make_short.prepare_act_photos(
                {"format": "B", "body_lines": [["가", "나"]] * 4, "queries": queries})
        self.assertEqual(len(photos), 6)
        self.assertTrue(all(photos))
        # 검색어가 컷 순서대로 1:1 로 들어간다(intro · body_1~4 · kill).
        self.assertIn("baseball-batter-swing", photos[0]["url"])
        self.assertIn("baseball-pitcher-throw", photos[1]["url"])
        self.assertIn("baseball-stadium-night", photos[5]["url"])
        self.assertEqual(len({photo["url"] for photo in photos}), 6)

    def test_kill_photo_skips_equipment_shelves_brands_and_still_life(self):
        """kill·linger 는 동작이 보이는 사진만 — 장비 진열·상표·정물은 후보에서 뺔다.

        2026-12-13 킬 컷에 Wilson·HEAD·Babolat 라켓 진열 클로즈업이 깔린 문제(REPORT 3-1 (d)).
        """
        def fake_search(query, count=4, timeout=15):
            return [
                self._photo("https://img/shelf.jpg",
                            alt="A close-up of various tennis rackets stacked closely together indoors."),
                self._photo("https://img/brand.jpg",
                            alt="tennis player serving with a Wilson racket on court"),
                self._photo("https://img/hold.jpg",
                            alt="tennis player gripping a racket before serving, training"),
            ]

        script = {"body_lines": [["가", "나"], ["다", "라"], ["마", "바"]],
                  "queries": ["tennis court player", "tennis player moving",
                              "tennis player training", "tennis match",
                              "tennis player gripping racket", "tennis court empty"]}
        with mock.patch.object(make_short, "search_stock_photos", side_effect=fake_search):
            photos = make_short.prepare_act_photos(script)
        self.assertIn("hold.jpg", photos[2]["url"])
        self.assertNotIn("shelf.jpg", [photo["url"] for photo in photos])
        self.assertNotIn("brand.jpg", [photo["url"] for photo in photos])

    def test_brand_words_match_whole_words_only(self):
        self.assertTrue(make_short._has_brand_word({"alt": "HEAD tennis racket on court"}))
        self.assertFalse(make_short._has_brand_word({"alt": "athlete with a headband running"}))
        self.assertTrue(make_short._is_object_only({"alt": "rackets stacked in a shop"}))
        self.assertTrue(make_short._has_action_word({"alt": "player serving on court"}))
        self.assertFalse(make_short._has_action_word({"alt": "empty court at dawn"}))

    def test_each_cut_gets_its_own_photo(self):
        """2026-12-16 — 사진은 컷마다 한 장(1:1). '동작' 자막이 '결과' 사진 위에 깔리지 않는다."""
        def fake_search(query, count=4, timeout=15):
            return [self._photo("https://img/" + query.replace(" ", "-") + ".jpg",
                                alt=query + " athlete training")]

        beats = ("intro", "body_1", "body_2", "body_3", "body_4", "kill")
        with mock.patch.object(make_short, "search_stock_photos", side_effect=fake_search):
            photos = make_short.prepare_act_photos(
                {"format": "B", "body_lines": [["가", "나"]] * 4,
                 "queries": ["boxing gym %d" % index for index in range(1, 8)]})
        self.assertEqual(len(photos), 6)
        self.assertEqual([make_short.photo_index(beat) for beat in beats], [0, 1, 2, 3, 4, 5])
        for index, beat in enumerate(beats):
            self.assertIs(make_short.beat_photo(photos, beat), photos[index])
        # 첫 사진은 부위 클로즈업 — 검색어에 close up 이 붙는다(벤치마킹 §8-2).
        self.assertIn("close-up-boxing-gym-1", photos[0]["url"])
        segments = make_short.photo_segments(beats)
        self.assertEqual([name.split("#")[0] for name, _, _ in segments],
                         ["intro", "body_1", "body_2", "body_3", "body_4", "kill"])

    def test_the_photo_segments_still_cover_the_whole_timeline(self):
        beats = ("intro", "body_1", "body_2", "body_3", "body_4", "kill", "linger")
        total = make_short.scene_total(beats)
        segments = make_short.photo_segments(beats)
        seconds = make_short.act_seconds(total, make_short.beat_weights(beats))
        lengths = make_short.segment_seconds(seconds, segments)
        self.assertAlmostEqual(sum(lengths), total, places=3)
        durations = make_short.clip_durations(lengths)
        self.assertEqual(len(durations), len(segments))
        covered = sum(durations) - make_short.ACT_GAP * (len(durations) - 1)
        self.assertAlmostEqual(covered, total, places=3)

    def test_prepare_act_photos_fills_missing_queries_for_a_six_cut_script(self):
        def fake_search(query, count=4, timeout=15):
            return [self._photo("https://img/" + query.replace(" ", "-") + ".jpg",
                                alt=query + " athlete training")]

        script = {"format": "B", "mood": "quiet_grit", "body_lines": [["가", "나"]] * 4,
                  "queries": ["athlete sprint %d" % index for index in range(1, 5)]}
        with mock.patch.object(make_short, "search_stock_photos", side_effect=fake_search):
            photos = make_short.prepare_act_photos(script)
        self.assertEqual(len(photos), 6)
        self.assertTrue(all(photos), "빈 사진이 있습니다")

    def test_prepare_act_photos_prefers_a_new_photo_for_each_slot(self):
        """새 사진이 있으면 자리마다 다른 사진을 쓴다(재사용은 마지막 수단)."""
        def fake_search(query, count=4, timeout=15):
            return [self._photo("https://img/" + query.replace(" ", "-") + ".jpg",
                                alt=query + " athlete training")]

        with mock.patch.object(make_short, "search_stock_photos", side_effect=fake_search):
            photos = make_short.prepare_act_photos(
                {"queries": ["boxing aaa", "boxing bbb", "boxing ccc", "boxing ddd"]})
        urls = [photo["url"] for photo in photos if photo]
        self.assertEqual(len(urls), len(set(urls)))

    def test_a_slot_without_a_new_photo_reuses_one_instead_of_going_black(self):
        """새 사진을 못 찾은 자리는 다른 컷 사진을 그대로 쓴다(검정 배경 금지)."""
        def fake_search(query, count=4, timeout=15):
            return [self._photo("https://img/same.jpg", alt=query + " athlete training")]

        with mock.patch.object(make_short, "search_stock_photos", side_effect=fake_search):
            photos = make_short.prepare_act_photos(
                {"queries": ["boxing aaa", "boxing bbb", "boxing ccc", "boxing ddd"]})
        self.assertTrue(all(photos), photos)
        self.assertEqual(len({photo["url"] for photo in photos}), 1)

    def test_prepare_act_photos_falls_back_when_a_beat_finds_nothing(self):
        def fake_search(query, count=4, timeout=15):
            if "nothing" in query:
                return []
            return [self._photo("https://img/" + query.replace(" ", "-") + ".jpg",
                                alt=query)]

        with mock.patch.object(make_short, "search_stock_photos", side_effect=fake_search):
            photos = make_short.prepare_act_photos(
                {"queries": ["nothing here", "basketball training",
                             "basketball game dunk", "basketball court night"]})
        self.assertTrue(photos[0])
        # 빈 경기장('stadium dawn empty') 대신 사람이 움직이는 예비 검색어를 쓴다.
        self.assertIn("athlete", photos[0]["url"])

    def test_prepare_act_photos_leaves_a_slot_empty_when_nothing_matches(self):
        with mock.patch.object(make_short, "search_stock_photos", return_value=[]):
            photos = make_short.prepare_act_photos({"queries": ["x"] * len(make_short.BEATS)})
        self.assertEqual(photos, [None] * 6)

    def test_prepare_act_photos_puts_each_cut_photo_in_its_own_slot(self):
        """검색어 순서대로 컷 사진이 들어간다 — ⑥ 사진이 ②③ 자리로 밀리지 않는다."""
        def fake_search(query, count=4, timeout=15):
            return [self._photo("https://img/" + query.replace(" ", "-") + ".jpg",
                                alt=query + " training")]

        with mock.patch.object(make_short, "search_stock_photos", side_effect=fake_search):
            photos = make_short.prepare_act_photos({
                "mood": "warm_piano",
                "queries": ["intro runner", "build runner", "what runner",
                            "how runner", "today runner", "tomorrow runner"]})
        self.assertIn("intro-runner", photos[0]["url"])
        self.assertIn("build-runner", photos[1]["url"])
        self.assertIn("what-runner", photos[2]["url"])
        self.assertIn("tomorrow-runner", photos[5]["url"])

    def test_stock_query_chain_shortens_long_queries(self):
        self.assertEqual(make_short.stock_query_chain("person holding lower back"),
                         ["person holding lower back", "lower back"])

    def test_search_stock_photos_asks_for_portrait_and_keeps_author(self):
        response = mock.MagicMock(status_code=200)
        response.json.return_value = {"photos": [{
            "src": {"portrait": "https://images.pexels.com/portrait.jpg",
                    "large": "https://images.pexels.com/a.jpg"},
            "photographer": "Jane Doe", "alt": "runner"}]}
        env = {k: v for k, v in os.environ.items()
               if k not in ("PEXELS_API_KEY", "UNSPLASH_ACCESS_KEY", "PIXABAY_API_KEY")}
        env["PEXELS_API_KEY"] = "test-key"
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(make_short.requests, "get", return_value=response) as get:
            images = make_short.search_stock_photos("runner", 4)
        self.assertEqual(get.call_args.kwargs["params"]["orientation"], "portrait")
        self.assertEqual(images[0]["url"], "https://images.pexels.com/portrait.jpg")
        self.assertEqual(images[0]["credit"], "사진: Pexels / Jane Doe")

    def test_openverse_keeps_only_portrait_photos_under_a_commercial_licence(self):
        body = {"results": [
            {"title": "Runner at dawn", "url": "https://x/tall.jpg", "width": 800,
             "height": 1400, "license": "by", "license_version": "4.0",
             "creator": "Jane", "tags": [{"name": "running"}]},
            {"title": "Runner wide", "url": "https://x/wide.jpg", "width": 1600,
             "height": 900, "license": "cc0", "license_version": "1.0",
             "creator": "Jane", "tags": []},
            {"title": "Midjourney cover", "url": "https://x/ai.jpg", "width": 800,
             "height": 1400, "license": "cc0", "license_version": "1.0",
             "creator": "AI", "tags": []},
        ]}
        response = mock.MagicMock(status_code=200)
        response.json.return_value = body
        with mock.patch.object(make_short.requests, "get", return_value=response):
            images = make_short._openverse_portrait("runner dawn", 4)
        self.assertEqual([image["url"] for image in images], ["https://x/tall.jpg"])
        self.assertIn("CC BY 4.0", images[0]["credit"])

    def test_image_matches_query_drops_irrelevant_results(self):
        self.assertFalse(make_short.image_matches_query(
            self._photo("https://x/a.jpg", alt="Rainbow during sunset"), "runner finish line"))
        self.assertTrue(make_short.image_matches_query(
            self._photo("https://x/b.jpg", alt="Runner at the finish line"),
            "runner finish line"))

    def test_image_matches_query_keeps_short_sports_words(self):
        """'gym'·'run'·'row' 같은 세 글자 핵심 단어를 버리지 않는다."""
        self.assertTrue(make_short.image_matches_query(
            self._photo("https://x/gym.jpg", alt="Dark gym at dawn"), "gym weights dark"))
        self.assertTrue(make_short.image_matches_query(
            self._photo("https://x/run.jpg", alt="Run on the track"), "run track"))
        self.assertFalse(make_short.image_matches_query(
            self._photo("https://x/river.jpg", alt="Sunset over the river"), "run track"))

    def test_image_matches_query_needs_a_real_word_not_only_training(self):
        """'training' 같은 꾸밈말만 걸린 그림(예: 미술 작품)은 버린다."""
        self.assertFalse(make_short.image_matches_query(
            self._photo("https://x/art.jpg", alt="Triptych: Allegory Art Training"),
            "martial arts training"))
        self.assertTrue(make_short.image_matches_query(
            self._photo("https://x/boxer.jpg", alt="Boxer training in a gym"), "boxing gym"))

    def test_image_matches_sport_drops_a_different_sport_photo(self):
        """검색어가 잡은 종목과 사진 설명의 종목이 어긋나면 후보로 쓰지 않는다."""
        self.assertFalse(make_short.image_matches_sport(
            self._photo("https://x/golf.jpg", alt="Golfer teeing off on a fairway"),
            "baseball batter swing"))
        self.assertFalse(make_short.image_matches_sport(
            self._photo("https://x/tennis.jpg", alt="Tennis player serving"),
            "baseball pitcher throw"))
        self.assertTrue(make_short.image_matches_sport(
            self._photo("https://x/base.jpg", alt="Baseball batter swinging at a pitch"),
            "baseball batter swing"))
        # 사진 설명에 종목이 없으면 판단하지 않고 통과시키고, 검색어에 종목이 없으면 늘 통과시킨다.
        self.assertTrue(make_short.image_matches_sport(
            self._photo("https://x/dawn.jpg", alt="Stadium at dawn"), "baseball stadium"))
        self.assertTrue(make_short.image_matches_sport(
            self._photo("https://x/any.jpg", alt="Golfer putting"), "athlete training"))

    def test_sports_in_text_reads_the_sport_that_is_named(self):
        self.assertEqual(make_short.sports_in_text("Boxer wrapping hands"), {"boxing"})
        self.assertEqual(make_short.sports_in_text("Swimmer flip turn in a pool lane"),
                         {"swimming"})
        self.assertEqual(make_short.sports_in_text("Runner at the stadium"), {"running"})
        self.assertEqual(make_short.sports_in_text("Empty stadium at dawn"), set())

    def test_prepare_act_photos_never_mixes_a_different_sport(self):
        """야구 검색에 골프 사진이 섞여 오면 버리고 같은 종목 사진을 고른다."""
        def fake_search(query, count=4, timeout=15):
            golf = self._photo("https://img/golf.jpg", alt="Golfer teeing off at sunrise")
            batter = self._photo("https://img/" + query.replace(" ", "-") + ".jpg",
                                 alt=query + " baseball batter")
            return [golf, batter]

        with mock.patch.object(make_short, "search_stock_photos", side_effect=fake_search):
            photos = make_short.prepare_act_photos(
                {"queries": ["baseball batter swing"] * len(make_short.BEATS)})
        self.assertEqual(len(photos), 6)
        for photo in photos:
            self.assertTrue(photo, photos)
            self.assertNotIn("golf", photo["url"])

    def test_prepare_act_photos_does_not_substitute_another_sport(self):
        """후보가 전부 다른 종목이면 다른 종목을 끼워 넣지 않고 빈 배경으로 내려간다."""
        def fake_search(query, count=4, timeout=15):
            return [self._photo("https://img/golf.jpg", alt="Golfer teeing off")]

        with mock.patch.object(make_short, "search_stock_photos", side_effect=fake_search):
            photos = make_short.prepare_act_photos(
                {"queries": ["baseball batter swing"] * len(make_short.BEATS)})
        self.assertEqual(photos, [None] * 6)

    def test_image_is_sports_rejects_city_and_scenery_photos(self):
        self.assertFalse(make_short.image_is_sports(self._photo(
            "https://x/moscow.jpg",
            alt="Captivating view of Moscow's cityscape from a window")))
        self.assertFalse(make_short.image_is_sports(
            self._photo("https://x/skyline.jpg", alt="City skyline at dusk")))
        self.assertFalse(make_short.image_is_sports(self._photo("https://x/blank.jpg", alt="")))
        self.assertFalse(make_short.image_is_sports(self._photo(
            "https://x/stadium-city.jpg",
            alt="Baseball stadium and city skyline at dusk")))
        self.assertFalse(make_short.image_is_sports(self._photo(
            "https://x/press.jpg",
            alt="Marco Arop at a press conference during the Diamond League")))
        self.assertTrue(make_short.image_is_sports(self._photo(
            "https://x/gym.jpg", alt="Weightlifter chalking hands in a gym")))
        self.assertTrue(make_short.image_is_sports(self._photo(
            "https://x/street-run.jpg", alt="Marathon runner on a city street")))

    def test_prepare_act_photos_never_keeps_a_city_photo(self):
        """무관한 도시 사진을 fallback으로라도 쓰지 않는다(빈 배경이 낫다)."""
        city = self._photo("https://img/city.jpg",
                           alt="Moscow cityscape from a window")

        def fake_search(query, count=4, timeout=15):
            return [city]

        with mock.patch.object(make_short, "search_stock_photos", side_effect=fake_search):
            photos = make_short.prepare_act_photos({"queries": ["gym window dawn"] * len(make_short.BEATS)})
        self.assertEqual(photos, [None] * 6)

    def test_outro_keeps_a_photo_when_the_last_spare_query_is_another_sport(self):
        """12-11 사고 재현: 야구 대본의 마지막 예비 검색어('runner track')가 육상 사진을
        데려와 전부 종목 필터에서 떨어져도, 아웃트로가 검정 배경이 되지 않는다."""
        def fake_search(query, count=4, timeout=15):
            if "batter ready" in query or "stance" in query:
                return [self._photo("https://img/intro.jpg",
                                    alt="A baseball player ready to bat on a sunny field")]
            if "swing" in query:
                return [self._photo("https://img/body.jpg",
                                    alt="Baseball player swinging a bat during a game")]
            if "stadium crowd" in query or "night game" in query:
                return [self._photo("https://img/crowd.jpg",
                                    alt="Crowd of people in the stands at night")]
            if "runner track" in query:
                return [self._photo("https://img/track.jpg", alt="Athlete running on a track")]
            return []

        script = {"format": "B", "body_lines": [["가", "나"]] * 4,
                  "queries": ["baseball batter ready stance plate",
                              "baseball batter swing miss strikeout",
                              "baseball player dugout steps sitting",
                              "baseball player helmet walk back",
                              "baseball batter powerful home run swing",
                              "baseball stadium crowd night game",
                              "baseball player standing alone field"]}
        with mock.patch.object(make_short, "search_stock_photos", side_effect=fake_search):
            photos = make_short.prepare_act_photos(script)
        self.assertEqual(len(photos), 6)
        self.assertTrue(all(photos), photos)
        # 육상 사진(다른 종목)은 쓰지 않고, 야구 사진을 재사용한다.
        for photo in photos:
            self.assertNotIn("track", photo["url"])

    def test_prepare_act_photos_uses_the_next_query_of_the_same_slot(self):
        """한 자리에 검색어가 여럿이면 첫 검색어가 비었을 때 다음 검색어를 본다."""
        def fake_search(query, count=4, timeout=15):
            if "dugout" in query:
                return []
            return [self._photo("https://img/" + query.replace(" ", "-") + ".jpg",
                                alt=query + " baseball player")]

        script = {"body_lines": [["가", "나"]] * 3,
                  "queries": ["baseball batter swing", "baseball dugout bench sitting",
                              "baseball runner slide base", "baseball catcher gear",
                              "baseball stadium floodlights"]}
        with mock.patch.object(make_short, "search_stock_photos", side_effect=fake_search):
            photos = make_short.prepare_act_photos(script)
        self.assertTrue(all(photos), photos)
        # 첫 검색어('dugout bench sitting')가 비어 그 자리의 다른 검색어 결과로 채워졌다.
        self.assertIn("baseball", photos[1]["alt"])
        self.assertNotIn("dugout", photos[1]["url"])

    def test_a_shortened_query_still_respects_the_script_sport(self):
        """짧게 다듬은 검색어('stadium crowd night')가 종목 낱말을 잃어도 대본 종목으로 지킨다."""
        def fake_search(query, count=4, timeout=15):
            if "golf" in query:
                return [self._photo("https://img/golf.jpg", alt="Golfer teeing off at sunrise")]
            if "batter" in query:
                return [self._photo("https://img/batter.jpg", alt="Baseball batter at the plate")]
            return []

        script = {"queries": ["baseball batter swing", "baseball batter stand",
                              "baseball stadium crowd night", "baseball pitcher set"]}
        with mock.patch.object(make_short, "search_stock_photos", side_effect=fake_search):
            photos = make_short.prepare_act_photos(script)
        for photo in photos:
            self.assertTrue(photo, photos)
            self.assertNotIn("golf", photo["url"])

    def test_fill_act_photos_fills_a_gap_and_refuses_an_empty_set(self):
        photo = self._photo("https://img/a.jpg", alt="Boxer training in a gym")
        self.assertEqual(make_short.fill_act_photos([photo, None, None])[1]["url"],
                         "https://img/a.jpg")
        with self.assertRaises(ValueError):
            make_short.fill_act_photos([None, None, None])

    def test_prepare_act_photos_picks_the_sports_photo_after_a_city_photo(self):
        city = self._photo("https://img/city.jpg", alt="City skyline at dusk")
        boxer = self._photo("https://img/boxer.jpg", alt="Boxer training in a gym")

        def fake_search(query, count=4, timeout=15):
            return [city, boxer]

        with mock.patch.object(make_short, "search_stock_photos", side_effect=fake_search):
            photos = make_short.prepare_act_photos({"queries": ["boxing gym"]})
        self.assertIn("boxer", photos[0]["url"])
        # 도시 사진은 어떤 자리에도 쓰지 않고, 사진이 빈 자리는 복서 사진을 재사용한다.
        for photo in photos:
            self.assertTrue(photo, photos)
            self.assertNotIn("city", photo["url"])


# ---------------------------------------------------------------------------
# 최근 명언 기록 (블로그와 무관한 단독 파이프라인)
# ---------------------------------------------------------------------------
class QuoteStateTests(unittest.TestCase):
    def _state(self, workdir):
        return os.path.join(workdir, "recent_quotes.txt")

    def test_first_run_has_no_history(self):
        with tempfile.TemporaryDirectory() as workdir:
            state = self._state(workdir)
            self.assertEqual(make_short.read_recent_quotes(state), [])
            self.assertFalse(make_short.already_published_today(state))

    def test_record_and_read_round_trip(self):
        with tempfile.TemporaryDirectory() as workdir:
            state = self._state(workdir)
            # 중복 검사가 '최근 30일' 창을 쓰므로 날짜는 오늘 기준으로 잡는다(테스트가 낡지 않게).
            day = make_short._state_today()
            quote = make_short.find_quote("churchill-never-give-in")
            make_short.record_quote(quote, state, day=day, url="https://youtu.be/abc")
            rows = make_short.read_recent_quotes(state)
            self.assertEqual(rows[0]["date"], day.isoformat())
            self.assertEqual(rows[0]["id"], "churchill-never-give-in")
            self.assertEqual(rows[0]["author"], "윈스턴 처칠")
            self.assertEqual(rows[0]["mood"], "epic_orchestra")
            self.assertEqual(rows[0]["url"], "https://youtu.be/abc")
            self.assertEqual(make_short.recent_quote_ids(state), ["churchill-never-give-in"])
            self.assertEqual(make_short.recent_authors(state), ["윈스턴 처칠"])
            self.assertTrue(make_short.already_published_today(state, day=day))
            self.assertFalse(make_short.already_published_today(
                state, day=day + make_short.datetime.timedelta(days=1)))

    def test_newer_record_comes_first_and_ids_do_not_duplicate(self):
        with tempfile.TemporaryDirectory() as workdir:
            state = self._state(workdir)
            day = make_short.datetime.date(2026, 12, 8)
            make_short.record_quote(make_short.find_quote("hugo-night"), state,
                                    day=day - make_short.datetime.timedelta(days=1))
            make_short.record_quote(make_short.find_quote("hugo-night"), state, day=day)
            rows = make_short.read_recent_quotes(state)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["date"], "2026-12-08")

    def test_history_is_capped(self):
        with tempfile.TemporaryDirectory() as workdir:
            state = self._state(workdir)
            day = make_short.datetime.date(2026, 12, 8)
            for index in range(make_short.STATE_LINE_LIMIT + 10):
                quote = make_short.QUOTES[index % len(make_short.QUOTES)]
                make_short.record_quote(quote, state,
                                        day=day - make_short.datetime.timedelta(days=index))
            self.assertLessEqual(len(make_short.read_recent_quotes(state)),
                                 make_short.STATE_LINE_LIMIT)

    def test_a_same_day_second_run_keeps_the_earlier_person(self):
        """AI id 는 날짜·슬롯이라, 같은 날 같은 슬롯에 다른 인물이 나가도 앞 기록을 지우지 않는다.
        (12-10 오전 베이브 루스 기록이 헤밍웨이 기록에 덮여, 다음 날 루스가 또 뽑힌 사고)"""
        with tempfile.TemporaryDirectory() as workdir:
            state = self._state(workdir)
            day = make_short.datetime.date(2026, 12, 10)
            morning = {"id": "ai-20261210-morning", "author": "베이브 루스",
                       "author_en": "Babe Ruth", "title": "실패할 때마다 홈런에 가까워진다",
                       "mood": "warm_piano"}
            later = {"id": "ai-20261210-morning", "author": "어니스트 헤밍웨이",
                     "author_en": "Ernest Hemingway", "title": "세상은 아름답다",
                     "mood": "quiet_grit"}
            make_short.record_quote(morning, state, day=day, url="https://youtu.be/a")
            make_short.record_quote(later, state, day=day, url="https://youtu.be/b")
            rows = make_short.read_recent_quotes(state)
            self.assertEqual([row["author"] for row in rows],
                             ["어니스트 헤밍웨이", "베이브 루스"])
            self.assertEqual(rows[1]["author_en"], "Babe Ruth")
            self.assertEqual(make_short.recent_authors(state),
                             ["어니스트 헤밍웨이", "베이브 루스"])

    def test_the_same_quote_published_again_does_not_add_a_row(self):
        with tempfile.TemporaryDirectory() as workdir:
            state = self._state(workdir)
            day = make_short.datetime.date(2026, 12, 10)
            quote = {"id": "ai-20261210-morning", "author": "베이브 루스",
                     "author_en": "Babe Ruth", "mood": "warm_piano"}
            make_short.record_quote(quote, state, day=day, url="https://youtu.be/a")
            make_short.record_quote(dict(quote), state, day=day, url="https://youtu.be/b")
            rows = make_short.read_recent_quotes(state)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["url"], "https://youtu.be/b")

    def test_people_keys_cover_korean_and_english_spellings(self):
        with tempfile.TemporaryDirectory() as workdir:
            state = self._state(workdir)
            day = make_short.datetime.date(2026, 12, 10)
            make_short.record_quote({"id": "ai-1", "author": "베이브 루스",
                                     "author_en": "Babe Ruth"}, state, day=day)
            keys = make_short.recent_people(state)
            self.assertIn(make_short._person_key("베이브루스"), keys)
            self.assertIn(make_short._person_key("babe ruth"), keys)
            self.assertNotIn(make_short._person_key("Babe Ruth"), set())

    def test_the_author_window_is_a_month_not_a_few_days(self):
        """20일 전에 쓴 인물은 여전히 금지 목록에 남고, 40일 전 기록은 빠진다."""
        with tempfile.TemporaryDirectory() as workdir:
            state = self._state(workdir)
            today = make_short._state_today()
            make_short.record_quote({"id": "ai-old", "author": "베이브 루스",
                                     "author_en": "Babe Ruth"}, state,
                                    day=today - make_short.datetime.timedelta(days=20))
            make_short.record_quote({"id": "ai-older", "author": "헬렌 켈러",
                                     "author_en": "Helen Keller"}, state,
                                    day=today - make_short.datetime.timedelta(days=40))
            authors = make_short.recent_authors(state)
            self.assertIn("베이브 루스", authors)
            self.assertNotIn("헬렌 켈러", authors)
            self.assertIn(make_short._person_key("babe ruth"),
                          make_short.recent_people(state))

    def test_authors_and_moods_are_limited_windows(self):
        with tempfile.TemporaryDirectory() as workdir:
            state = self._state(workdir)
            day = make_short._state_today()
            for index, quote_id in enumerate(["ali-suffer", "edison-perspiration",
                                              "hugo-night"]):
                make_short.record_quote(make_short.find_quote(quote_id), state,
                                        day=day - make_short.datetime.timedelta(days=index))
            self.assertEqual(make_short.recent_authors(state, limit=2),
                             ["빅토르 위고", "토머스 에디슨"])
            self.assertEqual(len(make_short.recent_moods(state)), 2)


# ---------------------------------------------------------------------------
# 클로드 API 로 그 자리에서 쓰는 대본 (호출은 전부 mock — 실제 네트워크 없음)
# ---------------------------------------------------------------------------
CLAUDE_SCRIPT = {
    "author": "헤르만 헤세",
    "author_en": "Hermann Hesse",
    "context": "독일 작가 · 『데미안』",
    "original": "Und jedem Anfang wohnt ein Zauber inne.",
    "ko": "모든 시작에는 마법이 깃들어 있다.",
    "hook": ["포기하려던 밤에도", "한 줄이 남는다"],
    "story": ["관중이 다 빠진 밤의 트랙", "혼자 남아 스파이크를 묶는다.",
              "기록은 그대로고 다리는 무겁다.", "그래도 오늘 한 바퀴를 더 돈다.",
              "숨이 터지는 마지막 코너에서", "내일의 내가 조금 달라진다."],
    "kill": ["시작하는 사람에게만", "길이 열린다."],
    "title": "모든 시작에는 마법이 있다",
    "source": "「계단」 (Stufen)",
    "mood": "quiet_grit",
    "keywords": ["시작", "다시", "한 걸음"],
    "queries": ["running track night", "athlete tying spikes",
                "runner laps track night", "sprinter last corner",
                "runner finish line night", "stadium empty dawn"],
}


def claude_json(payload=None):
    return json.dumps(payload if payload is not None else CLAUDE_SCRIPT, ensure_ascii=False)


def practical_json(overrides=None):
    """B 형식 대본 응답 — 프롬프트 예시 한 편에 사진 검색어만 붙인 정상 JSON."""
    payload = dict(make_short.PRACTICAL_PROMPT_EXAMPLES[1],
                   queries=["athlete training gym %d" % index for index in range(1, 7)])
    payload.update(overrides or {})
    return json.dumps(payload, ensure_ascii=False)


class ClaudeScriptTests(unittest.TestCase):
    """ANTHROPIC_API_KEY 가 있으면 실행할 때마다 클로드가 새 대본을 쓴다."""

    ENV = {"ANTHROPIC_API_KEY": "test-key"}
    DAY = make_short.datetime.date(2026, 12, 10)

    def _response(self, text, status=200):
        response = mock.MagicMock(status_code=status)
        response.json.return_value = {"content": [{"type": "text", "text": text}]}
        response.text = text
        return response

    def _call(self, payload=None, **kwargs):
        """generate_quote_with_claude 한 번 — (결과, requests.post mock)."""
        text = payload if isinstance(payload, str) else claude_json(payload)
        kwargs.setdefault("day", self.DAY)
        with mock.patch.dict(os.environ, self.ENV), \
                mock.patch.object(make_short.requests, "post",
                                  return_value=self._response(text)) as post:
            quote = make_short.generate_quote_with_claude([], **kwargs)
        return quote, post

    # --- 프롬프트 ---------------------------------------------------------
    def test_the_generated_hook_becomes_the_pinned_title(self):
        """AI 가 쓴 두 줄 hook 이 그대로 상단 고정 제목이 된다(2026-12-13 레퍼런스)."""
        quote, _post = self._call()
        self.assertIsNotNone(quote)
        script = make_short.quote_script(quote)
        self.assertEqual(make_short.pinned_title_lines(script), CLAUDE_SCRIPT["hook"])
        layer = make_short.pinned_title_layer(script, total=31)
        self.assertEqual(layer["lines"], CLAUDE_SCRIPT["hook"])

    def test_system_prompt_carries_the_six_cut_json_schema(self):
        system = make_short.CLAUDE_SYSTEM_PROMPT
        for key in ("author", "context", "ko", "hook", "story", "kill", "title",
                    "mood", "queries"):
            self.assertIn('"%s"' % key, system)
        # 기획 의도(힘·격려·응원)와 말투 금지(일기장·직역투)가 프롬프트에 있다.
        for word in ("격려", "응원", "일기장", "직역투"):
            self.assertIn(word, system)
        # 화면 규격 숫자가 프롬프트와 코드에서 같아야 한다.
        self.assertIn(str(make_short.STORY_LINE_CHARS), system)
        self.assertIn(str(make_short.KILL_LINE_CHARS), system)

    def test_system_prompt_asks_for_three_to_four_body_cuts_and_a_self_review(self):
        system = make_short.CLAUDE_SYSTEM_PROMPT
        # 6~7컷 유연 구성과 자체 검수 지시가 프롬프트에 있다.
        for word in ("6~7컷", "3~4컷", "자체 검수", "주어", "물 흐르"):
            self.assertIn(word, system)
        # 한 영상 한 종목 지시가 검색어 규칙과 자체 검수에 함께 들어 있다.
        for word in ("한 영상은 한 종목", "같은 종목",
                     "첫 컷(intro)부터 마지막 컷(linger)까지"):
            self.assertIn(word, system)
        # 옛 고정 6컷 문구는 남아 있지 않다.
        self.assertNotIn("'6 컷 구성", system)

    def test_system_prompt_bans_english_word_order_and_flat_cliches(self):
        """영어 어순 직역('제대로 되다')과 상투 문장을 자체 검수에서 막는다(REPORT 3-1 (a)(b))."""
        system = make_short.CLAUDE_SYSTEM_PROMPT
        self.assertIn("영어 어순을 옮기지 않는다", system)
        self.assertIn("제대로 해낼 때까지", system)
        self.assertIn("가장 강한 사람이 아니라", system)
        self.assertIn("포기할 이유가 백 가지여도", system)
        # hook(7번) · 상투 문장(8번) · 금지 단어(9번) · 종목 말(10번)이 모두 남아 있다.
        self.assertIn("7. hook 두 줄이", system)
        self.assertIn("8. 아래 상투 문장으로 맺지 않았는가", system)
        self.assertIn("9. 아래 절대 금지 단어가", system)
        # 종목 말이 자막에 섞이는 것도 막는다(2026-12-13 NFL 편 kill 의 '허들').
        self.assertIn("10. 자막에도 그 종목 말만", system)

    def test_the_system_prompt_keeps_the_ban_for_a_month_and_both_spellings(self):
        system = make_short.CLAUDE_SYSTEM_PROMPT
        self.assertIn("최근 30일", system)
        self.assertIn("한글·영문", system)
        self.assertIn("인물 자체를 새로 골라야 한다", system)

    def test_the_user_prompt_shows_the_month_window_and_the_english_name(self):
        prompt = make_short.claude_user_prompt(
            [{"date": "2026-12-09", "author": "베이브 루스", "author_en": "Babe Ruth"}],
            day=self.DAY)
        self.assertIn("최근 30일", prompt)
        self.assertIn("베이브 루스 (Babe Ruth)", prompt)

    def test_repair_prompt_also_asks_for_a_natural_reread(self):
        prompt = make_short.claude_repair_prompt(["본론 줄이 25자를 넘습니다"])
        for word in ("직역", "주어", "문맥"):
            self.assertIn(word, prompt)

    def test_user_prompt_lists_the_recent_people_and_the_slot(self):
        recent = [{"date": "2026-12-09", "author": "프리드리히 니체", "mood": "quiet_grit"},
                  {"date": "2026-12-09", "author": "윈스턴 처칠", "mood": "epic_orchestra"}]
        prompt = make_short.claude_user_prompt(recent, day=self.DAY, slot="evening")
        self.assertIn("2026-12-10(목) 저녁 편", prompt)
        self.assertIn("프리드리히 니체", prompt)
        self.assertIn("윈스턴 처칠", prompt)
        self.assertIn("다시 쓰지 않는다", prompt)
        empty = make_short.claude_user_prompt([], day=self.DAY)
        self.assertIn("최근 기록 없음", empty)

    # --- 호출 방식 ---------------------------------------------------------
    def test_request_uses_the_same_endpoint_model_and_timeout_as_main(self):
        quote, post = self._call()
        self.assertIsNotNone(quote)
        args, kwargs = post.call_args
        self.assertEqual(args[0], "https://api.anthropic.com/v1/messages")
        self.assertEqual(kwargs["headers"]["anthropic-version"], "2023-06-01")
        self.assertEqual(kwargs["headers"]["x-api-key"], "test-key")
        self.assertEqual(kwargs["json"]["model"], "claude-sonnet-4-6")
        self.assertEqual(kwargs["timeout"], 300)
        self.assertEqual(kwargs["json"]["system"], make_short.CLAUDE_SYSTEM_PROMPT)
        self.assertEqual(kwargs["json"]["messages"][0]["role"], "user")

    def test_a_fenced_json_answer_is_read(self):
        text = "대본입니다.\n```json\n" + claude_json() + "\n```\n"
        quote, _ = self._call(text)
        self.assertEqual(quote["author"], "헤르만 헤세")

    # --- 결과 → 렌더 스크립트 ---------------------------------------------
    def test_generated_quote_becomes_a_renderable_six_cut_script(self):
        quote, _ = self._call()
        self.assertEqual(quote["id"], "ai-20261210-auto")
        script = make_short.quote_script(quote)
        self.assertEqual(script["author"], "헤르만 헤세")
        self.assertEqual(script["role"], "독일 작가 · 『데미안』")
        self.assertEqual(script["context"], "「계단」 (Stufen)")
        self.assertEqual(script["mood"], "quiet_grit")
        self.assertEqual(script["bgm"], "assets/bgm_quiet_grit.mp3")
        self.assertEqual(flat(" ".join(script["build_lines"])), flat(CLAUDE_SCRIPT["ko"]))
        self.assertEqual([len(group) for group in script["body_lines"]], [2, 2, 2])
        self.assertEqual(script["kill_lines"], CLAUDE_SCRIPT["kill"])
        self.assertEqual(len(script["queries"]), len(make_short.BEATS))
        self.assertEqual(len(set(script["queries"])), len(make_short.BEATS))
        self.assertIn("시작", script["tags"])
        self.assertEqual(make_short.youtube_title(script),
                         "모든 시작에는 마법이 있다 — 헤르만 헤세")

    def test_the_slot_is_part_of_the_record_id(self):
        quote, _ = self._call(slot="morning")
        self.assertEqual(quote["id"], "ai-20261210-morning")

    def test_unknown_mood_falls_back_to_the_default_instead_of_failing(self):
        quote, _ = self._call(dict(CLAUDE_SCRIPT, mood="jazz"))
        self.assertEqual(quote["mood"], make_short.DEFAULT_MOOD)

    def test_fewer_than_six_queries_are_filled_with_mood_scenes(self):
        quote, _ = self._call(dict(CLAUDE_SCRIPT, queries=["running track night"]))
        self.assertEqual(len(quote["queries"]), len(make_short.BEATS))
        self.assertEqual(len(set(quote["queries"])), len(make_short.BEATS))

    # --- 규격 검증 · 보정 · 폴백 -------------------------------------------
    def test_a_too_long_story_line_gets_one_repair_call(self):
        broken = dict(CLAUDE_SCRIPT, story=["가나다라마바사아자차카타파하가나다라마바사아자차카타파하"] +
                      CLAUDE_SCRIPT["story"][1:])
        responses = [self._response(claude_json(broken)), self._response(claude_json())]
        with mock.patch.dict(os.environ, self.ENV), \
                mock.patch.object(make_short.requests, "post",
                                  side_effect=responses) as post:
            quote = make_short.generate_quote_with_claude([], day=self.DAY)
        self.assertIsNotNone(quote)
        self.assertEqual(post.call_count, 2)
        messages = post.call_args_list[1].kwargs["json"]["messages"]
        self.assertEqual([item["role"] for item in messages],
                         ["user", "assistant", "user"])
        self.assertIn("%d자" % make_short.STORY_LINE_CHARS, messages[-1]["content"])
        self.assertIn("JSON 하나만", messages[-1]["content"])

    def test_a_still_broken_repair_falls_back_to_the_pool(self):
        broken = dict(CLAUDE_SCRIPT, kill=["너무 길어서 화면에 다 들어가지 않는 마무리 문장입니다"])
        responses = [self._response(claude_json(broken)), self._response(claude_json(broken))]
        with mock.patch.dict(os.environ, self.ENV), \
                mock.patch.object(make_short.requests, "post", side_effect=responses):
            self.assertIsNone(make_short.generate_quote_with_claude([], day=self.DAY))

    def test_a_repeated_author_counts_as_a_violation(self):
        recent = [{"date": "2026-12-09", "author": "헤르만 헤세", "mood": "quiet_grit"}]
        responses = [self._response(claude_json()), self._response(claude_json())]
        with mock.patch.dict(os.environ, self.ENV), \
                mock.patch.object(make_short.requests, "post", side_effect=responses) as post:
            self.assertIsNone(make_short.generate_quote_with_claude(recent, day=self.DAY))
        self.assertIn("최근에 쓴 인물",
                      post.call_args_list[1].kwargs["json"]["messages"][-1]["content"])

    def test_an_english_spelling_of_a_recent_person_is_a_violation(self):
        """기록에 '베이브 루스'로 남아 있어도 모델이 'Babe Ruth'로 내면 같은 사람이므로 거부한다."""
        recent = [{"date": "2026-12-10", "author": "베이브 루스",
                   "author_en": "Babe Ruth", "mood": "warm_piano"}]
        payload = dict(CLAUDE_SCRIPT, author="Babe Ruth", author_en="Babe Ruth")
        _, problems = make_short.ai_quote_from_payload(
            payload, day=self.DAY, recent_people=make_short._entry_people(recent))
        self.assertTrue([problem for problem in problems if "최근에 쓴 인물" in problem],
                        problems)

    def test_a_kill_line_over_fourteen_characters_is_rejected(self):
        quote, problems = make_short.ai_quote_from_payload(
            dict(CLAUDE_SCRIPT, kill=["이 줄은 열네 자를 넘기는 너무 긴 줄입니다", "두 번째"]),
            day=self.DAY)
        self.assertTrue(quote["kill"])
        self.assertTrue([problem for problem in problems if "kill" in problem])

    # --- 3~4컷 유연화와 완화된 글자 수 --------------------------------------
    def test_three_or_four_body_cuts_are_all_accepted(self):
        for cuts in (3, 4):
            payload = dict(CLAUDE_SCRIPT,
                           story=[["%d컷 첫 줄입니다." % index, "%d컷 둘째 줄입니다." % index]
                                  for index in range(1, cuts + 1)])
            quote, problems = make_short.ai_quote_from_payload(payload, day=self.DAY)
            self.assertEqual(problems, [], "%d컷: %s" % (cuts, problems))
            self.assertEqual(len(quote["body_lines"]), cuts)
            self.assertEqual(make_short.beats_for(quote),
                             ("intro",) + tuple("body_%d" % index
                                                for index in range(1, cuts + 1))
                             + ("kill", "linger"))
            script = make_short.quote_script(quote)
            self.assertEqual(len(make_short.act_layers(script)), cuts + 3)

    def test_two_or_five_body_cuts_are_rejected(self):
        for cuts in (2, 5):
            payload = dict(CLAUDE_SCRIPT,
                           story=[["%d컷 첫 줄입니다." % index, "%d컷 둘째 줄입니다." % index]
                                  for index in range(1, cuts + 1)])
            _, problems = make_short.ai_quote_from_payload(payload, day=self.DAY)
            self.assertTrue([problem for problem in problems if "본론" in problem],
                            "%d컷: %s" % (cuts, problems))

    def test_a_three_line_cut_is_allowed_but_four_is_not(self):
        three = dict(CLAUDE_SCRIPT, story=[["첫 줄입니다.", "둘째 줄입니다.", "셋째 줄입니다."],
                                          ["넷째 줄입니다.", "다섯째 줄입니다."],
                                          ["여섯째 줄입니다.", "일곱째 줄입니다."]])
        _, problems = make_short.ai_quote_from_payload(three, day=self.DAY)
        self.assertEqual(problems, [])
        four = dict(CLAUDE_SCRIPT, story=[["가", "나", "다", "라"],
                                          ["마", "바"], ["사", "아"]])
        _, problems = make_short.ai_quote_from_payload(four, day=self.DAY)
        self.assertTrue([problem for problem in problems if "본론 컷이" in problem], problems)

    def test_twenty_four_character_story_and_twenty_two_character_kill_fit(self):
        line = "가" * make_short.STORY_LINE_CHARS
        kill_line = "나" * make_short.KILL_LINE_CHARS
        payload = dict(CLAUDE_SCRIPT,
                       story=[[line, line], [line, line], [line, line]],
                       kill=[kill_line, kill_line])
        quote, problems = make_short.ai_quote_from_payload(payload, day=self.DAY)
        self.assertEqual(problems, [])
        script = make_short.quote_script(quote)
        self.assertEqual(script["kill_lines"], [kill_line, kill_line])
        self.assertEqual([line for group in script["body_lines"] for line in group], [line] * 6)

        over_story = dict(payload, story=[["가" * (make_short.STORY_LINE_CHARS + 1), line],
                                          [line, line], [line, line]])
        _, problems = make_short.ai_quote_from_payload(over_story, day=self.DAY)
        self.assertTrue([problem for problem in problems if "본론 줄" in problem], problems)
        over_kill = dict(payload, kill=["나" * (make_short.KILL_LINE_CHARS + 1)])
        _, problems = make_short.ai_quote_from_payload(over_kill, day=self.DAY)
        self.assertTrue([problem for problem in problems if "kill 줄" in problem], problems)

    def test_a_flat_story_list_is_grouped_two_lines_per_cut(self):
        flat = ["첫 줄입니다.", "둘째 줄입니다.", "셋째 줄입니다.",
                "넷째 줄입니다.", "다섯째 줄입니다.", "여섯째 줄입니다.",
                "일곱째 줄입니다.", "여덟째 줄입니다."]
        quote, problems = make_short.ai_quote_from_payload(
            dict(CLAUDE_SCRIPT, story=flat), day=self.DAY)
        self.assertEqual(problems, [])
        self.assertEqual([len(group) for group in quote["body_lines"]], [2, 2, 2, 2])

    def test_six_queries_are_padded_to_seven_and_kill_and_linger_stay_last(self):
        payload = dict(CLAUDE_SCRIPT,
                       story=[["%d컷 첫 줄입니다." % index, "%d컷 둘째 줄입니다." % index]
                              for index in range(1, 5)])
        quote, problems = make_short.ai_quote_from_payload(payload, day=self.DAY)
        self.assertEqual(problems, [])
        queries = list(quote["queries"])
        self.assertEqual(len(queries), 7)
        # 앞 네 장면은 그대로, 모자란 본론 자리는 새 장면으로, kill·linger 는 끝에 그대로.
        self.assertEqual(queries[:4], list(CLAUDE_SCRIPT["queries"][:4]))
        self.assertEqual(queries[-2:], list(CLAUDE_SCRIPT["queries"][4:]))
        self.assertTrue(queries[4])
        self.assertEqual(len(set(queries)), 7)

    # --- 실패해도 영상은 나간다 -------------------------------------------
    def test_without_a_key_no_call_is_made(self):
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": ""}), \
                mock.patch.object(make_short.requests, "post") as post:
            self.assertIsNone(make_short.generate_quote_with_claude([]))
        post.assert_not_called()

    def test_an_api_error_returns_none(self):
        with mock.patch.dict(os.environ, self.ENV), \
                mock.patch.object(make_short.requests, "post",
                                  return_value=self._response("overloaded", status=529)):
            self.assertIsNone(make_short.generate_quote_with_claude([], day=self.DAY))

    def test_a_network_error_returns_none(self):
        with mock.patch.dict(os.environ, self.ENV), \
                mock.patch.object(make_short.requests, "post",
                                  side_effect=RuntimeError("connection reset")):
            self.assertIsNone(make_short.generate_quote_with_claude([], day=self.DAY))

    def test_an_answer_without_json_returns_none(self):
        with mock.patch.dict(os.environ, self.ENV), \
                mock.patch.object(make_short.requests, "post",
                                  return_value=self._response("죄송합니다. 대본을 쓸 수 없습니다.")):
            self.assertIsNone(make_short.generate_quote_with_claude([], day=self.DAY))


class ClaudeMainTests(unittest.TestCase):
    """main(): 키가 있으면 클로드, 없거나 실패하면 백업 풀, [Skip] 이면 호출 없음."""

    ENV = {"ANTHROPIC_API_KEY": "test-key"}

    def _response(self, text):
        response = mock.MagicMock(status_code=200)
        response.json.return_value = {"content": [{"type": "text", "text": text}]}
        response.text = text
        return response

    def test_dry_run_uses_the_generated_script(self):
        with mock.patch.dict(os.environ, self.ENV), \
                mock.patch.object(make_short.requests, "post",
                                  return_value=self._response(claude_json())):
            code, output = run_capture(["--dry-run", "--format", "A"], env=self.ENV)
        self.assertEqual(code, 0)
        payload = json.loads(output[output.index("{"):])
        self.assertEqual(payload["author"], "헤르만 헤세")
        self.assertEqual(payload["mood"], "quiet_grit")
        self.assertIn("[AI] 작성: 헤르만 헤세", output)

    def test_dry_run_uses_the_generated_practical_script(self):
        """기본(자동)은 이제 어느 슬롯이든 B 형식 — 클로드가 쓴 실용 정보 대본으로 간다."""
        with mock.patch.object(make_short.requests, "post",
                               return_value=self._response(practical_json())):
            code, output = run_capture(["--dry-run"], env=self.ENV)
        self.assertEqual(code, 0)
        payload = json.loads(output[output.index("{"):])
        self.assertEqual(payload["format"], "B")
        self.assertEqual(payload["author"], "유엠스포츠")
        self.assertIn("[Format] B 형식", output)
        self.assertIn("[AI-B] 작성:", output)

    def test_morning_runs_the_action_prompt_and_evening_the_practical_one(self):
        """2026-12-16: 오전은 M(12초 한 동작), 저녁은 B(오늘의 한 동작) — 명언 프롬프트는 부르지 않는다."""
        with mock.patch.object(make_short, "generate_action_with_claude") as action, \
                mock.patch.object(make_short, "generate_lean_quote_with_claude") as lean, \
                mock.patch.object(make_short, "generate_practical_with_claude") as practical, \
                mock.patch.object(make_short, "generate_quote_with_claude") as quote:
            action.return_value = make_short.action_from_payload(
                {"hook": ["발목이 접히면", "3분만 확인해요"],
                 "cuts": [["발목이 자주 접히는 사람은"], ["양말 바닥을 3분만 봐요."],
                          ["미끄러우면 발목이 못 버텨요."]],
                 "title": "발목 점검",
                 "queries": ["close up ankle sock", "sock sole", "insole shoe"]})[0]
            args = make_short.build_parser().parse_args(["--dry-run"])
            morning = make_short._chosen_script(args, slot=("morning", "오전", "08:30"))
        self.assertEqual(morning["format"], "M")
        action.assert_called_once()
        lean.assert_not_called()
        practical.assert_not_called()
        quote.assert_not_called()

        with mock.patch.object(make_short, "generate_action_with_claude") as action, \
                mock.patch.object(make_short, "generate_lean_quote_with_claude") as lean, \
                mock.patch.object(make_short, "generate_practical_with_claude") as practical, \
                mock.patch.object(make_short, "generate_quote_with_claude") as quote:
            practical.return_value = make_short.practical_from_payload(
                dict(make_short.PRACTICAL_PROMPT_EXAMPLES[0],
                     queries=["athlete training gym %d" % index
                              for index in range(1, 7)]))[0]
            args = make_short.build_parser().parse_args(["--dry-run"])
            evening = make_short._chosen_script(args, slot=("evening", "저녁", "20:00"))
        self.assertEqual(evening["format"], "B")
        practical.assert_called_once()
        action.assert_not_called()
        lean.assert_not_called()
        quote.assert_not_called()

    def test_dry_run_reports_the_seven_cut_timeline_for_a_four_cut_body(self):
        generated = dict(CLAUDE_SCRIPT,
                         story=[["%d컷 첫 줄입니다." % index, "%d컷 둘째 줄입니다." % index]
                                for index in range(1, 5)],
                         queries=["running track %d" % index for index in range(1, 8)])
        with mock.patch.dict(os.environ, self.ENV), \
                mock.patch.object(make_short.requests, "post",
                                  return_value=self._response(claude_json(generated))):
            code, output = run_capture(["--dry-run", "--format", "A"], env=self.ENV)
        self.assertEqual(code, 0)
        payload = json.loads(output[output.index("{"):])
        self.assertEqual(payload["beats"][0], "intro")
        self.assertEqual(len(payload["beats"]), 7)
        self.assertEqual(payload["beats"][-2:], ["kill", "linger"])
        self.assertEqual(len(payload["body_cuts"]), 4)
        self.assertEqual(len(payload["beat_windows"]), 7)
        self.assertAlmostEqual(payload["seconds"], 33.5, places=3)
        self.assertAlmostEqual(payload["beat_windows"][-1][1], 33.5, places=3)

    def test_a_failed_call_falls_back_to_the_practical_backup(self):
        """클로드가 실패해도 A 명언으로 바꿔 내보내지 않고 같은 B 형식으로 채운다."""
        with mock.patch.object(make_short.requests, "post",
                               side_effect=RuntimeError("boom")):
            code, output = run_capture(["--dry-run"], env=self.ENV)
        self.assertEqual(code, 0)
        payload = json.loads(output[output.index("{"):])
        self.assertEqual(payload["format"], "B")
        self.assertTrue(payload["quote_id"].startswith("b-backup-"), payload["quote_id"])
        self.assertIn("[AI-B] 실패: boom", output)
        self.assertIn("[AI-B] 폴백: B 백업 대본", output)

    def test_a_failed_practical_call_can_still_fall_back_to_the_old_pool(self):
        """비상용 스위치(SHORTS_FALLBACK=A)는 예전처럼 A 명언 풀로 내려간다."""
        with mock.patch.object(make_short.requests, "post",
                               side_effect=RuntimeError("boom")):
            code, output = run_capture(["--dry-run"], env=dict(self.ENV, SHORTS_FALLBACK="A"))
        self.assertEqual(code, 0)
        payload = json.loads(output[output.index("{"):])
        self.assertIn(payload["author"], [row["author"] for row in make_short.QUOTES])
        self.assertIn("SHORTS_FALLBACK=A", output)

    def test_no_ai_skips_the_api(self):
        with mock.patch.object(make_short.requests, "post",
                               side_effect=AssertionError("must not call")):
            code, output = run_capture(["--dry-run", "--no-ai"], env=self.ENV)
        self.assertEqual(code, 0)
        payload = json.loads(output[output.index("{"):])
        self.assertEqual(payload["format"], "B")
        self.assertTrue(payload["quote_id"].startswith("b-backup-"), payload["quote_id"])

    def test_an_explicit_quote_id_skips_the_api(self):
        with mock.patch.object(make_short.requests, "post",
                               side_effect=AssertionError("must not call")):
            code, output = run_capture(["--dry-run", "--quote-id", "hugo-night"], env=self.ENV)
        self.assertEqual(code, 0)
        payload = json.loads(output[output.index("{"):])
        self.assertEqual(payload["author"], "빅토르 위고")

    def test_a_skipped_slot_never_calls_the_api(self):
        with tempfile.TemporaryDirectory() as workdir:
            state = os.path.join(workdir, "recent_quotes.txt")
            slot = make_short.publish_slot()[0]
            make_short.record_quote(make_short.find_quote("hugo-night"), state,
                                    day=make_short.datetime.date.today(),
                                    url="https://youtu.be/today", slot=slot)
            out = os.path.join(workdir, "short.mp4")
            with mock.patch.object(make_short.requests, "post",
                                   side_effect=AssertionError("must not call")):
                code, output = run_capture(["--upload", "--no-bgm", "--out", out,
                                            "--quote-state", state], env=self.ENV)
        self.assertEqual(code, 0)
        self.assertIn("[Skip]", output)
        self.assertFalse(os.path.exists(out))

    def test_upload_dry_run_only_prints_the_script(self):
        """워크플로의 dry_run 입력(대본만 미리보기) — 게이트·렌더·업로드를 건너뛴다."""
        with tempfile.TemporaryDirectory() as workdir:
            out = os.path.join(workdir, "short.mp4")
            state = os.path.join(workdir, "recent_quotes.txt")
            with mock.patch.object(make_short, "render",
                                   side_effect=AssertionError("must not render")), \
                    mock.patch.object(make_short, "upload_video",
                                      side_effect=AssertionError("must not upload")), \
                    mock.patch.object(make_short.requests, "post",
                                      return_value=self._response(claude_json())):
                code, output = run_capture(["--upload", "--dry-run", "--reels", "--threads",
                                            "--format", "A",
                                            "--out", out, "--quote-state", state], env=self.ENV)
            self.assertEqual(code, 0)
            self.assertIn("[AI] 작성: 헤르만 헤세", output)
            self.assertNotIn("[Upload]", output)
            self.assertFalse(os.path.exists(out))
            self.assertEqual(make_short.read_recent_quotes(state), [])

    def test_the_generated_quote_is_recorded_after_upload(self):
        with tempfile.TemporaryDirectory() as workdir:
            out = os.path.join(workdir, "short.mp4")
            state = os.path.join(workdir, "recent_quotes.txt")
            with mock.patch.object(make_short, "render", side_effect=fake_render), \
                    mock.patch.object(make_short, "upload_video",
                                      return_value=("https://youtu.be/ai",
                                                    {"status": {"privacyStatus": "public"}})), \
                    mock.patch.object(make_short.requests, "post",
                                      return_value=self._response(claude_json())):
                code, output = run_capture(["--upload", "--no-bgm", "--format", "A",
                                            "--out", out, "--quote-state", state], env=self.ENV)
            self.assertEqual(code, 0)
            self.assertIn("[Upload] https://youtu.be/ai", output)
            rows = make_short.read_recent_quotes(state)
            self.assertTrue(rows[0]["id"].startswith("ai-"))
            self.assertEqual(rows[0]["author"], "헤르만 헤세")
            self.assertEqual(rows[0]["mood"], "quiet_grit")
            self.assertEqual(rows[0]["format"], "A")
            self.assertEqual(rows[0]["slot"], make_short.publish_slot()[0])
            with open(os.path.splitext(out)[0] + ".json", encoding="utf-8") as handle:
                meta = json.load(handle)
            self.assertTrue(meta["quote_id"].startswith("ai-"))
            self.assertEqual(meta["author"], "헤르만 헤세")

    def test_the_generated_practical_script_is_recorded_after_upload(self):
        with tempfile.TemporaryDirectory() as workdir:
            out = os.path.join(workdir, "short.mp4")
            state = os.path.join(workdir, "recent_quotes.txt")
            with mock.patch.object(make_short, "render", side_effect=fake_render), \
                    mock.patch.object(make_short, "upload_video",
                                      return_value=("https://youtu.be/b",
                                                    {"status": {"privacyStatus": "public"}})), \
                    mock.patch.object(make_short.requests, "post",
                                      return_value=self._response(practical_json())):
                code, output = run_capture(["--upload", "--no-bgm", "--slot", "evening",
                                            "--out", out, "--quote-state", state], env=self.ENV)
            self.assertEqual(code, 0)
            self.assertIn("[AI-B] 작성:", output)
            rows = make_short.read_recent_quotes(state)
            self.assertTrue(rows[0]["id"].startswith("ai-practical-"), rows[0]["id"])
            self.assertEqual(rows[0]["format"], "B")
            self.assertEqual(rows[0]["author"], "유엠스포츠")


class MainTests(unittest.TestCase):
    def test_dry_run_prints_the_quote_and_caption_without_rendering(self):
        with mock.patch.object(make_short, "render",
                               side_effect=AssertionError("must not render")):
            code, output = run_capture(["--dry-run", "--quote-id", "hugo-night"])
        self.assertEqual(code, 0)
        payload = json.loads(output[output.index("{"):])
        self.assertEqual(payload["author"], "빅토르 위고")
        self.assertEqual(payload["title"], "가장 어두운 밤도 끝난다 — 빅토르 위고")
        self.assertEqual(payload["mood"], "warm_piano")
        self.assertTrue(payload["caption"])
        self.assertIn("#유엠스포츠", payload["caption"])
        self.assertEqual(payload["beats"], list(make_short.BEATS))
        self.assertAlmostEqual(payload["seconds"],
                               make_short.scene_total(list(make_short.BEATS)), places=3)
        self.assertEqual(len(payload["beat_windows"]), len(make_short.BEATS))

    def test_dry_run_without_a_quote_id_picks_the_practical_backup(self):
        code, output = run_capture(["--dry-run"])
        self.assertEqual(code, 0)
        payload = json.loads(output[output.index("{"):])
        self.assertEqual(payload["format"], "B")
        self.assertTrue(payload["quote_id"].startswith("b-backup-"))

    def test_dry_run_without_ai_still_picks_a_quote_from_the_pool_when_forced(self):
        code, output = run_capture(["--dry-run", "--format", "A"])
        self.assertEqual(code, 0)
        payload = json.loads(output[output.index("{"):])
        self.assertIn(payload["author"], [quote["author"] for quote in make_short.QUOTES])

    def test_dry_run_can_pick_by_mood(self):
        code, output = run_capture(["--dry-run", "--mood", "quiet_grit"])
        self.assertEqual(code, 0)
        payload = json.loads(output[output.index("{"):])
        self.assertEqual(payload["mood"], "quiet_grit")

    def test_list_quotes_prints_the_whole_pool(self):
        code, output = run_capture(["--list-quotes"])
        self.assertEqual(code, 0)
        pool = json.loads(output)
        self.assertEqual(len(pool), len(make_short.QUOTES))
        self.assertEqual(set(pool[0]), {"id", "author", "mood", "title", "kill", "queries"})

    def test_main_writes_the_full_metadata(self):
        with tempfile.TemporaryDirectory() as workdir:
            out = os.path.join(workdir, "short.mp4")
            state = os.path.join(workdir, "recent_quotes.txt")
            captured = {}

            def render(script, out_path, workdir_, **kwargs):
                script["images"] = [{"url": "x.jpg", "credit": "사진: Pexels / Jane"}]
                with open(out_path, "wb") as handle:
                    handle.write(b"video")
                return out_path

            def fake_upload(video, title, description, tags, **kwargs):
                captured["title"] = title
                captured["description"] = description
                return "https://youtu.be/x", {"status": {"privacyStatus": "public"}}

            with mock.patch.object(make_short, "render", side_effect=render), \
                    mock.patch.object(make_short, "upload_video", side_effect=fake_upload):
                code, _ = run_capture(["--upload", "--quote-id", "hugo-night",
                                       "--out", out, "--no-bgm", "--quote-state", state])
            self.assertEqual(code, 0)
            self.assertEqual(captured["title"], "가장 어두운 밤도 끝난다 — 빅토르 위고")
            self.assertIn("사진: Pexels / Jane", captured["description"])
            with open(os.path.splitext(out)[0] + ".json", encoding="utf-8") as handle:
                meta = json.load(handle)
            self.assertEqual(meta["quote_id"], "hugo-night")
            self.assertEqual(meta["mood"], "warm_piano")
            self.assertEqual(meta["beats"], list(make_short.BEATS))
            self.assertEqual(meta["beat_windows"], [[0.0, 3.0], [3.0, 8.0], [8.0, 13.0],
                                                    [13.0, 18.0], [18.0, 23.5],
                                                    [23.5, 28.5]])
            self.assertIn("사진: Pexels / Jane", meta["caption"])
            self.assertEqual(make_short.recent_quote_ids(state), ["hugo-night"])

    def test_main_without_upload_keeps_the_history_untouched(self):
        with tempfile.TemporaryDirectory() as workdir:
            out = os.path.join(workdir, "short.mp4")
            state = os.path.join(workdir, "recent_quotes.txt")
            with mock.patch.object(make_short, "render", side_effect=fake_render), \
                    mock.patch.object(make_short, "upload_video",
                                      side_effect=AssertionError("must not upload")):
                code, _ = run_capture(["--quote-id", "hugo-night", "--out", out,
                                       "--no-bgm", "--quote-state", state])
            self.assertEqual(code, 0)
            self.assertEqual(make_short.read_recent_quotes(state), [])

    def test_second_upload_in_the_same_slot_is_skipped_unless_forced(self):
        with tempfile.TemporaryDirectory() as workdir:
            state = os.path.join(workdir, "recent_quotes.txt")
            slot = make_short.publish_slot()[0]
            make_short.record_quote(make_short.find_quote("hugo-night"), state,
                                    day=make_short.datetime.date.today(),
                                    url="https://youtu.be/today", slot=slot)
            out = os.path.join(workdir, "short.mp4")
            with mock.patch.object(make_short, "render",
                                   side_effect=AssertionError("must not render")):
                code, output = run_capture(["--upload", "--out", out,
                                            "--no-bgm", "--quote-state", state])
            self.assertEqual(code, 0)
            self.assertIn("[Skip]", output)
            self.assertIn("이미 발행했습니다", output)
            self.assertFalse(os.path.exists(out))

            # --force 는 오늘 기록을 무시하고 다시 만든다.
            uploaded = []

            def fake_upload(*args, **kwargs):
                uploaded.append(True)
                return "https://youtu.be/again", {"status": {"privacyStatus": "public"}}

            with mock.patch.object(make_short, "render", side_effect=fake_render), \
                    mock.patch.object(make_short, "upload_video", side_effect=fake_upload):
                code, _ = run_capture(["--upload", "--force", "--quote-id", "hugo-night",
                                       "--out", out, "--no-bgm", "--quote-state", state])
            self.assertEqual(code, 0)
            self.assertEqual(uploaded, [True])

    def test_parser_accepts_the_new_flags(self):
        parser = make_short.build_parser()
        args = parser.parse_args(["--quote-id", "hugo-night"])
        # --seconds 를 주지 않으면 컷 수에 맞는 길이를 쓴다.
        self.assertIsNone(args.seconds)
        self.assertFalse(args.reels)
        self.assertFalse(args.list_quotes)
        args = parser.parse_args(["--mood", "epic_orchestra", "--preview-strip", "strip.png",
                                  "--seconds", "22", "--force", "--quote-state", "x.txt"])
        self.assertEqual(args.mood, "epic_orchestra")
        self.assertEqual(args.preview_strip, "strip.png")
        self.assertTrue(args.force)


# ---------------------------------------------------------------------------
# ffmpeg 명령 구성(실제 인코딩 없음)
# ---------------------------------------------------------------------------
class CommandTests(unittest.TestCase):
    def _run(self, func, *args, **kwargs):
        with mock.patch.object(make_short.subprocess, "run") as run:
            func(*args, **kwargs)
        return run

    def _layer(self, workdir, name, start, end):
        path = os.path.join(workdir, name + ".png")
        with open(path, "wb") as handle:
            handle.write(b"png")
        return {"name": name, "path": path, "start": start, "end": end,
                "fade_in_at": start + 0.2, "fade_in": 0.4,
                "fade_out_at": end - 0.6, "fade_out": 0.45}

    def test_music_bed_keeps_the_dynamics_and_stops_at_thirty_one_seconds(self):
        with tempfile.TemporaryDirectory() as workdir:
            bgm = os.path.join(workdir, "bgm.mp3")
            with open(bgm, "wb") as handle:
                handle.write(b"mp3")
            run = self._run(make_short.build_music_bed, bgm,
                            os.path.join(workdir, "bed.m4a"))
        command = run.call_args.args[0]
        graph = command[command.index("-filter_complex") + 1]
        self.assertIn("afade=t=in:st=0:d=0.40", graph)
        self.assertIn("silenceremove=start_periods=1", graph)
        self.assertIn("afade=t=out:st=29.40:d=1.60", graph)
        self.assertIn("atrim=0:31.000", graph)
        self.assertIn("alimiter", graph)
        self.assertNotIn("loudnorm", graph)
        self.assertIn("-stream_loop", command)

    def test_music_bed_without_a_file_is_silence(self):
        with tempfile.TemporaryDirectory() as workdir:
            run = self._run(make_short.build_music_bed, None,
                            os.path.join(workdir, "bed.m4a"))
        command = run.call_args.args[0]
        self.assertIn("anullsrc", command[command.index("-i") + 1])

    def test_burn_overlays_each_beat_only_during_its_window(self):
        with tempfile.TemporaryDirectory() as workdir:
            windows = ((0, 5.5), (5.5, 10.5), (10.5, 15.5),
                       (15.5, 20.5), (20.5, 26.0), (26.0, 31.0))
            layers = [self._layer(workdir, name, start, end) for name, (start, end) in
                      zip(make_short.BEATS, windows)]
            run = self._run(make_short.burn_and_mux, "base.mp4", "bed.m4a", layers,
                            os.path.join(workdir, "out.mp4"))
        command = run.call_args.args[0]
        graph = command[command.index("-filter_complex") + 1]
        self.assertEqual(graph.count("overlay=0:0"), 6)
        for start, end in windows:
            self.assertIn("enable='between(t,%.2f,%.2f)'" % (start, end), graph)
        self.assertIn("loop=loop=-1:size=1:start=0", graph)
        self.assertEqual(command[command.index("-t") + 1], "31.000")

    def test_backdrop_applies_the_mood_grade_and_zoom(self):
        tone = make_short.MOODS["quiet_grit"]
        run = self._run(make_short.render_backdrop, "photo.jpg", 5.7, "clip.mp4",
                        gradient="gradient.png", zoom=tone["zoom"], grade=tone)
        command = run.call_args.args[0]
        graph = command[command.index("-filter_complex") + 1]
        self.assertIn(tone["eq"], graph)
        self.assertIn(tone["colorbalance"], graph)
        self.assertIn("zoompan", graph)
        # 사진은 가운데 박스(1080x864) 안에서만 움직이고, 위아래는 검정으로 채운다.
        self.assertIn("s=1080x864", graph)
        self.assertIn("pad=1080:1920:0:518:color=black", graph)
        self.assertEqual(command[command.index("-frames:v") + 1], "171")

    def test_backdrop_without_a_photo_is_a_dark_card(self):
        run = self._run(make_short.render_backdrop, None, 4.3, "clip.mp4")
        self.assertIn("color=c=0x0D1116", run.call_args.args[0][run.call_args.args[0].index("-i") + 1])

    def test_gradient_gets_darker_with_a_higher_mood_strength(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as workdir:
            light = make_short.make_gradient(os.path.join(workdir, "light.png"), strength=0.8)
            heavy = make_short.make_gradient(os.path.join(workdir, "heavy.png"), strength=1.2)
            self.assertEqual(Image.open(light).size, (make_short.WIDTH, make_short.HEIGHT))
            self.assertGreater(Image.open(heavy).getpixel((540, 1850))[3],
                               Image.open(light).getpixel((540, 1850))[3])

    def test_preview_strip_puts_the_four_beats_side_by_side(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as workdir:
            frames = []
            for index in range(4):
                path = os.path.join(workdir, "f%d.png" % index)
                Image.new("RGB", (make_short.WIDTH, make_short.HEIGHT),
                          (index * 40, 20, 20)).save(path)
                frames.append(path)
            out = make_short.preview_strip(frames, os.path.join(workdir, "strip.png"))
            self.assertEqual(Image.open(out).size,
                             (make_short.WIDTH, make_short.HEIGHT // 4))


# ---------------------------------------------------------------------------
# 유튜브에 올린 MP4를 유엠스포츠 인스타(@umsportskorea) 릴스로 올리는 경로
# ---------------------------------------------------------------------------
class ReelsUploadTests(unittest.TestCase):
    ENV = {"IG_UMSPORTS_USER_ID": "17841468862744233",
           "IG_UMSPORTS_ACCESS_TOKEN": "page-token"}

    def _response(self, status=200, payload=None):
        response = mock.MagicMock(status_code=status)
        response.json.return_value = payload if payload is not None else {}
        response.text = json.dumps(payload or {})
        return response

    def _video(self, workdir):
        path = os.path.join(workdir, "short.mp4")
        with open(path, "wb") as handle:
            handle.write(b"fake-mp4-bytes")
        return path

    def test_credentials_come_only_from_the_um_sports_names(self):
        env = {k: v for k, v in os.environ.items()
               if k not in ("IG_UMSPORTS_USER_ID", "IG_UMSPORTS_ACCESS_TOKEN")}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(make_short.reels_credentials(), ("", ""))
        with mock.patch.dict(os.environ, self.ENV, clear=True):
            self.assertEqual(make_short.reels_credentials(),
                             ("17841468862744233", "page-token"))

    def test_container_asks_for_a_resumable_reel(self):
        response = self._response(payload={"id": "c-1",
                                           "uri": "https://rupload.facebook.com/ig-api-upload/v23.0/c-1"})
        with mock.patch.object(make_short.requests, "post", return_value=response) as post:
            container_id, uri = make_short.create_reel_container(
                "17841468862744233", "page-token", "캡션")
        self.assertEqual(container_id, "c-1")
        self.assertIn("rupload.facebook.com", uri)
        sent = post.call_args.kwargs["data"]
        self.assertEqual(sent["media_type"], "REELS")
        self.assertEqual(sent["upload_type"], "resumable")

    def test_upload_sends_the_file_with_oauth_and_size_headers(self):
        sent = {}

        class FakeResponse:
            status = 200

            def read(self):
                return b'{"success":true}'

        class FakeConnection:
            def __init__(self, host, timeout=None):
                sent["host"] = host

            def request(self, method, path, body=None, headers=None):
                sent.update(method=method, path=path, body=body, headers=headers)

            def getresponse(self):
                return FakeResponse()

            def close(self):
                sent["closed"] = True

        with tempfile.TemporaryDirectory() as workdir:
            video = self._video(workdir)
            with mock.patch.object(make_short.http.client, "HTTPSConnection", FakeConnection):
                size = make_short.upload_reel_bytes(
                    "https://rupload.facebook.com/ig-api-upload/v27.0/c-1?x=1",
                    "page-token", video)
        self.assertEqual(size, len(b"fake-mp4-bytes"))
        self.assertEqual(sent["headers"]["Authorization"], "OAuth page-token")
        self.assertEqual(sent["headers"]["X-Entity-Length"], str(size))

    def test_upload_reel_retries_a_temporary_412(self):
        waits = []
        calls = {"n": 0}

        def fake_upload(uri, token, path, **kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("HTTP 412 A temporary failure has occurred. Please try again.")
            return 10

        with tempfile.TemporaryDirectory() as workdir:
            video = self._video(workdir)
            with mock.patch.object(make_short, "create_reel_container",
                                   return_value=("c-1", "https://rupload.facebook.com/ig-api-upload/v23.0/c-1")), \
                    mock.patch.object(make_short, "upload_reel_bytes", side_effect=fake_upload), \
                    mock.patch.object(make_short, "wait_reel_container", return_value={}), \
                    mock.patch.object(make_short, "publish_reel", return_value="m-1"):
                media_id = make_short.upload_reel(video, "캡션", ig_user_id="1", token="t",
                                                 sleep=waits.append)
        self.assertEqual(media_id, "m-1")
        self.assertEqual(calls["n"], 2)
        self.assertEqual(waits, [5])

    def test_upload_reel_does_not_retry_a_permission_error(self):
        with tempfile.TemporaryDirectory() as workdir:
            video = self._video(workdir)
            with mock.patch.object(make_short, "create_reel_container",
                                   side_effect=RuntimeError("(10) Application does not have permission")), \
                    mock.patch.object(make_short, "upload_reel_bytes") as upload:
                with self.assertRaises(RuntimeError):
                    make_short.upload_reel(video, "캡션", ig_user_id="1", token="t",
                                           sleep=lambda seconds: None)
        upload.assert_not_called()

    def test_upload_reel_gives_up_after_three_transient_failures(self):
        waits = []
        attempts = {"n": 0}

        def always_412(*args, **kwargs):
            attempts["n"] += 1
            raise RuntimeError("HTTP 412 A temporary failure has occurred. Please try again.")

        with tempfile.TemporaryDirectory() as workdir:
            video = self._video(workdir)
            with mock.patch.object(make_short, "create_reel_container",
                                   return_value=("c-1", "https://rupload.facebook.com/ig-api-upload/v23.0/c-1")), \
                    mock.patch.object(make_short, "upload_reel_bytes", side_effect=always_412):
                with self.assertRaises(RuntimeError) as caught:
                    make_short.upload_reel(video, "캡션", ig_user_id="1", token="t",
                                           sleep=waits.append)
        self.assertIn("412", str(caught.exception))
        self.assertEqual(attempts["n"], 3)
        self.assertEqual(waits, [5, 10])

    def test_request_processing_failed_is_a_temporary_reels_error(self):
        """오늘 09:40 실행의 HTTP 400 Request processing failed — 다시 보내니 통과했다."""
        self.assertTrue(make_short.is_transient_reels_error(
            "HTTP 400 Request processing failed"))
        self.assertTrue(make_short.is_transient_reels_error(
            "HTTP 400 request PROCESSING FAILED"))
        # 권한·형식 오류는 그대로 올린다(다시 보내도 같다).
        self.assertFalse(make_short.is_transient_reels_error(
            "(9004) Unsupported video format"))
        self.assertFalse(make_short.is_transient_reels_error(
            "(10) Application does not have permission"))

    def test_upload_reel_retries_a_request_processing_failure(self):
        waits = []
        calls = {"n": 0}

        def flaky_upload(uri, token, path, **kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("HTTP 400 Request processing failed")
            return 10

        with tempfile.TemporaryDirectory() as workdir:
            video = self._video(workdir)
            with mock.patch.object(make_short, "create_reel_container",
                                   return_value=("c-1", "https://rupload.facebook.com/ig-api-upload/v23.0/c-1")), \
                    mock.patch.object(make_short, "upload_reel_bytes", side_effect=flaky_upload), \
                    mock.patch.object(make_short, "wait_reel_container", return_value={}), \
                    mock.patch.object(make_short, "publish_reel", return_value="m-2"):
                media_id = make_short.upload_reel(video, "캡션", ig_user_id="1", token="t",
                                                 sleep=waits.append)
        self.assertEqual(media_id, "m-2")
        self.assertEqual(calls["n"], 2)
        self.assertEqual(waits, [5])

        with tempfile.TemporaryDirectory() as workdir:
            out = os.path.join(workdir, "short.mp4")
            state = os.path.join(workdir, "recent_quotes.txt")
            reel_calls = []

            def fake_reel(video_path, caption, **kwargs):
                reel_calls.append((video_path, caption))
                return "17890000000000000"

            with mock.patch.object(make_short, "render", side_effect=fake_render), \
                    mock.patch.object(make_short, "upload_video",
                                      return_value=("https://youtu.be/abc",
                                                    {"status": {"privacyStatus": "public"}})), \
                    mock.patch.object(make_short, "upload_reel", side_effect=fake_reel), \
                    mock.patch.dict(os.environ, self.ENV, clear=True):
                code, _ = run_capture(["--upload", "--reels", "--quote-id", "hugo-night",
                                       "--out", out, "--no-bgm", "--quote-state", state])
            self.assertEqual(code, 0)
            self.assertEqual(len(reel_calls), 1)
            self.assertEqual(reel_calls[0][0], out)
            self.assertTrue(reel_calls[0][1].startswith("“가장 어두운 밤도"))
            with open(os.path.join(workdir, "short.json"), encoding="utf-8") as handle:
                meta = json.load(handle)
            self.assertEqual(meta["reels"]["id"], "17890000000000000")

    def test_main_keeps_youtube_result_when_reels_fails(self):
        with tempfile.TemporaryDirectory() as workdir:
            out = os.path.join(workdir, "short.mp4")
            state = os.path.join(workdir, "recent_quotes.txt")
            with mock.patch.object(make_short, "render", side_effect=fake_render), \
                    mock.patch.object(make_short, "upload_video",
                                      return_value=("https://youtu.be/abc",
                                                    {"status": {"privacyStatus": "public"}})), \
                    mock.patch.object(make_short, "upload_reel",
                                      side_effect=RuntimeError("(10) Application does not have permission")), \
                    mock.patch.dict(os.environ, self.ENV, clear=True):
                code, output = run_capture(["--upload", "--reels", "--quote-id", "hugo-night",
                                            "--out", out, "--no-bgm", "--quote-state", state])
            self.assertEqual(code, 0)
            self.assertIn("[Upload] https://youtu.be/abc", output)
            self.assertIn("[Reels] 실패: (10)", output)
            self.assertEqual(make_short.recent_quote_ids(state), ["hugo-night"])
            with open(os.path.join(workdir, "short.json"), encoding="utf-8") as handle:
                meta = json.load(handle)
            self.assertIn("error", meta["reels"])

    def test_main_skips_reels_without_credentials(self):
        with tempfile.TemporaryDirectory() as workdir:
            out = os.path.join(workdir, "short.mp4")
            state = os.path.join(workdir, "recent_quotes.txt")
            env = {k: v for k, v in os.environ.items() if not k.startswith("IG_UMSPORTS_")}
            with mock.patch.object(make_short, "render", side_effect=fake_render), \
                    mock.patch.object(make_short, "upload_video",
                                      return_value=("https://youtu.be/abc",
                                                    {"status": {"privacyStatus": "public"}})), \
                    mock.patch.object(make_short, "upload_reel",
                                      side_effect=AssertionError("must not call")), \
                    mock.patch.dict(os.environ, env, clear=True):
                code, output = run_capture(["--upload", "--reels", "--quote-id", "hugo-night",
                                            "--out", out, "--no-bgm", "--quote-state", state])
            self.assertEqual(code, 0)
            self.assertIn("[Reels] skipped", output)


# ---------------------------------------------------------------------------
# 페이스북 릴스: 페이지 video_reels 3단계(세션 열기 -> rupload -> finish)
# ---------------------------------------------------------------------------
class FacebookReelsUploadTests(unittest.TestCase):
    ENV = {"IG_UMSPORTS_USER_ID": "17841468862744233",
           "IG_UMSPORTS_ACCESS_TOKEN": "page-token"}

    def _response(self, status=200, payload=None):
        response = mock.MagicMock(status_code=status)
        response.json.return_value = payload if payload is not None else {}
        response.text = json.dumps(payload or {})
        return response

    def test_credentials_reuse_the_um_sports_page_token(self):
        env = {k: v for k, v in os.environ.items()
               if not k.startswith("IG_UMSPORTS_") and not k.startswith("FB_")}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(make_short.facebook_reels_credentials(), ("", ""))
        with mock.patch.dict(os.environ, self.ENV, clear=True):
            self.assertEqual(make_short.facebook_reels_credentials(), ("", "page-token"))
        with mock.patch.dict(os.environ, dict(self.ENV,
                                              FB_UMSPORTS_PAGE_ID="61596876766579",
                                              FB_UMSPORTS_ACCESS_TOKEN="fb-token"),
                             clear=True):
            self.assertEqual(make_short.facebook_reels_credentials(),
                             ("61596876766579", "fb-token"))

    def test_page_id_is_resolved_from_the_token_when_unset(self):
        response = self._response(payload={"id": "61596876766579", "name": "UM Sports"})
        with mock.patch.object(make_short.requests, "get", return_value=response) as get:
            self.assertEqual(make_short.facebook_page_id("page-token"), "61596876766579")
        self.assertEqual(get.call_args.kwargs["params"]["fields"], "id,name")
        self.assertEqual(make_short.facebook_page_id("page-token", "123"), "123")

    def test_page_candidates_put_the_um_sports_page_before_the_token_owner(self):
        def fake_get(url, params, timeout=60):
            if url.endswith("/me/accounts"):
                return {"data": [{"id": "122105402355568589", "name": "umsports_auto"},
                                  {"id": "61596876766579", "name": "UM Sports",
                                   "access_token": "page-token"}]}
            if url.endswith("/61596876766579"):
                return {"access_token": "page-token"}
            return {"id": "122105402355568589", "name": "umsports_auto"}

        with mock.patch.object(make_short, "graph_get", side_effect=fake_get):
            candidates = make_short.facebook_page_candidates("system-token")
        self.assertEqual(candidates[0][0], "61596876766579")
        # 페이지 액세스 토큰을 먼저 쓰고, 같은 페이지를 시스템 사용자 토큰으로도 한 번 더 둔다.
        self.assertEqual(candidates[0][1], "page-token")
        self.assertIn(("61596876766579", "system-token"), [item[:2] for item in candidates])

    def test_upload_falls_back_to_the_next_page_when_one_is_rejected(self):
        started = []

        def fake_start(page_id, token, timeout=60):
            started.append(page_id)
            if page_id == "61596876766579":
                raise RuntimeError("(100) Unsupported post request. Object with ID "
                                   "'61596876766579' does not exist")
            return "v-1", "https://rupload.facebook.com/video-upload/v23.0/v-1"

        candidates = [("61596876766579", "system-token", "UM Sports"),
                      ("122105402355568589", "system-token", "umsports_auto")]
        with tempfile.TemporaryDirectory() as workdir:
            video = os.path.join(workdir, "short.mp4")
            with open(video, "wb") as handle:
                handle.write(b"fake-mp4-bytes")
            with mock.patch.object(make_short, "facebook_page_candidates",
                                   return_value=candidates), \
                    mock.patch.object(make_short, "start_facebook_reel", side_effect=fake_start), \
                    mock.patch.object(make_short, "upload_reel_bytes", return_value=10), \
                    mock.patch.object(make_short, "finish_facebook_reel", return_value="v-1") as finish:
                video_id = make_short.upload_facebook_reel(video, "캡션", token="system-token")
        self.assertEqual(video_id, "v-1")
        self.assertEqual(started, ["61596876766579", "122105402355568589"])
        self.assertEqual(finish.call_args.args[0], "122105402355568589")

    def test_upload_runs_start_upload_and_finish_with_published_state(self):
        sent = {}

        class FakeResponse:
            status = 200

            def read(self):
                return b'{"success":true}'

        class FakeConnection:
            def __init__(self, host, timeout=None):
                sent["host"] = host

            def request(self, method, path, body=None, headers=None):
                sent.update(method=method, path=path, body=body, headers=headers)

            def getresponse(self):
                return FakeResponse()

            def close(self):
                sent["closed"] = True

        posts = []

        def fake_post(url, data=None, timeout=60):
            posts.append((url, data))
            if data.get("upload_phase") == "start":
                return self._response(payload={
                    "video_id": "v-1",
                    "upload_url": "https://rupload.facebook.com/video-upload/v23.0/v-1"})
            return self._response(payload={"success": True})

        with tempfile.TemporaryDirectory() as workdir:
            video = os.path.join(workdir, "short.mp4")
            with open(video, "wb") as handle:
                handle.write(b"fake-mp4-bytes")
            with mock.patch.object(make_short.requests, "post", side_effect=fake_post), \
                    mock.patch.object(make_short.requests, "get",
                                      return_value=self._response(
                                          payload={"id": "61596876766579", "name": "UM Sports"})), \
                    mock.patch.object(make_short.http.client, "HTTPSConnection", FakeConnection), \
                    mock.patch.dict(os.environ, self.ENV, clear=True):
                video_id = make_short.upload_facebook_reel(video, "캡션")
        self.assertEqual(video_id, "v-1")
        self.assertEqual(sent["host"], "rupload.facebook.com")
        self.assertEqual(sent["headers"]["Authorization"], "OAuth page-token")
        self.assertEqual(sent["headers"]["Content-Type"], "application/octet-stream")
        self.assertEqual(sent["headers"]["file_size"], str(len(b"fake-mp4-bytes")))
        self.assertIn("/1543750795480525/video_reels", posts[0][0])
        self.assertEqual(posts[0][1]["upload_phase"], "start")
        self.assertEqual(posts[-1][1]["upload_phase"], "finish")
        self.assertEqual(posts[-1][1]["video_id"], "v-1")
        self.assertEqual(posts[-1][1]["video_state"], "PUBLISHED")
        self.assertEqual(posts[-1][1]["description"], "캡션")

    def test_upload_without_a_page_token_raises(self):
        env = {k: v for k, v in os.environ.items()
               if not k.startswith("IG_UMSPORTS_") and not k.startswith("FB_")}
        with tempfile.TemporaryDirectory() as workdir:
            video = os.path.join(workdir, "short.mp4")
            with open(video, "wb") as handle:
                handle.write(b"x")
            with mock.patch.dict(os.environ, env, clear=True):
                with self.assertRaises(RuntimeError):
                    make_short.upload_facebook_reel(video, "캡션")


# ---------------------------------------------------------------------------
# 스레드: 임시 공개 주소 -> 컨테이너 -> FINISHED 확인 -> 게시
# ---------------------------------------------------------------------------
class ThreadsUploadTests(unittest.TestCase):
    ENV = {"THREADS_USER_ID": "12345", "THREADS_ACCESS_TOKEN": "threads-token"}

    def _response(self, status=200, payload=None):
        response = mock.MagicMock(status_code=status)
        response.json.return_value = payload if payload is not None else {}
        response.text = json.dumps(payload or {})
        return response

    def test_credentials_need_a_token_and_default_to_me(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("THREADS_")}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(make_short.threads_credentials(), ("", ""))
        with mock.patch.dict(os.environ, {"THREADS_ACCESS_TOKEN": "t"}, clear=True):
            self.assertEqual(make_short.threads_credentials(), ("me", "t"))
        with mock.patch.dict(os.environ, self.ENV, clear=True):
            self.assertEqual(make_short.threads_credentials(), ("12345", "threads-token"))

    def test_text_is_clipped_to_500_characters(self):
        text = make_short.threads_text("가" * 700)
        self.assertLessEqual(len(text), make_short.THREADS_TEXT_LIMIT)
        self.assertTrue(text.endswith("…"))
        self.assertEqual(make_short.threads_text("짧은 본문"), "짧은 본문")

    def test_container_asks_for_a_video_with_the_public_url(self):
        response = self._response(payload={"id": "c-1"})
        with mock.patch.object(make_short.requests, "post", return_value=response) as post:
            container = make_short.create_threads_container(
                "12345", "threads-token", "https://example.com/short.mp4", "본문")
        self.assertEqual(container, "c-1")
        self.assertIn("graph.threads.net", post.call_args.args[0])
        self.assertIn("/12345/threads", post.call_args.args[0])
        sent = post.call_args.kwargs["data"]
        self.assertEqual(sent["media_type"], "VIDEO")
        self.assertEqual(sent["video_url"], "https://example.com/short.mp4")
        self.assertEqual(sent["text"], "본문")

    def test_status_polling_waits_for_finished_then_returns(self):
        statuses = [{"status": "IN_PROGRESS"}, {"status": "FINISHED"}]
        calls = {"n": 0}

        def fake_get(url, params=None, timeout=60):
            payload = statuses[min(calls["n"], len(statuses) - 1)]
            calls["n"] += 1
            return self._response(payload=payload)

        sleeps = []
        with mock.patch.object(make_short.requests, "get", side_effect=fake_get):
            payload = make_short.wait_threads_container(
                "c-1", "t", attempts=5, seconds=7, sleep=sleeps.append, min_wait=0)
        self.assertEqual(payload["status"], "FINISHED")
        self.assertEqual(calls["n"], 2)
        self.assertEqual(sleeps, [7])

    def test_status_request_asks_only_for_the_documented_field(self):
        response = self._response(payload={"status": "FINISHED"})
        with mock.patch.object(make_short.requests, "get", return_value=response) as get:
            make_short.threads_container_status("c-1", "t")
        self.assertEqual(get.call_args.kwargs["params"]["fields"], "status")

    def test_error_status_raises(self):
        response = self._response(payload={"status": "ERROR", "error_message": "boom"})
        with mock.patch.object(make_short.requests, "get", return_value=response):
            with self.assertRaises(RuntimeError):
                make_short.wait_threads_container("c-1", "t", sleep=lambda s: None, min_wait=0)

    def test_upload_uses_a_temporary_public_url_and_cleans_it_up(self):
        created = {"url": "https://github.com/o/r/releases/download/t/short.mp4",
                   "release_id": 7, "tag": "t"}
        with tempfile.TemporaryDirectory() as workdir:
            video = os.path.join(workdir, "short.mp4")
            with open(video, "wb") as handle:
                handle.write(b"mp4")
            with mock.patch.object(make_short, "create_public_video_url",
                                   return_value=created) as create, \
                    mock.patch.object(make_short, "delete_public_video_url",
                                      return_value=True) as delete, \
                    mock.patch.object(make_short, "create_threads_container",
                                      return_value="c-9") as create_container, \
                    mock.patch.object(make_short, "wait_threads_container",
                                      return_value={"status": "FINISHED"}), \
                    mock.patch.object(make_short, "publish_threads_container",
                                      return_value="m-9") as publish:
                media_id = make_short.upload_threads_video(video, "본문",
                                                           user_id="12345", token="t")
        self.assertEqual(media_id, "m-9")
        create.assert_called_once_with(video)
        self.assertEqual(create_container.call_args.args[2], created["url"])
        publish.assert_called_once_with("12345", "c-9", "t")
        delete.assert_called_once_with(created)

    def test_a_failed_publish_still_deletes_the_temporary_release(self):
        created = {"url": "https://github.com/o/r/releases/download/t/short.mp4",
                   "release_id": 7, "tag": "t"}
        with tempfile.TemporaryDirectory() as workdir:
            video = os.path.join(workdir, "short.mp4")
            with open(video, "wb") as handle:
                handle.write(b"mp4")
            with mock.patch.object(make_short, "create_public_video_url", return_value=created), \
                    mock.patch.object(make_short, "delete_public_video_url",
                                      return_value=True) as delete, \
                    mock.patch.object(make_short, "create_threads_container", return_value="c-9"), \
                    mock.patch.object(make_short, "wait_threads_container", return_value={}), \
                    mock.patch.object(make_short, "publish_threads_container",
                                      side_effect=RuntimeError("(1) error")):
                with self.assertRaises(RuntimeError):
                    make_short.upload_threads_video(video, "본문", user_id="12345", token="t")
        delete.assert_called_once_with(created)

    def test_create_public_video_url_uploads_a_release_asset(self):
        posts = []

        def fake_post(url, headers=None, json=None, params=None, data=None, timeout=None):
            posts.append({"url": url, "json": json, "params": params,
                          "data": data, "headers": headers})
            if url.endswith("/releases"):
                return self._response(status=201, payload={"id": 7,
                                                           "tag_name": json["tag_name"]})
            return self._response(status=201, payload={
                "browser_download_url":
                    "https://github.com/o/r/releases/download/t/short.mp4"})

        with tempfile.TemporaryDirectory() as workdir:
            video = os.path.join(workdir, "short.mp4")
            with open(video, "wb") as handle:
                handle.write(b"mp4")
            with mock.patch.object(make_short.requests, "post", side_effect=fake_post):
                info = make_short.create_public_video_url(video, token="gh", repo="o/r", tag="t")
        self.assertEqual(info["url"],
                         "https://github.com/o/r/releases/download/t/short.mp4")
        self.assertEqual(info["release_id"], 7)
        self.assertEqual(info["tag"], "t")
        self.assertTrue(posts[0]["url"].endswith("/repos/o/r/releases"))
        self.assertEqual(posts[0]["json"]["tag_name"], "t")
        self.assertFalse(posts[0]["json"]["draft"])
        self.assertTrue(posts[1]["url"].endswith("/repos/o/r/releases/7/assets"))
        self.assertEqual(posts[1]["params"], {"name": "short.mp4"})
        self.assertEqual(posts[1]["headers"]["Content-Type"], "video/mp4")
        self.assertEqual(posts[1]["data"], b"mp4")

    def test_create_public_video_url_needs_a_token_and_repository(self):
        with tempfile.TemporaryDirectory() as workdir:
            video = os.path.join(workdir, "short.mp4")
            with open(video, "wb") as handle:
                handle.write(b"mp4")
            with mock.patch.dict(os.environ, {}, clear=True):
                with self.assertRaises(RuntimeError):
                    make_short.create_public_video_url(video)

    def test_delete_public_video_url_removes_the_release_and_tag(self):
        with mock.patch.object(make_short.requests, "delete",
                               return_value=self._response(status=204)) as delete:
            ok = make_short.delete_public_video_url({"release_id": 7, "tag": "t"},
                                                    token="gh", repo="o/r")
        self.assertTrue(ok)
        urls = [call.args[0] for call in delete.call_args_list]
        self.assertTrue(urls[0].endswith("/repos/o/r/releases/7"))
        self.assertTrue(urls[1].endswith("/repos/o/r/git/refs/tags/t"))


# ---------------------------------------------------------------------------
# main: 세 플랫폼을 각각 시도하고 결과를 meta 에 남긴다
# ---------------------------------------------------------------------------
class SnsExpansionMainTests(unittest.TestCase):
    ENV = {"IG_UMSPORTS_USER_ID": "17841468862744233",
           "IG_UMSPORTS_ACCESS_TOKEN": "page-token",
           "THREADS_USER_ID": "12345",
           "THREADS_ACCESS_TOKEN": "threads-token"}

    def _run(self, workdir, extra_env=None):
        out = os.path.join(workdir, "short.mp4")
        state = os.path.join(workdir, "recent_quotes.txt")
        env = dict(self.ENV) if extra_env is None else dict(extra_env)
        with mock.patch.object(make_short, "render", side_effect=fake_render), \
                mock.patch.object(make_short, "upload_video",
                                  return_value=("https://youtu.be/abc",
                                                {"status": {"privacyStatus": "public"}})), \
                mock.patch.dict(os.environ, env, clear=True):
            code, output = run_capture(["--upload", "--reels", "--fb-reels", "--threads",
                                        "--quote-id", "hugo-night", "--out", out,
                                        "--no-bgm", "--quote-state", state])
        return code, output, out

    def test_each_platform_is_published_and_recorded_in_meta(self):
        with tempfile.TemporaryDirectory() as workdir:
            with mock.patch.object(make_short, "upload_reel", return_value="ig-1") as ig, \
                    mock.patch.object(make_short, "upload_facebook_reel",
                                      return_value="fb-1") as fb, \
                    mock.patch.object(make_short, "upload_threads_video",
                                      return_value="th-1") as th:
                code, output, out = self._run(workdir)
            self.assertEqual(code, 0)
            self.assertIn("[Upload] https://youtu.be/abc", output)
            self.assertEqual(ig.call_count, 1)
            self.assertEqual(fb.call_count, 1)
            self.assertEqual(th.call_count, 1)
            with open(os.path.splitext(out)[0] + ".json", encoding="utf-8") as handle:
                meta = json.load(handle)
            self.assertEqual(meta["reels"]["id"], "ig-1")
            self.assertEqual(meta["fb_reels"]["id"], "fb-1")
            self.assertEqual(meta["threads"]["id"], "th-1")

    def test_one_platform_failing_does_not_stop_the_others(self):
        with tempfile.TemporaryDirectory() as workdir:
            with mock.patch.object(make_short, "upload_reel", return_value="ig-1"), \
                    mock.patch.object(make_short, "upload_facebook_reel",
                                      side_effect=RuntimeError("(10) Application does not have permission")) as fb, \
                    mock.patch.object(make_short, "upload_threads_video",
                                      return_value="th-1") as th:
                code, output, out = self._run(workdir)
            self.assertEqual(code, 0)
            self.assertIn("[Upload] https://youtu.be/abc", output)
            self.assertIn("[Facebook Reels] 실패: (10)", output)
            self.assertEqual(fb.call_count, 1)
            self.assertEqual(th.call_count, 1)
            with open(os.path.splitext(out)[0] + ".json", encoding="utf-8") as handle:
                meta = json.load(handle)
            self.assertIn("error", meta["fb_reels"])
            self.assertEqual(meta["reels"]["id"], "ig-1")
            self.assertEqual(meta["threads"]["id"], "th-1")

    def test_threads_is_skipped_without_a_token(self):
        env = {k: v for k, v in self.ENV.items() if not k.startswith("THREADS_")}
        with tempfile.TemporaryDirectory() as workdir:
            with mock.patch.object(make_short, "upload_reel", return_value="ig-1"), \
                    mock.patch.object(make_short, "upload_facebook_reel", return_value="fb-1"), \
                    mock.patch.object(make_short, "upload_threads_video",
                                      side_effect=AssertionError("must not call")):
                code, output, out = self._run(workdir, env)
            self.assertEqual(code, 0)
            self.assertIn("[Threads] Skip (no token)", output)
            with open(os.path.splitext(out)[0] + ".json", encoding="utf-8") as handle:
                meta = json.load(handle)
            self.assertEqual(meta["threads"], {"skipped": "no token"})

class ReferenceLayoutTests(unittest.TestCase):
    """2026-12-15 레퍼런스 구도 — 위아래 검정 여백 + 가운데 사진 박스 + 검정 자막 박스."""
    # 2026-12-16 — 6컷(cuts): ①상황 ②왜 ③무엇을 ④어떻게 ⑤오늘 ⑥내일.
    PAYLOAD = {
        "topic": "의자에서 일어날 때 무릎 소리",
        "hook": ["일어날 때 무릎", "10초로 풀기"],
        "cuts": [
            ["일어나면 무릎에서", "뚝 소리가 나요."],
            ["허벅지 앞이 짧아져서", "무릎이 눌려요."],
            ["무릎 꿇고 앉아서", "엉덩이를 밀어요."],
            ["그 자세로 10초만", "가슴을 펴 봐요."],
            ["일어나기 전에 한 번", "이 동작 해 봐요."],
            ["내일은 발목에서 봐요."],
        ],
        "title": "일어날 때 무릎 소리, 10초로 풀기",
        "mood": "warm_piano",
        "keywords": ["무릎", "스트레칭"],
        "queries": ["close up knee sitting chair", "athlete gym stretching",
                    "person kneeling stretch floor", "person hips stretch gym",
                    "person standing up chair", "athlete stretching morning"],
    }

    def _script(self):
        quote, problems = make_short.practical_from_payload(self.PAYLOAD)
        self.assertEqual(problems, [])
        return make_short.quote_script(quote)

    def test_b_script_is_six_cuts_around_thirty_seconds(self):
        script = self._script()
        self.assertEqual(script["beats"],
                         ["intro", "body_1", "body_2", "body_3", "body_4", "kill"])
        weights = make_short.beat_weights(script["beats"], "B")
        self.assertTrue(26 <= sum(weights) <= 30, weights)
        self.assertNotIn("linger", script["beats"])      # 여운 컷 없이 ⑥이 맺는다

    def test_six_cut_layers_show_the_situation_then_the_action_then_tomorrow(self):
        script = self._script()
        layers = make_short.act_layers(script)
        self.assertEqual([layer["name"] for layer in layers],
                         ["intro", "body_1", "body_2", "body_3", "body_4", "kill"])
        # ①상황은 두 줄 — 12-15 '계단' 편처럼 문장이 잘리지 않는다.
        self.assertEqual(layers[0]["lines"], self.PAYLOAD["cuts"][0])
        self.assertNotIn("eyebrow", layers[0])       # 인물 소개·UM SPORTS 휘호 없음
        for layer in layers[:-1]:
            self.assertTrue(layer.get("box"))        # 검정 네모 위 자막
            self.assertEqual(len(layer["lines"]), 2)  # ①~⑤는 두 줄
        self.assertEqual(layers[-1]["lines"], self.PAYLOAD["cuts"][5])
        self.assertEqual(layers[-1].get("sub"), "— 유엠스포츠")   # ⑥ 맺음

    def test_every_subtitle_line_fits_the_short_line_rule(self):
        script = self._script()
        for layer in make_short.act_layers(script):
            for line in layer["lines"]:
                limit = (make_short.B_KILL_LINE_CHARS if layer["name"] == "kill"
                         else make_short.B_STORY_LINE_CHARS)
                self.assertLessEqual(len(line), limit, line)
                self.assertGreaterEqual(len(line), make_short.B_MIN_LINE_CHARS, line)

    def test_photo_box_sits_between_black_bands(self):
        left, top, width, height = make_short.photo_box_rect()
        self.assertEqual((left, width), (0, 1080))
        self.assertEqual(top % 2, 0)
        self.assertEqual(height % 2, 0)
        self.assertAlmostEqual(top / 1920, make_short.PHOTO_BOX_TOP, places=2)
        self.assertAlmostEqual(height / 1920, make_short.PHOTO_BOX_HEIGHT, places=2)
        self.assertLess(top + height, 1920)

    def test_subtitle_box_paints_a_dark_rectangle_behind_the_text(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as workdir:
            path = os.path.join(workdir, "box.png")
            make_short.render_overlay(
                {"lines": ["무릎이 한결 부드러워져요."], "center": 0.50,
                 "box": True, "max_size": 64, "min_size": 40}, path)
            image = Image.open(path).convert("RGBA")
            width, height = image.size
            middle = image.getpixel((width // 2, int(height * 0.5)))
            corner = image.getpixel((10, 10))
        self.assertGreater(middle[3], 0)             # 박스가 있다
        self.assertLess(sum(middle[:3]), 120)        # 거의 검정
        self.assertEqual(corner[3], 0)               # 위 검정 여백은 투명(영상이 검정)

    def test_empty_venue_photos_are_not_used(self):
        empty = {"url": "https://img/a.jpg", "alt": "View of empty stadium seats",
                 "credit": "사진: Pexels / X", "tags": "athlete"}
        self.assertTrue(make_short._is_empty_venue(empty))
        filled = {"url": "https://img/b.jpg", "alt": "Athletes training on stadium track",
                  "credit": "사진: Pexels / X", "tags": "athlete"}
        self.assertFalse(make_short._is_empty_venue(filled))

    def test_empty_venue_queries_are_replaced(self):
        cleaned = make_short.sanitize_queries(["empty stadium dawn", "athlete training"])
        self.assertEqual(cleaned, ["athlete training"])
        self.assertEqual(make_short.sanitize_queries(["empty bleachers"]),
                         [make_short.ACT_FALLBACK_QUERIES[0]])


# ---------------------------------------------------------------------------
# Q 형식 — 2026-12-16 오전 08:30 「한 문장 + 한 동작」(문장은 풀에서 고르기만 한다)
# ---------------------------------------------------------------------------
Q_PAYLOAD = {
    "quote_id": "ko-son-bloody-effort",
    "author": "손흥민",
    "lines": ["훈련을 정말 많이 했다.", "피나는 노력일 뿐."],
    "action": "오늘 1세트 더 해요.",
    "title": "손흥민이 100골을 만든 방법",
    "mood": "quiet_grit",
    "keywords": ["훈련", "노력"],
    "queries": ["soccer player shooting training", "soccer player running training evening"],
}


class ShortQuoteFormatTests(unittest.TestCase):
    """Q 형식: 13.5초 두 컷 — 명언(intro) + 오늘의 동작(brand). 상단 제목 없음."""

    def _quote(self, **overrides):
        return make_short.lean_quote_from_payload(dict(Q_PAYLOAD, **overrides))

    def _script(self):
        quote, problems = self._quote()
        self.assertEqual(problems, [], problems)
        return make_short.lean_quote_script(quote)

    def test_payload_becomes_a_two_cut_script(self):
        script = self._script()
        self.assertEqual(script["format"], "Q")
        self.assertEqual(script["beats"], ["intro", "brand"])
        weights = make_short.beat_weights(script["beats"], "Q")
        self.assertTrue(13 <= sum(weights) <= 15, weights)

    def test_layers_show_the_quote_and_todays_action(self):
        script = self._script()
        layers = make_short.act_layers(script)
        self.assertEqual([layer["name"] for layer in layers], ["intro", "brand"])
        self.assertEqual(layers[0]["lines"], Q_PAYLOAD["lines"])
        self.assertEqual(layers[0]["sub"], "— 손흥민")
        self.assertFalse(layers[0].get("box"))        # 검정 네모 없이 그라데이션 위 글씨
        # ②컷은 '오늘의 동작' — 브랜드 맺음 문구가 아니라 손에 잡히는 동작 한 줄이다.
        self.assertEqual(layers[1]["lines"], [Q_PAYLOAD["action"]])
        self.assertEqual(layers[1]["sub"], "— 유엠스포츠")

    def test_the_top_title_is_gone(self):
        """12-16 '쏘지 않으면 아무것도 없다' / '던지지 않은 슛은…' 사고 — 상단 제목을 없앴다."""
        script = self._script()
        self.assertIsNone(make_short.pinned_title_layer(script, total=13.5))
        self.assertEqual(make_short.top_title_lines(script), [])

    def test_quote_text_sits_just_below_the_centre(self):
        script = self._script()
        for layer in make_short.act_layers(script):
            self.assertGreaterEqual(layer["center"], 0.55)
            self.assertLessEqual(layer["center"], 0.65)

    def test_the_model_cannot_change_a_pool_sentence(self):
        _quote, problems = self._quote(lines=["훈련을 정말 많이 했다!", "피나는 노력일 뿐."])
        self.assertTrue(any("풀과 다릅니다" in problem for problem in problems), problems)

    def test_an_unknown_quote_id_is_refused(self):
        _quote, problems = self._quote(quote_id="made-up-quote")
        self.assertTrue(any("풀에 없습니다" in problem for problem in problems), problems)

    def test_a_pool_line_longer_than_sixteen_chars_is_refused(self):
        """풀에 잘못 들어간 긴 줄도 화면 규격(한 줄 16자)에서 걸린다."""
        row = {"id": "test-long", "author": "테스트",
               "lines": ["이 줄은 열여섯 자를 넘는 아주 긴 문장입니다", "둘째 줄."],
               "action": "오늘 3세트 해요.", "title": "긴 줄 점검",
               "queries": ["a b c", "d e f"]}
        with mock.patch.object(make_short, "load_quote_pool", return_value=[row]):
            _quote, problems = make_short.lean_quote_from_payload(
                {"quote_id": "test-long", "lines": row["lines"],
                 "action": row["action"], "title": row["title"],
                 "queries": row["queries"]})
        self.assertTrue(any("16자" in problem for problem in problems), problems)

    def test_the_action_needs_a_number(self):
        _quote, problems = self._quote(action="오늘 세트 더 해요.")
        self.assertTrue(any("숫자가 없습니다" in problem for problem in problems), problems)
        _quote, problems = self._quote(action="오늘 1세트 더 해요. 그리고 내일도 또 해요.")
        self.assertTrue(any("오늘의 동작이" in problem for problem in problems), problems)

    def test_two_queries_are_required_and_empty_venues_are_refused(self):
        _quote, problems = self._quote(queries=["a b c", "d e f", "g h i"])
        self.assertTrue(any("queries 는 2개" in problem for problem in problems), problems)
        _quote, problems = self._quote(queries=["basketball player shooting court",
                                                "empty stadium seats"])
        self.assertTrue(any("빈 경기장" in problem for problem in problems), problems)

    def test_banned_words_are_refused(self):
        _quote, problems = self._quote(title="무릎 교정이 되는 법")
        self.assertTrue(any("교정" in problem for problem in problems), problems)

    def test_the_title_is_not_the_quote_repeated(self):
        _quote, problems = self._quote(title="훈련을 정말 많이 했다. 피나는 노력일 뿐.")
        self.assertTrue(any("되풀이" in problem for problem in problems), problems)

    def test_the_brand_sign_off_moves_to_the_caption(self):
        """화면 ②컷은 오늘의 동작 — 정해 둔 브랜드 맺음 문구는 설명란에 남는다."""
        quote, problems = self._quote(brand="오늘 하루를 채워라.")
        self.assertEqual(problems, [])
        self.assertNotIn("brand", quote)
        script = make_short.lean_quote_script(quote)
        self.assertEqual(script["brand_lines"], [Q_PAYLOAD["action"]])
        self.assertEqual(script["signoff_lines"], [make_short.brand_signoff_for()])
        self.assertIn(make_short.brand_signoff_for(), make_short.build_caption(script))

    def test_every_pool_quote_passes_the_short_quote_checks(self):
        self.assertGreaterEqual(len(make_short.LEAN_QUOTES), 4)
        for row in make_short.LEAN_QUOTES:
            self.assertEqual(make_short.lean_quote_check(row), [], row["id"])
            script = make_short.lean_quote_script(row)
            self.assertEqual(make_short.script_banned_words(script), [], row["id"])
            self.assertEqual(len(script["lines"]), 2, row["id"])
            self.assertEqual(script["beats"], ["intro", "brand"], row["id"])
            self.assertTrue(script["author"], row["id"])
            self.assertTrue(script["brand_lines"], row["id"])       # 오늘의 동작
            self.assertRegex(script["brand_lines"][0], r"\d", row["id"])

    def test_a_failed_call_falls_back_to_a_short_quote_not_to_practical(self):
        with tempfile.TemporaryDirectory() as workdir:
            state = os.path.join(workdir, "recent_quotes.txt")
            args = make_short.build_parser().parse_args(
                ["--dry-run", "--slot", "morning", "--format", "Q",
                 "--quote-state", state])
            with mock.patch.object(make_short, "generate_lean_quote_with_claude",
                                   return_value=None):
                script = make_short._chosen_script(args, slot=("morning", "오전", "08:30"))
        self.assertEqual(script["format"], "Q")
        self.assertTrue(script["brand_lines"])
        self.assertRegex(script["brand_lines"][0], r"\d")

    def test_caption_is_quote_action_and_brand_with_no_medical_disclaimer(self):
        script = self._script()
        caption = make_short.build_caption(script)
        self.assertIn("훈련을 정말 많이 했다. 피나는 노력일 뿐.", caption)
        self.assertIn("— 손흥민", caption)
        self.assertIn(Q_PAYLOAD["action"] + " — 유엠스포츠", caption)
        self.assertIn(make_short.brand_signoff_for(), caption)
        self.assertNotIn(make_short.DISCLAIMER, caption)
        self.assertNotIn(make_short.DISCLAIMER, make_short.build_description(script))

    def test_dry_run_for_the_morning_prints_the_short_quote(self):
        env = {"ANTHROPIC_API_KEY": "test-key", "SHORTS_FORMAT": "Q"}
        with mock.patch.object(make_short, "generate_lean_quote_with_claude",
                               return_value=make_short.LEAN_QUOTES[0]):
            code, output = run_capture(["--upload", "--dry-run", "--slot", "morning",
                                        "--format", "Q"], env=env)
        self.assertEqual(code, 0)
        payload = json.loads(output[output.index("{"):])
        self.assertEqual(payload["format"], "Q")
        self.assertEqual(len(payload["lines"]), 2)
        self.assertEqual(payload["brand"], [make_short.LEAN_QUOTES[0]["action"]])
        self.assertEqual(payload["hook"], [])          # 상단 제목 없음(2026-12-16)
        self.assertIn("[Format] Q 형식", output)

    def test_the_short_quote_is_full_frame_without_the_black_bands(self):
        with mock.patch.object(make_short.subprocess, "run") as run:
            make_short.render_backdrop("photo.jpg", 8.0, "clip.mp4",
                                       gradient="gradient.png", full_frame=True)
        command = run.call_args.args[0]
        graph = command[command.index("-filter_complex") + 1]
        self.assertIn("s=1080x1920", graph)
        self.assertNotIn("pad=", graph)           # 위아래 검정 여백 없이 화면을 가득 채운다
        self.assertIn("overlay=0:0", graph)       # 하단 그라데이션은 그대로 얹는다

    def test_the_prompt_asks_to_pick_from_the_pool_not_to_translate(self):
        prompt = make_short.CLAUDE_LEAN_SYSTEM_PROMPT
        for word in ("[문장 풀]", "quote_id", "번역하지 않는다", "오늘의 동작",
                     "lines", "queries", "유엠스포츠", "상단 제목도 없다"):
            self.assertIn(word, prompt)
        self.assertNotIn("32자", prompt)            # 32자 압축 규칙은 폐지
        for word in ("'치료'", "'균형'", "'기어'"):
            self.assertIn(word, prompt)
        # 프롬프트에는 실제 풀이 붙는다(모델이 고를 수 있게).
        user_prompt = make_short.lean_user_prompt([])
        self.assertIn("ko-son-bloody-effort", user_prompt)
        self.assertIn("훈련을 정말 많이 했다.", user_prompt)


if __name__ == "__main__":
    unittest.main()
