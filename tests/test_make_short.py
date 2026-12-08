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

STORY = {
    "id": "script-test",
    "author": "빅토르 위고",
    "author_en": "Victor Hugo",
    "role": "프랑스 작가 · 『레 미제라블』",
    "quote": "가장 어두운 밤도 끝나고, 해는 뜬다.",
    "title": "가장 어두운 밤도 끝난다",
    "context": "빅토르 위고 『레 미제라블』에 나오는 문장.",
    "mood": "warm_piano",
    "keywords": ["희망", "새벽"],
    "sport": "trail running",
    "cover": {"hook": ["밤이 길어도", "끝은 온다"], "close": "오늘 밤도 지나간다"},
    "principles": [
        {"head": ["잠이 안 오면", "일어나 앉아라"],
         "body": ["뒤척이는 시간보다 낫다.", "한 줄이라도 적어라."],
         "close": "적어 둔 한 줄이 나를 붙잡는다"},
        {"head": ["새벽을", "기다리지 마라"],
         "body": ["해는 기다려도 빨리 뜨지 않는다.", "그 사이에 준비하면 된다."],
         "close": "밤은 준비하는 사람에게 짧다"},
        {"head": ["창밖을", "한 번 보아라"],
         "body": ["도시 불빛도 다 꺼진 시간.", "그때 쓴 글이 진짜다."],
         "close": "아무도 안 볼 때 쓴 게 남는다"},
        {"head": ["아침이 오면", "다시 걸어라"],
         "body": ["밤에 정리한 마음을 들고", "문을 나선다."],
         "close": "걸을 수 있으면 아직 끝이 아니다"},
    ],
    "art": ["cover watercolor", "principle 1", "principle 2", "principle 3", "principle 4"],
}


def story_file(workdir, data=None):
    path = os.path.join(workdir, "story.json")
    payload = json.loads(json.dumps(STORY, ensure_ascii=False))
    if data:
        payload.update(data)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False)
    return path


def fake_render(script, out_path, workdir_, **kwargs):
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


def payload_of(output):
    return json.loads(output[output.index("{"):])


# ---------------------------------------------------------------------------
# 명언 풀: 실제 발언만, 화면 문구는 번역문에서 잘라 온다
# ---------------------------------------------------------------------------
class QuotePoolTests(unittest.TestCase):
    def test_pool_has_twenty_or_more_quotes_with_attribution(self):
        self.assertGreaterEqual(len(make_short.QUOTES), 20)
        ids = [quote["id"] for quote in make_short.QUOTES]
        self.assertEqual(len(ids), len(set(ids)), "명언 id가 겹칩니다")
        for quote in make_short.QUOTES:
            for field in ("id", "author", "role", "ko", "title", "mood"):
                self.assertTrue(str(quote.get(field) or "").strip(),
                                "%s 에 %s 가 비었습니다" % (quote.get("id"), field))
            self.assertTrue(quote.get("themes"), quote["id"])

    def test_screen_is_cut_from_the_translation_not_rewritten(self):
        for quote in make_short.QUOTES:
            screen = make_short.quote_screen(quote)
            self.assertIn(flat(screen), flat(quote["ko"]),
                          "%s: 화면 문구가 번역문에 없습니다" % quote["id"])
            self.assertTrue(flat(quote["build"]), quote["id"])
            self.assertTrue(flat(quote["kill"]), quote["id"])

    def test_quotes_cover_every_mood_and_the_mood_is_known(self):
        used = {make_short.mood_of(quote) for quote in make_short.QUOTES}
        self.assertEqual(used, set(make_short.MOODS))

    def test_every_mood_has_its_own_bgm_file_in_the_repo(self):
        for mood, preset in make_short.MOODS.items():
            path = os.path.join(ROOT, preset["bgm"])
            self.assertTrue(os.path.isfile(path), preset["bgm"])
            self.assertGreater(os.path.getsize(path), 100_000, preset["bgm"])
            self.assertTrue(preset["label"])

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

    def test_pool_can_be_limited_to_quotes_with_a_curated_story(self):
        pool = make_short.quotes_with_story()
        self.assertGreaterEqual(len(pool), 10)
        self.assertTrue(all(quote["id"] in make_short.STORY_POOL for quote in pool))
        day = make_short.datetime.date(2026, 12, 8)
        quote = make_short.quote_for(day=day, pool=pool)
        self.assertIn(quote["id"], make_short.STORY_POOL)

    def test_month_of_runs_does_not_repeat_an_author_on_consecutive_days(self):
        day = make_short.datetime.date(2026, 12, 8)
        author, seen = "", []
        for offset in range(30):
            quote = make_short.quote_for(
                day=day + make_short.datetime.timedelta(days=offset),
                recent=seen[-14:], recent_authors=[author], recent_moods=[])
            self.assertNotEqual(quote["author"], author)
            author = quote["author"]
            seen.append(quote["id"])
        self.assertGreaterEqual(len(set(seen)), 8)


