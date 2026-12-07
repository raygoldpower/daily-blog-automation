"""Blog post -> Korean YouTube Short (1080x1920) renderer.

Pipeline
    latest post of a Blogger feed (default: blog 1, curiousmantor)
      -> Korean 4-6 sentence script (LLM when a key is configured, or --script)
      -> one visual per sentence, chosen by the script's visual_type:
           "stock"   free stock photo (Pexels -> Unsplash -> Pixabay, portrait) of a
                     real person exercising/stretching, credit "사진: <source> / <author>"
           "diagram" at most 2 per video: a simple anatomy diagram drawn by
                     gemini-3.1-flash-lite-image (no credit line)
         Gemini errors fall back to the scene's stock query; the post's own photos
         and a local image path (assets/scenes/...) still work for old scripts
      -> FFmpeg: 1080x1920, slow zoom, cross-fades, ASS subtitles (2 fixed lines)
      -> optional BGM mixed far below the narration (assets/umsports_bgm.mp3)
      -> optional YouTube upload (private by default)

Nothing here changes the Blogger publishing path in main.py/main2.py: this module
only reads the public blog feed and, when asked, uploads a video.

Usage
    python3 make_short.py --out downloads/short.mp4                 # LLM script
    python3 make_short.py --script script.json --out short.mp4      # fixed script
    python3 make_short.py --dry-run                                 # print the script only
    python3 make_short.py --upload --privacy private --out short.mp4
    python3 make_short.py --upload --force            # 이미 올린 글도 다시 만들기
    python3 make_short.py --upload --reels --out short.mp4   # 유튜브 + 인스타 릴스

같은 글을 두 번 올리지 않는다: --state-file(기본 assets/last_short_url.txt)에 기록된
글 URL과 최신 글이 같으면 영상 생성·업로드를 건너뛰고 `[Skip] Already uploaded for ...`
를 출력한 뒤 exit 0으로 끝난다. 업로드에 성공한 새 글의 URL을 그 파일에 기록한다.
(워크플로는 기록이 바뀌면 그 파일을 자동 커밋·푸시한다.)

Environment (all optional)
    GEMINI_API_KEY / ANTHROPIC_API_KEY / GROQ_API_KEY   script generation
    UNSPLASH_ACCESS_KEY / PEXELS_API_KEY / PIXABAY_API_KEY  extra photos
    YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN     upload (YouTube)
    IG_UMSPORTS_USER_ID / IG_UMSPORTS_ACCESS_TOKEN        --reels upload
        유엠스포츠 인스타(@umsportskorea) IG 비즈니스 계정 id와 UM Sports 페이지 액세스 토큰.
        블로그 1번용 INSTAGRAM_ACCOUNT_ID / FACEBOOK_ACCESS_TOKEN과 섞이지 않는 별도 이름이다.
    IG_GRAPH_VERSION (default v23.0)                        Graph API 버전
    SHORTS_VOICE (default ko-KR-InJoonNeural), SHORTS_RATE (default -2%)
    SHORTS_BGM (default assets/umsports_bgm.mp3), SHORTS_BGM_VOLUME (default 0.11)
    SHORTS_STATE_FILE (default assets/last_short_url.txt)   already-uploaded post URL
    SHORTS_IMAGE_MODEL (default gemini-3.1-flash-lite-image)  scene image model;
        the chain then tries gemini-3.1-flash-image, gemini-2.5-flash-image (paid tier only)
"""

import argparse
import asyncio
import base64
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
# 채널 공통 '전문가 톤': 차분하고 신뢰감 있는 한국어 남성 음성.
DEFAULT_VOICE = os.environ.get("SHORTS_VOICE", "ko-KR-InJoonNeural")
DEFAULT_RATE = os.environ.get("SHORTS_RATE", "-2%")
DEFAULT_BGM = os.environ.get("SHORTS_BGM", "assets/umsports_bgm.mp3")
DEFAULT_STATE_FILE = os.environ.get("SHORTS_STATE_FILE", "assets/last_short_url.txt")
# 장면 이미지: Gemini 이미지 생성 → 실패하면 그 문장 전용 스톡 사진(GEMINI 키가 없어도 동작).
GEMINI_IMAGE_MODELS = tuple(m for m in (
    os.environ.get("SHORTS_IMAGE_MODEL") or "gemini-3.1-flash-lite-image",
    "gemini-3.1-flash-image",
    "gemini-2.5-flash-image",
) if m)
# 실사 동작은 무료 스톡, 원리 설명 1~2컷만 AI 해부 도해.
MAX_DIAGRAM_SCENES = 2
DIAGRAM_IMAGE_MODEL = (os.environ.get("SHORTS_DIAGRAM_IMAGE_MODEL")
                       or "gemini-3.1-flash-lite-image")
DIAGRAM_IMAGE_MODELS = tuple(dict.fromkeys((DIAGRAM_IMAGE_MODEL,) + GEMINI_IMAGE_MODELS))
DIAGRAM_PROMPT_SUFFIX = (
    "Simple flat anatomical diagram for a sports coaching video: a clean minimalist human "
    "figure showing only the relevant joint, spine, bone and muscle connection, with one "
    "or two clear arrows for the load or movement direction. Plain solid light background, "
    "thin dark outline, muted flat colors, centered vertical 9:16 composition. "
    "No text, no letters, no numbers, no labels, no watermark, no logo, "
    "no racket, no ball, no sports action pose, no full-body athlete, "
    "no face, no hands, no fingers."
)
STOCK_QUERY_STOPWORDS = frozenset(
    "a an the of at in on with and or to for from by off over under into "
    "photo image stock picture shot".split())
# Imagen 계열은 2026년에 predict 지원이 끝났다(404). 필요한 경우에만 환경변수로 지정.
IMAGEN_MODELS = tuple(m for m in (os.environ.get("SHORTS_IMAGEN_MODEL"),) if m)
SCENE_IMAGE_SUFFIX = ("Vertical 9:16 photo, 1080x1920, realistic, natural light, "
                      "documentary style, no text, no letters, no logo, no watermark.")
