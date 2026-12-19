import os
import html as html_lib
import requests
import random
from datetime import datetime, timedelta
import time
import json
import re
from urllib.parse import urlparse

import publish_gate
import indexing_api

# 러너(GitHub Actions)는 기본이 UTC다. 발행 날짜·시각 계산이 한국시간으로 되게 고정한다.
import os as _os, time as _time
_os.environ.setdefault("TZ", "Asia/Seoul")
try:
    _time.tzset()
except AttributeError:
    pass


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
UNSPLASH_ACCESS_KEY = os.environ.get("UNSPLASH_ACCESS_KEY", "")
PEXELS_API_KEY = os.environ.get("PEXELS_API_KEY", "")
PIXABAY_API_KEY = os.environ.get("PIXABAY_API_KEY", "")
BLOG_ID = "8468892944117983817"
# 워크플로는 매시간 돌고, 이 시각(한국시간)이 지난 뒤 오늘 처음 도는 실행만 발행한다.
PUBLISH_TARGET = os.environ.get("BLOG2_TARGET", "11:30")
FORCE = publish_gate.force_from_env()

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

# 언론사 사진 수집·삽입 스위치 (2026-12-07 저작권·초상권 검토 반영: 기본 중단)
# True로 되돌리면 예전처럼 기사 <img>/og:image를 모읍니다. 발행에는 쓰지 않는 것이 원칙입니다.
USE_PRESS_IMAGES = False

# 기사당 삽입 이미지 최대 장수 (과도한 복제 방지 → 저작권 방어)
MAX_IMAGES_PER_POST = 2

# 무료 스톡 사진: 상업적 이용이 가능한 소스만, 글당 1~2장
MAX_STOCK_IMAGES_PER_POST = 2

# 본문 목표 분량(공백 포함, 해설 2단락 포함) — 679자 사실 요약으로 끝나던 문제(REPORT 3-4).
# 미달은 발행을 막지 않고 [경고] 로그만 남긴다.
MAIN2_MIN_CHARS = 900
MAIN2_MAX_CHARS = 1200

# 네이버 기사 본문에서 로고·아이콘·QR 등 본문과 무관한 이미지 제외
IMAGE_SKIP_TOKENS = ("logo", "/icon", "QRCODE", "type=nf", "type=m", "spacer", "blank.gif", "btn_")

# 스톡 검색어 폴백: 라벨별 '한국·일상 분위기' 영어 키워드 (사람 이름·브랜드 없이 사물·장소·분위기)
STOCK_QUERY_BY_LABEL = {
    "경제": ["Seoul business district", "finance desk documents"],
    "사회이슈": ["Seoul street daily life", "Korean city crosswalk"],
    "연예": ["concert stage lights", "microphone stage silhouette"],
    "스포츠": ["running track stadium", "gym workout equipment"],
    "IT과학": ["laptop code desk", "technology device closeup"],
    "기본": ["Seoul city skyline", "Korean traditional architecture"],
}

STOCK_LICENSE_NOTE = {
    "Unsplash": "Unsplash License",
    "Pexels": "Pexels License",
    "Pixabay": "Pixabay License",
}

# 의혹·논란 보도에서 반드시 쓰여야 하는 귀속·중립 표현
ATTRIBUTION_PHRASES = (
    "보도에 따르면", "전해졌", "보도됐", "보도된", "알려졌", "의혹이 제기",
    "라고 밝혔다", "라고 전했다", "라고 설명했다", "주장했다",
)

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


CRAWL_TIMEOUT = 15
# 2026-12-15: 기사 한 건의 타임아웃으로 그날 글이 통째로 발행되지 않은 일이 있어
# (12-15 11:31 실행 — n.news.naver.com Read timed out) 같은 주소를 몇 번 더 시도한다.
CRAWL_ATTEMPTS = 3
CRAWL_BACKOFF = (1.5, 3, 6)


def _get_article_html(article_url, headers):
    """기사 HTML 을 가져옵니다. 타임아웃·연결 오류·429 는 대기 후 다시 시도합니다."""
    for attempt in range(CRAWL_ATTEMPTS):
        wait = CRAWL_BACKOFF[min(attempt, len(CRAWL_BACKOFF) - 1)]
        if wait:
            time.sleep(wait)
        try:
            response = requests.get(article_url, headers=headers, timeout=CRAWL_TIMEOUT)
        except Exception as e:
            print("[크롤링 오류] " + str(e)[:160])
            continue
        if response.status_code == 429:
            print("[크롤링] 429 요청 제한 → 8초 후 재시도")
            time.sleep(8)
            continue
        if response.status_code != 200:
            print("[크롤링] HTTP " + str(response.status_code) + " → " + article_url)
            # 4xx 는 다시 불러도 결과가 같으므로 다음 주소로 넘긴다
            if response.status_code < 500:
                return ""
            continue
        return response.text
    print("[크롤링] 본문 확보 실패 (" + str(CRAWL_ATTEMPTS) + "회 시도): " + article_url)
    return ""


