"""Unit tests for make_short.py (no network, no ffmpeg, no upload).

Run from the repository root:
    python3 -m unittest discover -s tests -v
"""

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import make_short  # noqa: E402

QUOTE = "숨이 차오를 때가\n네가 강해지는 순간이다"


def script_file(workdir, data=None):
    path = os.path.join(workdir, "script.json")
    payload = {"title": "숨이 차오를 때가 네가 강해지는 순간이다", "quote": QUOTE,
               "sub": "오늘도, 한 번 더", "tags": ["운동명언", "꾸준함"]}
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


class QuoteTests(unittest.TestCase):
    def test_normalize_quote_splits_one_long_line_in_two_balanced_lines(self):
        lines = make_short.normalize_quote("어제와 같은 하루가 내일의 기록을 만든다")
        self.assertEqual(len(lines), 2)
        self.assertEqual(" ".join(lines), "어제와 같은 하루가 내일의 기록을 만든다")
        for line in lines:
            self.assertLessEqual(len(line), make_short.MAX_LINE_CHARS)

    def test_normalize_quote_keeps_the_models_line_breaks(self):
        self.assertEqual(make_short.normalize_quote(QUOTE),
                         ["숨이 차오를 때가", "네가 강해지는 순간이다"])

    def test_normalize_quote_strips_hashtags_quotes_and_final_period(self):
        self.assertEqual(make_short.normalize_quote('"꾸준함이 답이다." #명언 #운동'),
                         ["꾸준함이 답이다"])

    def test_normalize_quote_caps_length_and_lines(self):
        lines = make_short.normalize_quote("가나다라마바사 " * 12)
        self.assertLessEqual(len(lines), 3)
        self.assertLessEqual(len(" ".join(lines)), make_short.MAX_QUOTE_CHARS)

    def test_parse_script_json_reads_quote_sub_tags_and_queries(self):
        raw = ("설명입니다\n```json\n" + json.dumps({
            "title": "T", "quote": "숨이 차오를 때가\\n네가 강해지는 순간이다",
            "sub": "오늘도, 한 번 더", "tags": ["#운동명언", "꾸준함"],
            "answer": "숨이 찰 때가 심폐가 커지는 구간입니다.",
            "pose": "인터벌 러닝(Interval Running)",
            "muscles": "대퇴사두근(Quadriceps), 둔근(Gluteus)",
            "photo_queries": ["runner starting blocks", "boxer training gym"],
        }, ensure_ascii=False) + "\n```")
        data = make_short.parse_script_json(raw)
        self.assertIsNotNone(data)
        self.assertEqual(data["quote_lines"], ["숨이 차오를 때가", "네가 강해지는 순간이다"])
        self.assertEqual(data["tags"], ["운동명언", "꾸준함"])
        self.assertEqual(data["photo_queries"],
                         ["runner starting blocks", "boxer training gym"])
        self.assertEqual(data["pose"], "인터벌 러닝(Interval Running)")
        self.assertEqual(data["muscles"], "대퇴사두근(Quadriceps), 둔근(Gluteus)")
        self.assertIn("심폐가 커지는 구간", data["answer"])

    def test_parse_script_json_accepts_a_list_of_lines(self):
        data = make_short.parse_script_json(json.dumps(
            {"quote_lines": ["완벽한 하루 말고", "꾸준한 하루를 골라라"]}, ensure_ascii=False))
        self.assertEqual(data["quote_lines"], ["완벽한 하루 말고", "꾸준한 하루를 골라라"])
        self.assertEqual(data["title"], "완벽한 하루 말고 꾸준한 하루를 골라라")

    def test_parse_script_json_rejects_garbage_and_empty_quotes(self):
        self.assertIsNone(make_short.parse_script_json("no json here"))
        self.assertIsNone(make_short.parse_script_json('{"title": "x"}'))
        self.assertIsNone(make_short.parse_script_json('{"quote": "   "}'))

    def test_load_script_requires_a_quote(self):
        with tempfile.TemporaryDirectory() as workdir:
            path = os.path.join(workdir, "bare.json")
            with open(path, "w", encoding="utf-8") as handle:
                json.dump({"title": "x"}, handle)
            with self.assertRaises(ValueError):
                make_short.load_script(path)

    def test_youtube_title_is_one_line_and_clipped(self):
        self.assertEqual(make_short.youtube_title({"quote": QUOTE}),
                         "숨이 차오를 때가 네가 강해지는 순간이다")
        self.assertEqual(len(make_short.youtube_title({"title": "가" * 200})), 95)

    def test_youtube_title_carries_the_pose_name(self):
        title = make_short.youtube_title({"title": "숨이 차오를 때가 네가 강해지는 순간이다",
                                          "pose": "인터벌 러닝(Interval Running)"})
        self.assertEqual(title,
                         "숨이 차오를 때가 네가 강해지는 순간이다 | 인터벌 러닝(Interval Running)")
        # 이미 들어 있으면 두 번 붙이지 않는다
        self.assertEqual(make_short.youtube_title(
            {"title": "인터벌 러닝", "pose": "인터벌 러닝"}), "인터벌 러닝")

    def test_prompt_asks_for_a_short_quote_and_no_narration(self):
        prompt = make_short.QUOTE_PROMPT
        for token in ("8초", "20~35자", "말소리는 없다", "해시태그", "photo_queries",
                      "유명인 명언을 그대로 옮기지 않고", "AI 말투 금지"):
            self.assertIn(token, prompt)
        # 설명란에서 답을 닫는 규칙(증상 → 결론 · 자세 이름 · 근육 이름)
        for token in ("[설명란", "answer", "pose", "muscles", "명사",
                      "증상에 대한 명확한 결론", "자세·동작의 정확한 이름",
                      "관련 근육·관절 명칭"):
            self.assertIn(token, prompt)
        self.assertNotIn("sentences", prompt)
        self.assertNotIn("대본", prompt)
        self.assertNotIn("visual_types", prompt)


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
        self.assertEqual(make_short.fit_font_size(["가" * 10], measure=measure), 94)
        self.assertEqual(make_short.fit_font_size(["가" * 40], measure=measure),
                         make_short.MIN_FONT_SIZE)

    def test_text_layer_is_a_full_frame_with_ink_in_the_lower_third(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as workdir:
            path = os.path.join(workdir, "text.png")
            make_short.render_text_layer({"quote": QUOTE}, path)
            image = Image.open(path)
            self.assertEqual(image.size, (make_short.WIDTH, make_short.HEIGHT))
            top, bottom = image.split()[3].getbbox()[1], image.split()[3].getbbox()[3]
        self.assertGreater(top, make_short.HEIGHT * 0.5)
        self.assertLess(bottom, make_short.HEIGHT * 0.95)

    def test_two_lines_use_more_vertical_space_than_one(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as workdir:
            one = os.path.join(workdir, "one.png")
            two = os.path.join(workdir, "two.png")
            make_short.render_text_layer({"quote": "완벽한 하루 말고"}, one)
            make_short.render_text_layer({"quote": QUOTE}, two)
            one_box = Image.open(one).split()[3].getbbox()
            two_box = Image.open(two).split()[3].getbbox()
        self.assertGreater(two_box[3] - two_box[1], one_box[3] - one_box[1])

    def test_text_layer_draws_the_brand_mark_and_an_optional_sub_line(self):
        from PIL import Image

        def ink_at(image, y, height=40):
            alpha = image.split()[3]
            return sum(1 for x in range(0, make_short.WIDTH, 2)
                       for row in range(y, min(y + height, make_short.HEIGHT))
                       if alpha.getpixel((x, row)) > 40)

        with tempfile.TemporaryDirectory() as workdir:
            plain = os.path.join(workdir, "plain.png")
            full = os.path.join(workdir, "full.png")
            make_short.render_text_layer({"quote": QUOTE}, plain)
            make_short.render_text_layer({"quote": QUOTE, "sub": "오늘도, 한 번 더"}, full)
            plain_image, full_image = Image.open(plain), Image.open(full)
        brand_y = int(make_short.HEIGHT * make_short.BRAND_Y) - 20
        sub_y = int(make_short.HEIGHT * make_short.SUB_Y) - 20
        self.assertGreater(ink_at(plain_image, brand_y), 50)
        self.assertGreater(ink_at(full_image, sub_y), 50)
        self.assertEqual(ink_at(plain_image, sub_y), 0)

    def test_text_layer_needs_a_quote(self):
        with tempfile.TemporaryDirectory() as workdir:
            with self.assertRaises(ValueError):
                make_short.render_text_layer({}, os.path.join(workdir, "x.png"))


class CaptionTests(unittest.TestCase):
    def test_caption_puts_the_answer_pose_and_muscles_on_top(self):
        text = make_short.build_caption({
            "quote": QUOTE, "sub": "오늘도, 한 번 더",
            "answer": "스쿼트할 때 발목이 아프다면 발목 배측굴곡이 부족한 것입니다.",
            "pose": "월 앤클 스트레치(Wall Ankle Stretch)",
            "muscles": "전경골근(Tibialis Anterior), 비복근(Gastrocnemius)",
            "tags": ["운동명언", "꾸준함"], "images": [{"credit": "사진: Pexels / Jane"}],
        })
        self.assertTrue(text.startswith("🎯 핵심 답: 스쿼트할 때 발목이 아프다면"))
        self.assertIn("\n🏃 자세·동작 이름: 월 앤클 스트레치(Wall Ankle Stretch)", text)
        self.assertIn("\n💪 관련 근육·부위: 전경골근(Tibialis Anterior)", text)
        # 답 블록이 문구보다 위에 온다
        self.assertLess(text.index("🎯 핵심 답"), text.index("숨이 차오를 때가"))
        self.assertIn("오늘도, 한 번 더", text)
        self.assertIn("#운동명언 #꾸준함", text)
        self.assertIn("사진: Pexels / Jane", text)
        self.assertIn(make_short.DISCLAIMER, text)
        self.assertNotIn("https://", text)
        self.assertNotIn("구독", text)

    def test_caption_without_an_answer_still_reads_cleanly(self):
        text = make_short.build_caption({"quote": QUOTE, "tags": ["꾸준함"]})
        self.assertTrue(text.startswith("숨이 차오를 때가"))
        self.assertNotIn("🎯", text)
        self.assertNotIn("자세·동작 이름", text)
        self.assertIn("#꾸준함", text)
        self.assertIn(make_short.DISCLAIMER, text)

    def test_caption_keeps_only_the_fields_the_model_filled(self):
        text = make_short.build_caption({"quote": QUOTE, "pose": "힙 힌지(Hip Hinge)"})
        self.assertIn("🏃 자세·동작 이름: 힙 힌지(Hip Hinge)", text)
        self.assertNotIn("🎯", text)
        self.assertNotIn("💪", text)

    def test_caption_without_credit_has_no_photo_line(self):
        text = make_short.build_caption({"quote": QUOTE, "tags": ["꾸준함"],
                                         "images": [{"credit": ""}]})
        self.assertNotIn("사진:", text)
        self.assertIn("#꾸준함", text)

    def test_caption_lists_each_credit_once(self):
        text = make_short.build_caption({
            "quote": QUOTE, "tags": [],
            "images": [{"credit": "사진: Pexels / A"}, {"credit": "사진: Pexels / A"}],
        })
        self.assertEqual(text.count("사진: Pexels / A"), 1)

    def test_reels_caption_clips_to_the_limit(self):
        long = make_short.reels_caption("제목", "가" * 3000)
        self.assertEqual(len(long), make_short.IG_CAPTION_LIMIT)
        self.assertTrue(long.endswith("…"))


class FrameMathTests(unittest.TestCase):
    def test_one_photo_fills_the_whole_clip(self):
        self.assertEqual(make_short.photo_durations(1), [8.0])

    def test_two_photos_overlap_by_the_crossfade(self):
        durations = make_short.photo_durations(2)
        self.assertEqual(durations, [4.3, 4.3])
        offsets = make_short.clip_offsets(durations)
        self.assertAlmostEqual(offsets[1], 3.7)
        total = durations[-1] + offsets[-1]
        self.assertAlmostEqual(total, 8.0)


class CommandTests(unittest.TestCase):
    """ffmpeg 호출 인자만 확인한다(실제 인코딩 없음)."""

    def _run(self, func, *args, **kwargs):
        with mock.patch.object(make_short.subprocess, "run") as run:
            func(*args, **kwargs)
        return run

    def test_music_bed_fades_in_and_out_and_stops_at_eight_seconds(self):
        with tempfile.TemporaryDirectory() as workdir:
            bgm = os.path.join(workdir, "bgm.mp3")
            with open(bgm, "wb") as handle:
                handle.write(b"mp3")
            run = self._run(make_short.build_music_bed, bgm,
                            os.path.join(workdir, "bed.m4a"))
        command = run.call_args.args[0]
        graph = command[command.index("-filter_complex") + 1]
        self.assertIn("afade=t=in:st=0:d=1.00", graph)
        self.assertIn("silenceremove=start_periods=1", graph)
        self.assertIn("afade=t=out:st=6.00:d=2.00", graph)
        self.assertIn("atrim=0:8.000", graph)
        self.assertIn("loudnorm", graph)
        self.assertEqual(command[command.index("-t") + 1], "8.000")
        self.assertIn("-stream_loop", command)

    def test_music_bed_without_a_file_is_silence(self):
        with tempfile.TemporaryDirectory() as workdir:
            run = self._run(make_short.build_music_bed, None,
                            os.path.join(workdir, "bed.m4a"))
        command = run.call_args.args[0]
        self.assertIn("anullsrc", command[command.index("-i") + 1])

    def test_burn_overlays_the_text_png_with_an_alpha_fade(self):
        with tempfile.TemporaryDirectory() as workdir:
            run = self._run(make_short.burn_and_mux, "base.mp4", "bed.m4a",
                            os.path.join(workdir, "text.png"),
                            os.path.join(workdir, "out.mp4"))
        command = run.call_args.args[0]
        graph = command[command.index("-filter_complex") + 1]
        self.assertIn("fade=t=in:st=0.15:d=0.70:alpha=1", graph)
        self.assertIn("fade=t=out:st=7.05:d=0.70:alpha=1", graph)
        self.assertIn("overlay=0:0", graph)
        self.assertEqual(command[command.index("-map") + 1], "[v]")
        self.assertIn("2:a", command)
        self.assertEqual(command[command.index("-t") + 1], "8.000")

    def test_backdrop_zooms_in_slowly_over_the_whole_clip(self):
        run = self._run(make_short.render_backdrop, "photo.jpg", 8.0, "clip.mp4",
                        gradient="gradient.png")
        command = run.call_args.args[0]
        graph = command[command.index("-filter_complex") + 1]
        self.assertIn("zoompan", graph)
        self.assertIn("min(1+0.000292*on,1.070)", graph)
        self.assertIn("eq=saturation", graph)
        self.assertEqual(command[command.index("-frames:v") + 1], "240")

    def test_backdrop_without_a_photo_is_a_dark_card(self):
        run = self._run(make_short.render_backdrop, None, 8.0, "clip.mp4")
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


class PhotoSelectionTests(unittest.TestCase):
    def _photo(self, url, credit="사진: Pexels / Jane"):
        return {"url": url, "credit": credit, "alt": "", "fit": "cover"}

    def test_pick_photos_takes_one_per_query_and_skips_repeats(self):
        asked = []

        def fake_search(query, count=4, timeout=15):
            asked.append(query)
            return [self._photo("https://img/" + query.replace(" ", "-") + ".jpg")]

        with mock.patch.object(make_short, "search_stock_photos", side_effect=fake_search):
            photos = make_short.pick_photos(["runner blocks", "boxer gym"], count=1)
        self.assertEqual(len(photos), 1)
        self.assertEqual(asked, ["runner blocks"])
        self.assertIn("runner-blocks", photos[0]["url"])

    def test_pick_photos_respects_the_count_and_falls_back(self):
        calls = []

        def fake_search(query, count=4, timeout=15):
            calls.append(query)
            return [self._photo("https://img/" + query.replace(" ", "-") + ".jpg")]

        with mock.patch.object(make_short, "search_stock_photos", side_effect=fake_search):
            photos = make_short.pick_photos(["runner blocks"], count=2)
        self.assertEqual(len(photos), 2)
        self.assertIn(make_short.FALLBACK_PHOTO_QUERIES[0], calls)

    def test_pick_photos_returns_nothing_when_no_source_answers(self):
        with mock.patch.object(make_short, "search_stock_photos", return_value=[]):
            self.assertEqual(make_short.pick_photos(["runner"], count=1), [])

    def test_stock_query_chain_shortens_long_queries(self):
        self.assertEqual(make_short.normalize_stock_query("person holding lower back"),
                         "person holding lower back")
        self.assertEqual(make_short.stock_query_chain("person holding lower back"),
                         ["person holding lower back", "lower back"])
        self.assertEqual(make_short.shorten_stock_query(
            "athlete heels lifting barbell squat"), "barbell squat")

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

    def test_commons_skips_noncommercial_licences_and_prefers_tall_photos(self):
        def page(title, licence, width, height, url):
            return {"title": title, "imageinfo": [{
                "width": width, "height": height, "thumburl": url,
                "extmetadata": {"LicenseShortName": {"value": licence},
                                "Artist": {"value": "Someone"}}}]}

        body = {"query": {"pages": {
            "1": page("File:nc.jpg", "CC BY-NC 4.0", 2000, 3000, "https://x/nc.jpg"),
            "2": page("File:wide.jpg", "CC0", 3000, 2000, "https://x/wide.jpg"),
            "3": page("File:tall.jpg", "CC0", 2000, 3000, "https://x/tall.jpg"),
        }}}
        response = mock.MagicMock(status_code=200)
        response.json.return_value = body
        with mock.patch.object(make_short.requests, "get", return_value=response):
            images = make_short.search_commons("runner", 4)
        self.assertEqual([image["url"] for image in images],
                         ["https://x/tall.jpg", "https://x/wide.jpg"])
        self.assertIn("Wikimedia Commons", images[0]["credit"])
        self.assertIn("CC0", images[0]["credit"])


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


class DuplicateUploadTests(unittest.TestCase):
    """같은 글을 두 번 올리지 않는 상태 파일 동작 (업로드/렌더는 모두 모의 처리)."""

    OLD_URL = "https://curiousmantor.blogspot.com/2026/12/old-post.html"
    NEW_URL = "https://curiousmantor.blogspot.com/2026/12/new-post.html"

    def _post(self, url):
        return {"title": "Test post", "url": url,
                "published": "2026-12-07T00:00:00+09:00", "html": "<p>본문</p>"}

    def _state_file(self, workdir, url=None):
        path = os.path.join(workdir, "last_short_url.txt")
        if url is not None:
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(url + "\n")
        return path

    def _fake_render(self, script, post, out_path, workdir_, **kwargs):
        with open(out_path, "wb") as handle:
            handle.write(b"video")
        return out_path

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
                                      side_effect=AssertionError("must not upload")), \
                    mock.patch.object(make_short, "generate_script",
                                      side_effect=AssertionError("must not call the model")):
                code, output = run_capture(["--upload", "--out", out, "--state-file", state])
            self.assertEqual(code, 0)
            self.assertIn("[Skip] Already uploaded for " + self.OLD_URL, output)
            self.assertFalse(os.path.exists(out))

    def test_main_new_post_renders_and_records_url_after_upload(self):
        with tempfile.TemporaryDirectory() as workdir:
            state = self._state_file(workdir, self.OLD_URL)
            out = os.path.join(workdir, "short.mp4")
            script = script_file(workdir)
            with mock.patch.object(make_short, "fetch_posts",
                                   return_value=[self._post(self.NEW_URL)]), \
                    mock.patch.object(make_short, "render", side_effect=self._fake_render), \
                    mock.patch.object(make_short, "upload_video",
                                      return_value=("https://youtu.be/abc",
                                                    {"status": {"privacyStatus": "private"}})):
                code, output = run_capture(["--upload", "--script", script, "--out", out,
                                            "--no-bgm", "--state-file", state])
            self.assertEqual(code, 0)
            self.assertIn("[Upload] https://youtu.be/abc", output)
            self.assertEqual(make_short.read_last_url(state), self.NEW_URL)

    def test_main_force_renders_the_recorded_post(self):
        with tempfile.TemporaryDirectory() as workdir:
            state = self._state_file(workdir, self.OLD_URL)
            out = os.path.join(workdir, "short.mp4")
            script = script_file(workdir)
            uploaded = []

            def fake_upload(*args, **kwargs):
                uploaded.append(True)
                return "https://youtu.be/force", {"status": {"privacyStatus": "private"}}

            with mock.patch.object(make_short, "fetch_posts",
                                   return_value=[self._post(self.OLD_URL)]), \
                    mock.patch.object(make_short, "render", side_effect=self._fake_render), \
                    mock.patch.object(make_short, "upload_video", side_effect=fake_upload):
                code, _ = run_capture(["--upload", "--force", "--script", script,
                                       "--out", out, "--no-bgm", "--state-file", state])
            self.assertEqual(code, 0)
            self.assertEqual(uploaded, [True])
            self.assertEqual(make_short.read_last_url(state), self.OLD_URL)

    def test_main_without_upload_keeps_state_untouched(self):
        with tempfile.TemporaryDirectory() as workdir:
            state = self._state_file(workdir, self.OLD_URL)
            out = os.path.join(workdir, "short.mp4")
            script = script_file(workdir)
            with mock.patch.object(make_short, "fetch_posts",
                                   return_value=[self._post(self.NEW_URL)]), \
                    mock.patch.object(make_short, "render", side_effect=self._fake_render), \
                    mock.patch.object(make_short, "upload_video",
                                      side_effect=AssertionError("must not upload")):
                code, _ = run_capture(["--script", script, "--out", out,
                                       "--no-bgm", "--state-file", state])
            self.assertEqual(code, 0)
            self.assertEqual(make_short.read_last_url(state), self.OLD_URL)


class MainTests(unittest.TestCase):
    def test_dry_run_prints_the_quote_and_caption_without_rendering(self):
        with tempfile.TemporaryDirectory() as workdir:
            script = script_file(workdir)
            post = {"title": "글", "url": "https://example.com/p",
                    "published": "2026-12-07T00:00:00+09:00", "html": "<p>본문</p>"}
            with mock.patch.object(make_short, "fetch_posts", return_value=[post]), \
                    mock.patch.object(make_short, "render",
                                      side_effect=AssertionError("must not render")):
                code, output = run_capture(["--dry-run", "--script", script])
        self.assertEqual(code, 0)
        payload = json.loads(output[output.index("{"):])
        self.assertEqual(payload["quote"], ["숨이 차오를 때가", "네가 강해지는 순간이다"])
        self.assertEqual(payload["title"], "숨이 차오를 때가 네가 강해지는 순간이다")
        self.assertIn("#운동명언", payload["caption"])

    def test_main_writes_the_caption_and_quote_into_the_meta_file(self):
        with tempfile.TemporaryDirectory() as workdir:
            out = os.path.join(workdir, "short.mp4")
            script = script_file(workdir)
            captured = {}

            def fake_render(script, post, out_path, workdir_, **kwargs):
                script["images"] = [{"url": "x.jpg", "credit": "사진: Pexels / Jane"}]
                with open(out_path, "wb") as handle:
                    handle.write(b"video")
                return out_path

            def fake_upload(video, title, description, tags, **kwargs):
                captured["description"] = description
                captured["tags"] = tags
                return "https://youtu.be/x", {"status": {"privacyStatus": "private"}}

            post = {"title": "글", "url": "https://example.com/post",
                    "published": "2026-12-07T00:00:00+09:00", "html": "<p>본문</p>"}
            with mock.patch.object(make_short, "fetch_posts", return_value=[post]), \
                    mock.patch.object(make_short, "render", side_effect=fake_render), \
                    mock.patch.object(make_short, "upload_video", side_effect=fake_upload):
                code, _ = run_capture(["--upload", "--script", script, "--out", out,
                                       "--no-bgm", "--state-file",
                                       os.path.join(workdir, "state.txt")])
            self.assertEqual(code, 0)
            self.assertIn("사진: Pexels / Jane", captured["description"])
            self.assertEqual(captured["tags"], ["운동명언", "꾸준함"])
            with open(os.path.splitext(out)[0] + ".json", encoding="utf-8") as handle:
                meta = json.load(handle)
            self.assertIn("사진: Pexels / Jane", meta["caption"])
            self.assertEqual(meta["quote"], ["숨이 차오를 때가", "네가 강해지는 순간이다"])

    def test_parser_accepts_the_new_flags(self):
        parser = make_short.build_parser()
        args = parser.parse_args(["--script", "x.json"])
        self.assertEqual(args.seconds, make_short.DURATION)
        self.assertEqual(args.photos, 1)
        self.assertFalse(args.reels)
        args = parser.parse_args(["--script", "x.json", "--photos", "2", "--seconds", "10",
                                  "--force", "--state-file", "s.txt"])
        self.assertEqual(args.photos, 2)
        self.assertEqual(args.seconds, 10)
        self.assertTrue(args.force)
        self.assertEqual(args.state_file, "s.txt")


class GenerateScriptTests(unittest.TestCase):
    """설명란 답이 비어 오면 한 번 더 요구하고, 그래도 비면 경고를 남긴다."""

    POST = {"title": "일어날 때 엉덩이가 찌릿", "url": "https://example.com/p",
            "html": "<p>고관절이 뒤로 비틀리며 통증이 생깁니다.</p>"}
    FULL = {"title": "T", "quote": "아침의 그 찌릿함은\n고관절이 보내는 신호다",
            "answer": "일어날 때 엉덩이가 찌릿하면 고관절이 뒤로 비틀린 것입니다.",
            "pose": "힙 힌지(Hip Hinge)", "muscles": "대둔근(Gluteus Maximus)"}
    BARE = {"title": "T", "quote": "아침의 그 찌릿함은\n고관절이 보내는 신호다"}

    def _caller(self, payloads):
        calls = []

        def caller(prompt):
            calls.append(prompt)
            return json.dumps(payloads[min(len(calls) - 1, len(payloads) - 1)],
                              ensure_ascii=False)

        return caller, calls

    def test_generate_script_returns_when_the_answer_fields_are_filled(self):
        caller, calls = self._caller([self.FULL])
        with mock.patch.object(make_short, "_call_anthropic", caller):
            data = make_short.generate_script(self.POST)
        self.assertEqual(len(calls), 1)
        self.assertEqual(data["pose"], "힙 힌지(Hip Hinge)")
        self.assertEqual(data["post_url"], "https://example.com/p")

    def test_generate_script_asks_again_when_the_answer_fields_are_missing(self):
        caller, calls = self._caller([self.BARE, self.FULL])
        buffer = io.StringIO()
        with mock.patch.object(make_short, "_call_anthropic", caller), redirect_stdout(buffer):
            data = make_short.generate_script(self.POST)
        self.assertEqual(len(calls), 2)
        self.assertIn("answer·pose·muscles가 비어 있었다", calls[1])
        self.assertEqual(data["answer"], self.FULL["answer"])
        self.assertEqual(buffer.getvalue(), "")

    def test_generate_script_warns_but_keeps_the_post_when_still_missing(self):
        caller, calls = self._caller([self.BARE])
        buffer = io.StringIO()
        with mock.patch.object(make_short, "_call_anthropic", caller), redirect_stdout(buffer):
            data = make_short.generate_script(self.POST)
        self.assertEqual(len(calls), 2)
        self.assertIn("설명란 답이 비었습니다", buffer.getvalue())
        self.assertEqual(data["quote_lines"], ["아침의 그 찌릿함은", "고관절이 보내는 신호다"])


class TextModelTests(unittest.TestCase):
    """문구 생성: 503/429 순간 장애는 기다렸다 다시, 404(모델 없음)는 다음 모델로."""

    OK_BODY = {"candidates": [{"content": {"parts": [
        {"text": '{"title": "T", "quote": "한 문장입니다"}'}]}}]}

    def _ok(self):
        response = mock.MagicMock(status_code=200)
        response.json.return_value = self.OK_BODY
        return response

    def test_gemini_waits_and_retries_after_503(self):
        busy = mock.MagicMock(status_code=503, text="Service Unavailable")
        responses = [busy, self._ok()]
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}), \
                mock.patch.object(make_short.requests, "post",
                                  side_effect=lambda *a, **k: responses.pop(0)), \
                mock.patch.object(make_short.time, "sleep") as sleep:
            text = make_short._call_gemini("prompt")
        self.assertIn("quote", text)
        self.assertTrue(sleep.called)

    def test_gemini_moves_to_the_next_model_on_404(self):
        calls = []

        def fake_post(url, **kwargs):
            calls.append(url)
            resp = mock.MagicMock(status_code=404, text="model not found")
            if "gemini-2.5-flash-lite" in url:
                return self._ok()
            resp.raise_for_status.side_effect = make_short.requests.HTTPError(
                response=resp)
            return resp

        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}), \
                mock.patch.object(make_short.requests, "post", side_effect=fake_post):
            text = make_short._call_gemini("prompt")
        self.assertIn("quote", text)
        self.assertEqual(len(calls), 3)
        self.assertIn("gemini-2.5-flash-lite", calls[-1])

    def test_gemini_returns_empty_without_key(self):
        env = {k: v for k, v in os.environ.items() if k != "GEMINI_API_KEY"}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(make_short._call_gemini("prompt"), "")

    def test_anthropic_uses_current_model_and_reads_the_text_block(self):
        """claude-sonnet-4-5는 2026-11-30 종료 → claude-sonnet-5-5. thinking 블록 먼저 와도 글만 읽는다."""
        response = mock.MagicMock(status_code=200)
        response.json.return_value = {"content": [
            {"type": "thinking", "thinking": "", "signature": "sig"},
            {"type": "text", "text": '{"quote": "한 문장입니다"}'},
        ]}
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "test-key"}), \
                mock.patch.object(make_short.requests, "post", return_value=response) as post:
            text = make_short._call_anthropic("prompt")
        self.assertIn("quote", text)
        sent = post.call_args.kwargs["json"]
        self.assertEqual(sent["model"], os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-5"))
        self.assertNotIn("temperature", sent)


class ReelsUploadTests(unittest.TestCase):
    """유튜브에 올린 MP4를 유엠스포츠 인스타(@umsportskorea) 릴스로 올리는 경로."""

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

    def test_caption_puts_title_first_and_clips_to_the_limit(self):
        caption = make_short.reels_caption("발목이 아픈 진짜 이유", "요약 문장\n\n#발목")
        self.assertTrue(caption.startswith("발목이 아픈 진짜 이유\n\n"))
        self.assertIn("#발목", caption)

    def test_container_asks_for_a_resumable_reel(self):
        response = self._response(payload={"id": "c-1", "uri": "https://rupload.facebook.com/ig-api-upload/v23.0/c-1"})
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
        response = self._response(status=400, payload={"error": {"message": "Permission denied", "code": 10}})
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
        posts = [self._response(payload={"id": "c-9", "uri": "https://rupload.facebook.com/ig-api-upload/v23.0/c-9"}),
                 self._response(payload={"id": "1789"})]
        gets = [self._response(payload={"status_code": "FINISHED"})]
        buffer = io.StringIO()
        with tempfile.TemporaryDirectory() as workdir:
            video = self._video(workdir)
            with mock.patch.dict(os.environ, self.ENV, clear=True), \
                    mock.patch.object(make_short.requests, "post", side_effect=posts) as post, \
                    mock.patch.object(make_short.requests, "get", side_effect=gets), \
                    mock.patch.object(make_short.http.client, "HTTPSConnection", self._fake_https_connection()), \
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
            script = script_file(workdir)
            reel_calls = []

            def fake_reel(video_path, caption, **kwargs):
                reel_calls.append((video_path, caption))
                return "17890000000000000"

            post = {"title": "t", "url": "https://curiousmantor.blogspot.com/2026/12/reel.html",
                    "published": "2026-12-07T00:00:00+09:00", "html": "<p>본문</p>"}
            with mock.patch.object(make_short, "fetch_posts", return_value=[post]), \
                    mock.patch.object(make_short, "render", side_effect=fake_render), \
                    mock.patch.object(make_short, "upload_video",
                                      return_value=("https://youtu.be/abc", {"status": {"privacyStatus": "private"}})), \
                    mock.patch.object(make_short, "upload_reel", side_effect=fake_reel), \
                    mock.patch.dict(os.environ, self.ENV, clear=True):
                code, _ = run_capture(["--upload", "--reels", "--script", script, "--out", out,
                                       "--no-bgm", "--state-file",
                                       os.path.join(workdir, "state.txt")])
            self.assertEqual(code, 0)
            self.assertEqual(len(reel_calls), 1)
            self.assertEqual(reel_calls[0][0], out)
            self.assertTrue(reel_calls[0][1].startswith("숨이 차오를 때가"))
            self.assertIn("#운동명언", reel_calls[0][1])
            with open(os.path.join(workdir, "short.json"), encoding="utf-8") as handle:
                meta = json.load(handle)
            self.assertEqual(meta["reels"]["id"], "17890000000000000")

    def test_main_keeps_youtube_result_when_reels_fails(self):
        with tempfile.TemporaryDirectory() as workdir:
            out = os.path.join(workdir, "short.mp4")
            script = script_file(workdir)
            post = {"title": "t", "url": "https://curiousmantor.blogspot.com/2026/12/reel2.html",
                    "published": "2026-12-07T00:00:00+09:00", "html": "<p>본문</p>"}
            state = os.path.join(workdir, "state.txt")
            with mock.patch.object(make_short, "fetch_posts", return_value=[post]), \
                    mock.patch.object(make_short, "render", side_effect=fake_render), \
                    mock.patch.object(make_short, "upload_video",
                                      return_value=("https://youtu.be/abc", {"status": {"privacyStatus": "private"}})), \
                    mock.patch.object(make_short, "upload_reel",
                                      side_effect=RuntimeError("(10) Application does not have permission")), \
                    mock.patch.dict(os.environ, self.ENV, clear=True):
                code, output = run_capture(["--upload", "--reels", "--script", script,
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
            script = script_file(workdir)
            post = {"title": "t", "url": "https://curiousmantor.blogspot.com/2026/12/reel3.html",
                    "published": "2026-12-07T00:00:00+09:00", "html": "<p>본문</p>"}
            env = {k: v for k, v in os.environ.items() if not k.startswith("IG_UMSPORTS_")}
            with mock.patch.object(make_short, "fetch_posts", return_value=[post]), \
                    mock.patch.object(make_short, "render", side_effect=fake_render), \
                    mock.patch.object(make_short, "upload_video",
                                      return_value=("https://youtu.be/abc", {"status": {"privacyStatus": "private"}})), \
                    mock.patch.object(make_short, "upload_reel",
                                      side_effect=AssertionError("must not call")), \
                    mock.patch.dict(os.environ, env, clear=True):
                code, output = run_capture(["--upload", "--reels", "--script", script,
                                            "--out", out, "--no-bgm", "--state-file",
                                            os.path.join(workdir, "state.txt")])
            self.assertEqual(code, 0)
            self.assertIn("[Reels] skipped", output)


if __name__ == "__main__":
    unittest.main()
