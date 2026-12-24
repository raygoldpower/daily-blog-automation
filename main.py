import os
import html as html_lib
import requests
import random
import time
from datetime import datetime
import json
import re

from topics_daily import DAILY_TOPICS

import indexing_api
import publish_gate
import quality_gate
from content_rules import BANNED_WORDS_RULE, find_banned_words

# 러너(GitHub Actions)는 기본이 UTC다. 발행 날짜·시각 계산이 한국시간으로 되게 고정한다.
import os as _os, time as _time
_os.environ.setdefault("TZ", "Asia/Seoul")
try:
    _time.tzset()
except AttributeError:
    pass


ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GROQ_MODEL = os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
UNSPLASH_ACCESS_KEY = os.environ.get("UNSPLASH_ACCESS_KEY", "")
PEXELS_API_KEY = os.environ.get("PEXELS_API_KEY", "")
PIXABAY_API_KEY = os.environ.get("PIXABAY_API_KEY", "")
GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "")
GOOGLE_REFRESH_TOKEN = os.environ.get("GOOGLE_REFRESH_TOKEN", "")
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")
FACEBOOK_PAGE_ID = os.environ.get("FACEBOOK_PAGE_ID", "")
FACEBOOK_ACCESS_TOKEN = os.environ.get("FACEBOOK_ACCESS_TOKEN", "")
BLOG_ID = "4393162034375416055"
# DRY_RUN=1 writes one generated article to a file and prints it, so the prompt
# can be reviewed before anything reaches the blog or SNS.
DRY_RUN = os.environ.get("DRY_RUN", "").strip().lower() in ("1", "true", "yes")
# 워크플로는 매시간 돌고, 이 시각(한국시간)이 지난 뒤 오늘 처음 도는 실행만 발행한다.
PUBLISH_TARGET = os.environ.get("BLOG1_TARGET", "08:00")
FORCE = publish_gate.force_from_env()

SPORT_EMOJI = {
    "Soccer": "⚽", "Basketball": "🏀", "Baseball": "⚾", "General": "🏆",
    "Muscle Science": "💪", "Rehab": "🩺", "Nutrition": "🥗", "Sports Psychology": "🧠",
    "Conditioning": "🔥", "Mobility": "🤸", "Physiology": "🫀", "Physical Therapy": "🏥",
    "Biomechanics": "⚙️", "Anatomy": "🦴", "Body Balance": "⚖️", "Sports Medicine": "🩻",
    "Cross-Sport": "🌐", "생활 통증": "🩺",
    "운동 이론": "📐", "근육과 관절 역학": "🔬", "식단과 회복": "🥗",
}

# One article belongs to exactly one of these. Pain signals stay the core of the
# blog, but training theory, joint mechanics and nutrition get equal room so a
# week of posts covers the whole subject, not only symptoms.
CATEGORIES = ["생활 통증", "운동 이론", "근육과 관절 역학", "식단과 회복"]

# Korean blog labels (the sport names in CHAINS/seeds stay English for logic).
SPORT_LABEL_KO = {
    "cross-sport": "교차 종목",
    "golf": "골프", "baseball": "야구", "tennis": "테니스", "volleyball": "배구",
    "badminton": "배드민턴", "swimming": "수영", "soccer": "축구", "basketball": "농구",
    "running": "달리기", "cycling": "사이클", "weightlifting": "역도", "desk work": "사무직",
}


def sport_label(name):
    key = (name or "").strip().lower()
    if not key:
        return ""
    if key in SPORT_LABEL_KO:
        return SPORT_LABEL_KO[key]
    return (name or "").strip().title()[:20]


# ---------------------------------------------------------------------------
# Everyday-signal topic system
#
# One post = one everyday signal (a pain, a posture, a foot / knee / hip / back
# / shoulder complaint), the movement principle behind it, a 10-second self
# check and a one-minute fix.  No more mechanical "sport A + sport B" pairing:
# readers did not feel those combinations, so the pool in topics_daily.py holds
# single, sharp, everyday complaints that fit the UM Sports world of feet,
# insoles, weight transfer and movement.
#
# Topics are never recycled: choose_topic() filters them against the live
# Blogger post list and the topic-id marker written into each post, and asks
# the LLM for a brand-new everyday signal once the seed pool runs out.
# ---------------------------------------------------------------------------


def _build_topics():
    series_counter = {}
    topics = []
    for seed in DAILY_TOPICS:
        topic = dict(seed)
        series = topic.get("series") or "생활 통증 신호"
        series_counter[series] = series_counter.get(series, 0) + 1
        topic["series"] = series
        topic["episode"] = series_counter[series]
        topic["topic_id"] = "daily-" + str(topic.get("slug") or series_counter[series])
        category = topic.get("category") or "생활 통증"
        if category not in CATEGORIES:
            category = "생활 통증"
        topic["category"] = category
        topic["sport"] = category
        labels = [category]
        for name in (topic.get("area"), topic.get("activity")):
            if name and name not in labels:
                labels.append(name)
        topic["labels"] = labels[:4]
        topic["sports"] = " · ".join(
            x for x in (topic.get("area"), topic.get("activity")) if x
        )
        topic["image_queries"] = topic.get("image_queries") or []
        topic["terms"] = sorted({
            word.lower()
            for query in topic["image_queries"]
            for word in query.split()
            if len(word) > 2
        })
        topic.setdefault("keyword", topic["title"])
        topic.setdefault("hook", topic["title"])
        topic.setdefault("check", "")
        topic.setdefault("reason", "")
        topic.setdefault("fix", [])
        topics.append(topic)
    return topics


TOPICS = _build_topics()

USED_TOPICS_FILE = "used_topics.json"
SERIES_LINKS_FILE = "series_links.json"

# Series names stay English inside the code (keys in series_links.json), but a
# Korean blog shows them in Korean.
SERIES_KO = {
    "Rotation Science": "회전 과학",
    "Overhead Science": "머리 위 동작 과학",
    "Landing Science": "착지 과학",
    "Sprint Science": "전력 질주 과학",
    "Calf and Achilles": "종아리와 아킬레스",
    "Change of Direction": "방향 전환",
    "Hip Hinge": "힙 힌지",
    "Breathing and Bracing": "호흡과 브레이싱",
    "Elbow and Grip": "팔꿈치와 그립",
    "Ankle Mobility": "발목 가동성",
    "Single-Leg Balance": "한 발 서기",
    "Head and Neck": "머리와 목",
}


def series_display_name(series):
    series = (series or "").strip()
    return SERIES_KO.get(series, series)


def load_series_links():
    try:
        with open(SERIES_LINKS_FILE, "r") as f:
            return json.load(f)
    except Exception:
        return {}


def save_series_link(series, episode, title, url):
    links = load_series_links()
    if series not in links:
        links[series] = {}
    links[series][str(episode)] = {"title": title, "url": url}
    try:
        with open(SERIES_LINKS_FILE, "w") as f:
            json.dump(links, f, ensure_ascii=False)
        print("[Series Link] Saved: " + series + " episode " + str(episode))
    except Exception as e:
        print("[Series Link] Save failed: " + str(e))


def get_series_nav_html(topic):
    series = topic.get("series", "")
    episode = topic.get("episode", 1)
    if not series:
        return ""
    links = load_series_links()
    series_data = links.get(series, {})
    prev_html = ""
    next_html = ""
    prev_ep = str(episode - 1)
    if prev_ep in series_data:
        prev = series_data[prev_ep]
        prev_html = (
            '<a href="' + prev["url"] + '" style="display:flex;align-items:center;'
            'text-decoration:none;color:#1565c0;font-size:14px;font-weight:600;">'
            '◀ 이전 글: ' + prev["title"] + '</a>'
        )
    next_ep = str(episode + 1)
    if next_ep in series_data:
        nxt = series_data[next_ep]
        next_html = (
            '<a href="' + nxt["url"] + '" style="display:flex;align-items:center;'
            'text-decoration:none;color:#1565c0;font-size:14px;font-weight:600;">'
            '다음 글: ' + nxt["title"] + ' ▶</a>'
        )
    if not prev_html and not next_html:
        return ""
    html = (
        '<div style="background:#f0f4ff;border:2px solid #1565c0;border-radius:12px;'
        'padding:20px 24px;margin:40px 0;">'
        '<p style="font-weight:700;font-size:15px;color:#1565c0;margin-bottom:14px;">'
        '📚 ' + html_lib.escape(series_display_name(series)) + ' 시리즈의 다른 글</p>'
        '<div style="display:flex;flex-direction:column;gap:10px;">'
    )
    if prev_html:
        html += '<div>' + prev_html + '</div>'
    if next_html:
        html += '<div>' + next_html + '</div>'
    html += '</div></div>\n'
    return html


DEDUPE_THRESHOLD = 0.6
# The blog already has 500+ posts, so read every live title (150 per page).
MAX_POST_TITLE_LOOKUP = 2000
MAX_USED_TOPICS = 600

STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "with", "your", "you",
    "is", "are", "it", "that", "this", "when", "why", "how", "not", "no", "but", "at",
    "from", "by", "as", "be", "its", "they", "their", "same", "one", "two", "all", "more",
    "than", "both", "can", "into", "out", "up", "down", "get", "got", "have", "has", "was",
    "were", "will", "would", "could", "should", "there", "these", "those", "about", "over",
    # Korean function words (titles are Korean now)
    "그리고", "하지만", "그래서", "때문에", "위한", "대한", "이런", "그런", "저런",
    "있는", "없는", "하는", "것은", "것이", "수가", "수도", "정도", "경우", "때문",
}

HANGUL_RE = re.compile(r"[\uac00-\ud7a3]")