def crawl_naver_article(article_url):
    """기사 원문 본문·이미지·캡션·언론사를 크롤링합니다."""
    headers = dict(UA_HEADERS)
    headers["Referer"] = "https://news.naver.com"
    result = {"image_url": "", "images": [], "image_items": [], "image_source": "", "body": "", "publisher": "", "section": ""}
    try:
        html = _get_article_html(article_url, headers)
        if not html:
            return result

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

            # 본문 이미지: 2026-12-07 저작권 검토 이후 기본 수집 중단(USE_PRESS_IMAGES=False).
            # 기사 사진은 이용허락 없이 전재·임베드하는 구조라 수집 자체를 하지 않는다.
            if USE_PRESS_IMAGES:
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

        # 본문에 이미지가 없으면 og:image 대표 이미지 1장으로 보완 (기본 중단)
        if USE_PRESS_IMAGES and not result["images"]:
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

        if USE_PRESS_IMAGES:
            print("[크롤링] 수집된 이미지 수: " + str(len(result["images"])) + "개 / 언론사: " + (result["publisher"] or "미상"))
        else:
            print("[크롤링] 언론사 사진 수집 안 함(정책) / 언론사: " + (result["publisher"] or "미상"))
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


def call_gemini(prompt, max_tokens=8000, temperature=0.85):
    if not GEMINI_API_KEY:
        raise Exception("GEMINI_API_KEY 없음")

    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        "gemini-2.5-flash:generateContent?key=" + GEMINI_API_KEY
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"maxOutputTokens": max_tokens, "temperature": temperature, "topP": 0.95}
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

def build_fact_extraction_prompt(title, body, publisher=""):
    """1단계 프롬프트: 기사 원문에서 '사실'만 뽑아 JSON으로 정리하게 합니다."""
    return (
        "다음 뉴스 기사에서 확인된 '사실'만 뽑아 JSON으로 정리하세요. 추측·평가·배경지식은 넣지 마세요.\n"
        "기사 제목: " + (title or "") + "\n"
        "언론사: " + (publisher or "미상") + "\n"
        "기사 본문:\n" + (body or "") + "\n\n"
        "규칙:\n"
        "1. 본문에 실제로 적힌 내용만 씁니다. 본문에 없는 수치·인과관계·인물관계·평가를 만들지 마세요.\n"
        "2. 등장인물은 공인(정치인·연예인·기업인·공직자 등)과 비공인(피해자·피의자·목격자·가족·일반인)으로 나눕니다. "
        "비공인의 실명은 facts에도 쓰지 말고 'A 씨'처럼 표기하세요.\n"
        "3. 의혹·논란·수사·재판 단계의 내용이 있으면 allegations를 true로 하고, 단정 없이 적습니다.\n"
        "4. stock_query는 사진 검색용 영어 키워드 2~4단어입니다. 사람 이름·브랜드 없이 사물·장소·분위기만 씁니다.\n"
        "5. summary는 기사의 핵심을 2문장 이내로 줄인 것입니다.\n\n"
        "아래 형식의 JSON 하나만, 설명·코드블록 없이 출력하세요:\n"
        '{"facts": ["..."], "numbers": ["..."], "quotes": ["..."], '
        '"public_figures": ["..."], "private_people": ["..."], '
        '"allegations": false, "source": "...", "stock_query": "...", "summary": "..."}'
    )


def parse_facts_response(text):
    """Gemini의 사실 추출 응답을 dict로 바꿉니다. 실패하면 빈 dict."""
    raw = (text or "").strip()
    raw = re.sub(r"^```(?:json)?", "", raw).strip()
    raw = re.sub(r"```$", "", raw).strip()
    start, end = raw.find("{"), raw.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return {}
    try:
        data = json.loads(raw[start:end + 1])
    except Exception:
        return {}
    if not isinstance(data, dict):
        return {}

    def string_list(value):
        if not isinstance(value, list):
            value = [value] if value else []
        return [str(item).strip() for item in value if str(item).strip()]

    facts = string_list(data.get("facts"))
    return {
        "facts": facts,
        "numbers": string_list(data.get("numbers")),
        "quotes": string_list(data.get("quotes")),
        "public_figures": string_list(data.get("public_figures")),
        "private_people": string_list(data.get("private_people")),
        "allegations": bool(data.get("allegations")),
        "source": str(data.get("source") or "").strip(),
        "stock_query": str(data.get("stock_query") or "").strip(),
        "summary": str(data.get("summary") or "").strip(),
    }


