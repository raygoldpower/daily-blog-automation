"""Unit tests for make_short.py (no network, no ffmpeg, no upload).

Run from the repository root:
    python3 -m unittest discover -s tests -v
"""

import base64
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


POST_HTML = (
    '<div><img src="https://images.pexels.com/photos/1/x.jpeg" alt="gym" />'
    '<!-- image credit: Pexels Jason Morrison https://www.pexels.com/@dubtastic --></div>'
    '<p>Tight ankles break two sports.</p>'
    '<div><img src="https://images.unsplash.com/photo-1?w=1080" alt="wall stretch" />'
    '<!-- image credit: Unsplash Dmytro Koplyk https://unsplash.com/@dkoplyk --></div>'
)


class SubtitleTests(unittest.TestCase):
    def test_split_sentence_keeps_line_length(self):
        sentence = "스쿼트에서 무릎이 무너지고 달릴 때 발뒤꿈치가 먼저 들린다면"
        parts = make_short.split_sentence(sentence, 16)
        self.assertGreater(len(parts), 1)
        for part in parts:
            self.assertLessEqual(len(part), 16)
        self.assertEqual(" ".join(parts), sentence)

    def test_make_cards_pairs_two_lines(self):
        cards = make_short.make_cards("가" * 10 + " " + "나" * 10 + " " + "다" * 10, 10)
        self.assertEqual(len(cards), 2)
        self.assertIn("\n", cards[0])
        self.assertNotIn("\n", cards[1])

    def test_build_timeline_and_offsets_keep_gaps(self):
        durations = [3.0, 2.0, 4.0]
        starts, total = make_short.build_timeline(durations, gap=0.5)
        self.assertEqual(starts, [0.0, 3.5, 6.0])
        self.assertAlmostEqual(total, 10.5)  # every sentence is followed by a gap

        # render clips carry one gap (first) or two gaps (the rest): the
        # cross-fade eats one gap, so the video ends with the narration track.
        lengths = [durations[0] + 0.5, durations[1] + 1.0, durations[2] + 1.0]
        offsets = make_short.scene_offsets(lengths, 0.5)
        self.assertAlmostEqual(offsets[0], 0.0)
        self.assertAlmostEqual(offsets[1], 3.0)
        self.assertAlmostEqual(offsets[2], 5.5)
        self.assertAlmostEqual(offsets[-1] + lengths[-1], total)

    def test_cues_stay_inside_their_sentence(self):
        sentences = ["첫 문장은 여기서 시작해서 길게 이어집니다 조금 더 깁니다", "둘"]
        durations = [4.0, 1.5]
        starts, _ = make_short.build_timeline(durations)
        cues = make_short.build_cues(durations, sentences, starts)
        self.assertGreaterEqual(len(cues), 2)
        first = [cue for cue in cues if cue["start"] < 4.0]
        self.assertTrue(first)
        for cue in first:
            self.assertGreaterEqual(cue["start"], 0.0)
            self.assertLessEqual(cue["end"], 4.0 + 1e-6)

    def test_build_ass_skips_empty_credit(self):
        cues = [{"start": 0.0, "end": 2.0, "text": "한 줄"}]
        spans = [(0.0, 2.5), (2.5, 5.0)]
        with tempfile.TemporaryDirectory() as workdir:
            path = os.path.join(workdir, "subs.ass")
            make_short.build_ass(cues, ["", "사진: Unsplash / 홍길동"], spans, 6.0, path)
            with open(path, encoding="utf-8") as handle:
                body = handle.read()
        credits = [line for line in body.splitlines() if ",Credit," in line]
        self.assertEqual(len(credits), 1)
        self.assertIn("홍길동", credits[0])
        self.assertEqual(body.count("사진:"), 1)

    def test_build_ass_contains_credit_and_brand(self):
        cues = [{"start": 0.0, "end": 2.0, "text": "첫 줄\n둘째 줄"}]
        spans = [(0.0, 2.5)]
        with tempfile.TemporaryDirectory() as workdir:
            path = os.path.join(workdir, "subs.ass")
            make_short.build_ass(cues, ["사진: Unsplash / 홍길동"], spans, 10.0, path)
            with open(path, encoding="utf-8") as handle:
                body = handle.read()
        self.assertIn("[Script Info]", body)
        self.assertIn("사진: Unsplash / 홍길동", body)
        self.assertIn(make_short.BRAND_TAG, body)
        self.assertIn("첫 줄\\N둘째 줄", body)


class ImageSourceTests(unittest.TestCase):
    def test_local_image_path_resolves_against_repo_root(self):
        path = make_short.resolve_local_image("assets/scenes/dorsiflexion/scene_1.png")
        self.assertIsNotNone(path)
        self.assertTrue(os.path.isfile(path))
        self.assertTrue(path.endswith(os.path.join("dorsiflexion", "scene_1.png")))

    def test_local_image_path_ignores_remote_and_missing(self):
        self.assertIsNone(make_short.resolve_local_image("https://images.unsplash.com/x.jpg"))
        self.assertIsNone(make_short.resolve_local_image("assets/scenes/nope.png"))
        self.assertIsNone(make_short.resolve_local_image(""))

    def test_shipped_script_uses_six_local_scenes_without_credit(self):
        script = make_short.load_script(
            os.path.join(ROOT, "scripts", "short_dorsiflexion.json"))
        self.assertEqual(len(script["sentences"]), 6)
        self.assertEqual(len(script["images"]), 6)
        self.assertEqual(script["image_assignment"], [0, 1, 2, 3, 4, 5])
        for image in script["images"]:
            self.assertEqual(image["credit"], "")
            self.assertTrue(make_short.resolve_local_image(image["url"]))


