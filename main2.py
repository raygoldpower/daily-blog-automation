import os
import html as html_lib
import requests
import random
from datetime import datetime, timedelta
import time
import json
import re
from urllib.parse import urlparse

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "")
GOOGLE_REFRESH_TOKEN = os.environ.get("GOOGLE_REFRESH_TOKEN", "")
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")
FACEBOOK_PAGE_ID = os.environ.get("FACEBOOK_PAGE_ID", "")
FACEBOOK_ACCESS_TOKEN = os.environ.get("FACEBOOK_ACCESS_TOKEN", "")
NAVER_CLIENT_ID = os.environ.get("NAVER_CLIENT_ID", "")
NAVER_CLIENT_SECRET = os.environ.get("NAVER_CLIENT_SECRET", "")
BLOG_ID = "8468892944117983817"

TODAY = datetime.now().strftime("%Y년 %m월 %d일")
TODAY_EN = datetime.now().strftime("%Y-%m-%d")

CATEGORY_EMOJI = {
    "사회이슈": "🔥",
    "경제": "💰",
    "연예": "🎭",
    "스포츠": "⚽",
    "IT과학": "💻",
}

USED_TITLES_FILE = "used_titles2.json"
USED_IMAGES_FILE = "used_images2.json"

# 발행 이력 대조용 공개 피드 (실행 간 중복 기사/제목 방지)
BLOG_FEED_URL = "https://insaplayer.blogspot.com/feeds/posts/default"
HISTORY_MAX_POSTS = 450
HISTORY_CACHE = {"loaded": False, "titles": [], "title_norms": [], "source_keys": []}

# 기사당 삽입 이미지 최대 장수 (과도한 복제 방지 → 저작권 방어)
MAX_IMAGES_PER_POST = 2

# 네이버 기사 본문에서 로고·아이콘·QR 등 본문과 무관한 이미지 제외
IMAGE_SKIP_TOKENS = ("logo", "/icon", "QRCODE", "type=nf", "type=m", "spacer", "blank.gif", "btn_")

UA_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "ko-KR,ko;q=0.9",
}

EMOJI_RE = re.compile(
    "["
    "\U0001F000-\U0001FAFF"
    "\U00002600-\U000027BF"
    "\U00002B00-\U00002BFF"
    "\U0000FE0F\U0000200D"
    "]"
)

NAVER_SECTION_MAP = {
    "사회이슈": "102",
    "경제": "101",
    "연예": "106",
    "스포츠": "107",
    "IT과학": "105",
}

def clean_url(url):
    """URL에서 ?m=1 및 모바일 파라미터를 완전히 제거하여 표준 URL로 만듭니다."""
    if not url:
        return ""
    return url.split('?m=1')[0].split('&m=1')[0]

def load_used_titles():
    try:
        with open(USED_TITLES_FILE, "r") as f:
            return json.load(f)
    except Exception:
        return []

def save_used_title(title):
    used = load_used_titles()
    used.append(title)
    if len(used) > 30:
        used = used[-30:]
    try:
        with open(USED_TITLES_FILE, "w") as f:
            json.dump(used, f, ensure_ascii=False)
    except Exception as e:
        print("[중복방지] 저장 실패: " + str(e))

def is_duplicate(title):
    used = load_used_titles()
    return any(title[:10] in t or t[:10] in title for t in used)

def load_used_images():
    try:
        with open(USED_IMAGES_FILE, "r") as f:
            return json.load(f)
    except Exception:
        return []

def save_used_image(url):
    used = load_used_images()
    if url not in used:
        used.append(url)
    if len(used) > 100:
        used = used[-100:]
    try:
        with open(USED_IMAGES_FILE, "w") as f:
            json.dump(used, f, ensure_ascii=False)
    except Exception:
        pass

