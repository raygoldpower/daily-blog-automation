"""구름이 지정 대본 큐 테스트 (네트워크·ffmpeg·업로드 없음).

2026-12-16 대표님 지시: 구름이가 직접 설계한 대본(컷 4~7개 · 컷당 두 줄까지 · 캡션 3줄 ·
제품 pitch 없음 · 금지어 9개 + 관절 제외)을 그대로 받아 쓰는 통로.
한 줄 12~20자·4컷 17초로 조이던 제한은 없앴다 — 그 제한 때문에 두 줄로 나눠야 할 문장을
한 줄에 구겨 넣어 "숨은 차지만 말은 되는 속도가 정답이에요" 같은 이상한 말이 나갔다.

확인하는 것
  1) 큐 JSON 을 읽어 컷 자막 줄·캡션 3줄을 **한 글자도 고치지 않고** 옮기는가
  2) 컷 검사가 금지어·줄 수(두 줄까지)·길이만 막고, M·B 의 6컷/숫자 1개 규칙은 적용하지 않는가
  3) 지정 대본이 있을 때 AI 대본보다 먼저 쓰이는가(없거나 규격 위반이면 AI 로 넘어가는가)
  4) 컷 수에 따른 렌더 준비(beats·초·캡션)가 맞는가 · 발행 전 검사기에서 막히지 않는가
"""

import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import gureum_queue  # noqa: E402
import make_short  # noqa: E402

# 구름이가 2026-12-16 10:15 KST 에 브리지에 올린 지정 대본 3편(대표님 승인분) 그대로.
GUREUM_SCRIPTS = (
    {
        "slot": "pm",
        "cuts": [
            "열심히 뛰는데 살이 안 빠져요",
            "너무 세게 뛰면 지방 대신 당을 태워요",
            "최대심박수 60~70%로 30분만 뛰세요",
            "숨은 차지만 말은 되는 속도가 정답이에요",
        ],
        "caption": [
            "지방이 타는 심박수 구간이 따로 있어요",
            "220에서 나이 빼고 60~70% 계산해보세요",
            "#유엠스포츠 #러닝 #심박수",
        ],
    },
    {
        "slot": "am",
        "cuts": [
            "전력질주 30초면 다리에 불이 나요",
            "크레아틴 연료가 떨어지고 젖산이 쌓여요",
            "30초 뛰고 90초 쉬는 인터벌로 하세요",
            "젖산을 다시 연료로 쓰는 몸이 돼요",
        ],
        "caption": [
            "다리가 타는 건 젖산이 쌓이는 신호예요",
            "쉬는 시간이 훈련의 절반이에요",
            "#유엠스포츠 #인터벌 #스프린트",
        ],
    },
    {
        "slot": "pm",
        "cuts": [
            "벤치프레스만 하면 어깨가 찌릿해요",
            "어깨가 아니라 굳은 흉추가 범인이에요",
            "폼롤러로 등 위쪽을 60초 굴려보세요",
            "등이 펴지면 어깨 공간이 열려요",
        ],
        "caption": [
            "어깨 통증의 시작은 등일 수 있어요",
            "운동 전에 흉추부터 풀어보세요",
            "#유엠스포츠 #벤치프레스 #어깨",
        ],
    },
)


def run_dry(args, env=None):
    """make_short.main(--dry-run …) 을 돌려 (종료코드, 출력) 을 돌려준다."""
    env = dict(env or {})
    buffer = StringIO()
    with mock.patch.dict(os.environ, env), redirect_stdout(buffer):
        code = make_short.main(list(args) + ["--dry-run"])
    return code, buffer.getvalue()


