"""Blog post -> 8-second Korean quote Reel (1080x1920, no narration).

Pipeline
    latest post of a Blogger feed (default: blog 1, curiousmantor)
      -> one short Korean quote / motivation line (LLM when a key is configured,
         or --script), 1-2 lines, 20-35 characters, no hashtags in the line
      -> one moody real sports photo from free stock
         (Pexels -> Unsplash -> Pixabay -> Wikimedia Commons), or two photos
         cross-faded at the middle for a 2-shot cut
      -> FFmpeg: 8s vertical 9:16 at 30 fps, slow Ken Burns zoom,
         dark gradient + vignette, clean bold Korean typography
      -> BGM only (assets/umsports_bgm.mp3): fade in at the head, fade out at
         the tail, no AI voice at all
      -> caption/description that finish the answer the 8 seconds cannot say:
         🎯 핵심 답 / 🏃 자세·동작 이름 / 💪 관련 근육·부위, then the quote and tags
      -> optional YouTube upload (private by default) and Instagram Reels

글자는 저장소에 동봉한 assets/fonts/Pretendard-ExtraBold.otf(SIL OFL, OFL.txt 참고)로
PIL에서 직접 그려 투명 PNG로 얹는다(폰트 설치에 기대지 않고 로컬·Actions 결과가 같다).

The video is deliberately silent except for the music: the pictures and the
type carry it. Nothing here changes the Blogger publishing path in
main.py/main2.py: this module only reads the public blog feed and, when asked,
uploads a video.

Usage
    python3 make_short.py --out downloads/short.mp4                 # LLM quote
    python3 make_short.py --script script.json --out short.mp4      # fixed quote
    python3 make_short.py --dry-run                                 # print the quote + caption
    python3 make_short.py --upload --privacy private --out short.mp4
    python3 make_short.py --upload --force            # 이미 올린 글도 다시 만들기
    python3 make_short.py --upload --reels --out short.mp4   # 유튜브 + 인스타 릴스

같은 글을 두 번 올리지 않는다: --state-file(기본 assets/last_short_url.txt)에 기록된
글 URL과 최신 글이 같으면 영상 생성·업로드를 건너뛰고 `[Skip] Already uploaded for ...`
를 출력한 뒤 exit 0으로 끝난다. 업로드에 성공한 새 글의 URL을 그 파일에 기록한다.
(워크플로는 기록이 바뀌면 그 파일을 자동 커밋·푸시한다.)

Environment (all optional)
    GEMINI_API_KEY / ANTHROPIC_API_KEY / GROQ_API_KEY   quote generation
    UNSPLASH_ACCESS_KEY / PEXELS_API_KEY / PIXABAY_API_KEY  stock photos
    YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN     upload (YouTube)
    IG_UMSPORTS_USER_ID / IG_UMSPORTS_ACCESS_TOKEN        --reels upload
        유엠스포츠 인스타(@umsportskorea) IG 비즈니스 계정 id와 UM Sports 페이지 액세스 토큰.
        블로그 1번용 INSTAGRAM_ACCOUNT_ID / FACEBOOK_ACCESS_TOKEN과 섞이지 않는 별도 이름이다.
    IG_GRAPH_VERSION (default v23.0)                        Graph API 버전
    SHORTS_SECONDS (default 8)        영상 길이(초)
    SHORTS_BGM (default assets/umsports_bgm.mp3), SHORTS_BGM_VOLUME (default 0.90)
    SHORTS_STATE_FILE (default assets/last_short_url.txt)   already-uploaded post URL
"""

import argparse
import html as html_lib
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse

import requests

DEFAULT_FEED = "https://curiousmantor.blogspot.com/feeds/posts/default"
DEFAULT_BGM = os.environ.get("SHORTS_BGM", "assets/umsports_bgm.mp3")
DEFAULT_STATE_FILE = os.environ.get("SHORTS_STATE_FILE", "assets/last_short_url.txt")
DEFAULT_BGM_VOLUME = float(os.environ.get("SHORTS_BGM_VOLUME", "0.90"))
DURATION = float(os.environ.get("SHORTS_SECONDS", "8"))
WIDTH, HEIGHT, FPS = 1080, 1920, 30
BRAND_HANDLE = "@umsportskorea"
BGM_FADE_IN = 1.0        # seconds: the bed rises under the first cut
BGM_FADE_OUT = 2.0       # seconds: and settles at the tail
XFADE = 0.6              # cross-fade between two photos (8s -> 4.3s each)
DEFAULT_PHOTOS = 1     # 한 장이 기본. --photos 2 면 4초씩 두 장을 크로스페이드.
MAX_QUOTE_CHARS = 40     # hard cap; the prompt asks for 20-35
MAX_LINE_CHARS = 16      # one on-screen line, so a 30-char quote is two lines
QUOTE_CENTER_Y = 0.715   # vertical centre of the quote block (fraction of height)
SUB_Y = 0.808            # small sub line, right under the quote
BRAND_Y = 0.860          # @umsportskorea mark, above the Reels UI
MAX_QUOTE_WIDTH = 940    # usable width between the 70px side margins
MIN_FONT_SIZE, MAX_FONT_SIZE = 54, 96
# 저장소에 Pretendard ExtraBold(OFL)를 함께 두어 로컬·GitHub Actions가 같은 글자를 쓴다.
FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "fonts")
FONT_FILE_HINTS = (
    os.path.join(FONT_DIR, "Pretendard-ExtraBold.otf"),
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.otf",
)
# Wikimedia asks for a contact in the User-Agent; without it the API answers 403.
UA = {"User-Agent": "UMSports-Shorts/1.0 "
                    "(https://github.com/raygoldpower/daily-blog-automation; "
                    "min85power@gmail.com)"}
YOUTUBE_UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos"
TRANSIENT_STATUS = (429, 500, 502, 503, 504)
GEMINI_TEXT_MODELS = tuple(m for m in (
    os.environ.get("GEMINI_MODEL") or "gemini-2.5-flash",
    "gemini-flash-latest",
    "gemini-2.5-flash-lite",
    "gemini-2.0-flash",
) if m)

STOCK_QUERY_STOPWORDS = frozenset(
    "a an the of at in on with and or to for from by off over under into "
    "photo image stock picture shot".split())
# 문구 생성이 없을 때(키 없음/실패)에도 쓸 수 있는 기본 사진 검색어: 어둡고 동작이 보이는 실사.
DEFAULT_PHOTO_QUERIES = (
    "runner starting blocks track",
    "athlete training dark gym",
    "boxer training gym",
)
FALLBACK_PHOTO_QUERIES = (
    "runner road morning",
    "fitness training gym",
    "athlete stretching training",
)


# ---------------------------------------------------------------------------
# Blog post
# ---------------------------------------------------------------------------
def fetch_posts(feed_url=DEFAULT_FEED, count=5, timeout=30):
    """Return the newest posts of a public Blogger feed."""
    response = requests.get(
        feed_url, params={"alt": "json", "max-results": count}, headers=UA, timeout=timeout
    )
    response.raise_for_status()
    entries = response.json()["feed"].get("entry", [])
    posts = []
    for entry in entries:
        alternate = [link["href"] for link in entry.get("link", [])
                     if link.get("rel") == "alternate"]
        posts.append({
            "title": entry["title"]["$t"],
            "url": alternate[0] if alternate else "",
            "published": entry["published"]["$t"],
            "html": entry.get("content", {}).get("$t", ""),
        })
    return posts


def strip_html(html):
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html or "", flags=re.S | re.I)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"</(p|div|h[1-6]|li|tr)>", "\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html_lib.unescape(text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text)
    return text.strip()


def post_text(post, limit=6000):
    return strip_html(post.get("html", ""))[:limit]


# ---------------------------------------------------------------------------
# Stock photos (Pexels -> Unsplash -> Pixabay -> Wikimedia Commons)
# ---------------------------------------------------------------------------
def _short_error(exc, limit=160):
    return re.sub(r"\s+", " ", str(exc))[:limit]