def strip_tags(text):
    """HTML 조각에서 태그를 지우고 공백을 정리한 순수 텍스트를 돌려줍니다."""
    if not text:
        return ""
    text = re.sub(r"<br\s*/?>", " ", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html_lib.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def clean_title(title):
    """제목에 섞여 들어온 마크다운 기호·이모지·머리말을 정리합니다."""
    if not title:
        return ""
    text = html_lib.unescape(title)
    text = re.sub(r"(\*\*|__|##|```|`)", "", text)
    text = EMOJI_RE.sub("", text)
    text = re.sub(r"^\s*(?:제목|title)\s*[:：]\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s{2,}", " ", text)
    return text.strip(" -·|~_*")


def clean_paragraph(text):
    """본문 한 문단에서 마크다운·이모지 잔재를 정리합니다."""
    if not text:
        return ""
    text = re.sub(r"(\*\*|__|##|```|`)", "", text)
    text = re.sub(r"^\s*[-•*]\s+", "", text)
    return text.strip()


def canonical_article_url(url):
    """네이버 뉴스 URL에서 추적·랭킹 파라미터를 떼어낸 표준 주소를 돌려줍니다."""
    url = clean_url(url or "")
    parsed = urlparse(url)
    if "news.naver.com" in parsed.netloc:
        return parsed.scheme + "://" + parsed.netloc + parsed.path
    return url


def article_key(url):
    """같은 기사인지 비교할 수 있도록 URL을 표준 키로 바꿉니다."""
    url = canonical_article_url(url)
    parsed = urlparse(url)
    host = parsed.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    if "news.naver.com" in host:
        matched = re.search(r"/(\d{3})/(\d{8,12})", parsed.path)
        if matched:
            return "naver:" + matched.group(1) + ":" + matched.group(2)
    path = parsed.path.rstrip("/")
    return host + path


def normalize_title(title):
    """제목 비교용 정규화 (공백·기호·따옴표 제거)."""
    text = clean_title(title or "")
    return re.sub(r"[^0-9A-Za-z가-힣]", "", text).lower()


def load_published_history(max_posts=HISTORY_MAX_POSTS, force=False):
    """블로그 공개 피드에서 최근 발행 제목과 본문의 source-url 마커를 모읍니다."""
    if HISTORY_CACHE["loaded"] and not force:
        return HISTORY_CACHE
    titles = []
    source_keys = []
    start_index = 1
    errors = 0
    while len(titles) < max_posts and errors < 2:
        try:
            response = requests.get(
                BLOG_FEED_URL,
                params={
                    "alt": "json",
                    "max-results": min(150, max_posts - len(titles)),
                    "start-index": start_index,
                },
                headers=UA_HEADERS,
                timeout=20,
            )
            if response.status_code != 200:
                errors += 1
                print("[중복방지] 피드 조회 실패: HTTP " + str(response.status_code))
                break
            entries = response.json().get("feed", {}).get("entry", []) or []
        except Exception as e:
            errors += 1
            print("[중복방지] 피드 조회 오류: " + str(e))
            break
        if not entries:
            break
        for entry in entries:
            titles.append((entry.get("title", {}) or {}).get("$t", ""))
            content = (entry.get("content", {}) or {}).get("$t", "") or ""
            for marker in re.finditer(r"<!--\s*source-url:\s*([^\s>]+)\s*-->", content):
                source_keys.append(article_key(marker.group(1)))
        start_index += len(entries)

    HISTORY_CACHE["titles"] = titles
    HISTORY_CACHE["title_norms"] = [normalize_title(t) for t in titles if t]
    HISTORY_CACHE["source_keys"] = [k for k in source_keys if k]
    HISTORY_CACHE["loaded"] = True
    print("[중복방지] 발행 이력 " + str(len(titles)) + "건 / 기사 출처 마커 " + str(len(source_keys)) + "건 로드")
    return HISTORY_CACHE


def is_duplicate_article(title, url, history=None):
    """이미 발행된 기사(URL)이거나 제목이 사실상 같은지 확인합니다."""
    history = history or load_published_history()
    key = article_key(url)
    if key and key in history["source_keys"]:
        print("[중복] 이미 발행한 기사 URL: " + key)
        return True

    norm = normalize_title(title)
    if not norm:
        return False
    if norm in history["title_norms"]:
        print("[중복] 이미 발행한 제목: " + title)
        return True
    if len(norm) >= 12:
        head = norm[:15]
        for published in history["title_norms"]:
            if len(published) >= 12 and (head in published or published[:15] in norm):
                print("[중복] 비슷한 제목 존재: " + title)
                return True

    for used in load_used_titles():
        used_norm = normalize_title(used)
        if used_norm and len(used_norm) >= 10 and (used_norm[:12] in norm or norm[:12] in used_norm):
            return True
    return False


def extract_publisher(html, article_url=""):
    """기사 HTML에서 언론사명을 뽑습니다 (네이버 로고 alt → author → creator → site_name → 도메인)."""
    patterns = [
        r'<span[^>]*class="[^"]*media_end_head_top_press[^"]*"[^>]*>([^<]{2,40})</span>',
        r'<img[^>]*class="[^"]*media_end_head_top_img[^"]*"[^>]*alt="([^"]{2,40})"',
        r'<img[^>]+alt="([^"]{2,40})"[^>]*class="[^"]*media_end_head_top_img',
        r'<meta[^>]+property=["\']og:article:author["\'][^>]+content=["\']([^"\']+)["\']',
        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:article:author["\']',
        r'<meta[^>]+name=["\']twitter:creator["\'][^>]+content=["\']([^"\']+)["\']',
        r'<meta[^>]+property=["\']og:site_name["\'][^>]+content=["\']([^"\']+)["\']',
    ]
    for pattern in patterns:
        matched = re.search(pattern, html)
        if not matched:
            continue
        name = strip_tags(matched.group(1))
        name = re.sub(r"\s*\|\s*네이버\s*$", "", name)
        name = re.sub(r"\s*[-|:]\s*네이버\s*$", "", name)
        name = re.sub(r"네이버\s*뉴스", "", name)
        name = name.replace("네이버", "").strip(" -|·")
        if name and len(name) <= 30:
            return name

    host = urlparse(article_url or "").netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    if host and "naver.com" not in host:
        return host
    return ""


def extract_body_images(body_html):
    """본문 HTML에서 이미지·캡션·사진 크레딧을 순서대로 뽑습니다."""
    items = []
    img_positions = [m.start() for m in re.finditer(r"<img\b", body_html)]
    for index, matched in enumerate(re.finditer(r"<img\b[^>]*>", body_html)):
        tag = matched.group(0)
        url = ""
        for attr in ("data-src", "src"):
            attr_matched = re.search(attr + r'=["\']([^"\']+)["\']', tag)
            if attr_matched:
                candidate = html_lib.unescape(attr_matched.group(1)).strip()
                if candidate.startswith("http"):
                    url = candidate
                    break
        if not url:
            continue
        if any(token in url for token in IMAGE_SKIP_TOKENS):
            continue

        alt_matched = re.search(r'alt=["\']([^"\']*)["\']', tag)
        alt_text = strip_tags(alt_matched.group(1)) if alt_matched else ""

        next_start = img_positions[index + 1] if index + 1 < len(img_positions) else len(body_html)
        window = body_html[matched.end(): min(next_start, matched.end() + 1500)]
        caption = ""
        caption_matched = re.search(
            r'<(?:em|span|div|p)[^>]*class="[^"]*(?:img_desc|img_caption|photo_caption|end_photo_org)[^"]*"[^>]*>(.*?)</(?:em|span|div|p)>',
            window,
            re.DOTALL,
        )
        if caption_matched:
            caption = strip_tags(caption_matched.group(1))
        if not caption:
            figcaption_matched = re.search(r"<figcaption[^>]*>(.*?)</figcaption>", window, re.DOTALL)
            if figcaption_matched:
                caption = strip_tags(figcaption_matched.group(1))
        if not caption:
            caption = alt_text

        credit = ""
        credit_matched = re.search(r"[\[\(（]\s*([^\[\]\(\)（）]{2,20})\s*[\]\)）]\s*$", caption)
        if credit_matched:
            credit = credit_matched.group(1).strip()

        items.append({"url": url, "caption": caption, "credit": credit})

    # 같은 사진(파라미터만 다른 경우 포함) 중복 제거
    unique = []
    seen = set()
    for item in items:
        base = item["url"].split("?")[0]
        if base in seen:
            continue
        seen.add(base)
        unique.append(item)
    return unique


# 언론사가 기사에 붙인 섹션명 → 블로그 라벨
SECTION_LABEL_MAP = {
    "경제": "경제", "증권": "경제", "금융": "경제", "부동산": "경제", "산업": "경제", "기업": "경제",
    "사회": "사회이슈", "사건": "사회이슈", "사고": "사회이슈", "전국": "사회이슈", "법원": "사회이슈",
    "연예": "연예", "방송": "연예", "엔터": "연예", "문화": "연예", "공연": "연예",
    "스포츠": "스포츠", "축구": "스포츠", "야구": "스포츠",
    "IT": "IT과학", "과학": "IT과학", "테크": "IT과학", "기술": "IT과학", "게임": "IT과학",
}


def extract_section(html):
    """기사 페이지에서 언론사가 분류한 섹션명을 읽습니다(예: '경제', '생활')."""
    matched = re.search(
        r'<em[^>]*class="[^"]*media_end_categorize_item[^"]*"[^>]*>\s*([^<]{1,20})\s*</em>',
        html or "",
    )
    return html_lib.unescape(matched.group(1)).strip() if matched else ""


def category_label(section):
    """언론사 섹션명을 블로그 라벨로 바꿉니다. 사전에 없으면 섹션명을 그대로 씁니다."""
    section = (section or "").strip()
    if not section:
        return ""
    if section in SECTION_LABEL_MAP:
        return SECTION_LABEL_MAP[section]
    for key, label in SECTION_LABEL_MAP.items():
        if key in section:
            return label
    return section[:12]


def crawl_naver_article(article_url):
    """기사 원문 본문·이미지·캡션·언론사를 크롤링합니다."""
    headers = dict(UA_HEADERS)
    headers["Referer"] = "https://news.naver.com"
    result = {"image_url": "", "images": [], "image_items": [], "image_source": "", "body": "", "publisher": "", "section": ""}
    try:
        # 짧은 간격으로 몰아 칠 때 네이버가 429를 주므로 간격을 두고 한 번 재시도한다
        time.sleep(1.5)
        response = requests.get(article_url, headers=headers, timeout=15)
        if response.status_code == 429:
            print("[크롤링] 429 요청 제한 → 8초 후 재시도")
            time.sleep(8)
            response = requests.get(article_url, headers=headers, timeout=15)
        if response.status_code != 200:
            print("[크롤링] HTTP " + str(response.status_code) + " → " + article_url)
            return result
        html = response.text

        result["publisher"] = extract_publisher(html, article_url)
        result["section"] = extract_section(html)

        body_patterns = [
            r'<article[^>]*class="[^"]*go_trans[^"]*"[^>]*>(.*?)</article>',
            r'<article[^>]*id="dic_area"[^>]*>(.*?)</article>',
            r'<div[^>]*id="dic_area"[^>]*>(.*?)</div>',
            r'<div[^>]*class="[^"]*article_body[^"]*"[^>]*>(.*?)</div>',
        ]
        for pattern in body_patterns:
            body_match = re.search(pattern, html, re.DOTALL)
            if not body_match:
                continue
            body_html = body_match.group(1)

            # 본문 이미지: 지연 로딩(data-src)까지 읽고 로고·아이콘만 제외
            image_items = extract_body_images(body_html)
            if image_items:
                result["image_items"] = image_items
                result["images"] = [item["url"] for item in image_items]

            # 본문 순수 텍스트 정제 (캡션 문구는 본문에서 제외)
            text_html = re.sub(
                r'<(?:span|em|div|p)[^>]*class="[^"]*(?:img_desc|img_caption|photo_caption|end_photo_org)[^"]*"[^>]*>.*?</(?:span|em|div|p)>',
                " ",
                body_html,
                flags=re.DOTALL,
            )
            text_html = re.sub(r"<figcaption[^>]*>.*?</figcaption>", " ", text_html, flags=re.DOTALL)
            body_text = strip_tags(text_html)
            result["body"] = body_text[:2000]
            break

        # 본문에 이미지가 없으면 og:image 대표 이미지 1장으로 보완
        if not result["images"]:
            og_image = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']', html)
            if not og_image:
                og_image = re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']', html)
            if og_image:
                og_url = html_lib.unescape(og_image.group(1).strip())
                if og_url.startswith("http"):
                    result["images"] = [og_url]
                    result["image_items"] = [{"url": og_url, "caption": "", "credit": ""}]

        if result["images"]:
            result["image_url"] = result["images"][0]

        print("[크롤링] 수집된 이미지 수: " + str(len(result["images"])) + "개 / 언론사: " + (result["publisher"] or "미상"))
        print("[크롤링] 본문: " + str(len(result["body"])) + "자")
        return result

    except Exception as e:
        print("[크롤링 오류] " + str(e))
        return result


