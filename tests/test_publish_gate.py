"""발행 게이트(publish_gate)와 각 스크립트의 게이트 연결 단위 테스트.

네트워크·발행·렌더링을 하지 않는다.

실행
    python3 -m pytest -q
    python3 -m unittest discover -s tests -v
"""

import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import main  # noqa: E402
import main2  # noqa: E402
import make_short  # noqa: E402
import publish_gate  # noqa: E402
import request_indexing  # noqa: E402

KST = publish_gate.KST
UTC = timezone.utc


def kst(year, month, day, hour=0, minute=0, second=0):
    return datetime(year, month, day, hour, minute, second, tzinfo=KST)


def capture(func, *args, **kwargs):
    """함수를 돌리고 (결과, 출력) 을 돌려준다."""
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        result = func(*args, **kwargs)
    return result, buffer.getvalue()


# ---------------------------------------------------------------------------
# 목표 시각 해석
# ---------------------------------------------------------------------------
class TargetTests(unittest.TestCase):
    def test_parse_target_accepts_hh_mm(self):
        self.assertEqual(publish_gate.parse_target("08:00"), (8, 0))
        self.assertEqual(publish_gate.parse_target(" 11:30 "), (11, 30))
        self.assertEqual(publish_gate.parse_target("7:05"), (7, 5))
        self.assertEqual(publish_gate.parse_target("23:59"), (23, 59))

    def test_parse_target_rejects_bad_values(self):
        for value in ("", None, "8", "08:00:00", "25:00", "08:60", "abc"):
            with self.assertRaises(ValueError):
                publish_gate.parse_target(value)

    def test_target_datetime_is_on_the_same_kst_day(self):
        now = kst(2026, 12, 9, 7, 12)
        self.assertEqual(publish_gate.target_datetime(now, "08:00"), kst(2026, 12, 9, 8, 0))

    def test_is_after_target_boundaries(self):
        self.assertFalse(publish_gate.is_after_target(kst(2026, 12, 9, 7, 59, 59), "08:00"))
        self.assertTrue(publish_gate.is_after_target(kst(2026, 12, 9, 8, 0), "08:00"))
        self.assertTrue(publish_gate.is_after_target(kst(2026, 12, 9, 8, 1), "08:00"))

    def test_is_after_target_reads_utc_in_kst(self):
        # 23:00 UTC = 08:00 KST (다음 날)
        self.assertTrue(publish_gate.is_after_target(
            datetime(2026, 12, 8, 23, 0, tzinfo=UTC), "08:00"))
        # 22:59 UTC = 07:59 KST
        self.assertFalse(publish_gate.is_after_target(
            datetime(2026, 12, 8, 22, 59, tzinfo=UTC), "08:00"))

    def test_naive_datetime_is_read_as_kst(self):
        self.assertEqual(publish_gate.now_kst(datetime(2026, 12, 9, 8, 0)).tzinfo, KST)