def _source_of(url):
    host = urllib.parse.urlparse(url).netloc.lower()
    if "unsplash" in host:
        return "Unsplash"
    if "pexels" in host:
        return "Pexels"
    if "pixabay" in host:
        return "Pixabay"
    if "wikimedia" in host or "wikipedia" in host:
        return "Wikimedia Commons"
    return host


def stock_credit(source, author=""):
    """\"사진: Pexels / 작성자\" — 작성자 이름이 없으면 출처만 적는다."""
    source = (source or "").strip()
    author = re.sub(r"\s+", " ", str(author or "")).strip()
    if not source:
        return ""
    return "사진: " + source + (" / " + author if author else "")


def _pexels_portrait(query, count, timeout=15):
    key = os.environ.get("PEXELS_API_KEY")
    if not key:
        return []
    try:
        response = requests.get(
            "https://api.pexels.com/v1/search",
            headers={"Authorization": key},
            params={"query": query, "per_page": count, "orientation": "portrait"},
            timeout=timeout,
        )
        if response.status_code != 200:
            return []
        found = []
        for photo in response.json().get("photos", []) or []:
            sizes = photo.get("src") or {}
            found.append({
                "url": sizes.get("portrait") or sizes.get("large") or sizes.get("original"),
                "credit": stock_credit("Pexels", photo.get("photographer")),
                "alt": photo.get("alt") or query,
                "fit": "cover",
            })
        return found
    except Exception as exc:
        print("[Stock] Pexels " + _short_error(exc))
        return []


def _unsplash_portrait(query, count, timeout=15):
    key = os.environ.get("UNSPLASH_ACCESS_KEY")
    if not key:
        return []
    try:
        response = requests.get(
            "https://api.unsplash.com/search/photos",
            params={"query": query, "per_page": count, "orientation": "portrait",
                    "client_id": key},
            timeout=timeout,
        )
        if response.status_code != 200:
            return []
        found = []
        for photo in response.json().get("results", []) or []:
            found.append({
                "url": photo["urls"]["regular"],
                "credit": stock_credit("Unsplash", (photo.get("user") or {}).get("name")),
                "alt": photo.get("alt_description") or query,
                "fit": "cover",
            })
        return found
    except Exception as exc:
        print("[Stock] Unsplash " + _short_error(exc))
        return []


def _pixabay_portrait(query, count, timeout=15):
    key = os.environ.get("PIXABAY_API_KEY")
    if not key:
        return []
    try:
        response = requests.get(
            "https://pixabay.com/api/",
            params={"key": key, "q": query, "image_type": "photo",
                    "orientation": "vertical", "per_page": count, "safesearch": "true"},
            timeout=timeout,
        )
        if response.status_code != 200:
            return []
        found = []
        for hit in response.json().get("hits", []) or []:
            found.append({
                "url": hit.get("largeImageURL") or hit["webformatURL"],
                "credit": stock_credit("Pixabay", hit.get("user")),
                "alt": hit.get("tags") or query,
                "fit": "cover",
            })
        return found
    except Exception as exc:
        print("[Stock] Pixabay " + _short_error(exc))
        return []


def search_commons(query, count=6, timeout=25):
    """Keyless fallback: Wikimedia Commons photos under a free licence.

    Wikimedia's originals are often wider than tall, so portrait photos are
    listed first: a 9:16 frame crops much less from them.
    """
    try:
        response = requests.get(
            "https://commons.wikimedia.org/w/api.php",
            params={
                "action": "query", "format": "json", "generator": "search",
                "gsrsearch": str(query or "").strip() + " filetype:bitmap",
                "gsrnamespace": 6, "gsrlimit": max(count * 3, 12),
                "prop": "imageinfo", "iiprop": "url|size|extmetadata",
                "iiurlwidth": 2400,
            },
            headers=UA, timeout=timeout,
        )
        pages = (response.json().get("query") or {}).get("pages", {}) or {}
    except Exception as exc:
        print("[Commons] " + _short_error(exc))
        return []
    found = []
    for page in pages.values():
        info = (page.get("imageinfo") or [{}])[0]
        meta = info.get("extmetadata", {})
        licence = meta.get("LicenseShortName", {}).get("value", "")
        tokens = re.split(r"[\s\-]+", licence.upper())
        if not licence or "NC" in tokens or "ND" in tokens:
            continue
        width, height = info.get("width", 0), info.get("height", 0)
        if width < 1200 or height < 900:
            continue
        if str(page.get("title", "")).lower().endswith(
                (".pdf", ".djvu", ".svg", ".tif", ".tiff", ".webm", ".ogv", ".gif")):
            continue
        artist = re.sub(r"<[^>]+>", "", meta.get("Artist", {}).get("value", "")).strip()
        artist = re.sub(r"\s+", " ", artist)[:40]
        credit = stock_credit("Wikimedia Commons", artist)
        if licence:
            credit += " (" + licence + ")"
        found.append({
            "url": info.get("thumburl") or info.get("url"),
            "credit": credit,
            "alt": page.get("title", ""),
            "fit": "cover",
            "tall": height >= width,
        })
    found.sort(key=lambda image: not image.get("tall"))
    return found[:count]


def search_stock_photos(query, count=4, timeout=15):
    """무료 스톡에서 세로 사진 후보를 찾는다(키가 없으면 Commons로 내려간다)."""
    query = str(query or "").strip()
    if not query:
        return []
    for name, fetcher in (("Pexels", _pexels_portrait),
                          ("Unsplash", _unsplash_portrait),
                          ("Pixabay", _pixabay_portrait)):
        images = fetcher(query, count, timeout=timeout)
        if images:
            print("[Stock] %s '%s' %d장" % (name, query, len(images)))
            return images
    images = search_commons(query, count, timeout=max(timeout + 10, 25))
    if images:
        print("[Stock] Commons '%s' %d장" % (query, len(images)))
        return images
    print("[Stock] '%s' 사진 없음" % query)
    return []


def normalize_stock_query(query, max_words=4):
    """검색어를 2~4단어의 짧은 동작 키워드로 다듬는다(문장형·추상어 방지)."""
    text = str(query or "").lower()
    text = re.sub(r"['’]s\b", "", text)
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    words = [word for word in text.split() if word not in STOCK_QUERY_STOPWORDS]
    if not words:
        return ""
    if len(words) > max_words:
        words = words[-max_words:]
    return " ".join(words)


def shorten_stock_query(query):
    """2단계 폴백용 더 짧은 검색어(보통 핵심 명사 2개). 이미 짧으면 빈 문자열."""
    words = normalize_stock_query(query, max_words=8).split()
    if len(words) <= 2:
        return ""
    return " ".join(words[-2:])


def stock_query_chain(query):
    """1차 검색어 → 2차 짧은 검색어 순서. 검색 실패 때 한 번 더 시도한다."""
    primary = normalize_stock_query(query) or str(query or "").strip()
    chain = [primary] if primary else []
    short = shorten_stock_query(primary)
    if short and short not in chain:
        chain.append(short)
    return chain


def pick_photos(queries, count=DEFAULT_PHOTOS, timeout=25):
    """검색어마다 사진 한 장씩, 최대 count장. 같은 사진은 두 번 쓰지 않는다."""
    queries = [str(query or "").strip() for query in (queries or []) if str(query or "").strip()]
    plan = queries + [query for query in FALLBACK_PHOTO_QUERIES if query not in queries]
    picked, used = [], set()
    for query in plan:
        if len(picked) >= count:
            break
        for candidate in stock_query_chain(query):
            images = search_stock_photos(candidate, 4, timeout=timeout)
            fresh = [image for image in images
                     if image.get("url") and image["url"] not in used]
            if fresh:
                picked.append(fresh[0])
                used.add(fresh[0]["url"])
                break
    return picked[:count]