CATEGORY_QUERY = {
    "사회이슈": "사회 이슈",
    "경제": "경제",
    "연예": "연예",
    "스포츠": "스포츠",
    "IT과학": "IT 과학",
}


RANKING_URL = (
    "https://news.naver.com/main/ranking/popularDay.naver"
    "?rankingType=popular_day&date="
)

# 언론사별 '많이 본 뉴스' 카드: 순위 + 기사 링크 + 제목
RANKING_ITEM_RE = re.compile(
    r'<em class="list_ranking_num">\s*(\d+)(?:<span[^>]*>[^<]*</span>)?\s*</em>'
    r'.{0,600}?'
    r'<a href="(https://n\.news\.naver\.com/[^"]+)" class="list_title[^"]*"[^>]*>\s*([^<]+?)\s*</a>',
    re.DOTALL,
)


def parse_ranking_html(html, limit=40):
    """랭킹 페이지에서 기사를 뽑아 여러 언론사에서 많이 본 순으로 정렬합니다.

    네이버 랭킹 페이지는 언론사별 카드마다 1~5위를 싣습니다. 같은 기사가 여러 카드에
    나오면 점수를 더해 전체 인기순으로 다시 세우고, 카테고리는 비워 둡니다
    (페이지에 기사별 섹션 정보가 없으므로 라벨은 기사 페이지에서 따로 읽습니다).
    """
    scores = {}
    best = {}
    first_seen = {}
    for rank_text, url, raw_title in RANKING_ITEM_RE.findall(html or ""):
        title = html_lib.unescape(raw_title).strip()
        if len(title) <= 7:
            continue
        try:
            rank = int(rank_text)
        except ValueError:
            rank = 5
        key = article_key(url)
        scores[key] = scores.get(key, 0) + max(1, 6 - rank)
        if key not in best or rank < best[key]["rank"]:
            best[key] = {
                "category": "",
                "title": title,
                "url": canonical_article_url(url),
                "rank": rank,
            }
        first_seen.setdefault(key, len(first_seen))

    ordered = sorted(best, key=lambda k: (-scores[k], best[k]["rank"], first_seen[k]))
    return [best[key] for key in ordered[:limit]]


