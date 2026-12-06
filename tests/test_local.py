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


SAMPLE_BODY = """Tight hips and a stiff mid-back show up in both golf and baseball swings.
You feel it as a sharp catch on the backswing and a dull ache after the round.

## Same Movement, Two Sports
- Both sports wind the torso against stable hips.
- Both finish with the trail shoulder under the chin.
- Both lose 10-15 degrees of turn by the back nine.

## The Anatomy That Pays for It
The mid-back should rotate first, and the lower back should stay quiet.
[KEY]The thoracic spine supplies rotation; the lumbar spine only supplies stability.[/KEY]

## How the Injury Happens
- The hip stops turning, so the lower back twists instead.
- The first warning is a one-sided ache after practice.
- Players over 40 with desk jobs are most exposed.

## 3-Step Movement Check
☐ Sit and rotate your ribcage 45 degrees each way.
☐ Turn your hips 20 degrees with the pelvis level.
☐ Swing a club with your feet together.

## Rehab Plan
Two minutes before every round and every gym session.
[TABLE_START]
Exercise|Dose|Target muscle|Why it works
Open book|2x8/side|Thoracic rotators|Restores mid-back turn
Half-kneeling Pallof|3x10/side|Obliques|Teaches the trunk to resist
90/90 switch|2x6/side|Hip rotators|Frees the hip from the spine
[TABLE_END]

[SUMMARY_START]
Golf and baseball both need 45 degrees of mid-back turn.
A stiff hip sends that rotation into the lower back.
Ten minutes of drill work protects the back.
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
        self.assertGreaterEqual(len(main.TOPICS), 30)
        titles = [t["title"] for t in main.TOPICS]
        self.assertEqual(len(titles), len(set(titles)), "seed titles must be unique")
        for topic in main.TOPICS:
            for field in ("title", "keyword", "series", "episode", "focus", "anatomy", "rehab", "principle"):
                self.assertTrue(topic.get(field), "%s missing %s" % (topic["title"], field))
            self.assertGreaterEqual(len(topic["image_queries"]), 2)
            self.assertEqual(topic["sport"], "Cross-Sport")

    def test_multiple_sports_are_covered(self):
        joined = " ".join(t["sports"].lower() for t in main.TOPICS)
        for sport in ("baseball", "golf", "tennis", "soccer", "basketball", "running",
                      "swimming", "badminton", "volleyball", "cycling", "weightlifting"):
            self.assertIn(sport, joined, sport + " should appear in the cross-sport pool")

    def test_series_episodes_are_sequential(self):
        seen = {}
        for topic in main.TOPICS:
            nxt = seen.get(topic["series"], 0) + 1
            self.assertEqual(topic["episode"], nxt)
            seen[topic["series"]] = nxt


class PromptTests(unittest.TestCase):
    def test_prompt_targets_short_mobile_read(self):
        prompt = main.build_article_prompt(main.TOPICS[0])
        self.assertIn("1400~2400자", prompt)
        self.assertIn("2~3문장", prompt)
        self.assertIn("지어낸 이야기 금지", prompt)

    def test_prompt_asks_for_natural_korean(self):
        prompt = main.build_article_prompt(main.TOPICS[0])
        self.assertIn("한국어", prompt)
        self.assertIn("구어체", prompt)
        self.assertIn("번역투", prompt)
        self.assertIn("운동|횟수·강도|목표 근육|왜 효과가 있나", prompt)
        self.assertNotIn("Write only in English", prompt)

    def test_prompt_drops_fake_story_and_client_name(self):
        prompt = main.build_article_prompt(main.TOPICS[0])
        self.assertNotIn("Use the client name", prompt)
        self.assertNotIn("real scene from the gym", prompt)
        self.assertNotIn("##keyword##", prompt)

    def test_prompt_has_checklist_table_and_summary(self):
        prompt = main.build_article_prompt(main.TOPICS[0])
        self.assertIn("[KEY]", prompt)
        self.assertIn("[TABLE_START]", prompt)
        self.assertIn("☐", prompt)
        self.assertIn("[SUMMARY_START]", prompt)

    def test_prompt_has_no_forced_emoji_subheadings(self):
        prompt = main.build_article_prompt(main.TOPICS[0])
        self.assertNotIn("[emoji Subheading text]", prompt)
        self.assertIn("이모지 금지", prompt)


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

    def test_two_images_with_intro_and_rehab_roles(self):
        topic = dict(main.TOPICS[0])
        calls = []

        def fake_pick(query, terms):
            calls.append(query)
            return make_image("http://img/" + str(len(calls)), "scene " + str(len(calls)))

        with mock.patch.object(main, "pick_best_image", side_effect=fake_pick):
            images = main.get_images_for_topic(topic, limit=2)
        self.assertEqual(len(images), 2)
        self.assertEqual(images[0]["role"], "intro")
        self.assertEqual(images[1]["role"], "rehab")
        # intro query first, rehab query before anatomy
        self.assertEqual(calls[0], topic["image_queries"][0])
        self.assertEqual(calls[1], topic["image_queries"][2])


class HtmlTests(TempFileMixin):
    def images(self):
        return [make_image("http://img/intro.jpg", "golfer with back pain"),
                make_image("http://img/rehab.jpg", "thoracic rotation exercise", source="Pexels")]

    def test_make_image_html_has_no_visible_credit(self):
        html = main.make_image_html(self.images()[0])
        self.assertNotIn("Photo by", html)
        self.assertIn('alt="golfer with back pain"', html)
        self.assertIn("<!-- image credit:", html)

    def test_body_to_html_structure(self):
        topic = main.TOPICS[0]
        html = main.body_to_html(SAMPLE_BODY, self.images(), topic)
        self.assertEqual(html.count("<img"), 2)
        self.assertNotIn("Photo by", html)
        self.assertEqual(html.count("<h2"), 5)
        self.assertIn("Same Movement, Two Sports", html)
        self.assertIn("핵심 정리", html)
        self.assertIn("&#9744;", html)  # checklist boxes
        self.assertIn("Open book", html)  # table row
        self.assertIn("Restores mid-back turn", html)
        self.assertNotIn("[TABLE_START]", html)
        self.assertNotIn("[SUMMARY_START]", html)
        self.assertNotIn("[KEY]", html)
        self.assertNotIn("☐", html)

    def test_body_to_html_escapes_untrusted_text(self):
        body = "A tag like <script> and 5 < 10 must survive as text."
        html = main.body_to_html(body, [], main.TOPICS[0])
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("<script>", html)

    def test_rehab_image_sits_before_table(self):
        html = main.body_to_html(SAMPLE_BODY, self.images(), main.TOPICS[0])
        self.assertLess(html.index("rehab.jpg"), html.index("Open book"))

    def test_body_to_html_works_without_images(self):
        html = main.body_to_html(SAMPLE_BODY, [], main.TOPICS[0])
        self.assertNotIn("<img", html)
        self.assertIn("핵심 정리", html)


class EnforceLengthTests(unittest.TestCase):
    def test_short_body_is_untouched(self):
        body = "x" * 100
        with mock.patch.object(main, "generate_text") as patched:
            self.assertEqual(main.enforce_length(body, main.TOPICS[0]), body)
        patched.assert_not_called()

    def test_long_body_is_rewritten(self):
        long_body = "x" * 4000
        shortened = "y" * 2000 + "\n[SUMMARY_START]\na\nb\nc\n[SUMMARY_END]"
        with mock.patch.object(main, "generate_text", return_value=shortened):
            result = main.enforce_length(long_body, main.TOPICS[0])
        self.assertEqual(result, shortened)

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
        self.assertIn("Same Movement", post["body"])
        self.assertEqual(generator.call_count, 1)

    def test_llm_topic_json_is_accepted(self):
        payload = {
            "title": "A Fresh Cross-Sport Angle About Ankles",
            "keyword": "ankle mobility cross sport",
            "sports": "tennis and badminton",
            "series": "Ankle Mobility",
            "principle": "Stiff ankles move the load up the chain.",
            "anatomy": "soleus and ankle capsule",
            "injury": "patellar tendon pain",
            "rehab": "knee-to-wall drill",
            "focus": "both sports lunge on a stiff ankle",
            "image_queries": ["tennis lunge", "ankle anatomy", "ankle mobility drill"],
        }
        with mock.patch.object(main, "generate_text", return_value=json.dumps(payload)):
            topic = main.generate_topic_with_llm([])
        self.assertIsNotNone(topic)
        self.assertEqual(topic["title"], payload["title"])
        self.assertEqual(len(topic["image_queries"]), 3)
        self.assertEqual(topic["sport"], "Cross-Sport")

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
    def test_full_flow_publishes_short_post_with_two_images(self):
        article = "Title: Dry Run Post About Hips\n---\n" + SAMPLE_BODY
        images = [make_image("http://img/intro.jpg", "golfer with back pain"),
                  make_image("http://img/rehab.jpg", "open book rotation exercise")]
        insert_response = mock.Mock(status_code=200)
        insert_response.json.return_value = {"url": "https://curiousmantor.blogspot.com/2026/12/dry-run.html"}

        with mock.patch.object(main, "get_blogger_post_titles", return_value=[]), \
                mock.patch.object(main, "choose_topic", return_value=main.TOPICS[0]), \
                mock.patch.object(main, "generate_text", return_value=article), \
                mock.patch.object(main, "get_images_for_topic", return_value=images), \
                mock.patch.object(main, "get_access_token", return_value="token"), \
                mock.patch.object(main.requests, "post", return_value=insert_response) as poster:
            post = main.generate_post(main.get_blogger_post_titles())
            selected = main.get_images_for_topic(post["topic"], limit=2)
            ok = main.post_to_blogger(post, selected)
            if ok:
                main.save_used_topic(post["title"])
                main.save_used_topic(post["topic"]["title"])

        self.assertTrue(ok)
        payload = poster.call_args.kwargs["json"]
        self.assertEqual(payload["title"], "Dry Run Post About Hips")
        self.assertEqual(payload["status"], "LIVE")
        self.assertIn("<img", payload["content"])
        self.assertEqual(payload["content"].count("<img"), 2)
        self.assertNotIn("Photo by", payload["content"])
        self.assertIn("교차 종목", payload["labels"])
        self.assertIn("골프", payload["labels"])
        self.assertIn("야구", payload["labels"])
        saved = main.load_used_topics()
        self.assertIn("Dry Run Post About Hips", saved)
        with open(self.series_file, encoding="utf-8") as handle:
            self.assertIn("Rotation Science", json.load(handle))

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
    def test_short_format_bounds(self):
        self.assertEqual(main.BODY_MIN_CHARS, 1400)
        self.assertEqual(main.BODY_MAX_CHARS, 2400)


if __name__ == "__main__":
    unittest.main()