class NormalizeTests(unittest.TestCase):
    def test_four_cuts_and_three_caption_lines_survive_verbatim(self):
        payload = gureum_queue.normalize(GUREUM_SCRIPTS[0], day="2026-12-16", slot="pm")
        self.assertEqual([cut["text"] for cut in payload["cuts"]],
                         list(GUREUM_SCRIPTS[0]["cuts"]))
        self.assertEqual(payload["caption"], list(GUREUM_SCRIPTS[0]["caption"]))
        self.assertEqual(payload["slot"], "pm")

    def test_a_two_line_cut_keeps_both_lines(self):
        """2026-12-16: 컷당 두 줄을 그대로 쓴다(한 줄로 붙이지 않는다)."""
        data = dict(GUREUM_SCRIPTS[0])
        data["cuts"] = ["달리기 끝나고\n종아리가 굳어요"] + list(GUREUM_SCRIPTS[0]["cuts"][1:])
        payload = gureum_queue.normalize(data, day="2026-12-16", slot="pm")
        self.assertEqual(payload["cuts"][0]["lines"], ["달리기 끝나고", "종아리가 굳어요"])
        self.assertEqual(payload["cuts"][0]["text"], "달리기 끝나고 종아리가 굳어요")
        self.assertEqual(payload["warnings"], [])

    def test_a_cut_can_give_its_lines_as_a_list(self):
        data = dict(GUREUM_SCRIPTS[0])
        data["cuts"] = [{"lines": ["열심히 뛰는데", "살이 안 빠져요"]},
                        *list(GUREUM_SCRIPTS[0]["cuts"][1:])]
        payload = gureum_queue.normalize(data, day="2026-12-16", slot="pm")
        self.assertEqual(payload["cuts"][0]["lines"], ["열심히 뛰는데", "살이 안 빠져요"])

    def test_three_lines_in_one_cut_only_warns(self):
        data = dict(GUREUM_SCRIPTS[0])
        data["cuts"] = ["하나\n둘\n셋"] + list(GUREUM_SCRIPTS[0]["cuts"][1:])
        payload = gureum_queue.normalize(data, day="2026-12-16", slot="pm")
        self.assertEqual(len(payload["cuts"][0]["lines"]), 3)
        self.assertTrue(any("두 줄까지" in note for note in payload["warnings"]))

    def test_a_cut_object_can_carry_a_search_query(self):
        data = {
            "cuts": [{"text": "열심히 뛰는데 살이 안 빠져요", "search": "runner close up"},
                     {"text": "너무 세게 뛰면 지방 대신 당을 태워요"},
                     {"text": "최대심박수 60~70%로 30분만 뛰세요"},
                     {"text": "숨은 차지만 말은 되는 속도가 정답이에요"}],
            "caption": ["한 줄", "두 줄", "#태그"],
        }
        payload = gureum_queue.normalize(data, day="2026-12-16", slot="pm")
        self.assertEqual(payload["cuts"][0]["search"], "runner close up")
        self.assertEqual(payload["cuts"][1]["search"], "")

    def test_hashtags_are_collected_from_the_caption(self):
        payload = gureum_queue.normalize(GUREUM_SCRIPTS[1], day="2026-12-17", slot="am")
        for tag in ("유엠스포츠", "인터벌", "스프린트"):
            self.assertIn(tag, payload["tags"])

    def test_three_cuts_is_refused(self):
        data = dict(GUREUM_SCRIPTS[0])
        data["cuts"] = list(GUREUM_SCRIPTS[0]["cuts"])[:3]
        with self.assertRaises(ValueError):
            gureum_queue.normalize(data, day="2026-12-16", slot="pm")

    def test_four_to_seven_cuts_are_accepted(self):
        base = list(GUREUM_SCRIPTS[0]["cuts"])
        for count in (4, 5, 6, 7):
            with self.subTest(cuts=count):
                data = dict(GUREUM_SCRIPTS[0], cuts=(base * 2)[:count])
                payload = gureum_queue.normalize(data, day="2026-12-16", slot="pm")
                self.assertEqual(len(payload["cuts"]), count)

    def test_eight_cuts_is_refused(self):
        base = list(GUREUM_SCRIPTS[0]["cuts"])
        data = dict(GUREUM_SCRIPTS[0], cuts=(base * 2)[:8])
        with self.assertRaises(ValueError):
            gureum_queue.normalize(data, day="2026-12-16", slot="pm")

    def test_quote_id_from_the_queue_is_kept(self):
        payload = gureum_queue.normalize(dict(GUREUM_SCRIPTS[0], quote_id="gureum-20261216-pm-v2"),
                                         day="2026-12-16", slot="pm")
        self.assertEqual(payload["id"], "gureum-20261216-pm-v2")

    def test_an_empty_cut_is_refused(self):
        data = dict(GUREUM_SCRIPTS[0])
        data["cuts"] = ["", *list(GUREUM_SCRIPTS[0]["cuts"])[1:]]
        with self.assertRaises(ValueError):
            gureum_queue.normalize(data, day="2026-12-16", slot="pm")