class VoiceAndBgmTests(unittest.TestCase):
    def test_default_voice_is_calm_male(self):
        self.assertEqual(make_short.DEFAULT_VOICE, "ko-KR-InJoonNeural")
        self.assertEqual(make_short.DEFAULT_RATE, "-2%")

    def test_default_bgm_asset_is_shipped(self):
        self.assertIsNotNone(make_short.resolve_local_image(make_short.DEFAULT_BGM))
        self.assertTrue(0.05 <= make_short.DEFAULT_BGM_VOLUME <= 0.15)

    def test_main_accepts_bgm_flags(self):
        parser = make_short.build_parser()
        args = parser.parse_args(["--script", "x.json", "--out", "o.mp4"])
        self.assertEqual(args.bgm, make_short.DEFAULT_BGM)
        self.assertAlmostEqual(args.bgm_volume, make_short.DEFAULT_BGM_VOLUME)
        self.assertFalse(args.no_bgm)

        args = parser.parse_args(["--script", "x", "--no-bgm",
                                  "--bgm-volume", "0.10"])
        self.assertTrue(args.no_bgm)
        self.assertAlmostEqual(args.bgm_volume, 0.10)


class ScriptTests(unittest.TestCase):
    def test_parse_script_json_accepts_fenced_json(self):
        raw = ('설명입니다\n```json\n{"title": "T", "sentences": ["한 문장", "  두 번째  "],'
               ' "tags": ["발목"]}\n```')
        data = make_short.parse_script_json(raw)
        self.assertIsNotNone(data)
        self.assertEqual(data["sentences"], ["한 문장", "두 번째"])

    def test_parse_script_json_rejects_garbage(self):
        self.assertIsNone(make_short.parse_script_json("no json here"))
        self.assertIsNone(make_short.parse_script_json('{"title": "x"}'))

    def test_youtube_title_is_clipped(self):
        script = {"title": "가" * 200, "sentences": ["문장"]}
        self.assertEqual(len(make_short.youtube_title(script)), 95)

    def test_description_has_summary_credits_and_tags(self):
        script = {
            "sentences": ["첫 문장"],
            "post_url": "https://curiousmantor.blogspot.com/2026/12/x.html",
            "tags": ["발목", "유엠스포츠"],
            "images": [{"credit": "사진: Unsplash / A"}, {"credit": "사진: Unsplash / A"}],
        }
        text = make_short.build_description(script)
        # 설명은 짧은 요약 + 면책 + 해시태그만. 링크·블로그·프로필 유도 문구는 없다.
        self.assertNotIn("https://", text)
        self.assertNotIn("자세히 보기", text)
        self.assertNotIn("채널 프로필", text)
        self.assertNotIn("블로그", text)
        self.assertFalse(hasattr(make_short, "PROFILE_LINK_LINE"))
        self.assertEqual(text.count("사진: Unsplash / A"), 1)
        self.assertIn("#발목", text)
        self.assertIn("진단이나 치료를 대신하지 않습니다", text)


class PostTests(unittest.TestCase):
    def test_extract_post_images_reads_credit_comment(self):
        images = make_short.extract_post_images(POST_HTML)
        self.assertEqual(len(images), 2)
        self.assertEqual(images[0]["credit"], "사진: Pexels / Jason Morrison")
        self.assertEqual(images[1]["credit"], "사진: Unsplash / Dmytro Koplyk")
        self.assertTrue(images[0]["url"].startswith("https://images.pexels.com"))

    def test_strip_html_keeps_text_only(self):
        text = make_short.strip_html("<p>Hello <b>world</b></p><script>x()</script>")
        self.assertIn("Hello world", text)
        self.assertNotIn("x()", text)

    def test_source_of_known_hosts(self):
        self.assertEqual(make_short._source_of("https://images.unsplash.com/a"), "Unsplash")
        self.assertEqual(make_short._source_of("https://images.pexels.com/a"), "Pexels")
        self.assertEqual(
            make_short._source_of("https://upload.wikimedia.org/a"), "Wikimedia Commons")


    def test_description_drops_urls_the_model_invented(self):
        script = {
            "sentences": ["첫 문장"],
            "description": ("본문 설명입니다. 유엠스포츠 블로그에서 확인하세요. "
                            "https://example.com/umsports-ankle-mobility"),
            "post_url": "https://curiousmantor.blogspot.com/2026/12/x.html",
            "tags": ["발목"],
            "images": [{"credit": ""}],
        }
        text = make_short.build_description(script)
        self.assertNotIn("example.com", text)
        self.assertIn("본문 설명입니다", text)
        self.assertEqual(text.count("https://"), 0)
        # 모델이 넣은 블로그·프로필 유도 문장도 설명에는 남기지 않는다.
        self.assertNotIn("블로그", text)
        self.assertNotIn("채널 프로필", text)