def get_naver_ranking_for_date(date_str):
    """네이버 '많이 본 뉴스'를 하루치 수집합니다.

    자정 직후처럼 해당 날짜 자료가 아직 없으면 빈 리스트를 돌려줍니다.
    """
    print("[네이버 많이 본 뉴스] 수집 시작... (" + date_str + ")")
    try:
        response = requests.get(RANKING_URL + date_str, headers=UA_HEADERS, timeout=15)
        if response.status_code != 200:
            print("[랭킹] HTTP " + str(response.status_code))
            return []
        items = parse_ranking_html(response.text)
        print("[수집 완료] 인기 기사 " + str(len(items)) + "건")
        return items
    except Exception as e:
        print("[랭킹 오류] " + str(e))
        return []


def get_naver_top_news(date_str=None):
    return get_naver_ranking_for_date(date_str or datetime.now().strftime("%Y%m%d"))


def get_naver_search_fallback(limit_per_category=5):
    """랭킹이 비었을 때 네이버 뉴스 검색 API로 카테고리별 최신 기사를 모읍니다."""
    if not NAVER_CLIENT_ID or not NAVER_CLIENT_SECRET:
        print("[폴백] 네이버 검색 API 키가 없어 폴백을 건너뜁니다")
        return []
    items = []
    for category in NAVER_SECTION_MAP:
        query = CATEGORY_QUERY.get(category, category)
        results = get_naver_news_with_url(query, category)
        for result in results[:limit_per_category]:
            title = (result.get("title") or "").strip()
            url = result.get("url") or result.get("original_url") or ""
            if len(title) > 7 and url:
                items.append({"category": category, "title": title, "url": url})
    print("[폴백] 네이버 뉴스 검색 API 수집: " + str(len(items)) + "개")
    return items