# ---------------------------------------------------------------------------
# Quote
# ---------------------------------------------------------------------------
QUOTE_PROMPT = """너는 유엠스포츠(@umsportskorea)의 릴스 문구 작가다.
8초짜리 세로 영상 한 편에 들어갈 한국어 문구 하나를 쓴다.
영상은 어두운 스포츠 사진 위에 이 문구만 얹고 잔잔한 피아노가 흐른다. 말소리는 없다.

[문구]
- 운동·훈련·꾸준함·회복·몸의 정렬 중 하나의 결을 건드린다.
- 1~2줄, 공백 포함 20~35자. 한 줄은 14자 안쪽으로 짧게 끊는다. 줄바꿈은 \\n.
- 읽는 순간 손가락이 멈추게 하는 문장. 설명하지 않고 단정한다.
- 뻔한 AI 말투 금지: "~해보세요", "~입니다", "당신의 ~를 위한", "오늘도 화이팅",
  "함께해요" 같은 말투, 이모지, 해시태그, 따옴표, 마침표 세 개는 쓰지 않는다.
- 유명인 명언을 그대로 옮기지 않고 새로 쓴다.
- 좋은 결: "어제와 같은 하루가\\n내일의 기록을 만든다"
  "숨이 차오를 때가\\n네가 강해지는 순간이다"
  "완벽한 하루 말고\\n꾸준한 하루를 골라라"

[서브 문구]
- sub: 화면 아래 작게 들어갈 한 줄, 4~12자. 없으면 빈 문자열.

[사진 검색어]
- photo_queries: 영어 2~4단어 2~3개. 어둡고 분위기 있는 실사 스포츠 사진 검색어.
  사람의 동작이 보이는 장면이 좋다. 예: "runner starting blocks", "boxer training gym".
- 추상어·문장형·부위 이름만 쓰지 않는다.

[설명란 — 여기서 답을 끝까지 말한다]
영상은 8초라 말로 설명하지 못한다. 그래서 설명란에서 반드시 답을 닫는다.
참고 글이 증상·자세·통증을 다루면, 그 증상에 대한 결론을 분명한 명사로 적는다.
"이상한 소리만 하다 끝나는" 설명은 쓰지 않는다. 애매하면 글에서 근거가 되는 문장을 찾아 쓴다.
- answer: 참고 글의 증상/질문에 대한 명확한 결론 1~2문장. 첫 문장에 증상을 그대로 받아 준다.
  예: "스쿼트할 때 발목이 아프다면, 발목을 앞으로 꺾는 각도(배측굴곡)가 부족해
  무릎이 안쪽으로 무너지고 발목 앞쪽에 부하가 몰린 것입니다."
  진단·치료를 단정하지는 않되, 원인과 방향은 흐리지 않는다.
- pose: 이 글에서 다루는 동작·자세·운동의 정확한 이름. 한국어 이름과 영어 이름을 함께.
  예: "월 앤클 스트레치(Wall Ankle Stretch)", "힙 힌지(Hip Hinge)", "인터벌 러닝(Interval Running)".
- muscles: 관련 근육·관절·부위의 정확한 명칭 2~4개. 한국어(영어) 형태.
  예: "전경골근(Tibialis Anterior), 비복근(Gastrocnemius), 발목 관절(Ankle Joint)".
- 명언만 있는 날에도 answer·pose·muscles를 비우지 않는다. 문구에 맞는 구체적인
  운동·자세·근육 명사를 골라 채운다(예: 러닝 문구 → "인터벌 러닝", "대퇴사두근·둔근").

[제목·태그]
- title: 유튜브 제목용. 문구를 한 줄로 붙인 것, 60자 이내.
- tags: 3~6개. 해시태그 기호 없이 단어만. 예: ["운동명언", "꾸준함", "러닝", "유엠스포츠"]

참고 글은 분위기를 잡는 참고일 뿐이다. 글 내용을 그대로 요약하지 말고, 문구는 짧게,
답은 설명란에 명확하게 남긴다.

반드시 아래 JSON만 출력한다(설명·주석 없이).
{{"title": "한 줄 제목", "quote": "첫 줄\\n둘째 줄", "sub": "작은 서브 문구",
  "answer": "증상에 대한 명확한 결론 1~2문장",
  "pose": "자세·동작의 정확한 이름(English Name)",
  "muscles": "관련 근육·관절 명칭(English), 2~4개",
  "tags": ["운동명언", "꾸준함", "유엠스포츠"],
  "photo_queries": ["runner starting blocks", "boxer training gym"]}}

참고 글 제목: {title}
참고 글 내용:
{body}
"""


def _call_gemini(prompt, model=None, timeout=90):
    """Gemini 텍스트. 503/429 같은 순간 장에는 기다렸다 다시, 모델도 여러 개 시도한다."""
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return ""
    models = [model] if model else list(GEMINI_TEXT_MODELS)
    last = None
    for name in models:
        url = ("https://generativelanguage.googleapis.com/v1beta/models/"
               + name + ":generateContent")
        for attempt in range(3):
            try:
                response = requests.post(
                    url, params={"key": key},
                    json={"contents": [{"parts": [{"text": prompt}]}]},
                    timeout=timeout,
                )
                if response.status_code in TRANSIENT_STATUS and attempt < 2:
                    print("[Script] %s HTTP %s - %d초 뒤 다시 시도"
                          % (name, response.status_code, 10 * (attempt + 1)))
                    time.sleep(10 * (attempt + 1))
                    continue
                response.raise_for_status()
                parts = response.json()["candidates"][0]["content"].get("parts", [])
                text = "".join(part.get("text", "") for part in parts).strip()
                if text:
                    return text
            except Exception as exc:
                last = exc
                status = getattr(getattr(exc, "response", None), "status_code", None)
                if status in TRANSIENT_STATUS and attempt < 2:
                    print("[Script] %s HTTP %s - %d초 뒤 다시 시도"
                          % (name, status, 10 * (attempt + 1)))
                    time.sleep(10 * (attempt + 1))
                    continue
                break
        else:
            continue
    raise last or RuntimeError("gemini text 모델이 응답하지 않았습니다")


def _call_anthropic(prompt):
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        return ""
    response = requests.post(
        "https://api.anthropic.com/v1/messages",
        headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
        # claude-sonnet-4-5는 2026-11-30 API에서 종료(404). 현행 모델 claude-sonnet-5-5를 쓴다.
        # temperature/top_p 같은 샘플링 값은 이 모델에서 400 오류라 보내지 않는다.
        json={"model": os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-5"),
              "max_tokens": 1200,
              "messages": [{"role": "user", "content": prompt}]},
        timeout=90,
    )
    response.raise_for_status()
    # 사고(thinking) 블록이 먼저 올 수 있으므로 type이 text인 블록만 이어 붙인다.
    blocks = response.json().get("content") or []
    return "".join(block.get("text", "") for block in blocks
                   if block.get("type") == "text").strip()


def _call_groq(prompt):
    key = os.environ.get("GROQ_API_KEY")
    if not key:
        return ""
    response = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": "Bearer " + key},
        json={"model": os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile"),
              "messages": [{"role": "user", "content": prompt}], "max_tokens": 800},
        timeout=90,
    )
    response.raise_for_status()
    return response.json()["choices"][0]["message"]["content"]


ANSWER_NUDGE = (
    "\n\n[다시] 방금 출력에서 answer·pose·muscles가 비어 있었다. 영상이 8초라 설명을 "
    "못 하니, 설명란에서 답을 닫아야 한다. 증상에 대한 결론(answer), 자세·동작의 정확한 "
    "이름(pose), 관련 근육·관절 명칭(muscles)을 반드시 채워 JSON만 다시 출력한다."
)
ANSWER_FIELDS = ("answer", "pose", "muscles")


def generate_script(post):
    """한 편의 문구 JSON. 쓸 수 있는 텍스트 모델이 없으면 예외.

    설명란에 답·자세·근육이 비어 오면 같은 모델에 한 번만 더 요구한다
    (영상이 8초라 답을 말로 못 하므로 설명란이라도 비면 안 된다).
    """
    prompt = QUOTE_PROMPT.format(title=post["title"], body=post_text(post))
    for caller in (_call_anthropic, _call_gemini, _call_groq):
        data = None
        for attempt in (1, 2):
            try:
                raw = caller(prompt if attempt == 1 else prompt + ANSWER_NUDGE)
            except Exception as exc:
                print("[Script] " + caller.__name__ + " failed: " + _short_error(exc))
                break
            if not raw.strip():
                break
            data = parse_script_json(raw)
            if not data:
                break
            if all(str(data.get(field) or "").strip() for field in ANSWER_FIELDS):
                data["post_title"] = post["title"]
                data["post_url"] = post["url"]
                return data
        if data:
            missing = [field for field in ANSWER_FIELDS
                       if not str(data.get(field) or "").strip()]
            print("[Script] 설명란 답이 비었습니다(" + ", ".join(missing) + ") - 그대로 진행")
            data["post_title"] = post["title"]
            data["post_url"] = post["url"]
            return data
    raise RuntimeError("문구 생성 모델이 없습니다. --script 로 문구를 지정하세요.")