# ---------------------------------------------------------------------------
# 큐레이션 5컷 스토리 풀
# ---------------------------------------------------------------------------
class StoryPoolTests(unittest.TestCase):
    def test_pool_has_ten_or_more_curated_stories(self):
        self.assertGreaterEqual(len(make_short.STORY_POOL), 10)
        for quote_id in make_short.STORY_POOL:
            self.assertEqual(make_short.find_quote(quote_id)["id"], quote_id)

    def test_every_curated_story_has_a_cover_and_four_principles(self):
        for quote_id in make_short.STORY_POOL:
            story = make_short.curated_story(make_short.find_quote(quote_id))
            self.assertTrue(story["cover"]["hook"], quote_id)
            self.assertTrue(story["cover"]["close"], quote_id)
            self.assertTrue(story["cover"]["quote"], quote_id)
            self.assertEqual(len(story["principles"]), 4, quote_id)
            for principle in story["principles"]:
                self.assertTrue(principle["head"], quote_id)
                self.assertTrue(principle["body"], quote_id)
                self.assertTrue(principle["close"], quote_id)

    def test_curated_lines_fit_the_frame(self):
        for quote_id in make_short.STORY_POOL:
            story = make_short.curated_story(make_short.find_quote(quote_id))
            blocks = [("hook", story["cover"]["hook"]),
                      ("quote", story["cover"]["quote"]),
                      ("close", [story["cover"]["close"]])]
            for principle in story["principles"]:
                blocks += [("head", principle["head"]), ("body", principle["body"]),
                           ("close", [principle["close"]])]
            for kind, lines in blocks:
                max_lines, max_chars = make_short.TEXT_LIMITS[kind]
                self.assertLessEqual(len(lines), max_lines, "%s %s" % (quote_id, kind))
                for line in lines:
                    self.assertLessEqual(len(line), max_chars, "%s '%s'" % (quote_id, line))
                    self.assertFalse(re.search(r"[A-Za-z]", line),
                                     "%s 에 영어가 들어갔습니다: %s" % (quote_id, line))

    def test_cover_quote_is_cut_from_the_real_translation(self):
        for quote_id in make_short.STORY_POOL:
            quote = make_short.find_quote(quote_id)
            story = make_short.curated_story(quote)
            for line in story["cover"]["quote"]:
                self.assertIn(flat(line), flat(quote["ko"]), quote_id)
            self.assertNotIn("…", " ".join(story["cover"]["quote"]), quote_id)

    def test_curated_stories_cover_every_mood_and_several_sports(self):
        moods, sports = set(), set()
        for quote_id in make_short.STORY_POOL:
            quote = make_short.find_quote(quote_id)
            moods.add(make_short.mood_of(quote))
            sports.add(make_short.STORY_POOL[quote_id].get("sport", ""))
        self.assertEqual(moods, set(make_short.MOODS))
        self.assertGreaterEqual(len(sports), 6)

    def test_curated_story_without_a_pool_entry_is_none(self):
        self.assertIsNone(make_short.curated_story(
            make_short.find_quote("churchill-never-give-in")))


# ---------------------------------------------------------------------------
# 스토리 생성·검증 (Gemini -> 검증 -> 큐레이션 폴백)
# ---------------------------------------------------------------------------
class StoryGenerationTests(unittest.TestCase):
    def _good(self):
        return json.loads(json.dumps(STORY, ensure_ascii=False))

    def _quote(self):
        return make_short.find_quote("hugo-night")

    def test_normalize_keeps_the_given_lines_and_the_quote_fields(self):
        data = self._good()
        data.pop("id")
        story = make_short.normalize_story(data, self._quote())
        self.assertEqual(story["cover"]["hook"], ["밤이 길어도", "끝은 온다"])
        self.assertEqual(story["cover"]["close"], "오늘 밤도 지나간다")
        self.assertEqual(len(story["principles"]), 4)
        self.assertEqual(story["author"], "빅토르 위고")
        self.assertEqual(story["mood"], "warm_piano")
        self.assertEqual(story["source"], "gemini")
        self.assertEqual(story["cover"]["quote"],
                         make_short.quote_lines_for(self._quote()))

    def test_normalize_rejects_the_wrong_number_of_principles(self):
        data = self._good()
        data["principles"] = data["principles"][:3]
        with self.assertRaises(ValueError):
            make_short.normalize_story(data, self._quote())

    def test_normalize_rejects_english_and_too_long_lines(self):
        data = self._good()
        data["principles"][0]["body"][0] = "Run every single morning."
        with self.assertRaises(ValueError):
            make_short.normalize_story(data, self._quote())
        data = self._good()
        data["principles"][0]["head"] = ["가" * 40]
        with self.assertRaises(ValueError):
            make_short.normalize_story(data, self._quote())

    def test_normalize_rewraps_a_long_field_instead_of_throwing_it_away(self):
        data = self._good()
        data["principles"][0]["body"] = ["뒤척이는 시간보다 낫다 한 줄이라도 적어라"]
        story = make_short.normalize_story(data, self._quote())
        body = story["principles"][0]["body"]
        self.assertGreater(len(body), 1)
        self.assertEqual(flat(" ".join(body)),
                         "뒤척이는 시간보다 낫다 한 줄이라도 적어라")
        for line in body:
            self.assertLessEqual(len(line), make_short.TEXT_LIMITS["body"][1])

    def test_normalize_rejects_a_repeated_line(self):
        data = self._good()
        data["principles"][1]["close"] = data["principles"][0]["close"]
        with self.assertRaises(ValueError):
            make_short.normalize_story(data, self._quote())

    def test_parse_story_json_reads_a_fenced_answer(self):
        raw = "```json\n{\"hook\": [\"가나다\"], \"close\": \"라마바\"}\n```"
        data = make_short.parse_story_json(raw)
        self.assertEqual(data["close"], "라마바")
        self.assertIsNone(make_short.parse_story_json("JSON 이 아닙니다"))

    def test_generate_story_without_a_key_returns_none(self):
        env = {key: value for key, value in os.environ.items() if key != "GEMINI_API_KEY"}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertIsNone(make_short.generate_story(self._quote()))

    def _response(self, text):
        response = mock.MagicMock(status_code=200)
        response.json.return_value = {"candidates": [{"content": {"parts": [{"text": text}]}}]}
        return response

    def test_generate_story_uses_gemini_and_validates_the_answer(self):
        body = json.dumps(self._good(), ensure_ascii=False)
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "k"}, clear=True), \
                mock.patch.object(make_short.requests, "post",
                                  return_value=self._response(body)) as post:
            story = make_short.generate_story(self._quote())
        self.assertEqual(story["source"], "gemini")
        self.assertIn("responseMimeType", post.call_args.kwargs["json"]["generationConfig"])
        self.assertEqual(post.call_args.kwargs["params"]["key"], "k")

    def test_generate_story_returns_none_when_the_answer_breaks_the_rules(self):
        broken = dict(self._good())
        broken["principles"] = broken["principles"][:2]
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "k"}, clear=True), \
                mock.patch.object(make_short.requests, "post",
                                  return_value=self._response(json.dumps(broken))):
            self.assertIsNone(make_short.generate_story(self._quote()))

    def test_story_for_quote_falls_back_to_the_curated_pool(self):
        env = {key: value for key, value in os.environ.items() if key != "GEMINI_API_KEY"}
        with mock.patch.dict(os.environ, env, clear=True):
            story = make_short.story_for_quote(self._quote())
        self.assertEqual(story["source"], "curated")
        self.assertEqual(story["id"], "hugo-night")

    def test_a_failed_generation_falls_back_to_the_curated_story(self):
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "k"}, clear=True), \
                mock.patch.object(make_short, "generate_story", return_value=None):
            story = make_short.story_for_quote(self._quote())
        self.assertEqual(story["source"], "curated")

    def test_quote_without_a_story_yields_none(self):
        env = {key: value for key, value in os.environ.items() if key != "GEMINI_API_KEY"}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertIsNone(make_short.story_for_quote(
                make_short.find_quote("churchill-never-give-in")))

    def test_script_file_is_loaded_as_a_story(self):
        with tempfile.TemporaryDirectory() as workdir:
            story = make_short.load_script(story_file(workdir))
        self.assertEqual(story["source"], "script")
        self.assertEqual(story["author"], "빅토르 위고")
        self.assertEqual(story["cover"]["close"], "오늘 밤도 지나간다")
        self.assertEqual(len(story["principles"]), 4)
        self.assertTrue(story["cover"]["quote"])

    def test_script_without_a_quote_is_rejected(self):
        with tempfile.TemporaryDirectory() as workdir:
            path = os.path.join(workdir, "bare.json")
            with open(path, "w", encoding="utf-8") as handle:
                json.dump({"title": "x", "author": "y"}, handle)
            with self.assertRaises(ValueError):
                make_short.load_script(path)


