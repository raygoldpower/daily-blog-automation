"""main2.py (insaplayer 블로그) 단위 테스트 — 네트워크·발행 없이 검증.

실행: python3 -m unittest discover -s tests -v
"""

import datetime as dt
import os
import sys
import unittest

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

    def test_images_body_and_publisher(self):
        result = self._crawl()
        self.assertEqual(len(result["images"]), 2)
        self.assertEqual(result["publisher"], "서울신문")
        self.assertIn("첫 번째 문단입니다", result["body"])
        self.assertIn("세 번째 문단입니다", result["body"])
        self.assertNotIn("사고 현장 모습", result["body"])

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

        original = main2.requests.get
        main2.requests.get = lambda *a, **k: FakeResponse()
        try:
            result = main2.crawl_naver_article("https://n.news.naver.com/mnews/article/081/0003570334")
        finally:
            main2.requests.get = original
        self.assertEqual(len(result["images"]), 1)
        self.assertIn("og_20261205", result["images"][0])
        self.assertIn("첫 번째 문단입니다", result["body"])


class RenderTest(unittest.TestCase):
    def test_figure_has_source_and_original_link(self):
        item = {"url": "https://imgnews.pstatic.net/a.jpg", "caption": "현장 모습 [연합뉴스]", "credit": "연합뉴스"}
        html = main2.make_article_image_html(item, "서울신문", "https://n.news.naver.com/mnews/article/081/1", "제목")
        self.assertIn("<figure", html)
        self.assertIn("<figcaption", html)
        self.assertIn("사진 출처: 연합뉴스", html)
        self.assertIn('href="https://n.news.naver.com/mnews/article/081/1"', html)
        self.assertIn("원문 기사 보기", html)
        self.assertIn("현장 모습", html)

    def test_credit_falls_back_to_publisher(self):
        item = {"url": "https://imgnews.pstatic.net/a.jpg", "caption": "", "credit": ""}
        html = main2.make_article_image_html(item, "서울신문", "", "제목")
        self.assertIn("사진 출처: 서울신문", html)

    def test_mid_paragraph_image_tag_keeps_text(self):
        post = {
            "title": "테스트 제목",
            "article_image_items": [
                {"url": "https://img/a1.jpg", "caption": "첫 사진", "credit": "연합뉴스"},
                {"url": "https://img/a2.jpg", "caption": "둘째 사진", "credit": "뉴시스"},
            ],
            "article_publisher": "서울신문",
            "article_url": "https://n.news.naver.com/mnews/article/081/1",
        }
        html = main2.body_to_html(BODY_WITH_MID_TAG, post)
        self.assertIn("첫 문단은 그대로 남아야 합니다.", html)
        self.assertIn("이 문단은 이미지 태그 뒤에 이어지는 문장입니다.", html)
        self.assertIn("마지막 문단입니다.", html)
        self.assertEqual(html.count("<figure"), 2)
        self.assertEqual(html.count("원문 기사 보기"), 2)

    def test_source_block_and_marker(self):
        post = {
            "title": "테스트 제목",
            "article_image_items": [],
            "article_publisher": "서울신문",
            "article_url": "https://n.news.naver.com/mnews/article/081/1",
        }
        html = main2.body_to_html("본문입니다.", post)
        self.assertIn("<!-- source-url: https://n.news.naver.com/mnews/article/081/1 -->", html)
        self.assertIn("참고 기사 출처", html)
        self.assertIn("저작권", html)
        self.assertIn("삭제하거나 교체", html)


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


if __name__ == "__main__":
    unittest.main()