def get_ranking_news():
    """오늘 랭킹 → 어제 랭킹 → 검색 API 순으로 폴백하며 후보를 확보합니다."""
    for days_back in (0, 1):
        date_str = (datetime.now() - timedelta(days=days_back)).strftime("%Y%m%d")
        if days_back:
            print("[폴백] 오늘 랭킹이 비어 어제(" + date_str + ") 랭킹을 사용합니다")
        items = get_naver_ranking_for_date(date_str)
        if items:
            return items, "ranking:" + date_str
    items = get_naver_search_fallback()
    if items:
        return items, "search_api"
    print("[경고] 랭킹·검색 API 모두에서 뉴스 후보를 얻지 못했습니다")
    return [], "none"


def get_naver_news_with_url(keyword, category):
    if not NAVER_CLIENT_ID or not NAVER_CLIENT_SECRET:
        return []
    try:
        response = requests.get(
            "https://openapi.naver.com/v1/search/news.json",
            headers={
                "X-Naver-Client-Id": NAVER_CLIENT_ID,
                "X-Naver-Client-Secret": NAVER_CLIENT_SECRET
            },
            params={"query": keyword, "display": 5, "sort": "date"},
            timeout=10
        )
        if response.status_code == 200:
            items = response.json().get("items", [])
            results = []
            for item in items:
                title = (item.get("title", "")
                         .replace("<b>", "").replace("</b>", "")
                         .replace("&amp;", "&").replace("&quot;", '"'))
                desc = (item.get("description", "")
                        .replace("<b>", "").replace("</b>", "")
                        .replace("&amp;", "&"))
                original_url = item.get("originallink", "") or item.get("link", "")
                naver_url = item.get("link", "")
                results.append({
                    "title": title,
                    "desc": desc,
                    "url": naver_url if "news.naver.com" in naver_url else original_url,
                    "original_url": original_url
                })
            return results
    except Exception as e:
        print("[네이버 검색 오류] " + str(e))
    return []

def get_google_trends():
    try:
        response = requests.get(
            "https://trends.google.com/trends/trendingsearches/daily/rss?geo=KR",
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=10
        )
        if response.status_code == 200:
            titles = re.findall(r'<title><!\[CDATA\[([^\]]+)\]\]></title>', response.text)
            titles = [t for t in titles if t != "Google Trends" and len(t) > 1]
            return titles[:10]
    except Exception as e:
        print("[구글 트렌드 오류] " + str(e))
    return []

def select_best_topic(ranking_news, trending_keywords):
    used = load_used_titles()
    filtered = [
        item for item in ranking_news
        if not any(item["title"][:8] in u or u[:8] in item["title"] for u in used)
    ]
    if not filtered:
        filtered = ranking_news
    if not filtered:
        print("[선택] 후보 뉴스가 없습니다")
        return None

    if trending_keywords:
        for item in filtered:
            for keyword in trending_keywords:
                if len(keyword) >= 3 and keyword[:3] in item["title"]:
                    print("[선택] 트렌드 매칭: " + item["title"][:40])
                    return item

    # 상위 10건 안에서 고른다. 라벨은 선택된 기사의 언론사 섹션에서 따로 정해진다.
    pool = filtered[:10] if len(filtered) >= 10 else filtered
    selected = random.choice(pool)
    print("[선택] 랭킹 뉴스 선택: " + selected["title"][:40])
    return selected


def build_labels(category):
    """블로그 라벨: 뽑힌 기사의 섹션을 그대로 써서 글마다 라벨이 달라지게 합니다."""
    category = (category or "").strip()
    return [category] if category else ["뉴스"]


def call_gemini(prompt, max_tokens=8000):
    if not GEMINI_API_KEY:
        raise Exception("GEMINI_API_KEY 없음")

    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        "gemini-2.5-flash:generateContent?key=" + GEMINI_API_KEY
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"maxOutputTokens": max_tokens, "temperature": 0.85, "topP": 0.95}
    }

    for attempt in range(3):
        try:
            response = requests.post(url, json=payload, timeout=120)
            print("[Gemini] 응답 상태코드: " + str(response.status_code))
            if response.status_code == 200:
                data = response.json()
                candidates = data.get("candidates", [])
                if candidates:
                    parts = candidates[0].get("content", {}).get("parts", [])
                    return "".join(part.get("text", "") for part in parts)
                raise Exception("candidates 없음")
            elif response.status_code in [429, 503]:
                wait = 30 * (attempt + 1)
                print("[" + str(response.status_code) + "] " + str(wait) + "초 대기...")
                time.sleep(wait)
            else:
                raise Exception("Gemini 오류: " + str(response.status_code))
        except Exception as e:
            print("[Gemini 오류] attempt " + str(attempt + 1) + ": " + str(e))
            if attempt < 2:
                time.sleep(20)
            else:
                raise
    raise Exception("Gemini 최대 재시도 초과")