# ---------------------------------------------------------------------------
# 한지 배경 · 명조체 조판
# ---------------------------------------------------------------------------
class TypographyTests(unittest.TestCase):
    def test_the_serif_font_is_shipped_with_the_repo(self):
        path = make_short.find_font_file()
        self.assertIsNotNone(path)
        self.assertTrue(os.path.isfile(path))
        self.assertIn("NotoSerifKR", path)
        self.assertGreater(os.path.getsize(path), 500_000)

    def test_the_font_draws_korean(self):
        from PIL import Image, ImageDraw

        font = make_short._load_font(46)
        draw = ImageDraw.Draw(Image.new("L", (10, 10)))
        self.assertGreater(draw.textlength("재능은 출발선을", font=font), 100)
        self.assertNotEqual(draw.textbbox((0, 0), "끈", font=font)[2], 0)

    def test_paper_is_a_warm_hangi_texture(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as workdir:
            path = make_short.make_paper(os.path.join(workdir, "paper.png"))
            image = Image.open(path).convert("RGB")
        self.assertEqual(image.size, (make_short.WIDTH, make_short.HEIGHT))
        top = image.getpixel((540, 40))
        bottom = image.getpixel((540, make_short.HEIGHT - 40))
        for pixel in (top, bottom):
            self.assertGreater(pixel[0], pixel[2], "한지는 붉은 기가 돈다")
            self.assertGreater(pixel[0], 220)
        self.assertGreater(top[0], bottom[0])      # 위가 더 밝다

    def test_fit_font_line_shrinks_a_longer_line(self):
        short_font, short = make_short.fit_font_line("짧은 줄", 60)
        long_font, long = make_short.fit_font_line("가나다라마바사아자차카타파하가나다라마바사", 60)
        self.assertEqual(short, 60)
        self.assertLess(long, short)
        self.assertGreaterEqual(long, make_short.MIN_FONT_SIZE)
        self.assertLessEqual(make_short.text_width("가나다라마바사아자차카타파하가나다라마바사",
                                                   long_font), make_short.TEXT_W + 1)

    def test_text_width_counts_tracking(self):
        font = make_short._load_font(46)
        self.assertGreater(make_short.text_width("가나다", font, 4),
                           make_short.text_width("가나다", font, 0))

    def _story(self, quote_id="kobe-work"):
        return make_short.curated_story(make_short.find_quote(quote_id))

    def test_render_slides_writes_five_full_frames(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as workdir:
            paths = make_short.render_slides(self._story(), workdir)
            sizes = [Image.open(path).size for path in paths]
        self.assertEqual(len(paths), 5)
        for size in sizes:
            self.assertEqual(size, (make_short.WIDTH, make_short.HEIGHT))
        for index, path in enumerate(paths, start=1):
            self.assertTrue(os.path.basename(path).endswith("slide_%d.png" % index))

    def test_text_stays_inside_the_margins_and_below_the_art(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as workdir:
            path = make_short.render_slides(self._story(), workdir)[0]
            image = Image.open(path).convert("RGB")
        ink = []
        for x in range(0, make_short.WIDTH, 3):
            for y in range(make_short.ART_HEIGHT + 40, make_short.TEXT_BOTTOM + 40, 3):
                pixel = image.getpixel((x, y))
                if sum(pixel) < 260:            # 잉크(#2C2620 계열)만
                    ink.append((x, y))
        self.assertTrue(ink, "글자가 그려지지 않았습니다")
        left = min(x for x, _ in ink)
        right = max(x for x, _ in ink)
        self.assertGreaterEqual(left, make_short.MARGIN - 30)
        self.assertLessEqual(right, make_short.WIDTH - make_short.MARGIN + 30)

    def test_the_closing_line_sits_on_a_yellow_highlighter_band(self):
        from PIL import Image

        story = self._story()
        spec = make_short.slide_specs(story)[1]
        with tempfile.TemporaryDirectory() as workdir:
            path = make_short.render_slides(story, workdir)[1]
            image = Image.open(path).convert("RGB")
        band = 0
        for x in range(0, make_short.WIDTH, 4):
            for y in range(make_short.ART_HEIGHT, make_short.TEXT_BOTTOM, 4):
                r, g, b = image.getpixel((x, y))
                if r > 225 and 165 < g < 225 and b < 150:
                    band += 1
        self.assertGreater(band, 200, "형광펜이 보이지 않습니다")
        self.assertTrue(any(item["kind"] == "close" for item in spec["items"]))

    def test_watermark_is_at_the_bottom_center(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as workdir:
            path = make_short.render_slides(self._story(), workdir)[2]
            image = Image.open(path).convert("RGB")
        marks = 0
        for x in range(300, make_short.WIDTH - 300, 2):
            for y in range(make_short.WATERMARK_Y - 10, make_short.WATERMARK_Y + 36, 2):
                r, g, b = image.getpixel((x, y))
                if sum((r, g, b)) < 600:
                    marks += 1
        self.assertGreater(marks, 10)

    def test_every_curated_story_lays_out_inside_the_text_area(self):
        for quote_id in make_short.STORY_POOL:
            story = make_short.curated_story(make_short.find_quote(quote_id))
            for spec in make_short.slide_specs(story):
                rows, total = make_short._layout(spec)
                self.assertTrue(rows, quote_id)
                self.assertLessEqual(total, make_short.TEXT_BOTTOM - 820,
                                     "%s %s 컷이 너무 높습니다" % (quote_id, spec["name"]))

    def test_slide_specs_number_the_principles_and_quote_the_cover(self):
        specs = make_short.slide_specs(self._story())
        self.assertEqual([spec["name"] for spec in specs], list(make_short.SLIDE_NAMES))
        cover = {item["kind"]: item["lines"] for item in specs[0]["items"]}
        self.assertEqual(cover["hook"], ["재능은 하루를", "못 이긴다"])
        self.assertTrue(cover["quote"][0].startswith("“"))
        self.assertTrue(cover["quote"][-1].endswith("”"))
        self.assertEqual(cover["attr"], ["코비 브라이언트"])
        for index, spec in enumerate(specs[1:], start=1):
            head = spec["items"][0]["lines"][0]
            self.assertTrue(head.startswith("%d. " % index), head)

    def test_a_story_with_three_principles_is_refused(self):
        story = self._story()
        story["principles"] = story["principles"][:3]
        with self.assertRaises(ValueError):
            make_short.slide_specs(story)


# ---------------------------------------------------------------------------
# 컷 길이
# ---------------------------------------------------------------------------
class TimingTests(unittest.TestCase):
    def test_the_five_slides_add_up_to_twenty_four_seconds(self):
        self.assertEqual(make_short.slide_seconds(), (4.5, 4.5, 4.5, 4.5, 6.0))
        self.assertAlmostEqual(sum(make_short.slide_seconds()), 24.0, places=3)
        self.assertEqual(make_short.DURATION, 24.0)

    def test_the_last_slide_is_the_longest(self):
        seconds = make_short.slide_seconds()
        self.assertEqual(max(seconds), seconds[-1])

    def test_windows_are_contiguous(self):
        windows = make_short.slide_windows(24)
        self.assertEqual(windows, [(0.0, 4.5), (4.5, 9.0), (9.0, 13.5),
                                   (13.5, 18.0), (18.0, 24.0)])
        for (_, end), (start, _) in zip(windows, windows[1:]):
            self.assertEqual(end, start)

    def test_a_shorter_video_keeps_the_same_rhythm(self):
        seconds = make_short.slide_seconds(20)
        self.assertAlmostEqual(sum(seconds), 20.0, places=3)
        self.assertAlmostEqual(seconds[-1] / seconds[0], 6.0 / 4.5, places=2)


# ---------------------------------------------------------------------------
# ffmpeg 명령 구성(실제 인코딩 없음)
# ---------------------------------------------------------------------------
class RenderCommandTests(unittest.TestCase):
    def _run(self, func, *args, **kwargs):
        with mock.patch.object(make_short.subprocess, "run") as run:
            func(*args, **kwargs)
        return run

    def test_clip_graph_fades_the_slide_in_and_out_over_the_paper(self):
        graph = make_short.clip_graph(4.5)
        self.assertIn("scale=1167:2075", graph)
        self.assertIn("zoompan", graph)
        self.assertIn("1.000+0.045*on/135", graph)
        self.assertIn("fade=t=in:st=0:d=0.24:alpha=1", graph)
        self.assertIn("fade=t=out:st=4.260:d=0.24:alpha=1", graph)
        self.assertIn("overlay=0:0", graph)
        self.assertIn("format=yuv420p[v]", graph)
        self.assertIn("s=1080x1920", graph)

    def test_slide_filter_uses_its_own_input_label(self):
        self.assertIn("[1:v]", make_short.slide_filter(4.5, 1))
        self.assertIn("[3:v]", make_short.slide_filter(6.0, 3))
        self.assertIn("on/180", make_short.slide_filter(6.0, 3))

    def test_render_slide_clip_loops_paper_and_slide_and_encodes_h264(self):
        run = self._run(make_short.render_slide_clip, "slide.png", "paper.png",
                        "clip.mp4", 4.5)
        command = run.call_args.args[0]
        self.assertEqual(command.count("-loop"), 2)
        self.assertIn("paper.png", command)
        self.assertIn("slide.png", command)
        self.assertIn("-filter_complex", command)
        self.assertEqual(command[command.index("-c:v") + 1], "libx264")
        self.assertEqual(command[command.index("-pix_fmt") + 1], "yuv420p")
        self.assertEqual(command[command.index("-t") + 1], "4.500")

    def test_concat_lists_the_clips_without_re_encoding(self):
        with tempfile.TemporaryDirectory() as workdir:
            clips = [os.path.join(workdir, "clip_%d.mp4" % index) for index in range(1, 3)]
            for path in clips:
                with open(path, "wb") as handle:
                    handle.write(b"mp4")
            run = self._run(make_short.concat_clips, clips,
                            os.path.join(workdir, "video.mp4"))
            with open(os.path.join(workdir, "clips.txt"), encoding="utf-8") as handle:
                listing = handle.read()
        command = run.call_args.args[0]
        self.assertIn("-f", command)
        self.assertEqual(command[command.index("-f") + 1], "concat")
        self.assertEqual(command[command.index("-c") + 1], "copy")
        for path in clips:
            self.assertIn(os.path.abspath(path), listing)

    def test_mux_audio_copies_the_video_and_adds_aac(self):
        run = self._run(make_short.mux_audio, "video.mp4", "bed.m4a", "out.mp4", 24.0)
        command = run.call_args.args[0]
        self.assertEqual(command[command.index("-c:v") + 1], "copy")
        self.assertEqual(command[command.index("-c:a") + 1], "aac")
        self.assertIn("0:v", command)
        self.assertIn("1:a", command)
        self.assertEqual(command[command.index("-t") + 1], "24.000")

    def test_music_bed_keeps_the_dynamics_and_stops_at_twenty_four_seconds(self):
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
        self.assertIn("afade=t=out:st=22.40:d=1.60", graph)
        self.assertIn("atrim=0:24.000", graph)
        self.assertIn("alimiter", graph)
        self.assertNotIn("loudnorm", graph)
        self.assertIn("-stream_loop", command)

    def test_music_bed_without_a_file_is_silence(self):
        with tempfile.TemporaryDirectory() as workdir:
            run = self._run(make_short.build_music_bed, None,
                            os.path.join(workdir, "bed.m4a"))
        command = run.call_args.args[0]
        self.assertIn("anullsrc", command[command.index("-i") + 1])

    def test_render_video_encodes_each_slide_then_concatenates_and_muxes(self):
        order = []
        with tempfile.TemporaryDirectory() as workdir:
            slides = []
            for index in range(5):
                path = os.path.join(workdir, "slide_%d.png" % (index + 1))
                with open(path, "wb") as handle:
                    handle.write(b"png")
                slides.append(path)
            paper = os.path.join(workdir, "paper.png")
            with open(paper, "wb") as handle:
                handle.write(b"png")
            with mock.patch.object(make_short, "render_slide_clip",
                                   side_effect=lambda *a, **k: order.append(("clip", a[3]))), \
                    mock.patch.object(make_short, "concat_clips",
                                      side_effect=lambda *a, **k: order.append(("concat", 0)) or a[1]), \
                    mock.patch.object(make_short, "build_music_bed",
                                      side_effect=lambda *a, **k: order.append(("bed", 0)) or a[1]), \
                    mock.patch.object(make_short, "mux_audio",
                                      side_effect=lambda *a, **k: order.append(("mux", 0)) or a[2]):
                make_short.render_video(slides, paper, os.path.join(workdir, "out.mp4"),
                                        workdir=workdir)
        kinds = [kind for kind, _ in order]
        self.assertEqual(kinds, ["clip"] * 5 + ["concat", "bed", "mux"])
        self.assertEqual([value for kind, value in order if kind == "clip"],
                         [4.5, 4.5, 4.5, 4.5, 6.0])

    def test_preview_strip_puts_the_five_slides_side_by_side(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as workdir:
            frames = []
            for index in range(5):
                path = os.path.join(workdir, "f%d.png" % index)
                Image.new("RGB", (make_short.WIDTH, make_short.HEIGHT),
                          (index * 40, 20, 20)).save(path)
                frames.append(path)
            out = make_short.preview_strip(frames, os.path.join(workdir, "strip.png"))
            self.assertEqual(Image.open(out).size,
                             (make_short.WIDTH * 5 // 4, make_short.HEIGHT // 4))


# ---------------------------------------------------------------------------
# 수채화 일러스트 (Gemini 생성 -> 동봉 그림)
# ---------------------------------------------------------------------------
class ArtTests(unittest.TestCase):
    def _env(self, **extra):
        env = {key: value for key, value in os.environ.items()
               if key not in ("GEMINI_API_KEY", "SHORTS_AI_ART")}
        env.update(extra)
        return env

    def test_ai_art_follows_the_flag_and_the_key(self):
        with mock.patch.dict(os.environ, self._env(SHORTS_AI_ART="0",
                                                   GEMINI_API_KEY="k"), clear=True):
            self.assertFalse(make_short.ai_art_enabled())
        with mock.patch.dict(os.environ, self._env(SHORTS_AI_ART="1"), clear=True):
            self.assertTrue(make_short.ai_art_enabled())
        with mock.patch.dict(os.environ, self._env(), clear=True):
            self.assertFalse(make_short.ai_art_enabled())
        with mock.patch.dict(os.environ, self._env(GEMINI_API_KEY="k"), clear=True):
            self.assertTrue(make_short.ai_art_enabled())

    def test_the_five_fallback_illustrations_are_in_the_repo(self):
        self.assertEqual(len(make_short.FALLBACK_ART), 5)
        for path in make_short.FALLBACK_ART:
            self.assertTrue(os.path.isfile(path), path)
            self.assertGreater(os.path.getsize(path), 100_000, path)

    def test_fallback_art_cycles_through_the_five_files(self):
        paths = [make_short.fallback_art(index) for index in range(6)]
        self.assertEqual(paths[:5], list(make_short.FALLBACK_ART))
        self.assertEqual(paths[5], make_short.FALLBACK_ART[0])

    def test_art_prompts_use_the_given_scenes_or_build_five(self):
        story = make_short.curated_story(make_short.find_quote("kobe-work"))
        given = ["one", "two", "three", "four", "five"]
        self.assertEqual(make_short.art_prompts(dict(story, art=given)), given)
        built = make_short.art_prompts(story)
        self.assertEqual(len(built), 5)
        self.assertTrue(all(prompt.strip() for prompt in built))
        self.assertIn("basketball", built[0])

    def test_generate_art_is_off_unless_enabled(self):
        with mock.patch.dict(os.environ, self._env(SHORTS_AI_ART="0"), clear=True), \
                mock.patch.object(make_short.requests, "post",
                                  side_effect=AssertionError("must not call")):
            self.assertIsNone(make_short.generate_art("dawn run", "x.png"))

    def test_one_failed_generation_stops_further_attempts(self):
        failed = mock.MagicMock(status_code=500)
        failed.json.return_value = {}
        failed.text = "boom"
        with mock.patch.dict(os.environ, self._env(SHORTS_AI_ART="1",
                                                   GEMINI_API_KEY="k"), clear=True), \
                mock.patch.object(make_short, "_ART_STATE", {"failed": False}), \
                mock.patch.object(make_short.requests, "post", return_value=failed) as post:
            with mock.patch.object(make_short.time, "sleep"):
                self.assertIsNone(make_short.generate_art("dawn run", "/tmp/x.png"))
                first = post.call_count
                self.assertIsNone(make_short.generate_art("dawn run", "/tmp/y.png"))
                self.assertEqual(post.call_count, first)
                self.assertGreater(first, 0)

    def test_prepare_art_falls_back_when_generation_is_unavailable(self):
        story = make_short.curated_story(make_short.find_quote("kobe-work"))
        with tempfile.TemporaryDirectory() as workdir, \
                mock.patch.object(make_short, "generate_art", return_value=None):
            paths = make_short.prepare_art(story, workdir)
        self.assertEqual(paths, list(make_short.FALLBACK_ART))

    def test_prepare_art_keeps_the_generated_files(self):
        story = make_short.curated_story(make_short.find_quote("kobe-work"))
        with tempfile.TemporaryDirectory() as workdir, \
                mock.patch.object(make_short, "generate_art",
                                  side_effect=lambda prompt, out, **k: out):
            paths = make_short.prepare_art(story, workdir)
        self.assertTrue(all(path.startswith(workdir) for path in paths))
        self.assertEqual(len(paths), 5)


# ---------------------------------------------------------------------------
# 설명란
# ---------------------------------------------------------------------------
class CaptionTests(unittest.TestCase):
    def _story(self):
        return make_short.curated_story(make_short.find_quote("kobe-work"))

    def test_caption_carries_the_real_quote_author_and_principles(self):
        text = make_short.build_caption(self._story())
        self.assertIn("위대한 일은 노력과 끈기에서 나온다. 변명은 없다.", text)
        self.assertIn("— 코비 브라이언트 (Kobe Bryant) · 농구 · NBA 5회 우승", text)
        self.assertIn("1. 남들 자는 시간에 먼저 나가라 — 한 시간 먼저가 하루를 바꾼다", text)
        self.assertIn("4. 끝까지 해보고 말해라", text)
        self.assertIn("핵심 키워드: 노력 · 끈기 · 훈련", text)
        self.assertIn("#노력 #끈기 #훈련 #운동명언", text)
        self.assertIn("맘바 멘탈리티", text)

    def test_pure_motivation_caption_has_no_workout_answer_block(self):
        text = make_short.build_caption(self._story())
        self.assertNotIn("🎯", text)
        self.assertNotIn("자세·동작 이름", text)
        self.assertNotIn(make_short.DISCLAIMER, text)

    def test_workout_caption_keeps_the_answer_block_and_disclaimer(self):
        story = self._story()
        story.update({"answer": "스쿼트할 때 발목이 아프다면 배측굴곡 부족입니다.",
                      "pose": "월 앤클 스트레치(Wall Ankle Stretch)",
                      "muscles": "전경골근(Tibialis Anterior)"})
        text = make_short.build_caption(story)
        self.assertTrue(text.startswith("🎯 핵심 답: 스쿼트할 때"))
        self.assertIn("🏃 자세·동작 이름: 월 앤클 스트레치", text)
        self.assertIn(make_short.DISCLAIMER, text)

    def test_caption_has_no_link_or_subscribe_bait(self):
        text = make_short.build_caption(self._story())
        self.assertNotIn("https://", text)
        self.assertNotIn("구독", text)
        self.assertNotIn("블로그", text)

    def test_caption_lists_each_illustration_credit_once(self):
        story = self._story()
        story["images"] = [{"credit": "일러스트: 유엠스포츠 수채화"},
                           {"credit": "일러스트: 유엠스포츠 수채화"}]
        self.assertEqual(make_short.build_caption(story).count("일러스트: 유엠스포츠 수채화"), 1)

    def test_reels_caption_puts_the_title_first_and_clips_to_the_limit(self):
        caption = make_short.reels_caption("결코 굴하지 마라", "요약\n\n#버팀")
        self.assertTrue(caption.startswith("결코 굴하지 마라\n\n"))
        long = make_short.reels_caption("제목", "가" * 3000)
        self.assertEqual(len(long), make_short.IG_CAPTION_LIMIT)
        self.assertTrue(long.endswith("…"))

    def test_youtube_title_is_the_core_line_and_the_author(self):
        self.assertEqual(make_short.youtube_title(STORY),
                         "가장 어두운 밤도 끝난다 — 빅토르 위고")
        self.assertEqual(len(make_short.youtube_title({"title": "가" * 200})), 95)


# ---------------------------------------------------------------------------
# 최근 명언 기록 (블로그와 무관한 단독 파이프라인)
# ---------------------------------------------------------------------------
class QuoteStateTests(unittest.TestCase):
    def _state(self, workdir):
        return os.path.join(workdir, "recent_quotes.txt")

    def _story(self, quote_id):
        return make_short.curated_story(make_short.find_quote(quote_id))

    def test_first_run_has_no_history(self):
        with tempfile.TemporaryDirectory() as workdir:
            state = self._state(workdir)
            self.assertEqual(make_short.read_recent_quotes(state), [])
            self.assertFalse(make_short.already_published_today(state))

    def test_record_and_read_round_trip(self):
        with tempfile.TemporaryDirectory() as workdir:
            state = self._state(workdir)
            day = make_short.datetime.date(2026, 12, 8)
            make_short.record_quote(self._story("kobe-work"), state, day=day,
                                    url="https://youtu.be/abc")
            rows = make_short.read_recent_quotes(state)
            self.assertEqual(rows[0]["date"], "2026-12-08")
            self.assertEqual(rows[0]["id"], "kobe-work")
            self.assertEqual(rows[0]["author"], "코비 브라이언트")
            self.assertEqual(rows[0]["mood"], "quiet_grit")
            self.assertEqual(rows[0]["url"], "https://youtu.be/abc")
            self.assertEqual(make_short.recent_quote_ids(state), ["kobe-work"])
            self.assertEqual(make_short.recent_authors(state), ["코비 브라이언트"])
            self.assertTrue(make_short.already_published_today(state, day=day))
            self.assertFalse(make_short.already_published_today(
                state, day=day + make_short.datetime.timedelta(days=1)))

    def test_newer_record_comes_first_and_ids_do_not_duplicate(self):
        with tempfile.TemporaryDirectory() as workdir:
            state = self._state(workdir)
            day = make_short.datetime.date(2026, 12, 8)
            make_short.record_quote(self._story("hugo-night"), state,
                                    day=day - make_short.datetime.timedelta(days=1))
            make_short.record_quote(self._story("hugo-night"), state, day=day)
            rows = make_short.read_recent_quotes(state)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["date"], "2026-12-08")

    def test_history_is_capped(self):
        with tempfile.TemporaryDirectory() as workdir:
            state = self._state(workdir)
            day = make_short.datetime.date(2026, 12, 8)
            for index in range(make_short.STATE_LINE_LIMIT + 10):
                story = self._story(list(make_short.STORY_POOL)[index % len(make_short.STORY_POOL)])
                make_short.record_quote(story, state,
                                        day=day - make_short.datetime.timedelta(days=index))
            self.assertLessEqual(len(make_short.read_recent_quotes(state)),
                                 make_short.STATE_LINE_LIMIT)

    def test_authors_and_moods_are_limited_windows(self):
        with tempfile.TemporaryDirectory() as workdir:
            state = self._state(workdir)
            day = make_short.datetime.date(2026, 12, 8)
            for index, quote in enumerate([make_short.find_quote("ali-suffer"),
                                           make_short.find_quote("edison-perspiration")]):
                make_short.record_quote(quote, state,
                                        day=day - make_short.datetime.timedelta(days=index))
            self.assertEqual(make_short.recent_authors(state, limit=2),
                             ["토머스 에디슨", "무하마드 알리"])
            self.assertEqual(len(make_short.recent_moods(state)), 1)


class MainTests(unittest.TestCase):
    def test_dry_run_prints_the_story_and_caption_without_rendering(self):
        with mock.patch.object(make_short, "render",
                               side_effect=AssertionError("must not render")):
            code, output = run_capture(["--dry-run", "--quote-id", "hugo-night"])
        self.assertEqual(code, 0)
        payload = payload_of(output)
        self.assertEqual(payload["author"], "빅토르 위고")
        self.assertEqual(payload["title"], "가장 어두운 밤도 끝난다 — 빅토르 위고")
        self.assertEqual(payload["mood"], "warm_piano")
        self.assertEqual(payload["story_source"], "curated")
        self.assertEqual(len(payload["principles"]), 4)
        self.assertTrue(payload["cover"]["close"])
        self.assertTrue(payload["caption"])
        self.assertIn("#유엠스포츠", payload["caption"])
        self.assertEqual(payload["slides"], list(make_short.SLIDE_NAMES))
        self.assertEqual(payload["seconds"], make_short.DURATION)
        self.assertEqual(payload["slide_windows"], [[0.0, 4.5], [4.5, 9.0],
                                                     [9.0, 13.5], [13.5, 18.0],
                                                     [18.0, 24.0]])

    def test_dry_run_without_a_quote_id_picks_one_from_the_pool(self):
        code, output = run_capture(["--dry-run"])
        self.assertEqual(code, 0)
        payload = payload_of(output)
        self.assertIn(payload["quote_id"], [quote["id"] for quote in make_short.QUOTES])
        self.assertIn(payload["story_source"], ("curated", "gemini"))

    def test_dry_run_can_pick_by_mood(self):
        code, output = run_capture(["--dry-run", "--mood", "quiet_grit"])
        self.assertEqual(code, 0)
        payload = payload_of(output)
        self.assertEqual(payload["mood"], "quiet_grit")

    def test_a_quote_without_a_story_falls_back_to_a_curated_one(self):
        env = {key: value for key, value in os.environ.items() if key != "GEMINI_API_KEY"}
        with mock.patch.dict(os.environ, env, clear=True):
            code, output = run_capture(["--dry-run", "--quote-id",
                                        "churchill-never-give-in"])
        self.assertEqual(code, 0)
        payload = payload_of(output)
        self.assertNotEqual(payload["quote_id"], "churchill-never-give-in")
        self.assertEqual(payload["story_source"], "curated")

    def test_list_quotes_prints_the_whole_pool(self):
        code, output = run_capture(["--list-quotes"])
        self.assertEqual(code, 0)
        pool = json.loads(output)
        self.assertEqual(len(pool), len(make_short.QUOTES))
        self.assertEqual(set(pool[0]), {"id", "author", "mood", "title", "kill", "story"})
        self.assertTrue(any(item["story"] for item in pool))

    def test_main_writes_the_full_metadata(self):
        with tempfile.TemporaryDirectory() as workdir:
            out = os.path.join(workdir, "short.mp4")
            state = os.path.join(workdir, "recent_quotes.txt")
            captured = {}

            def render(story, out_path, workdir_, **kwargs):
                story["images"] = [{"credit": "일러스트: 유엠스포츠 수채화"}]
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
            self.assertIn("일러스트: 유엠스포츠 수채화", captured["description"])
            with open(os.path.splitext(out)[0] + ".json", encoding="utf-8") as handle:
                meta = json.load(handle)
            self.assertEqual(meta["quote_id"], "hugo-night")
            self.assertEqual(meta["mood"], "warm_piano")
            self.assertEqual(meta["story_source"], "curated")
            self.assertEqual(len(meta["principles"]), 4)
            self.assertEqual(meta["slide_windows"], [[0.0, 4.5], [4.5, 9.0],
                                                     [9.0, 13.5], [13.5, 18.0],
                                                     [18.0, 24.0]])
            self.assertEqual(meta["caption"], captured["description"])
            self.assertIn("일러스트: 유엠스포츠 수채화", meta["caption"])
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

    def test_second_upload_of_the_day_is_skipped_unless_forced(self):
        with tempfile.TemporaryDirectory() as workdir:
            state = os.path.join(workdir, "recent_quotes.txt")
            make_short.record_quote(make_short.curated_story(
                make_short.find_quote("hugo-night")), state,
                day=make_short.datetime.date.today(), url="https://youtu.be/today")
            out = os.path.join(workdir, "short.mp4")
            with mock.patch.object(make_short, "render",
                                   side_effect=AssertionError("must not render")):
                code, output = run_capture(["--upload", "--out", out,
                                            "--no-bgm", "--quote-state", state])
            self.assertEqual(code, 0)
            self.assertIn("[Skip] Already published today", output)
            self.assertFalse(os.path.exists(out))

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

    def test_upload_can_be_rendered_from_a_script_file(self):
        with tempfile.TemporaryDirectory() as workdir:
            out = os.path.join(workdir, "short.mp4")
            state = os.path.join(workdir, "recent_quotes.txt")
            path = story_file(workdir)
            captured = {}

            def fake_upload(video, title, description, tags, **kwargs):
                captured["title"] = title
                return "https://youtu.be/y", {"status": {"privacyStatus": "public"}}

            with mock.patch.object(make_short, "render", side_effect=fake_render), \
                    mock.patch.object(make_short, "upload_video", side_effect=fake_upload):
                code, _ = run_capture(["--upload", "--script", path, "--out", out,
                                       "--no-bgm", "--quote-state", state])
            self.assertEqual(code, 0)
            self.assertEqual(captured["title"], "가장 어두운 밤도 끝난다 — 빅토르 위고")
            self.assertEqual(make_short.recent_quote_ids(state), ["script-test"])

    def test_parser_accepts_the_new_flags(self):
        parser = make_short.build_parser()
        args = parser.parse_args(["--quote-id", "hugo-night"])
        self.assertEqual(args.seconds, make_short.DURATION)
        self.assertFalse(args.reels)
        self.assertFalse(args.list_quotes)
        args = parser.parse_args(["--mood", "epic_orchestra", "--preview-strip", "strip.png",
                                  "--seconds", "20", "--force", "--quote-state", "x.txt"])
        self.assertEqual(args.mood, "epic_orchestra")
        self.assertEqual(args.preview_strip, "strip.png")
        self.assertTrue(args.force)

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

    def test_main_publishes_the_same_file_to_reels_with_the_quote_caption(self):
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
        self.assertIn("/61596876766579/video_reels", posts[0][0])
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


if __name__ == "__main__":
    unittest.main()