FALLBACK_SCENE_QUERIES = ("fitness exercise gym", "stretching mobility training")
TRANSIENT_STATUS = (429, 500, 502, 503, 504)
GEMINI_TEXT_MODELS = tuple(m for m in (
    os.environ.get("GEMINI_MODEL") or "gemini-2.5-flash",
    "gemini-flash-latest",
    "gemini-2.5-flash-lite",
    "gemini-2.0-flash",
) if m)
_image_state = {"model": None, "failed": False}
DEFAULT_BGM_VOLUME = float(os.environ.get("SHORTS_BGM_VOLUME", "0.11"))
BGM_FADE_OUT = 1.5       # seconds of fade at the end of the bed
WIDTH, HEIGHT, FPS = 1080, 1920, 30
SCENE_GAP = 0.5          # silence between sentences; also the cross-fade length
SUB_MAX_CHARS = 16       # one subtitle line
SUB_STYLE = "Noto Sans CJK KR"
FONT_FILE_HINTS = (
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.otf",
)
BRAND_TAG = "유엠스포츠 · UM SPORTS"
UA = {"User-Agent": "UMSports-Shorts/1.0 (blog video renderer)"}
YOUTUBE_UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos"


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


def extract_post_images(post_html):
    """Photos embedded in the post, with the credit comment main.py writes."""
    images = []
    for match in re.finditer(r"<img\b[^>]*>", post_html or "", flags=re.I):
        tag = match.group(0)
        src = re.search(r'src="([^"]+)"', tag)
        if not src:
            continue
        url = html_lib.unescape(src.group(1))
        if not url.lower().startswith("http"):
            continue
        alt = re.search(r'alt="([^"]*)"', tag)
        credit = "사진: " + _source_of(url)
        tail = post_html[match.end():match.end() + 400]
        found = re.search(r"image credit:\s*([A-Za-z]+)\s+(.+?)\s+(https?://\S+)", tail)
        if found:
            author = html_lib.unescape(found.group(2)).strip()
            credit = "사진: " + found.group(1) + " / " + author
        images.append({
            "url": url,
            "credit": credit,
            "alt": html_lib.unescape(alt.group(1)) if alt else "",
            "fit": "cover",
        })
    # drop duplicates while keeping order
    seen, unique = set(), []
    for image in images:
        if image["url"] in seen:
            continue
        seen.add(image["url"])
        unique.append(image)
    return unique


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


def search_commons(query, count=6, timeout=25):
    """Keyless fallback: Wikimedia Commons photos/illustrations with licence."""
    try:
        response = requests.get(
            "https://commons.wikimedia.org/w/api.php",
            params={
                "action": "query", "format": "json", "generator": "search",
                "gsrsearch": query, "gsrnamespace": 6, "gsrlimit": count,
                "prop": "imageinfo", "iiprop": "url|size|extmetadata",
                "iiurlwidth": 1600,
            },
            headers=UA, timeout=timeout,
        )
        pages = (response.json().get("query") or {}).get("pages", {}) or {}
    except Exception as exc:
        print("[Commons] " + str(exc))
        return []
    found = []
    for page in pages.values():
        info = (page.get("imageinfo") or [{}])[0]
        meta = info.get("extmetadata", {})
        licence = meta.get("LicenseShortName", {}).get("value", "")
        tokens = re.split(r"[\s\-]+", licence.upper())
        if not licence or "NC" in tokens or "ND" in tokens:
            continue
        if info.get("width", 0) < 900:
            continue
        artist = re.sub(r"<[^>]+>", "", meta.get("Artist", {}).get("value", "")).strip()
        artist = re.sub(r"\s+", " ", artist)[:40]
        found.append({
            "url": info.get("thumburl") or info.get("url"),
            "credit": "사진: Wikimedia Commons / " + (artist or "저자 미상") + " (" + licence + ")",
            "alt": page.get("title", ""),
            "fit": "cover",
        })
    return found


def stock_credit(source, author=""):
    """"사진: Pexels / 작성자" — 작성자 이름이 없으면 출처만 적는다."""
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


def search_stock_photos(query, count=4, timeout=15):
    """무료 스톡(Pexels → Unsplash → Pixabay)에서 세로 사진 후보를 찾는다."""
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


def extra_images(queries, limit, timeout=25, exclude=None):
    """Photos for scenes the post has no image for (stock first, Commons last)."""
    exclude = exclude or set()
    found = []
    for query in queries:
        if len(found) >= limit:
            break
        normalized = normalize_stock_query(query) or str(query or "").strip()
        images = search_stock_photos(normalized, 4, timeout=timeout) if normalized else []
        if not images:
            images = search_commons(normalized + " filetype:bitmap", 4, timeout=timeout)
        for image in images:
            if image.get("url") and image["url"] not in exclude:
                found.append(image)
                break
    return found


# ---------------------------------------------------------------------------
# Scene images (one per sentence)
# ---------------------------------------------------------------------------
def _short_error(exc, limit=160):
    text = re.sub(r"\s+", " ", str(exc))
    return text[:limit]


def _image_request_error(response, model):
    error = RuntimeError("%s HTTP %s: %s" % (model, response.status_code,
                                            _short_error(response.text, 200)))
    error.status = response.status_code
    return error


def _gemini_image_bytes(prompt, model, timeout=120):
    """gemini-2.5-flash-image 계열: generateContent 로 9:16 이미지 한 장."""
    key = os.environ.get("GEMINI_API_KEY")
    url = "https://generativelanguage.googleapis.com/v1beta/models/" + model + ":generateContent"
    configs = [
        {"responseModalities": ["IMAGE"],
         "imageConfig": {"aspectRatio": "9:16", "imageSize": "1K"}},
        {"responseModalities": ["TEXT", "IMAGE"],
         "imageConfig": {"aspectRatio": "9:16", "imageSize": "1K"}},
        {"responseModalities": ["TEXT", "IMAGE"]},
    ]
    last = None
    for config in configs:
        payload = {"contents": [{"parts": [{"text": prompt}]}],
                   "generationConfig": config}
        response = requests.post(url, params={"key": key}, json=payload, timeout=timeout)
        if response.status_code == 200:
            data = response.json()
            for candidate in data.get("candidates", []) or []:
                for part in (candidate.get("content") or {}).get("parts", []) or []:
                    inline = part.get("inlineData") or part.get("inline_data") or {}
                    if inline.get("data"):
                        return base64.b64decode(inline["data"])
            last = _image_request_error(response, model)
            break  # 200인데 이미지가 없으면 설정을 바꿔도 같다
        last = _image_request_error(response, model)
        if response.status_code != 400:
            break  # 400(설정 문제)만 다음 config로 재시도
    raise last or RuntimeError(model + " 응답 없음")


