"""main2.py (insaplayer 블로그) 단위 테스트 — 네트워크·발행 없이 검증.

실행: python3 -m unittest discover -s tests -v
"""

import datetime as dt
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import main2  # noqa: E402


NAVER_HTML = """
<html><head>
<meta property="og:site_name" content="네이버 뉴스"/>
<meta property="og:article:author" content="서울신문 | 네이버"/>
<meta name="twitter:creator" content="서울신문"/>
<meta property="og:image" content="https://imgnews.pstatic.net/image/081/2026/12/05/og_20261205.jpg?type=w800"/>
</head><body>
<div class="media_end_head go_trans">
  <div class="media_end_head_top">
    <a href="https://www.seoul.co.kr" class="media_end_head_top_logo">
      <div class="media_end_head_top_thumb">
        <img data-src="https://mimgnews.pstatic.net/image/upload/office_logo/081/logo_081_100.png" alt="서울신문" class="media_end_head_top_img"/>
      </div>
      <span class="media_end_head_top_press">서울신문</span>
    </a>
  </div>
</div>
<article class="go_trans _article_content" id="dic_area">
  <div class="ab_photo photo_center">
    <span class="end_photo_org"><div class="nbd_im_w">
      <img id="img1" data-src="https://imgnews.pstatic.net/image/081/2026/12/05/0003570334_001_20261205233931481.jpg?type&#x3D;w860" alt="현장 사진" class="_LAZY_LOADING"/>
    </div><em class="img_desc">사고 현장 모습. 2026.12.5 [연합뉴스]</em></span>
  </div>
  <br>첫 번째 문단입니다. 사건의 경위를 설명합니다.
  <br><br>두 번째 문단입니다. 관련자들의 진술이 이어집니다.
  <div class="ab_photo photo_center">
    <span class="end_photo_org"><div class="nbd_im_w">
      <img id="img2" data-src="https://imgnews.pstatic.net/image/081/2026/12/05/0003570334_002_20261205233931500.jpg?type=w860" class="_LAZY_LOADING"/>
    </div><em class="img_desc">현장을 조사하는 경찰. [뉴시스]</em></span>
  </div>
  <br>세 번째 문단입니다.
</article>
</body></html>
"""


BODY_WITH_MID_TAG = """첫 문단은 그대로 남아야 합니다.
[IMAGE_2] 이 문단은 이미지 태그 뒤에 이어지는 문장입니다.
마지막 문단입니다."""


class ExtractPublisherTest(unittest.TestCase):
    def test_publisher_from_naver_press_span(self):
        self.assertEqual(main2.extract_publisher(NAVER_HTML, "https://n.news.naver.com/mnews/article/081/0003570334"), "서울신문")

    def test_publisher_from_author_meta_without_logo(self):
        html = '<meta property="og:article:author" content="한국경제 | 네이버"/>'
        self.assertEqual(main2.extract_publisher(html, ""), "한국경제")

    def test_publisher_domain_fallback(self):
        self.assertEqual(main2.extract_publisher("<html></html>", "https://www.wikitree.co.kr/articles/1234"), "wikitree.co.kr")

    def test_publisher_never_naver(self):
        html = '<meta property="og:site_name" content="네이버 뉴스"/>'
        self.assertEqual(main2.extract_publisher(html, ""), "")


class ExtractBodyImagesTest(unittest.TestCase):
    def setUp(self):
        self.items = main2.extract_body_images(NAVER_HTML)

    def test_reads_data_src_and_unescapes_entity(self):
        self.assertEqual(len(self.items), 2)
        self.assertIn("0003570334_001", self.items[0]["url"])
        self.assertNotIn("&#x3D;", self.items[0]["url"])
        self.assertTrue(self.items[0]["url"].endswith("?type=w860"))

    def test_caption_and_credit(self):
        self.assertIn("사고 현장 모습", self.items[0]["caption"])
        self.assertEqual(self.items[0]["credit"], "연합뉴스")
        self.assertEqual(self.items[1]["credit"], "뉴시스")

    def test_skips_logo_and_icon_images(self):
        body = (
            '<img src="https://mimgnews.pstatic.net/image/upload/office_logo/081/logo.png"/>'
            '<img src="https://imgnews.pstatic.net/image/081/real.jpg"/>'
            '<img src="https://ssl.pstatic.net/static/news/icon_share.png"/>'
            '<img src="https://imgnews.pstatic.net/image/081/qrcode_QRCODE.png"/>'
        )
        urls = [i["url"] for i in main2.extract_body_images(body)]
        self.assertEqual(urls, ["https://imgnews.pstatic.net/image/081/real.jpg"])

    def test_duplicate_photo_with_different_params_removed(self):
        body = (
            '<img data-src="https://imgnews.pstatic.net/a.jpg?type=w860"/>'
            '<img data-src="https://imgnews.pstatic.net/a.jpg?type=w800"/>'
        )
        self.assertEqual(len(main2.extract_body_images(body)), 1)