class QueryTests(unittest.TestCase):
    def test_given_search_is_kept_and_missing_ones_are_guessed(self):
        payload = gureum_queue.normalize(GUREUM_SCRIPTS[0], day="2026-12-16", slot="pm")
        queries = gureum_queue.guess_queries(payload["cuts"])
        self.assertEqual(len(queries), 4)
        self.assertTrue(all(len(query.split()) >= 2 for query in queries))

    def test_given_query_wins(self):
        cuts = [{"text": "가" * 6, "search": "runner close up"} for _ in range(4)]
        self.assertEqual(gureum_queue.guess_queries(cuts), ["runner close up"] * 4)


class DifficultyTests(unittest.TestCase):
    """4컷 검사는 금지어·줄바꿈·길이 안전만 본다."""

    def _problems(self, data):
        quote, problems = make_short.gureum_from_payload(
            data, day=make_short.datetime.date(2026, 12, 16), slot="pm")
        return quote, problems, make_short.gureum_cut_problems(quote)[1]

    def test_approved_scripts_pass_without_problems(self):
        for script in GUREUM_SCRIPTS:
            with self.subTest(first=script["cuts"][0]):
                _, problems, _ = self._problems(script)
                self.assertEqual(problems, [])

    def test_no_number_is_fine(self):
        data = {"cuts": ["어깨가 자꾸 올라가요", "가슴 근육이 굳어서 그래요",
                         "벽에 팔을 대고 서 보세요", "숨을 쉬면 어깨가 내려가요"],
                "caption": ["한 줄", "두 줄", "#유엠스포츠"]}
        _, problems, _ = self._problems(data)
        self.assertEqual(problems, [])

    def test_two_lines_per_cut_is_fine_and_three_is_refused(self):
        quote = make_short.gureum_from_payload(
            GUREUM_SCRIPTS[0], day=make_short.datetime.date(2026, 12, 16), slot="pm")[0]
        quote["body_lines"] = [["짧은 첫 줄입니다", "짧은 둘째 줄입니다"],
                              ["짧은 문장입니다"], ["짧은 문장입니다"]]
        problems, _ = make_short.gureum_cut_problems(quote)
        self.assertEqual(problems, [])
        quote["body_lines"] = [["짧은 첫 줄입니다", "짧은 둘째 줄입니다", "짧은 셋째 줄입니다"],
                              ["짧은 문장입니다"], ["짧은 문장입니다"]]
        problems, _ = make_short.gureum_cut_problems(quote)
        self.assertTrue(any("두 줄까지" in problem for problem in problems))

    def test_too_long_line_is_refused(self):
        data = dict(GUREUM_SCRIPTS[0])
        data["cuts"] = ["가" * 25, *list(GUREUM_SCRIPTS[0]["cuts"])[1:]]
        _, problems, _ = self._problems(data)
        self.assertTrue(any("자를 넘습니다" in problem for problem in problems))

    def test_banned_word_is_refused(self):
        data = dict(GUREUM_SCRIPTS[0])
        data["cuts"] = ["무릎 통증을 치료하는 방법이에요", *list(GUREUM_SCRIPTS[0]["cuts"])[1:]]
        _, problems, _ = self._problems(data)
        self.assertTrue(any("치료" in problem for problem in problems))

    def test_joint_word_and_product_pitch_only_warn(self):
        data = dict(GUREUM_SCRIPTS[0])
        data["cuts"] = ["무릎 관절에 보호대를 채워요", *list(GUREUM_SCRIPTS[0]["cuts"])[1:]]
        _, problems, warnings = self._problems(data)
        self.assertEqual(problems, [])
        self.assertTrue(any("관절" in note for note in warnings))
        self.assertTrue(any("보호대" in note for note in warnings))