def build_story_prompt(facts, label, publisher="", emphasize_attribution=False, length_hint=False):
    """2단계 프롬프트: 사실 목록만 보고 해설 글을 쓰게 합니다."""
    fact_lines = "\n".join("- " + fact for fact in facts.get("facts", [])) or "- (사실 목록 없음)"
    numbers = ", ".join(facts.get("numbers", [])) or "없음"
    quotes = " / ".join(facts.get("quotes", [])) or "없음"
    figures = ", ".join(facts.get("public_figures", [])) or "없음"
    private_count = len(facts.get("private_people", []))
    private_people = (str(private_count) + "명 — 이름·직업·지역 등 신상을 쓰지 말 것") if private_count else "없음"

    prompt = (
        "당신은 한국 뉴스를 쉽게 풀어 쓰는 블로그 필진입니다. 아래 '사실 목록'만 근거로 맥락과 해설을 덧붙인 글을 씁니다.\n\n"
        "[사실 목록]\n" + fact_lines + "\n\n"
        "[수치] " + numbers + "\n"
        "[인용] " + quotes + "\n"
        "[공인] " + figures + "\n"
        "[비공인] " + private_people + "\n"
        "[분류] " + (label or "뉴스") + "\n"
        "[언론사] " + (publisher or "미상") + "\n\n"
        "작성 규칙(모두 지킬 것):\n"
        "1. 사실 목록에 있는 내용만 씁니다. 목록에 없는 사실·수치·인물관계·인과관계·평가를 새로 만들지 마세요.\n"
        "2. 원문 기사의 문장이나 문단 순서를 그대로 옮기지 말고, 맥락과 의미를 설명하는 해설로 재구성하세요.\n"
        "3. 의혹·논란·수사·재판 단계의 내용은 '보도에 따르면', '~로 전해졌다', '~라는 의혹이 제기됐다'처럼 출처에 귀속해 쓰고, 범죄나 잘못을 단정하지 마세요.\n"
        "4. 공인이 아닌 사람(피해자·피의자·목격자·가족·일반인)은 실명을 쓰지 말고 'A 씨'처럼 표기하세요. 직업·지역·나이 등 신상을 추측해 특정할 수 있게 쓰지 마세요.\n"
        "5. 특정 개인이나 집단을 비방·조롱하는 표현, 단정적 비난, 감정적 호도는 쓰지 마세요.\n"
        "6. 제목도 자극적·단정적 표현 없이 중립적으로 쓰고, 비공인 실명을 넣지 마세요.\n"
        "7. 글 중간에 자연스럽게 내용이 전환되는 지점에 [IMAGE_2] 태그를 한 줄로 넣으세요. (사진이 1장이면 생략)\n"
        "8. 이모티콘, 특수기호(###, ***, [ ]), 날짜 텍스트는 쓰지 마세요.\n"
        "9. 2~3문장 단위로 단락을 나누고, 자연스러운 구어체 존댓말(~했습니다, ~입니다)을 쓰세요.\n"
        "10. 본문은 공백 포함 900~1,200자로 씁니다. 사실을 한 줄씩 나열하는 요약문으로 끝내지 말고,\n"
        "    마지막에 해설 두 단락을 반드시 넣으세요. 한 단락은 '맥락'(이 일이 나오게 된 배경과 지금까지의 흐름),\n"
        "    다른 한 단락은 '앞으로 볼 점'(무엇을 지켜봐야 하는지)입니다. 두 단락은 각각 3문장 이상으로 쓰고,\n"
        "    사실 목록에 없는 수치나 전망을 단정하지 마세요.\n\n"
    )
    if emphasize_attribution or facts.get("allegations"):
        prompt += (
            "[중요] 이 기사는 의혹·논란·수사 단계의 내용을 담고 있습니다. 모든 단정 문장을 '보도에 따르면', "
            "'~로 전해졌습니다'처럼 보도에 귀속하는 문장으로 바꾸고, 유죄나 범행을 단정하는 표현을 완전히 빼세요.\n\n"
        )
    if length_hint:
        prompt += (
            "[중요] 바로 앞 초안은 분량이 모자랐습니다. 본문을 공백 포함 1,000~1,200자로 넉넉히 쓰고, "
            "맥락과 앞으로 볼 점 두 단락을 각각 4문장 이상으로 늘리세요. "
            "분량을 채우려고 사실 목록에 없는 내용을 더하지는 마세요.\n\n"
        )
    prompt += (
        "출력 형식:\n"
        "제목: (중립적이고 내용을 담은 블로그 제목)\n"
        "---\n"
        "(본문)"
    )
    return prompt


def parse_generated_post(full_text, fallback_title=""):
    """'제목: ... --- 본문' 형식의 생성문을 제목·본문으로 나눕니다."""
    lines = (full_text or "").strip().split("\n")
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
        title = fallback_title[:40]
    if not body:
        body = (full_text or "").strip()

    title = clean_title(title)[:100]
    body = "\n".join(clean_paragraph(line) if line.strip() else "" for line in body.split("\n")).strip()
    return title, body


def has_attribution(body):
    """의혹·논란 글에 보도 귀속·중립 표현이 들어갔는지 확인합니다."""
    return any(phrase in (body or "") for phrase in ATTRIBUTION_PHRASES)


def candidate_crawl_urls(item, category):
    """후보 기사 하나에서 시도할 주소 목록(고른 기사 → 같은 이슈 다른 기사)."""
    urls = []
    if item.get("url"):
        urls.append(item["url"])
    for art in get_naver_news_with_url((item.get("title") or "")[:15], category)[:3]:
        if art.get("url") and art["url"] not in urls:
            urls.append(art["url"])
    return urls