def _imagen_bytes(prompt, model, timeout=120):
    """imagen 계열: predict 엔드포인트로 9:16 이미지 한 장."""
    key = os.environ.get("GEMINI_API_KEY")
    url = "https://generativelanguage.googleapis.com/v1beta/models/" + model + ":predict"
    payload = {"instances": [{"prompt": prompt}],
               "parameters": {"sampleCount": 1, "aspectRatio": "9:16"}}
    response = requests.post(url, params={"key": key}, json=payload, timeout=timeout)
    if response.status_code != 200:
        raise _image_request_error(response, model)
    for prediction in response.json().get("predictions", []) or []:
        if prediction.get("bytesBase64Encoded"):
            return base64.b64decode(prediction["bytesBase64Encoded"])
    return None


def generate_scene_image(prompt, out_path, timeout=120, models=None):
    """문장 하나의 장면을 Gemini로 그린다. 성공하면 저장 경로, 실패하면 None.

    GEMINI_API_KEY가 없거나 모든 모델이 거절하면 None이 되고, 호출한 쪽
    (build_scene_images)이 그 문장 전용 스톡 사진으로 대체한다.
    한 번 성공한 모델은 기억해 다음 문장부터 그것만 쓴다.
    """
    if not os.environ.get("GEMINI_API_KEY") or _image_state["failed"]:
        return None
    text = re.sub(r"\s+", " ", str(prompt or "")).strip()
    if not text:
        return None
    if "9:16" not in text:
        text = text + " " + SCENE_IMAGE_SUFFIX
    if _image_state["model"]:
        candidates = [_image_state["model"]]
    else:
        candidates = [("gemini", model) for model in (models or GEMINI_IMAGE_MODELS)]
        candidates += [("imagen", model) for model in IMAGEN_MODELS]
    for kind, model in candidates:
        data = None
        for attempt in range(2):
            try:
                data = (_gemini_image_bytes(text, model, timeout) if kind == "gemini"
                        else _imagen_bytes(text, model, timeout))
            except Exception as exc:
                print("[Image] " + model + " 사용 불가: " + _short_error(exc))
                data = None
                if getattr(exc, "status", None) in TRANSIENT_STATUS and attempt == 0:
                    time.sleep(12)   # 429/5xx는 잠갔다가 한 번 더
                    continue
            break
        if not data or len(data) < 1000:
            if data is not None:
                print("[Image] " + model + " 빈 응답")
            continue
        os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
        with open(out_path, "wb") as handle:
            handle.write(data)
        if _image_state["model"] != (kind, model):
            print("[Image] Gemini 이미지 모델: " + model)
        _image_state["model"] = (kind, model)
        return out_path
    _image_state["failed"] = True
    print("[Image] Gemini 이미지 생성 실패 — 이번 영상은 스톡 사진으로 만듭니다")
    return None


def scene_prompts_for(script):
    """sentences와 1:1로 맞춘 scene_prompts (모자란 만큼 빈 문자열)."""
    sentences = script.get("sentences") or []
    prompts = [str(p or "").strip() for p in script.get("scene_prompts") or []]
    if len(prompts) < len(sentences):
        prompts += [""] * (len(sentences) - len(prompts))
    return prompts[:len(sentences)]


def normalize_visual_types(script):
    """장면별 소스(stock/diagram)를 정리한다. 기본 stock, diagram은 편당 최대 2컷.

    대본이 diagram을 2컷 넘게 표시하면 앞의 2컷만 diagram으로 두고 나머지는
    stock으로 자동 보정한다. 결과는 script["visual_types"]에도 되돌려 쓴다.
    """
    sentences = script.get("sentences") or []
    raw = script.get("visual_types")
    if not isinstance(raw, list):
        raw = []
    types = []
    for index in range(len(sentences)):
        value = str(raw[index] or "").strip().lower() if index < len(raw) else ""
        types.append("diagram" if value == "diagram" else "stock")
    diagrams = 0
    for index, value in enumerate(types):
        if value != "diagram":
            continue
        diagrams += 1
        if diagrams > MAX_DIAGRAM_SCENES:
            types[index] = "stock"
    script["visual_types"] = types
    return types


def diagram_prompt_for(prompt):
    """대본의 원리 설명을 AI 해부 도해 프롬프트로 바꾼다(사진 아님)."""
    text = re.sub(r"\s+", " ", str(prompt or "")).strip()
    if not text:
        return ""
    return text + " " + DIAGRAM_PROMPT_SUFFIX


def _scene_stock(query, used):
    """한 장면의 스톡 사진: 1차 검색어 → 2차 짧은 검색어 → 공통 폴백."""
    chain = stock_query_chain(query)
    for step, candidate in enumerate(chain):
        found = extra_images([candidate], 1, exclude=used)
        if found and found[0]["url"] not in used:
            if step and chain:
                print("[Stock] '%s' 실패 → '%s'로 재검색" % (chain[0], candidate))
            return found[0]
    for fallback in FALLBACK_SCENE_QUERIES:
        found = extra_images([fallback], 1, exclude=used)
        if found and found[0]["url"] not in used:
            return found[0]
    return None