class ScriptTests(unittest.TestCase):
    def _script(self, data, slot="pm"):
        quote = make_short.gureum_from_payload(
            data, day=make_short.datetime.date(2026, 12, 16), slot=slot)[0]
        return quote, make_short.quote_script(quote)

    def test_four_cuts_twenty_two_seconds(self):
        """2026-12-16: 4컷 17초 제한을 없앴다 — 컷당 5~6초(4컷 22초)."""
        _, script = self._script(GUREUM_SCRIPTS[0])
        self.assertEqual(make_short.script_format(script), make_short.G_FORMAT)
        self.assertEqual(make_short.beats_for(script),
                         ("intro", "body_1", "body_2", "body_3"))
        total = sum(make_short.beat_weights(make_short.beats_for(script), "G"))
        self.assertTrue(20 <= total <= 24, total)
        self.assertLessEqual(make_short.G_CUT_SECONDS, 6.0)

    def test_six_cuts_get_six_cut_names_and_seconds(self):
        data = dict(GUREUM_SCRIPTS[0])
        data["cuts"] = list(GUREUM_SCRIPTS[0]["cuts"]) + ["하나 더", "둘 더"]
        _, script = self._script(data)
        beats = make_short.beats_for(script)
        self.assertEqual(beats, ("intro", "body_1", "body_2", "body_3", "body_4", "body_5"))
        total = sum(make_short.beat_weights(beats, "G"))
        self.assertTrue(make_short.G_MIN_SECONDS <= total <= make_short.G_MAX_SECONDS, total)

    def test_two_line_cut_becomes_two_screen_lines(self):
        data = dict(GUREUM_SCRIPTS[0])
        data["cuts"] = [{"lines": ["열심히 뛰는데", "살이 안 빠져요"]},
                        *list(GUREUM_SCRIPTS[0]["cuts"][1:])]
        _, script = self._script(data)
        layers = make_short.act_layers(script)
        self.assertEqual(layers[0]["lines"], ["열심히 뛰는데", "살이 안 빠져요"])
        self.assertEqual(len(layers), 4)

    def test_screen_lines_are_the_designated_lines(self):
        _, script = self._script(GUREUM_SCRIPTS[0])
        self.assertEqual(script["intro_lines"], [GUREUM_SCRIPTS[0]["cuts"][0]])
        self.assertEqual([group[0] for group in script["body_lines"]],
                         list(GUREUM_SCRIPTS[0]["cuts"][1:]))

    def test_caption_is_the_three_given_lines(self):
        _, script = self._script(GUREUM_SCRIPTS[0])
        self.assertEqual(make_short.build_caption(script),
                         "\n".join(GUREUM_SCRIPTS[0]["caption"]))

    def test_description_keeps_the_caption_and_adds_the_safety_line(self):
        _, script = self._script(GUREUM_SCRIPTS[0])
        description = make_short.build_description(script)
        self.assertTrue(description.startswith(GUREUM_SCRIPTS[0]["caption"][0]))
        self.assertIn(make_short.DISCLAIMER, description)

    def test_no_top_title_without_a_given_pinned_title(self):
        _, script = self._script(GUREUM_SCRIPTS[0])
        self.assertEqual(make_short.top_title_lines(script), [])
        self.assertIsNone(make_short.pinned_title_layer(script))

    def test_given_pinned_title_is_used(self):
        data = dict(GUREUM_SCRIPTS[0])
        data["pinned_title"] = ["살이 안 빠지는", "심박수가 있어요"]
        _, script = self._script(data)
        self.assertEqual(make_short.top_title_lines(script),
                         ["살이 안 빠지는", "심박수가 있어요"])

    def test_text_layers_cover_the_four_cuts(self):
        _, script = self._script(GUREUM_SCRIPTS[0])
        layers = make_short.act_layers(script)
        self.assertEqual([layer["name"] for layer in layers],
                         ["intro", "body_1", "body_2", "body_3"])
        self.assertEqual([layer["lines"] for layer in layers],
                         [[line] for line in GUREUM_SCRIPTS[0]["cuts"]])

    def test_nothing_is_cut_or_trimmed(self):
        _, script = self._script(GUREUM_SCRIPTS[2])
        shown = [layer["lines"][0] for layer in make_short.act_layers(script)]
        self.assertEqual(shown, list(GUREUM_SCRIPTS[2]["cuts"]))