# ---------------------------------------------------------------------------
# 게이트 판정
# ---------------------------------------------------------------------------
class GateTests(unittest.TestCase):
    def test_scheduled_run_before_target_is_skipped(self):
        allowed, message = publish_gate.check_gate(
            "08:00", now=kst(2026, 12, 9, 7, 12), published_today=False, scheduled=True)
        self.assertFalse(allowed)
        self.assertTrue(message.startswith("[Skip]"))
        self.assertIn("08:00 KST 전", message)
        self.assertIn("07:12 KST", message)

    def test_scheduled_run_at_target_publishes(self):
        allowed, message = publish_gate.check_gate(
            "08:00", now=kst(2026, 12, 9, 8, 0), published_today=False, scheduled=True)
        self.assertTrue(allowed)
        self.assertTrue(message.startswith("[Run]"))

    def test_scheduled_run_after_target_publishes_once(self):
        allowed, message = publish_gate.check_gate(
            "08:00", now=kst(2026, 12, 9, 9, 3), published_today=False, scheduled=True)
        self.assertTrue(allowed)
        self.assertIn("오늘 발행 전", message)

    def test_scheduled_run_after_target_skips_when_published(self):
        allowed, message = publish_gate.check_gate(
            "08:00", now=kst(2026, 12, 9, 9, 3), published_today=True, scheduled=True)
        self.assertFalse(allowed)
        self.assertIn("오늘(2026-12-09) 이미 발행했습니다", message)
        self.assertIn("force=true", message)

    def test_force_overrides_both_gates(self):
        allowed, message = publish_gate.check_gate(
            "08:00", now=kst(2026, 12, 9, 6, 0), published_today=True,
            force=True, scheduled=True)
        self.assertTrue(allowed)
        self.assertIn("force=true", message)

    def test_manual_run_ignores_the_time_gate(self):
        allowed, message = publish_gate.check_gate(
            "08:00", now=kst(2026, 12, 9, 6, 0), published_today=False, scheduled=False)
        self.assertTrue(allowed)
        self.assertIn("수동 실행", message)

    def test_manual_run_still_respects_todays_post(self):
        allowed, message = publish_gate.check_gate(
            "08:00", now=kst(2026, 12, 9, 19, 0), published_today=True, scheduled=False)
        self.assertFalse(allowed)
        self.assertIn("[Skip]", message)

    def test_label_and_publish_word_are_used(self):
        _, message = publish_gate.check_gate(
            "11:00", now=kst(2026, 12, 9, 11, 5), published_today=True,
            label="색인 상태 조회", publish_word="조회")
        self.assertIn("색인 상태 조회 |", message)
        self.assertIn("이미 조회했습니다", message)

    def test_published_today_lookup_is_deferred_until_needed(self):
        calls = []

        def lookup():
            calls.append(1)
            return False

        # 시각 게이트에서 걸러지면 조회하지 않는다(매시간 도는 실행의 API 호출을 아낀다).
        publish_gate.check_gate("08:00", now=kst(2026, 12, 9, 3, 0),
                                published_today=lookup, scheduled=True)
        self.assertEqual(calls, [])
        publish_gate.check_gate("08:00", now=kst(2026, 12, 9, 8, 30),
                                published_today=lookup, scheduled=True)
        self.assertEqual(calls, [1])

    def test_unknown_publish_state_skips_instead_of_double_posting(self):
        # 발행 여부를 확인할 수 없으면 중복 발행을 막기 위해 건너뛴다(다음 정시에 재시도).
        allowed, message = publish_gate.check_gate(
            "08:00", now=kst(2026, 12, 9, 9, 0), published_today=None, scheduled=True)
        self.assertFalse(allowed)
        self.assertIn("확인하지 못했습니다", message)

    def test_apply_gate_prints_and_returns_bool(self):
        allowed, output = capture(publish_gate.apply_gate, "08:00",
                                  now=kst(2026, 12, 9, 7, 0), published_today=False)
        self.assertFalse(allowed)
        self.assertIn("[Skip]", output)


class DatetimeParseTests(unittest.TestCase):
    def test_parse_iso_datetime_handles_blogger_formats(self):
        parsed = publish_gate.parse_iso_datetime("2026-12-09T08:05:00.000+09:00")
        self.assertEqual(parsed.astimezone(KST), kst(2026, 12, 9, 8, 5))
        parsed = publish_gate.parse_iso_datetime("2026-12-08T23:05:00.000Z")
        self.assertEqual(parsed, datetime(2026, 12, 8, 23, 5, tzinfo=UTC))
        parsed = publish_gate.parse_iso_datetime("2026-12-09T08:05:00")
        self.assertEqual(parsed.utcoffset(), timedelta(0))

    def test_parse_iso_datetime_rejects_garbage(self):
        self.assertIsNone(publish_gate.parse_iso_datetime(""))
        self.assertIsNone(publish_gate.parse_iso_datetime("어제"))
        self.assertIsNone(publish_gate.parse_iso_datetime(None))

    def test_date_kst_crosses_midnight(self):
        # 23:30 UTC 는 한국시간으로 다음 날 08:30 이다.
        self.assertEqual(publish_gate.date_kst("2026-12-08T23:30:00.000Z"),
                         date(2026, 12, 9))
        self.assertEqual(publish_gate.date_kst(datetime(2026, 12, 8, 14, 0, tzinfo=UTC)),
                         date(2026, 12, 8))


