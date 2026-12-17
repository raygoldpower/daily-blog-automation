"""설명란 맨 위 링크(재생목록·지난 편) 테스트 — 네트워크 없이 oEmbed 를 흉내 낸다.

실행:
    python3 -m unittest tests.test_shorts_links -v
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

import content_rules  # noqa: E402
import make_short  # noqa: E402

PLAYLIST_URL = "https://www.youtube.com/playlist?list=PLV8j2FfTmFk0"
PREV_URL = "https://youtu.be/AbCdEf12345"
OLDER_URL = "https://youtu.be/OlDeR999999"

STATE = (
    "# 최근 사용한 명언 (최신이 위)\n"
    "2026-12-17\tgureum-20261217-pm\t유엠스포츠\twarm_piano\t" + PREV_URL + "\tevening\t\t지난 편 제목\tG\n"
    "2026-12-17\tgureum-20261217-am\t유엠스포츠\twarm_piano\t" + OLDER_URL + "\tmorning\t\t그 전 편\tG\n"
)

SCRIPT = {"title": "발목이 자꾸 접질리면", "quote": "발목이 자꾸 접질리면 걷기가 불편해져요.",
          "tags": ["유엠스포츠", "발목", "운동"], "keywords": ["발목"], "format": "B"}


class LinkCase(unittest.TestCase):
    """임시 기록·링크 파일을 만들고, oEmbed 는 흉내 낸 것으로 바꾼다."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state = os.path.join(self.tmp.name, "recent_quotes.txt")
        self.links = os.path.join(self.tmp.name, "shorts_links.json")
        with open(self.state, "w", encoding="utf-8") as handle:
            handle.write(STATE)
        with open(self.links, "w", encoding="utf-8") as handle:
            json.dump({"playlist_url": PLAYLIST_URL,
                       "playlist_title": "실전 운동 쇼츠 전체 보기"}, handle)

    def tearDown(self):
        self.tmp.cleanup()

    def fetch(self, titles):
        """video_id → (제목, 살아있는지) 표를 돌려주는 가짜 oEmbed."""
        def _fetch(video_id):
            return titles.get(video_id, ("", False))
        return _fetch

    def description(self, titles=None, script=None, links_file=None):
        return make_short.build_youtube_description(
            dict(SCRIPT if script is None else script),
            state_file=self.state,
            links_file=self.links if links_file is None else links_file,
            fetch=self.fetch(titles if titles is not None else
                             {"AbCdEf12345": ("지난 편 제목 — 유엠스포츠", True)}))


class FirstLineTests(LinkCase):
    def test_the_first_line_is_the_playlist_link(self):
        first = self.description().splitlines()[0]
        self.assertEqual(first, "▶ 실전 운동 쇼츠 전체 보기: " + PLAYLIST_URL)

    def test_the_second_line_is_the_previous_episode(self):
        lines = self.description().splitlines()
        self.assertEqual(lines[1], "▷ 지난 편 이어보기: 지난 편 제목 " + PREV_URL)

    def test_the_description_body_stays_below_a_blank_line(self):
        description = self.description()
        head, body = description.split("\n\n", 1)
        self.assertEqual(head.count("\n"), 1)          # 링크는 두 줄뿐이다
        self.assertNotIn("지난 편 제목", body)
        self.assertEqual(body, make_short.build_description(dict(SCRIPT)).strip())

    def test_the_channel_name_tail_is_trimmed_from_the_previous_title(self):
        title, _url = make_short.previous_short(
            state_file=self.state,
            fetch=self.fetch({"AbCdEf12345": ("달리기 후 종아리 뭉침 — 유엠스포츠", True)}))
        self.assertEqual(title, "달리기 후 종아리 뭉침")


class PreviousPickTests(LinkCase):
    def test_a_deleted_previous_video_is_skipped_for_the_next_one(self):
        description = self.description(
            {"AbCdEf12345": ("", False), "OlDeR999999": ("그 전 편", True)})
        self.assertIn(OLDER_URL, description)
        self.assertNotIn(PREV_URL, description)

    def test_the_recorded_title_is_used_when_the_lookup_has_no_title(self):
        description = self.description({"AbCdEf12345": ("", True)})
        self.assertIn("▷ 지난 편 이어보기: 지난 편 제목 " + PREV_URL, description)

    def test_no_live_previous_video_leaves_only_the_playlist(self):
        head = self.description(
            {"AbCdEf12345": ("", False), "OlDeR999999": ("", False)}
        ).split("\n\n", 1)[0]
        self.assertEqual(head, "▶ 실전 운동 쇼츠 전체 보기: " + PLAYLIST_URL)

    def test_video_ids_are_read_from_every_short_url_shape(self):
        for url in ("https://youtu.be/AbCdEf12345",
                    "https://www.youtube.com/shorts/AbCdEf12345",
                    "https://www.youtube.com/watch?v=AbCdEf12345",
                    "https://www.youtube.com/watch?feature=share&v=AbCdEf12345"):
            self.assertEqual(make_short.youtube_video_id(url), "AbCdEf12345", url)
        self.assertEqual(make_short.youtube_video_id("https://umsports.kr"), "")