class QueueFileTests(unittest.TestCase):
    def _write(self, folder, name, data):
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, name)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False)
        return path

    def test_file_name_follows_the_bridge_convention(self):
        self.assertEqual(gureum_queue.file_name("2026-12-16", "pm"), "2026-12-16-pm.json")
        self.assertEqual(gureum_queue.file_name("2026-12-16", "morning"),
                         "2026-12-16-am.json")
        self.assertEqual(gureum_queue.slot_key("evening"), "pm")
        self.assertEqual(gureum_queue.slot_key("오전"), "am")

    def test_local_file_is_read_and_normalized(self):
        with tempfile.TemporaryDirectory() as folder:
            self._write(folder, "2026-12-16-pm.json",
                        dict(GUREUM_SCRIPTS[0], source="gureum", format="G"))
            source, payload = gureum_queue.load_local("2026-12-16", "pm", queue_dir=folder)
            self.assertTrue(source.endswith("2026-12-16-pm.json"))
            self.assertEqual(len(payload["cuts"]), 4)

    def test_missing_file_is_not_an_error(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(gureum_queue.load_local("2026-12-16", "am", queue_dir=folder),
                             (None, None))

    def test_remote_lookup_without_a_token_is_skipped(self):
        with mock.patch.dict(os.environ, {"GITHUB_PAT_PICKLE": "", "GUREUM_BRIDGE_TOKEN": "",
                                          "GITHUB_TOKEN": ""}):
            self.assertIsNone(gureum_queue.fetch_remote("2026-12-16", "pm"))


class MainQueueTests(unittest.TestCase):
    """main() 이 지정 대본을 AI 대본보다 먼저 쓰는가."""

    def setUp(self):
        self.folder = tempfile.mkdtemp()

    def _queue(self, slot="pm", data=None):
        path = os.path.join(self.folder, "2026-12-16-%s.json" % slot)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data or GUREUM_SCRIPTS[0], handle, ensure_ascii=False)
        return path

    def test_queue_script_wins_over_ai(self):
        self._queue()
        day = make_short.today_kst().strftime("%Y-%m-%d")
        os.rename(os.path.join(self.folder, "2026-12-16-pm.json"),
                  os.path.join(self.folder, "%s-pm.json" % day))
        code, output = run_dry(["--queue-dir", self.folder, "--slot", "evening"],
                               env={"SHORTS_GUREUM_QUEUE": "on", "ANTHROPIC_API_KEY": ""})
        self.assertEqual(code, 0)
        self.assertIn("[Queue] 구름이 지정 대본 사용", output)
        self.assertIn(GUREUM_SCRIPTS[0]["cuts"][0], output)
        self.assertIn(GUREUM_SCRIPTS[0]["caption"][0], output)

    def test_off_switch_ignores_the_queue(self):
        day = make_short.today_kst().strftime("%Y-%m-%d")
        with open(os.path.join(self.folder, "%s-pm.json" % day), "w", encoding="utf-8") as handle:
            json.dump(GUREUM_SCRIPTS[0], handle, ensure_ascii=False)
        code, output = run_dry(["--queue-dir", self.folder, "--slot", "evening"],
                               env={"SHORTS_GUREUM_QUEUE": "off", "ANTHROPIC_API_KEY": ""})
        self.assertEqual(code, 0)
        self.assertNotIn("[Queue] 구름이 지정 대본 사용", output)

    def test_no_queue_flag_ignores_the_queue(self):
        day = make_short.today_kst().strftime("%Y-%m-%d")
        with open(os.path.join(self.folder, "%s-pm.json" % day), "w", encoding="utf-8") as handle:
            json.dump(GUREUM_SCRIPTS[0], handle, ensure_ascii=False)
        code, output = run_dry(["--queue-dir", self.folder, "--slot", "evening", "--no-queue"],
                               env={"SHORTS_GUREUM_QUEUE": "on", "ANTHROPIC_API_KEY": ""})
        self.assertEqual(code, 0)
        self.assertNotIn("[Queue] 구름이 지정 대본 사용", output)

    def test_rule_breaking_queue_script_falls_back_instead_of_publishing(self):
        day = make_short.today_kst().strftime("%Y-%m-%d")
        broken = dict(GUREUM_SCRIPTS[0])
        broken["cuts"] = ["무릎 통증을 치료하는 방법이에요", *list(GUREUM_SCRIPTS[0]["cuts"])[1:]]
        with open(os.path.join(self.folder, "%s-pm.json" % day), "w", encoding="utf-8") as handle:
            json.dump(broken, handle, ensure_ascii=False)
        code, output = run_dry(["--queue-dir", self.folder, "--slot", "evening"],
                               env={"SHORTS_GUREUM_QUEUE": "on", "ANTHROPIC_API_KEY": ""})
        self.assertEqual(code, 0)
        self.assertIn("구름이 지정 대본이 규격에 걸렸습니다", output)
        self.assertNotIn("[Queue] 구름이 지정 대본 사용", output)