def normalize_text(value):
    value = (value or "").lower()
    value = re.sub(r"[^0-9a-z\uac00-\ud7a3\s]", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def title_tokens(value):
    tokens = set()
    for token in normalize_text(value).split():
        if token in STOPWORDS:
            continue
        # Korean words are often two syllables ("무릎", "허리"), so keep them.
        if len(token) > 2 or (len(token) == 2 and HANGUL_RE.search(token)):
            tokens.add(token)
    return tokens


def title_similarity(a, b):
    ta, tb = title_tokens(a), title_tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / float(len(ta | tb))


def is_duplicate_title(title, existing_titles, threshold=DEDUPE_THRESHOLD):
    """True if the title is the same topic as anything already published/queued."""
    norm = normalize_text(title)
    if not norm:
        return True
    for existing in existing_titles or []:
        other = normalize_text(existing)
        if not other:
            continue
        if norm == other:
            return True
        if len(norm) > 25 and len(other) > 25 and (norm in other or other in norm):
            return True
        if title_similarity(title, existing) >= threshold:
            return True
    return False


def load_used_topics():
    try:
        with open(USED_TOPICS_FILE, "r") as f:
            data = json.load(f)
        if isinstance(data, list):
            return [str(item) for item in data if item]
    except Exception:
        pass
    return []


def save_used_topic(title):
    title = (title or "").strip()
    if not title:
        return
    used = load_used_topics()
    if title not in used:
        used.append(title)
    if len(used) > MAX_USED_TOPICS:
        used = used[-MAX_USED_TOPICS:]
    try:
        with open(USED_TOPICS_FILE, "w") as f:
            json.dump(used, f, ensure_ascii=False, indent=1)
    except Exception as e:
        print("[Dedup] Save failed: " + str(e))


def get_blogger_post_titles(max_titles=MAX_POST_TITLE_LOOKUP):
    """Look up titles of posts already live on Blogger (dedupe safety net).

    Falls back to an empty list on any failure so the run still dedupes
    against used_topics.json and never dies because of this lookup.
    """
    if not (GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET and GOOGLE_REFRESH_TOKEN):
        print("[Dedup] Google OAuth env missing - using used_topics.json only")
        return []
    try:
        access_token = get_access_token()
    except Exception as e:
        print("[Dedup] Blogger title lookup skipped: " + str(e))
        return []

    titles = []
    page_token = None
    pages = 0
    url = "https://www.googleapis.com/blogger/v3/blogs/" + BLOG_ID + "/posts"
    # Blogger returns at most 150 posts per page; 100 is safe on every API version.
    while len(titles) < max_titles and pages < 25:
        pages += 1
        params = {
            "maxResults": min(100, max_titles - len(titles)),
            "status": "live",
            "fields": "items(title),nextPageToken",
        }
        if page_token:
            params["pageToken"] = page_token
        try:
            response = requests.get(
                url,
                headers={"Authorization": "Bearer " + access_token},
                params=params,
                timeout=20,
            )
        except Exception as e:
            print("[Dedup] Blogger title lookup failed: " + str(e))
            break
        if response.status_code != 200:
            print("[Dedup] Blogger title lookup failed: HTTP " + str(response.status_code))
            break
        data = response.json()
        for item in data.get("items", []):
            post_title = (item.get("title") or "").strip()
            if post_title:
                titles.append(post_title)
        page_token = data.get("nextPageToken")
        if not page_token:
            break

    print("[Dedup] Loaded " + str(len(titles)) + " published titles from Blogger")
    return titles


def get_recent_posts_by_label(label, limit=2, exclude_title="", access_token=None):
    """같은 라벨의 최근 글(내부 링크용). 실패하면 빈 목록을 돌려준다.

    2026-12-15 점검: 최근 글 본문에 내부 링크가 한 개도 없었다(시리즈 이전·다음 글도
    series_links.json 이 저장되지 않아 늘 비어 있었다). 같은 라벨의 최근 글로
    크롤러가 옛 글까지 따라가게 하고, 읽는 사람에게도 다음 읽을거리를 준다.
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
    heading = "📎 " + (html_lib.escape(label) + " " if label else "") + "다른 글도 보세요"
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


def get_blogger_last_published(access_token=None):
    """가장 최근에 발행한 글의 발행 시각(aware datetime).

    글 목록 API 는 발행 시각 순으로 돌려준다. 글이 없거나 조회에 실패하면
    None 을 돌려주고, 부르는 쪽이 '오늘 발행 여부를 모른다'로 처리한다.
    """
    if access_token is None:
        if not (GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET and GOOGLE_REFRESH_TOKEN):
            print("[Gate] Google OAuth env missing - publish time lookup skipped")
            return None
        try:
            access_token = get_access_token()
        except Exception as e:
            print("[Gate] Publish time lookup skipped: " + str(e))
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
        print("[Gate] Publish time lookup failed: " + str(e))
        return None
    if response.status_code != 200:
        print("[Gate] Publish time lookup failed: HTTP " + str(response.status_code))
        return None
    items = response.json().get("items") or []
    if not items:
        return None
    published = publish_gate.parse_iso_datetime(items[0].get("published", ""))
    if published is None:
        print("[Gate] Publish time unreadable: " + str(items[0].get("published")))
    return published


def published_today_kst(now=None, last_published=None):
    """오늘(한국시간) 이미 글이 올라갔는가. 확인할 수 없으면 None.

    None 이면 게이트는 발행하지 않고 다음 정시 실행에서 다시 확인한다.
    """
    last = last_published if last_published is not None else get_blogger_last_published()
    if last is None:
        print("[Gate] 최근 발행 시각을 확인하지 못했습니다 - 이번 실행은 발행하지 않고 다음 실행에서 다시 확인합니다")
        return None
    today = publish_gate.now_kst(now).date()
    if publish_gate.date_kst(last) != today:
        return False
    # 타비 예약 글(구름이 발행, topic-id 표식 없음)이 오늘 있어도 자동 글은 나간다.
    # 오늘 글 중 자동 글 표식이 있는 것만 '오늘 발행'으로 센다.
    try:
        token = get_access_token()
        r = requests.get(
            "https://www.googleapis.com/blogger/v3/blogs/" + BLOG_ID + "/posts",
            headers={"Authorization": "Bearer " + token},
            params={"maxResults": 5, "status": "live", "orderBy": "published",
                    "fetchBodies": "true", "fields": "items(published,content)"},
            timeout=20)
        if r.status_code != 200:
            return True
        for item in r.json().get("items") or []:
            pub = publish_gate.parse_iso_datetime(item.get("published", ""))
            if pub and publish_gate.date_kst(pub) == today and extract_topic_id(item.get("content", "")):
                return True
        return False
    except Exception:
        return True


def should_publish_now(now=None, force=None, scheduled=None, published_today=None,
                       last_published=None):
    """발행 게이트 판정: (실행해도 되는가). 로그를 한 줄 남긴다.

    테스트에서 시각과 오늘 발행 여부를 직접 넣을 수 있게 열어 둔다.
    """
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
        label="블로그1",
    )


TOPIC_ID_MARKER = "topic-id:"


def extract_topic_id(post_html):
    """Read the hidden topic id that every generated post carries."""
    match = re.search(r"<!--\s*" + TOPIC_ID_MARKER + r"\s*([A-Za-z0-9_.-]+)\s*-->", post_html or "")
    return match.group(1) if match else ""


def get_blogger_topic_ids(max_posts=200):
    """Topic ids of recently published posts (survives a lost used_topics.json)."""
    if not (GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET and GOOGLE_REFRESH_TOKEN):
        return set()
    try:
        access_token = get_access_token()
    except Exception as e:
        print("[Dedup] Topic id lookup skipped: " + str(e))
        return set()

    ids = set()
    page_token = None
    fetched = 0
    url = "https://www.googleapis.com/blogger/v3/blogs/" + BLOG_ID + "/posts"
    while fetched < max_posts:
        params = {
            "maxResults": min(100, max_posts - fetched),
            "status": "live",
            "fetchBodies": "true",
            "fields": "items(content),nextPageToken",
        }
        if page_token:
            params["pageToken"] = page_token
        try:
            response = requests.get(
                url,
                headers={"Authorization": "Bearer " + access_token},
                params=params,
                timeout=30,
            )
        except Exception as e:
            print("[Dedup] Topic id lookup failed: " + str(e))
            break
        if response.status_code != 200:
            print("[Dedup] Topic id lookup failed: HTTP " + str(response.status_code))
            break
        data = response.json()
        items = data.get("items", [])
        fetched += len(items)
        for item in items:
            topic_id = extract_topic_id(item.get("content", ""))
            if topic_id:
                ids.add(topic_id)
        page_token = data.get("nextPageToken")
        if not page_token or not items:
            break

    print("[Dedup] Found " + str(len(ids)) + " published topic ids in the last " + str(fetched) + " posts")
    return ids


def choose_topic(existing_titles=None, existing_topic_ids=None):
    """Pick a cross-sport topic that has never been published.

    Order: unused seed topic -> fresh LLM-generated topic -> error (never repeat).
    """
    blocked = [t for t in (list(existing_titles or []) + load_used_topics()) if t]
    used_ids = set(existing_topic_ids or [])
    candidates = [
        t for t in TOPICS
        if t.get("topic_id") not in used_ids and not is_duplicate_title(t["title"], blocked)
    ]
    random.shuffle(candidates)
    if candidates:
        print("[Dedup] " + str(len(candidates)) + " unused seed topics available")
        return candidates[0]

    print("[Dedup] All seed topics used - asking the LLM for a new topic")
    generated = generate_topic_with_llm(blocked)
    if generated:
        return generated
    raise Exception("No unused topic left and LLM topic generation failed")


# kept as an alias so older callers/tests keep working
def pick_topic(existing_titles=None, existing_topic_ids=None):
    return choose_topic(existing_titles, existing_topic_ids)


def get_access_token():
    print("[Auth] Requesting Google Access Token...")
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
        raise Exception("Token request failed: " + response.text)
    print("[Auth] Done!")
    return response.json()["access_token"]


def generate_with_claude(prompt, max_tokens=4000, temperature=0.7):
    print("[AI] Calling Claude...")
    response = requests.post(
        "https://api.anthropic.com/v1/messages",
        headers={
            "x-api-key": ANTHROPIC_API_KEY,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json"
        },
        json={
            "model": "claude-sonnet-4-6",
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": [{"role": "user", "content": prompt}]
        },
        timeout=300
    )
    if response.status_code != 200:
        raise Exception("Claude error: " + str(response.status_code) + " " + response.text[:200])
    return response.json()["content"][0]["text"]


def generate_with_gemini(prompt, max_tokens=4000, temperature=0.7):
    print("[AI] Calling Gemini...")
    response = requests.post(
        "https://generativelanguage.googleapis.com/v1beta/models/" + GEMINI_MODEL + ":generateContent",
        params={"key": GEMINI_API_KEY},
        json={
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"maxOutputTokens": max_tokens, "temperature": temperature},
        },
        timeout=300
    )
    if response.status_code != 200:
        raise Exception("Gemini error: " + str(response.status_code) + " " + response.text[:200])
    candidates = response.json().get("candidates", [])
    if not candidates:
        raise Exception("Gemini returned no candidates")
    parts = candidates[0].get("content", {}).get("parts", [])
    text_value = "".join(p.get("text", "") for p in parts)
    if not text_value.strip():
        raise Exception("Gemini returned empty text")
    return text_value


def generate_with_groq(prompt, max_tokens=4000, temperature=0.7):
    print("[AI] Calling Groq...")
    response = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": "Bearer " + GROQ_API_KEY, "Content-Type": "application/json"},
        json={
            "model": GROQ_MODEL,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": [{"role": "user", "content": prompt}],
        },
        timeout=180
    )
    if response.status_code != 200:
        raise Exception("Groq error: " + str(response.status_code) + " " + response.text[:200])
    return response.json()["choices"][0]["message"]["content"]


def generate_text(prompt, max_tokens=4000, temperature=0.7):
    """Generate text with the first provider that answers (Claude, Gemini, Groq)."""
    errors = []
    providers = []
    if ANTHROPIC_API_KEY:
        providers.append(("Claude", generate_with_claude))
    if GEMINI_API_KEY:
        providers.append(("Gemini", generate_with_gemini))
    if GROQ_API_KEY:
        providers.append(("Groq", generate_with_groq))
    if not providers:
        raise Exception("No LLM API key set (ANTHROPIC_API_KEY / GEMINI_API_KEY / GROQ_API_KEY)")
    for name, handler in providers:
        try:
            return handler(prompt, max_tokens=max_tokens, temperature=temperature)
        except Exception as e:
            errors.append(name + ": " + str(e))
            print("[AI] " + name + " failed: " + str(e)[:160])
    raise Exception("All LLM providers failed: " + " | ".join(errors)[:400])


def extract_json_object(raw):
    if not raw:
        return None
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except Exception:
        return None


def generate_topic_with_llm(existing_titles):
    """Ask the LLM for one new topic (used once the seed pool runs out).

    The pool mixes four categories, so a generated topic has to be as deep as a
    seed: a principle, a concrete prescription and a nutrition fact.
    """
    recent = [t for t in existing_titles if t][:60]
    existing_block = "\n".join("- " + t for t in recent) if recent else "(없음)"
    prompt = (
        "당신은 운동 이론·해부·영양 팩트를 다루는 한국어 블로그의 글감을 기획합니다.\n"
        "아래 네 카테고리 중 하나를 골라, 다른 곳에서 보기 힘든 각도의 새 글감 하나를 만드세요:\n"
        "1) 생활 통증 - 일상에서 겪는 신호와 그 원인, 해결 동작\n"
        "2) 운동 이론 - 점진적 과부하, 반복수·강도, 템포, 볼륨, 휴식, 주기화 같은 트레이닝 원리\n"
        "3) 근육과 관절 역학 - 길이-장력, 힘-속도, 힘줄 탄성, 지레 팔, 협응 같은 원리\n"
        "4) 식단과 회복 - 단백질·탄수화물·수분·수면을 운동 수행과 회복에 연결\n\n"
        "좋은 예: '같은 무게로 석 달을 들면 몸도 그대로일 때', '무게를 내리는 3초가 근육을 키울 때', "
        "'운동 전 탄수화물을 언제 먹어야 하는지'.\n"
        "금지: 두 종목을 억지로 엮는 제목, 전문 용어 나열, 진단이나 낫는다는 약속, 지어낸 논문·통계, "
        "이미 있는 주제의 말 바꾸기.\n\n"
        "제목은 45자 이내의 자연스러운 한국어 한 문장, 검색어는 2~4단어 한국어.\n"
        "hook은 독자가 첫 문장에서 바로 얻을 한 줄 결론입니다.\n"
        "theory는 이 글의 중심 원리 2~3문장(팩트만, 같은 말 반복 없이).\n"
        "check는 지금 10초 안에 해볼 수 있는 자가 체크 한 줄입니다.\n"
        "exercises는 표에 넣을 운동 정확히 3줄, 각 줄은 '운동|세트·횟수|목표 부위|왜 효과가 있나' 형식입니다.\n"
        "nutrition은 이 주제에 맞는 영양·회복 팩트 2문장, 구체적인 숫자 포함입니다.\n"
        "mistake는 흔한 실수 2개, fix는 바로 할 동작 1~2개입니다.\n"
        "image_queries는 무료 스톡사진 검색어 정확히 2개(영어, 구체적인 장면).\n\n"
        "이미 발행한 주제는 재사용하거나 살짝 바꿔 쓰지 마세요:\n"
        + existing_block + "\n\n"
        "JSON 객체만 그대로 출력하세요. 마크다운 울타리 없이, 키는 이렇게:\n"
        '{"title": "한국어 제목", "keyword": "한국어 검색어", "category": "운동 이론", '
        '"series": "트레이닝 원리", "area": "전신", "activity": "헬스", '
        '"signal": "독자가 겪는 상황 한 문장", "hook": "한 줄 결론", '
        '"theory": "중심 원리 2~3문장", "check": "10초 자가 체크 한 줄", '
        '"reason": "쉬운 이유 1~2문장", "fix": ["동작 1", "동작 2"], '
        '"exercises": ["운동|세트·횟수|목표 부위|왜", "운동|...", "운동|..."], '
        '"nutrition": "영양·회복 팩트 2문장", "mistake": ["실수 1", "실수 2"], '
        '"image_queries": ["scene query", "fix query"]}'
    )
    try:
        raw = generate_text(prompt, max_tokens=2000, temperature=0.9)
    except Exception as e:
        print("[Topic] LLM generation failed: " + str(e))
        return None

    data = extract_json_object(raw)
    if not isinstance(data, dict):
        print("[Topic] LLM response was not valid JSON")
        return None

    title = str(data.get("title", "")).strip()
    keyword = str(data.get("keyword", "")).strip()
    hook = str(data.get("hook", "")).strip()
    check = str(data.get("check", "")).strip()
    reason = str(data.get("reason", "")).strip()
    signal = str(data.get("signal", "")).strip()
    theory = str(data.get("theory", "")).strip()
    nutrition = str(data.get("nutrition", "")).strip()
    category = str(data.get("category", "") or "생활 통증").strip()
    if category not in CATEGORIES:
        category = "생활 통증"
    series = str(data.get("series", "") or "생활 통증 신호").strip()
    area = str(data.get("area", "") or series).strip()
    activity = str(data.get("activity", "") or "").strip()
    queries = [q.strip() for q in data.get("image_queries", []) if isinstance(q, str) and q.strip()]
    fixes = [f.strip() for f in data.get("fix", []) if isinstance(f, str) and f.strip()]
    exercises = [x.strip() for x in data.get("exercises", []) if isinstance(x, str) and x.strip()]
    mistakes = [m.strip() for m in data.get("mistake", []) if isinstance(m, str) and m.strip()]

    if not title or is_duplicate_title(title, existing_titles):
        print("[Topic] LLM topic rejected (empty or duplicate)")
        return None
    if not (hook and check and theory and fixes and queries):
        print("[Topic] LLM topic rejected (missing hook/check/theory/fix/image queries)")
        return None
    if len(title) > 60:
        print("[Topic] LLM topic rejected (title too long)")
        return None

    labels = [category]
    for name in (area, activity):
        if name and name not in labels:
            labels.append(name)

    topic = {
        "title": title,
        "keyword": keyword or title,
        "sport": category,
        "category": category,
        "series": series,
        "episode": 1,
        "area": area,
        "activity": activity,
        "labels": labels[:4],
        "sports": " · ".join(x for x in (area, activity) if x),
        "signal": signal,
        "hook": hook,
        "theory": theory,
        "check": check,
        "reason": reason,
        "nutrition": nutrition,
        "mistake": mistakes[:3],
        "fix": fixes[:2],
        "exercises": exercises[:3],
        "image_queries": queries[:2],
        "terms": sorted({
            word.lower()
            for query in queries[:2]
            for word in query.split()
            if len(word) > 2
        }),
        "topic_id": "llm-" + datetime.now().strftime("%Y%m%d%H%M%S"),
    }
    print("[Topic] LLM generated: " + title)
    return topic


BODY_MIN_CHARS = 1800
BODY_MAX_CHARS = 2800
# The prompt asks for 2,300~2,600 chars with 1,800~2,800 allowed (기준 v2).
# A finished piece inside this slightly wider band is accepted; outside it the piece
# is rewritten once and, if it still misses, regenerated once and then NOT published.
# 허용 하한은 v2 밴드 그대로 1,800자 — 하한에 딱 맞춘 짧은 글을 막는다(REPORT 3-3 (c)).
BODY_ACCEPT_MIN = 1800
BODY_ACCEPT_MAX = 3050
BODY_MARKER_RE = re.compile(r"\[(?:/?)(?:KEY|TABLE_START|TABLE_END|SUMMARY_START|SUMMARY_END)\]")


def body_char_count(body):
    """Visible character count: spaces included, layout markers excluded."""
    text = BODY_MARKER_RE.sub("", body or "")
    text = re.sub(r"(?m)^#{2,3}\s+", "", text)
    text = text.replace("☐", "").replace("□", "")
    return len(text)


EXERCISE_NAME_RULES = (
    "## 표에 쓸 이름(검색되는 공인 명칭)\n"
    "- '운동' 열은 유튜브·구글에 그대로 검색해 영상을 찾을 수 있는 공인 운동 명칭만 적습니다. "
    "표의 이름만 보고 따라 할 수 있어야 합니다.\n"
    "  좋은 예: 사이드 레그 레이즈, 클램셸, 글루트 브릿지, 버드독, 고블릿 스쿼트, 루마니안 데드리프트, "
    "페이스 풀, 밴드 풀 어파트, 데드행, 카프 레이즈, 친 턱, 흉추 신전\n"
    "- 이름은 한국에서 실제로 검색되는 표기로 적습니다. 한글 이름이 더 널리 쓰이면 한글"
    "(족저근막 스트레칭, 종아리 스트레칭, 발목 돌리기), 외래어가 그대로 굳었으면 그 표기"
    "(사이드 레그 레이즈, 페이스 풀, 카프 레이즈, 토우 레이즈). 발음만 옮긴 어색한 이름"
    "('플랜타 패시아 스트레칭' 같은 표기)은 쓰지 않습니다.\n"
    "- 동작을 풀어 쓴 말은 운동 이름이 아닙니다. '옆으로 누워 다리 들기', '팔꿈치 벌려 어깨 뒤로 모으기', "
    "'서서 체중 이동하기', '의자 등받이 가슴 펴기'처럼 적지 말고, 같은 동작의 공인 명칭"
    "(사이드 레그 레이즈, 밴드 풀 어파트, 웨이트 시프트, 흉추 신전)으로 바꿔 적습니다.\n"
    "- '목표 부위' 열은 정확한 해부학 근육·관절 명칭을 씁니다: 중둔근, 소둔근, 대둔근, 대퇴사두근, 햄스트링, "
    "광배근, 대흉근, 삼각근, 능형근, 중부 승모근, 하부 승모근, 척추기립근, 요방형근, 복횡근, 전경골근, "
    "비복근, 가자미근, 아킬레스건. '골반 바깥쪽 근육', '등 중간 근육', '어깨 뒤'처럼 두루뭉술하게 쓰지 않습니다.\n"
    "- 쉬운 풀이는 '왜 효과가 있나' 열과 표 아래 문장이 맡습니다. 표의 두 열은 검색되는 이름만 남깁니다.\n"
)


def build_article_prompt(topic):
    """Prompt for one theory-backed Korean training article (1,800~2,800 chars)."""
    fixes = topic.get("fix") or []
    exercises = topic.get("exercises") or []
    if exercises:
        prescription = (
            "이 주제의 운동 처방(표에 이 동작과 수치를 살려 반영):\n"
            + "\n".join("- " + row for row in exercises) + "\n"
        )
    else:
        prescription = (
            "표에 넣을 동작 힌트(아래 문장은 동작을 알아보게 하는 설명입니다. 표의 '운동' 열에는 "
            "이 설명을 그대로 옮기지 말고 같은 동작의 공인 운동 명칭으로 바꿔 적습니다):\n"
            + ("\n".join("- " + row for row in fixes) if fixes else "- 주제에 맞는 기본 동작 3개")
            + "\n세 줄이 필요하니 이 주제에 맞는 동작을 골라 공인 명칭으로 하나 더 적습니다.\n"
        )
    nutrition = topic.get("nutrition") or (
        "이 주제에 맞는 단백질 양·탄수화물 타이밍·수분·수면 중 두 가지를 숫자와 함께 씁니다."
    )
    mistakes = topic.get("mistake") or []
    mistake_hint = (
        "다룰 실수: " + " / ".join(mistakes) + "\n" if mistakes else ""
    )
    theory = topic.get("theory") or topic.get("reason") or ""
    table_head = topic.get("table_head") or "운동|세트·횟수|목표 부위|왜 효과가 있나"
    table_tip = (
        "무엇을|언제·얼마나|목표|왜 효과가 있나"
        if table_head.startswith("무엇을")
        else "운동|세트·횟수|목표 부위|왜 효과가 있나"
    )
    table_item = "오늘 실천할 것" if table_tip.startswith("무엇을") else "오늘 할 운동"
    exercise_table = table_head.startswith("운동")
    naming_rules = EXERCISE_NAME_RULES + "\n" if exercise_table else ""
    naming_cell_line = (
        "   '운동'과 '목표 부위' 칸은 위 표 이름 규칙대로만 적습니다(서술형 풀이 금지).\n"
        if exercise_table else ""
    )
    return (
        "당신은 운동 생리학과 재활을 함께 공부해 온 트레이너입니다.\n"
        "일반인이 읽고 바로 쓸 수 있도록 운동 이론·해부·영양 팩트를 구체적인 운동법으로 연결해 씁니다.\n"
        "옆에서 설명해 주듯 다정하게 쓰되 내용은 전문가 수준으로 깊게 씁니다. "
        "제목과 본문은 전부 자연스러운 한국어입니다.\n\n"
        "## 이 글의 각도\n"
        "주제: " + topic["title"] + "\n"
        "독자가 겪는 상황: " + topic.get("signal", "") + "\n"
        "첫 문장에서 던질 결론 팩트: " + topic.get("hook", "") + "\n"
        "설명할 이론·원리: " + theory + "\n"
        "10초 자가 체크: " + topic.get("check", "") + "\n"
        + prescription
        + "영양·회복 팩트: " + nutrition + "\n"
        + mistake_hint
        + naming_rules
        + "\n## 구성(소제목 순서 고정, 소제목은 '## '로 시작)\n"
        "1) 도입 - 소제목 없이 2~3문장. 첫 문장은 질문이 아니라 결론 팩트로 시작합니다. "
        "('~하신 적 있으신가요?', '~하는 분들이 많습니다'처럼 돌려 말하는 도입 금지) "
        "이어서 독자가 그 상황을 겪는 순간을 한 문장으로 짚어 공감을 만듭니다.\n"
        "2) ## 왜 몸은 이렇게 반응하는가 - 해부와 역학\n"
        "   3~4문단, 문단마다 2~3문장. 어떤 근육과 관절이 어떤 순서로 힘을 만들고 전달하는지, "
        "어디서 힘이 새는지 설명합니다. 근육·관절은 정확한 한국어 해부학 명칭"
        "(예: 중둔근, 하부 승모근, 광배근, 대퇴사두근)으로 쓰고 처음 한 번만 짧게 풀어 주며, "
        "'엉덩이 옆 근육', '등 중간 마디'처럼 두루뭉술하게 대신하지 않습니다. "
        "이 원리를 한 문장으로 [KEY]여기에 한 문장[/KEY]처럼 넣습니다.\n"
        "3) ## 이론이 운동이 되는 지점\n"
        "   2~3문단. 위 원리가 자세·각도·템포·순서에서 어떻게 나타나는지, 그래서 무엇을 어떻게 바꾸는지 씁니다. "
        "추상적인 설명으로 끝내지 말고 각도(도), 초, 몸무게 대비 비율 같은 수치나 몸에서 느껴지는 감각으로 알려 줍니다.\n"
        "4) ## " + table_item + " 3가지\n"
        "   한 줄 소개 뒤에 표를 넣습니다:\n"
        "   [TABLE_START]\n"
        "   " + table_head + "\n"
        + naming_cell_line
        + "   (세 줄, 첫 줄은 그대로, 각 칸은 30자 이내, 수량은 '3세트 10회, 3초 내리기'나 '운동 90분 전 40g'처럼 구체적으로)\n"
        "   [TABLE_END]\n"
        "   표 아래에 각 항목의 감각 포인트를 1~2문장.\n"
        "5) ## 자주 하는 실수\n"
        "   '• '로 시작하는 불릿 2~3개, 한 줄에 45자 이내. 무엇이 왜 문제인지까지 한 줄에 담습니다.\n"
        "6) ## 먹는 것과 회복\n"
        "   3~4문장. 위에서 이미 쓴 수치와 원리는 다시 쓰지 말고, 아직 다루지 않은 회복 요소"
        "(수분·나트륨, 수면, 보충제, 음주 중)만 새로 꺼냅니다. 단백질 양(체중 1kg당 g), 탄수화물 타이밍 같은 "
        "숫자를 넣되 널리 알려진 범위만 '보통', '대략'으로 쓰고 연구 이름·논문·통계 수치를 지어내지 않습니다.\n"
        "7) ## 10초 자가 체크\n"
        "   '☐ '로 시작하는 한 줄과, 그 체크가 왜 의미 있는지 1~2문장.\n"
        "8) [SUMMARY_START] 세 줄(각 60자 이내, 마지막 줄은 '내일 무엇을 하면 되는지' 한 줄) [SUMMARY_END]\n\n"
        "## 분량(반드시 지킬 것)\n"
        "- 본문 전체: 목표 2,300~2,600자(허용 1,800~2,800자). 하한에 맞춘 짧은 글은 반려됩니다.\n"
        "- 문단은 2~3문장. 네 문장 넘게 이어 붙이지 않습니다.\n"
        "- 도입부 채우기, 하려는 말 미리 요약하기, '오늘날 ~한 시대에' 같은 상투구 금지.\n\n"
        "## 말투\n"
        "- 친근한 구어체 존댓말: '~해 보세요', '~거든요', '~죠'.\n"
        "- 번역투 금지: '~에 있어서', '~하는 것이 중요합니다', '이렇습니다', '~할 수 있습니다'를 반복하지 않습니다.\n"
        "- 괄호 안 영문 표기 금지. '어깨 외회전(external rotation)' 대신 '어깨 바깥 돌림'처럼 한국어 일상어로 씁니다.\n"
        "- 같은 원리를 다른 문장으로 두 번 설명하지 않습니다. 각 소제목은 새 정보만 담고, "
        "요약은 본문을 다시 옮겨 적지 않습니다.\n"
        "- 도입의 결론 팩트와 [KEY] 문장은 서로 다른 내용이어야 합니다([KEY]는 원리를 한 문장으로 "
        "압축한 것이고, 도입 팩트를 다시 쓰는 자리가 아닙니다).\n"
        "- '자주 하는 실수'는 원리 설명을 되풀이하지 말고, 오늘 바로 고칠 수 있는 행동(각도·횟수·순서)만 씁니다.\n"
        "- 3줄 요약의 마지막 줄은 요약이 아니라 '내일 무엇을 하면 되는지' 한 줄로 맺습니다.\n"
        "- '~입니다'로 끝나는 문장을 세 번 연달아 쓰지 말고 문장 길이를 섞습니다.\n"
        "- 광고 문구 금지: '지금 끝낼게요', '알려드립니다', '하나로 정리해 드립니다' 같은 말로 독자를 끌지 않습니다.\n"
        "- 영어를 그대로 옮긴 말('근단백질')보다 풀어 쓴 말('근육 단백질')을 씁니다.\n\n"
        "## 금지\n"
        "- 지어낸 환자·이름·클리닉 장면, 지어낸 연구·논문·통계 금지. '여러 연구를 보면'처럼 인용하는 척도 하지 않습니다.\n"
        "- 확인되지 않은 통설을 단정하지 않습니다. ('차가운 음료는 흡수가 느리다', '밤에 먹으면 살이 된다'처럼 "
        "널리 퍼졌지만 근거가 약한 말) 확실한 내용만 씁니다.\n"
        "- 진단이나 낫는다는 약속·가짜 경력 금지. 날카로운 통증·저림·점점 심해지는 붓기가 있으면 "
        "전문가에게 보라고 안내합니다.\n"
        "- 이모지, 번호 소제목, '[🦴 ...]' 같은 괄호 소제목 금지.\n"
        "- " + BANNED_WORDS_RULE + "\n"
        "- 이미지에 대해 설명하거나 요청하지 않습니다. 이미지는 따로 1장 붙습니다.\n\n"
        "핵심 검색어('" + topic.get("keyword", "") + "')는 첫 두 문장 안에 한 번, "
        "'이론이 운동이 되는 지점' 문단의 첫 문장에 한 번 넣습니다. "
        "소제목 문구는 위에 적힌 그대로 쓰고 검색어를 소제목에 끼워 넣지 않습니다.\n\n"
        "카테고리: " + topic.get("sport", "생활 통증") + "\n\n"
        "출력 형식(정확히 이대로):\n"
        "Title: (검색에 잘 걸리는 한국어 제목, 45자 이내, 핵심 검색어 포함)\n"
        "---\n"
        "(본문)"
    )


def parse_generated_post(full_text, topic):
    lines = (full_text or "").strip().split("\n")
    title = ""
    body_lines = []
    separator_found = False
    for line in lines:
        if not separator_found and (line.lower().startswith("title:") or line.startswith("제목:")):
            title = line.split(":", 1)[1].strip()
        elif line.strip() == "---":
            separator_found = True
        elif separator_found:
            body_lines.append(line)
    body = "\n".join(body_lines).strip()
    if not title:
        title = topic["title"]
    if not body:
        body = (full_text or "").strip()
    return title, body


def enforce_length(body, topic):
    """Keep the body in the deep 1,800~2,800 band without losing its sections."""
    problems += quality_gate.check_final_html("<img>", title, existing_titles)
    count = body_char_count(body)
    if BODY_ACCEPT_MIN <= count <= BODY_ACCEPT_MAX:
        return body
    print("[Length] Body is " + str(count) + " visible chars - requesting a rewrite")
    direction = "줄여" if count > BODY_ACCEPT_MAX else "채워"
    prompt = (
        "아래 한국어 글을 공백 포함 " + str(BODY_MIN_CHARS) + "~" + str(BODY_MAX_CHARS)
        + "자로 다시 써 주세요. 지금은 " + str(count) + "자입니다. 내용을 " + direction + " 주세요.\n"
        "구조는 그대로 유지하세요: 도입 2~3문장 → '## 왜 몸은 이렇게 반응하는가 - 해부와 역학'"
        "([KEY]...[/KEY] 한 문장 포함) → '## 이론이 운동이 되는 지점' → '## 오늘 할 운동 3가지'"
        "([TABLE_START]...[TABLE_END] 표 세 줄) → '## 자주 하는 실수'(불릿 2~3개) → "
        "'## 먹는 것과 회복' → '## 10초 자가 체크'('☐' 한 줄 + 1~2문장) → "
        "[SUMMARY_START]...[SUMMARY_END] 세 줄.\n"
        "괄호 안 영문 표기 금지, 같은 원리 반복 금지, 지어낸 인물·연구 금지, 이모지 금지. "
        + BANNED_WORDS_RULE + " "
        "친근한 구어체 한국어로 쓰세요.\n"
        "제목 없이 본문만 출력하세요.\n\n"
        "ARTICLE:\n" + body
    )
    try:
        rewritten = generate_text(prompt, max_tokens=7000, temperature=0.4)
    except Exception as e:
        print("[Length] Rewrite failed, keeping original: " + str(e)[:160])
        return body
    rewritten = (rewritten or "").strip()
    if rewritten.lower().startswith("title:"):
        rewritten = rewritten.split("---", 1)[-1].strip()
    new_count = body_char_count(rewritten)
    if not (BODY_ACCEPT_MIN <= new_count <= BODY_ACCEPT_MAX) \
            or "☐" not in rewritten or "[SUMMARY_START]" not in rewritten:
        print("[Length] Rewrite rejected (" + str(new_count) + " chars or missing sections)")
        return body
    print("[Length] Rewritten to " + str(new_count) + " visible chars")
    return rewritten


# ---------------------------------------------------------------------------
# 발행 전 검증 게이트 (기준 v2 [2][4])
# 금지 단어·구조·분량을 발행 직전에 검사한다. 문제가 있으면 한 번 다시 생성하고,
# 그래도 남으면 그 회차는 발행하지 않는다(다음 실행에서 다시 시도한다).
# ---------------------------------------------------------------------------

def validate_post(title, body, topic, existing_titles=None):
    """발행물(제목·본문·라벨)의 문제 목록. 비어 있어야 발행할 수 있다."""
    problems = []
    labels = list((topic or {}).get("labels") or [])
    for word in find_banned_words(title, body, labels):
        problems.append("금지 단어가 들어 있습니다: " + word)
    headings = re.findall(r"(?m)^#{2,3}\s+.+$", body or "")
    if len(headings) < 5:
        problems.append("소제목이 %d개뿐입니다(5개 이상 필요)" % len(headings))
    if "[TABLE_START]" not in body or "[TABLE_END]" not in body:
        problems.append("운동 표([TABLE_START]...[TABLE_END])가 없습니다")
    if "☐" not in body:
        problems.append("10초 자가 체크(☐)가 없습니다")
    if "[SUMMARY_START]" not in body or "[SUMMARY_END]" not in body:
        problems.append("3줄 요약([SUMMARY_START]...[SUMMARY_END])이 없습니다")
    count = body_char_count(body)
    if not (BODY_ACCEPT_MIN <= count <= BODY_ACCEPT_MAX):
        problems.append("본문이 %d자입니다(허용 %d~%d자)"
                        % (count, BODY_ACCEPT_MIN, BODY_ACCEPT_MAX))
    return problems


# 글 끝 관련 제품 연결 (기준 v2 [2]): 주제와 관련된 제품이 있을 때만,
# 광고 문구 없이 제품명과 자사몰 링크만 담백하게 적는다.
# 850원 인솔(51)은 뺐다 — 발바닥·아치 같은 전문 글 끝에 붙으면 글의 신뢰도를 깎는다(REPORT 3-3 (e)).
# 상품번호는 유엠스포츠 카페24 스토어 기준. URL 패턴은 카페24 표준
# /product/detail.html?product_no=N 이며, 스토어프론트는 크롤러를 막아
# 이 환경에서는 직접 열어 확인하지 못했다. 상품이 바뀌면 여기만 고친다.
# 2026-12-15: 주소를 대표 도메인 umsports.kr 로 바꿨다(같은 몰의 별칭 도메인 —
# /product/detail.html?product_no=153 이 200 으로 열리는 것을 확인).
STORE_BASE_URL = "https://umsports.kr"
RELATED_PRODUCTS = (
    # (주제에서 찾을 낱말, 제품명, 상품번호)
    (("발목",), "유엠스포츠 프로 테이핑 발목보호대 UM-100/110", 153),
    (("무릎",), "유엠스포츠 Triple-Lock PRO 무릎보호대", 115),
)


def related_product_url(product_no, day=None):
    """자사몰 상품 링크 + UTM — 글별 유입·자사몰 클릭을 재기 위한 표식(기준 v2 [5]).

    utm_campaign 은 상품번호와 발행일로 만든다(예: blog1-153-20261213).
    한 달 뒤 Search Console·카페24 유입 통계에서 어느 글이 클릭을 만들었는지 가린다.
    """
    day = day or publish_gate.now_kst().date()
    return (STORE_BASE_URL + "/product/detail.html?product_no=" + str(product_no)
            + "&utm_source=blog1&utm_medium=post&utm_campaign=blog1-"
            + str(product_no) + "-" + day.strftime("%Y%m%d"))


def related_product(topic):
    """주제 부위·제목·검색어에 맞는 자사 제품 하나(없으면 None)."""
    topic = topic or {}
    haystack = " ".join(str(topic.get(key) or "") for key in
                        ("area", "title", "keyword", "signal"))
    for words, name, product_no in RELATED_PRODUCTS:
        if any(word in haystack for word in words):
            return {"name": name, "url": related_product_url(product_no)}
    return None


def related_product_html(topic):
    product = related_product(topic)
    if not product:
        return ""
    return (
        '<div style="background:#f8f9ff;border:1px solid #dde3f0;border-radius:10px;'
        'padding:16px 20px;margin:32px 0;">'
        '<p style="margin:0;font-size:15px;line-height:1.7;color:#333;">'
        '이 글의 주제와 관련된 제품: '
        '<a href="' + html_lib.escape(product["url"], quote=True) + '" '
        'style="color:#1565c0;font-weight:600;text-decoration:none;">'
        + html_lib.escape(product["name"]) + '</a></p></div>\n'
    )


def generate_post(existing_titles=None, existing_topic_ids=None):
    topic = choose_topic(existing_titles, existing_topic_ids)
    print("[Generate] Topic: " + topic["title"])

    prompt = build_article_prompt(topic)
    problems = []
    for attempt in (1, 2):
        ask = prompt
        if problems:
            ask = (prompt + "\n\n[다시 쓰기] 방금 쓴 글은 아래 규격을 어겼습니다:\n"
                   + "\n".join("- " + problem for problem in problems)
                   + "\n규격을 지켜 처음부터 다시 쓰세요.\n")
        full_text = generate_text(ask, max_tokens=7000, temperature=0.7)
        title, body = parse_generated_post(full_text, topic)
        body = enforce_length(body, topic)
        if len(title) > 110:
            title = title[:107].rstrip() + "..."
        problems = validate_post(title, body, topic, existing_titles)
        if not problems:
            print("[Done] Title: " + title)
            print("[Done] Length: " + str(len(body)) + " chars")
            return {"title": title, "body": body, "topic": topic}
        print("[Gate] 발행 전 검증 실패(%d회차): %s"
              % (attempt, " / ".join(problems)))
    # 두 번 다 규격을 어기면 이번 회차는 발행하지 않는다. 다음 실행이 다시 만든다.
    raise RuntimeError("발행 전 검증을 통과하지 못해 이번 회차 발행을 중단합니다: "
                       + " / ".join(problems))



IMAGE_POOL_SIZE = 8
IMAGE_NEUTRAL_TERMS = {
    "exercise", "training", "workout", "muscle", "pain", "stretch", "injury",
    "anatomy", "athlete", "sport", "rehab", "posture", "strength",
}


def _image_match_text(img):
    parts = [img.get("alt") or "", img.get("description") or ""]
    parts.extend(img.get("tags") or [])
    return " ".join(parts).lower()


IMAGE_PENALTY_TERMS = {
    "massage", "spa", "salon", "acupuncture", "chiropractor", "surgery",
    "crutches", "bandage", "wheelchair",
}
IMAGE_ACTION_TERMS = {
    "raise", "stretch", "exercise", "squat", "walk", "run", "balance",
    "press", "slide", "lift", "step", "stand", "sit", "bend", "reach",
}


def score_image_relevance(img, terms, query=""):
    """How well an image's alt/description/tags match the topic keywords.

    A photo that only shows passive treatment ("massage", "spa") loses points
    unless the query itself asked for it, because these posts teach the reader
    to move, not to be treated.
    """
    text = _image_match_text(img)
    if not text.strip():
        return 0
    matched = sum(1 for term in terms if term and term in text)
    if matched and img.get("alt"):
        matched += 1
    query_words = set((query or "").lower().split())
    for term in IMAGE_PENALTY_TERMS - query_words:
        if term in text:
            matched -= 3
    return max(0, matched)


def get_images_unsplash(keyword, count=IMAGE_POOL_SIZE):
    if not UNSPLASH_ACCESS_KEY:
        return []
    try:
        response = requests.get(
            "https://api.unsplash.com/search/photos",
            params={
                "query": keyword,
                "per_page": count,
                "orientation": "landscape",
                "client_id": UNSPLASH_ACCESS_KEY
            },
            timeout=15
        )
        if response.status_code == 200:
            images = []
            for photo in response.json().get("results", []):
                tags = []
                for tag in photo.get("tags", []) or []:
                    if isinstance(tag, dict) and tag.get("title"):
                        tags.append(tag["title"])
                images.append({
                    "url": photo["urls"]["regular"],
                    "alt": photo.get("alt_description") or photo.get("description") or keyword,
                    "description": photo.get("description") or "",
                    "tags": tags,
                    "author": photo["user"]["name"],
                    "author_url": photo["user"]["links"]["html"],
                    "source": "Unsplash"
                })
            return images
    except Exception as e:
        print("[Unsplash error] " + str(e))
    return []


def get_images_pexels(keyword, count=IMAGE_POOL_SIZE):
    if not PEXELS_API_KEY:
        return []
    try:
        response = requests.get(
            "https://api.pexels.com/v1/search",
            headers={"Authorization": PEXELS_API_KEY},
            params={"query": keyword, "per_page": count, "orientation": "landscape"},
            timeout=15
        )
        if response.status_code == 200:
            images = []
            for photo in response.json().get("photos", []):
                images.append({
                    "url": photo["src"]["large"],
                    "alt": photo.get("alt") or keyword,
                    "description": photo.get("alt") or "",
                    "tags": [],
                    "author": photo["photographer"],
                    "author_url": photo["photographer_url"],
                    "source": "Pexels"
                })
            return images
    except Exception as e:
        print("[Pexels error] " + str(e))
    return []


def get_images_pixabay(keyword, count=IMAGE_POOL_SIZE):
    if not PIXABAY_API_KEY:
        return []
    try:
        response = requests.get(
            "https://pixabay.com/api/",
            params={
                "key": PIXABAY_API_KEY,
                "q": keyword,
                "image_type": "photo",
                "orientation": "horizontal",
                "per_page": count,
                "safesearch": "true"
            },
            timeout=15
        )
        if response.status_code == 200:
            images = []
            for hit in response.json().get("hits", []):
                images.append({
                    "url": hit["webformatURL"],
                    "alt": keyword,
                    "description": hit.get("tags", ""),
                    "tags": [t.strip() for t in (hit.get("tags", "") or "").split(",") if t.strip()],
                    "author": hit["user"],
                    "author_url": "https://pixabay.com/users/" + hit["user"] + "-" + str(hit["user_id"]),
                    "source": "Pixabay"
                })
            return images
    except Exception as e:
        print("[Pixabay error] " + str(e))
    return []


def get_image_candidates(keyword, count=IMAGE_POOL_SIZE, all_sources=False):
    """Return a candidate pool for one query.

    By default the first source that answers is enough. With all_sources=True
    every free source is merged, which gives the single-photo picker more
    descriptions to match against - the difference between "some photo from
    the search" and a photo that actually fits the sentence above it.
    """
    sources = (
        ("Unsplash", get_images_unsplash),
        ("Pexels", get_images_pexels),
        ("Pixabay", get_images_pixabay),
    )
    merged = []
    for name, fetcher in sources:
        images = fetcher(keyword, count)
        if images:
            print("[Image] " + name + " returned " + str(len(images)) + " for '" + keyword + "'")
            merged.extend(images)
            if not all_sources:
                return merged
    if merged:
        return merged
    print("[Image] All sources failed for '" + keyword + "'")
    return []


def pick_best_image(query, terms):
    """Pick the candidate whose alt/description actually matches the topic."""
    pool = get_image_candidates(query)
    if not pool:
        return None
    scored = sorted(pool, key=lambda img: score_image_relevance(img, terms), reverse=True)
    best_score = score_image_relevance(scored[0], terms)
    top = [img for img in scored if score_image_relevance(img, terms) == best_score][:3]
    chosen = dict(random.choice(top))
    chosen["query"] = query
    return chosen


def get_images_for_topic(topic, limit=1):
    """Pick exactly one free stock photo that actually matches this topic.

    The old version filled two slots (intro and rehab) and, when a slot came
    back empty, dropped in the first photo of another query - that is how a
    frisbee photo ended up under a rehab heading. Now each candidate query is
    searched in order and its best photo is scored against the English query
    words; a photo whose description contains none of them is skipped. If no
    query produces a match, the best-scoring result across all queries is kept
    so the post still carries one on-topic-looking photo, and the log says so.
    """
    queries = [q for q in (topic.get("image_queries") or []) if q]
    if not queries:
        queries = [topic.get("keyword") or topic.get("title", "")]

    terms = set()
    for query in queries:
        terms |= {word.lower() for word in re.findall(r"[a-zA-Z]{3,}", query)}
    terms -= {"the", "and", "with", "for", "your", "from"}

    candidates = []
    seen_urls = set()
    fallback = None
    fallback_score = -1
    for order, query in enumerate(queries):
        pool = get_image_candidates(query, all_sources=True)
        if not pool:
            continue
        scored = sorted(pool, key=lambda img: score_image_relevance(img, terms, query), reverse=True)
        best = dict(scored[0])
        best["query"] = query
        best_score = score_image_relevance(best, terms, query)
        if best_score > fallback_score:
            fallback, fallback_score = best, best_score
        if best_score <= 0 or best["url"] in seen_urls:
            if best_score <= 0:
                print("[Image] No matching description for '" + query + "' - next query")
            continue
        text = _image_match_text(best)
        action_hit = any(word in text for word in IMAGE_ACTION_TERMS if word in query.lower())
        candidates.append((best_score, action_hit, -order, best))
        seen_urls.add(best["url"])

    if candidates:
        candidates.sort(key=lambda item: (item[0], item[1], item[2]), reverse=True)
        chosen = [item[3] for item in candidates]
    elif fallback:
        print("[Image] No description matched - keeping best result for '" + fallback["query"] + "'")
        chosen = [fallback]
    else:
        chosen = []

    chosen = chosen[:limit]
    for index, image in enumerate(chosen):
        image["role"] = "intro" if index == 0 else "rehab"
        print("[Image] " + image["role"] + " = " + image.get("query", "") + " (" + image.get("source", "") + ")")
    return chosen


def get_images(keyword, count=3):
    """Kept for compatibility: first relevant images for one keyword."""
    terms = set(title_tokens(keyword)) | IMAGE_NEUTRAL_TERMS
    pool = get_image_candidates(keyword, max(count, IMAGE_POOL_SIZE))
    pool.sort(key=lambda img: score_image_relevance(img, terms), reverse=True)
    return pool[:count]


def render_inline(text):
    """Escape a text fragment, then apply the light inline formatting we allow."""
    text = html_lib.escape((text or "").strip(), quote=False)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(
        r"##([^#\n]{2,60})##",
        r'<strong style="color:#1565c0;">\1</strong>',
        text,
    )
    text = re.sub(r"\[KEY\](.*?)\[/KEY\]", r"<strong>\1</strong>", text)
    return text


def clean_image_alt(img):
    alt = (img.get("alt") or img.get("query") or "Sports rehab exercise").strip()
    alt = re.sub(r"\s+", " ", alt).replace('"', "'")
    if len(alt) > 120:
        alt = alt[:117].rstrip() + "..."
    return alt


def korean_image_alt(img, topic=None):
    """사진 alt 를 한국어 검색어로 만든다.

    스톡 사진의 alt 는 영어 설명이라(예: "resting between sets gym") 구글 이미지
    검색과 화면읽기 프로그램에 도움이 되지 않았다. 부위·활동과 글 제목으로
    한국어 alt 를 만들고, 만들 수 없을 때만 영어 설명을 그대로 쓴다.
    """
    topic = topic or {}
    activity = (topic.get("activity") or topic.get("sport") or "").strip()
    area = (topic.get("area") or "").strip()
    headline = re.sub(r"\s+", " ", (topic.get("title") or "")).strip()
    parts = [p for p in (activity, area) if p]
    if not parts:
        return clean_image_alt(img)
    alt = " ".join(parts) + " 운동 사진"
    if headline:
        alt += " — " + headline
    alt = re.sub(r"\s+", " ", alt).replace('"', "'")
    if len(alt) > 120:
        alt = alt[:117].rstrip() + "..."
    return alt


def make_table_html(table_text):
    rows = [r.strip() for r in table_text.strip().split("\n") if r.strip()]
    if not rows:
        return ""
    html = '<div style="overflow-x:auto;margin:24px 0;">'
    html += '<table style="width:100%;border-collapse:collapse;font-size:15px;">'
    for i, row in enumerate(rows):
        cols = row.split("|")
        html += "<tr>"
        for col in cols:
            cell = render_inline(col)
            if i == 0:
                html += '<th style="background:#1565c0;color:#fff;padding:10px 12px;text-align:left;border:1px solid #1565c0;">' + cell + "</th>"
            else:
                bg = "#fafbfe" if i % 2 == 0 else "#ffffff"
                html += '<td style="padding:9px 12px;text-align:left;border:1px solid #dde3f0;background:' + bg + ';">' + cell + "</td>"
        html += "</tr>"
    html += "</table></div>\n"
    return html


def make_summary_html(summary_text):
    lines = [l.strip() for l in summary_text.strip().split("\n") if l.strip()]
    html = '<div style="background:#eef5fd;border-left:5px solid #1565c0;border-radius:0 10px 10px 0;padding:18px 22px;margin:28px 0;">'
    html += '<p style="font-weight:700;font-size:16px;color:#1565c0;margin:0 0 10px 0;">핵심 정리</p>'
    for line in lines:
        html += '<p style="margin:6px 0;font-size:15px;line-height:1.7;color:#333;">&bull; ' + render_inline(line) + "</p>"
    html += "</div>\n"
    return html


def make_key_html(key_text):
    return (
        '<div style="background:#f4f7ff;border-left:5px solid #1565c0;border-radius:0 8px 8px 0;'
        'padding:16px 20px;margin:24px 0;">'
        '<p style="margin:0;font-size:16px;line-height:1.8;color:#1a1a2e;font-weight:600;">'
        + render_inline(key_text) + "</p></div>\n"
    )


def make_image_html(img, margin_top="0", topic=None):
    """Image block with a clean alt attribute and a small visible credit line.

    Free-stock licences (Unsplash/Pexels/Pixabay) ask for attribution, so the
    credit is shown in small grey text under the photo, not hidden in a comment.
    """
    alt = korean_image_alt(img, topic) if topic else clean_image_alt(img)
    html = '<div style="margin:28px 0;margin-top:' + margin_top + ';">'
    html += ('<img src="' + html_lib.escape(img["url"], quote=True) + '" alt="' + alt + '"'
             ' loading="lazy" style="width:100%;height:auto;border-radius:10px;display:block;"/>')
    credit = " · ".join(x for x in [img.get("source", ""), img.get("author", "")] if x)
    if credit:
        html += ('<p style="margin:6px 0 0 0;font-size:12px;color:#888;">사진: '
                 + html_lib.escape(credit) + "</p>")
    html += "</div>\n"
    return html


def body_to_html(body, images, topic):
    sport_emoji = SPORT_EMOJI.get(topic.get("sport", ""), "🏆")

    series_badge = ""
    if topic.get("series"):
        series_badge = (
            '<div style="display:inline-block;background:#1565c0;color:#fff;'
            'font-size:13px;padding:5px 14px;border-radius:20px;margin-bottom:18px;font-weight:600;">'
            + sport_emoji + " " + html_lib.escape(series_display_name(topic["series"]))
            + "</div>\n"
        )

    intro_image = images[0] if images else None
    rehab_image = images[1] if len(images) > 1 else None
    rehab_image_used = False

    html = series_badge
    topic_id = topic.get("topic_id")
    if topic_id:
        # hidden marker: lets the next run recognise this topic even without used_topics.json
        html += "<!-- topic-id: " + str(topic_id) + " -->\n"
    if intro_image:
        html += make_image_html(intro_image, topic=topic)

    table_pattern = re.compile(r"\[TABLE_START\](.*?)\[TABLE_END\]", re.DOTALL)
    summary_pattern = re.compile(r"\[SUMMARY_START\](.*?)\[SUMMARY_END\]", re.DOTALL)
    key_pattern = re.compile(r"\[KEY\](.*?)\[/KEY\]", re.DOTALL)

    table_match = table_pattern.search(body)
    summary_match = summary_pattern.search(body)
    key_match = key_pattern.search(body)

    table_html = make_table_html(table_match.group(1)) if table_match else ""
    summary_html = make_summary_html(summary_match.group(1)) if summary_match else ""
    key_html = make_key_html(key_match.group(1)) if key_match else ""

    clean_body = table_pattern.sub("\n[TABLE_PLACEHOLDER]\n", body)
    clean_body = summary_pattern.sub("\n[SUMMARY_PLACEHOLDER]\n", clean_body)
    clean_body = key_pattern.sub("\n[KEY_PLACEHOLDER]\n", clean_body)

    headings = [h.strip() for h in re.findall(r"(?m)^#{2,3}\s+(.+)$", clean_body) if h.strip()]
    if len(headings) >= 8:
        toc = ('<div style="background:#f8f9ff;border:1px solid #dde3f0;border-radius:10px;'
               'padding:16px 22px;margin:22px 0;">'
               '<p style="font-weight:700;font-size:15px;color:#1565c0;margin:0 0 10px 0;">이 글의 순서</p><ol style="margin:0;padding-left:20px;">')
        for heading in headings:
            toc += '<li style="margin:5px 0;font-size:15px;color:#444;">' + render_inline(heading) + "</li>"
        toc += "</ol></div>\n"
        html += toc

    out = []
    bullets = []
    checks = []
    paragraph_count = 0

    def flush_lists():
        nonlocal bullets, checks
        if bullets:
            out.append(
                '<ul style="margin:0 0 18px 0;padding-left:22px;">'
                + "".join('<li style="margin:6px 0;font-size:16px;line-height:1.7;color:#333;">'
                          + render_inline(item) + "</li>" for item in bullets)
                + "</ul>\n"
            )
            bullets = []
        if checks:
            out.append(
                '<div style="background:#f7f9ff;border-radius:10px;padding:14px 18px;margin:0 0 20px 0;">'
                + "".join('<p style="margin:8px 0;font-size:16px;line-height:1.7;color:#1a1a2e;">'
                          '<span style="color:#1565c0;font-weight:700;margin-right:8px;">&#9744;</span>'
                          + render_inline(item) + "</p>" for item in checks)
                + "</div>\n"
            )
            checks = []

    for raw_line in clean_body.split("\n"):
        line = raw_line.strip()
        if not line:
            continue

        if line == "[TABLE_PLACEHOLDER]":
            flush_lists()
            if rehab_image and not rehab_image_used:
                out.append(make_image_html(rehab_image))
                rehab_image_used = True
            out.append(table_html)
            continue

        if line == "[SUMMARY_PLACEHOLDER]":
            flush_lists()
            if rehab_image and not rehab_image_used:
                out.append(make_image_html(rehab_image))
                rehab_image_used = True
            out.append(summary_html)
            continue

        if line == "[KEY_PLACEHOLDER]":
            flush_lists()
            out.append(key_html)
            continue

        heading_match = re.match(r"^(#{2,3})\s+(.+)$", line)
        if heading_match:
            flush_lists()
            tag = "h2" if len(heading_match.group(1)) == 2 else "h3"
            out.append(
                '<' + tag + ' style="margin:34px 0 12px 0;font-size:21px;font-weight:700;color:#1565c0;'
                'border-left:5px solid #1565c0;padding:2px 0 2px 12px;line-height:1.35;">'
                + render_inline(heading_match.group(2)) + "</" + tag + ">\n"
            )
            continue

        # legacy [emoji Heading] format from older drafts
        if line.startswith("[") and line.endswith("]") and len(line) > 3:
            flush_lists()
            heading = re.sub(r"^[^\w]+", "", line.strip("[]").strip())
            out.append(
                '<h2 style="margin:34px 0 12px 0;font-size:21px;font-weight:700;color:#1565c0;'
                'border-left:5px solid #1565c0;padding:2px 0 2px 12px;line-height:1.35;">'
                + render_inline(heading) + "</h2>\n"
            )
            continue

        check_match = re.match(r"^(?:\u2610|\[ ?\]) ?(.+)$", line)
        if check_match:
            if bullets:
                flush_lists()
            checks.append(check_match.group(1).strip())
            continue

        bullet_match = re.match(r"^[-*\u2022]\s+(.+)$", line)
        if bullet_match:
            if checks:
                flush_lists()
            bullets.append(bullet_match.group(1).strip())
            continue

        flush_lists()
        para_count = paragraph_count + 1
        paragraph_count = para_count
        rendered = render_inline(line)
        if paragraph_count == 1 and len(line) > 40:
            out.append('<p style="margin:0 0 18px 0;font-size:17px;line-height:1.85;color:#1a1a2e;font-weight:500;">'
                       + rendered + "</p>\n")
        else:
            out.append('<p style="margin:0 0 18px 0;font-size:16px;line-height:1.85;color:#333;">'
                       + rendered + "</p>\n")

    flush_lists()
    if rehab_image and not rehab_image_used:
        out.append(make_image_html(rehab_image))

    html += "".join(out)
    html += related_product_html(topic)
    html += get_series_nav_html(topic)
    return html


def request_google_indexing(post_url):
    """발행한 글 주소를 Indexing API 에 알린다(공용 모듈 indexing_api)."""
    return indexing_api.request_google_indexing(post_url)


def send_telegram(title, post_url, topic):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return
    sport_emoji = SPORT_EMOJI.get(topic["sport"], "🏆")
    message = sport_emoji + " 새 글\n\n📌 " + title + "\n\n🔗 " + post_url
    try:
        response = requests.post(
            "https://api.telegram.org/bot" + TELEGRAM_BOT_TOKEN + "/sendMessage",
            json={"chat_id": TELEGRAM_CHAT_ID, "text": message},
            timeout=10
        )
        if response.status_code == 200:
            print("[Telegram] Sent!")
        else:
            print("[ShareFailed][Telegram] " + response.text[:200])
    except Exception as e:
        print("[ShareFailed][Telegram] " + str(e))


def send_facebook(title, post_url, topic):
    if not FACEBOOK_PAGE_ID or not FACEBOOK_ACCESS_TOKEN:
        return
    sport_emoji = SPORT_EMOJI.get(topic["sport"], "🏆")
    message = sport_emoji + " " + title + "\n\n자세히 보기 👉 " + post_url
    try:
        response = requests.post(
            "https://graph.facebook.com/v19.0/" + FACEBOOK_PAGE_ID + "/feed",
            data={"message": message, "link": post_url, "access_token": FACEBOOK_ACCESS_TOKEN},
            timeout=10
        )
        if response.status_code == 200:
            print("[Facebook] Shared!")
        else:
            print("[ShareFailed][Facebook] " + response.text[:200])
    except Exception as e:
        print("[ShareFailed][Facebook] " + str(e))


GRAPH_API = "https://graph.facebook.com/v19.0/"
# Instagram processes a photo container in the background. Publishing before it
# reaches FINISHED is what returns code 9007 ("Media ID is not available"),
# so every upload now waits for that state and rebuilds the container once.
IG_STATUS_ATTEMPTS = 6
IG_STATUS_INTERVAL = 3


def instagram_container_status(creation_id, token):
    """Ask Instagram for a container's processing state ('' when unknown)."""
    try:
        response = requests.get(
            GRAPH_API + str(creation_id),
            params={"fields": "status_code,status", "access_token": token},
            timeout=20
        )
        if response.status_code != 200:
            print("[Instagram] Status check failed: " + response.text[:160])
            return ""
        data = response.json()
    except Exception as e:
        print("[Instagram] Status check error: " + str(e)[:160])
        return ""
    return str(data.get("status_code") or "").upper()


def wait_for_instagram_container(creation_id, token, attempts=IG_STATUS_ATTEMPTS, interval=IG_STATUS_INTERVAL):
    """Poll until the photo container is FINISHED and ready to publish."""
    last = ""
    for attempt in range(1, attempts + 1):
        status = instagram_container_status(creation_id, token)
        if status == "FINISHED":
            print("[Instagram] Container ready (check " + str(attempt) + ")")
            return True
        if status in ("ERROR", "EXPIRED"):
            print("[Instagram] Container " + status)
            return False
        last = status or last
        if attempt < attempts:
            time.sleep(interval)
    print("[Instagram] Container still " + (last or "UNKNOWN") + " after " + str(attempts) + " checks")
    return False


def create_instagram_container(instagram_account_id, image_url, caption):
    try:
        response = requests.post(
            GRAPH_API + instagram_account_id + "/media",
            data={"image_url": image_url, "caption": caption, "access_token": FACEBOOK_ACCESS_TOKEN},
            timeout=30
        )
    except Exception as e:
        print("[Instagram] Container error: " + str(e)[:160])
        return ""
    if response.status_code != 200:
        print("[Instagram] Container failed: " + response.text[:200])
        return ""
    creation_id = response.json().get("id", "")
    if not creation_id:
        print("[Instagram] No creation_id")
        return ""
    return creation_id


def publish_instagram_container(instagram_account_id, creation_id):
    """Publish a finished container. Returns (ok, error_code, detail)."""
    try:
        response = requests.post(
            GRAPH_API + instagram_account_id + "/media_publish",
            data={"creation_id": creation_id, "access_token": FACEBOOK_ACCESS_TOKEN},
            timeout=30
        )
    except Exception as e:
        return False, 0, str(e)[:200]
    if response.status_code == 200:
        return True, 0, ""
    code = 0
    try:
        code = int(response.json().get("error", {}).get("code", 0) or 0)
    except Exception:
        code = 0
    return False, code, response.text[:200]


def send_instagram(title, post_url, image_url, topic):
    instagram_account_id = os.environ.get("INSTAGRAM_ACCOUNT_ID", "")
    if not instagram_account_id or not FACEBOOK_ACCESS_TOKEN:
        return
    if not image_url:
        print("[Instagram] No image, skipping")
        return
    sport_emoji = SPORT_EMOJI.get(topic["sport"], "🏆")
    caption = sport_emoji + " " + title + "\n\n자세히 보기 👉 " + post_url
    for attempt in (1, 2):
        creation_id = create_instagram_container(instagram_account_id, image_url, caption)
        if not creation_id:
            return
        if wait_for_instagram_container(creation_id, FACEBOOK_ACCESS_TOKEN):
            ok, code, detail = publish_instagram_container(instagram_account_id, creation_id)
            if ok:
                print("[Instagram] Shared!")
                return
            print("[Instagram] Publish failed (code " + str(code) + "): " + detail)
            if code == 9007 and attempt == 1:
                print("[Instagram] 9007 - retrying with a fresh container")
                time.sleep(5)
                continue
            return
        if attempt == 1:
            print("[Instagram] Retrying with a fresh container")
            time.sleep(3)
    print("[ShareFailed][Instagram] Gave up on this post")


def post_to_blogger(post_data, images, retry=2):
    print("\n[Blogger] Starting post...")
    topic = post_data["topic"]
    # Everyday-signal posts carry their own Korean labels (생활 통증 + 부위 + 활동).
    labels = list(topic.get("labels") or [])
    broad = sport_label(topic.get("sport", "")) or "생활 통증"
    if broad and broad not in labels:
        labels.insert(0, broad)
    if not labels:
        labels = ["생활 통증"]
    labels = labels[:5]

    for attempt in range(1, retry + 2):
        try:
            access_token = get_access_token()
            body_html = body_to_html(post_data["body"], images, topic)
            # 같은 라벨의 최근 글 2개를 본문 끝에 연결한다(내부 링크 — 검색 크롤러·체류시간).
            related = get_recent_posts_by_label(labels[0] if labels else "",
                                                exclude_title=post_data["title"],
                                                access_token=access_token)
            if related:
                body_html += related_posts_html(related, labels[0] if labels else "")
                print("[Internal] 같은 라벨 글 " + str(len(related)) + "개 연결")
            url = "https://www.googleapis.com/blogger/v3/blogs/" + BLOG_ID + "/posts?isDraft=false"
            headers = {
                "Authorization": "Bearer " + access_token,
                "Content-Type": "application/json"
            }
            payload = {
                "kind": "blogger#post",
                "title": post_data["title"],
                "content": body_html,
                "labels": labels,
                "status": "LIVE",
                # 발행 시각을 한국시간으로 명시한다. API 기본값은 러너(UTC) 기준이라
                # 날짜가 하루 전으로 보이는 일이 있었다(REPORT 3-5).
                "published": publish_gate.now_kst().isoformat(timespec="seconds"),
            }
            print("[Attempt " + str(attempt) + "] Title: " + post_data["title"])
            response = requests.post(url, headers=headers, json=payload, timeout=30)
            print("[Response] Status code: " + str(response.status_code))
            if response.status_code == 200:
                result = response.json()
                post_url = result.get("url", "")
                print("\nPublished!")
                print("   URL: " + post_url)
                save_series_link(topic.get("series", ""), topic.get("episode", 1), post_data["title"], post_url)
                request_google_indexing(post_url)
                send_telegram(post_data["title"], post_url, topic)
                send_facebook(post_data["title"], post_url, topic)
                image_url = images[0]["url"] if images else ""
                send_instagram(post_data["title"], post_url, image_url, topic)
                return True
            else:
                print("Failed: " + response.text[:300])
                if attempt <= retry:
                    print("[Retry] attempt " + str(attempt) + "...")
        except Exception as e:
            print("[Error] " + str(e))
            if attempt <= retry:
                print("[Retry] attempt " + str(attempt) + "...")
    return False


def save_article_preview(post, images, path="article_preview.md"):
    """Write a generated article to a file for review. Publishes nothing."""
    topic = post["topic"]
    image = images[0] if images else None
    count = body_char_count(post["body"])
    lines = [
        "# DRY RUN - not published",
        "",
        "Title: " + post["title"],
        "Topic: " + topic.get("title", ""),
        "Category: " + str(topic.get("sport", "")) + " · series: " + str(topic.get("series", "")),
        "Body chars: " + str(count),
        "Image: " + (image.get("url", "") if image else "(none)"),
        "",
        "---",
        "",
        post["body"],
    ]
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    print("[DryRun] Saved preview to " + path + " (" + str(count) + " chars)")
    print("[DryRun] ----- ARTICLE START -----")
    print(post["body"])
    print("[DryRun] ----- ARTICLE END -----")
    return path


if __name__ == "__main__":
    print("=" * 50)
    print("AutoBlog Everyday Signal Publisher (Korean)")
    print("Run time: " + datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    print("=" * 50)
    # 워크플로는 매시간 돌고, 08:00 KST 이후 오늘 처음 도는 실행만 발행한다.
    if not DRY_RUN and not should_publish_now():
        print("[Gate] 이번 실행은 발행하지 않습니다 - 다음 실행에서 확인합니다")
        raise SystemExit(0)
    try:
        # 1) look at what is already live so the same topic never ships twice
        existing_titles = get_blogger_post_titles()
        existing_topic_ids = get_blogger_topic_ids()
        post = generate_post(existing_titles, existing_topic_ids)
        # 2) exactly one on-topic free stock photo
        images = get_images_for_topic(post["topic"], limit=1)
        if DRY_RUN:
            save_article_preview(post, images)
            print("\nDry run finished - nothing was published.")
            raise SystemExit(0)
        if not images:
            print("[Gate] 이미지가 없어 이번 회차 발행을 보류합니다")
            exit(1)
        if post_to_blogger(post, images):
            # 3) remember both the published title and the seed idea
            save_used_topic(post["title"])
            save_used_topic(post["topic"].get("title", ""))
            print("\nAll done!")
        else:
            print("\nPublishing failed - topic left unused for the next run")
            exit(1)
    except Exception as e:
        print("\nError: " + str(e))
        import traceback
        traceback.print_exc()
        exit(1)
