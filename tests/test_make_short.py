"""Unit tests for make_short.py (no network, no ffmpeg, no upload).

Run from the repository root:
    python3 -m unittest discover -s tests -v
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

SCREEN = "나는 인생에서 계속, 계속, 또 계속 실패했다. 그래서 내가 성공한 것이다."
SCRIPT = {
    "id": "jordan-failure",
    "quote": "나는 커리어에서 9,000개가 넘는 슛을 놓쳤다. " + SCREEN,
    "screen": SCREEN,
    "author": "마이클 조던",
    "author_en": "Michael Jordan",
    "role": "농구 · NBA 6회 우승",
    "original": "I've failed over and over and over again in my life.",
    "context": "나이키 'Failure' 광고(1997)에서 자신의 실패 기록을 직접 읊은 문장.",
    "title": "계속 실패했기에 성공했다",
    "linger": "실패는 끝이 아니라 기록이다",
    "keywords": ["실패", "끈기", "도전"],
    "tags": ["실패", "끈기", "운동명언", "유엠스포츠"],
    "act_queries": ["basketball arena", "basketball training",
                    "basketball game dunk", "basketball court night"],
}


def script_file(workdir, data=None):
    path = os.path.join(workdir, "script.json")
    payload = dict(SCRIPT)
    if data:
        payload.update(data)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False)
    return path


def fake_render(script, post, out_path, workdir_, **kwargs):
    with open(out_path, "wb") as handle:
        handle.write(b"video")
    return out_path


def run_capture(argv):
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        code = make_short.main(argv)
    return code, buffer.getvalue()


def flat(text):
    return re.sub(r"\s+", " ", str(text or "")).strip()


# ---------------------------------------------------------------------------
# 명언 풀: 지어낸 문구가 없고, 화면 문구는 번역문에서 그대로 잘라 온 부분이다
# ---------------------------------------------------------------------------
class QuotePoolTests(unittest.TestCase):
    def test_pool_has_twenty_or_more_quotes_with_attribution(self):
        self.assertGreaterEqual(len(make_short.QUOTES), 20)
        ids = [quote["id"] for quote in make_short.QUOTES]
        self.assertEqual(len(ids), len(set(ids)), "명언 id가 겹칩니다")
        for quote in make_short.QUOTES:
            for field in ("id", "author", "role", "ko", "screen", "context",
                          "category", "title", "linger"):
                self.assertTrue(str(quote.get(field) or "").strip(),
                                "%s 에 %s 가 비었습니다" % (quote.get("id"), field))
            self.assertTrue(quote.get("themes"), quote["id"])

    def test_screen_is_cut_from_the_translation_not_rewritten(self):
        """화면 문구는 번역문의 연속된 부분이어야 한다(창작·왜곡 금지)."""
        for quote in make_short.QUOTES:
            self.assertIn(flat(quote["screen"]), flat(quote["ko"]),
                          "%s: 화면 문구가 번역문에 없습니다" % quote["id"])

    def test_every_quote_fills_both_of_the_two_text_cuts(self):
        for quote in make_short.QUOTES:
            part1, part2 = make_short.split_display(quote["screen"])
            self.assertTrue(part1, quote["id"])
            self.assertTrue(part2, "%s: 승·전 두 컷에 나눌 문구가 모자랍니다" % quote["id"])
            self.assertLessEqual(len(part1), make_short.MAX_PART_LINES, quote["id"])
            self.assertLessEqual(len(part2), make_short.MAX_PART_LINES, quote["id"])

    def test_quote_lines_are_short_enough_for_the_frame(self):
        for quote in make_short.QUOTES:
            for line in make_short.split_display(quote["screen"])[0] + \
                    make_short.split_display(quote["screen"])[1]:
                self.assertLessEqual(len(line), make_short.MAX_LINE_CHARS,
                                     "%s: '%s'" % (quote["id"], line))

    def test_every_category_has_four_act_queries(self):
        for quote in make_short.QUOTES:
            self.assertIn(quote["category"], make_short.ACT_QUERIES, quote["id"])
        for category, queries in make_short.ACT_QUERIES.items():
            self.assertEqual(len(queries), len(make_short.ACTS), category)
            for query in queries:
                self.assertTrue(query.strip(), category)
        self.assertEqual(len(make_short.ACT_FALLBACK_QUERIES), len(make_short.ACTS))

    def test_quote_themes_are_known_to_the_post_matcher(self):
        for quote in make_short.QUOTES:
            for theme in quote["themes"]:
                self.assertIn(theme, make_short.THEME_KEYWORDS,
                              "%s: %s" % (quote["id"], theme))

    def test_no_quote_claims_an_unknown_author_or_empty_context(self):
        for quote in make_short.QUOTES:
            self.assertNotIn(quote["author"], ("", "작자 미상", "익명"))
            self.assertGreater(len(quote["context"]), 8, quote["id"])


class QuoteSelectionTests(unittest.TestCase):
    def test_same_day_returns_the_same_quote(self):
        day = make_short.datetime.date(2026, 12, 8)
        first = make_short.quote_for(day=day)
        second = make_short.quote_for(day=day)
        self.assertEqual(first["id"], second["id"])

    def test_next_day_rotates_to_another_quote(self):
        day = make_short.datetime.date(2026, 12, 8)
        self.assertNotEqual(make_short.quote_for(day=day)["id"],
                            make_short.quote_for(day=day + make_short.datetime.timedelta(days=1))["id"])

    def test_recent_quotes_are_skipped(self):
        day = make_short.datetime.date(2026, 12, 8)
        recent = [quote["id"] for quote in make_short.QUOTES[:5]]
        picked = make_short.quote_for(day=day, recent=recent)
        self.assertNotIn(picked["id"], recent)

    def test_quote_matching_the_post_theme_comes_first(self):
        day = make_short.datetime.date(2026, 12, 8)
        post = {"title": "달리다 포기하고 싶을 때", "html": "<p>실패와 좌절, 그리고 꾸준함</p>"}
        picked = make_short.quote_for(day=day, post=post)
        self.assertTrue({"failure", "perseverance"} & set(picked["themes"]), picked["id"])

    def test_returns_something_even_when_everything_is_recent(self):
        day = make_short.datetime.date(2026, 12, 8)
        recent = [quote["id"] for quote in make_short.QUOTES]
        self.assertIsNotNone(make_short.quote_for(day=day, recent=recent))

    def test_post_themes_reads_the_title_and_body(self):
        themes = make_short.post_themes({"title": "러닝 회복 루틴",
                                         "html": "<p>부상과 통증을 견디는 습관</p>"})
        self.assertTrue({"endurance", "resilience", "habit", "discipline"} & themes)

    def test_post_without_text_has_no_themes(self):
        self.assertEqual(make_short.post_themes({}), set())
        self.assertEqual(make_short.post_themes(None), set())


class DisplayTests(unittest.TestCase):
    def test_wrap_lines_keeps_every_word_and_respects_the_width(self):
        text = "일이 어려워서 우리가 시작하지 못하는 것이 아니다. 시작하지 않아서 그 일이 어려워지는 것이다."
        lines = make_short.wrap_lines(text)
        self.assertEqual(flat(" ".join(lines)), flat(text))
        for line in lines:
            self.assertLessEqual(len(line), make_short.MAX_LINE_CHARS)

    def test_wrap_lines_does_not_leave_a_dangling_tail(self):
        lines = make_short.wrap_lines("그래서 내가 결국 성공한 것이다.")
        self.assertEqual([flat(line) for line in lines], ["그래서 내가 결국", "성공한 것이다."])
        self.assertEqual(flat(" ".join(lines)), "그래서 내가 결국 성공한 것이다.")

    def test_split_display_prefers_a_sentence_boundary(self):
        part1, part2 = make_short.split_display(
            "누구나 무언가에 실패한다. 하지만 시도하지 않는 것은 받아들일 수 없다.")
        self.assertEqual([flat(line) for line in part1], ["누구나 무언가에 실패한다."])
        self.assertEqual(flat(" ".join(part2)),
                         "하지만 시도하지 않는 것은 받아들일 수 없다.")

    def test_split_display_uses_a_comma_when_there_is_one_sentence(self):
        part1, part2 = make_short.split_display(
            "삶이 짧은 것이 아니라, 우리가 그것을 많이 흘려보내는 것이다.")
        self.assertTrue(flat(" ".join(part1)).endswith("아니라,"))
        self.assertTrue(flat(" ".join(part2)).startswith("우리가"))

    def test_split_display_caps_too_many_lines_with_an_ellipsis(self):
        long_text = "가나다라 마바사아 자차카타 파하가나 다라마바 사아자차 카타파하 " * 3
        part1, part2 = make_short.split_display(long_text)
        self.assertLessEqual(len(part1) + len(part2), make_short.MAX_PART_LINES * 2)
        self.assertTrue((part1 + part2)[-1].endswith("…"))

    def test_split_display_keeps_a_short_screen_in_one_part(self):
        part1, part2 = make_short.split_display("인간은 한계가 없다")
        self.assertEqual(part1, ["인간은 한계가 없다"])
        self.assertEqual(part2, [])


class ScriptTests(unittest.TestCase):
    def test_quote_script_carries_the_attribution_and_acts(self):
        quote = make_short.find_quote("jordan-failure")
        script = make_short.quote_script(quote)
        self.assertEqual(script["author"], "마이클 조던")
        self.assertEqual(len(script["act_queries"]), 4)
        self.assertEqual(script["quote_lines"], script["part1_lines"] + script["part2_lines"])
        self.assertEqual(script["photo_queries"], script["act_queries"])

    def test_unknown_quote_id_stops_with_a_clear_message(self):
        with self.assertRaises(SystemExit):
            make_short.find_quote("no-such-quote")

    def test_youtube_title_is_the_core_line_and_the_author(self):
        self.assertEqual(make_short.youtube_title(SCRIPT), "계속 실패했기에 성공했다 — 마이클 조던")
        self.assertEqual(len(make_short.youtube_title({"title": "가" * 200})), 95)

    def test_load_script_splits_the_screen_into_two_cuts(self):
        with tempfile.TemporaryDirectory() as workdir:
            path = script_file(workdir, {"part1_lines": None, "part2_lines": None})
            script = make_short.load_script(path)
        self.assertTrue(script["part1_lines"])
        self.assertTrue(script["part2_lines"])
        self.assertEqual(script["quote_lines"], script["part1_lines"] + script["part2_lines"])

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

    def test_fit_font_size_with_a_measure_scales_by_width(self):
        measure = lambda text, size: len(text) * size
        self.assertEqual(make_short.fit_font_size(["가" * 10], measure=measure),
                         make_short.MAX_FONT_SIZE)
        self.assertEqual(make_short.fit_font_size(["가" * 40], measure=measure),
                         make_short.MIN_FONT_SIZE)

    def _ink(self, path):
        from PIL import Image

        image = Image.open(path)
        box = image.split()[3].getbbox()
        return image, box

    def test_overlay_is_a_full_frame_with_ink_around_the_requested_centre(self):
        with tempfile.TemporaryDirectory() as workdir:
            path = os.path.join(workdir, "t.png")
            make_short.render_overlay({"lines": ["마이클 조던"], "center": 0.47}, path)
            image, box = self._ink(path)
        self.assertEqual(image.size, (make_short.WIDTH, make_short.HEIGHT))
        middle = (box[1] + box[3]) / 2
        self.assertAlmostEqual(middle / make_short.HEIGHT, 0.47, delta=0.05)

    def test_overlay_rows_do_not_overlap(self):
        """SPORTS QUOTE 와 이름이 겹쳐 그려지면 안 된다(2026-12-08 실제 확인)."""
        import numpy as np
        from PIL import Image

        layer = {"lines": ["마이클 조던"], "eyebrow": "SPORTS QUOTE",
                 "sub": "농구 · NBA 6회 우승", "center": 0.47,
                 "max_size": 88, "min_size": 56}
        with tempfile.TemporaryDirectory() as workdir:
            path = os.path.join(workdir, "t.png")
            make_short.render_overlay(layer, path)
            alpha = np.array(Image.open(path).split()[3])
        rows = np.where(alpha.max(axis=1) > 40)[0]
        # 이어지지 않은 띠(자막 줄)가 셋, 각 띠 사이에 빈 줄이 있어야 한다.
        bands, start, previous = 0, None, None
        for row in rows:
            if previous is None or row - previous > 3:
                bands += 1
            previous = row
        self.assertEqual(bands, 3)

    def test_overlay_draws_the_brand_mark_only_when_asked(self):
        import numpy as np
        from PIL import Image

        def ink_rows(image):
            alpha = np.array(image.split()[3])
            return np.where(alpha.max(axis=1) > 40)[0]

        with tempfile.TemporaryDirectory() as workdir:
            plain = os.path.join(workdir, "plain.png")
            brand = os.path.join(workdir, "brand.png")
            make_short.render_overlay({"lines": ["실패는 끝이 아니라 기록이다"],
                                       "center": 0.70}, plain)
            make_short.render_overlay({"lines": ["실패는 끝이 아니라 기록이다"],
                                       "brand": "@umsportskorea", "center": 0.70}, brand)
            plain_rows = ink_rows(Image.open(plain))
            brand_rows = ink_rows(Image.open(brand))
        # 브랜드 핸들은 문구 블록 아래에 한 줄 더 내려가야 한다.
        self.assertGreater(brand_rows.max(), plain_rows.max() + 20)
        # 문구만 있는 자막에는 그 아래 줄이 없다.
        self.assertLess(plain_rows.max(), make_short.HEIGHT * 0.80)

    def test_overlay_needs_some_text(self):
        with tempfile.TemporaryDirectory() as workdir:
            with self.assertRaises(ValueError):
                make_short.render_overlay({}, os.path.join(workdir, "x.png"))

    def test_act_layers_cover_the_four_cuts_in_order(self):
        script = make_short.quote_script(make_short.find_quote("jordan-failure"))
        layers = make_short.act_layers(script)
        self.assertEqual([layer["name"] for layer in layers],
                         ["gi", "seung", "jeon", "gyeol"])
        self.assertEqual([(layer["start"], layer["end"]) for layer in layers],
                         [(0.0, 5.0), (5.0, 11.0), (11.0, 17.0), (17.0, 22.0)])
        for layer in layers:
            self.assertLess(layer["fade_in_at"], layer["end"])
            self.assertLess(layer["fade_out_at"], layer["end"])
            self.assertGreater(layer["fade_out_at"], layer["start"])

    def test_gi_layer_introduces_the_person_and_gyeol_layer_signs_the_brand(self):
        script = make_short.quote_script(make_short.find_quote("jordan-failure"))
        layers = {layer["name"]: layer for layer in make_short.act_layers(script)}
        self.assertEqual(layers["gi"]["eyebrow"], "SPORTS QUOTE")
        self.assertEqual(layers["gi"]["lines"], ["마이클 조던"])
        self.assertIn("농구", layers["gi"]["sub"])
        self.assertEqual(layers["seung"]["lines"], script["part1_lines"])
        self.assertEqual(layers["jeon"]["lines"], script["part2_lines"])
        self.assertEqual(layers["jeon"]["sub"], "— 마이클 조던")
        self.assertEqual(layers["gyeol"]["brand"], make_short.BRAND_HANDLE)
        self.assertEqual(layers["gyeol"]["lines"], [script["linger"]])

    def test_render_text_layers_writes_one_png_per_cut(self):
        script = make_short.quote_script(make_short.find_quote("jordan-failure"))
        with tempfile.TemporaryDirectory() as workdir:
            layers = make_short.render_text_layers(script, workdir)
            paths = [layer["path"] for layer in layers]
            self.assertEqual(len(paths), 4)
            for path in paths:
                self.assertTrue(os.path.isfile(path))
                self.assertTrue(os.path.basename(path).startswith("text_"))


# ---------------------------------------------------------------------------
# 컷 길이 계산
# ---------------------------------------------------------------------------
class FrameMathTests(unittest.TestCase):
    def test_act_seconds_add_up_to_the_whole_video(self):
        self.assertEqual(sum(make_short.act_seconds(22)), 22)
        self.assertEqual(make_short.act_seconds(22), (5.0, 6.0, 6.0, 5.0))
        self.assertEqual(sum(make_short.act_seconds(30)), 30)

    def test_act_windows_are_contiguous(self):
        windows = make_short.act_windows(22)
        self.assertEqual(windows, [(0.0, 5.0), (5.0, 11.0), (11.0, 17.0), (17.0, 22.0)])
        for (_, end), (start, _) in zip(windows, windows[1:]):
            self.assertEqual(end, start)

    def test_clip_durations_plus_crossfades_cover_the_video(self):
        seconds = make_short.act_seconds(22)
        durations = make_short.clip_durations(seconds)
        total = sum(durations) - make_short.ACT_GAP * (len(durations) - 1)
        self.assertAlmostEqual(total, 22.0, places=3)
        self.assertEqual(durations, [5.5, 6.5, 6.5, 5.0])

    def test_clip_offsets_account_for_the_overlap(self):
        durations = make_short.clip_durations(make_short.act_seconds(22))
        offsets = make_short.clip_offsets(durations)
        self.assertEqual(offsets[0], 0.0)
        self.assertAlmostEqual(offsets[1], 5.0, places=3)
        self.assertAlmostEqual(offsets[2], 11.0, places=3)
        self.assertAlmostEqual(offsets[3], 17.0, places=3)


# ---------------------------------------------------------------------------
# 설명란
# ---------------------------------------------------------------------------
class CaptionTests(unittest.TestCase):
    def test_caption_carries_the_real_quote_author_and_background(self):
        script = dict(SCRIPT, images=[{"credit": "사진: Pexels / Jane"}])
        text = make_short.build_caption(script)
        self.assertIn(SCREEN, text)
        self.assertIn("— 마이클 조던 (Michael Jordan) · 농구 · NBA 6회 우승", text)
        self.assertIn("나이키 'Failure' 광고", text)
        self.assertIn("핵심 키워드: 실패 · 끈기 · 도전", text)
        self.assertIn("#실패 #끈기 #운동명언 #유엠스포츠", text)
        self.assertIn("사진: Pexels / Jane", text)

    def test_pure_motivation_caption_has_no_workout_answer_block(self):
        text = make_short.build_caption(SCRIPT)
        self.assertNotIn("🎯", text)
        self.assertNotIn("자세·동작 이름", text)
        self.assertNotIn(make_short.DISCLAIMER, text)

    def test_workout_caption_keeps_the_answer_block_and_disclaimer(self):
        script = dict(SCRIPT, answer="스쿼트할 때 발목이 아프다면 배측굴곡 부족입니다.",
                      pose="월 앤클 스트레치(Wall Ankle Stretch)",
                      muscles="전경골근(Tibialis Anterior)")
        text = make_short.build_caption(script)
        self.assertTrue(text.startswith("🎯 핵심 답: 스쿼트할 때"))
        self.assertIn("\n🏃 자세·동작 이름: 월 앤클 스트레치(Wall Ankle Stretch)", text)
        self.assertIn("\n💪 관련 근육·부위: 전경골근(Tibialis Anterior)", text)
        self.assertIn(make_short.DISCLAIMER, text)
        self.assertLess(text.index("🎯 핵심 답"), text.index("나는 커리어에서"))

    def test_caption_has_no_link_or_subscribe_bait(self):
        text = make_short.build_caption(SCRIPT)
        self.assertNotIn("https://", text)
        self.assertNotIn("구독", text)

    def test_caption_lists_each_photo_credit_once(self):
        text = make_short.build_caption(dict(SCRIPT, images=[
            {"credit": "사진: Pexels / A"}, {"credit": "사진: Pexels / A"}]))
        self.assertEqual(text.count("사진: Pexels / A"), 1)

    def test_reels_caption_puts_the_title_first_and_clips_to_the_limit(self):
        caption = make_short.reels_caption("계속 실패했기에 성공했다", "요약\n\n#실패")
        self.assertTrue(caption.startswith("계속 실패했기에 성공했다\n\n"))
        long = make_short.reels_caption("제목", "가" * 3000)
        self.assertEqual(len(long), make_short.IG_CAPTION_LIMIT)
        self.assertTrue(long.endswith("…"))


# ---------------------------------------------------------------------------
# 사진 고르기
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

    def test_prepare_act_photos_fills_one_photo_per_cut_in_order(self):
        def fake_search(query, count=4, timeout=15):
            return [self._photo("https://img/" + query.replace(" ", "-") + ".jpg",
                                alt=query)]

        queries = ["basketball arena", "basketball training",
                   "basketball game dunk", "basketball court night"]
        with mock.patch.object(make_short, "search_stock_photos", side_effect=fake_search):
            photos = make_short.prepare_act_photos({"act_queries": queries})
        self.assertEqual(len(photos), 4)
        for photo, query in zip(photos, queries):
            self.assertIn(query.replace(" ", "-"), photo["url"])

    def test_prepare_act_photos_never_uses_the_same_photo_twice(self):
        def fake_search(query, count=4, timeout=15):
            return [self._photo("https://img/same.jpg", alt=query)]

        with mock.patch.object(make_short, "search_stock_photos", side_effect=fake_search):
            photos = make_short.prepare_act_photos(
                {"act_queries": ["a bbb", "c ddd", "e fff", "g hhh"]})
        urls = [photo["url"] for photo in photos if photo]
        self.assertEqual(len(urls), len(set(urls)))

    def test_prepare_act_photos_falls_back_when_a_cut_finds_nothing(self):
        def fake_search(query, count=4, timeout=15):
            if "nothing" in query:
                return []
            return [self._photo("https://img/" + query.replace(" ", "-") + ".jpg",
                                alt=query)]

        with mock.patch.object(make_short, "search_stock_photos", side_effect=fake_search):
            photos = make_short.prepare_act_photos(
                {"act_queries": ["nothing here", "basketball training",
                                 "basketball game dunk", "basketball court night"]})
        self.assertTrue(photos[0])
        self.assertIn("stadium", photos[0]["url"])

    def test_prepare_act_photos_leaves_a_cut_empty_when_nothing_matches(self):
        with mock.patch.object(make_short, "search_stock_photos", return_value=[]):
            photos = make_short.prepare_act_photos({"act_queries": ["x"] * 4})
        self.assertEqual(photos, [None, None, None, None])

    def test_stock_query_chain_shortens_long_queries(self):
        self.assertEqual(make_short.normalize_stock_query("person holding lower back"),
                         "person holding lower back")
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
        with mock.patch.object(make_short.requests, "get", return_value=response) as get:
            images = make_short._openverse_portrait("runner dawn", 4)
        self.assertEqual([image["url"] for image in images], ["https://x/tall.jpg"])
        self.assertIn("CC BY 4.0", images[0]["credit"])
        self.assertIn("running", images[0]["tags"])
        self.assertEqual(get.call_args.kwargs["params"]["license"], "cc0,by,by-sa")

    def test_commons_skips_noncommercial_and_synthetic_photos(self):
        def page(title, licence, width, height, url, artist="Someone"):
            return {"title": title, "imageinfo": [{
                "width": width, "height": height, "thumburl": url,
                "extmetadata": {"LicenseShortName": {"value": licence},
                                "Artist": {"value": artist},
                                "Categories": {"value": "Running track photos"}}}]}

        body = {"query": {"pages": {
            "1": page("File:nc.jpg", "CC BY-NC 4.0", 2000, 3000, "https://x/nc.jpg"),
            "2": page("File:wide.jpg", "CC0", 3000, 2000, "https://x/wide.jpg"),
            "3": page("File:tall.jpg", "CC0", 2000, 3000, "https://x/tall.jpg"),
            "4": page("File:ai.jpg", "CC0", 2000, 3000, "https://x/ai.jpg",
                      artist="Someone using Midjourney"),
        }}}
        response = mock.MagicMock(status_code=200)
        response.json.return_value = body
        with mock.patch.object(make_short.requests, "get", return_value=response):
            images = make_short.search_commons("runner", 4)
        self.assertEqual([image["url"] for image in images],
                         ["https://x/tall.jpg", "https://x/wide.jpg"])
        self.assertIn("Wikimedia Commons", images[0]["credit"])
        self.assertIn("Running track", images[0]["tags"])

    def test_image_matches_query_drops_irrelevant_results(self):
        photo = self._photo("https://x/a.jpg", alt="Rainbow during sunset", tags="sky")
        self.assertFalse(make_short.image_matches_query(photo, "runner finish line"))
        self.assertTrue(make_short.image_matches_query(
            self._photo("https://x/b.jpg", alt="Runner at the finish line"),
            "runner finish line"))
        self.assertTrue(make_short.image_matches_query(
            self._photo("https://x/c.jpg", tags="runner finish sprint"),
            "runner finish line"))


class PostTests(unittest.TestCase):
    def test_strip_html_keeps_text_only(self):
        text = make_short.strip_html("<p>Hello <b>world</b></p><script>x()</script>")
        self.assertIn("Hello world", text)
        self.assertNotIn("x()", text)

    def test_source_of_known_hosts(self):
        self.assertEqual(make_short._source_of("https://images.unsplash.com/a"), "Unsplash")
        self.assertEqual(make_short._source_of("https://images.pexels.com/a"), "Pexels")
        self.assertEqual(
            make_short._source_of("https://upload.wikimedia.org/a"), "Wikimedia Commons")


# ---------------------------------------------------------------------------
# 같은 글을 두 번 올리지 않는 상태 파일
# ---------------------------------------------------------------------------
class DuplicateUploadTests(unittest.TestCase):
    OLD_URL = "https://curiousmantor.blogspot.com/2026/12/old-post.html"
    NEW_URL = "https://curiousmantor.blogspot.com/2026/12/new-post.html"

    def _post(self, url):
        return {"title": "Test post", "url": url,
                "published": "2026-12-08T00:00:00+09:00", "html": "<p>본문</p>"}

    def _state_file(self, workdir, url=None, quote_id=None):
        path = os.path.join(workdir, "last_short_url.txt")
        if url is not None:
            make_short.write_last_url(url, path, quote_id or "")
        return path

    def test_read_and_write_state_round_trip(self):
        with tempfile.TemporaryDirectory() as workdir:
            state = self._state_file(workdir)
            self.assertEqual(make_short.read_last_url(state), "")
            self.assertFalse(make_short.already_uploaded(self.OLD_URL, state))
            make_short.write_last_url(self.OLD_URL, state)
            self.assertEqual(make_short.read_last_url(state), self.OLD_URL)
            self.assertTrue(make_short.already_uploaded(self.OLD_URL, state))
            self.assertTrue(make_short.already_uploaded(self.OLD_URL + "/", state))
            self.assertFalse(make_short.already_uploaded(self.NEW_URL, state))

    def test_state_file_remembers_the_quotes_that_were_used(self):
        with tempfile.TemporaryDirectory() as workdir:
            state = self._state_file(workdir)
            for index, quote_id in enumerate(["a", "b", "c"]):
                make_short.write_last_url("https://post/%d" % index, state, quote_id)
            self.assertEqual(make_short.read_last_url(state), "https://post/2")
            self.assertEqual(make_short.read_recent_quote_ids(state), ["c", "b", "a"])

    def test_recent_quote_list_is_capped(self):
        with tempfile.TemporaryDirectory() as workdir:
            state = self._state_file(workdir)
            for index in range(12):
                make_short.write_last_url("https://post/%d" % index, state, "q%d" % index)
            self.assertEqual(len(make_short.read_recent_quote_ids(state)),
                             make_short.RECENT_QUOTE_HISTORY)

    def test_shipped_state_file_records_a_post_url(self):
        recorded = make_short.read_last_url()
        self.assertTrue(recorded.startswith("https://"))
        self.assertNotIn("\n", recorded)

    def test_main_skips_recorded_post_without_rendering(self):
        with tempfile.TemporaryDirectory() as workdir:
            state = self._state_file(workdir, self.OLD_URL)
            out = os.path.join(workdir, "short.mp4")
            with mock.patch.object(make_short, "fetch_posts",
                                   return_value=[self._post(self.OLD_URL)]), \
                    mock.patch.object(make_short, "render",
                                      side_effect=AssertionError("must not render")), \
                    mock.patch.object(make_short, "upload_video",
                                      side_effect=AssertionError("must not upload")):
                code, output = run_capture(["--upload", "--out", out, "--state-file", state])
            self.assertEqual(code, 0)
            self.assertIn("[Skip] Already uploaded for " + self.OLD_URL, output)
            self.assertFalse(os.path.exists(out))

    def test_main_new_post_renders_and_records_url_and_quote(self):
        with tempfile.TemporaryDirectory() as workdir:
            state = self._state_file(workdir, self.OLD_URL)
            out = os.path.join(workdir, "short.mp4")
            with mock.patch.object(make_short, "fetch_posts",
                                   return_value=[self._post(self.NEW_URL)]), \
                    mock.patch.object(make_short, "render", side_effect=fake_render), \
                    mock.patch.object(make_short, "upload_video",
                                      return_value=("https://youtu.be/abc",
                                                    {"status": {"privacyStatus": "private"}})):
                code, output = run_capture(["--upload", "--quote-id", "jordan-failure",
                                            "--out", out, "--no-bgm", "--state-file", state])
            self.assertEqual(code, 0)
            self.assertIn("[Upload] https://youtu.be/abc", output)
            self.assertEqual(make_short.read_last_url(state), self.NEW_URL)
            self.assertEqual(make_short.read_recent_quote_ids(state), ["jordan-failure"])

    def test_main_force_renders_the_recorded_post(self):
        with tempfile.TemporaryDirectory() as workdir:
            state = self._state_file(workdir, self.OLD_URL)
            out = os.path.join(workdir, "short.mp4")
            uploaded = []

            def fake_upload(*args, **kwargs):
                uploaded.append(True)
                return "https://youtu.be/force", {"status": {"privacyStatus": "private"}}

            with mock.patch.object(make_short, "fetch_posts",
                                   return_value=[self._post(self.OLD_URL)]), \
                    mock.patch.object(make_short, "render", side_effect=fake_render), \
                    mock.patch.object(make_short, "upload_video", side_effect=fake_upload):
                code, _ = run_capture(["--upload", "--force", "--quote-id", "jordan-failure",
                                       "--out", out, "--no-bgm", "--state-file", state])
            self.assertEqual(code, 0)
            self.assertEqual(uploaded, [True])
            self.assertEqual(make_short.read_last_url(state), self.OLD_URL)

    def test_main_without_upload_keeps_state_untouched(self):
        with tempfile.TemporaryDirectory() as workdir:
            state = self._state_file(workdir, self.OLD_URL)
            out = os.path.join(workdir, "short.mp4")
            with mock.patch.object(make_short, "fetch_posts",
                                   return_value=[self._post(self.NEW_URL)]), \
                    mock.patch.object(make_short, "render", side_effect=fake_render), \
                    mock.patch.object(make_short, "upload_video",
                                      side_effect=AssertionError("must not upload")):
                code, _ = run_capture(["--quote-id", "jordan-failure", "--out", out,
                                       "--no-bgm", "--state-file", state])
            self.assertEqual(code, 0)
            self.assertEqual(make_short.read_last_url(state), self.OLD_URL)


class MainTests(unittest.TestCase):
    POST = {"title": "글", "url": "https://example.com/p",
            "published": "2026-12-08T00:00:00+09:00", "html": "<p>본문</p>"}

    def test_dry_run_prints_the_quote_and_caption_without_rendering(self):
        with mock.patch.object(make_short, "fetch_posts", return_value=[self.POST]), \
                mock.patch.object(make_short, "render",
                                  side_effect=AssertionError("must not render")):
            code, output = run_capture(["--dry-run", "--quote-id", "jordan-failure"])
        self.assertEqual(code, 0)
        payload = json.loads(output[output.index("{"):])
        self.assertEqual(payload["author"], "마이클 조던")
        self.assertEqual(payload["title"], "계속 실패했기에 성공했다 — 마이클 조던")
        self.assertTrue(payload["quote"])
        self.assertTrue(payload["context"])
        self.assertIn("#유엠스포츠", payload["caption"])

    def test_dry_run_without_a_quote_id_picks_one_by_theme(self):
        with mock.patch.object(make_short, "fetch_posts", return_value=[self.POST]):
            code, output = run_capture(["--dry-run"])
        self.assertEqual(code, 0)
        payload = json.loads(output[output.index("{"):])
        self.assertIn(payload["author"], [quote["author"] for quote in make_short.QUOTES])
        self.assertTrue(payload["caption"])

    def test_main_writes_the_full_metadata(self):
        with tempfile.TemporaryDirectory() as workdir:
            out = os.path.join(workdir, "short.mp4")
            captured = {}

            def render(script, post, out_path, workdir_, **kwargs):
                script["images"] = [{"url": "x.jpg", "credit": "사진: Pexels / Jane"}]
                with open(out_path, "wb") as handle:
                    handle.write(b"video")
                return out_path

            def fake_upload(video, title, description, tags, **kwargs):
                captured["title"] = title
                captured["description"] = description
                return "https://youtu.be/x", {"status": {"privacyStatus": "private"}}

            with mock.patch.object(make_short, "fetch_posts", return_value=[self.POST]), \
                    mock.patch.object(make_short, "render", side_effect=render), \
                    mock.patch.object(make_short, "upload_video", side_effect=fake_upload):
                code, _ = run_capture(["--upload", "--quote-id", "jordan-failure",
                                       "--out", out, "--no-bgm", "--state-file",
                                       os.path.join(workdir, "state.txt")])
            self.assertEqual(code, 0)
            self.assertEqual(captured["title"], "계속 실패했기에 성공했다 — 마이클 조던")
            self.assertIn("사진: Pexels / Jane", captured["description"])
            with open(os.path.splitext(out)[0] + ".json", encoding="utf-8") as handle:
                meta = json.load(handle)
            self.assertEqual(meta["quote_id"], "jordan-failure")
            self.assertEqual(meta["author"], "마이클 조던")
            self.assertEqual(meta["acts"], list(make_short.ACTS))
            self.assertEqual(meta["act_windows"], [[0.0, 5.0], [5.0, 11.0],
                                                   [11.0, 17.0], [17.0, 22.0]])
            self.assertEqual(meta["seconds"], 22)
            self.assertIn("사진: Pexels / Jane", meta["caption"])

    def test_parser_accepts_the_new_flags(self):
        parser = make_short.build_parser()
        args = parser.parse_args(["--quote-id", "jordan-failure"])
        self.assertEqual(args.seconds, 22)
        self.assertFalse(args.reels)
        self.assertIsNone(args.preview_strip)
        args = parser.parse_args(["--out", "x.mp4", "--preview-strip", "strip.png",
                                  "--seconds", "30", "--force"])
        self.assertEqual(args.preview_strip, "strip.png")
        self.assertEqual(args.seconds, 30)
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

    def test_music_bed_keeps_the_dynamics_and_stops_at_twenty_two_seconds(self):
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
        self.assertIn("afade=t=out:st=20.40:d=1.60", graph)
        self.assertIn("atrim=0:22.000", graph)
        self.assertIn("alimiter", graph)
        # 곡의 기승전결을 눌러 버리는 자동 음량 보정은 쓰지 않는다.
        self.assertNotIn("loudnorm", graph)
        self.assertEqual(command[command.index("-t") + 1], "22.000")
        self.assertIn("-stream_loop", command)

    def test_music_bed_without_a_file_is_silence(self):
        with tempfile.TemporaryDirectory() as workdir:
            run = self._run(make_short.build_music_bed, None,
                            os.path.join(workdir, "bed.m4a"))
        command = run.call_args.args[0]
        self.assertIn("anullsrc", command[command.index("-i") + 1])

    def test_burn_overlays_each_cut_only_during_its_act(self):
        with tempfile.TemporaryDirectory() as workdir:
            layers = [self._layer(workdir, name, start, end) for name, start, end in
                      (("gi", 0, 5), ("seung", 5, 11), ("jeon", 11, 17), ("gyeol", 17, 22))]
            run = self._run(make_short.burn_and_mux, "base.mp4", "bed.m4a", layers,
                            os.path.join(workdir, "out.mp4"))
        command = run.call_args.args[0]
        graph = command[command.index("-filter_complex") + 1]
        self.assertEqual(graph.count("overlay=0:0"), 4)
        for start, end in ((0, 5), (5, 11), (11, 17), (17, 22)):
            self.assertIn("enable='between(t,%.2f,%.2f)'" % (start, end), graph)
        self.assertIn("loop=loop=-1:size=1:start=0", graph)
        self.assertIn("fade=t=in:st=0.20:d=0.40:alpha=1", graph)
        self.assertIn("%d:a" % (len(layers) + 1), command)
        self.assertEqual(command[command.index("-t") + 1], "22.000")

    def test_backdrop_zooms_in_slowly_over_the_whole_clip(self):
        run = self._run(make_short.render_backdrop, "photo.jpg", 5.5, "clip.mp4",
                        gradient="gradient.png", zoom=0.05)
        command = run.call_args.args[0]
        graph = command[command.index("-filter_complex") + 1]
        self.assertIn("zoompan", graph)
        self.assertIn("min(1+0.000303*on,1.050)", graph)
        self.assertIn("eq=saturation", graph)
        self.assertEqual(command[command.index("-frames:v") + 1], "165")

    def test_backdrop_without_a_photo_is_a_dark_card(self):
        run = self._run(make_short.render_backdrop, None, 5.0, "clip.mp4")
        command = run.call_args.args[0]
        self.assertIn("color=c=0x0D1116", command[command.index("-i") + 1])

    def test_gradient_is_built_as_a_transparent_overlay(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as workdir:
            path = make_short.make_gradient(os.path.join(workdir, "g.png"))
            image = Image.open(path)
            self.assertEqual(image.size, (make_short.WIDTH, make_short.HEIGHT))
            top_alpha = image.getpixel((540, 400))[3]
            bottom_alpha = image.getpixel((540, 1850))[3]
        self.assertLess(top_alpha, 40)
        self.assertGreater(bottom_alpha, 150)

    def test_preview_strip_puts_the_four_cuts_side_by_side(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as workdir:
            frames = []
            for index in range(4):
                path = os.path.join(workdir, "f%d.png" % index)
                Image.new("RGB", (make_short.WIDTH, make_short.HEIGHT),
                          (index * 40, 20, 20)).save(path)
                frames.append(path)
            out = make_short.preview_strip(frames, os.path.join(workdir, "strip.png"))
            strip = Image.open(out)
            self.assertEqual(strip.size,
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
        self.assertEqual(sent["access_token"], "page-token")
        self.assertEqual(sent["caption"], "캡션")
        self.assertIn("/17841468862744233/media", post.call_args.args[0])

    def test_container_falls_back_to_the_rupload_url(self):
        response = self._response(payload={"id": "c-2"})
        with mock.patch.object(make_short.requests, "post", return_value=response):
            _, uri = make_short.create_reel_container("1", "t", "c")
        self.assertTrue(uri.endswith("/c-2"))

    def test_container_error_carries_the_meta_code(self):
        response = self._response(status=400,
                                  payload={"error": {"message": "Permission denied", "code": 10}})
        with mock.patch.object(make_short.requests, "post", return_value=response):
            with self.assertRaises(RuntimeError) as caught:
                make_short.create_reel_container("1", "t", "c")
        self.assertIn("(10)", str(caught.exception))
        self.assertIn("Permission denied", str(caught.exception))

    def test_upload_sends_the_file_with_oauth_and_size_headers(self):
        """rupload 은 requests 로는 400이 나서 http.client 로 보낸다(2026-12-07 실측)."""
        sent = {}

        class FakeResponse:
            status = 200

            def read(self):
                return b'{"success":true,"message":"Upload Successful."}'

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
        self.assertEqual(sent["host"], "rupload.facebook.com")
        self.assertEqual(sent["path"], "/ig-api-upload/v27.0/c-1?x=1")
        self.assertEqual(sent["body"], b"fake-mp4-bytes")
        headers = sent["headers"]
        self.assertEqual(headers["Authorization"], "OAuth page-token")
        self.assertEqual(headers["offset"], "0")
        self.assertEqual(headers["file_size"], str(size))
        self.assertEqual(headers["X-Entity-Length"], str(size))
        self.assertEqual(headers["Content-Type"], "video/mp4")
        self.assertTrue(sent["closed"])

    def test_upload_rejects_a_non_https_uri(self):
        with tempfile.TemporaryDirectory() as workdir:
            video = self._video(workdir)
            with self.assertRaises(RuntimeError):
                make_short.upload_reel_bytes("http://rupload.facebook.com/x", "t", video)

    def test_upload_reports_a_refused_upload(self):
        class FakeResponse:
            status = 400

            def read(self):
                return b'{"debug_info":{"message":"Request processing failed"}}'

        class FakeConnection:
            def __init__(self, host, timeout=None):
                pass

            def request(self, *args, **kwargs):
                pass

            def getresponse(self):
                return FakeResponse()

            def close(self):
                pass

        with tempfile.TemporaryDirectory() as workdir:
            video = self._video(workdir)
            with mock.patch.object(make_short.http.client, "HTTPSConnection", FakeConnection):
                with self.assertRaises(RuntimeError) as caught:
                    make_short.upload_reel_bytes("https://rupload.facebook.com/x", "t", video)
        self.assertIn("Request processing failed", str(caught.exception))

    def test_wait_polls_until_finished(self):
        statuses = [self._response(payload={"status_code": "IN_PROGRESS"}),
                    self._response(payload={"status_code": "FINISHED"})]
        with mock.patch.object(make_short.requests, "get", side_effect=statuses) as get:
            payload = make_short.wait_reel_container("c-1", "t", seconds=0, sleep=lambda _: None)
        self.assertEqual(payload["status_code"], "FINISHED")
        self.assertEqual(get.call_count, 2)
        self.assertEqual(get.call_args.kwargs["params"]["fields"], "status_code,status")

    def test_wait_stops_on_error_status(self):
        response = self._response(payload={"status_code": "ERROR", "status": "video too long"})
        with mock.patch.object(make_short.requests, "get", return_value=response):
            with self.assertRaises(RuntimeError) as caught:
                make_short.wait_reel_container("c-1", "t", seconds=0, sleep=lambda _: None)
        self.assertIn("video too long", str(caught.exception))

    def test_upload_reel_runs_the_four_steps(self):
        posts = [self._response(payload={"id": "c-9",
                                         "uri": "https://rupload.facebook.com/ig-api-upload/v23.0/c-9"}),
                 self._response(payload={"id": "1789"})]
        gets = [self._response(payload={"status_code": "FINISHED"})]
        buffer = io.StringIO()
        with tempfile.TemporaryDirectory() as workdir:
            video = self._video(workdir)
            with mock.patch.dict(os.environ, self.ENV, clear=True), \
                    mock.patch.object(make_short.requests, "post", side_effect=posts) as post, \
                    mock.patch.object(make_short.requests, "get", side_effect=gets), \
                    mock.patch.object(make_short.http.client, "HTTPSConnection",
                                      self._fake_https_connection()), \
                    mock.patch.object(make_short, "IG_POLL_SECONDS", 0), \
                    redirect_stdout(buffer):
                media_id = make_short.upload_reel(video, "캡션")
        self.assertEqual(media_id, "1789")
        self.assertIn("id=1789", buffer.getvalue())
        self.assertIn("/media_publish", post.call_args.args[0])
        self.assertEqual(post.call_args.kwargs["data"]["creation_id"], "c-9")

    def _fake_https_connection(self, sent=None):
        """rupload 업로드(http.client)를 위한 성공 응답 가짜 연결."""
        class FakeResponse:
            status = 200

            def read(self):
                return b'{"success":true}'

        class FakeConnection:
            def __init__(self, host, timeout=None):
                if sent is not None:
                    sent["host"] = host

            def request(self, method, path, body=None, headers=None):
                if sent is not None:
                    sent.update(method=method, path=path, body=body, headers=headers)

            def getresponse(self):
                return FakeResponse()

            def close(self):
                pass

        return FakeConnection

    def test_upload_reel_needs_both_environment_values(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("IG_UMSPORTS_")}
        with mock.patch.dict(os.environ, env, clear=True):
            with self.assertRaises(RuntimeError) as caught:
                make_short.upload_reel("whatever.mp4", "캡션")
        self.assertIn("IG_UMSPORTS_USER_ID", str(caught.exception))

    def test_main_publishes_the_same_file_to_reels_with_the_quote_caption(self):
        with tempfile.TemporaryDirectory() as workdir:
            out = os.path.join(workdir, "short.mp4")
            reel_calls = []

            def fake_reel(video_path, caption, **kwargs):
                reel_calls.append((video_path, caption))
                return "17890000000000000"

            post = {"title": "t", "url": "https://curiousmantor.blogspot.com/2026/12/reel.html",
                    "published": "2026-12-08T00:00:00+09:00", "html": "<p>본문</p>"}
            with mock.patch.object(make_short, "fetch_posts", return_value=[post]), \
                    mock.patch.object(make_short, "render", side_effect=fake_render), \
                    mock.patch.object(make_short, "upload_video",
                                      return_value=("https://youtu.be/abc",
                                                    {"status": {"privacyStatus": "private"}})), \
                    mock.patch.object(make_short, "upload_reel", side_effect=fake_reel), \
                    mock.patch.dict(os.environ, self.ENV, clear=True):
                code, _ = run_capture(["--upload", "--reels", "--quote-id", "jordan-failure",
                                       "--out", out, "--no-bgm", "--state-file",
                                       os.path.join(workdir, "state.txt")])
            self.assertEqual(code, 0)
            self.assertEqual(len(reel_calls), 1)
            self.assertEqual(reel_calls[0][0], out)
            self.assertTrue(reel_calls[0][1].startswith("“나는 커리어에서"))
            self.assertIn("#유엠스포츠", reel_calls[0][1])
            with open(os.path.join(workdir, "short.json"), encoding="utf-8") as handle:
                meta = json.load(handle)
            self.assertEqual(meta["reels"]["id"], "17890000000000000")

    def test_main_keeps_youtube_result_when_reels_fails(self):
        with tempfile.TemporaryDirectory() as workdir:
            out = os.path.join(workdir, "short.mp4")
            post = {"title": "t", "url": "https://curiousmantor.blogspot.com/2026/12/reel2.html",
                    "published": "2026-12-08T00:00:00+09:00", "html": "<p>본문</p>"}
            state = os.path.join(workdir, "state.txt")
            with mock.patch.object(make_short, "fetch_posts", return_value=[post]), \
                    mock.patch.object(make_short, "render", side_effect=fake_render), \
                    mock.patch.object(make_short, "upload_video",
                                      return_value=("https://youtu.be/abc",
                                                    {"status": {"privacyStatus": "private"}})), \
                    mock.patch.object(make_short, "upload_reel",
                                      side_effect=RuntimeError("(10) Application does not have permission")), \
                    mock.patch.dict(os.environ, self.ENV, clear=True):
                code, output = run_capture(["--upload", "--reels", "--quote-id", "jordan-failure",
                                            "--out", out, "--no-bgm", "--state-file", state])
            self.assertEqual(code, 0)
            self.assertIn("[Upload] https://youtu.be/abc", output)
            self.assertIn("[Reels] 실패: (10) Application does not have permission", output)
            self.assertEqual(make_short.read_last_url(state),
                             "https://curiousmantor.blogspot.com/2026/12/reel2.html")
            with open(os.path.join(workdir, "short.json"), encoding="utf-8") as handle:
                meta = json.load(handle)
            self.assertIn("error", meta["reels"])

    def test_main_skips_reels_without_credentials(self):
        with tempfile.TemporaryDirectory() as workdir:
            out = os.path.join(workdir, "short.mp4")
            post = {"title": "t", "url": "https://curiousmantor.blogspot.com/2026/12/reel3.html",
                    "published": "2026-12-08T00:00:00+09:00", "html": "<p>본문</p>"}
            env = {k: v for k, v in os.environ.items() if not k.startswith("IG_UMSPORTS_")}
            with mock.patch.object(make_short, "fetch_posts", return_value=[post]), \
                    mock.patch.object(make_short, "render", side_effect=fake_render), \
                    mock.patch.object(make_short, "upload_video",
                                      return_value=("https://youtu.be/abc",
                                                    {"status": {"privacyStatus": "private"}})), \
                    mock.patch.object(make_short, "upload_reel",
                                      side_effect=AssertionError("must not call")), \
                    mock.patch.dict(os.environ, env, clear=True):
                code, output = run_capture(["--upload", "--reels", "--quote-id", "jordan-failure",
                                            "--out", out, "--no-bgm", "--state-file",
                                            os.path.join(workdir, "state.txt")])
            self.assertEqual(code, 0)
            self.assertIn("[Reels] skipped", output)


if __name__ == "__main__":
    unittest.main()