class CrawlArticleTest(unittest.TestCase):
    def _crawl(self):
        class FakeResponse:
            status_code = 200
            text = NAVER_HTML

        original = main2.requests.get
        main2.requests.get = lambda *a, **k: FakeResponse()
        try:
            return main2.crawl_naver_article("https://n.news.naver.com/mnews/article/081/0003570334")
        finally:
            main2.requests.get = original

    def test_body_and_publisher_without_press_images(self):
        """기본 설정에서는 기사 사진을 수집하지 않지만 본문·언론사는 그대로 읽는다."""
        result = self._crawl()
        self.assertEqual(result["images"], [])
        self.assertEqual(result["image_items"], [])
        self.assertEqual(result["publisher"], "서울신문")
        self.assertIn("첫 번째 문단입니다", result["body"])
        self.assertIn("세 번째 문단입니다", result["body"])
        self.assertNotIn("사고 현장 모습", result["body"])

    def test_press_image_collection_works_only_when_flag_on(self):
        original_flag = main2.USE_PRESS_IMAGES
        main2.USE_PRESS_IMAGES = True
        try:
            result = self._crawl()
        finally:
            main2.USE_PRESS_IMAGES = original_flag
        self.assertEqual(len(result["images"]), 2)
        self.assertIn("imgnews.pstatic.net", result["images"][0])

    def test_og_image_fallback_when_body_has_no_image(self):
        html = NAVER_HTML.replace("<img id=\"img1\"", "<span id=\"img1\"").replace("<img id=\"img2\"", "<span id=\"img2\"")
        main2_html = html.replace("img1\" data-src=\"https://imgnews.pstatic.net/image/081/2026/12/05/0003570334_001_20261205233931481.jpg?type&#x3D;w860\" alt=\"현장 사진\" class=\"_LAZY_LOADING\"/>", "")
        # 본문 이미지가 모두 사라진 HTML
        main2_html = main2_html.replace(
            '<img id="img2" data-src="https://imgnews.pstatic.net/image/081/2026/12/05/0003570334_002_20261205233931500.jpg?type=w860" class="_LAZY_LOADING"/>', ""
        )

        class FakeResponse:
            status_code = 200
            text = main2_html

        original_flag = main2.USE_PRESS_IMAGES
        original = main2.requests.get
        main2.USE_PRESS_IMAGES = True
        main2.requests.get = lambda *a, **k: FakeResponse()
        try:
            result = main2.crawl_naver_article("https://n.news.naver.com/mnews/article/081/0003570334")
        finally:
            main2.requests.get = original
            main2.USE_PRESS_IMAGES = original_flag
        self.assertEqual(len(result["images"]), 1)
        self.assertIn("og_20261205", result["images"][0])
        self.assertIn("첫 번째 문단입니다", result["body"])