def collect_article_data(item, category):
    """후보 기사 하나의 본문을 확보합니다. 본문을 못 얻으면 body 가 빈 dict 를 돌려줍니다."""
    article_data = {
        "image_url": "",
        "images": [],
        "image_items": [],
        "image_source": "",
        "body": "",
        "publisher": "",
        "section": "",
        "url": canonical_article_url(item.get("url", "")),
    }
    for url in candidate_crawl_urls(item, category):
        crawled = crawl_naver_article(url)
        if crawled.get("body"):
            article_data["body"] = crawled["body"]
            article_data["publisher"] = crawled["publisher"]
            article_data["section"] = crawled.get("section", "")
            article_data["url"] = canonical_article_url(url)
            break
    if not article_data["publisher"]:
        article_data["publisher"] = extract_publisher("", article_data.get("url", ""))
    return article_data


# 기사 본문을 못 얻었을 때 몇 번째 후보까지 넘겨 볼지 (12-15 실행에서 한 번에 포기해 그날 글이 없었다)
ARTICLE_CANDIDATE_LIMIT = 4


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

    # 고른 기사의 본문을 못 얻으면 같은 회차의 다른 후보로 넘어간다.
    candidates = [selected]
    for item in ranking_news:
        if len(candidates) >= ARTICLE_CANDIDATE_LIMIT:
            break
        if item.get("url") and item.get("url") not in [c.get("url") for c in candidates]:
            candidates.append(item)

    article_data = None
    for candidate in candidates:
        category = candidate.get("category") or ""
        if candidate is not selected:
            print("[대체] 본문을 못 얻어 다음 후보로 넘어갑니다: " + (candidate.get("title") or "")[:40])
        article_data = collect_article_data(candidate, category)
        if article_data["body"]:
            selected = candidate
            break

    if article_data is None or not article_data["body"]:
        # 기사 본문 없이 제목만으로 글을 쓰면 얇은 콘텐츠가 되므로 발행하지 않는다
        print("[경고] 기사 본문을 가져오지 못해 발행을 건너뜁니다 (후보 " + str(len(candidates)) + "건 모두 실패)")
        return None

    hot_title = selected["title"]
    hot_url = selected.get("url", "")
    print("\n[선택된 이슈] " + hot_title + " (" + (category or "섹션 미상") + ")")

    # 라벨은 고정값이 아니라 실제 기사에 붙은 언론사 섹션을 따른다 (→ 라벨 고정 문제 해결)
    label = category_label(article_data.get("section", "")) or category or "뉴스"
    publisher = article_data.get("publisher", "")
    print("[분류] 언론사 섹션: " + (article_data.get("section") or "미상") + " → 라벨: " + label)

    # 2단계: 기사에서 사실만 추출 (원문에 없는 내용을 섞지 않기 위한 기준)
    print("[AI] 기사에서 사실만 추출 중...")
    facts = parse_facts_response(call_gemini(
        build_fact_extraction_prompt(hot_title, article_data["body"], publisher),
        max_tokens=4000,
        temperature=0.2,
    ))
    if not facts or not facts.get("facts"):
        print("[경고] 사실 추출에 실패해 발행을 건너뜁니다 (근거 없는 글 방지)")
        return None
    print("[AI] 사실 " + str(len(facts["facts"])) + "건 / 의혹·논란: " + ("예" if facts.get("allegations") else "아니오"))

    # 3단계: 사실 목록만 보고 해설로 재구성
    print("[AI] 해설 글 작성 중...")
    title, body = parse_generated_post(
        call_gemini(build_story_prompt(facts, label, publisher), max_tokens=8000),
        hot_title,
    )

    # 의혹·논란 글은 보도 귀속 표현이 없으면 한 번 더 생성한다
    if facts.get("allegations") and not has_attribution(title + " " + body):
        print("[안전] 보도 귀속 표현이 없어 한 번 더 생성합니다")
        title, body = parse_generated_post(
            call_gemini(build_story_prompt(facts, label, publisher, emphasize_attribution=True), max_tokens=8000),
            hot_title,
        )
        if not has_attribution(title + " " + body):
            print("[경고] 보도 귀속 표현이 여전히 확인되지 않았습니다 (검수 권장)")

    if is_duplicate(title) or is_duplicate_article(title, article_data.get("url", hot_url), load_published_history()):
        print("[중복] 발행 건너뜀: " + title)
        return None

    # 최소 분량(900자)에 못 미치면 한 번 다시 쓴다. 12-15 점검에서 최근 5편 중 3편이 900자 미만이었다.
    if len(body) < MAIN2_MIN_CHARS:
        print("[재작성] 본문이 " + str(len(body)) + "자 — 목표 " + str(MAIN2_MIN_CHARS) + "자 이상으로 다시 씁니다")
        retry_title, retry_body = parse_generated_post(
            call_gemini(
                build_story_prompt(facts, label, publisher,
                                   emphasize_attribution=bool(facts.get("allegations")),
                                   length_hint=True),
                max_tokens=8000,
            ),
            hot_title,
        )
        if len(retry_body) > len(body) and not is_duplicate(retry_title):
            title, body = retry_title, retry_body
            print("[재작성] " + str(len(body)) + "자로 다시 썼습니다")

    save_used_title(title)
    print("[완료] 제목: " + title)
    print("[완료] 글자수: " + str(len(body)) + "자")
    # 최소 분량(900~1,200자) 미달은 발행을 막지 않고 로그로만 남긴다(REPORT 3-4).
    if len(body) < MAIN2_MIN_CHARS:
        print("[경고] 본문이 " + str(len(body)) + "자입니다 — 목표 " + str(MAIN2_MIN_CHARS)
              + "~" + str(MAIN2_MAX_CHARS) + "자(해설 2단락 포함)")

    # 4단계: 상업적 이용 가능 무료 스톡 사진 1~2장 (실패하면 본문에 자체 제작 요약 카드만)
    queries = stock_query_chain(label, facts.get("stock_query", ""))
    print("[스톡] 검색어 후보: " + " / ".join(queries))
    stock_items = pick_stock_images(queries)
    if stock_items:
        print("[스톡] " + str(len(stock_items)) + "장 사용: " + ", ".join(item["credit"] for item in stock_items))
    else:
        print("[스톡] 사진을 가져오지 못해 자체 제작 요약 카드로 대체합니다")

    return {
        "title": title,
        "body": body,
        "category": label,
        "stock_image_items": stock_items,
        "article_publisher": publisher,
        "article_url": article_data.get("url", "") or canonical_article_url(hot_url),
    }