class DescriptionTests(unittest.TestCase):
    def test_description_without_credits_has_no_credit_line(self):
        script = {
            "sentences": ["첫 문장"],
            "post_url": "https://curiousmantor.blogspot.com/2026/12/x.html",
            "tags": ["발목"],
            "images": [{"credit": ""}, {"credit": ""}],
        }
        text = make_short.build_description(script)
        self.assertNotIn("사진:", text)
        self.assertIn("#발목", text)


class DuplicateUploadTests(unittest.TestCase):
    """같은 글을 두 번 올리지 않는 상태 파일 동작 (업로드/렌더는 모두 모의 처리)."""

    OLD_URL = "https://curiousmantor.blogspot.com/2026/12/old-post.html"
    NEW_URL = "https://curiousmantor.blogspot.com/2026/12/new-post.html"

    def _post(self, url):
        return {"title": "Test post", "url": url,
                "published": "2026-12-07T00:00:00+09:00", "html": "<p>본문</p>"}

    def _script_file(self, workdir):
        path = os.path.join(workdir, "script.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump({"title": "제목", "sentences": ["첫 문장", "둘째 문장"],
                       "tags": ["발목"], "images": []}, handle, ensure_ascii=False)
        return path

    def _state_file(self, workdir, url=None):
        path = os.path.join(workdir, "last_short_url.txt")
        if url is not None:
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(url + "\n")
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

    def test_shipped_state_file_records_a_post_url(self):
        # 상태 파일은 매일 쇼츠를 올릴 때마다 바뀌므로 특정 글 URL을 고정하지 않고
        # 한 줄짜리 블로그 글 URL이 기록돼 있는지만 확인한다.
        recorded = make_short.read_last_url()
        self.assertTrue(recorded.startswith("https://"))
        self.assertNotIn("\n", recorded)

    def test_main_skips_recorded_post_without_rendering(self):
        with tempfile.TemporaryDirectory() as workdir:
            state = self._state_file(workdir, self.OLD_URL)
            out = os.path.join(workdir, "short.mp4")
            buffer = io.StringIO()
            with mock.patch.object(make_short, "fetch_posts",
                                   return_value=[self._post(self.OLD_URL)]), \
                    mock.patch.object(make_short, "render",
                                      side_effect=AssertionError("must not render")), \
                    mock.patch.object(make_short, "upload_video",
                                      side_effect=AssertionError("must not upload")), \
                    mock.patch.object(make_short, "generate_script",
                                      side_effect=AssertionError("must not call the model")), \
                    redirect_stdout(buffer):
                code = make_short.main(["--upload", "--out", out, "--state-file", state])
            self.assertEqual(code, 0)
            self.assertIn("[Skip] Already uploaded for " + self.OLD_URL, buffer.getvalue())
            self.assertFalse(os.path.exists(out))

    def test_main_new_post_renders_and_records_url_after_upload(self):
        with tempfile.TemporaryDirectory() as workdir:
            state = self._state_file(workdir, self.OLD_URL)
            out = os.path.join(workdir, "short.mp4")
            script = self._script_file(workdir)

            def fake_render(script, post, out_path, workdir_, **kwargs):
                with open(out_path, "wb") as handle:
                    handle.write(b"video")
                return out_path

            buffer = io.StringIO()
            with mock.patch.object(make_short, "fetch_posts",
                                   return_value=[self._post(self.NEW_URL)]), \
                    mock.patch.object(make_short, "render", side_effect=fake_render), \
                    mock.patch.object(make_short, "upload_video",
                                      return_value=("https://youtu.be/abc",
                                                    {"status": {"privacyStatus": "private"}})), \
                    redirect_stdout(buffer):
                code = make_short.main(["--upload", "--script", script, "--out", out,
                                        "--no-bgm", "--state-file", state])
            self.assertEqual(code, 0)
            self.assertIn("[Upload] https://youtu.be/abc", buffer.getvalue())
            self.assertEqual(make_short.read_last_url(state), self.NEW_URL)

    def test_main_force_renders_the_recorded_post(self):
        with tempfile.TemporaryDirectory() as workdir:
            state = self._state_file(workdir, self.OLD_URL)
            out = os.path.join(workdir, "short.mp4")
            script = self._script_file(workdir)
            uploaded = []

            def fake_render(script, post, out_path, workdir_, **kwargs):
                with open(out_path, "wb") as handle:
                    handle.write(b"video")
                return out_path

            def fake_upload(*args, **kwargs):
                uploaded.append(True)
                return "https://youtu.be/force", {"status": {"privacyStatus": "private"}}

            with mock.patch.object(make_short, "fetch_posts",
                                   return_value=[self._post(self.OLD_URL)]), \
                    mock.patch.object(make_short, "render", side_effect=fake_render), \
                    mock.patch.object(make_short, "upload_video", side_effect=fake_upload), \
                    redirect_stdout(io.StringIO()):
                code = make_short.main(["--upload", "--force", "--script", script,
                                        "--out", out, "--no-bgm", "--state-file", state])
            self.assertEqual(code, 0)
            self.assertEqual(uploaded, [True])
            self.assertEqual(make_short.read_last_url(state), self.OLD_URL)

    def test_main_without_upload_keeps_state_untouched(self):
        with tempfile.TemporaryDirectory() as workdir:
            state = self._state_file(workdir, self.OLD_URL)
            out = os.path.join(workdir, "short.mp4")
            script = self._script_file(workdir)

            def fake_render(script, post, out_path, workdir_, **kwargs):
                with open(out_path, "wb") as handle:
                    handle.write(b"video")
                return out_path

            with mock.patch.object(make_short, "fetch_posts",
                                   return_value=[self._post(self.NEW_URL)]), \
                    mock.patch.object(make_short, "render", side_effect=fake_render), \
                    mock.patch.object(make_short, "upload_video",
                                      side_effect=AssertionError("must not upload")), \
                    redirect_stdout(io.StringIO()):
                code = make_short.main(["--script", script, "--out", out,
                                        "--no-bgm", "--state-file", state])
            self.assertEqual(code, 0)
            self.assertEqual(make_short.read_last_url(state), self.OLD_URL)

    def test_parser_accepts_state_and_force_flags(self):
        parser = make_short.build_parser()
        args = parser.parse_args(["--script", "x.json", "--force"])
        self.assertTrue(args.force)
        self.assertEqual(args.state_file, make_short.DEFAULT_STATE_FILE)
        args = parser.parse_args(["--script", "x.json", "--state-file", "s.txt"])
        self.assertFalse(args.force)
        self.assertEqual(args.state_file, "s.txt")