class RenderTest(unittest.TestCase):
    def _stock(self):
        return {
            "url": "https://images.unsplash.com/a1.jpg",
            "author": "Jane Doe",
            "author_url": "https://unsplash.com/@jane",
            "source": "Unsplash",
            "source_url": "https://unsplash.com/photos/a1",
            "license": "Unsplash License",
            "credit": "Photo by Jane Doe on Unsplash",
            "alt": "city street",
        }

    def test_stock_figure_has_credit_license_and_link(self):
        html = main2.make_stock_image_html(self._stock(), "제목")
        self.assertIn("<figure", html)
        self.assertIn("<figcaption", html)
        self.assertIn("Photo by Jane Doe on Unsplash", html)
        self.assertIn("Unsplash License", html)
        self.assertIn('href="https://unsplash.com/photos/a1"', html)
        self.assertIn("무료 스톡 사진", html)

    def test_stock_figure_never_uses_press_hosts(self):
        html = main2.make_stock_image_html(self._stock(), "제목")
        self.assertNotIn("imgnews.pstatic.net", html)
        self.assertNotIn("n.news.naver.com", html)

    def test_mid_paragraph_image_tag_keeps_text(self):
        post = {
            "title": "테스트 제목",
            "stock_image_items": [self._stock(), dict(self._stock(), credit="Photo by Kim on Pexels", source="Pexels")],
            "article_publisher": "서울신문",
            "article_url": "https://n.news.naver.com/mnews/article/081/1",
        }
        html = main2.body_to_html(BODY_WITH_MID_TAG, post)
        self.assertIn("첫 문단은 그대로 남아야 합니다.", html)
        self.assertIn("이 문단은 이미지 태그 뒤에 이어지는 문장입니다.", html)
        self.assertIn("마지막 문단입니다.", html)
        self.assertEqual(html.count("<figure"), 2)
        self.assertIn("Photo by Jane Doe on Unsplash", html)

    def test_no_images_renders_own_summary_card(self):
        post = {
            "title": "테스트 제목",
            "stock_image_items": [],
            "category": "경제",
            "article_publisher": "서울신문",
            "article_url": "https://n.news.naver.com/mnews/article/081/1",
        }
        html = main2.body_to_html("본문입니다.", post)
        self.assertNotIn("<img", html)
        self.assertIn("자체 제작 요약 카드", html)
        self.assertIn("테스트 제목", html)

    def test_source_block_is_clean_and_has_no_deletion_confession(self):
        post = {
            "title": "테스트 제목",
            "stock_image_items": [self._stock()],
            "article_publisher": "서울신문",
            "article_url": "https://n.news.naver.com/mnews/article/081/1",
        }
        html = main2.body_to_html("본문입니다.", post)
        self.assertIn("<!-- source-url: https://n.news.naver.com/mnews/article/081/1 -->", html)
        self.assertIn("참고 기사:", html)
        self.assertIn("새로 쓴 글", html)
        self.assertIn("무료 스톡 이미지", html)
        self.assertNotIn("저작권은", html)
        self.assertNotIn("삭제하거나 교체", html)
        self.assertNotIn("보도·인용", html)


class TitleCleanTest(unittest.TestCase):
    def test_strips_markdown_and_emoji(self):
        self.assertEqual(main2.clean_title("**엔비디아를 뒤흔든 '불 같은 성미'**"), "엔비디아를 뒤흔든 '불 같은 성미'")
        self.assertEqual(main2.clean_title("🚨 속보: 오늘의 사건"), "속보: 오늘의 사건")
        self.assertEqual(main2.clean_title("## 제목: 테스트 제목"), "테스트 제목")

    def test_article_key_normalizes_naver_urls(self):
        a = main2.article_key("https://n.news.naver.com/mnews/article/081/0003570334?sid=102")
        b = main2.article_key("https://n.news.naver.com/mnews/article/081/0003570334")
        c = main2.article_key("https://n.news.naver.com/article/081/0003570334")
        self.assertEqual(a, "naver:081:0003570334")
        self.assertEqual(a, b)
        self.assertEqual(a, c)


class DedupeTest(unittest.TestCase):
    def setUp(self):
        self.history = {
            "titles": ["어제 발행한 기사 제목입니다"],
            "title_norms": [main2.normalize_title("어제 발행한 기사 제목입니다")],
            "source_keys": ["naver:081:0003570334"],
        }

    def test_duplicate_by_source_marker(self):
        self.assertTrue(main2.is_duplicate_article(
            "전혀 다른 제목", "https://n.news.naver.com/mnews/article/081/0003570334", self.history))

    def test_duplicate_by_title(self):
        self.assertTrue(main2.is_duplicate_article(
            "어제 발행한 기사 제목입니다", "https://n.news.naver.com/mnews/article/081/9999999999", self.history))

    def test_new_article_is_not_duplicate(self):
        self.assertFalse(main2.is_duplicate_article(
            "완전히 새로운 사건이 터졌습니다", "https://n.news.naver.com/mnews/article/081/1111111111", self.history))


RANKING_HTML = """
<li><em class="list_ranking_num">1<span class="blind">위</span></em>
<div class="list_content"><a href="https://n.news.naver.com/article/001/0000000001?ntype=RANKING" class="list_title nclicks('RBP.rnknws')">첫 번째 인기 기사 제목입니다</a><span class="list_time ">5시간전</span></div></li>
<li><em class="list_ranking_num">2<span class="blind">위</span></em>
<div class="list_content"><a href="https://n.news.naver.com/article/001/0000000002?ntype=RANKING" class="list_title nclicks('RBP.rnknws')">두 번째 인기 기사 제목입니다</a></div></li>
<li><em class="list_ranking_num">1<span class="blind">위</span></em>
<div class="list_content"><a href="https://n.news.naver.com/article/001/0000000001?ntype=RANKING" class="list_title nclicks('RBP.rnknws')">첫 번째 인기 기사 제목입니다</a></div></li>
"""

