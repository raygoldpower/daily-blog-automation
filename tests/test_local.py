"""Local unit tests for the blog automation (no network, no publishing).

Run from the repository root:
    python3 -m unittest discover -s tests -v
"""

import json
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import main  # noqa: E402
import request_indexing  # noqa: E402


SAMPLE_BODY = """무릎 안쪽 통증은 무릎이 약해서가 아니라 착지할 때 엉덩이가 버티지 못해서 생깁니다. 달리기를 하다 몇 킬로미터를 넘기면 무릎 안쪽이 시큰해지고, 내리막에서 유난히 신경 쓰이는 날이 있죠. 그때 무릎만 붙잡고 쉬면 다음 달리기에서 같은 자리가 다시 아픕니다.

## 왜 몸은 이렇게 반응하는가 - 해부와 역학
한 발로 디딜 때 체중은 발바닥에서 무릎을 거쳐 골반으로 올라갑니다. 이때 골반이 옆으로 떨어지지 않게 잡아 주는 것이 엉덩이 옆 근육입니다. 이 근육이 피로해지면 골반이 한쪽으로 툭 내려앉고, 그 각도를 무릎 안쪽 인대와 힘줄이 대신 받습니다.
무릎은 앞뒤로만 움직이는 관절이라 옆으로 흔들리는 힘에 약합니다. 골반이 흔들리면 무릎도 같이 흔들리고, 착지할 때마다 안쪽에 힘이 몰립니다. [KEY]무릎 통증을 줄이는 열쇠는 무릎이 아니라 골반을 잡는 엉덩이 근육에 있습니다.[/KEY]
발이 안쪽으로 꺾이며 착지하는 습관도 같은 방향으로 부담을 더합니다. 신발 밑창 안쪽이 유난히 빨리 닳는다면 이 습관을 의심해 볼 수 있습니다.

## 이론이 운동이 되는 지점
골반을 잡는 힘은 서 있는 자세에서 먼저 확인됩니다. 한 발로 서서 10초를 버티면 엉덩이 옆에 힘이 들어오는데, 이때 반대쪽 골반이 아래로 처지면 그 힘이 모자란 상태입니다.
달릴 때는 이 힘이 0.2초 안에 나와야 합니다. 그래서 무거운 무게보다 한 발로 버티는 시간과 정확한 각도가 먼저입니다. 무릎이 안쪽으로 무너지지 않게 발을 골반 너비로 두고, 엉덩이를 살짝 조인 채 달려 보세요.
골반이 흔들리는 사람은 보폭이 짧아지고 발이 몸 앞쪽에 떨어지는 경향이 있습니다. 발이 몸 아래에 떨어지도록 걸음 리듬을 조금 올리면 무릎 한쪽에 힘이 머무는 시간이 줄어듭니다. 이 감각은 트레드밀에서 5분만 확인해도 충분합니다.

## 오늘 할 운동 3가지
아래 세 동작을 순서대로 하면 골반을 잡는 힘부터 착지 감각까지 이어집니다.
[TABLE_START]
운동|세트·횟수|목표 부위|왜 효과가 있나
옆으로 누워 다리 들기|3세트 12회, 2초 유지|엉덩이 옆|골반이 처지지 않게 잡는 힘
한 발 서기|3세트 30초|발목·엉덩이|흔들리는 골반을 버티는 감각
스텝 다운|3세트 8회, 3초 내리기|앞허벅지·엉덩이|착지할 때 무릎 정렬
[TABLE_END]
옆으로 누워 다리를 들 때는 골반이 뒤로 돌아가지 않게 배에 힘을 살짝 주세요. 스텝 다운은 낮은 박스에서 시작해 무릎이 안쪽으로 들지 않는 범위까지만 내려갑니다.

## 자주 하는 실수
• 무릎에 테이프만 붙이고 엉덩이 운동은 건너뛰는 것, 원인은 그대로 남습니다.
• 아픈 날에도 거리를 그대로 채우는 것, 다음 날 붓기가 늘어납니다.
• 한 발 서기를 벽에 기대어 대충 넘기는 것, 감각이 남지 않습니다.
• 스트레칭만 하고 힘을 기르는 운동을 빼먹는 것, 통증은 그대로 돌아옵니다.

## 먹는 것과 회복
달리기 거리를 늘린 주에는 단백질을 체중 1kg당 1.6~2.2g 먹는 것이 회복에 도움이 됩니다. 70kg이면 하루 110~150g, 한 끼 25~40g씩 나눠 먹습니다.
운동 후 24시간 안에 이 총량을 채우면 근육 회복은 대부분 해결됩니다. 잠은 7시간 이상 자야 다음 날 골반을 잡는 근육이 다시 힘을 냅니다.
물은 운동 전후 체중 차이 1kg당 1L를 기준으로 나눠 마시면 부족과 과잉을 함께 피할 수 있습니다.

## 10초 자가 체크
☐ 한 발로 서서 10초를 버티며 반대쪽 골반이 아래로 처지는지 봅니다.
골반이 처지면 엉덩이 옆 근육이 제 역할을 못하고 있다는 신호입니다. 이 상태로 거리를 늘리면 무릎 안쪽이 먼저 아파집니다.

[SUMMARY_START]
무릎 안쪽 통증은 골반을 잡는 엉덩이 근육이 지쳐 생기는 경우가 많습니다.
한 발 서기와 스텝 다운으로 골반을 버티는 힘부터 되살리세요.
단백질 하루 총량과 7시간 수면이 회복의 바탕입니다.
[SUMMARY_END]"""


def make_image(url, alt, source="Unsplash", tags=None):
    return {
        "url": url,
        "alt": alt,
        "description": " ".join(tags or []),
        "tags": tags or [],
        "author": "Tester",
        "author_url": "https://example.com/tester",
        "source": source,
    }