def clean_sentence(text):
    """한 줄 문구 정리: 앞의 기호·목록 번호, 중복 공백, 끝 마침표를 턴다."""
    text = str(text or "")
    text = re.sub(r"^[-–—\s•\d.)]+", "", text)
    text = text.replace("“", "").replace("”", "").replace('"', "").strip()
    text = re.sub(r"#\S+", "", text)          # 해시태그는 화면에 넣지 않는다
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"[.,;:]+$", "", text).strip()
    return text


def clean_text(text):
    """문장 하나를 정리한다. 끝 마침표는 남긴다(설명란 답 문장용)."""
    text = str(text or "")
    text = re.sub(r"^[-–—\s•\d.)]+", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def wrap_quote_line(text, max_chars=MAX_LINE_CHARS):
    """긴 한 줄을 단어 경계에서 균형 있게 나눈다(가운데에 가까운 공백에서 자른다)."""
    text = text.strip()
    if len(text) <= max_chars:
        return [text] if text else []
    spaces = [index for index, char in enumerate(text) if char == " "]
    if not spaces:
        return [text[index:index + max_chars] for index in range(0, len(text), max_chars)]
    middle = len(text) / 2
    cut = min(spaces, key=lambda index: (abs(index - middle), index))
    left, right = text[:cut].strip(), text[cut + 1:].strip()
    return [left, right] if left and right else [text[:max_chars], text[max_chars:].strip()]


def normalize_quote(text, max_chars=MAX_QUOTE_CHARS):
    """문구 문자열 → 화면에 올릴 1~3줄 목록."""
    if isinstance(text, (list, tuple)):
        raw_lines = [str(line or "") for line in text]
    else:
        raw_lines = re.split(r"\r?\n|\\n", str(text or ""))
    lines = []
    for raw in raw_lines:
        line = clean_sentence(raw)
        if line:
            lines.extend(wrap_quote_line(line))
    joined = " ".join(lines)
    if len(joined) > max_chars:
        joined = joined[:max_chars].rstrip()
        lines = wrap_quote_line(joined)
    return [line for line in lines if line][:3]


def parse_script_json(raw):
    """모델 응답(설명·코드펜스 섞여도) → 문구 스크립트 dict."""
    match = re.search(r"\{.*\}", raw or "", flags=re.S)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    quote = data.get("quote") or data.get("quote_lines") or data.get("sentences")
    if isinstance(quote, list):
        quote = "\n".join(str(value) for value in quote[:3])
    lines = normalize_quote(quote)
    if not lines:
        return None
    data["quote"] = "\n".join(lines)
    data["quote_lines"] = lines
    for key in ("title", "sub"):
        data[key] = clean_sentence(data.get(key, ""))
    for key in ("answer", "pose", "muscles"):
        data[key] = clean_text(data.get(key, ""))
    data.setdefault("tags", [])
    data.setdefault("photo_queries", [])
    data["tags"] = [re.sub(r"^#", "", str(tag)).strip() for tag in data.get("tags") or []
                    if str(tag).strip()]
    data["photo_queries"] = [str(query).strip() for query in data.get("photo_queries") or []
                             if str(query).strip()]
    if not data["title"]:
        data["title"] = " ".join(lines)
    return data


def load_script(path):
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("script must be a JSON object: " + path)
    quote = data.get("quote") or data.get("quote_lines") or data.get("sentences")
    lines = normalize_quote(quote)
    if not lines:
        raise ValueError("script has no quote: " + path)
    data["quote"] = "\n".join(lines)
    data["quote_lines"] = lines
    for key in ("title", "sub"):
        data[key] = clean_sentence(data.get(key, ""))
    for key in ("answer", "pose", "muscles"):
        data[key] = clean_text(data.get(key, ""))
    data.setdefault("tags", [])
    data.setdefault("photo_queries", [])
    data["tags"] = [re.sub(r"^#", "", str(tag)).strip() for tag in data.get("tags") or []
                    if str(tag).strip()]
    data["photo_queries"] = [str(query).strip() for query in data.get("photo_queries") or []
                             if str(query).strip()]
    if not data["title"]:
        data["title"] = " ".join(lines)
    return data


def quote_lines(script):
    """화면에 올릴 문구 줄. 없으면 1번 문장/빈 값."""
    lines = script.get("quote_lines")
    if not isinstance(lines, list) or not lines:
        lines = normalize_quote(script.get("quote", ""))
    return [str(line).strip() for line in lines if str(line).strip()]


def youtube_title(script, limit=95):
    """제목 = 문구 + (있으면) 자세·동작 이름. 제목만 봐도 무엇에 대한 영상인지 남긴다."""
    title = (script.get("title") or " ".join(quote_lines(script))).strip()
    title = re.sub(r"\s+", " ", title)
    pose = str(script.get("pose") or "").strip()
    if pose and pose not in title:
        title = (title + " | " + pose).strip()
    return title[:limit]


DISCLAIMER = "※ 일반적인 운동 정보이며 진단·치료를 대신하지 않습니다."


def caption_answer_block(script):
    """설명란 맨 위에 붙는 '답' 블록: 증상에 대한 결론 · 자세 이름 · 근육 이름.

    영상은 8초라 말로 설명하지 못하므로, 설명란에서 답을 닫는다. 값이 없으면
    그 줄만 빠지고, 셋 다 없으면 블록 자체를 넣지 않는다.
    """
    rows = []
    if str(script.get("answer") or "").strip():
        rows.append("🎯 핵심 답: " + str(script["answer"]).strip())
    if str(script.get("pose") or "").strip():
        rows.append("🏃 자세·동작 이름: " + str(script["pose"]).strip())
    if str(script.get("muscles") or "").strip():
        rows.append("💪 관련 근육·부위: " + str(script["muscles"]).strip())
    return "\n".join(rows)


def build_caption(script):
    """캡션 = 답 블록(상단) + 문구 + 해시태그 + 사진 출처 + 짧은 안내.

    링크·블로그·구독 유도 문구는 넣지 않는다.
    """
    blocks = []
    answer = caption_answer_block(script)
    if answer:
        blocks.append(answer)
    lines = quote_lines(script)
    if lines:
        blocks.append("\n".join(lines))
    if str(script.get("sub") or "").strip():
        blocks.append(str(script["sub"]).strip())
    tags = [re.sub(r"\s+", "", str(tag)) for tag in script.get("tags") or [] if str(tag).strip()]
    if tags:
        blocks.append(" ".join("#" + tag for tag in tags[:6]))
    credits = []
    for image in script.get("images") or []:
        credit = str(image.get("credit") or "").strip()
        if credit and credit not in credits:
            credits.append(credit)
    if credits:
        blocks.append(" | ".join(credits))
    blocks.append(DISCLAIMER)
    return "\n\n".join(block for block in blocks if block).strip()


# ---------------------------------------------------------------------------
# Typography (rendered with PIL from the shipped Pretendard Bold)
# ---------------------------------------------------------------------------
def text_width_units(text):
    """한글 1.0, 영문/숫자 0.56, 공백 0.32 기준의 대략적인 글자 폭."""
    total = 0.0
    for char in str(text or ""):
        if char == " ":
            total += 0.32
        elif ord(char) < 128:
            total += 0.56
        else:
            total += 1.0
    return total


def fit_font_size(lines, width=MAX_QUOTE_WIDTH,
                  minimum=MIN_FONT_SIZE, maximum=MAX_FONT_SIZE, measure=None):
    """가장 긴 줄이 width 안에 들어오는, 모든 줄 공통의 글자 크기."""
    if measure is not None:
        # 글자 폭은 크기에 비례하므로 가장 큰 크기에서 한 번만 재고 비례로 줄인다.
        widest = max((measure(line, maximum) for line in lines), default=0)
        if widest <= 0:
            return maximum
        return int(max(minimum, min(maximum, width * maximum / widest)))
    widest = max((text_width_units(line) for line in lines), default=0)
    if widest <= 0:
        return maximum
    return int(max(minimum, min(maximum, width / widest)))


def find_font_file():
    """화면 글꼴 파일. 저장소 assets/fonts/Pretendard-Bold.otf 를 먼저 쓴다."""
    for hint in FONT_FILE_HINTS:
        if os.path.exists(hint):
            return hint
    return None


def _load_font(size):
    from PIL import ImageFont

    path = find_font_file()
    if not path:
        raise RuntimeError("글꼴 파일이 없습니다: assets/fonts/Pretendard-ExtraBold.otf")
    return ImageFont.truetype(path, size)


def _draw_tracked(draw, center_x, center_y, text, font, fill, tracking=0.0):
    """자간(tracking)을 직접 적용해 가운데 정렬로 한 줄을 그린다."""
    widths = [draw.textlength(char, font=font) for char in text]
    total = sum(widths) + tracking * max(len(text) - 1, 0)
    x = center_x - total / 2
    for char, width in zip(text, widths):
        draw.text((x, center_y), char, font=font, fill=fill, anchor="lm")
        x += width + tracking
    return total


def render_text_layer(script, out_path, total=DURATION, width=WIDTH, height=HEIGHT):
    """문구·서브 문구·브랜드 핸들을 투명 PNG 한 장으로 그린다.

    저장소에 동봉한 Pretendard ExtraBold로 그리므로 로컬과 GitHub Actions가 같은
    글자를 쓰고, 그림자는 PIL 가우시안 블러로 부드럽게 깐다.
    """
    from PIL import Image, ImageDraw, ImageFilter

    lines = quote_lines(script)
    if not lines:
        raise ValueError("문구가 비어 있습니다")

    def measure(text, size):
        return _load_font(size).getlength(text)

    size = fit_font_size(lines, measure=measure)
    font = _load_font(size)
    tracking = -round(size * 0.012, 2)      # 큰 글씨는 살짝 조여야 단단해 보인다
    leading = int(round(size * 1.55))
    block = size + leading * (len(lines) - 1)
    first_y = height * QUOTE_CENTER_Y - block / 2 + size / 2

    layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    shadow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    shadow_draw = ImageDraw.Draw(shadow)
    for index, line in enumerate(lines):
        y = first_y + index * leading
        _draw_tracked(shadow_draw, width / 2, y + 8, line, font,
                      (0, 0, 0, 165), tracking)
        _draw_tracked(draw, width / 2, y, line, font, (255, 255, 255, 255), tracking)
    shadow = shadow.filter(ImageFilter.GaussianBlur(13))
    layer = Image.alpha_composite(shadow, layer)

    sub = str(script.get("sub") or "").strip()
    if sub:
        sub_font = _load_font(34)
        sub_draw = ImageDraw.Draw(layer)
        sub_shadow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        _draw_tracked(ImageDraw.Draw(sub_shadow), width / 2,
                      height * SUB_Y + 4, sub, sub_font, (0, 0, 0, 140), 2.0)
        layer = Image.alpha_composite(
            layer, sub_shadow.filter(ImageFilter.GaussianBlur(8)))
        _draw_tracked(ImageDraw.Draw(layer), width / 2, height * SUB_Y, sub,
                      sub_font, (242, 242, 242, 225), 2.0)

    if BRAND_HANDLE:
        brand_font = _load_font(29)
        _draw_tracked(ImageDraw.Draw(layer), width / 2, height * BRAND_Y,
                      BRAND_HANDLE, brand_font, (255, 255, 255, 185), 5.0)
    layer.save(out_path)
    print("      문구 %d줄 · 글자 %dpx · %s" % (len(lines), size,
                                             os.path.basename(find_font_file() or "")))
    return out_path


# ---------------------------------------------------------------------------
# Media
# ---------------------------------------------------------------------------
def probe_duration(path):
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", path],
        capture_output=True, text=True, check=True,
    )
    return float(result.stdout.strip())