ARTICLE_WITH_SECTION = NAVER_HTML.replace(
    "</article>",
    '</article><div class="media_end_categorize">'
    '<a href="#" class="media_end_categorize_link"><em class="media_end_categorize_item">경제</em> 섹션으로 분류했습니다.</a></div>',
)


class RankingParseTest(unittest.TestCase):
    """랭킹 페이지 파싱: 언론사 카드 중복 제거·인기순 정렬·라벨 미부여."""

    def test_dedupes_same_article_across_press_cards(self):
        items = main2.parse_ranking_html(RANKING_HTML)
        self.assertEqual(len(items), 2)
        self.assertTrue(items[0]["url"].endswith("/001/0000000001"))

    def test_most_repeated_top_rank_comes_first(self):
        items = main2.parse_ranking_html(RANKING_HTML)
        self.assertIn("첫 번째", items[0]["title"])

    def test_category_is_not_faked_from_page(self):
        for item in main2.parse_ranking_html(RANKING_HTML):
            self.assertEqual(item["category"], "")

    def test_limit(self):
        self.assertEqual(len(main2.parse_ranking_html(RANKING_HTML, limit=1)), 1)

    def test_empty_html(self):
        self.assertEqual(main2.parse_ranking_html(""), [])


class SectionLabelTest(unittest.TestCase):
    """라벨은 고정값이 아니라 기사에 붙은 언론사 섹션을 따른다."""

    def test_extract_section(self):
        self.assertEqual(main2.extract_section(ARTICLE_WITH_SECTION), "경제")

    def test_extract_section_missing(self):
        self.assertEqual(main2.extract_section(NAVER_HTML), "")

    def test_category_label_mapping(self):
        self.assertEqual(main2.category_label("경제"), "경제")
        self.assertEqual(main2.category_label("증권"), "경제")
        self.assertEqual(main2.category_label("사회"), "사회이슈")
        self.assertEqual(main2.category_label("연예"), "연예")
        self.assertEqual(main2.category_label("스포츠"), "스포츠")
        self.assertEqual(main2.category_label("IT"), "IT과학")

    def test_category_label_keeps_unknown_section(self):
        self.assertEqual(main2.category_label("생활"), "생활")
        self.assertEqual(main2.category_label("국제"), "국제")

    def test_category_label_empty(self):
        self.assertEqual(main2.category_label(""), "")

    def test_crawl_reads_section(self):
        class FakeResponse:
            status_code = 200
            text = ARTICLE_WITH_SECTION

        original = main2.requests.get
        main2.requests.get = lambda *a, **k: FakeResponse()
        try:
            result = main2.crawl_naver_article("https://n.news.naver.com/mnews/article/081/0003570334")
        finally:
            main2.requests.get = original
        self.assertEqual(result["section"], "경제")


class SelectTopicTest(unittest.TestCase):
    def _news(self):
        return [
            {"category": "", "title": "경제 뉴스 제목 하나입니다", "url": "https://n.news.naver.com/article/001/0000000011"},
            {"category": "", "title": "연예인 뉴스 제목 둘입니다", "url": "https://n.news.naver.com/article/001/0000000012"},
        ]

    def test_returns_one_of_candidates(self):
        news = self._news()
        selected = main2.select_best_topic(news, [])
        self.assertIn(selected, news)

    def test_trending_match_still_wins(self):
        news = self._news()
        selected = main2.select_best_topic(news, ["연예인"])
        self.assertIn("연예인", selected["title"])

    def test_empty_news_returns_none(self):
        self.assertIsNone(main2.select_best_topic([], []))

    def test_build_labels_uses_category(self):
        self.assertEqual(main2.build_labels("경제"), ["경제"])
        self.assertEqual(main2.build_labels("생활"), ["생활"])
        self.assertEqual(main2.build_labels(""), ["뉴스"])