# ---------------------------------------------------------------------------
# 무료 스톡 사진 (상업적 이용 가능 소스만) — 언론사 사진을 대신한다
# ---------------------------------------------------------------------------
def _make_stock_item(source, url, author, author_url, page_url, alt):
    """스톡 사진 1장의 표시·출처 정보를 만듭니다."""
    author = (author or "").strip()
    return {
        "url": url or "",
        "author": author,
        "author_url": author_url or "",
        "source": source,
        "source_url": page_url or "",
        "license": STOCK_LICENSE_NOTE.get(source, ""),
        "credit": "Photo by " + (author or "Unknown") + " on " + source,
        "alt": (alt or "").strip(),
    }


def _fetch_unsplash(query, count=MAX_STOCK_IMAGES_PER_POST, timeout=15):
    if not UNSPLASH_ACCESS_KEY:
        return []
    try:
        response = requests.get(
            "https://api.unsplash.com/search/photos",
            params={
                "query": query,
                "per_page": count,
                "orientation": "landscape",
                "content_filter": "high",
                "client_id": UNSPLASH_ACCESS_KEY,
            },
            timeout=timeout,
        )
        if response.status_code != 200:
            print("[스톡] Unsplash HTTP " + str(response.status_code))
            return []
        items = []
        for photo in response.json().get("results", []) or []:
            urls = photo.get("urls") or {}
            user = photo.get("user") or {}
            items.append(_make_stock_item(
                "Unsplash",
                urls.get("regular") or urls.get("small"),
                user.get("name", ""),
                (user.get("links") or {}).get("html", ""),
                (photo.get("links") or {}).get("html", ""),
                photo.get("alt_description") or "",
            ))
        return [item for item in items if item["url"]]
    except Exception as e:
        print("[스톡] Unsplash 오류: " + str(e)[:120])
        return []


def _fetch_pexels(query, count=MAX_STOCK_IMAGES_PER_POST, timeout=15):
    if not PEXELS_API_KEY:
        return []
    try:
        response = requests.get(
            "https://api.pexels.com/v1/search",
            headers={"Authorization": PEXELS_API_KEY},
            params={"query": query, "per_page": count, "orientation": "landscape"},
            timeout=timeout,
        )
        if response.status_code != 200:
            print("[스톡] Pexels HTTP " + str(response.status_code))
            return []
        items = []
        for photo in response.json().get("photos", []) or []:
            sizes = photo.get("src") or {}
            items.append(_make_stock_item(
                "Pexels",
                sizes.get("large") or sizes.get("original"),
                photo.get("photographer", ""),
                photo.get("photographer_url", ""),
                photo.get("url", ""),
                photo.get("alt") or "",
            ))
        return [item for item in items if item["url"]]
    except Exception as e:
        print("[스톡] Pexels 오류: " + str(e)[:120])
        return []


def _fetch_pixabay(query, count=MAX_STOCK_IMAGES_PER_POST, timeout=15):
    if not PIXABAY_API_KEY:
        return []
    try:
        response = requests.get(
            "https://pixabay.com/api/",
            params={
                "key": PIXABAY_API_KEY,
                "q": query,
                "image_type": "photo",
                "orientation": "horizontal",
                "per_page": max(3, count),
                "safesearch": "true",
            },
            timeout=timeout,
        )
        if response.status_code != 200:
            print("[스톡] Pixabay HTTP " + str(response.status_code))
            return []
        items = []
        for hit in response.json().get("hits", []) or []:
            items.append(_make_stock_item(
                "Pixabay",
                hit.get("largeImageURL") or hit.get("webformatURL"),
                hit.get("user", ""),
                "https://pixabay.com/users/" + str(hit.get("user", "")) + "-" + str(hit.get("user_id", "")) if hit.get("user_id") else "",
                hit.get("pageURL", ""),
                hit.get("tags") or "",
            ))
        return [item for item in items if item["url"]]
    except Exception as e:
        print("[스톡] Pixabay 오류: " + str(e)[:120])
        return []