class ClipBackdropTests(unittest.TestCase):
    def test_box_clip_is_padded_to_the_full_frame(self):
        """사진 박스 클립도 1080x1920 으로 내보낸다 — 사진 컷과 크기가 다르면 크로스페이드가 깨졌다."""
        with mock.patch.object(make_short.subprocess, "run") as run:
            make_short.render_clip_backdrop("clip.mp4", 1.0, "out.mp4")
        argv = run.call_args[0][0]
        graph = argv[argv.index("-filter_complex") + 1]
        self.assertIn("pad=%d:%d" % (make_short.WIDTH, make_short.HEIGHT), graph)


class PublishCheckTests(unittest.TestCase):
    """발행 전 검사기(scripts/check_short.py)가 지정 대본을 막지 않는가."""

    def test_designated_script_has_no_blocking_findings(self):
        sys.path.insert(0, os.path.join(ROOT, "scripts"))
        try:
            import check_short
        finally:
            sys.path.pop(0)
        quote = make_short.gureum_from_payload(
            GUREUM_SCRIPTS[0], day=make_short.datetime.date(2026, 12, 16), slot="pm")[0]
        script = make_short.quote_script(quote)
        meta = {
            "quote": script.get("quote_lines"),
            "body_lines": script.get("body_lines"),
            "kill": script.get("kill_lines"),
            "author": script.get("author"),
        }
        cues = check_short.script_cues(meta)
        findings, summary = check_short.check_text(cues, check_short.DEFAULTS)
        self.assertEqual(summary["hard_lines"], [])
        self.assertEqual(summary["incomplete"], [])
        self.assertEqual(summary["tone_mix"], [])
        self.assertEqual(summary["hospital"], [])
        self.assertEqual(summary["fake_experience"], [])