class RankingFallbackTest(unittest.TestCase):
    """랭킹 0건(자정 직후 등) 시 어제 랭킹 → 검색 API 폴백 검증."""

    def test_uses_yesterday_when_today_empty(self):
        today = main2.datetime.now().strftime("%Y%m%d")
        yesterday = (main2.datetime.now() - main2.timedelta(days=1)).strftime("%Y%m%d")
        calls = []

        def fake_ranking(date_str):
            calls.append(date_str)
            if date_str == today:
                return []
            return [{"category": "", "title": "어제 인기 기사 제목입니다", "url": "https://n.news.naver.com/article/001/0000000021"}]

        original = main2.get_naver_ranking_for_date
        main2.get_naver_ranking_for_date = fake_ranking
        try:
            items, source = main2.get_ranking_news()
        finally:
            main2.get_naver_ranking_for_date = original

        self.assertEqual(calls, [today, yesterday])
        self.assertEqual(source, "ranking:" + yesterday)
        self.assertEqual(len(items), 1)

    def test_search_api_fallback_when_ranking_empty(self):
        original_ranking = main2.get_naver_ranking_for_date
        original_search = main2.get_naver_search_fallback
        main2.get_naver_ranking_for_date = lambda date_str: []
        main2.get_naver_search_fallback = lambda: [
            {"category": "연예", "title": "검색 폴백 기사 제목입니다", "url": "https://n.news.naver.com/article/001/0000000022"}
        ]
        try:
            items, source = main2.get_ranking_news()
        finally:
            main2.get_naver_ranking_for_date = original_ranking
            main2.get_naver_search_fallback = original_search

        self.assertEqual(source, "search_api")
        self.assertEqual(items[0]["category"], "연예")

    def test_reports_none_when_every_source_empty(self):
        original_ranking = main2.get_naver_ranking_for_date
        original_search = main2.get_naver_search_fallback
        main2.get_naver_ranking_for_date = lambda date_str: []
        main2.get_naver_search_fallback = lambda: []
        try:
            items, source = main2.get_ranking_news()
        finally:
            main2.get_naver_ranking_for_date = original_ranking
            main2.get_naver_search_fallback = original_search

        self.assertEqual(items, [])
        self.assertEqual(source, "none")

    def test_ranking_network_error_returns_empty(self):
        original = main2.requests.get

        def boom(*args, **kwargs):
            raise main2.requests.exceptions.ConnectTimeout("boom")

        main2.requests.get = boom
        try:
            self.assertEqual(main2.get_naver_ranking_for_date("20261206"), [])
        finally:
            main2.requests.get = original

    def test_ranking_http_error_returns_empty(self):
        class FakeResponse:
            status_code = 500
            text = ""

        original = main2.requests.get
        main2.requests.get = lambda *a, **k: FakeResponse()
        try:
            self.assertEqual(main2.get_naver_ranking_for_date("20261206"), [])
        finally:
            main2.requests.get = original

    def test_ranking_fetch_parses_items(self):
        class FakeResponse:
            status_code = 200
            text = RANKING_HTML

        original = main2.requests.get
        main2.requests.get = lambda *a, **k: FakeResponse()
        try:
            items = main2.get_naver_ranking_for_date("20261206")
        finally:
            main2.requests.get = original

        self.assertEqual(len(items), 2)

    def test_search_fallback_without_api_key_returns_empty(self):
        original_id, original_secret = main2.NAVER_CLIENT_ID, main2.NAVER_CLIENT_SECRET
        main2.NAVER_CLIENT_ID = ""
        main2.NAVER_CLIENT_SECRET = ""
        try:
            self.assertEqual(main2.get_naver_search_fallback(), [])
        finally:
            main2.NAVER_CLIENT_ID = original_id
            main2.NAVER_CLIENT_SECRET = original_secret


