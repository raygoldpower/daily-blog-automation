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


SAMPLE_BODY = """달리기를 하다가 무릎 안쪽이 시큰해지는 순간이 있죠. 그건 무릎이 약해서가 아니라, 한 발로 디딜 때 골반을 잡아 주는 엉덩이 옆 근육이 먼저 지쳐서 생기는 신호입니다. 처음엔 몇 걸음만 참으면 괜찮다가, 거리가 길어질수록 아픈 시간이 늘어나고 내리막에서 유난히 신경 쓰이게 됩니다. 무릎만 붙잡고 쉬면 다음 달리기에서 같은 자리가 다시 아프죠.

## 10초 자가 체크
☐ 한 발로 서서 10초 버티며 반대쪽 골반이 옆으로 떨어지는지 봅니다.
한 발로 서 있으면 골반이 기울지 않게 엉덩이 옆 근육이 버팁니다. 이 근육이 약하면 골반이 한쪽으로 툭 떨어지고, 그걸 무릎 안쪽 힘줄이 대신 받아요. 무릎을 붙이는 테이프보다 엉덩이를 쓰는 연습이 오래가는 이유입니다. 골반이 흔들리면 무릎도 같이 흔들리고, 착지할 때마다 안쪽 힘줄에 힘이 몰립니다. 그래서 근육을 키우는 동작이 무릎을 주무르는 것보다 먼저입니다. 발이 안쪽으로 꺾이며 착지하는 습관도 함께 고쳐야 합니다.

## 오늘 1분 동작
1. 옆으로 누워 위쪽 무릎을 10번 들어 올리기, 양쪽 2세트. 골반이 뒤로 돌아가지 않게 배에 힘을 살짝 주세요.
2. 벽을 짚고 한 발로 서서 골반을 수평으로 10초 버티기 5번. 흔들려도 괜찮으니 천천히 버텨 보세요.
무릎이 아픈 날은 거리를 줄이고, 이 두 동작을 달리기 전에 먼저 해 보세요. 동작이 익숙해지면 눈을 감고 해 보면 더 좋습니다. 달리기 전에 1분만 투자하면 같은 거리를 달려도 무릎에 걸리는 느낌이 달라집니다. 무릎 안쪽 통증이 계속된다면 신발 밑창 마모도 함께 확인해 보세요. 날카롭게 찌르거나 붓기가 생기면 달리기를 멈추고 전문가에게 확인하세요."""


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
        self.assertGreaterEqual(len(main.TOPICS), 30)
        titles = [t["title"] for t in main.TOPICS]
        self.assertEqual(len(titles), len(set(titles)), "seed titles must be unique")
        for topic in main.TOPICS:
            for field in ("title", "keyword", "series", "episode", "topic_id",
                          "signal", "hook", "check", "reason", "fix", "image_queries"):
                self.assertTrue(topic.get(field), "%s missing %s" % (topic["title"], field))
            self.assertGreaterEqual(len(topic["image_queries"]), 1)
            self.assertLessEqual(len(topic["fix"]), 2)
            self.assertEqual(topic["sport"], "생활 통증")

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
                     "어깨", "목", "팔꿈치", "정강이"):
            self.assertIn(area, joined, area + " should appear in the pool")

    def test_labels_are_korean_and_small(self):
        for topic in main.TOPICS:
            self.assertEqual(topic["labels"][0], "생활 통증")
            self.assertLessEqual(len(topic["labels"]), 4)
            self.assertTrue(topic["area"])

    def test_series_episodes_are_sequential(self):
        seen = {}
        for topic in main.TOPICS:
            nxt = seen.get(topic["series"], 0) + 1
            self.assertEqual(topic["episode"], nxt)
            seen[topic["series"]] = nxt