class PhotoTopicTests(unittest.TestCase):
    """2026-12-16: 러닝·심박수 편에 공원 요가 사진이 깔린 문제 — 다른 운동 사진을 거른다."""

    YOGA = {
        "url": "https://images.pexels.com/photos/40237583/pexels-photo-40237583.jpeg",
        "credit": "사진: Pexels / Noval Gani",
        "alt": "A group practicing yoga outdoors in a Jakarta park, promoting wellness and mindfulness.",
        "fit": "cover",
    }
    JOG = {
        "url": "https://images.pexels.com/photos/8533790/pexels-photo-8533790.jpeg",
        "credit": "사진: Pexels / KoolShooters",
        "alt": "Adult man jogging on an outdoor track surrounded by greenery on a sunny day.",
        "fit": "cover",
    }
    TREADMILL = {
        "url": "https://images.pexels.com/photos/5411023/pexels-photo-5411023.jpeg",
        "credit": "사진: Pexels / Pietro Saura",
        "alt": "Treadmills in a gym facing large windows with nature view outdoors.",
        "fit": "cover",
    }

    def test_yoga_photo_is_dropped_for_a_running_query(self):
        self.assertTrue(make_short._photo_off_topic(self.YOGA, "runner jogging park close up"))

    def test_running_photo_is_kept(self):
        self.assertFalse(make_short._photo_off_topic(self.JOG, "runner jogging park close up"))
        self.assertFalse(make_short._photo_off_topic(self.TREADMILL, "runner treadmill close up"))

    def test_a_yoga_query_may_use_a_yoga_photo(self):
        self.assertFalse(make_short._photo_off_topic(self.YOGA, "yoga stretching close up"))

    def test_stretching_is_dropped_for_a_running_query(self):
        photo = dict(self.JOG, alt="Runner stretching before a race on the track.")
        self.assertTrue(make_short._photo_off_topic(photo, "runner jogging park close up"))

    def test_candidate_picks_the_running_photo_not_the_yoga_one(self):
        found, _sporty = make_short._sporty_candidate(
            [self.YOGA, self.JOG], "runner jogging park close up", set())
        self.assertIsNotNone(found)
        self.assertEqual(found["url"], self.JOG["url"])

    def test_only_off_topic_candidates_leave_the_slot_empty(self):
        found, sporty = make_short._sporty_candidate(
            [self.YOGA], "runner jogging park close up", set())
        self.assertIsNone(found)
        self.assertIsNone(sporty)


class SubtitleBoxTests(unittest.TestCase):
    """두 줄 자막 박스가 오른쪽 쇼츠 버튼 영역을 침범하지 않는가(실제 PNG 픽셀로 확인)."""

    LINES = ["숨은 차지만 옆 사람과", "대화는 할 수 있는 속도예요"]

    def _bbox(self, box=True):
        layer = {"name": "intro", "lines": self.LINES, "center": make_short.G_TEXT_CENTER_Y,
                 "max_size": make_short.G_SUBTITLE_MAX_FONT,
                 "min_size": make_short.G_SUBTITLE_MIN_FONT, "box": box}
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "layer.png")
            with redirect_stdout(StringIO()):
                make_short.render_overlay(layer, path)
            from PIL import Image
            image = Image.open(path)
            return image.split()[-1].getbbox()

    def test_box_stays_inside_the_safe_margins(self):
        left, top, right, bottom = self._bbox(box=True)
        self.assertGreaterEqual(left, make_short.SAFE_MARGIN_X - 2)
        self.assertLessEqual(right, make_short.WIDTH - make_short.SAFE_MARGIN_X + 2)
        # 오른쪽 버튼 열(대략 940px 부터)을 넘지 않는다.
        self.assertLessEqual(right, make_short.WIDTH - make_short.SAFE_MARGIN_X)

    def test_two_lines_are_drawn_in_two_rows(self):
        _left, top, _right, bottom = self._bbox(box=True)
        # 두 줄이면 박스 높이가 한 줄(글자 1개 높이)보다 확실히 크다.
        self.assertGreater(bottom - top, make_short.G_SUBTITLE_MIN_FONT * 2)