class StockSearchTest(unittest.TestCase):
    """무료 스톡 사진 검색·출처 표기 테스트 (네트워크 없음)."""

    def setUp(self):
        self._keys = (main2.UNSPLASH_ACCESS_KEY, main2.PEXELS_API_KEY, main2.PIXABAY_API_KEY)
        main2.UNSPLASH_ACCESS_KEY = "test-unsplash"
        main2.PEXELS_API_KEY = "test-pexels"
        main2.PIXABAY_API_KEY = "test-pixabay"

    def tearDown(self):
        main2.UNSPLASH_ACCESS_KEY, main2.PEXELS_API_KEY, main2.PIXABAY_API_KEY = self._keys

    def _patch(self, response):
        original = main2.requests.get
        main2.requests.get = lambda *a, **k: response
        self.addCleanup(setattr, main2.requests, "get", original)

    def test_unsplash_credit_and_license(self):
        class FakeResponse:
            status_code = 200

            def json(self):
                return {"results": [{
                    "urls": {"regular": "https://images.unsplash.com/photo-1.jpg"},
                    "user": {"name": "Jane Doe", "links": {"html": "https://unsplash.com/@jane"}},
                    "links": {"html": "https://unsplash.com/photos/1"},
                    "alt_description": "seoul street",
                }]}

        self._patch(FakeResponse())
        items = main2._fetch_unsplash("Seoul street", 2)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["credit"], "Photo by Jane Doe on Unsplash")
        self.assertEqual(items[0]["license"], "Unsplash License")
        self.assertEqual(items[0]["source_url"], "https://unsplash.com/photos/1")

    def test_pexels_credit(self):
        class FakeResponse:
            status_code = 200

            def json(self):
                return {"photos": [{
                    "src": {"large": "https://images.pexels.com/1.jpg"},
                    "photographer": "Kim Min",
                    "photographer_url": "https://pexels.com/@kim",
                    "url": "https://pexels.com/photo/1",
                    "alt": "city",
                }]}

        self._patch(FakeResponse())
        items = main2._fetch_pexels("city", 2)
        self.assertEqual(items[0]["credit"], "Photo by Kim Min on Pexels")
        self.assertEqual(items[0]["license"], "Pexels License")

    def test_pixabay_credit(self):
        class FakeResponse:
            status_code = 200

            def json(self):
                return {"hits": [{
                    "largeImageURL": "https://cdn.pixabay.com/1.jpg",
                    "user": "pixuser",
                    "user_id": 42,
                    "pageURL": "https://pixabay.com/photos/1",
                    "tags": "seoul, street",
                }]}

        self._patch(FakeResponse())
        items = main2._fetch_pixabay("seoul", 2)
        self.assertEqual(items[0]["credit"], "Photo by pixuser on Pixabay")
        self.assertEqual(items[0]["license"], "Pixabay License")

    def test_search_falls_through_to_next_source(self):
        class EmptyResponse:
            status_code = 200

            def json(self):
                return {}

        self._patch(EmptyResponse())
        self.assertEqual(main2.search_stock_images("seoul", 1), [])

        def fake_search(query, count, timeout=15):
            return [{"url": "https://img/p.jpg", "credit": "Photo by A on Pexels", "source": "Pexels", "license": "Pexels License", "source_url": "", "alt": "", "author": "A", "author_url": ""}]

        original = main2._fetch_pexels
        main2._fetch_pexels = fake_search
        try:
            items = main2.search_stock_images("seoul", 1)
        finally:
            main2._fetch_pexels = original
        self.assertEqual(items[0]["source"], "Pexels")

    def test_query_chain_uses_ai_then_label_fallback(self):
        chain = main2.stock_query_chain("경제", "Seoul bank building")
        self.assertEqual(chain[0], "Seoul bank building")
        self.assertIn("finance desk documents", chain)
        self.assertIn("Seoul city skyline", chain)

    def test_pick_stock_images_skips_used_and_saves(self):
        saved = []
        original_search = main2.search_stock_images
        original_used = main2.load_used_images
        original_save = main2.save_used_image
        main2.search_stock_images = lambda query, count, timeout=15: [
            {"url": "https://img/used.jpg", "credit": "Photo by A on Pexels", "source": "Pexels", "license": "Pexels License", "source_url": "", "alt": "", "author": "A", "author_url": ""},
            {"url": "https://img/new.jpg", "credit": "Photo by B on Pexels", "source": "Pexels", "license": "Pexels License", "source_url": "", "alt": "", "author": "B", "author_url": ""},
        ]
        main2.load_used_images = lambda: ["https://img/used.jpg"]
        main2.save_used_image = lambda url: saved.append(url)
        try:
            items = main2.pick_stock_images(["seoul"], count=1)
        finally:
            main2.search_stock_images = original_search
            main2.load_used_images = original_used
            main2.save_used_image = original_save
        self.assertEqual([item["url"] for item in items], ["https://img/new.jpg"])
        self.assertIn("https://img/new.jpg", saved)