class SceneImageTests(unittest.TestCase):
    """문장별 scene_prompts → Gemini 이미지 1:1, 실패 시 그 문장 전용 스톡 사진."""

    def setUp(self):
        make_short._image_state.update({"model": None, "failed": False})

    def tearDown(self):
        make_short._image_state.update({"model": None, "failed": False})

    def test_parse_script_json_keeps_scene_prompts_and_queries(self):
        raw = json.dumps({
            "title": "T",
            "sentences": ["첫 문장입니다", "둘째 문장입니다"],
            "scene_prompts": [" athlete squatting, heels lifting ", "wall ankle stretch"],
            "scene_queries": ["squat heels", "ankle stretch"],
        }, ensure_ascii=False)
        data = make_short.parse_script_json(raw)
        self.assertEqual(data["sentences"], ["첫 문장입니다", "둘째 문장입니다"])
        self.assertEqual(data["scene_prompts"],
                         ["athlete squatting, heels lifting", "wall ankle stretch"])
        self.assertEqual(data["scene_queries"], ["squat heels", "ankle stretch"])
        self.assertEqual(len(data["scene_prompts"]), len(data["sentences"]))

    def test_scene_prompts_for_pads_and_trims_to_sentence_count(self):
        script = {"sentences": ["가", "나", "다"], "scene_prompts": ["p1"]}
        self.assertEqual(make_short.scene_prompts_for(script), ["p1", "", ""])
        script = {"sentences": ["가"], "scene_prompts": ["p1", "p2"]}
        self.assertEqual(make_short.scene_prompts_for(script), ["p1"])

    def test_build_scene_images_draws_only_diagram_scenes(self):
        script = {"sentences": ["원리 하나", "원리 둘"],
                  "visual_types": ["diagram", "diagram"],
                  "scene_prompts": ["ankle joint side view, shin tilting forward over the foot",
                                    "shoulder blade upward rotation, arm lifting overhead"],
                  "scene_queries": ["ankle stretch", "shoulder stretch"]}
        prompts = []

        def fake_generate(prompt, out_path, **kwargs):
            prompts.append(prompt)
            with open(out_path, "wb") as handle:
                handle.write(b"png" * 500)
            return out_path

        with tempfile.TemporaryDirectory() as workdir, \
                mock.patch.object(make_short, "generate_scene_image", side_effect=fake_generate), \
                mock.patch.object(make_short, "extra_images",
                                  side_effect=AssertionError("stock must not be used")):
            images = make_short.build_scene_images(script, workdir)
        self.assertEqual(len(images), 2)
        self.assertEqual(len(prompts), 2)
        for prompt in prompts:
            self.assertIn("anatomical diagram", prompt)
            self.assertIn("No text", prompt)
        self.assertTrue(all(image["credit"] == "" for image in images))
        self.assertTrue(all(image["source"] == "diagram" for image in images))
        self.assertEqual(script["image_assignment"], [0, 1])

    def test_build_scene_images_falls_back_to_that_sentence_stock_query(self):
        script = {"sentences": ["문장 하나", "문장 둘"],
                  "visual_types": ["diagram", "diagram"],
                  "scene_prompts": ["squat heels lifting", "ankle wall stretch"],
                  "scene_queries": ["squat heels", "ankle stretch"]}
        asked = []

        def fake_extra(queries, limit, **kwargs):
            asked.append(queries[0])
            return [{"url": "https://images.pexels.com/" + queries[0].replace(" ", "-") + ".jpg",
                     "credit": "사진: Pexels / Jason", "alt": "", "fit": "cover"}]

        with tempfile.TemporaryDirectory() as workdir, \
                mock.patch.object(make_short, "generate_scene_image", return_value=None), \
                mock.patch.object(make_short, "extra_images", side_effect=fake_extra):
            images = make_short.build_scene_images(script, workdir)
        self.assertEqual(asked, ["squat heels", "ankle stretch"])
        self.assertEqual(len(images), 2)
        self.assertIn("squat-heels", images[0]["url"])
        self.assertIn("ankle-stretch", images[1]["url"])
        self.assertEqual(images[0]["credit"], "사진: Pexels / Jason")
        self.assertEqual(script["image_assignment"], [0, 1])

    def test_generate_scene_image_needs_a_key(self):
        env = {k: v for k, v in os.environ.items() if k != "GEMINI_API_KEY"}
        with tempfile.TemporaryDirectory() as workdir, \
                mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(make_short.requests, "post",
                                  side_effect=AssertionError("no network without a key")):
            path = make_short.generate_scene_image(
                "squat heels lifting", os.path.join(workdir, "scene.png"))
        self.assertIsNone(path)

    def test_generate_scene_image_writes_inline_image(self):
        payload = base64.b64encode(b"\x89PNG" + b"0" * 4000).decode("ascii")
        response = mock.MagicMock(status_code=200)
        response.json.return_value = {"candidates": [{"content": {"parts": [
            {"inlineData": {"mimeType": "image/png", "data": payload}}]}}]}
        with tempfile.TemporaryDirectory() as workdir, \
                mock.patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}), \
                mock.patch.object(make_short.requests, "post", return_value=response) as post:
            path = make_short.generate_scene_image(
                "squat heels lifting", os.path.join(workdir, "scene.png"))
            self.assertIsNotNone(path)
            self.assertGreater(os.path.getsize(path), 1000)
        sent = post.call_args.kwargs["json"]
        self.assertEqual(sent["generationConfig"]["imageConfig"]["aspectRatio"], "9:16")
        self.assertIn("9:16", sent["contents"][0]["parts"][0]["text"])

    def test_generate_scene_image_tires_imagen_when_gemini_is_refused(self):
        refused = mock.MagicMock(status_code=404, text="model not found")
        refused.raise_for_status.side_effect = make_short.requests.HTTPError(response=refused)
        ok = mock.MagicMock(status_code=200)
        ok.json.return_value = {"predictions": [
            {"bytesBase64Encoded": base64.b64encode(b"\x89PNG" + b"1" * 4000).decode("ascii")}]}
        calls = []

        def fake_post(url, **kwargs):
            calls.append(url)
            return ok if url.endswith(":predict") else refused

        with tempfile.TemporaryDirectory() as workdir, \
                mock.patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}), \
                mock.patch.object(make_short, "GEMINI_IMAGE_MODELS", ("gemini-2.5-flash-image",)), \
                mock.patch.object(make_short, "IMAGEN_MODELS", ("imagen-3.0-generate-002",)), \
                mock.patch.object(make_short.requests, "post", side_effect=fake_post):
            path = make_short.generate_scene_image(
                "squat heels lifting", os.path.join(workdir, "scene.png"))
        self.assertIsNotNone(path)
        self.assertTrue(any(url.endswith(":predict") for url in calls))

    def test_script_prompt_is_a_coach_talking_not_a_translation(self):
        prompt = make_short.SCRIPT_PROMPT
        self.assertIn("코치", prompt)
        self.assertIn("scene_prompts", prompt)
        self.assertIn("20~38자", prompt)
        self.assertIn("발목이 앞으로 꺾이는 것", prompt)
        self.assertIn("visual_types", prompt)
        self.assertIn('"stock"', prompt)
        self.assertIn('"diagram"', prompt)
        self.assertIn("2~4단어", prompt)
        self.assertIn("badminton smash", prompt)
        self.assertNotIn("프로필 링크", prompt)
        # 설명 끝에 프로필 안내가 자동으로 붙는다는 지시는 더 이상 없다.
        self.assertNotIn("자동으로 붙는다", prompt)
        self.assertIn("링크(URL)·블로그·채널 프로필 안내", prompt)
        self.assertNotIn("바꿔라", prompt)
        self.assertNotIn("번역", prompt)
        self.assertNotIn("image_queries", prompt)