def build_scene_images(script, workdir):
    """문장마다 그림 한 장: stock은 무료 스톡, diagram만 AI 해부 도해.

    diagram 생성이 실패하면 그 문장의 스톡 검색어로, 그것도 안 되면 공통
    스톡 검색어로 대체한다. 스톡 사진에만 출처(credit)를 남긴다.
    """
    sentences = script.get("sentences") or []
    prompts = scene_prompts_for(script)
    queries = [str(q or "").strip() for q in (script.get("scene_queries") or [])]
    legacy = [str(q or "").strip() for q in (script.get("image_queries") or [])]
    types = normalize_visual_types(script)
    images, used = [], set()
    for index, sentence in enumerate(sentences):
        prompt = prompts[index]
        query = queries[index] if index < len(queries) else ""
        if not query and legacy:
            query = legacy[index % len(legacy)]
        if types[index] == "diagram" and prompt:
            path = generate_scene_image(
                diagram_prompt_for(prompt),
                os.path.join(workdir, "ai_scene_%02d.png" % index),
                models=DIAGRAM_IMAGE_MODELS)
            if path:
                images.append({"url": path, "credit": "", "fit": "cover",
                               "alt": sentence[:60], "prompt": prompt,
                               "source": "diagram"})
                continue
            print("[Diagram] %d번째 컷 생성 실패 → 스톡으로 대체" % (index + 1))
        found = _scene_stock(query, used)
        if found:
            image = dict(found)
            image["alt"] = sentence[:60]
            used.add(image["url"])
            images.append(image)
            continue
        # 끝까지 못 구하면 바로 앞 장면을 그대로 쓰거나, 빈 배경으로 둔다.
        print("[Image] %d번째 문장 사진을 못 찾았습니다: %s" % (index + 1, query or "(query 없음)"))
        if images:
            images.append(dict(images[-1]))
        else:
            images.append({"url": "", "credit": "", "fit": "cover", "alt": sentence[:60]})
    if images:
        script["image_assignment"] = list(range(len(images)))
    return images


# ---------------------------------------------------------------------------
# Script
# ---------------------------------------------------------------------------
SCRIPT_PROMPT = """너는 '유엠스포츠'의 스포츠·자세 코치다.
운동하다 불편을 겪는 사람에게, 영상 속에서 바로 말을 걸듯 쉽게 설명한다.
아래 참고 글에서 말이 되는 원리 하나를 골라 30~55초 쇼츠 대본으로 만든다.

[대본]
- 핵심 원리는 딱 하나만. 참고 글에 여러 내용이 있어도 하나만 남기고 나머지는 버린다.
- 그 하나를 '왜 그런지 → 어떻게 확인하는지 → 오늘 뭐를 하면 되는지' 순서로 푼다.
- 어려운 한자어·해부학 용어는 쓰지 않는다. 꼭 필요하면 바로 뒤에 일상어로 풀어 준다.
  예: 배측굴곡 → "발목이 앞으로 꺾이는 것", 둔근 → "엉덩이 근육",
      대퇴사두근 → "허벅지 앞쪽", 가동성 → "움직이는 범위"
- 문장은 5~6개. 한 문장은 20~38자. 말하듯 짧게 끊는다.
- 연결어로 리듬을 만든다: "그런데요", "여기서 문제는", "그래서", "이때" 처럼 자연스럽게.
- 1문장은 누구나 겪는 장면으로 시작해 궁금증을 만든다.
  (예: "스쿼트 내려가는데 발뒤꿈치가 먼저 들린다면")
- 마지막 문장은 오늘 바로 해볼 행동 한 가지. 횟수·시간을 숫자로 넣는다.
- 과장, 겁주기, 진단·치료 단정, 제품 판매 문구, 이모지, 영어 문장은 쓰지 않는다.
- description은 영상 내용을 짧게 정리한 2~3문장만 쓴다.
  링크(URL)·블로그·채널 프로필 안내, "자세히 보기"·"구독" 같은 유도 문구는 넣지 않는다.
  설명만 읽어도 핵심이 이해되게 쓴다.
- 존댓말로, 카메라 앞에서 말하듯 자연스럽게.

[장면 소스]
- visual_types: sentences와 개수가 똑같은 배열. 각 장면의 소스를 "stock" 또는 "diagram"으로 적는다.
- 기본은 "stock"이다. 실제 사람이 운동하거나 스트레칭하는 동작, 자가 테스트 자세는 모두 stock.
  AI로 그리지 않고 무료 스톡 사진(Pexels/Unsplash/Pixabay)에서 찾는다.
- "diagram"은 편당 최대 1~2컷만. 관절·척추·근육의 연결이나 부하 원리를 설명하는 핵심 컷 하나 또는 둘에만 쓴다.
  전신 스포츠 동작·라켓·공 없이, 단순한 인체 관절·근육 해부 도해와 화살표만 그린다.

[장면 프롬프트]
- sentences와 개수가 똑같은 scene_prompts를 만든다. stock 장면은 빈 문자열("")로 둔다.
- diagram 장면의 scene_prompts에는 영어로 그 원리를 담는다. 실제 사진이 아니라 도해로 그려질 컷이다.
  (예: "ankle joint side view, shin bone tilting forward over the foot, calf muscle shortening, arrow showing limited forward knee travel")
- diagram에도 화면 글자·로고·워터마크·얼굴·손가락은 넣지 않는다.
- scene_queries: 같은 순서의 영어 스톡 검색어. 모든 장면(도해 포함)에 채운다.
  - 실제 사람의 구체적 동작 2~4단어. 문장형·추상어·부위 이름만 쓰지 않는다.
  - 좋은 예: "badminton smash", "side lying stretch", "person holding lower back", "wall ankle stretch"
  - 나쁜 예: "ankle mobility and knee stability exercises for athletes", "biomechanics", "pain"
  - diagram 장면의 scene_queries는 도해 생성이 실패할 때 대신 쓸 스톡 사진 검색어다.
- 같은 장면을 반복하지 말고 문장마다 다른 그림이 되게 한다.

반드시 아래 JSON만 출력한다(설명·주석 없이).
{{"title": "유튜브 제목(45자 이내, 궁금증 유발)",
  "sentences": ["...", "..."],
  "description": "영상 내용 요약 2~3문장 (URL·블로그·프로필·구독 유도 문구 없이)",
  "tags": ["발목", "가동성", "스쿼트", "유엠스포츠"],
  "visual_types": ["stock", "diagram", "stock", "stock", "stock", "stock"],
  "scene_prompts": ["", "english anatomy diagram prompt for sentence 2", "", "", "", ""],
  "scene_queries": ["english stock search 1", "english stock search 2", "..."]}}

참고 글 제목: {title}
참고 글 내용:
{body}
"""