class StandardV3QueueTests(unittest.TestCase):
    """기준 v3 (2026-12-19) — 4기둥·엄지 축·컷별 프롬프트(실물 양말 스펙)·과장 표현."""

    def _problems(self, data):
        quote, problems = make_short.gureum_from_payload(
            data, day=make_short.datetime.date(2026, 12, 19), slot="pm")
        return quote, problems, make_short.gureum_cut_problems(quote)[1]

    def test_pillar_axis_and_cut_prompt_are_kept(self):
        prompt = make_short.content_v3.build_cut_prompt(1, "자막", "turns left")
        data = dict(GUREUM_SCRIPTS[0],
                    pillar="운동법",
                    axis_link="엄지가 바닥을 잡아야 스텝이 흔들리지 않는다",
                    cuts=[{"text": GUREUM_SCRIPTS[0]["cuts"][0], "framing": "low-angle close-up",
                           "prompt": prompt}] + list(GUREUM_SCRIPTS[0]["cuts"][1:]))
        payload = gureum_queue.normalize(data, day="2026-12-19", slot="pm")
        self.assertEqual(payload["pillar"], "운동법")
        self.assertEqual(payload["axis_link"], "엄지가 바닥을 잡아야 스텝이 흔들리지 않는다")
        self.assertEqual(payload["cuts"][0]["prompt"], prompt)
        self.assertEqual(payload["cuts"][0]["framing"], "low-angle close-up")
        quote, problems, warnings = self._problems(data)
        self.assertEqual(problems, [])
        self.assertEqual(quote["pillar"], "운동법")
        self.assertEqual(quote["cut_prompts"][0], prompt)
        self.assertFalse(any("4기둥" in note for note in warnings), warnings)

    def test_missing_v3_fields_only_warn(self):
        _, problems, warnings = self._problems(GUREUM_SCRIPTS[0])
        self.assertEqual(problems, [])
        self.assertTrue(any("4기둥" in note for note in warnings), warnings)
        self.assertTrue(any("axis_link" in note for note in warnings), warnings)

    def test_wrong_pillar_is_refused(self):
        data = dict(GUREUM_SCRIPTS[0], pillar="명언")
        _, problems, _ = self._problems(data)
        self.assertTrue(any("4기둥" in p for p in problems), problems)

    def test_vertical_calf_logo_in_cut_prompt_is_refused(self):
        wrong = ("[Subject] black tabi socks (big toe separated only, arch logo on instep, "
                 "blank ankle front, UM SPORTS vertical on back calf, NO sole logo)")
        data = dict(GUREUM_SCRIPTS[0],
                    cuts=[{"text": GUREUM_SCRIPTS[0]["cuts"][0], "prompt": wrong}]
                    + list(GUREUM_SCRIPTS[0]["cuts"][1:]))
        _, problems, _ = self._problems(data)
        self.assertTrue(any("종아리 세로" in p for p in problems), problems)

    def test_exaggeration_in_designated_script_is_refused(self):
        data = dict(GUREUM_SCRIPTS[0])
        data["cuts"] = ["엉덩이가 잠들면 무릎이 무너진다", *list(GUREUM_SCRIPTS[0]["cuts"])[1:]]
        _, problems, _ = self._problems(data)
        self.assertTrue(any("과장·공포" in p and "무너진다" in p for p in problems), problems)


class SafetyCheckTests(unittest.TestCase):
    """scripts/check_short.py 가 금지어·과장 표현을 발행 전 검사 항목으로 잡는가."""

    def _check_short(self):
        sys.path.insert(0, os.path.join(ROOT, "scripts"))
        try:
            import check_short
        finally:
            sys.path.pop(0)
        return check_short

    def test_banned_and_exaggeration_are_found_in_published_text(self):
        check_short = self._check_short()
        meta = {"title": "무릎이 무너진다", "quote": ["균형을 잡아요"],
                "body_lines": [["발바닥이 찢어진다"]],
                "hook_lines": ["무너진다", "찢어진다"], "tags": ["유엠스포츠"]}
        banned, exaggerated = check_short.safety_findings(meta)
        self.assertIn("균형", banned)
        self.assertIn("무너진다", exaggerated)
        self.assertIn("찢어진다", exaggerated)
        self.assertIn("safety", [key for key, _label in check_short.ITEM_ORDER])

    def test_clean_script_passes_safety(self):
        check_short = self._check_short()
        self.assertEqual(check_short.safety_findings({"title": "발목이 흔들릴 때",
                                                      "quote": ["벽을 짚고 20초 버텨요"]}), ([], []))

    def test_brand_english_spelling_in_published_text_is_found(self):
        check_short = self._check_short()
        meta = {"title": "thUMbs 엄지에서 시작", "tags": ["유엠스포츠"]}
        self.assertTrue(check_short.safety_brand_spelling(meta))
        self.assertEqual(check_short.safety_brand_spelling({"title": "엄지로 버텨요"}), [])


if __name__ == "__main__":
    unittest.main()
