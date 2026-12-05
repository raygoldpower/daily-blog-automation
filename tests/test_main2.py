"""main2.py (insaplayer 블로그) 단위 테스트 — 네트워크·발행 없이 검증.

실행: python3 -m unittest discover -s tests -v
"""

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


if __name__ == "__main__":
    unittest.main()