def _call_gemini(prompt, model=None, timeout=90):
    """Gemini 텍스트 대본. 503/429 같은 순간 장에는 기다렸다 다시, 모델도 여러 개 시도한다."""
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
              "max_tokens": 4000,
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
              "messages": [{"role": "user", "content": prompt}], "max_tokens": 1500},
        timeout=90,
    )
    response.raise_for_status()
    return response.json()["choices"][0]["message"]["content"]


def generate_script(post):
    """Korean script for one post; raises when no text model is configured."""
    prompt = SCRIPT_PROMPT.format(title=post["title"], body=post_text(post))
    for caller in (_call_anthropic, _call_gemini, _call_groq):
        try:
            raw = caller(prompt)
        except Exception as exc:
            print("[Script] " + caller.__name__ + " failed: " + str(exc))
            continue
        if raw.strip():
            data = parse_script_json(raw)
            if data:
                data["post_title"] = post["title"]
                data["post_url"] = post["url"]
                return data
    raise RuntimeError("스크립트 생성 모델이 없습니다. --script 로 대본을 지정하세요.")


def parse_script_json(raw):
    match = re.search(r"\{.*\}", raw, flags=re.S)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    if not isinstance(data.get("sentences"), list) or not data["sentences"]:
        return None
    data["sentences"] = [clean_sentence(s) for s in data["sentences"] if clean_sentence(s)]
    if not data["sentences"]:
        return None
    data.setdefault("title", "")
    data.setdefault("description", "")
    data.setdefault("tags", [])
    data.setdefault("image_queries", [])
    data.setdefault("scene_prompts", [])
    data.setdefault("scene_queries", [])
    data.setdefault("visual_types", [])
    for key in ("scene_prompts", "scene_queries"):
        values = data.get(key)
        if not isinstance(values, list):
            values = []
        data[key] = [str(value or "").strip() for value in values]
    normalize_visual_types(data)
    return data


def clean_sentence(text):
    text = re.sub(r"^[-\s•\d.)]+", "", str(text or ""))
    text = re.sub(r"\s+", " ", text).strip()
    return text


def load_script(path):
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    data["sentences"] = [clean_sentence(s) for s in data.get("sentences", []) if clean_sentence(s)]
    if not data["sentences"]:
        raise ValueError("script has no sentences: " + path)
    data.setdefault("title", "")
    data.setdefault("description", "")
    data.setdefault("tags", [])
    data.setdefault("images", [])
    data.setdefault("image_assignment", [])
    data.setdefault("scene_prompts", [])
    data.setdefault("scene_queries", [])
    data.setdefault("visual_types", [])
    if not isinstance(data.get("visual_types"), list):
        data["visual_types"] = []
    normalize_visual_types(data)
    return data


def strip_description_urls(text):
    """모델이 description에 넣은 링크(예: example.com)를 지운다. 설명에는 링크를 넣지 않는다."""
    text = re.sub(r"https?://\S+", "", str(text or ""))
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


# 쇼츠 설명은 짧은 정보 요약 + 면책 문구 + 해시태그만 둔다.
# 링크(URL)·블로그·채널 프로필 안내 같은 유도 문구는 넣지 않는다.
LINK_CTA_PATTERN = re.compile(
    r"블로그|채널\s*프로필|프로필\s*링크|구독|좋아요|자세히\s*보기|더\s*보기|링크")


def strip_description_ctas(text):
    """모델이 설명에 넣은 블로그·프로필·구독 유도 문장을 뺀다(설명은 정보 요약만)."""
    sentences = [part.strip() for part in re.split(r"(?<=[.!?])\s+", str(text or ""))
                 if part.strip()]
    kept = [part for part in sentences if not LINK_CTA_PATTERN.search(part)]
    return " ".join(kept).strip()


def images_used_by_script(script):
    """실제 화면에 나가는 사진만(장면 배정 기준). 설명란 출처도 이 목록만 적는다."""
    images = script.get("images") or []
    assignment = script.get("image_assignment") or []
    sentences = script.get("sentences") or []
    if not assignment or len(assignment) != len(sentences):
        return images
    used = []
    for index in assignment:
        if not isinstance(index, int) or not 0 <= index < len(images):
            continue
        if images[index] not in used:
            used.append(images[index])
    return used


def build_description(script):
    """Video description: short summary, credits, disclaimer, tag line.

    원문 글 URL과 블로그·프로필 링크 유도 문구는 넣지 않는다.
    채널은 짧고 유용한 정보 전달용으로만 쓴다.
    """
    lines = []
    summary = ""
    if script.get("description"):
        summary = strip_description_ctas(strip_description_urls(script["description"]))
    lines.append(summary or script["sentences"][0])
    credits = []
    for image in images_used_by_script(script):
        credit = image.get("credit", "")
        if credit and credit not in credits:
            credits.append(credit)
    if credits:
        lines.append("")
        lines.append(" | ".join(credits))
    lines.append("")
    lines.append("본 영상은 일반적인 운동 정보이며 진단이나 치료를 대신하지 않습니다.")
    tags = script.get("tags") or []
    if tags:
        lines.append("")
        lines.append(" ".join("#" + re.sub(r"\s+", "", str(tag)) for tag in tags[:8]))
    return "\n".join(lines).strip()


def youtube_title(script, limit=95):
    title = (script.get("title") or script["sentences"][0]).strip()
    title = re.sub(r"\s+", " ", title)
    return title[:limit]


# ---------------------------------------------------------------------------
# Subtitles
# ---------------------------------------------------------------------------
def split_sentence(text, max_chars=SUB_MAX_CHARS):
    """Split one sentence into line-sized pieces, breaking on spaces."""
    words = text.split()
    parts, current = [], ""
    for word in words:
        candidate = (current + " " + word).strip()
        if len(candidate) <= max_chars or not current:
            current = candidate
        else:
            parts.append(current)
            current = word
    if current:
        parts.append(current)
    return parts


def make_cards(sentence, max_chars=SUB_MAX_CHARS):
    """Group line pieces two per subtitle card (fixed two-line layout)."""
    parts = split_sentence(sentence, max_chars)
    cards = []
    for index in range(0, len(parts), 2):
        cards.append("\n".join(parts[index:index + 2]))
    return cards


def _ass_time(seconds):
    if seconds < 0:
        seconds = 0
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = seconds % 60
    return "%d:%02d:%05.2f" % (hours, minutes, secs)