def generate_post():
    print("\n[1단계] 네이버 많이 본 뉴스 수집...")
    ranking_news, news_source = get_ranking_news()
    print("[수집 경로] " + news_source)

    print("\n[2단계] 구글 트렌드 수집...")
    trending_keywords = get_google_trends()

    if not ranking_news:
        print("[경고] 뉴스 후보 수집 실패 (랭킹·검색 폴백 모두 0건)")
        return None

    # 실행 간 중복 방지: 이미 발행한 기사 URL·제목은 후보에서 먼저 제외
    history = load_published_history()
    fresh_news = [
        item for item in ranking_news
        if not is_duplicate_article(item["title"], item.get("url", ""), history)
    ]
    if fresh_news:
        ranking_news = fresh_news

    selected = select_best_topic(ranking_news, trending_keywords)
    if selected is None:
        print("[경고] 발행할 이슈를 고르지 못했습니다")
        return None
    category = selected.get("category") or ""
    hot_title = selected["title"]
    hot_url = selected.get("url", "")

    print("\n[선택된 이슈] " + hot_title + " (" + (category or "섹션 미상") + ")")

    article_data = {
        "image_url": "",
        "images": [],
        "image_items": [],
        "image_source": "",
        "body": "",
        "publisher": "",
        "section": "",
        "url": canonical_article_url(hot_url),
    }
    related_articles = get_naver_news_with_url(hot_title[:15], category)

    crawl_targets = []
    if hot_url:
        crawl_targets.append({"url": hot_url, "publisher": ""})
    for art in related_articles[:3]:
        if art["url"]:
            crawl_targets.append({"url": art["url"], "publisher": ""})

    used_images = load_used_images()
    for target in crawl_targets:
        crawled = crawl_naver_article(target["url"])
        items = crawled.get("image_items") or [
            {"url": url, "caption": "", "credit": ""} for url in crawled.get("images", [])
        ]
        fresh_items = [
            item for item in items
            if item["url"] not in used_images and item["url"].split("?")[0] not in used_images
        ]
        # 대표 이미지 위주로 1~2장만 사용 (과도한 복제 방지)
        fresh_items = fresh_items[:MAX_IMAGES_PER_POST]
        if fresh_items:
            article_data = crawled
            article_data["url"] = canonical_article_url(target["url"])
            article_data["image_items"] = fresh_items
            article_data["images"] = [item["url"] for item in fresh_items]
            article_data["image_url"] = article_data["images"][0]
            for item in fresh_items:
                save_used_image(item["url"])
                save_used_image(item["url"].split("?")[0])
            break
        elif crawled["body"] and not article_data["body"]:
            article_data["body"] = crawled["body"]
            article_data["publisher"] = crawled["publisher"]
            article_data["section"] = crawled.get("section", "")
            article_data["url"] = canonical_article_url(target["url"])

    if not article_data["publisher"]:
        article_data["publisher"] = extract_publisher("", article_data.get("url", ""))

    if not article_data["body"]:
        # 기사 본문 없이 제목만으로 글을 쓰면 얇은 콘텐츠가 되므로 발행하지 않는다
        print("[경고] 기사 본문을 가져오지 못해 발행을 건너뜁니다: " + hot_url)
        return None

    # 라벨은 고정값이 아니라 실제 기사에 붙은 언론사 섹션을 따른다 (→ 라벨 고정 문제 해결)
    label = category_label(article_data.get("section", "")) or category or "뉴스"
    print("[분류] 언론사 섹션: " + (article_data.get("section") or "미상") + " → 라벨: " + label)

    news_context = "=== 기사 원문 내용 ===\n" + (article_data["body"] if article_data["body"] else hot_title) + "\n"

    # 사람이 작성한 듯한 스토리텔링 및 이미지 배치 전용 프롬프트
    prompt = (
        "당신은 친근하고 글을 매끄럽게 잘 쓰는 인기 블로거입니다.\n"
        "제공된 뉴스 기사의 사실(팩트)을 바탕으로, 사람이 읽기에 매우 매끄럽고 자연스러운 스토리 형태의 블로그 글을 작성하세요.\n\n"
        "기사 원문 내용:\n" + news_context + "\n\n"
        "작성 필수 규칙 (엄격히 적용):\n"
        "1. 문장 간의 연결이 물 흐르듯 자연스러워야 합니다. 앞 문장이 뒷 문장을 이끄는 이야기(서사) 구조로 쓰세요.\n"
        "2. 글 중간에 자연스럽게 내용이 전환되는 지점에 [IMAGE_2] 태그를 한 줄로 넣어주세요. (이미지가 1장뿐이면 생략)\n"
        "3. 억지스러운 철학적 교훈, 상투적인 AI 서두('알아보겠습니다', '살펴보겠습니다')를 완전히 배제하세요.\n"
        "4. 이모티콘, 특수기호(###, ***, [ ]), 날짜 텍스트는 절대 사용하지 마세요.\n"
        "5. 사람이 읽기 편하도록 2~3문장 단위로 단락(줄바꿈)을 나누어 주세요.\n"
        "6. 문체는 자연스러운 구어체 존댓말(~했습니다, ~입니다, ~인데요)을 사용하세요.\n\n"
        "출력 형식:\n"
        "제목: (자연스럽고 궁금증을 유발하는 블로그 제목)\n"
        "---\n"
        "(본문)"
    )

    print("[AI] 스토리텔링 블로그 글 작성 중...")
    full_text = call_gemini(prompt, max_tokens=8000)

    lines = full_text.strip().split("\n")
    title = ""
    body_lines = []
    separator_found = False

    for line in lines:
        if line.startswith("제목:"):
            title = line.replace("제목:", "").strip()
        elif not title and "제목" in line and ":" in line:
            title = line.split(":", 1)[-1].strip()
        elif line.strip() == "---":
            separator_found = True
        elif separator_found:
            body_lines.append(line)

    body = "\n".join(body_lines).strip()
    if not title:
        title = hot_title[:40]
    if not body:
        body = full_text

    title = clean_title(title)
    body = "\n".join(clean_paragraph(line) if line.strip() else "" for line in body.split("\n")).strip()
    title = title[:100]

    if is_duplicate(title) or is_duplicate_article(title, article_data.get("url", hot_url), load_published_history()):
        print("[중복] 발행 건너뜀: " + title)
        return None

    save_used_title(title)
    print("[완료] 제목: " + title)
    print("[완료] 글자수: " + str(len(body)) + "자")

    return {
        "title": title,
        "body": body,
        "category": label,
        "article_images": article_data.get("images", []),
        "article_image_items": article_data.get("image_items", []),
        "article_publisher": article_data.get("publisher", ""),
        "article_url": article_data.get("url", "") or canonical_article_url(hot_url),
    }


