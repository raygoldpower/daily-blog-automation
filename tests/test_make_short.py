"""Unit tests for make_short.py (no network, no ffmpeg, no upload).

Run from the repository root:
    python3 -m unittest discover -s tests -v
"""

import os
import sys
import tempfile
import unittest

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

    def test_description_has_link_credits_and_tags(self):
        script = {
            "sentences": ["첫 문장"],
            "post_url": "https://curiousmantor.blogspot.com/2026/12/x.html",
            "tags": ["발목", "유엠스포츠"],
            "images": [{"credit": "사진: Unsplash / A"}, {"credit": "사진: Unsplash / A"}],
        }
        text = make_short.build_description(script)
        self.assertIn("https://curiousmantor.blogspot.com/2026/12/x.html", text)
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


if __name__ == "__main__":
    unittest.main()