# ---------------------------------------------------------------------------
# 상태 파일 (색인 조회용 하루 한 번 기록)
# ---------------------------------------------------------------------------
class StateTests(unittest.TestCase):
    def test_missing_or_broken_state_is_empty(self):
        with tempfile.TemporaryDirectory() as workdir:
            path = os.path.join(workdir, "state.json")
            self.assertEqual(publish_gate.read_state(path), {})
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("{not json")
            self.assertEqual(publish_gate.read_state(path), {})

    def test_mark_and_check_today(self):
        with tempfile.TemporaryDirectory() as workdir:
            path = os.path.join(workdir, "nested", "state.json")
            now = kst(2026, 12, 9, 11, 5)
            self.assertFalse(publish_gate.done_today(path, "index_run", now=now))
            self.assertTrue(publish_gate.mark_done(path, "index_run", now=now,
                                                   extra={"result": "batch"}))
            self.assertTrue(publish_gate.done_today(path, "index_run", now=now))
            self.assertEqual(publish_gate.read_state(path)["result"], "batch")
            later = kst(2026, 12, 10, 11, 5)
            self.assertFalse(publish_gate.done_today(path, "index_run", now=later))

    def test_state_date_uses_kst_not_utc(self):
        with tempfile.TemporaryDirectory() as workdir:
            path = os.path.join(workdir, "state.json")
            # 2026-12-08T15:10Z = 2026-12-09 00:10 KST
            publish_gate.mark_done(path, "index_run",
                                   now=datetime(2026, 12, 8, 15, 10, tzinfo=UTC))
            self.assertEqual(publish_gate.read_state(path)["index_run"], "2026-12-09")


class EnvironmentTests(unittest.TestCase):
    def test_is_scheduled_run(self):
        self.assertTrue(publish_gate.is_scheduled_run({}))
        self.assertTrue(publish_gate.is_scheduled_run({"GITHUB_EVENT_NAME": "schedule"}))
        self.assertFalse(publish_gate.is_scheduled_run({"GITHUB_EVENT_NAME": "workflow_dispatch"}))

    def test_force_from_env(self):
        for value in ("1", "true", "TRUE", "yes", "on", " y "):
            self.assertTrue(publish_gate.force_from_env({"FORCE": value}), value)
        for value in ("", "0", "false", "no"):
            self.assertFalse(publish_gate.force_from_env({"FORCE": value}), value)
        self.assertFalse(publish_gate.force_from_env({}))