class TempFileMixin(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.used_file = os.path.join(self.tmp.name, "used_topics.json")
        self.series_file = os.path.join(self.tmp.name, "series_links.json")
        self._patchers = [
            mock.patch.object(main, "USED_TOPICS_FILE", self.used_file),
            mock.patch.object(main, "SERIES_LINKS_FILE", self.series_file),
        ]
        for patcher in self._patchers:
            patcher.start()

    def tearDown(self):
        for patcher in self._patchers:
            patcher.stop()
        self.tmp.cleanup()

    def write_used(self, titles):
        with open(self.used_file, "w", encoding="utf-8") as handle:
            json.dump(titles, handle)


class TopicPoolTests(unittest.TestCase):
    def test_pool_is_rich_and_well_formed(self):
        self.assertGreaterEqual(len(main.TOPICS), 50)
        titles = [t["title"] for t in main.TOPICS]
        self.assertEqual(len(titles), len(set(titles)), "seed titles must be unique")
        for topic in main.TOPICS:
            for field in ("title", "keyword", "series", "episode", "topic_id",
                          "signal", "hook", "check", "reason", "fix", "image_queries"):
                self.assertTrue(topic.get(field), "%s missing %s" % (topic["title"], field))
            self.assertGreaterEqual(len(topic["image_queries"]), 1)
            self.assertLessEqual(len(topic["fix"]), 2)
            self.assertIn(topic["sport"], main.CATEGORIES)

    def test_pool_covers_theory_mechanics_and_nutrition(self):
        # The pool is not symptom-only any more: theory, joint mechanics and
        # nutrition each get a real share of the daily rotation.
        counts = {}
        for topic in main.TOPICS:
            counts[topic["sport"]] = counts.get(topic["sport"], 0) + 1
        for category in main.CATEGORIES:
            self.assertGreaterEqual(counts.get(category, 0), 6, category + " is too thin")
        self.assertGreaterEqual(counts["생활 통증"], 30)

    def test_deep_seeds_carry_theory_prescription_and_nutrition(self):
        for topic in main.TOPICS:
            if topic["sport"] == "생활 통증":
                continue
            self.assertTrue(topic.get("theory"), topic["title"] + " missing theory")
            self.assertEqual(len(topic.get("exercises") or []), 3, topic["title"])
            self.assertTrue(topic.get("nutrition"), topic["title"] + " missing nutrition")
            self.assertEqual(len(topic.get("mistake") or []), 2, topic["title"])
            for row in topic["exercises"]:
                self.assertEqual(len(row.split("|")), 4, row + " must have four columns")

    def test_topics_are_single_everyday_signals(self):
        # No mechanical "sport A and sport B" pairing survives in the pool.
        joined = " ".join(t["title"] + " " + t["sports"] for t in main.TOPICS).lower()
        self.assertNotIn(" and ", joined)
        for topic in main.TOPICS:
            self.assertNotIn("·", topic["title"])
            self.assertLessEqual(len(topic["image_queries"]), 3)

    def test_body_areas_are_covered(self):
        joined = " ".join(t["series"] for t in main.TOPICS)
        for area in ("발과 발목", "무릎", "고관절", "허리",
                     "어깨", "목", "팔꿈치", "정강이",
                     "트레이닝 원리", "근육과 관절 역학", "식단과 회복"):
            self.assertIn(area, joined, area + " should appear in the pool")

    def test_labels_are_korean_and_small(self):
        for topic in main.TOPICS:
            self.assertEqual(topic["labels"][0], topic["sport"])
            self.assertLessEqual(len(topic["labels"]), 4)
            self.assertTrue(topic["area"])

    def test_series_episodes_are_sequential(self):
        seen = {}
        for topic in main.TOPICS:
            nxt = seen.get(topic["series"], 0) + 1
            self.assertEqual(topic["episode"], nxt)
            seen[topic["series"]] = nxt


class PromptTests(unittest.TestCase):
    def test_prompt_targets_the_deep_long_read(self):
        prompt = main.build_article_prompt(main.TOPICS[0])
        self.assertIn("1,800~2,800자", prompt)
        self.assertIn("## 왜 몸은 이렇게 반응하는가", prompt)
        self.assertIn("## 이론이 운동이 되는 지점", prompt)
        self.assertIn("## 오늘 할 운동 3가지", prompt)
        self.assertIn("## 먹는 것과 회복", prompt)
        self.assertIn("## 10초 자가 체크", prompt)
        self.assertIn("[TABLE_START]", prompt)
        self.assertIn("첫 문장은 질문이 아니라 결론 팩트", prompt)

    def test_prompt_carries_the_seed_theory_and_prescription(self):
        topic = [t for t in main.TOPICS if t["slug"] == "overload-same-weight"][0]
        prompt = main.build_article_prompt(topic)
        self.assertIn(topic["theory"], prompt)
        self.assertIn(topic["exercises"][0], prompt)
        self.assertIn(topic["nutrition"], prompt)
        self.assertIn(topic["mistake"][0], prompt)

    def test_nutrition_seeds_switch_the_table_header(self):
        topic = [t for t in main.TOPICS if t["slug"] == "protein-per-meal"][0]
        prompt = main.build_article_prompt(topic)
        self.assertIn("무엇을|언제·얼마나|목표|왜 효과가 있나", prompt)
        self.assertIn("## 오늘 실천할 것 3가지", prompt)

    def test_prompt_bans_parenthetical_english_terms(self):
        prompt = main.build_article_prompt(main.TOPICS[0])
        self.assertIn("괄호 안 영문 표기 금지", prompt)
        self.assertIn("어깨 외회전(external rotation)", prompt)
        self.assertIn("일상어로", prompt)

    def test_prompt_asks_for_natural_korean(self):
        prompt = main.build_article_prompt(main.TOPICS[0])
        self.assertIn("한국어", prompt)
        self.assertIn("구어체", prompt)
        self.assertIn("번역투", prompt)

    def test_prompt_forbids_fake_story_repetition_and_fake_sources(self):
        prompt = main.build_article_prompt(main.TOPICS[0])
        self.assertIn("지어낸 환자", prompt)
        self.assertIn("지어낸 연구", prompt)
        self.assertIn("두 번 설명하지 않습니다", prompt)
        self.assertIn("요약은 본문을 다시 옮겨 적지 않습니다", prompt)

    def test_prompt_bans_ad_copy_and_restating_numbers(self):
        prompt = main.build_article_prompt(main.TOPICS[0])
        self.assertIn("광고 문구 금지", prompt)
        self.assertIn("이미 쓴 수치와 원리는 다시 쓰지 말고", prompt)
        self.assertIn("인용하는 척도 하지 않습니다", prompt)
        self.assertIn("확인되지 않은 통설을 단정하지 않습니다", prompt)

    def test_prompt_asks_for_one_image_not_a_description(self):
        prompt = main.build_article_prompt(main.TOPICS[0])
        self.assertIn("이미지는 따로 1장", prompt)
        self.assertIn("이미지에 대해 설명하거나 요청하지 않습니다", prompt)

    def test_table_names_must_be_searchable_exercise_names(self):
        topic = [t for t in main.TOPICS if t["slug"] == "neck-stiff"][0]
        prompt = main.build_article_prompt(topic)
        self.assertIn("공인 운동 명칭", prompt)
        self.assertIn("유튜브·구글에 그대로 검색", prompt)
        self.assertIn("사이드 레그 레이즈", prompt)
        self.assertIn("데드행", prompt)
        self.assertIn("옆으로 누워 다리 들기", prompt)
        self.assertIn("팔꿈치 벌려 어깨 뒤로 모으기", prompt)
        self.assertIn("서술형 풀이 금지", prompt)

    def test_table_targets_use_exact_muscle_names(self):
        topic = [t for t in main.TOPICS if t["slug"] == "neck-stiff"][0]
        prompt = main.build_article_prompt(topic)
        for name in ("중둔근", "요방형근", "하부 승모근", "광배근", "대퇴사두근"):
            self.assertIn(name, prompt)
        self.assertIn("골반 바깥쪽 근육", prompt)
        self.assertIn("두루뭉술", prompt)

    def test_descriptive_fix_is_a_hint_not_a_table_name(self):
        topic = [t for t in main.TOPICS if t["slug"] == "neck-stiff"][0]
        prompt = main.build_article_prompt(topic)
        self.assertIn("그대로 옮기지 말고", prompt)
        self.assertIn(topic["fix"][0], prompt)

    def test_nutrition_topic_skips_exercise_name_rules(self):
        topic = [t for t in main.TOPICS if t["slug"] == "protein-per-meal"][0]
        prompt = main.build_article_prompt(topic)
        self.assertNotIn("공인 운동 명칭", prompt)


VAGUE_TARGET_AREAS = {
    "전신", "등", "가슴", "어깨", "종아리", "발목", "앞허벅지", "뒤허벅지",
    "이두", "삼두", "손·전완", "무릎·발목", "엉덩이", "어깨 옆", "어깨 앞·옆",
    "어깨 뒤·등", "등·손", "등·엉덩이", "엉덩이·허리", "발목·종아리",
    "종아리·아킬레스", "종아리·발목", "어깨·등", "엉덩이·앞허벅지",
    "앞허벅지·엉덩이", "가슴·삼두", "뒤허벅지·엉덩이", "골반 바깥쪽 근육",
    "등 중간 근육",
}


class PrescriptionNamingTests(unittest.TestCase):
    def test_exercise_rows_keep_four_short_columns(self):
        for topic in main.TOPICS:
            for row in topic.get("exercises") or []:
                cells = row.split("|")
                self.assertEqual(len(cells), 4, topic["title"] + " :: " + row)
                for cell in cells:
                    self.assertLessEqual(len(cell), 30, row)

    def test_target_column_uses_anatomical_names(self):
        for topic in main.TOPICS:
            for row in topic.get("exercises") or []:
                target = row.split("|")[2]
                self.assertNotIn(target, VAGUE_TARGET_AREAS,
                                 topic["title"] + " :: " + row)

    def test_exercise_column_is_not_a_described_movement(self):
        banned = ("옆으로 누워", "서서 체중", "팔꿈치 벌려", "앉아서",
                  "미끄러뜨리", "들어 올리기", "연습")
        for topic in main.TOPICS:
            for row in topic.get("exercises") or []:
                name = row.split("|")[0]
                for phrase in banned:
                    self.assertNotIn(phrase, name, topic["title"] + " :: " + row)

    def test_pain_topic_hints_lead_with_the_exercise_name(self):
        # 서술형 힌트는 표의 운동 열로 그대로 가지 않도록 이름을 앞세운다.
        expected = {
            "neck-stiff": ("흉추 신전", "친 턱"),
            "hip-side-lying": ("사이드 레그 레이즈",),
            "knee-inner-running": ("클램셸",),
            "shoulder-tension": ("밴드 풀 어파트",),
            "calf-cramp": ("카프 스트레칭",),
            "one-sided-back": ("웨이트 시프트",),
        }
        for slug, names in expected.items():
            topic = [t for t in main.TOPICS if t["slug"] == slug][0]
            joined = " ".join(topic["fix"])
            for name in names:
                self.assertIn(name, joined, slug)


class ParseTests(unittest.TestCase):
    def test_parse_title_and_body(self):
        topic = main.TOPICS[0]
        text = "Title: A Sharper Title\n---\nBody line one.\nBody line two."
        title, body = main.parse_generated_post(text, topic)
        self.assertEqual(title, "A Sharper Title")
        self.assertEqual(body, "Body line one.\nBody line two.")

    def test_parse_falls_back_to_topic_title(self):
        topic = main.TOPICS[0]
        title, body = main.parse_generated_post("Just body text", topic)
        self.assertEqual(title, topic["title"])
        self.assertEqual(body, "Just body text")


class DedupeTests(unittest.TestCase):
    def test_exact_and_reworded_titles_are_duplicates(self):
        title = "Golf and Baseball Both Blame the Lower Back. The Real Culprit Is Your Mid-Back"
        self.assertTrue(main.is_duplicate_title(title, [title]))
        reworded = "Golf and Baseball Blame the Lower Back, but the Real Culprit Is the Mid-Back"
        self.assertTrue(main.is_duplicate_title(reworded, [title]))

    def test_different_topics_are_not_duplicates(self):
        a = "Tennis Serves and Volleyball Spikes Break the Same Shoulder"
        b = "Soccer Cuts and Basketball Drives Sprain the Same Ankle"
        self.assertFalse(main.is_duplicate_title(a, [b]))

    def test_empty_title_is_treated_as_duplicate(self):
        self.assertTrue(main.is_duplicate_title("", ["anything"]))

    def test_korean_titles_are_compared_not_dropped(self):
        a = "골프와 야구, 허리 통증의 진짜 원인은 등 회전이다"
        b = "골프와 야구, 허리 통증의 진짜 원인은 흉추 회전 부족"
        c = "테니스 서브와 배구 스파이크가 같은 어깨를 망치는 이유"
        self.assertTrue(main.is_duplicate_title(a, [b]))
        self.assertFalse(main.is_duplicate_title(a, [c]))


class ChooseTopicTests(TempFileMixin):
    def test_skips_titles_already_used(self):
        blocked = [t["title"] for t in main.TOPICS[:-1]]
        with mock.patch.object(main, "get_blogger_post_titles", return_value=[]):
            topic = main.choose_topic(blocked)
        self.assertEqual(topic["title"], main.TOPICS[-1]["title"])

    def test_uses_llm_topic_when_pool_is_exhausted(self):
        blocked = [t["title"] for t in main.TOPICS]
        generated = dict(main.TOPICS[0])
        generated["title"] = "A Brand New Cross-Sport Topic"
        with mock.patch.object(main, "generate_topic_with_llm", return_value=generated) as patched:
            topic = main.choose_topic(blocked)
        patched.assert_called_once()
        self.assertEqual(topic["title"], "A Brand New Cross-Sport Topic")

    def test_raises_instead_of_repeating_topics(self):
        blocked = [t["title"] for t in main.TOPICS]
        with mock.patch.object(main, "generate_topic_with_llm", return_value=None):
            with self.assertRaises(Exception):
                main.choose_topic(blocked)

    def test_topic_id_blocks_a_seed_even_with_a_new_title(self):
        blocked_id = main.TOPICS[0]["topic_id"]
        with mock.patch.object(main, "generate_topic_with_llm", return_value=None):
            topic = main.choose_topic([], {blocked_id})
        self.assertNotEqual(topic["topic_id"], blocked_id)

    def test_used_topics_file_is_respected(self):
        self.write_used([t["title"] for t in main.TOPICS[:-1]])
        topic = main.choose_topic([])
        self.assertEqual(topic["title"], main.TOPICS[-1]["title"])


class BloggerTitleTests(unittest.TestCase):
    def test_missing_oauth_env_returns_empty(self):
        with mock.patch.object(main, "GOOGLE_CLIENT_ID", ""), \
                mock.patch.object(main, "GOOGLE_CLIENT_SECRET", ""), \
                mock.patch.object(main, "GOOGLE_REFRESH_TOKEN", ""):
            self.assertEqual(main.get_blogger_post_titles(), [])

    def test_token_failure_falls_back_to_empty(self):
        with mock.patch.object(main, "get_access_token", side_effect=Exception("boom")):
            self.assertEqual(main.get_blogger_post_titles(), [])

    def test_reads_titles_and_follows_pages(self):
        page_one = mock.Mock(status_code=200)
        page_one.json.return_value = {"items": [{"title": "Old One"}, {"title": "Old Two"}], "nextPageToken": "p2"}
        page_two = mock.Mock(status_code=200)
        page_two.json.return_value = {"items": [{"title": "Old Three"}], "nextPageToken": None}
        with mock.patch.object(main, "GOOGLE_CLIENT_ID", "id"), \
                mock.patch.object(main, "GOOGLE_CLIENT_SECRET", "secret"), \
                mock.patch.object(main, "GOOGLE_REFRESH_TOKEN", "refresh"), \
                mock.patch.object(main, "get_access_token", return_value="token"), \
                mock.patch.object(main.requests, "get", side_effect=[page_one, page_two]) as getter:
            titles = main.get_blogger_post_titles()
        self.assertEqual(titles, ["Old One", "Old Two", "Old Three"])
        self.assertEqual(getter.call_count, 2)
        self.assertEqual(getter.call_args_list[0].kwargs["params"]["status"], "live")

    def test_page_size_and_endless_token_guard(self):
        empty_page = mock.Mock(status_code=200)
        empty_page.json.return_value = {"items": [], "nextPageToken": "endless"}
        with mock.patch.object(main, "GOOGLE_CLIENT_ID", "id"), \
                mock.patch.object(main, "GOOGLE_CLIENT_SECRET", "secret"), \
                mock.patch.object(main, "GOOGLE_REFRESH_TOKEN", "refresh"), \
                mock.patch.object(main, "get_access_token", return_value="token"), \
                mock.patch.object(main.requests, "get", return_value=empty_page) as getter:
            main.get_blogger_post_titles()
        self.assertLessEqual(getter.call_count, 25)
        self.assertEqual(getter.call_args.kwargs["params"]["maxResults"], 100)

    def test_http_error_returns_partial_result(self):
        page_one = mock.Mock(status_code=200)
        page_one.json.return_value = {"items": [{"title": "Good"}], "nextPageToken": "p2"}
        page_two = mock.Mock(status_code=500)
        with mock.patch.object(main, "GOOGLE_CLIENT_ID", "id"), \
                mock.patch.object(main, "GOOGLE_CLIENT_SECRET", "secret"), \
                mock.patch.object(main, "GOOGLE_REFRESH_TOKEN", "refresh"), \
                mock.patch.object(main, "get_access_token", return_value="token"), \
                mock.patch.object(main.requests, "get", side_effect=[page_one, page_two]):
            self.assertEqual(main.get_blogger_post_titles(), ["Good"])


class TopicIdTests(unittest.TestCase):
    def test_extract_topic_id_from_hidden_marker(self):
        html = '<div>intro</div>\n<!-- topic-id: rotation-3 -->\n<p>x</p>'
        self.assertEqual(main.extract_topic_id(html), "rotation-3")
        self.assertEqual(main.extract_topic_id("<p>no marker</p>"), "")
        self.assertEqual(main.extract_topic_id(None), "")

    def test_body_to_html_embeds_marker(self):
        topic = dict(main.TOPICS[0])
        html = main.body_to_html(SAMPLE_BODY, [], topic)
        self.assertEqual(main.extract_topic_id(html), topic["topic_id"])

    def test_topic_id_lookup_reads_content(self):
        page = mock.Mock(status_code=200)
        page.json.return_value = {
            "items": [{"content": "<!-- topic-id: rotation-1 --><p>a</p>"},
                      {"content": "<!-- topic-id: sprint-2 --><p>b</p>"}],
            "nextPageToken": None,
        }
        with mock.patch.object(main, "GOOGLE_CLIENT_ID", "id"), \
                mock.patch.object(main, "GOOGLE_CLIENT_SECRET", "secret"), \
                mock.patch.object(main, "GOOGLE_REFRESH_TOKEN", "refresh"), \
                mock.patch.object(main, "get_access_token", return_value="token"), \
                mock.patch.object(main.requests, "get", return_value=page):
            ids = main.get_blogger_topic_ids()
        self.assertEqual(ids, {"rotation-1", "sprint-2"})

    def test_topic_id_lookup_falls_back_to_empty(self):
        self.assertEqual(main.get_blogger_topic_ids(), set())


class ImageTests(unittest.TestCase):
    def test_score_prefers_matching_alt_and_tags(self):
        relevant = make_image("u1", "golfer stretching on the course", tags=["golf", "back pain"])
        irrelevant = make_image("u2", "a cat on a sofa")
        terms = {"golf", "back", "pain", "swing"}
        self.assertGreater(main.score_image_relevance(relevant, terms),
                           main.score_image_relevance(irrelevant, terms))

    def test_pick_best_image_selects_relevant_candidate(self):
        pool = [make_image("u1", "abstract texture"),
                make_image("u2", "thoracic spine rotation exercise", tags=["anatomy"]),
                make_image("u3", "cat")]
        with mock.patch.object(main, "get_image_candidates", return_value=pool):
            chosen = main.pick_best_image("thoracic rotation", {"thoracic", "rotation", "spine"})
        self.assertEqual(chosen["url"], "u2")
        self.assertEqual(chosen["query"], "thoracic rotation")

    def test_one_image_comes_from_the_first_matching_query(self):
        topic = dict(main.TOPICS[0])
        pools = {
            topic["image_queries"][0]: [make_image("http://img/a", "a cat on a sofa")],
            topic["image_queries"][1]: [make_image("http://img/b", "bare feet morning floor stretch")],
        }

        def fake_candidates(query, count=8, all_sources=False):
            return pools.get(query, [])

        with mock.patch.object(main, "get_image_candidates", side_effect=fake_candidates):
            images = main.get_images_for_topic(topic, limit=1)
        self.assertEqual(len(images), 1)
        self.assertEqual(images[0]["url"], "http://img/b")
        self.assertEqual(images[0]["role"], "intro")
        self.assertEqual(images[0]["query"], topic["image_queries"][1])

    def test_unmatched_description_falls_back_to_best_result(self):
        topic = dict(main.TOPICS[0])
        pool = [make_image("http://img/a", "abstract texture")]
        with mock.patch.object(main, "get_image_candidates", return_value=pool):
            images = main.get_images_for_topic(topic, limit=1)
        self.assertEqual(len(images), 1)
        self.assertEqual(images[0]["url"], "http://img/a")

class HtmlTests(TempFileMixin):
    def images(self):
        return [make_image("http://img/intro.jpg", "runner knee pain outdoors")]

    def test_make_image_html_shows_small_visible_credit(self):
        # 기준 v2: 무료 스톡 크레딧은 작은 글씨로 화면에 노출한다.
        html = main.make_image_html(self.images()[0])
        self.assertIn('alt="runner knee pain outdoors"', html)
        self.assertIn("사진:", html)

    def test_body_to_html_structure(self):
        topic = main.TOPICS[0]
        html = main.body_to_html(SAMPLE_BODY, self.images(), topic)
        self.assertEqual(html.count("<img"), 1)
        self.assertNotIn("Photo by", html)
        self.assertEqual(html.count("<h2"), 6)
        self.assertIn("10초 자가 체크", html)
        self.assertIn("오늘 할 운동 3가지", html)
        self.assertIn("&#9744;", html)  # the single self check box
        self.assertIn("엉덩이 옆 근육", html)
        self.assertIn("<table", html)
        self.assertIn("핵심 정리", html)
        self.assertNotIn("[SUMMARY_START]", html)
        self.assertNotIn("[TABLE_START]", html)
        self.assertNotIn("☐", html)

    def test_body_to_html_escapes_untrusted_text(self):
        body = "A tag like <script> and 5 < 10 must survive as text."
        html = main.body_to_html(body, [], main.TOPICS[0])
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("<script>", html)

    def test_body_to_html_works_without_images(self):
        html = main.body_to_html(SAMPLE_BODY, [], main.TOPICS[0])
        self.assertNotIn("<img", html)
        self.assertIn("10초 자가 체크", html)


class EnforceLengthTests(unittest.TestCase):
    def test_body_inside_bounds_is_untouched(self):
        with mock.patch.object(main, "generate_text") as patched:
            self.assertEqual(main.enforce_length(SAMPLE_BODY, main.TOPICS[0]), SAMPLE_BODY)
        patched.assert_not_called()

    def test_long_body_is_rewritten(self):
        with mock.patch.object(main, "generate_text", return_value=SAMPLE_BODY):
            result = main.enforce_length("x" * 4000, main.TOPICS[0])
        self.assertEqual(result, SAMPLE_BODY)

    def test_short_body_is_expanded(self):
        with mock.patch.object(main, "generate_text", return_value=SAMPLE_BODY):
            result = main.enforce_length("x" * 100, main.TOPICS[0])
        self.assertEqual(result, SAMPLE_BODY)

    def test_bad_rewrite_keeps_original(self):
        long_body = "x" * 4000
        with mock.patch.object(main, "generate_text", return_value="too short"):
            self.assertEqual(main.enforce_length(long_body, main.TOPICS[0]), long_body)

    def test_rewrite_failure_keeps_original(self):
        long_body = "x" * 4000
        with mock.patch.object(main, "generate_text", side_effect=Exception("down")):
            self.assertEqual(main.enforce_length(long_body, main.TOPICS[0]), long_body)


class GeneratePostTests(TempFileMixin):
    def test_generate_post_uses_the_deep_article_flow(self):
        topic = main.TOPICS[0]
        text = "Title: Deep Test Title\n---\n" + SAMPLE_BODY
        with mock.patch.object(main, "choose_topic", return_value=topic), \
                mock.patch.object(main, "generate_text", return_value=text) as generator:
            post = main.generate_post([])
        self.assertEqual(post["title"], "Deep Test Title")
        self.assertIn("## 왜 몸은 이렇게 반응하는가", post["body"])
        self.assertEqual(generator.call_count, 1)
        self.assertEqual(generator.call_args.kwargs["max_tokens"], 7000)

    def test_llm_topic_json_is_accepted(self):
        payload = {
            "title": "오래 서 있으면 발바닥 앞이 화끈거리는 이유",
            "keyword": "발바닥 앞 통증",
            "category": "생활 통증",
            "series": "발과 발목 신호",
            "area": "발 앞쪽",
            "activity": "서서 일하기",
            "signal": "서서 일하면 발 앞쪽이 저린 사람",
            "hook": "발 앞쪽이 저린 건 신발 폭 때문에 발가락이 눌려서입니다.",
            "theory": "발가락이 모이면 사이 신경이 눌립니다.",
            "check": "발가락을 붙이고 서서 둘째·셋째 사이가 저린지 봅니다.",
            "reason": "발가락이 모이면 사이 신경이 눌립니다.",
            "fix": ["발가락 벌리기 10번", "넓은 신발로 10분 걷기"],
            "exercises": ["발가락 벌리기|10회|발가락|신경 통로 확보",
                          "한 발 서기|30초|발목|안정",
                          "발 아치 롤|20초|발바닥|근막 이완"],
            "nutrition": "단백질 25~40g과 수면 7시간이 회복을 돕습니다.",
            "mistake": ["좁은 신발 계속 신기", "발만 주무르기"],
            "image_queries": ["standing feet shoes", "barefoot toes floor"],
        }
        with mock.patch.object(main, "generate_text", return_value=json.dumps(payload)):
            topic = main.generate_topic_with_llm([])
        self.assertIsNotNone(topic)
        self.assertEqual(topic["title"], payload["title"])
        self.assertEqual(len(topic["image_queries"]), 2)
        self.assertEqual(topic["sport"], "생활 통증")
        self.assertEqual(topic["theory"], payload["theory"])
        self.assertEqual(len(topic["exercises"]), 3)
        self.assertTrue(topic["topic_id"].startswith("llm-"))
        self.assertEqual(topic["labels"], ["생활 통증", "발 앞쪽", "서서 일하기"])

    def test_llm_topic_without_theory_is_rejected(self):
        payload = {
            "title": "새로운 주제", "keyword": "검색어", "category": "운동 이론",
            "series": "트레이닝 원리", "area": "전신", "activity": "헬스",
            "signal": "상황", "hook": "결론", "check": "체크",
            "fix": ["동작 1"], "image_queries": ["a", "b"],
        }
        with mock.patch.object(main, "generate_text", return_value=json.dumps(payload)):
            self.assertIsNone(main.generate_topic_with_llm([]))

    def test_llm_topic_duplicate_is_rejected(self):
        payload = {"title": main.TOPICS[0]["title"], "focus": "f", "anatomy": "a", "rehab": "r",
                   "image_queries": ["a", "b"]}
        with mock.patch.object(main, "generate_text", return_value=json.dumps(payload)):
            self.assertIsNone(main.generate_topic_with_llm([main.TOPICS[0]["title"]]))

    def test_llm_topic_garbage_is_rejected(self):
        with mock.patch.object(main, "generate_text", return_value="not json at all"):
            self.assertIsNone(main.generate_topic_with_llm([]))


class RequestIndexingTests(unittest.TestCase):
    def test_function_name_reflects_inspection(self):
        self.assertTrue(hasattr(request_indexing, "inspect_index_status"))
        self.assertFalse(hasattr(request_indexing, "request_indexing_via_search_console"))

    def test_docstring_states_it_does_not_request_indexing(self):
        doc = request_indexing.__doc__ or ""
        self.assertIn("조회", doc)
        self.assertIn("요청", doc)

    def test_inspect_calls_inspection_endpoint(self):
        response = mock.Mock(status_code=200)
        response.content = b"{}"
        response.json.return_value = {"inspectionResult": {"indexStatusResult": {"verdict": "PASS"}}}
        with mock.patch.object(request_indexing.requests, "post", return_value=response) as poster:
            code, result = request_indexing.inspect_index_status("token", "https://example.com/p")
        self.assertEqual(code, 200)
        self.assertEqual(result["inspectionResult"]["indexStatusResult"]["verdict"], "PASS")
        self.assertIn("urlInspection/index:inspect", poster.call_args.args[0])


class EndToEndDryRunTests(TempFileMixin):
    def test_full_flow_publishes_compressed_post_with_one_image(self):
        article = "Title: Dry Run Post About Knees\n---\n" + SAMPLE_BODY
        images = [make_image("http://img/intro.jpg", "runner knee pain outdoors")]
        insert_response = mock.Mock(status_code=200)
        insert_response.json.return_value = {"url": "https://curiousmantor.blogspot.com/2026/12/dry-run.html"}

        with mock.patch.object(main, "get_blogger_post_titles", return_value=[]), \
                mock.patch.object(main, "choose_topic", return_value=main.TOPICS[0]), \
                mock.patch.object(main, "generate_text", return_value=article), \
                mock.patch.object(main, "get_images_for_topic", return_value=images), \
                mock.patch.object(main, "get_access_token", return_value="token"), \
                mock.patch.object(main.requests, "post", return_value=insert_response) as poster:
            post = main.generate_post(main.get_blogger_post_titles())
            selected = main.get_images_for_topic(post["topic"], limit=1)
            ok = main.post_to_blogger(post, selected)
            if ok:
                main.save_used_topic(post["title"])
                main.save_used_topic(post["topic"]["title"])

        self.assertTrue(ok)
        payload = poster.call_args.kwargs["json"]
        self.assertEqual(payload["title"], "Dry Run Post About Knees")
        self.assertEqual(payload["status"], "LIVE")
        self.assertEqual(payload["content"].count("<img"), 1)
        self.assertNotIn("Photo by", payload["content"])
        self.assertIn("생활 통증", payload["labels"])
        self.assertIn("발바닥", payload["labels"])
        saved = main.load_used_topics()
        self.assertIn("Dry Run Post About Knees", saved)
        with open(self.series_file, encoding="utf-8") as handle:
            self.assertIn("발과 발목 신호", json.load(handle))

    def test_publish_failure_does_not_mark_topic_used(self):
        article = "Title: Will Fail\n---\n" + SAMPLE_BODY
        failed = mock.Mock(status_code=400, text="bad request")
        with mock.patch.object(main, "generate_text", return_value=article), \
                mock.patch.object(main, "choose_topic", return_value=main.TOPICS[1]), \
                mock.patch.object(main, "get_access_token", return_value="token"), \
                mock.patch.object(main.requests, "post", return_value=failed):
            post = main.generate_post([])
            ok = main.post_to_blogger(post, [])
        self.assertFalse(ok)
        self.assertEqual(main.load_used_topics(), [])


class InstagramTests(unittest.TestCase):
    def setUp(self):
        self.topic = main.TOPICS[0]
        self._patchers = [
            mock.patch.object(main, "FACEBOOK_ACCESS_TOKEN", "token"),
            mock.patch.dict(os.environ, {"INSTAGRAM_ACCOUNT_ID": "ig-1"}),
            mock.patch.object(main.time, "sleep", return_value=None),
        ]
        for patcher in self._patchers:
            patcher.start()

    def tearDown(self):
        for patcher in reversed(self._patchers):
            patcher.stop()

    def status(self, code):
        response = mock.Mock(status_code=200)
        response.json.return_value = {"status_code": code}
        return response

    def container(self, creation_id="c1"):
        response = mock.Mock(status_code=200)
        response.json.return_value = {"id": creation_id}
        return response

    def test_waits_for_finished_before_publishing(self):
        # IN_PROGRESS twice, then FINISHED: the publish happens only after the
        # container is ready, which is what prevents code 9007.
        posts = [self.container("c1"), mock.Mock(status_code=200)]
        with mock.patch.object(main.requests, "post", side_effect=posts) as poster, \
                mock.patch.object(main.requests, "get",
                                  side_effect=[self.status("IN_PROGRESS"),
                                               self.status("IN_PROGRESS"),
                                               self.status("FINISHED")]):
            main.send_instagram("제목", "https://blog/p", "https://img/1.jpg", self.topic)
        self.assertEqual(poster.call_count, 2)
        self.assertEqual(poster.call_args_list[1].args[0].endswith("/media_publish"), True)
        self.assertEqual(poster.call_args_list[1].kwargs["data"]["creation_id"], "c1")

    def test_error_container_is_rebuilt_once(self):
        posts = [self.container("c1"), self.container("c2"), mock.Mock(status_code=200)]
        with mock.patch.object(main.requests, "post", side_effect=posts) as poster, \
                mock.patch.object(main.requests, "get",
                                  side_effect=[self.status("ERROR"), self.status("FINISHED")]):
            main.send_instagram("제목", "https://blog/p", "https://img/1.jpg", self.topic)
        self.assertEqual(poster.call_count, 3)
        self.assertEqual(poster.call_args_list[2].kwargs["data"]["creation_id"], "c2")

    def test_code_9007_retries_with_a_fresh_container(self):
        failed = mock.Mock(status_code=400)
        failed.json.return_value = {"error": {"code": 9007, "message": "Media ID is not available"}}
        failed.text = '{"error": {"code": 9007}}'
        posts = [self.container("c1"), failed, self.container("c2"), mock.Mock(status_code=200)]
        with mock.patch.object(main.requests, "post", side_effect=posts) as poster, \
                mock.patch.object(main.requests, "get", return_value=self.status("FINISHED")):
            main.send_instagram("제목", "https://blog/p", "https://img/1.jpg", self.topic)
        self.assertEqual(poster.call_count, 4)
        self.assertEqual(poster.call_args_list[3].kwargs["data"]["creation_id"], "c2")

    def test_gives_up_when_container_never_finishes(self):
        posts = [self.container("c1"), self.container("c2")]
        with mock.patch.object(main.requests, "post", side_effect=posts) as poster, \
                mock.patch.object(main.requests, "get", return_value=self.status("IN_PROGRESS")):
            main.send_instagram("제목", "https://blog/p", "https://img/1.jpg", self.topic)
        self.assertEqual(poster.call_count, 2)  # two containers, no publish

    def test_no_image_skips_without_calling_api(self):
        with mock.patch.object(main.requests, "post") as poster:
            main.send_instagram("제목", "https://blog/p", "", self.topic)
        poster.assert_not_called()


class PreviewTests(TempFileMixin):
    def test_preview_writes_the_article_and_publishes_nothing(self):
        post = {"title": "미리보기 제목", "body": SAMPLE_BODY, "topic": main.TOPICS[0]}
        path = os.path.join(self.tmp.name, "article_preview.md")
        with mock.patch.object(main.requests, "post") as poster:
            main.save_article_preview(post, [], path=path)
        poster.assert_not_called()
        with open(path, encoding="utf-8") as handle:
            saved = handle.read()
        self.assertIn("DRY RUN", saved)
        self.assertIn("미리보기 제목", saved)
        self.assertIn("## 10초 자가 체크", saved)
        self.assertIn("Body chars: " + str(main.body_char_count(SAMPLE_BODY)), saved)


class LengthConstantTests(unittest.TestCase):
    def test_deep_format_bounds(self):
        self.assertEqual(main.BODY_MIN_CHARS, 1800)
        self.assertEqual(main.BODY_MAX_CHARS, 2800)
        # 하한은 v2 밴드 그대로 — 하한에 딱 맞춘 짧은 글을 막는다(REPORT 3-3 (c)).
        self.assertEqual(main.BODY_ACCEPT_MIN, main.BODY_MIN_CHARS)
        self.assertGreater(main.BODY_ACCEPT_MAX, main.BODY_MAX_CHARS)

    def test_body_inside_the_accept_band_is_not_rewritten(self):
        between = "가" * (main.BODY_ACCEPT_MIN + 100)
        with mock.patch.object(main, "generate_text") as patched:
            self.assertEqual(main.enforce_length(between, main.TOPICS[0]), between)
        patched.assert_not_called()

    def test_body_below_the_floor_asks_for_a_rewrite(self):
        short = "가" * (main.BODY_MIN_CHARS - 100)
        with mock.patch.object(main, "generate_text", return_value="가" * 2000) as patched:
            main.enforce_length(short, main.TOPICS[0])
        patched.assert_called_once()


class KoreanAltTests(unittest.TestCase):
    """사진 alt — 스톡 사진의 영어 설명 대신 한국어 검색어(2026-12-15 점검)."""

    def _image(self):
        return {"url": "http://img/intro.jpg", "alt": "resting between sets gym",
                "source": "Pixabay", "author": "stevepb"}

    def test_alt_uses_korean_area_and_activity(self):
        topic = {"area": "전신", "activity": "헬스", "title": "세트 간 휴식 시간"}
        alt = main.korean_image_alt(self._image(), topic)
        self.assertIn("헬스", alt)
        self.assertIn("전신", alt)
        self.assertIn("세트 간 휴식 시간", alt)
        self.assertNotIn("resting between sets gym", alt)

    def test_alt_falls_back_to_source_description_without_topic_area(self):
        self.assertEqual(main.korean_image_alt(self._image(), {}), "resting between sets gym")

    def test_make_image_html_uses_korean_alt_when_topic_given(self):
        topic = {"area": "무릎", "activity": "러닝", "title": "무릎 통증"}
        html = main.make_image_html(self._image(), topic=topic)
        self.assertIn('alt="러닝 무릎 운동 사진 — 무릎 통증"', html)

    def test_make_image_html_keeps_source_alt_without_topic(self):
        html = main.make_image_html(self._image())
        self.assertIn('alt="resting between sets gym"', html)


class RelatedPostsTests(unittest.TestCase):
    """같은 라벨 최근 글로 만드는 내부 링크(2026-12-15 점검)."""

    def test_html_links_each_post(self):
        html = main.related_posts_html(
            [{"title": "무릎 통증과 골반", "url": "https://curiousmantor.blogspot.com/2026/12/a.html"},
             {"title": "발목 가동성", "url": "https://curiousmantor.blogspot.com/2026/12/b.html"}],
            "헬스")
        self.assertIn("https://curiousmantor.blogspot.com/2026/12/a.html", html)
        self.assertIn("https://curiousmantor.blogspot.com/2026/12/b.html", html)
        self.assertIn("헬스", html)

    def test_html_is_empty_without_posts(self):
        self.assertEqual(main.related_posts_html([], "헬스"), "")

    def test_label_lookup_skips_own_title_and_respects_limit(self):
        response = mock.Mock(status_code=200)
        response.json.return_value = {"items": [
            {"title": "오늘 쓴 글", "url": "https://x/1.html"},
            {"title": "어제 쓴 글", "url": "https://x/2.html"},
            {"title": "그제 쓴 글", "url": "https://x/3.html"},
        ]}
        with mock.patch.object(main.requests, "get", return_value=response) as getter:
            posts = main.get_recent_posts_by_label("헬스", limit=2, exclude_title="오늘 쓴 글",
                                                   access_token="token")
        self.assertEqual([p["title"] for p in posts], ["어제 쓴 글", "그제 쓴 글"])
        self.assertEqual(getter.call_args.kwargs["params"]["labels"], "헬스")

    def test_label_lookup_returns_empty_on_http_error(self):
        response = mock.Mock(status_code=500)
        with mock.patch.object(main.requests, "get", return_value=response):
            self.assertEqual(main.get_recent_posts_by_label("헬스", access_token="t"), [])


class IndexingApiTests(unittest.TestCase):
    """두 블로그가 같은 Indexing API 모듈을 쓴다."""

    def test_skips_without_service_account(self):
        import indexing_api
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("GOOGLE_SERVICE_ACCOUNT_JSON", None)
            self.assertIsNone(indexing_api.request_google_indexing("https://x/1.html"))

    def test_main_delegates_to_shared_module(self):
        with mock.patch.object(main.indexing_api, "request_google_indexing",
                               return_value=200) as patched:
            self.assertEqual(main.request_google_indexing("https://x/1.html"), 200)
        patched.assert_called_once_with("https://x/1.html")


class FixStoreLinksTests(unittest.TestCase):
    """이미 발행된 글의 옛 자사몰 주소 교체 스크립트."""

    def test_finds_and_replaces_old_host(self):
        import fix_store_links
        content = ('<a href="https://reviewrotalk001.cafe24.com/product/detail.html?product_no=153">'
                   '제품</a>')
        self.assertEqual(len(fix_store_links.old_links_in(content)), 1)
        replaced = fix_store_links.replace_host(content)
        self.assertIn("https://umsports.kr/product/detail.html?product_no=153", replaced)
        self.assertNotIn("reviewrotalk001", replaced)

    def test_new_domain_links_are_left_alone(self):
        import fix_store_links
        content = '<a href="https://umsports.kr/product/detail.html?product_no=115">제품</a>'
        self.assertEqual(fix_store_links.old_links_in(content), [])
        self.assertEqual(fix_store_links.replace_host(content), content)

    def test_apply_flag_from_argv_and_env(self):
        import fix_store_links
        self.assertTrue(fix_store_links.apply_requested(["--apply"]))
        self.assertFalse(fix_store_links.apply_requested([]))
        with mock.patch.dict(os.environ, {"FIX_STORE_LINKS_APPLY": "true"}):
            self.assertTrue(fix_store_links.apply_requested([]))


if __name__ == "__main__":
    unittest.main()