class HybridVisualTests(unittest.TestCase):
    """장면별 stock/diagram 선택: 기본 stock, 도해 최대 2컷, 실패 시 스톡 폴백."""

    def setUp(self):
        make_short._image_state.update({"model": None, "failed": False})

    def tearDown(self):
        make_short._image_state.update({"model": None, "failed": False})

    def _stock(self, url, credit="사진: Pexels / Jane"):
        return {"url": url, "credit": credit, "alt": "", "fit": "cover",
                "source": "Pexels"}

    def test_visual_types_default_to_stock_and_cap_diagrams_at_two(self):
        script = {"sentences": ["1", "2", "3", "4", "5"],
                  "visual_types": ["diagram", "stock", "diagram", "diagram", ""]}
        types = make_short.normalize_visual_types(script)
        self.assertEqual(types, ["diagram", "stock", "diagram", "stock", "stock"])
        self.assertEqual(script["visual_types"], types)

    def test_parse_script_json_keeps_and_caps_visual_types(self):
        raw = json.dumps({"sentences": ["가", "나", "다"],
                          "visual_types": ["diagram", "diagram", "diagram"]},
                         ensure_ascii=False)
        data = make_short.parse_script_json(raw)
        self.assertEqual(data["visual_types"], ["diagram", "diagram", "stock"])

    def test_build_scene_images_mixes_stock_and_one_diagram(self):
        script = {"sentences": ["동작 하나", "원리 둘", "동작 셋"],
                  "visual_types": ["stock", "diagram", "stock"],
                  "scene_prompts": ["", "knee joint load with hip dropping inward", ""],
                  "scene_queries": ["badminton smash", "knee valgus load",
                                    "side lying stretch"]}
        generated, asked = [], []

        def fake_generate(prompt, out_path, **kwargs):
            generated.append(prompt)
            with open(out_path, "wb") as handle:
                handle.write(b"png" * 500)
            return out_path

        def fake_extra(queries, limit, **kwargs):
            asked.append(queries[0])
            return [self._stock("https://images.pexels.com/"
                                + queries[0].replace(" ", "-") + ".jpg")]

        with tempfile.TemporaryDirectory() as workdir, \
                mock.patch.object(make_short, "generate_scene_image", side_effect=fake_generate), \
                mock.patch.object(make_short, "extra_images", side_effect=fake_extra):
            images = make_short.build_scene_images(script, workdir)
        self.assertEqual(len(images), 3)
        self.assertEqual(len(generated), 1)
        self.assertIn("anatomical diagram", generated[0])
        self.assertEqual(asked, ["badminton smash", "side lying stretch"])
        self.assertEqual([image.get("source") for image in images],
                         ["Pexels", "diagram", "Pexels"])
        self.assertEqual(images[1]["credit"], "")
        for image in (images[0], images[2]):
            self.assertIn("사진: Pexels", image["credit"])

    def test_short_stock_query_is_retried_when_primary_search_misses(self):
        script = {"sentences": ["허리를 잡는 장면"],
                  "visual_types": ["stock"],
                  "scene_queries": ["person holding lower back"]}
        asked = []

        def fake_extra(queries, limit, **kwargs):
            asked.append(queries[0])
            if len(asked) == 1:
                return []
            return [self._stock("https://images.pexels.com/back.jpg")]

        with tempfile.TemporaryDirectory() as workdir, \
                mock.patch.object(make_short, "generate_scene_image",
                                  side_effect=AssertionError("stock must not call Gemini")), \
                mock.patch.object(make_short, "extra_images", side_effect=fake_extra):
            images = make_short.build_scene_images(script, workdir)
        self.assertEqual(asked, ["person holding lower back", "lower back"])
        self.assertEqual(images[0]["credit"], "사진: Pexels / Jane")

    def test_diagram_failure_uses_the_scene_stock_query(self):
        script = {"sentences": ["발목 원리"],
                  "visual_types": ["diagram"],
                  "scene_prompts": ["ankle joint side view with limited forward knee travel"],
                  "scene_queries": ["wall ankle stretch"]}
        asked = []

        def fake_extra(queries, limit, **kwargs):
            asked.append(queries[0])
            return [self._stock("https://images.pexels.com/ankle.jpg")]

        with tempfile.TemporaryDirectory() as workdir, \
                mock.patch.object(make_short, "generate_scene_image", return_value=None), \
                mock.patch.object(make_short, "extra_images", side_effect=fake_extra):
            images = make_short.build_scene_images(script, workdir)
        self.assertEqual(asked, ["wall ankle stretch"])
        self.assertEqual(images[0]["credit"], "사진: Pexels / Jane")

    def test_stock_query_chain_shortens_long_queries(self):
        self.assertEqual(make_short.normalize_stock_query("person holding lower back"),
                         "person holding lower back")
        self.assertEqual(make_short.stock_query_chain("person holding lower back"),
                         ["person holding lower back", "lower back"])
        self.assertEqual(make_short.stock_query_chain("badminton smash"),
                         ["badminton smash"])
        self.assertEqual(make_short.shorten_stock_query(
            "athlete heels lifting barbell squat"), "barbell squat")

    def test_search_stock_photos_asks_for_portrait_and_keeps_author(self):
        response = mock.MagicMock(status_code=200)
        response.json.return_value = {"photos": [{
            "src": {"portrait": "https://images.pexels.com/portrait.jpg",
                    "large": "https://images.pexels.com/a.jpg"},
            "photographer": "Jane Doe", "alt": "badminton smash"}]}
        env = {k: v for k, v in os.environ.items()
               if k not in ("PEXELS_API_KEY", "UNSPLASH_ACCESS_KEY", "PIXABAY_API_KEY")}
        env["PEXELS_API_KEY"] = "test-key"
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(make_short.requests, "get", return_value=response) as get:
            images = make_short.search_stock_photos("badminton smash", 4)
        self.assertEqual(get.call_args.kwargs["params"]["orientation"], "portrait")
        self.assertEqual(images[0]["url"], "https://images.pexels.com/portrait.jpg")
        self.assertEqual(images[0]["credit"], "사진: Pexels / Jane Doe")

    def test_diagram_prompt_blocks_people_letters_and_sports_props(self):
        prompt = make_short.diagram_prompt_for("ankle joint side view")
        for token in ("anatomical diagram", "arrows", "No text", "no letters",
                      "no watermark", "no logo", "no racket", "no ball",
                      "no full-body athlete", "no face", "no hands", "no fingers",
                      "9:16"):
            self.assertIn(token, prompt)
        self.assertNotIn("documentary style", prompt)

    def test_description_lists_only_stock_photos_that_render(self):
        script = {"sentences": ["가", "나"],
                  "images": [{"credit": "사진: Pexels / A"},
                             {"credit": "사진: Unsplash / B"},
                             {"credit": ""}],
                  "image_assignment": [0, 2],
                  "tags": ["발목"]}
        text = make_short.build_description(script)
        self.assertIn("사진: Pexels / A", text)
        self.assertNotIn("Unsplash / B", text)

    def test_main_puts_rendered_stock_credit_in_the_description(self):
        with tempfile.TemporaryDirectory() as workdir:
            state = os.path.join(workdir, "state.txt")
            out = os.path.join(workdir, "short.mp4")
            script_path = os.path.join(workdir, "script.json")
            with open(script_path, "w", encoding="utf-8") as handle:
                json.dump({"title": "제목", "sentences": ["한 문장"], "tags": []},
                          handle, ensure_ascii=False)
            captured = {}

            def fake_render(script, post, out_path, workdir_, **kwargs):
                script["images"] = [{"url": "x.jpg", "credit": "사진: Pexels / Jane",
                                     "fit": "cover"}]
                script["image_assignment"] = [0]
                with open(out_path, "wb") as handle:
                    handle.write(b"video")
                return out_path

            def fake_upload(video, title, description, tags, **kwargs):
                captured["description"] = description
                return "https://youtu.be/x", {"status": {"privacyStatus": "private"}}

            post = {"title": "Test post", "url": "https://example.com/post",
                    "published": "2026-12-07T00:00:00+09:00", "html": "<p>본문</p>"}
            with mock.patch.object(make_short, "fetch_posts", return_value=[post]), \
                    mock.patch.object(make_short, "render", side_effect=fake_render), \
                    mock.patch.object(make_short, "upload_video", side_effect=fake_upload), \
                    redirect_stdout(io.StringIO()):
                code = make_short.main(["--upload", "--script", script_path, "--out", out,
                                        "--no-bgm", "--state-file", state])
            self.assertEqual(code, 0)
            self.assertIn("사진: Pexels / Jane", captured["description"])
            with open(os.path.splitext(out)[0] + ".json", encoding="utf-8") as handle:
                meta = json.load(handle)
            self.assertIn("사진: Pexels / Jane", meta["description"])