def search_stock_images(query, count=MAX_STOCK_IMAGES_PER_POST, timeout=15):
    """무료 스톡(Unsplash → Pexels → Pixabay)에서 상업적 이용 가능한 사진을 찾습니다."""
    query = (query or "").strip()
    if not query:
        return []
    for name, fetcher in (("Unsplash", _fetch_unsplash), ("Pexels", _fetch_pexels), ("Pixabay", _fetch_pixabay)):
        images = fetcher(query, count, timeout=timeout)
        if images:
            print("[스톡] " + name + " '" + query + "' " + str(len(images)) + "장")
            return images
    return []


def stock_query_chain(label, ai_query=""):
    """AI가 제안한 검색어 → 라벨별 폴백 → 기본 폴백 순서로 스톡 검색어를 만듭니다."""
    chain = []
    ai_query = (ai_query or "").strip()
    if ai_query:
        chain.append(ai_query)
    for query in STOCK_QUERY_BY_LABEL.get((label or "").strip(), []):
        if query not in chain:
            chain.append(query)
    for query in STOCK_QUERY_BY_LABEL["기본"]:
        if query not in chain:
            chain.append(query)
    return chain


def pick_stock_images(queries, count=MAX_STOCK_IMAGES_PER_POST, timeout=15):
    """검색어 후보를 차례대로 시도해 중복 없는 스톡 사진 1~2장을 고릅니다."""
    used = set(load_used_images())
    found = []
    for query in queries or []:
        if len(found) >= count:
            break
        for item in search_stock_images(query, count, timeout=timeout):
            if len(found) >= count:
                break
            base = item["url"].split("?")[0]
            if item["url"] in used or base in used:
                continue
            found.append(item)
            used.add(item["url"])
            used.add(base)
    for item in found:
        save_used_image(item["url"])
        save_used_image(item["url"].split("?")[0])
    return found


def korean_stock_alt(issue_title, image_item=None):
    """스톡 사진 alt 를 한국어 글로 만든다.

    2026-12-19 점검: Unsplash·Pexels 의 alt_description 은 영어라
    (예: "hospital bed near couch") 한국어 검색과 화면읽기 프로그램에
    도움이 되지 않았다. 글 제목으로 한국어 alt 를 만들고, 제목이 없을 때만
    원래 설명을 그대로 쓴다.
    """
    title = re.sub(r"\s+", " ", (issue_title or "")).strip()
    if title:
        alt = title + " 관련 사진"
    else:
        alt = ((image_item or {}).get("alt") or "").strip()
    alt = alt.replace('"', "'")
    if len(alt) > 90:
        alt = alt[:87].rstrip() + "..."
    return alt


def make_stock_image_html(image_item, issue_title):
    """스톡 사진 1장을 정확한 출처·라이선스 캡션이 붙은 figure로 감쌉니다."""
    if not image_item:
        return ""
    image_url = image_item.get("url", "")
    if not image_url:
        return ""
    credit = image_item.get("credit") or ("Photo by Unknown on " + image_item.get("source", "Stock"))
    page_url = image_item.get("source_url", "")
    license_name = image_item.get("license", "")
    alt_text = html_lib.escape(korean_stock_alt(issue_title, image_item), quote=True)

    html = '<figure style="margin:28px 0;text-align:center;">'
    html += '<img src="' + html_lib.escape(image_url, quote=True) + '" alt="' + alt_text + '" loading="lazy" style="max-width:100%;height:auto;border-radius:8px;"/>'
    html += '<figcaption style="font-size:12px;color:#888;line-height:1.7;margin-top:8px;">'
    if page_url:
        html += '<a href="' + html_lib.escape(page_url, quote=True) + '" target="_blank" rel="noopener nofollow" style="color:#888;">' + html_lib.escape(credit) + '</a>'
    else:
        html += html_lib.escape(credit)
    if license_name:
        html += ' · ' + html_lib.escape(license_name) + ' (상업적 이용 가능)'
    html += '<br/>이미지는 주제를 설명하기 위한 무료 스톡 사진입니다.'
    html += '</figcaption></figure>\n'
    return html


def make_summary_card_html(title, label="", publisher=""):
    """스톡 사진을 못 가져왔을 때 쓰는 자체 제작 요약 카드(HTML/CSS).

    사진 파일을 새로 호스팅할 곳이 없어도 100% 합법으로 들어가는 시각 요소다.
    """
    chip = html_lib.escape((label or "오늘의 이슈").strip())
    safe_title = html_lib.escape((title or "").strip()[:120])
    publisher_text = html_lib.escape((publisher or "").strip())
    html = '<figure style="margin:28px 0;">'
    html += '<div style="background:linear-gradient(135deg,#1f2a44 0%,#33456b 100%);border-radius:14px;padding:34px 28px;text-align:left;">'
    html += '<div style="display:inline-block;background:rgba(255,255,255,0.16);color:#fff;font-size:12px;letter-spacing:1px;border-radius:999px;padding:5px 12px;">' + chip + '</div>'
    html += '<p style="color:#fff;font-size:24px;font-weight:700;line-height:1.45;margin:16px 0 0;word-break:keep-all;">' + safe_title + '</p>'
    html += '<p style="color:rgba(255,255,255,0.72);font-size:13px;margin:18px 0 0;">' + TODAY + ((" · " + publisher_text) if publisher_text else "") + '</p>'
    html += '</div>'
    html += '<figcaption style="font-size:12px;color:#888;line-height:1.7;margin-top:8px;text-align:center;">자체 제작 요약 카드 — 인사플레이어</figcaption>'
    html += '</figure>\n'
    return html