class PromptSafetyTest(unittest.TestCase):
    """사실 추출 → 해설 2단계 프롬프트의 안전 규칙."""

    def test_fact_prompt_forbids_invention(self):
        prompt = main2.build_fact_extraction_prompt("제목", "기사 본문", "서울신문")
        self.assertIn("본문에 실제로 적힌 내용만", prompt)
        self.assertIn("만들지 마세요", prompt)
        self.assertIn("stock_query", prompt)

    def test_story_prompt_contains_safety_rules(self):
        facts = {
            "facts": ["A가 B를 만났다"],
            "numbers": ["80mg"],
            "quotes": [],
            "public_figures": ["홍길동"],
            "private_people": ["남 모 씨"],
            "allegations": True,
            "stock_query": "seoul street",
        }
        prompt = main2.build_story_prompt(facts, "사회이슈", "서울신문")
        self.assertIn("사실 목록에 있는 내용만", prompt)
        self.assertIn("보도에 따르면", prompt)
        self.assertIn("실명을 쓰지 말고", prompt)
        self.assertIn("비공인", prompt)
        self.assertIn("단정하지 마세요", prompt)
        self.assertIn("의혹·논란·수사 단계", prompt)

    def test_parse_facts_from_fenced_json(self):
        text = '```json\n{"facts": ["첫 사실"], "numbers": ["1"], "allegations": true, "stock_query": "seoul"}\n```'
        facts = main2.parse_facts_response(text)
        self.assertEqual(facts["facts"], ["첫 사실"])
        self.assertTrue(facts["allegations"])
        self.assertEqual(facts["stock_query"], "seoul")

    def test_parse_facts_handles_garbage(self):
        self.assertEqual(main2.parse_facts_response("JSON이 아닙니다"), {})
        self.assertEqual(main2.parse_facts_response(""), {})

    def test_parse_generated_post_splits_and_cleans(self):
        title, body = main2.parse_generated_post("제목: **오늘의 이슈**\n---\n첫 문단입니다.\n\n둘째 문단입니다.", "대체 제목")
        self.assertEqual(title, "오늘의 이슈")
        self.assertIn("첫 문단입니다", body)
        self.assertIn("둘째 문단입니다", body)

    def test_has_attribution(self):
        self.assertTrue(main2.has_attribution("보도에 따르면 …"))
        self.assertTrue(main2.has_attribution("그런 의혹이 제기됐습니다"))
        self.assertFalse(main2.has_attribution("그는 범인이습니다."))