class SafetyTests(LinkCase):
    def test_a_banned_word_in_the_previous_title_drops_the_whole_line(self):
        description = self.description({"AbCdEf12345": ("균형 감각을 잡는 법", True)})
        self.assertNotIn("지난 편 이어보기", description)
        self.assertEqual(description.splitlines()[0],
                         "▶ 실전 운동 쇼츠 전체 보기: " + PLAYLIST_URL)
        self.assertEqual(content_rules.find_banned_words(description), [])

    def test_the_link_lines_have_no_banned_word(self):
        lines = make_short.series_link_lines(
            state_file=self.state, links_file=self.links,
            fetch=self.fetch({"AbCdEf12345": ("한 편", True)}))
        for line in lines:
            self.assertEqual(content_rules.find_banned_words(line), [], line)

    def test_other_channels_get_the_caption_without_links(self):
        caption = make_short.build_caption(dict(SCRIPT))
        self.assertNotIn("https://", caption)


class FallbackTests(LinkCase):
    def test_without_a_links_file_only_the_previous_episode_is_added(self):
        missing = os.path.join(self.tmp.name, "없는파일.json")
        description = self.description(links_file=missing)
        self.assertTrue(description.startswith("▷ 지난 편 이어보기: "))
        self.assertNotIn(PLAYLIST_URL, description)

    def test_without_any_link_the_description_is_the_plain_description(self):
        empty_state = os.path.join(self.tmp.name, "빈기록.txt")
        with open(empty_state, "w", encoding="utf-8") as handle:
            handle.write("# 최근 사용한 명언\n")
        description = make_short.build_youtube_description(
            dict(SCRIPT), state_file=empty_state,
            links_file=os.path.join(self.tmp.name, "없는파일.json"), fetch=self.fetch({}))
        self.assertEqual(description, make_short.build_description(dict(SCRIPT)).strip())


class DryRunTests(LinkCase):
    def test_the_dry_run_payload_carries_the_description_with_the_playlist_first(self):
        with mock.patch.object(make_short, "oembed_title",
                               lambda video_id, fetch=None, timeout=8: ("지난 편 제목", True)):
            payload = self._dry_run()
        self.assertTrue(payload["description"].startswith(
            "▶ 실전 운동 쇼츠 전체 보기: " + PLAYLIST_URL))
        self.assertNotIn("https://", payload["caption"])
        self.assertIn(payload["caption"], payload["description"])

    def _dry_run(self):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            make_short.main(["--dry-run", "--no-ai", "--slot", "morning",
                             "--quote-state", self.state, "--links-file", self.links])
        text = buffer.getvalue()
        return json.loads(text[text.index("{"):])


class UploadTests(LinkCase):
    def test_the_youtube_upload_gets_the_description_not_the_bare_caption(self):
        captured = {}

        def fake_upload(path, title, description, tags, privacy="public", category="27"):
            captured["description"] = description
            return "https://youtu.be/NeWNeW12345", {"status": {"privacyStatus": privacy}}

        out = os.path.join(self.tmp.name, "short.mp4")
        with mock.patch.object(make_short, "render", lambda *a, **k: None), \
                mock.patch.object(make_short, "publish_check", lambda *a, **k: True), \
                mock.patch.object(make_short, "upload_video", fake_upload), \
                mock.patch.object(make_short, "oembed_title",
                                  lambda video_id, fetch=None, timeout=8:
                                      ("지난 편 제목", True)):
            make_short.main(["--no-ai", "--upload", "--force", "--slot", "morning",
                             "--out", out, "--quote-state", self.state,
                             "--links-file", self.links])
        description = captured["description"]
        self.assertTrue(description.startswith("▶ 실전 운동 쇼츠 전체 보기: " + PLAYLIST_URL))
        self.assertIn("▷ 지난 편 이어보기: 지난 편 제목 " + PREV_URL, description)
        self.assertNotIn("https://umsports.kr", description)


class AiNoticeTests(unittest.TestCase):
    def test_the_upload_marks_the_video_as_synthetic_media(self):
        """AI 고지 — videos.insert 의 status.containsSyntheticMedia 를 True 로 보낸다."""
        sent = {}

        class FakeResponse:
            def __init__(self, payload=None, headers=None):
                self._payload = payload or {}
                self.headers = headers or {}

            def raise_for_status(self):
                return None

            def json(self):
                return self._payload

        def fake_post(url, params=None, headers=None, json=None, timeout=None):
            sent["json"] = json
            return FakeResponse(headers={"Location": "https://upload.example/put"})

        def fake_put(url, data=None, headers=None, timeout=None):
            return FakeResponse({"id": "NeWNeW12345", "status": {"privacyStatus": "public"}})

        with tempfile.TemporaryDirectory() as tmp:
            video = os.path.join(tmp, "short.mp4")
            with open(video, "wb") as handle:
                handle.write(b"0" * 32)
            with mock.patch.object(make_short, "access_token_from_refresh", lambda: "t"), \
                    mock.patch.object(make_short.requests, "post", fake_post), \
                    mock.patch.object(make_short.requests, "put", fake_put):
                url, _data = make_short.upload_video(video, "제목", "설명", ["#태그"])
        self.assertEqual(url, "https://youtu.be/NeWNeW12345")
        self.assertIs(sent["json"]["status"]["containsSyntheticMedia"], True)
        self.assertEqual(sent["json"]["status"]["privacyStatus"], "public")


if __name__ == "__main__":
    unittest.main()