def make_last_paragraph_html(publisher, article_url, image_note=""):
    """글 하단의 참고 기사·작성 방식·이미지 출처 안내 블록."""
    html = '<div style="font-size:12px;color:#888;line-height:1.8;margin-top:40px;border-top:1px solid #eee;padding-top:14px;">'
    if article_url:
        link_text = (publisher + " 원문 기사") if publisher else "원문 기사"
        html += '<p style="margin:0 0 8px;">참고 기사: <a href="' + html_lib.escape(article_url, quote=True) + '" target="_blank" rel="noopener nofollow" style="color:#888;">' + html_lib.escape(link_text) + '</a></p>'
    source_text = (publisher + "의 보도") if publisher else "보도"
    html += '<p style="margin:0 0 8px;">이 글은 ' + TODAY + ' ' + html_lib.escape(source_text) + '를 참고해, 공개된 사실을 바탕으로 맥락과 해설을 덧붙여 새로 쓴 글입니다. 보도에 없는 내용은 더하지 않았습니다.</p>'
    if image_note:
        html += '<p style="margin:0 0 8px;">' + html_lib.escape(image_note) + '</p>'
    html += '<p style="margin:0;">내용에 사실과 다른 부분이 있으면 댓글로 알려 주세요. 확인 후 바로잡겠습니다.</p>'
    html += '</div>'
    return html


def body_to_html(body, post_data):
    image_items = post_data.get("stock_image_items") or []
    article_publisher = post_data.get("article_publisher", "")
    article_url = post_data.get("article_url", "")
    issue_title = post_data["title"]
    label = post_data.get("category", "")

    html = ""

    # 실행 간 중복 방지용 원문 기사 마커 (화면에는 보이지 않음)
    if article_url:
        html += "<!-- source-url: " + article_url.replace("--", "-") + " -->\n"

    # 1번째 스톡 사진 (상단 배치). 사진이 없으면 자체 제작 요약 카드로 대신한다.
    if image_items:
        html += make_stock_image_html(image_items[0], issue_title)
    else:
        html += make_summary_card_html(issue_title, label, article_publisher)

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
                    html += make_stock_image_html(image_items[1], issue_title)
                continue
            if token == "[IMAGE_3]":
                if len(image_items) > 2:
                    html += make_stock_image_html(image_items[2], issue_title)
                continue
            html += f'<p style="line-height:1.85;font-size:16px;color:#222;margin:18px 0;word-break:keep-all;">{html_lib.escape(token)}</p>\n'

    # 하단 참고 기사·작성 방식·이미지 출처 안내
    if image_items:
        sources = []
        for item in image_items:
            name = item.get("source", "")
            if name and name not in sources:
                sources.append(name)
        image_note = "사진: " + "·".join(sources) + " 무료 스톡 이미지(상업적 이용 가능). 사진별 출처와 라이선스는 각 사진 캡션에 표기했습니다."
    else:
        image_note = "이미지: 자체 제작 요약 카드."
    html += make_last_paragraph_html(article_publisher, article_url, image_note)

    return html


def get_recent_posts_by_label(label, limit=2, exclude_title="", access_token=None):
    """같은 라벨의 최근 글(내부 링크용). 실패하면 빈 목록을 돌려준다.

    2026-12-19 점검: 블로그 2번 글 본문에는 내부 링크가 하나도 없었다(블로그 1번은
    2026-12-15 같은 라벨 최근 글 2개를 붙인다). 크롤러가 같은 주제의 다른 글로
    이어 들어오게, 같은 라벨의 최근 글을 본문 끝에 연결한다.
    """
    label = (label or "").strip()
    if not label:
        return []
    if access_token is None:
        if not (GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET and GOOGLE_REFRESH_TOKEN):
            return []
        try:
            access_token = get_access_token()
        except Exception as e:
            print("[Internal] Label lookup skipped: " + str(e))
            return []
    try:
        response = requests.get(
            "https://www.googleapis.com/blogger/v3/blogs/" + BLOG_ID + "/posts",
            headers={"Authorization": "Bearer " + access_token},
            params={
                "labels": label,
                "maxResults": limit + 3,
                "status": "live",
                "fields": "items(title,url)",
            },
            timeout=20,
        )
    except Exception as e:
        print("[Internal] Label lookup failed: " + str(e))
        return []
    if response.status_code != 200:
        print("[Internal] Label lookup failed: HTTP " + str(response.status_code))
        return []
    posts = []
    for item in response.json().get("items", []):
        post_title = (item.get("title") or "").strip()
        post_url = (item.get("url") or "").strip()
        if not post_title or not post_url or post_title == exclude_title:
            continue
        if any(post_url == kept["url"] for kept in posts):
            continue
        posts.append({"title": post_title, "url": post_url})
        if len(posts) >= limit:
            break
    return posts