def _ass_escape(text):
    return text.replace("{", "(").replace("}", ")")


def build_cues(durations, sentences, starts, gap=SCENE_GAP):
    """One cue per subtitle card, timed inside its sentence clip."""
    cues = []
    for index, sentence in enumerate(sentences):
        cards = make_cards(sentence)
        total_chars = sum(len(card.replace("\n", "")) for card in cards) or 1
        cursor = starts[index]
        clip = durations[index]
        for card in cards:
            share = len(card.replace("\n", "")) / total_chars
            length = max(0.9, clip * share)
            cues.append({"start": cursor, "end": min(starts[index] + clip, cursor + length),
                         "text": card})
            cursor += length
    return cues


def build_ass(cues, images_credit, scene_spans, total, out_path, brand=BRAND_TAG):
    """Write the ASS file: two-line subtitles, photo credit, brand tag."""
    lines = [
        "[Script Info]",
        "ScriptType: v4.00+",
        "PlayResX: %d" % WIDTH,
        "PlayResY: %d" % HEIGHT,
        "WrapStyle: 2",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        "Style: Sub,%s,52,&H00FFFFFF,&H00FFFFFF,&H00101010,&H96000000,1,0,0,0,100,100,0,0,"
        "1,3,1,2,60,60,330,1" % SUB_STYLE,
        "Style: Credit,%s,30,&H00E8E8E8,&H00E8E8E8,&H00101010,&H96000000,0,0,0,0,100,100,0,0,"
        "1,2,0,2,60,60,120,1" % SUB_STYLE,
        "Style: Tag,%s,34,&H00FFFFFF,&H00FFFFFF,&H00202020,&H60000000,1,0,0,0,100,100,1,0,"
        "1,2,0,8,60,60,90,1" % SUB_STYLE,
        "Style: Card,%s,54,&H00FFFFFF,&H00FFFFFF,&H00000000,&HA0000000,1,0,0,0,100,100,0,0,"
        "3,0,0,5,80,80,0,1" % SUB_STYLE,
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    if brand:
        lines.append("Dialogue: 0,0:00:00.30,%s,Tag,,0,0,0,,%s"
                     % (_ass_time(max(total - 0.3, 0.4)), _ass_escape(brand)))
    for cue in cues:
        text = _ass_escape(cue["text"]).replace("\n", "\\N")
        longest = max(len(line) for line in cue["text"].split("\n"))
        size = 52 if longest <= 14 else (48 if longest <= 16 else 44)
        body = "{\\fs%d}%s" % (size, text)
        lines.append("Dialogue: 0,%s,%s,Sub,,0,0,0,,%s"
                     % (_ass_time(cue["start"]), _ass_time(cue["end"]), body))
    for span, credit in zip(scene_spans, images_credit):
        if not credit:
            continue
        lines.append("Dialogue: 0,%s,%s,Credit,,0,0,0,,%s"
                     % (_ass_time(span[0]), _ass_time(span[1]), _ass_escape(credit)))
    with open(out_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return out_path


# ---------------------------------------------------------------------------
# Audio
# ---------------------------------------------------------------------------
def tts_line(text, out_path, voice=DEFAULT_VOICE, rate=DEFAULT_RATE, retries=3):
    import edge_tts

    async def run():
        communicate = edge_tts.Communicate(text, voice, rate=rate)
        await communicate.save(out_path)

    last_error = None
    for _ in range(retries):
        try:
            asyncio.run(run())
            if os.path.getsize(out_path) > 800:
                return out_path
        except Exception as exc:  # edge-tts talks to an unofficial endpoint
            last_error = exc
    raise RuntimeError("TTS failed for '" + text[:20] + "': " + str(last_error))


def probe_duration(path):
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", path],
        capture_output=True, text=True, check=True,
    )
    return float(result.stdout.strip())


def build_timeline(durations, gap=SCENE_GAP):
    starts, cursor = [], 0.0
    for duration in durations:
        starts.append(cursor)
        cursor += duration + gap
    return starts, cursor


def concat_audio(paths, durations, out_path, gap=SCENE_GAP, sample_rate=24000):
    inputs, filters, order = [], [], []
    for index, path in enumerate(paths):
        inputs += ["-i", path]
        filters.append("[%d:a]aresample=%d,aformat=sample_fmts=s16:channel_layouts=mono[a%d]"
                       % (index, sample_rate, index))
        filters.append("anullsrc=r=%d:cl=mono,atrim=0:%.3f,asetpts=N/SR/TB[g%d]"
                       % (sample_rate, gap, index))
        order += ["[a%d]" % index, "[g%d]" % index]
    filters.append("".join(order) + "concat=n=%d:v=0:a=1[out]" % (2 * len(paths)))
    subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"] + inputs
        + ["-filter_complex", ";".join(filters), "-map", "[out]",
           "-c:a", "aac", "-b:a", "128k", out_path],
        check=True,
    )
    return out_path


# ---------------------------------------------------------------------------
# Video
# ---------------------------------------------------------------------------
def make_bottom_gradient(path, width=WIDTH, height=HEIGHT, top=0.42, max_alpha=160):
    """Dark gradient over the lower part of the frame so captions stay readable."""
    from PIL import Image

    strip = Image.new("RGBA", (1, height))
    start = int(height * top)
    for y in range(height):
        if y < start:
            alpha = 0
        else:
            alpha = int(max_alpha * ((y - start) / max(height - start, 1)) ** 1.5)
        strip.putpixel((0, y), (0, 0, 0, alpha))
    strip.resize((width, height), Image.BICUBIC).save(path)
    return path