def make_gradient(path, width=WIDTH, height=HEIGHT):
    """어두운 그라데이션 + 비네트: 아래로 갈수록 짙어져 글자가 또렷해진다."""
    from PIL import Image

    image = Image.new("RGBA", (width, height))
    pixels = image.load()
    for y in range(height):
        ratio = y / max(height - 1, 1)
        if ratio < 0.16:
            vertical = int(70 * (1 - ratio / 0.16))          # 상단 살짝 어둡게
        elif ratio < 0.40:
            vertical = 0
        else:
            vertical = int(215 * ((ratio - 0.40) / 0.60) ** 1.15)
        for x in range(0, width, 1):
            nx = (x - width / 2) / (width / 2)
            ny = (y - height / 2) / (height / 2)
            edge = min(1.0, (nx * nx * 0.55 + ny * ny * 0.45) ** 0.5)
            vignette = int(58 * max(0.0, edge - 0.55) / 0.45)
            pixels[x, y] = (0, 0, 0, min(242, vertical + vignette))
    image.save(path)
    return path


def photo_durations(count, total=DURATION, gap=XFADE):
    """사진 수만큼의 클립 길이(합에서 크로스페이드 하나를 뺀다)."""
    count = max(int(count), 1)
    if count == 1:
        return [total]
    return [round((total + gap * (count - 1)) / count, 3)] * count


def render_backdrop(image_path, duration, out_path, gradient=None, zoom=0.07):
    """사진 한 장 → 느린 줌인 + 그라데이션 9:16 클립(오디오 없음)."""
    frames = max(int(round(duration * FPS)), 2)
    if image_path:
        rate = zoom / max(frames, 1)
        graph = (
            "[0:v]scale=2160:3840:force_original_aspect_ratio=increase,"
            "crop=2160:3840,"
            "eq=saturation=0.86:contrast=1.08:brightness=-0.03:gamma=0.97,"
            "zoompan=z='min(1+%.6f*on,%.3f)':d=1:"
            "x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=%dx%d:fps=%d,"
            "setsar=1[zoom]" % (rate, 1 + zoom, WIDTH, HEIGHT, FPS)
        )
        command = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                   "-loop", "1", "-i", image_path]
        if gradient:
            command += ["-loop", "1", "-i", gradient]
            graph += ";[zoom][1:v]overlay=0:0:format=auto,format=yuv420p[vout]"
        else:
            graph += ";[zoom]format=yuv420p[vout]"
        command += ["-filter_complex", graph, "-map", "[vout]"]
    else:  # 사진을 못 구했을 때: 어두운 배경 위에 글자만
        command = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                   "-f", "lavfi", "-i",
                   "color=c=0x0D1116:s=%dx%d:r=%d" % (WIDTH, HEIGHT, FPS)]
    command += ["-t", "%.3f" % duration, "-frames:v", str(frames),
                "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast",
                "-crf", "19", "-pix_fmt", "yuv420p", out_path]
    subprocess.run(command, check=True)
    return out_path


def clip_offsets(durations, gap=XFADE):
    """크로스페이드가 겹치는 만큼 앞당긴 클립 시작 시각."""
    offsets, cursor = [], 0.0
    for length in durations:
        offsets.append(cursor)
        cursor += length - gap
    return offsets


def merge_clips(clip_paths, durations, out_path, gap=XFADE):
    """사진 클립을 크로스페이드로 잇는다(클립 하나면 그대로 복사)."""
    if len(clip_paths) == 1:
        shutil.copyfile(clip_paths[0], out_path)
        return out_path
    inputs = []
    for path in clip_paths:
        inputs += ["-i", path]
    filters, previous = [], "[0:v]"
    for index, offset in enumerate(clip_offsets(durations, gap)[1:], start=1):
        label = "[x%d]" % index
        filters.append("%s[%d:v]xfade=transition=fade:duration=%.3f:offset=%.3f%s"
                       % (previous, index, gap, offset, label))
        previous = label
    filters.append(previous + "format=yuv420p[vout]")
    subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"] + inputs
        + ["-filter_complex", ";".join(filters), "-map", "[vout]",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
           "-pix_fmt", "yuv420p", "-r", str(FPS), out_path],
        check=True,
    )
    return out_path