def related_posts_html(posts, label=""):
    """같은 주제 글 더 보기 상자(내부 링크). 연결할 글이 없으면 빈 문자열."""
    posts = list(posts or [])
    if not posts:
        return ""
    heading = "📎 " + (html_lib.escape(label) + " " if label else "") + "다른 기사도 보세요"
    html = ('<div style="background:#f7f9ff;border:1px solid #dde3f0;border-radius:12px;'
            'padding:18px 22px;margin:32px 0;">'
            '<p style="margin:0 0 10px 0;font-size:15px;font-weight:700;color:#1565c0;">'
            + heading + "</p>")
    for post in posts:
        html += ('<p style="margin:6px 0;font-size:15px;line-height:1.7;">'
                 '<a href="' + html_lib.escape(post["url"], quote=True) + '" '
                 'style="color:#1a1a2e;text-decoration:none;">'
                 '• ' + html_lib.escape(post["title"]) + "</a></p>")
    html += "</div>\n"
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
            # 같은 라벨의 최근 글 2개를 본문 끝에 연결한다(내부 링크 — 검색 크롤러·체류시간).
            related = get_recent_posts_by_label(labels[0] if labels else "",
                                                exclude_title=post_data["title"],
                                                access_token=access_token)
            if related:
                body_html += related_posts_html(related, labels[0] if labels else "")
                print("[Internal] 같은 라벨 글 " + str(len(related)) + "개 연결")
            url = "https://www.googleapis.com/blogger/v3/blogs/" + BLOG_ID + "/posts?isDraft=false"
            headers = {"Authorization": "Bearer " + access_token, "Content-Type": "application/json"}
            payload = {
                "kind": "blogger#post",
                "title": post_data["title"],
                "content": body_html,
                "labels": labels,
                "status": "LIVE",
                # 발행 시각을 한국시간으로 명시한다(API 기본값은 러너 UTC 기준 — 날짜가 하루 전으로 보였다).
                "published": publish_gate.now_kst().isoformat(timespec="seconds"),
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
                # 블로그 2번은 그동안 색인을 한 번도 알리지 않았다(2026-12-15 점검).
                indexing_api.request_google_indexing(post_url, tag="blog2")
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


def get_blogger_last_published(access_token=None):
    """가장 최근에 발행한 글의 발행 시각(aware datetime). 없거나 실패면 None."""
    if access_token is None:
        if not (GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET and GOOGLE_REFRESH_TOKEN):
            print("[게이트] Google OAuth 환경변수가 없어 발행 시각 조회를 건너뜀니다")
            return None
        try:
            access_token = get_access_token()
        except Exception as e:
            print("[게이트] 발행 시각 조회 건너뜀: " + str(e))
            return None
    url = "https://www.googleapis.com/blogger/v3/blogs/" + BLOG_ID + "/posts"
    try:
        response = requests.get(
            url,
            headers={"Authorization": "Bearer " + access_token},
            params={
                "maxResults": 1,
                "status": "live",
                "orderBy": "published",
                "fields": "items(published,title)",
            },
            timeout=20,
        )
    except Exception as e:
        print("[게이트] 발행 시각 조회 실패: " + str(e))
        return None
    if response.status_code != 200:
        print("[게이트] 발행 시각 조회 실패: HTTP " + str(response.status_code))
        return None
    items = response.json().get("items") or []
    if not items:
        return None
    published = publish_gate.parse_iso_datetime(items[0].get("published", ""))
    if published is None:
        print("[게이트] 발행 시각을 읽지 못함: " + str(items[0].get("published")))
    return published


def published_today_kst(now=None, last_published=None):
    """오늘(한국시간) 이미 글이 올라갔는가. 확인할 수 없으면 None.

    None 이면 게이트는 발행하지 않고 다음 정시 실행에서 다시 확인한다.
    """
    last = last_published if last_published is not None else get_blogger_last_published()
    if last is None:
        print("[게이트] 최근 발행 시각을 확인하지 못했습니다 - 이번 실행은 발행하지 않고 다음 실행에서 다시 확인합니다")
        return None
    today = publish_gate.now_kst(now).date()
    return publish_gate.date_kst(last) == today


def should_publish_now(now=None, force=None, scheduled=None, published_today=None,
                       last_published=None):
    """발행 게이트 판정(11:30 KST 이후 하루 한 번). 테스트에서 시각·발행 여부를 넣을 수 있다."""
    if force is None:
        force = FORCE
    if scheduled is None:
        scheduled = publish_gate.is_scheduled_run()
    if published_today is None:
        # 시각 게이트에서 걸러지면 Blogger 조회를 하지 않도록 미룬다.
        published_today = lambda: published_today_kst(now, last_published)  # noqa: E731
    return publish_gate.apply_gate(
        PUBLISH_TARGET,
        now=now,
        published_today=published_today,
        force=force,
        scheduled=scheduled,
        label="블로그2",
    )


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

    # 워크플로는 매시간 돌고, 11:30 KST 이후 오늘 처음 도는 실행만 발행한다.
    if not should_publish_now():
        print("[게이트] 이번 실행은 발행하지 않습니다 - 다음 실행에서 확인합니다")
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