def render_scene(image_path, duration, out_path, fit="cover", zoom="in", crop="",
                 gradient=None):
    frames = max(int(round(duration * FPS)), 2)
    if image_path:
        crop = (crop.rstrip(",") + ",") if crop else ""
        if fit == "contain":
            prep = ("[0:v]" + crop + "scale=1000:1400:force_original_aspect_ratio=decrease[fg];"
                    "color=c=0x0F1720:s=%dx%d:r=%d[bg];"
                    "[bg][fg]overlay=(W-w)/2:(H-h)/2" % (WIDTH, HEIGHT, FPS))
            graph = (prep + ",zoompan=z='min(1+0.0006*on,1.05)':d=1:"
                     "x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=%dx%d:fps=%d,"
                     "setsar=1[zoomed]" % (WIDTH, HEIGHT, FPS))
        else:
            prep = ("[0:v]" + crop
                    + "scale=2160:3840:force_original_aspect_ratio=increase,crop=2160:3840")
            zoom_expr = ("min(1+0.0009*on,1.10)" if zoom == "in"
                         else "max(1.10-0.0009*on,1.0)")
            graph = (prep + ",zoompan=z='" + zoom_expr + "':d=1:"
                     "x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=%dx%d:fps=%d,"
                     "setsar=1[zoomed]" % (WIDTH, HEIGHT, FPS))
        command = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                   "-loop", "1", "-i", image_path]
        if gradient:
            command += ["-loop", "1", "-i", gradient]
            graph += ";[zoomed][1:v]overlay=0:0:format=auto,format=yuv420p[vout]"
        else:
            graph += ";[zoomed]format=yuv420p[vout]"
        command += ["-t", "%.3f" % duration, "-filter_complex", graph, "-map", "[vout]"]
    else:  # plain background when a scene has no photo
        command = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                   "-f", "lavfi", "-i",
                   "color=c=0x111a24:s=%dx%d:r=%d" % (WIDTH, HEIGHT, FPS),
                   "-t", "%.3f" % duration]
    command += ["-frames:v", str(frames), "-r", str(FPS),
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                "-pix_fmt", "yuv420p", out_path]
    subprocess.run(command, check=True)
    return out_path


def scene_offsets(lengths, gap=SCENE_GAP):
    """Start time of every clip once cross-fades overlap consecutive clips."""
    offsets, cursor = [], 0.0
    for index, length in enumerate(lengths):
        offsets.append(cursor)
        cursor += length - gap
    return offsets


def merge_scenes(scene_paths, durations, out_path, gap=SCENE_GAP):
    """Cross-fade the scenes; each transition eats exactly one gap."""
    if len(scene_paths) == 1:
        shutil.copyfile(scene_paths[0], out_path)
        return out_path
    inputs = []
    for path in scene_paths:
        inputs += ["-i", path]
    filters = []
    previous = "[0:v]"
    for index, offset in enumerate(scene_offsets(durations, gap)[1:], start=1):
        label = "[x%d]" % index
        filters.append("%s[%d:v]xfade=transition=fade:duration=%.3f:offset=%.3f%s"
                       % (previous, index, gap, offset, label))
        previous = label
    filters.append(previous + "format=yuv420p[vout]")
    subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"] + inputs
        + ["-filter_complex", ";".join(filters), "-map", "[vout]",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
           "-pix_fmt", "yuv420p", "-r", str(FPS), out_path],
        check=True,
    )
    return out_path


def find_font_dir():
    for hint in FONT_FILE_HINTS:
        if os.path.exists(hint):
            return os.path.dirname(hint)
    return None


def mix_bgm(voice_path, bgm_path, out_path, volume=DEFAULT_BGM_VOLUME,
            fade_out=BGM_FADE_OUT):
    """Lay an instrumental bed far below the narration, fading out at the end."""
    total = probe_duration(voice_path)
    fade_start = max(total - fade_out, 0.0)
    graph = (
        "[1:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,"
        "volume=%.3f,atrim=0:%.3f,asetpts=N/SR/TB,"
        "afade=t=out:st=%.3f:d=%.3f[bg];"
        "[0:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo[voice];"
        "[voice][bg]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,"
        "loudnorm=I=-14:TP=-2.0:LRA=11[a]"
        % (volume, total, fade_start, fade_out)
    )
    subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
         "-i", voice_path, "-stream_loop", "-1", "-i", bgm_path,
         "-filter_complex", graph, "-map", "[a]",
         "-c:a", "aac", "-b:a", "160k", "-t", "%.3f" % total, out_path],
        check=True,
    )
    return out_path


def burn_and_mux(video_path, audio_path, ass_path, out_path):
    font_dir = find_font_dir()
    ass_filter = "ass=" + ass_path.replace("\\", "/").replace(":", "\\:")
    if font_dir:
        ass_filter += ":fontsdir=" + font_dir
    subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
         "-i", video_path, "-i", audio_path,
         "-vf", ass_filter,
         "-map", "0:v", "-map", "1:a",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
         "-pix_fmt", "yuv420p", "-r", str(FPS), "-threads", "2",
         "-c:a", "aac", "-b:a", "128k", "-shortest",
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

    Local scene images are stored relative to the repository root
    (assets/scenes/dorsiflexion/scene_1.png), so both the repo directory and
    the current working directory are tried before giving up.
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


# ---------------------------------------------------------------------------
# Upload state (skip a post that already went out as a short)
# ---------------------------------------------------------------------------
def _state_path(state_file=None):
    """Absolute path of the state file; relative paths are read from the repo."""
    path = str(state_file or DEFAULT_STATE_FILE)
    if os.path.isabs(path):
        return path
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), path)


def read_last_url(state_file=None):
    """The blog post URL already uploaded as a short ('' when none is recorded)."""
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


def download(url, out_path, timeout=60):
    response = requests.get(url, headers=UA, timeout=timeout)
    response.raise_for_status()
    with open(out_path, "wb") as handle:
        handle.write(response.content)
    return out_path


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
    """Reels caption: the short's title line, a blank line, then its description."""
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
def prepare_images(script, post, workdir, target=4):
    # 장면별 계획(visual_types/scene_queries/scene_prompts)이 있으면 문장 수만큼 1:1로 만든다.
    has_scene_plan = (any(scene_prompts_for(script)) or script.get("scene_queries")
                      or script.get("visual_types"))
    if has_scene_plan:
        images = build_scene_images(script, workdir)
        if images:
            diagrams = sum(1 for image in images if image.get("source") == "diagram")
            print("[Image] 문장별 장면 %d장 (AI 도해 %d컷, 스톡 %d장)"
                  % (len(images), diagrams, len(images) - diagrams))
            return images
    images = [dict(image) for image in script.get("images") or []]
    if not images and post:
        images = extract_post_images(post.get("html", ""))[:2]
    if len(images) < target:
        queries = script.get("image_queries") or []
        seen = {image["url"] for image in images}
        for extra in extra_images(queries, target - len(images)):
            if extra["url"] in seen:
                continue
            seen.add(extra["url"])
            images.append(extra)
    if not images:
        print("[Image] no photo found - rendering text-only background")
    return images[:max(target, len(images))]