# ---------------------------------------------------------------------------
# 블로그 1 (08:00 KST) · 블로그 2 (11:30 KST)
# ---------------------------------------------------------------------------
class BlogGateTests(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(main, "PUBLISH_TARGET", "08:00")
        patcher.start()
        self.addCleanup(patcher.stop)
        patcher = mock.patch.object(main2, "PUBLISH_TARGET", "11:30")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_blog1_skips_before_eight(self):
        allowed, output = capture(main.should_publish_now,
                                  now=kst(2026, 12, 9, 7, 59), published_today=False,
                                  scheduled=True, force=False)
        self.assertFalse(allowed)
        self.assertIn("[Skip] 블로그1 |", output)
        self.assertIn("08:00 KST 전", output)

    def test_blog1_publishes_at_eight(self):
        allowed, _ = capture(main.should_publish_now, now=kst(2026, 12, 9, 8, 0),
                             published_today=False, scheduled=True, force=False)
        self.assertTrue(allowed)

    def test_blog1_skips_after_todays_post(self):
        allowed, output = capture(main.should_publish_now, now=kst(2026, 12, 9, 10, 30),
                                  published_today=True, scheduled=True, force=False)
        self.assertFalse(allowed)
        self.assertIn("이미 발행했습니다", output)

    def test_blog1_force_runs_anyway(self):
        allowed, _ = capture(main.should_publish_now, now=kst(2026, 12, 9, 5, 0),
                             published_today=True, scheduled=True, force=True)
        self.assertTrue(allowed)

    def test_blog2_waits_until_eleven_thirty(self):
        allowed, output = capture(main2.should_publish_now, now=kst(2026, 12, 9, 11, 29),
                                  published_today=False, scheduled=True, force=False)
        self.assertFalse(allowed)
        self.assertIn("11:30", output)
        allowed, _ = capture(main2.should_publish_now, now=kst(2026, 12, 9, 11, 30),
                             published_today=False, scheduled=True, force=False)
        self.assertTrue(allowed)

    def test_published_today_kst_reads_blogger_datetime_in_kst(self):
        # 2026-12-08T23:30Z = 2026-12-09 08:30 KST → '오늘' 발행
        last = publish_gate.parse_iso_datetime("2026-12-08T23:30:00.000Z")
        self.assertTrue(main.published_today_kst(now=kst(2026, 12, 9, 9, 0),
                                                 last_published=last))
        self.assertTrue(main2.published_today_kst(now=kst(2026, 12, 9, 12, 0),
                                                  last_published=last))
        # 하루 전 글이면 오늘 발행이 아니다.
        self.assertFalse(main.published_today_kst(
            now=kst(2026, 12, 9, 9, 0),
            last_published=publish_gate.parse_iso_datetime("2026-12-08T08:00:00+09:00")))

    def test_unknown_last_publish_blocks_the_run(self):
        # 최근 발행 시각을 확인할 수 없으면 오늘 여부가 '모름'(None) 이다.
        with mock.patch.object(main, "get_blogger_last_published", return_value=None):
            self.assertIsNone(main.published_today_kst(now=kst(2026, 12, 9, 9, 0)))
        with mock.patch.object(main2, "get_blogger_last_published", return_value=None):
            self.assertIsNone(main2.published_today_kst(now=kst(2026, 12, 9, 12, 0)))
        # 그 상태로는 발행하지 않는다.
        with mock.patch.object(main, "get_blogger_last_published", return_value=None):
            allowed, output = capture(main.should_publish_now, now=kst(2026, 12, 9, 9, 0),
                                      scheduled=True, force=False)
        self.assertFalse(allowed)
        self.assertIn("확인하지 못했습니다", output)


class SlotTests(unittest.TestCase):
    def test_slot_of_picks_the_latest_opened_slot(self):
        slots = (("morning", "08:30"), ("evening", "20:00"))
        self.assertIsNone(publish_gate.slot_of(slots, now=kst(2026, 12, 9, 8, 29)))
        self.assertEqual(publish_gate.slot_of(slots, now=kst(2026, 12, 9, 8, 30))[0], "morning")
        self.assertEqual(publish_gate.slot_of(slots, now=kst(2026, 12, 9, 19, 59))[0], "morning")
        self.assertEqual(publish_gate.slot_of(slots, now=kst(2026, 12, 9, 20, 0))[0], "evening")
        self.assertEqual(publish_gate.slot_of(slots, now=kst(2026, 12, 9, 23, 40))[0], "evening")

    def test_slot_of_reads_utc_in_kst(self):
        slots = (("morning", "08:30"), ("evening", "20:00"))
        # 11:05 UTC = 20:05 KST
        self.assertEqual(publish_gate.slot_of(slots, now=datetime(2026, 12, 9, 11, 5, tzinfo=UTC))[0],
                         "evening")

    def test_publish_slot_falls_back_to_the_first_slot_before_opening(self):
        with mock.patch.object(make_short, "PUBLISH_SLOTS", SLOTS), \
                mock.patch.object(publish_gate, "now_kst", return_value=kst(2026, 12, 9, 7, 0)):
            self.assertEqual(make_short.publish_slot()[0], "morning")

    def test_publish_slot_follows_the_clock(self):
        with mock.patch.object(make_short, "PUBLISH_SLOTS", SLOTS):
            with mock.patch.object(publish_gate, "now_kst", return_value=kst(2026, 12, 9, 12, 0)):
                self.assertEqual(make_short.publish_slot()[0], "morning")
            with mock.patch.object(publish_gate, "now_kst", return_value=kst(2026, 12, 9, 20, 5)):
                self.assertEqual(make_short.publish_slot()[0], "evening")
            self.assertEqual(make_short.publish_slot(prefer="morning")[0], "morning")

    def test_state_file_keeps_the_slot_of_each_upload(self):
        with tempfile.TemporaryDirectory() as workdir:
            state = os.path.join(workdir, "recent_quotes.txt")
            day = kst(2026, 12, 9, 8, 30).date()
            make_short.record_quote(make_short.find_quote("hugo-night"), state,
                                    day=day, url="https://youtu.be/morning", slot="morning")
            self.assertTrue(make_short.published_in_slot(state, "morning", day=day))
            self.assertFalse(make_short.published_in_slot(state, "evening", day=day))
            make_short.record_quote(make_short.find_quote("churchill-never-give-in"), state,
                                    day=day, url="https://youtu.be/evening", slot="evening")
            self.assertTrue(make_short.published_in_slot(state, "evening", day=day))
            rows = make_short.read_recent_quotes(state)
            self.assertEqual([row["slot"] for row in rows], ["evening", "morning"])
            # 다음 날은 같은 슬롯도 다시 발행한다.
            self.assertFalse(make_short.published_in_slot(state, "evening",
                                                          day=kst(2026, 12, 9, 0, 0).date()
                                                          + timedelta(days=1)))


# ---------------------------------------------------------------------------
# 쇼츠 (오전 08:30 · 저녁 20:00 KST — 슬롯마다 하루 한 번)
# ---------------------------------------------------------------------------
SLOTS = (("morning", "오전", "08:30"), ("evening", "저녁", "20:00"))


class ShortsGateTests(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(make_short, "PUBLISH_SLOTS", SLOTS)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _run(self, argv, now, env=None):
        buffer = io.StringIO()
        with mock.patch.object(publish_gate, "now_kst", return_value=now), \
                mock.patch.dict(os.environ, env or {"GITHUB_EVENT_NAME": "schedule"}), \
                contextlib.redirect_stdout(buffer):
            code = make_short.main(argv)
        return code, buffer.getvalue()

    def test_scheduled_upload_before_the_first_slot_is_skipped(self):
        with tempfile.TemporaryDirectory() as workdir:
            out = os.path.join(workdir, "short.mp4")
            state = os.path.join(workdir, "recent_quotes.txt")
            with mock.patch.object(make_short, "render",
                                   side_effect=AssertionError("must not render")):
                code, output = self._run(["--upload", "--quote-id", "hugo-night",
                                          "--out", out, "--no-bgm",
                                          "--quote-state", state],
                                         now=kst(2026, 12, 9, 8, 29))
            self.assertEqual(code, 0)
            self.assertIn("[Skip] 쇼츠 |", output)
            self.assertIn("오전 목표 시각 08:30 KST 전", output)
            self.assertFalse(os.path.exists(out))

    def test_morning_slot_renders_at_eight_thirty(self):
        with tempfile.TemporaryDirectory() as workdir:
            out = os.path.join(workdir, "short.mp4")
            state = os.path.join(workdir, "recent_quotes.txt")
            with mock.patch.object(make_short, "render", side_effect=fake_render), \
                    mock.patch.object(make_short, "upload_video", side_effect=fake_upload):
                code, output = self._run(["--upload", "--quote-id", "hugo-night",
                                          "--out", out, "--no-bgm",
                                          "--quote-state", state],
                                         now=kst(2026, 12, 9, 8, 30))
            self.assertEqual(code, 0)
            self.assertNotIn("[Skip]", output)
            self.assertTrue(os.path.exists(out))
            self.assertEqual(make_short.read_recent_quotes(state)[0]["slot"], "morning")

    def test_the_same_slot_is_skipped_after_publishing(self):
        with tempfile.TemporaryDirectory() as workdir:
            out = os.path.join(workdir, "short.mp4")
            state = os.path.join(workdir, "recent_quotes.txt")
            make_short.record_quote(make_short.find_quote("hugo-night"), state,
                                    day=publish_gate.now_kst(kst(2026, 12, 9, 9, 0)).date(),
                                    url="https://youtu.be/today", slot="morning")
            with mock.patch.object(make_short, "render",
                                   side_effect=AssertionError("must not render")):
                code, output = self._run(["--upload", "--out", out, "--no-bgm",
                                          "--quote-state", state],
                                         now=kst(2026, 12, 9, 9, 0))
            self.assertEqual(code, 0)
            self.assertIn("[Skip]", output)
            self.assertIn("오전 편은 이미 발행했습니다", output)

    def test_evening_slot_runs_after_the_morning_one(self):
        with tempfile.TemporaryDirectory() as workdir:
            out = os.path.join(workdir, "short.mp4")
            state = os.path.join(workdir, "recent_quotes.txt")
            make_short.record_quote(make_short.find_quote("hugo-night"), state,
                                    day=publish_gate.now_kst(kst(2026, 12, 9, 9, 0)).date(),
                                    url="https://youtu.be/morning", slot="morning")
            with mock.patch.object(make_short, "render", side_effect=fake_render), \
                    mock.patch.object(make_short, "upload_video", side_effect=fake_upload):
                code, output = self._run(["--upload", "--quote-id", "churchill-never-give-in",
                                          "--out", out, "--no-bgm",
                                          "--quote-state", state],
                                         now=kst(2026, 12, 9, 20, 0))
            self.assertEqual(code, 0)
            self.assertNotIn("[Skip]", output)
            self.assertIn("저녁", output)
            self.assertEqual(make_short.read_recent_quotes(state)[0]["slot"], "evening")

    def test_missing_the_morning_publishes_the_evening_once(self):
        """오전을 놓치고 저녁이 되면 그날은 저녁 한 편만 나간다(두 편을 몰아 올리지 않는다)."""
        with tempfile.TemporaryDirectory() as workdir:
            out = os.path.join(workdir, "short.mp4")
            state = os.path.join(workdir, "recent_quotes.txt")
            with mock.patch.object(make_short, "render", side_effect=fake_render), \
                    mock.patch.object(make_short, "upload_video", side_effect=fake_upload):
                code, output = self._run(["--upload", "--quote-id", "hugo-night",
                                          "--out", out, "--no-bgm",
                                          "--quote-state", state],
                                         now=kst(2026, 12, 9, 21, 0))
                self.assertEqual(code, 0)
                self.assertNotIn("[Skip]", output)
                # 한 시간 뒤 다시 도는 예약 실행은 같은 저녁 슬롯을 또 올리지 않는다.
                code, output = self._run(["--upload", "--out", out, "--no-bgm",
                                          "--quote-state", state],
                                         now=kst(2026, 12, 9, 22, 0))
            self.assertEqual(code, 0)
            self.assertIn("저녁 편은 이미 발행했습니다", output)
            self.assertEqual(len(make_short.read_recent_quotes(state)), 1)

    def test_manual_upload_before_the_first_slot_runs(self):
        with tempfile.TemporaryDirectory() as workdir:
            out = os.path.join(workdir, "short.mp4")
            state = os.path.join(workdir, "recent_quotes.txt")
            with mock.patch.object(make_short, "render", side_effect=fake_render), \
                    mock.patch.object(make_short, "upload_video", side_effect=fake_upload):
                code, output = self._run(["--upload", "--quote-id", "hugo-night",
                                          "--out", out, "--no-bgm",
                                          "--quote-state", state],
                                         now=kst(2026, 12, 9, 5, 0),
                                         env={"GITHUB_EVENT_NAME": "workflow_dispatch"})
            self.assertEqual(code, 0)
            self.assertTrue(os.path.exists(out))
            self.assertIn("수동 실행(오전)", output)

    def test_manual_run_can_pick_the_evening_slot(self):
        with tempfile.TemporaryDirectory() as workdir:
            out = os.path.join(workdir, "short.mp4")
            state = os.path.join(workdir, "recent_quotes.txt")
            with mock.patch.object(make_short, "render", side_effect=fake_render), \
                    mock.patch.object(make_short, "upload_video", side_effect=fake_upload):
                code, _ = self._run(["--upload", "--slot", "evening",
                                     "--quote-id", "hugo-night", "--out", out,
                                     "--no-bgm", "--quote-state", state],
                                    now=kst(2026, 12, 9, 10, 0),
                                    env={"GITHUB_EVENT_NAME": "workflow_dispatch"})
            self.assertEqual(code, 0)
            self.assertEqual(make_short.read_recent_quotes(state)[0]["slot"], "evening")

    def test_local_render_without_upload_is_not_gated(self):
        with tempfile.TemporaryDirectory() as workdir:
            out = os.path.join(workdir, "short.mp4")
            state = os.path.join(workdir, "recent_quotes.txt")
            with mock.patch.object(make_short, "render", side_effect=fake_render):
                code, output = self._run(["--quote-id", "hugo-night", "--out", out,
                                          "--no-bgm", "--quote-state", state],
                                         now=kst(2026, 12, 9, 3, 0))
            self.assertEqual(code, 0)
            self.assertNotIn("[Skip]", output)
            self.assertTrue(os.path.exists(out))


# ---------------------------------------------------------------------------
# 색인 상태 조회 (11:00 KST, 하루 한 번)
# ---------------------------------------------------------------------------
class IndexingGateTests(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(request_indexing, "INDEX_TARGET", "11:00")
        patcher.start()
        self.addCleanup(patcher.stop)
        patcher = mock.patch.object(request_indexing, "FORCE", False)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_before_eleven_does_not_touch_the_api(self):
        with tempfile.TemporaryDirectory() as workdir:
            state = os.path.join(workdir, "index_run_state.json")
            with mock.patch.object(request_indexing, "INDEX_STATE", state), \
                    mock.patch.object(publish_gate, "now_kst",
                                      return_value=kst(2026, 12, 9, 10, 15)), \
                    mock.patch.dict(os.environ, {"GITHUB_EVENT_NAME": "schedule"}), \
                    mock.patch.object(request_indexing, "get_access_token",
                                      side_effect=AssertionError("must not call")), \
                    mock.patch.object(request_indexing, "get_all_post_urls",
                                      side_effect=AssertionError("must not call")):
                _, output = capture(request_indexing.main)
            self.assertIn("[Skip] 색인 상태 조회 |", output)
            self.assertIn("11:00 KST 전", output)
            self.assertFalse(os.path.exists(state))

    def test_second_run_on_the_same_day_is_skipped(self):
        with tempfile.TemporaryDirectory() as workdir:
            state = os.path.join(workdir, "index_run_state.json")
            publish_gate.mark_done(state, "index_run", now=kst(2026, 12, 9, 11, 5))
            with mock.patch.object(request_indexing, "INDEX_STATE", state), \
                    mock.patch.object(publish_gate, "now_kst",
                                      return_value=kst(2026, 12, 9, 12, 0)), \
                    mock.patch.dict(os.environ, {"GITHUB_EVENT_NAME": "schedule"}), \
                    mock.patch.object(request_indexing, "get_access_token",
                                      side_effect=AssertionError("must not call")):
                _, output = capture(request_indexing.main)
            self.assertIn("[Skip] 색인 상태 조회 |", output)
            self.assertIn("이미 조회했습니다", output)

    def test_a_batch_marks_the_day(self):
        with tempfile.TemporaryDirectory() as workdir:
            state = os.path.join(workdir, "index_run_state.json")
            ok = (200, {"inspectionResult": {"indexStatusResult":
                                             {"verdict": "PASS", "coverageState": "색인됨"}}})
            with mock.patch.object(request_indexing, "INDEX_STATE", state), \
                    mock.patch.object(publish_gate, "now_kst",
                                      return_value=kst(2026, 12, 9, 11, 4)), \
                    mock.patch.dict(os.environ, {"GITHUB_EVENT_NAME": "schedule"}), \
                    mock.patch.object(request_indexing, "get_access_token",
                                      return_value="token"), \
                    mock.patch.object(request_indexing, "get_all_post_urls",
                                      return_value=["https://a", "https://b"]), \
                    mock.patch.object(request_indexing, "load_done_urls", return_value=[]), \
                    mock.patch.object(request_indexing, "save_done_urls"), \
                    mock.patch.object(request_indexing, "inspect_index_status",
                                      return_value=ok), \
                    mock.patch.object(request_indexing.time, "sleep"):
                _, output = capture(request_indexing.main)
            self.assertIn("[Run] 색인 상태 조회 |", output)
            stored = publish_gate.read_state(state)
            self.assertEqual(stored["index_run"], "2026-12-09")
            self.assertEqual(stored["result"], "batch")
            self.assertEqual(stored["inspected"], 2)


# ---------------------------------------------------------------------------
# 실제 진입점이 게이트에서 깔끔히 빠지는지 (서브프로세스, 네트워크 없음)
# ---------------------------------------------------------------------------
class EntryPointTests(unittest.TestCase):
    def _run(self, argv, env):
        base = {key: value for key, value in os.environ.items()
                if not key.startswith(("GOOGLE_", "ANTHROPIC_", "GEMINI_", "GITHUB_EVENT_", "FORCE"))}
        base.update(env)
        return subprocess.run([sys.executable] + argv, cwd=ROOT, env=base,
                              capture_output=True, text=True, timeout=120)

    def test_blog1_exits_cleanly_before_its_target(self):
        result = self._run(["main.py"], {"BLOG1_TARGET": "23:59",
                                         "GITHUB_EVENT_NAME": "schedule"})
        self.assertEqual(result.returncode, 0, result.stderr[-2000:])
        self.assertIn("[Skip] 블로그1 |", result.stdout)
        self.assertIn("23:59 KST 전", result.stdout)

    def test_blog2_exits_cleanly_before_its_target(self):
        result = self._run(["main2.py"], {"BLOG2_TARGET": "23:59",
                                          "GITHUB_EVENT_NAME": "schedule"})
        self.assertEqual(result.returncode, 0, result.stderr[-2000:])
        self.assertIn("[Skip] 블로그2 |", result.stdout)

    def test_shorts_exits_cleanly_before_its_target(self):
        with tempfile.TemporaryDirectory() as workdir:
            out = os.path.join(workdir, "short.mp4")
            result = self._run(["make_short.py", "--upload", "--quote-id", "hugo-night",
                                "--no-bgm", "--out", out,
                                "--quote-state", os.path.join(workdir, "state.txt")],
                               {"SHORTS_TARGET": "23:59", "SHORTS_TARGET_EVENING": "23:59",
                                "GITHUB_EVENT_NAME": "schedule"})
            self.assertEqual(result.returncode, 0, result.stderr[-2000:])
            self.assertIn("[Skip] 쇼츠 |", result.stdout)
            self.assertFalse(os.path.exists(out))


def fake_render(script, out_path, workdir_, **kwargs):
    """렌더링 대신 빈 mp4 파일만 만든다."""
    with open(out_path, "wb") as handle:
        handle.write(b"video")
    script["images"] = [{"url": "x.jpg", "credit": "사진: Pexels / Jane"}]
    return out_path


def fake_upload(video, title, description, tags, **kwargs):
    return "https://youtu.be/gate", {"status": {"privacyStatus": "public"}}


if __name__ == "__main__":
    unittest.main()