def make_article_image_html(image_item, publisher, article_url, issue_title):
    """이미지 1장을 사진 출처(언론사 + 원문 링크)가 붙은 figure로 감쌉니다."""
    if not image_item:
        return ""
    image_url = image_item.get("url", "") if isinstance(image_item, dict) else str(image_item)
    caption = image_item.get("caption", "") if isinstance(image_item, dict) else ""
    credit = (image_item.get("credit", "") if isinstance(image_item, dict) else "") or publisher or "원문 기사"

    alt_text = html_lib.escape((caption or issue_title)[:80], quote=True)
    html = '<figure style="margin:28px 0;text-align:center;">'
    html += '<img src="' + html_lib.escape(image_url, quote=True) + '" alt="' + alt_text + '" loading="lazy" style="max-width:100%;height:auto;border-radius:8px;"/>'
    html += '<figcaption style="font-size:12px;color:#888;line-height:1.7;margin-top:8px;">'
    html += '사진 출처: ' + html_lib.escape(credit)
    if article_url:
        html += ' (<a href="' + html_lib.escape(article_url, quote=True) + '" target="_blank" rel="noopener nofollow" style="color:#888;">원문 기사 보기</a>)'
    if caption:
        html += '<br/>' + html_lib.escape(caption)
    html += '</figcaption></figure>\n'
    return html


def make_last_paragraph_html(publisher, article_url):
    """글 하단의 출처·저작권 안내 블록."""
    html = '<div style="font-size:12px;color:#888;line-height:1.8;margin-top:40px;border-top:1px solid #eee;padding-top:14px;">'
    if article_url:
        link_text = (publisher + " 원문 기사") if publisher else "원문 기사"
        html += '<p style="margin:0 0 8px;">참고 기사 출처: <a href="' + html_lib.escape(article_url, quote=True) + '" target="_blank" rel="noopener nofollow" style="color:#888;">' + html_lib.escape(link_text) + '</a></p>'
    html += '<p style="margin:0 0 8px;">이 글은 위 기사가 전하는 내용을 보도·인용해 정보를 전달할 목적으로 작성되었습니다. 인용된 사진과 기사의 저작권은 해당 언론사와 원작자에게 있습니다.</p>'
    html += '<p style="margin:0;">사진 사용에 문제가 있다고 판단되시면 댓글로 알려 주시면 확인 후 즉시 삭제하거나 교체하겠습니다.</p>'
    html += '</div>'
    return html


def body_to_html(body, post_data):
    image_items = post_data.get("article_image_items") or [
        {"url": url, "caption": "", "credit": ""} for url in post_data.get("article_images", [])
    ]
    article_publisher = post_data.get("article_publisher", "")
    article_url = post_data.get("article_url", "")
    issue_title = post_data["title"]

    html = ""

    # 실행 간 중복 방지용 원문 기사 마커 (화면에는 보이지 않음)
    if article_url:
        html += "<!-- source-url: " + article_url.replace("--", "-") + " -->\n"

    # 1번째 대표 이미지 (상단 배치)
    if image_items:
        html += make_article_image_html(image_items[0], article_publisher, article_url, issue_title)

    # 본문 단락 변환 + [IMAGE_2]/[IMAGE_3] 위치에 이미지 삽입 (문단 텍스트는 보존)
    paragraphs = body.split("\n")
    for para in paragraphs:
        p = para.strip()
        if not p:
            continue

        chunks = re.split(r"(\[IMAGE_[23]\])", p)
        for chunk in chunks:
            token = chunk.strip()
            if not token:
                continue
            if token == "[IMAGE_2]":
                if len(image_items) > 1:
                    html += make_article_image_html(image_items[1], article_publisher, article_url, issue_title)
                continue
            if token == "[IMAGE_3]":
                if len(image_items) > 2:
                    html += make_article_image_html(image_items[2], article_publisher, article_url, issue_title)
                continue
            html += f'<p style="line-height:1.85;font-size:16px;color:#222;margin:18px 0;word-break:keep-all;">{html_lib.escape(token)}</p>\n'

    # 하단 참고 기사 출처·저작권 안내
    html += make_last_paragraph_html(article_publisher, article_url)

    return html