def build_music_bed(bgm_path, out_path, total=DURATION, volume=DEFAULT_BGM_VOLUME,
                    fade_in=BGM_FADE_IN, fade_out=BGM_FADE_OUT):
    """BGM만 8초로 잘라 페이드인/아웃. BGM이 없으면 같은 길이의 무음을 만든다."""
    if not bgm_path or not os.path.exists(bgm_path):
        subprocess.run(
            ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
             "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
             "-t", "%.3f" % total, "-c:a", "aac", "-b:a", "128k", out_path],
            check=True,
        )
        return out_path
    fade_start = max(total - fade_out, 0.0)
    graph = (
        "[0:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,"
        "silenceremove=start_periods=1:start_duration=0.05:start_threshold=-45dB,"
        "atrim=0:%.3f,asetpts=N/SR/TB,"
        "loudnorm=I=-16:TP=-1.5:LRA=11,volume=%.3f,"
        "afade=t=in:st=0:d=%.2f,afade=t=out:st=%.2f:d=%.2f[a]"
        % (total, volume, min(fade_in, total), fade_start, fade_out)
    )
    subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
         "-stream_loop", "-1", "-i", bgm_path,
         "-filter_complex", graph, "-map", "[a]",
         "-c:a", "aac", "-b:a", "160k", "-ar", "44100",
         "-t", "%.3f" % total, out_path],
        check=True,
    )
    return out_path


def burn_and_mux(video_path, audio_path, overlay_path, out_path, total=DURATION,
                 fade_in=0.7, fade_out=0.7):
    """영상 + BGM + 글자 PNG를 한 번에 굽는다(글자는 살짝 떠올랐다 사라진다)."""
    fade_in_at = 0.15
    fade_out_at = max(total - fade_out - 0.25, fade_in_at + 0.1)
    graph = (
        "[1:v]format=rgba,fade=t=in:st=%.2f:d=%.2f:alpha=1,"
        "fade=t=out:st=%.2f:d=%.2f:alpha=1[txt];"
        "[0:v][txt]overlay=0:0:format=auto,format=yuv420p[v]"
        % (fade_in_at, fade_in, fade_out_at, fade_out)
    )
    subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
         "-i", video_path, "-loop", "1", "-i", overlay_path, "-i", audio_path,
         "-filter_complex", graph, "-map", "[v]", "-map", "2:a",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
         "-pix_fmt", "yuv420p", "-r", str(FPS), "-threads", "2",
         "-c:a", "aac", "-b:a", "160k", "-shortest", "-t", "%.3f" % total,
         "-movflags", "+faststart", out_path],
        check=True,
    )
    return out_path


def extract_frame(video_path, out_path, seconds=1.5):
    subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
         "-ss", "%.2f" % seconds, "-i", video_path, "-frames:v", "1", out_path],
        check=True,
    )
    return out_path


def resolve_local_image(url):
    """Absolute path when `url` is an image already on disk, else None.

    Local images are stored relative to the repository root, so both the repo
    directory and the current working directory are tried before giving up.
    """
    if not url or re.match(r"^https?://", str(url), flags=re.I):
        return None
    bases = [os.path.dirname(os.path.abspath(__file__))]
    if os.getcwd() not in bases:
        bases.append(os.getcwd())
    for base in bases:
        candidate = str(url) if os.path.isabs(str(url)) else os.path.join(base, str(url))
        if os.path.isfile(candidate):
            return candidate
    return None


def download(url, out_path, timeout=60):
    response = requests.get(url, headers=UA, timeout=timeout)
    response.raise_for_status()
    with open(out_path, "wb") as handle:
        handle.write(response.content)
    return out_path


# ---------------------------------------------------------------------------
# Upload state (skip a post that already went out)
# ---------------------------------------------------------------------------
def _state_path(state_file=None):
    """Absolute path of the state file; relative paths are read from the repo."""
    path = str(state_file or DEFAULT_STATE_FILE)
    if os.path.isabs(path):
        return path
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), path)