class TextModelTests(unittest.TestCase):
    """대본 생성: 503/429 순간 장애는 기다렸다 다시, 404(모델 없음)는 다음 모델로."""

    OK_BODY = {"candidates": [{"content": {"parts": [
        {"text": '{"title": "T", "sentences": ["한 문장입니다"]}'}]}}]}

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
        self.assertIn("sentences", text)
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
        self.assertIn("sentences", text)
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
            {"type": "text", "text": '{"sentences": ["한 문장입니다"]}'},
        ]}
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "test-key"}), \
                mock.patch.object(make_short.requests, "post", return_value=response) as post:
            text = make_short._call_anthropic("prompt")
        self.assertIn("sentences", text)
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
        long = make_short.reels_caption("제목", "가" * 3000)
        self.assertEqual(len(long), make_short.IG_CAPTION_LIMIT)
        self.assertTrue(long.endswith("…"))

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
        # requests.post 두 번(컨테이너 생성, media_publish)만 쓰고 업로드는 http.client가 맡는다.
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

    def test_parser_accepts_the_reels_flag(self):
        args = make_short.build_parser().parse_args(["--script", "x.json"])
        self.assertFalse(args.reels)
        self.assertTrue(make_short.build_parser().parse_args(["--reels"]).reels)

    def test_main_publishes_the_same_file_to_reels_and_records_the_id(self):
        with tempfile.TemporaryDirectory() as workdir:
            out = os.path.join(workdir, "short.mp4")
            script = os.path.join(workdir, "script.json")
            with open(script, "w", encoding="utf-8") as handle:
                json.dump({"title": "제목", "sentences": ["첫 문장"], "tags": ["발목"]},
                          handle, ensure_ascii=False)

            def fake_render(script, post, out_path, workdir_, **kwargs):
                with open(out_path, "wb") as handle:
                    handle.write(b"video")
                return out_path

            reel_calls = []

            def fake_reel(video_path, caption, **kwargs):
                reel_calls.append((video_path, caption))
                return "17890000000000000"

            def fake_post(url, count=1, timeout=30):
                return [{"title": "t", "url": "https://curiousmantor.blogspot.com/2026/12/reel.html",
                         "published": "2026-12-07T00:00:00+09:00", "html": "<p>본문</p>"}]

            buffer = io.StringIO()
            with mock.patch.object(make_short, "fetch_posts", side_effect=fake_post), \
                    mock.patch.object(make_short, "render", side_effect=fake_render), \
                    mock.patch.object(make_short, "upload_video",
                                      return_value=("https://youtu.be/abc", {"status": {"privacyStatus": "private"}})), \
                    mock.patch.object(make_short, "upload_reel", side_effect=fake_reel), \
                    mock.patch.dict(os.environ, self.ENV, clear=True), \
                    redirect_stdout(buffer):
                code = make_short.main(["--upload", "--reels", "--script", script, "--out", out,
                                        "--no-bgm", "--state-file", os.path.join(workdir, "state.txt")])
            self.assertEqual(code, 0)
            self.assertEqual(len(reel_calls), 1)
            self.assertEqual(reel_calls[0][0], out)
            self.assertTrue(reel_calls[0][1].startswith("제목\n\n"))
            with open(os.path.join(workdir, "short.json"), encoding="utf-8") as handle:
                meta = json.load(handle)
            self.assertEqual(meta["reels"]["id"], "17890000000000000")

    def test_main_keeps_youtube_result_when_reels_fails(self):
        with tempfile.TemporaryDirectory() as workdir:
            out = os.path.join(workdir, "short.mp4")
            script = os.path.join(workdir, "script.json")
            with open(script, "w", encoding="utf-8") as handle:
                json.dump({"title": "제목", "sentences": ["첫 문장"], "tags": []},
                          handle, ensure_ascii=False)

            def fake_render(script, post, out_path, workdir_, **kwargs):
                with open(out_path, "wb") as handle:
                    handle.write(b"video")
                return out_path

            def fake_post(url, count=1, timeout=30):
                return [{"title": "t", "url": "https://curiousmantor.blogspot.com/2026/12/reel2.html",
                         "published": "2026-12-07T00:00:00+09:00", "html": "<p>본문</p>"}]

            state = os.path.join(workdir, "state.txt")
            buffer = io.StringIO()
            with mock.patch.object(make_short, "fetch_posts", side_effect=fake_post), \
                    mock.patch.object(make_short, "render", side_effect=fake_render), \
                    mock.patch.object(make_short, "upload_video",
                                      return_value=("https://youtu.be/abc", {"status": {"privacyStatus": "private"}})), \
                    mock.patch.object(make_short, "upload_reel",
                                      side_effect=RuntimeError("(10) Application does not have permission")), \
                    mock.patch.dict(os.environ, self.ENV, clear=True), \
                    redirect_stdout(buffer):
                code = make_short.main(["--upload", "--reels", "--script", script, "--out", out,
                                        "--no-bgm", "--state-file", state])
            self.assertEqual(code, 0)
            self.assertIn("[Upload] https://youtu.be/abc", buffer.getvalue())
            self.assertIn("[Reels] 실패: (10) Application does not have permission", buffer.getvalue())
            self.assertEqual(make_short.read_last_url(state),
                             "https://curiousmantor.blogspot.com/2026/12/reel2.html")
            with open(os.path.join(workdir, "short.json"), encoding="utf-8") as handle:
                meta = json.load(handle)
            self.assertIn("error", meta["reels"])

    def test_main_skips_reels_without_credentials(self):
        with tempfile.TemporaryDirectory() as workdir:
            out = os.path.join(workdir, "short.mp4")
            script = os.path.join(workdir, "script.json")
            with open(script, "w", encoding="utf-8") as handle:
                json.dump({"title": "제목", "sentences": ["첫 문장"], "tags": []},
                          handle, ensure_ascii=False)

            def fake_render(script, post, out_path, workdir_, **kwargs):
                with open(out_path, "wb") as handle:
                    handle.write(b"video")
                return out_path

            def fake_post(url, count=1, timeout=30):
                return [{"title": "t", "url": "https://curiousmantor.blogspot.com/2026/12/reel3.html",
                         "published": "2026-12-07T00:00:00+09:00", "html": "<p>본문</p>"}]

            env = {k: v for k, v in os.environ.items() if not k.startswith("IG_UMSPORTS_")}
            buffer = io.StringIO()
            with mock.patch.object(make_short, "fetch_posts", side_effect=fake_post), \
                    mock.patch.object(make_short, "render", side_effect=fake_render), \
                    mock.patch.object(make_short, "upload_video",
                                      return_value=("https://youtu.be/abc", {"status": {"privacyStatus": "private"}})), \
                    mock.patch.object(make_short, "upload_reel",
                                      side_effect=AssertionError("must not call")), \
                    mock.patch.dict(os.environ, env, clear=True), \
                    redirect_stdout(buffer):
                code = make_short.main(["--upload", "--reels", "--script", script, "--out", out,
                                        "--no-bgm", "--state-file", os.path.join(workdir, "state.txt")])
            self.assertEqual(code, 0)
            self.assertIn("[Reels] skipped", buffer.getvalue())


if __name__ == "__main__":
    unittest.main()