def render(script, post, out_path, workdir, frame_path=None, bgm=None,
           bgm_volume=DEFAULT_BGM_VOLUME):
    sentences = script["sentences"]
    images = prepare_images(script, post, workdir)
    script["images"] = images
    if not images:
        images = [{"url": "", "credit": "", "fit": "cover"}]

    assignment = script.get("image_assignment") or []
    if len(assignment) != len(sentences):
        assignment = [index % len(images) for index in range(len(sentences))]
    script["image_assignment"] = assignment

    print("[1/5] narration (%d sentences)" % len(sentences))
    audio_paths, durations = [], []
    for index, sentence in enumerate(sentences):
        path = os.path.join(workdir, "tts_%02d.mp3" % index)
        tts_line(sentence, path)
        audio_paths.append(path)
        durations.append(probe_duration(path))
    total_speech = sum(durations)
    print("      speech %.1fs" % total_speech)

    starts, total = build_timeline(durations)
    cues = build_cues(durations, sentences, starts)

    gradient = None
    try:
        gradient = make_bottom_gradient(os.path.join(workdir, "gradient.png"))
    except Exception:
        gradient = None
    print("[2/5] scenes")
    # Each clip is longer than its narration by one gap for the first scene and
    # two gaps after it: the cross-fade eats one gap, so the video timeline keeps
    # the same length as the narration track (silence included).
    render_durations = [durations[0] + SCENE_GAP] + [d + 2 * SCENE_GAP for d in durations[1:]]
    offsets = scene_offsets(render_durations, SCENE_GAP)
    scene_paths = []
    for index, sentence in enumerate(sentences):
        image = images[assignment[index]]
        local = resolve_local_image(image.get("url"))
        if local is None and image.get("url"):
            local = download(image["url"], os.path.join(workdir, "img_%02d.jpg" % index))
        scene = os.path.join(workdir, "scene_%02d.mp4" % index)
        render_scene(local, render_durations[index], scene,
                     fit=image.get("fit", "cover"), zoom="in" if index % 2 == 0 else "out",
                     crop=image.get("crop", ""), gradient=gradient)
        scene_paths.append(scene)

    spans = [(start, start + length) for start, length in zip(offsets, render_durations)]
    credits = [images[assignment[index]].get("credit", "") for index in range(len(sentences))]
    ass_path = build_ass(cues, credits, spans, total, os.path.join(workdir, "subs.ass"))

    print("[3/5] cross-fades")
    base = merge_scenes(scene_paths, render_durations, os.path.join(workdir, "base.mp4"))

    print("[4/5] audio")
    audio = concat_audio(audio_paths, durations, os.path.join(workdir, "voice.m4a"))
    if bgm:
        audio = mix_bgm(audio, bgm, os.path.join(workdir, "voice_bgm.m4a"),
                        volume=bgm_volume)
        print("      BGM %.0f%%: %s" % (bgm_volume * 100, bgm))

    print("[5/5] burn subtitles + mux")
    burn_and_mux(base, audio, ass_path, out_path)
    if frame_path:
        extract_frame(out_path, frame_path, seconds=min(3.0, total / 3))
    return out_path


def build_parser():
    parser = argparse.ArgumentParser(description="Blog post -> Korean YouTube Short")
    parser.add_argument("--feed", default=DEFAULT_FEED)
    parser.add_argument("--post-index", type=int, default=0)
    parser.add_argument("--script", help="JSON script file (skips the text model)")
    parser.add_argument("--out", help="output mp4 path")
    parser.add_argument("--frame", help="output representative PNG path")
    parser.add_argument("--work-dir", help="scratch directory (kept for inspection)")
    parser.add_argument("--voice", default=DEFAULT_VOICE)
    parser.add_argument("--rate", default=DEFAULT_RATE)
    parser.add_argument("--bgm", default=DEFAULT_BGM,
                        help="instrumental bed mixed under the narration")
    parser.add_argument("--bgm-volume", type=float, default=DEFAULT_BGM_VOLUME,
                        help="BGM level relative to the narration (0.10-0.12)")
    parser.add_argument("--no-bgm", action="store_true", help="render without BGM")
    parser.add_argument("--dry-run", action="store_true", help="print the script and stop")
    parser.add_argument("--upload", action="store_true")
    parser.add_argument("--privacy", default="private",
                        choices=["private", "unlisted", "public"])
    parser.add_argument("--state-file", default=DEFAULT_STATE_FILE,
                        help="file remembering the blog post already turned into a short "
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
        print(json.dumps({"title": title, "sentences": script["sentences"],
                          "visual_types": script.get("visual_types", []),
                          "scene_prompts": script.get("scene_prompts", []),
                          "scene_queries": script.get("scene_queries", []),
                          "description": build_description(script)},
                         ensure_ascii=False, indent=2))
        return 0

    bgm = None if args.no_bgm else resolve_local_image(args.bgm)
    if not args.no_bgm and not bgm:
        print("[BGM] not found - rendering narration only: " + str(args.bgm))

    out_path = args.out or os.path.join("downloads", "short.mp4")
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    render(script, post, out_path, workdir, frame_path=args.frame,
           bgm=bgm, bgm_volume=args.bgm_volume)
    # render가 실제로 쓴 스톡 사진의 credit을 채운 뒤 설명을 만든다.
    description = build_description(script)
    meta_path = os.path.splitext(out_path)[0] + ".json"
    with open(meta_path, "w", encoding="utf-8") as handle:
        json.dump({"title": title, "description": description,
                   "tags": script.get("tags", []), "post_url": post["url"],
                   "images": script.get("images", [])}, handle, ensure_ascii=False, indent=2)
    print("[Done] " + out_path)
    print("[Meta] " + meta_path)

    if args.upload:
        url, data = upload_video(out_path, title, description,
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
                    reel_id = upload_reel(out_path, reels_caption(title, description))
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