def get_access_token():
    response = requests.post(
        "https://oauth2.googleapis.com/token",
        data={
            "client_id": GOOGLE_CLIENT_ID,
            "client_secret": GOOGLE_CLIENT_SECRET,
            "refresh_token": GOOGLE_REFRESH_TOKEN,
            "grant_type": "refresh_token"
        },
        timeout=10
    )
    if response.status_code != 200:
        raise Exception("토큰 발급 실패: " + response.text)
    return response.json()["access_token"]

def send_telegram(title, post_url, category):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return
    clean_post_url = clean_url(post_url)
    emoji = CATEGORY_EMOJI.get(category, "📰")
    message = emoji + " " + title + "\n\n자세히 읽기 👉 " + clean_post_url
    try:
        requests.post(
            "https://api.telegram.org/bot" + TELEGRAM_BOT_TOKEN + "/sendMessage",
            json={"chat_id": TELEGRAM_CHAT_ID, "text": message},
            timeout=10
        )
        print("[텔레그램] 공유 성공!")
    except Exception as e:
        print("[텔레그램 오류] " + str(e))

def send_facebook(title, post_url, category):
    if not FACEBOOK_PAGE_ID or not FACEBOOK_ACCESS_TOKEN:
        return
    clean_post_url = clean_url(post_url)
    emoji = CATEGORY_EMOJI.get(category, "📰")
    message = emoji + " " + title + "\n\n자세히 읽기 👉 " + clean_post_url
    try:
        r = requests.post(
            "https://graph.facebook.com/v19.0/" + FACEBOOK_PAGE_ID + "/feed",
            data={"message": message, "link": clean_post_url, "access_token": FACEBOOK_ACCESS_TOKEN},
            timeout=10
        )
        if r.status_code == 200:
            print("[페이스북] 공유 성공!")
        else:
            print("[페이스북] 실패: " + r.text[:200])
    except Exception as e:
        print("[페이스북 오류] " + str(e))

def post_to_blogger(post_data, retry=2):
    print("\n[Blogger] 블로그 포스팅 시작...")
    category = post_data["category"]
    labels = build_labels(category)

    for attempt in range(1, retry + 2):
        try:
            access_token = get_access_token()
            body_html = body_to_html(post_data["body"], post_data)
            url = "https://www.googleapis.com/blogger/v3/blogs/" + BLOG_ID + "/posts?isDraft=false"
            headers = {"Authorization": "Bearer " + access_token, "Content-Type": "application/json"}
            payload = {
                "kind": "blogger#post",
                "title": post_data["title"],
                "content": body_html,
                "labels": labels,
                "status": "LIVE"
            }
            print("[라벨] " + ", ".join(labels))
            print("[시도 " + str(attempt) + "] " + post_data["title"])
            response = requests.post(url, headers=headers, json=payload, timeout=30)
            if response.status_code == 200:
                raw_post_url = response.json().get("url", "")
                post_url = clean_url(raw_post_url)
                print("발행 완료! (표준 URL): " + post_url)
                send_telegram(post_data["title"], post_url, category)
                send_facebook(post_data["title"], post_url, category)
                return True
            else:
                print("실패: " + response.text[:200])
                if attempt <= retry:
                    time.sleep(10)
        except Exception as e:
            print("[오류] " + str(e))
            if attempt <= retry:
                time.sleep(10)
    return False

if __name__ == "__main__":
    print("=" * 50)
    print("블로그 자동 포스팅 엔진 (다중 이미지 + 가독성 최적화 v14)")
    print("실행 시각: " + datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    print("=" * 50)

    # 일회성 유지보수: 요청 파일이 저장소에 있으면 기존 글 이미지·출처 복구만 수행하고 종료
    if os.path.exists("backfill2_request.json"):
        from backfill2 import run_backfill
        run_backfill("backfill2_request.json")
        print("[종료] 소급 복구 작업 완료")
        exit(0)

    if not GEMINI_API_KEY:
        print("[오류] GEMINI_API_KEY 없음")
        exit(1)

    try:
        post = generate_post()
        if post is None:
            print("[종료] 중복 또는 수집 실패")
            exit(0)
        post_to_blogger(post)
        print("\n모든 작업 완료!")
    except Exception as e:
        print("\n오류 발생: " + str(e))
        import traceback
        traceback.print_exc()
        exit(1)