def read_last_url(state_file=None):
    """The blog post URL already uploaded ('' when none is recorded)."""
    try:
        with open(_state_path(state_file), encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if line and not line.startswith("#"):
                    return line
    except OSError:
        pass
    return ""


def write_last_url(url, state_file=None):
    """Record `url` as uploaded; returns the file that was written."""
    path = _state_path(state_file)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(str(url).strip() + "\n")
    return path


def already_uploaded(post_url, state_file=None):
    """True when `post_url` is the one the state file already records."""
    last = read_last_url(state_file)
    return bool(last) and bool(post_url) and last.rstrip("/") == post_url.rstrip("/")


# ---------------------------------------------------------------------------
# YouTube upload
# ---------------------------------------------------------------------------
def access_token_from_refresh():
    client_id = os.environ.get("YT_CLIENT_ID", "")
    client_secret = os.environ.get("YT_CLIENT_SECRET", "")
    refresh = os.environ.get("YT_REFRESH_TOKEN", "")
    if not (client_id and client_secret and refresh):
        raise RuntimeError("YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN 이 없습니다.")
    response = requests.post(
        "https://oauth2.googleapis.com/token",
        data={"client_id": client_id, "client_secret": client_secret,
              "refresh_token": refresh, "grant_type": "refresh_token"},
        timeout=30,
    )
    response.raise_for_status()
    return response.json()["access_token"]


def upload_video(video_path, title, description, tags, privacy="private", category="27"):
    token = access_token_from_refresh()
    size = os.path.getsize(video_path)
    session = requests.post(
        YOUTUBE_UPLOAD_URL,
        params={"uploadType": "resumable", "part": "snippet,status"},
        headers={"Authorization": "Bearer " + token,
                 "Content-Type": "application/json; charset=UTF-8",
                 "X-Upload-Content-Length": str(size),
                 "X-Upload-Content-Type": "video/mp4"},
        json={"snippet": {"title": title, "description": description,
                          "tags": tags, "categoryId": category,
                          "defaultLanguage": "ko", "defaultAudioLanguage": "ko"},
              "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False}},
        timeout=60,
    )
    session.raise_for_status()
    location = session.headers["Location"]
    with open(video_path, "rb") as handle:
        upload = requests.put(location, data=handle,
                              headers={"Content-Type": "video/mp4"}, timeout=600)
    upload.raise_for_status()
    data = upload.json()
    return "https://youtu.be/" + data["id"], data


# ---------------------------------------------------------------------------
# Instagram Reels upload (Instagram Graph API, resumable upload)
# ---------------------------------------------------------------------------
# 유튜브에 올린 것과 같은 MP4를 유엠스포츠 공식 인스타(@umsportskorea, IG ID
# 17841468862744233, UM Sports 페이지 61596876766579 연결)에 릴스로 함께 올린다.
# 리사이즈 없이 원본 파일을 rupload.facebook.com으로 직접 보내므로 공개 URL이 필요 없다.
#  1) POST /{ig-user-id}/media      media_type=REELS, upload_type=resumable  -> 컨테이너 id + uri
#  2) POST {uri}                    Authorization: OAuth <token>, offset/file_size 헤더 + 바이너리
#  3) GET  /{container-id}          status_code가 FINISHED가 될 때까지 확인
#  4) POST /{ig-user-id}/media_publish  creation_id=컨테이너 id -> 게시물 id
# 토큰은 블로그 1번용 FACEBOOK_ACCESS_TOKEN/INSTAGRAM_ACCOUNT_ID와 섞이지 않도록
# IG_UMSPORTS_USER_ID / IG_UMSPORTS_ACCESS_TOKEN 두 이름만 쓴다.
GRAPH_VERSION = os.environ.get("IG_GRAPH_VERSION", "v23.0")
GRAPH_BASE = "https://graph.facebook.com/" + GRAPH_VERSION
IG_RESUMABLE_BASE = "https://rupload.facebook.com/ig-api-upload/" + GRAPH_VERSION
IG_CAPTION_LIMIT = 2200
IG_POLL_ATTEMPTS = 40
IG_POLL_SECONDS = 6
IG_THUMB_OFFSET_MS = 2000


def reels_credentials():
    """(ig_user_id, access_token) from the environment; empty strings when unset."""
    return (os.environ.get("IG_UMSPORTS_USER_ID", "").strip(),
            os.environ.get("IG_UMSPORTS_ACCESS_TOKEN", "").strip())


def reels_caption(title, description, limit=IG_CAPTION_LIMIT):
    """Reels caption: the first line, a blank line, then the rest."""
    head = str(title or "").strip()
    body = str(description or "").strip()
    text = (head + "\n\n" + body).strip() if head and body else (head or body)
    if len(text) <= limit:
        return text
    return text[:limit - 1].rstrip() + "…"


def _graph_error(response):
    """Graph API 오류를 '[Reels] ... (#code) message' 형태의 한 줄로 만든다."""
    try:
        error = (response.json() or {}).get("error") or {}
    except ValueError:
        error = {}
    message = error.get("message") or (response.text or "")[:200]
    code = error.get("code")
    if code is not None:
        return "(%s) %s" % (code, message)
    return "HTTP %s %s" % (response.status_code, message)


def _post_graph(url, data, timeout=60):
    response = requests.post(url, data=data, timeout=timeout)
    if response.status_code >= 400:
        raise RuntimeError(_graph_error(response))
    return response.json()


def create_reel_container(ig_user_id, token, caption, thumb_offset=IG_THUMB_OFFSET_MS,
                          share_to_feed=True, timeout=60):
    """1단계: 리사이즈 업로드용 릴스 컨테이너를 만든다. (container_id, upload_uri)"""
    payload = _post_graph(
        GRAPH_BASE + "/%s/media" % ig_user_id,
        {"media_type": "REELS", "upload_type": "resumable",
         "caption": caption, "share_to_feed": "true" if share_to_feed else "false",
         "thumb_offset": str(int(thumb_offset)), "access_token": token},
        timeout=timeout,
    )
    container_id = payload.get("id")
    if not container_id:
        raise RuntimeError("컨테이너 id를 받지 못했습니다: " + json.dumps(payload, ensure_ascii=False)[:200])
    uri = payload.get("uri") or (IG_RESUMABLE_BASE + "/" + str(container_id))
    return str(container_id), uri


def upload_reel_bytes(uri, token, video_path, timeout=600):
    """2단계: 영상 파일을 rupload.facebook.com 에 그대로 올린다.

    2026-12-07 실제 게시 테스트에서 두 가지가 필요했다.
    - 파일 객체를 그대로 넘기면 requests가 chunked 전송을 해 400(ProcessingFailedError)이 났다.
      바이트로 읽어 Content-Length를 붙인다(쇼츠는 수 MB라 메모리에 들어간다).
    - Content-Type은 video/mp4, 그리고 proxy가 요구하는 X-Entity-Length 헤더가 필요했다.
    """
    with open(video_path, "rb") as handle:
        payload = handle.read()
    size = len(payload)
    # requests 로 보내면 rupload 프록시가 400(ProcessingFailedError)으로 거절했다.
    # 표준 라이브러리 http.client 는 같은 헤더로 200(Upload Successful)을 받는다.
    parsed = urllib.parse.urlparse(uri)
    path = parsed.path + (("?" + parsed.query) if parsed.query else "")
    if parsed.scheme != "https":
        raise RuntimeError("rupload 주소가 https가 아닙니다: " + uri)
    connection = http.client.HTTPSConnection(parsed.netloc, timeout=timeout)
    try:
        connection.request(
            "POST", path, body=payload,
            headers={"Authorization": "OAuth " + token,
                     "offset": "0", "file_size": str(size),
                     "X-Entity-Length": str(size),
                     "Content-Length": str(size),
                     "Content-Type": "video/mp4"},
        )
        response = connection.getresponse()
        raw = response.read()
        status = response.status
    finally:
        connection.close()
    body = {}
    try:
        body = json.loads(raw.decode("utf-8")) or {}
    except (ValueError, AttributeError):
        body = {}
    if status >= 400:
        message = (body.get("debug_info") or {}).get("message") or raw.decode("utf-8", "replace")[:200]
        raise RuntimeError("HTTP %s %s" % (status, message))
    if body.get("success") is False:
        raise RuntimeError("업로드가 거부되었습니다: " + json.dumps(body, ensure_ascii=False)[:200])
    return size


def wait_reel_container(container_id, token, attempts=IG_POLL_ATTEMPTS,
                        seconds=IG_POLL_SECONDS, sleep=None, timeout=60):
    """3단계: 인스타가 영상을 처리할 때까지 상태를 확인한다(FINISHED/ERROR)."""
    sleep = sleep or time.sleep
    last = ""
    for attempt in range(attempts):
        response = requests.get(
            GRAPH_BASE + "/%s" % container_id,
            params={"fields": "status_code,status", "access_token": token},
            timeout=timeout,
        )
        if response.status_code >= 400:
            raise RuntimeError(_graph_error(response))
        payload = response.json() or {}
        last = payload.get("status_code") or ""
        if last == "FINISHED":
            return payload
        if last in ("ERROR", "EXPIRED"):
            raise RuntimeError("영상 처리 실패(%s) %s" % (last, payload.get("status") or ""))
        if attempt + 1 < attempts:
            sleep(seconds)
    raise RuntimeError("영상 처리가 끝나지 않았습니다(마지막 상태: %s)" % (last or "unknown"))


def publish_reel(container_id, ig_user_id, token, timeout=60):
    """4단계: 컨테이너를 실제 릴스로 게시하고 게시물 id를 돌려준다."""
    payload = _post_graph(
        GRAPH_BASE + "/%s/media_publish" % ig_user_id,
        {"creation_id": container_id, "access_token": token}, timeout=timeout,
    )
    media_id = payload.get("id")
    if not media_id:
        raise RuntimeError("게시물 id를 받지 못했습니다: " + json.dumps(payload, ensure_ascii=False)[:200])
    return str(media_id)


def upload_reel(video_path, caption, ig_user_id=None, token=None, **kwargs):
    """MP4 한 개를 인스타그램 릴스로 게시한다. 게시물 id를 돌려준다."""
    env_id, env_token = reels_credentials()
    ig_user_id = ig_user_id or env_id
    token = token or env_token
    if not (ig_user_id and token):
        raise RuntimeError("IG_UMSPORTS_USER_ID / IG_UMSPORTS_ACCESS_TOKEN 이 없습니다.")
    if not os.path.exists(video_path):
        raise RuntimeError("영상 파일이 없습니다: " + str(video_path))
    container_id, uri = create_reel_container(ig_user_id, token, caption, **kwargs)
    print("[Reels] 컨테이너 " + container_id)
    size = upload_reel_bytes(uri, token, video_path)
    print("[Reels] 영상 업로드 %d bytes" % size)
    wait_reel_container(container_id, token)
    media_id = publish_reel(container_id, ig_user_id, token)
    print("[Reels] https://www.instagram.com/reel/ id=" + media_id)
    return media_id


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def prepare_photos(script, workdir, count=DEFAULT_PHOTOS):
    """문구의 사진 검색어로 분위기 있는 실사 사진을 고른다(없으면 빈 배경)."""
    photos = pick_photos(script.get("photo_queries") or [], count=count)
    if not photos:
        print("[Photo] 사진을 못 찾았습니다 - 어두운 배경에 글자만 올립니다")
        return []
    print("[Photo] %d장: %s" % (len(photos), ", ".join(p.get("credit", "") for p in photos)))
    return photos


def render(script, post, out_path, workdir, frame_path=None, bgm=None,
           bgm_volume=DEFAULT_BGM_VOLUME, photos=None, total=DURATION,
           photo_count=DEFAULT_PHOTOS):
    """문구 하나를 8초 세로 영상으로 만든다(나레이션 없음, BGM만)."""
    lines = quote_lines(script)
    if not lines:
        raise ValueError("문구가 비어 있습니다")

    photos = photos if photos is not None else prepare_photos(script, workdir, count=photo_count)
    script["images"] = photos
    durations = photo_durations(len(photos) if photos else 1, total=total)
    gradient = None
    try:
        gradient = make_gradient(os.path.join(workdir, "gradient.png"))
    except Exception as exc:
        print("[Render] 그라데이션 생략: " + _short_error(exc))

    print("[1/4] 사진 %d장 (장당 %.1fs, %.0fs)" % (len(photos), durations[0], total))
    clips = []
    for index, duration in enumerate(durations):
        clip = os.path.join(workdir, "clip_%02d.mp4" % index)
        local = None
        if photos:
            local = resolve_local_image(photos[index].get("url"))
            if local is None and photos[index].get("url"):
                local = download(photos[index]["url"],
                                 os.path.join(workdir, "photo_%02d.jpg" % index))
        render_backdrop(local, duration, clip, gradient=gradient)
        clips.append(clip)

    print("[2/4] 크로스페이드" if len(clips) > 1 else "[2/4] 배경")
    base = merge_clips(clips, durations, os.path.join(workdir, "base.mp4"))

    print("[3/4] BGM")
    audio = build_music_bed(bgm, os.path.join(workdir, "bed.m4a"),
                            total=total, volume=bgm_volume)
    if bgm:
        print("      BGM %.0f%%: %s" % (bgm_volume * 100, bgm))

    print("[4/4] 글자 얹기")
    text_png = render_text_layer(script, os.path.join(workdir, "text.png"), total=total)
    burn_and_mux(base, audio, text_png, out_path, total=total)
    if frame_path:
        extract_frame(out_path, frame_path, seconds=min(2.5, total / 2))
    return out_path


def build_parser():
    parser = argparse.ArgumentParser(description="Blog post -> 8s Korean quote Reel")
    parser.add_argument("--feed", default=DEFAULT_FEED)
    parser.add_argument("--post-index", type=int, default=0)
    parser.add_argument("--script", help="JSON script file (skips the text model)")
    parser.add_argument("--out", help="output mp4 path")
    parser.add_argument("--frame", help="output representative PNG path")
    parser.add_argument("--work-dir", help="scratch directory (kept for inspection)")
    parser.add_argument("--bgm", default=DEFAULT_BGM, help="music bed (no narration)")
    parser.add_argument("--bgm-volume", type=float, default=DEFAULT_BGM_VOLUME,
                        help="BGM level (0.8-1.0)")
    parser.add_argument("--no-bgm", action="store_true", help="render without BGM")
    parser.add_argument("--seconds", type=float, default=DURATION,
                        help="video length in seconds (default 8)")
    parser.add_argument("--photos", type=int, default=DEFAULT_PHOTOS, choices=[1, 2],
                        help="1장(기본) 또는 4초씩 2장 크로스페이드")
    parser.add_argument("--dry-run", action="store_true", help="print the quote and stop")
    parser.add_argument("--upload", action="store_true")
    parser.add_argument("--privacy", default="private",
                        choices=["private", "unlisted", "public"])
    parser.add_argument("--state-file", default=DEFAULT_STATE_FILE,
                        help="file remembering the blog post already turned into a reel "
                             "(default: %s)" % DEFAULT_STATE_FILE)
    parser.add_argument("--force", action="store_true",
                        help="render and upload even when the latest post was already uploaded")
    parser.add_argument("--reels", action="store_true",
                        help="also publish the same MP4 as an Instagram Reel "
                             "(needs IG_UMSPORTS_USER_ID / IG_UMSPORTS_ACCESS_TOKEN)")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    workdir = args.work_dir or tempfile.mkdtemp(prefix="short_")
    os.makedirs(workdir, exist_ok=True)

    posts = fetch_posts(args.feed, max(args.post_index + 1, 1))
    if not posts:
        raise SystemExit("feed returned no posts")
    post = posts[args.post_index]
    print("[Post] " + post["title"] + "  " + post["url"])

    # 같은 글을 두 번 올리지 않는다. 이미 올린 URL이면 만들지도, 올리지도 않고 정상 종료.
    # (--force 로 강제, --dry-run 은 확인용이라 건너뛰지 않는다.)
    if args.force:
        print("[State] --force: 기존 기록을 무시하고 진행합니다")
    elif not args.dry_run and already_uploaded(post["url"], args.state_file):
        print("[Skip] Already uploaded for " + post["url"])
        return 0

    if args.script:
        script = load_script(args.script)
    else:
        try:
            script = generate_script(post)
        except RuntimeError as exc:
            print("[Script] " + str(exc))
            print("[Script] 이번 회차는 건너뜁니다: " + post["url"])
            return 2

    script.setdefault("post_title", post["title"])
    script.setdefault("post_url", post["url"])
    title = youtube_title(script)

    if args.dry_run:
        print(json.dumps({"title": title, "quote": quote_lines(script),
                          "sub": script.get("sub", ""),
                          "answer": script.get("answer", ""),
                          "pose": script.get("pose", ""),
                          "muscles": script.get("muscles", ""),
                          "tags": script.get("tags", []),
                          "photo_queries": script.get("photo_queries", []),
                          "caption": build_caption(script)},
                         ensure_ascii=False, indent=2))
        return 0

    bgm = None if args.no_bgm else resolve_local_image(args.bgm)
    if not args.no_bgm and not bgm:
        print("[BGM] not found - rendering a silent bed: " + str(args.bgm))

    out_path = args.out or os.path.join("downloads", "short.mp4")
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    render(script, post, out_path, workdir, frame_path=args.frame,
           bgm=bgm, bgm_volume=args.bgm_volume, total=args.seconds,
           photo_count=args.photos)
    # render가 실제로 쓴 사진의 credit을 채운 뒤 캡션을 만든다.
    caption = build_caption(script)
    meta_path = os.path.splitext(out_path)[0] + ".json"
    with open(meta_path, "w", encoding="utf-8") as handle:
        json.dump({"title": title, "caption": caption,
                   "quote": quote_lines(script), "sub": script.get("sub", ""),
                   "answer": script.get("answer", ""), "pose": script.get("pose", ""),
                   "muscles": script.get("muscles", ""),
                   "tags": script.get("tags", []), "post_url": post["url"],
                   "images": script.get("images", [])}, handle, ensure_ascii=False, indent=2)
    print("[Done] " + out_path)
    print("[Meta] " + meta_path)

    if args.upload:
        url, data = upload_video(out_path, title, caption,
                                 script.get("tags", []), privacy=args.privacy)
        print("[Upload] " + url + " (" + data["status"]["privacyStatus"] + ")")
        # 업로드에 성공한 뒤에만 기록한다(다음 실행이 같은 글을 다시 올리지 않도록).
        saved = write_last_url(post["url"], args.state_file)
        print("[State] " + post["url"] + " -> " + saved)
        # 같은 영상을 인스타그램 릴스로도 올린다. 릴스 실패는 유튜브 결과를 되돌리지
        # 않으므로 이 실행을 실패로 끝내지 않고, 워크플로가 로그의 [Reels] 실패 줄을
        # 보고 빨간 실행으로 표시한다(게시 여부는 meta json의 reels에 남긴다).
        if args.reels:
            ig_user_id, ig_token = reels_credentials()
            if not (ig_user_id and ig_token):
                print("[Reels] skipped: IG_UMSPORTS_USER_ID / IG_UMSPORTS_ACCESS_TOKEN 없음")
            else:
                try:
                    reel_id = upload_reel(out_path, caption)
                    meta_reels = {"id": reel_id}
                except (RuntimeError, requests.RequestException) as exc:
                    print("[Reels] 실패: " + str(exc))
                    meta_reels = {"error": str(exc)[:500]}
                try:
                    with open(meta_path, encoding="utf-8") as handle:
                        meta = json.load(handle)
                except (OSError, ValueError):
                    meta = {}
                meta["reels"] = meta_reels
                with open(meta_path, "w", encoding="utf-8") as handle:
                    json.dump(meta, handle, ensure_ascii=False, indent=2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