class CrawlRetryTest(unittest.TestCase):
    """한 번의 타임아웃으로 그날 글이 통째로 사라지지 않게(2026-12-15 점검)."""

    class _Response:
        def __init__(self, status_code=200, text=NAVER_HTML):
            self.status_code = status_code
            self.text = text

    def test_retries_after_timeout_then_succeeds(self):
        calls = {"n": 0}

        def flaky(*args, **kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("Read timed out. (read timeout=15)")
            return self._Response()

        with mock.patch.object(main2.requests, "get", side_effect=flaky), \
                mock.patch.object(main2.time, "sleep", return_value=None):
            result = main2.crawl_naver_article("https://n.news.naver.com/article/081/0003570334")
        self.assertEqual(calls["n"], 2)
        self.assertIn("첫 번째 문단입니다", result["body"])

    def test_gives_up_after_all_attempts(self):
        def always_timeout(*args, **kwargs):
            raise RuntimeError("Read timed out. (read timeout=15)")

        with mock.patch.object(main2.requests, "get", side_effect=always_timeout), \
                mock.patch.object(main2.time, "sleep", return_value=None):
            result = main2.crawl_naver_article("https://n.news.naver.com/article/081/0003570334")
        self.assertEqual(result["body"], "")

    def test_404_is_not_retried(self):
        calls = {"n": 0}

        def not_found(*args, **kwargs):
            calls["n"] += 1
            return self._Response(status_code=404, text="")

        with mock.patch.object(main2.requests, "get", side_effect=not_found), \
                mock.patch.object(main2.time, "sleep", return_value=None):
            main2.crawl_naver_article("https://n.news.naver.com/article/081/0003570334")
        self.assertEqual(calls["n"], 1)


class CandidateFallbackTest(unittest.TestCase):
    """고른 기사 본문을 못 얻으면 같은 회차의 다음 후보로 넘어간다."""

    def test_collect_article_data_walks_urls_until_body_found(self):
        bodies = {
            "https://n.news.naver.com/article/001/0000000011": "",
            "https://n.news.naver.com/article/001/0000000012": "둘째 기사 본문입니다",
        }

        def fake_crawl(url):
            return {"body": bodies.get(url, ""), "publisher": "서울신문", "section": "경제",
                    "images": [], "image_items": [], "image_url": "", "image_source": ""}

        item = {"title": "기사 제목", "url": "https://n.news.naver.com/article/001/0000000011",
                "category": "경제"}
        with mock.patch.object(main2, "crawl_naver_article", side_effect=fake_crawl), \
                mock.patch.object(main2, "get_naver_news_with_url",
                                  return_value=[{"title": "다른 기사",
                                                 "url": "https://n.news.naver.com/article/001/0000000012"}]):
            data = main2.collect_article_data(item, "경제")
        self.assertIn("둘째 기사 본문입니다", data["body"])
        self.assertEqual(data["section"], "경제")

    def test_candidate_crawl_urls_puts_selected_first(self):
        item = {"title": "기사 제목", "url": "https://n.news.naver.com/article/001/0000000011"}
        with mock.patch.object(main2, "get_naver_news_with_url", return_value=[]):
            urls = main2.candidate_crawl_urls(item, "경제")
        self.assertEqual(urls, ["https://n.news.naver.com/article/001/0000000011"])


class LengthRetryTest(unittest.TestCase):
    def test_story_prompt_asks_for_more_length_only_when_hinted(self):
        facts = {"facts": ["사실 하나입니다"], "numbers": [], "quotes": [],
                 "public_figures": [], "private_people": []}
        plain = main2.build_story_prompt(facts, "경제")
        hinted = main2.build_story_prompt(facts, "경제", length_hint=True)
        self.assertNotIn("분량이 모자랐습니다", plain)
        self.assertIn("분량이 모자랐습니다", hinted)


class StockAltTests(unittest.TestCase):
    """스톡 사진 alt — 영어 설명 대신 한국어 글 제목(2026-12-19 점검)."""

    def _stock(self):
        return {"url": "https://images.unsplash.com/a1.jpg", "alt": "city street",
                "source": "Unsplash", "author": "Jane Doe",
                "credit": "Photo by Jane Doe on Unsplash"}

    def test_alt_uses_korean_issue_title(self):
        alt = main2.korean_stock_alt("췌장암 조기 발견이 어려운 이유", self._stock())
        self.assertIn("췌장암 조기 발견이 어려운 이유", alt)
        self.assertNotIn("city street", alt)

    def test_alt_falls_back_to_source_description_without_title(self):
        self.assertEqual(main2.korean_stock_alt("", self._stock()), "city street")

    def test_alt_drops_double_quotes_and_caps_length(self):
        alt = main2.korean_stock_alt('"따옴표" 제목 ' + "가" * 120, self._stock())
        self.assertNotIn('"', alt)
        self.assertLessEqual(len(alt), 90)

    def test_stock_figure_uses_korean_alt(self):
        html = main2.make_stock_image_html(self._stock(), "기사 제목")
        self.assertIn('alt="기사 제목 관련 사진"', html)
        self.assertNotIn("city street", html)


class RelatedPostsTests(unittest.TestCase):
    """같은 라벨 최근 글로 만드는 내부 링크(2026-12-19 점검)."""

    def test_html_links_each_post(self):
        html = main2.related_posts_html(
            [{"title": "기사 하나", "url": "https://insaplayer.blogspot.com/2026/12/a.html"},
             {"title": "기사 둘", "url": "https://insaplayer.blogspot.com/2026/12/b.html"}],
            "경제")
        self.assertIn("https://insaplayer.blogspot.com/2026/12/a.html", html)
        self.assertIn("https://insaplayer.blogspot.com/2026/12/b.html", html)
        self.assertIn("경제", html)

    def test_html_is_empty_without_posts(self):
        self.assertEqual(main2.related_posts_html([], "경제"), "")

    def test_label_lookup_skips_own_title_and_respects_limit(self):
        response = mock.Mock(status_code=200)
        response.json.return_value = {"items": [
            {"title": "오늘 쓴 글", "url": "https://x/1.html"},
            {"title": "어제 쓴 글", "url": "https://x/2.html"},
            {"title": "그제 쓴 글", "url": "https://x/3.html"},
        ]}
        with mock.patch.object(main2.requests, "get", return_value=response) as getter:
            posts = main2.get_recent_posts_by_label("경제", limit=2, exclude_title="오늘 쓴 글",
                                                    access_token="token")
        self.assertEqual([p["title"] for p in posts], ["어제 쓴 글", "그제 쓴 글"])
        self.assertEqual(getter.call_args.kwargs["params"]["labels"], "경제")

    def test_label_lookup_returns_empty_on_http_error(self):
        response = mock.Mock(status_code=500)
        with mock.patch.object(main2.requests, "get", return_value=response):
            self.assertEqual(main2.get_recent_posts_by_label("경제", access_token="t"), [])


if __name__ == "__main__":
    unittest.main()