class PromptTests(unittest.TestCase):
    def test_prompt_targets_three_stage_compressed_read(self):
        prompt = main.build_article_prompt(main.TOPICS[0])
        self.assertIn("800~1,150자", prompt)
        self.assertIn("10초 자가 체크", prompt)
        self.assertIn("오늘 1분 동작", prompt)
        self.assertIn("두 종목이나 두 상황을 억지로 엮지 마세요", prompt)
        self.assertIn("첫 문장은 질문이 아니라 결론 팩트", prompt)

    def test_prompt_bans_parenthetical_english_terms(self):
        prompt = main.build_article_prompt(main.TOPICS[0])
        self.assertIn("괄호 안 영문 의학용어 절대 금지", prompt)
        self.assertIn("어깨 외회전(external rotation)", prompt)
        self.assertIn("일상어로", prompt)

    def test_prompt_asks_for_natural_korean(self):
        prompt = main.build_article_prompt(main.TOPICS[0])
        self.assertIn("한국어", prompt)
        self.assertIn("구어체", prompt)
        self.assertIn("번역투", prompt)

    def test_prompt_forbids_fake_story_and_repetition(self):
        prompt = main.build_article_prompt(main.TOPICS[0])
        self.assertIn("지어낸 환자", prompt)
        self.assertIn("반복하지 마세요", prompt)
        self.assertIn("요약 박스", prompt)

    def test_prompt_asks_for_one_image_not_a_description(self):
        prompt = main.build_article_prompt(main.TOPICS[0])
        self.assertIn("이미지는 따로 1장", prompt)
        self.assertIn("이미지에 대해 설명하거나 요청하지 마세요", prompt)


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

    def test_make_image_html_has_no_visible_credit(self):
        html = main.make_image_html(self.images()[0])
        self.assertNotIn("Photo by", html)
        self.assertIn('alt="runner knee pain outdoors"', html)
        self.assertIn("<!-- image credit:", html)

    def test_body_to_html_structure(self):
        topic = main.TOPICS[0]
        html = main.body_to_html(SAMPLE_BODY, self.images(), topic)
        self.assertEqual(html.count("<img"), 1)
        self.assertNotIn("Photo by", html)
        self.assertEqual(html.count("<h2"), 2)
        self.assertIn("10초 자가 체크", html)
        self.assertIn("오늘 1분 동작", html)
        self.assertIn("&#9744;", html)  # the single self check box
        self.assertIn("엉덩이 옆 근육", html)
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
    def test_generate_post_uses_short_article_flow(self):
        topic = main.TOPICS[0]
        text = "Title: Short Test Title\n---\n" + SAMPLE_BODY
        with mock.patch.object(main, "choose_topic", return_value=topic), \
                mock.patch.object(main, "generate_text", return_value=text) as generator:
            post = main.generate_post([])
        self.assertEqual(post["title"], "Short Test Title")
        self.assertIn("10초 자가 체크", post["body"])
        self.assertEqual(generator.call_count, 1)

    def test_llm_topic_json_is_accepted(self):
        payload = {
            "title": "오래 서 있으면 발바닥 앞이 화끈거리는 이유",
            "keyword": "발바닥 앞 통증",
            "series": "발과 발목 신호",
            "area": "발 앞쪽",
            "activity": "서서 일하기",
            "signal": "서서 일하면 발 앞쪽이 저린 사람",
            "hook": "발 앞쪽이 저린 건 신발 폭 때문에 발가락이 눌려서입니다.",
            "check": "발가락을 붙이고 서서 둘째·셋째 사이가 저린지 봅니다.",
            "reason": "발가락이 모이면 사이 신경이 눌립니다.",
            "fix": ["발가락 벌리기 10번", "넓은 신발로 10분 걷기"],
            "image_queries": ["standing feet shoes", "barefoot toes floor"],
        }
        with mock.patch.object(main, "generate_text", return_value=json.dumps(payload)):
            topic = main.generate_topic_with_llm([])
        self.assertIsNotNone(topic)
        self.assertEqual(topic["title"], payload["title"])
        self.assertEqual(len(topic["image_queries"]), 2)
        self.assertEqual(topic["sport"], "생활 통증")
        self.assertTrue(topic["topic_id"].startswith("llm-"))
        self.assertEqual(topic["labels"], ["생활 통증", "발 앞쪽", "서서 일하기"])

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


class LengthConstantTests(unittest.TestCase):
    def test_compressed_format_bounds(self):
        self.assertEqual(main.BODY_MIN_CHARS, 800)
        self.assertEqual(main.BODY_MAX_CHARS, 1150)


if __name__ == "__main__":
    unittest.main()
