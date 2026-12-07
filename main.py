import os
import html as html_lib
import requests
import random
from datetime import datetime
import json
import re

from topics_daily import DAILY_TOPICS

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

SPORT_EMOJI = {
    "Soccer": "⚽", "Basketball": "🏀", "Baseball": "⚾", "General": "🏆",
    "Muscle Science": "💪", "Rehab": "🩺", "Nutrition": "🥗", "Sports Psychology": "🧠",
    "Conditioning": "🔥", "Mobility": "🤸", "Physiology": "🫀", "Physical Therapy": "🏥",
    "Biomechanics": "⚙️", "Anatomy": "🦴", "Body Balance": "⚖️", "Sports Medicine": "🩻",
    "Cross-Sport": "🌐", "생활 통증": "🩺",
}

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
        topic["sport"] = "생활 통증"
        labels = ["생활 통증"]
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
    "Single-Leg Balance": "한 발 균형",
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
    """Ask the LLM for one brand-new everyday signal (used once seeds run out)."""
    recent = [t for t in existing_titles if t][:60]
    existing_block = "\n".join("- " + t for t in recent) if recent else "(없음)"
    prompt = (
        "당신은 생활·운동 통증을 다루는 한국어 블로그의 글감을 기획합니다.\n"
        "독자 한 사람이 일상이나 운동에서 실제로 겪는 신호 하나만 골라, 그 원리와 "
        "10초 자가 체크, 1분 해결 동작으로 이어지는 새 글감을 만드세요.\n\n"
        "좋은 예: '달릴 때 무릎 안쪽이 시큰할 때', '아침 첫발 뒤꿈치가 찌를 때', "
        "'오래 서 있으면 발바닥이 아플 때'.\n"
        "금지: 두 종목을 억지로 엮는 제목('야구와 골프가 같은 어깨를 망친다'), "
        "전문 용어 나열, 진단·완치 약속, 이미 있는 주제의 말 바꾸기.\n\n"
        "제목은 45자 이내의 자연스러운 한국어 한 문장, 검색어는 2~4단어 한국어.\n"
        "hook은 독자가 첫 문장에서 바로 얻을 한 줄 결론입니다.\n"
        "check는 지금 10초 안에 해볼 수 있는 자가 체크 한 줄입니다.\n"
        "reason은 왜 그런지 쉬운 말로 2~3문장, 같은 원리를 반복하지 않습니다.\n"
        "fix는 오늘 1분 안에 할 동작 1~2개입니다.\n"
        "image_queries는 무료 스톡사진 검색어 정확히 2개(영어, 구체적인 장면): "
        "1) 독자가 겪는 장면 2) 해결 동작 장면.\n\n"
        "이미 발행한 주제는 재사용하거나 살짝 바꿔 쓰지 마세요:\n"
        + existing_block + "\n\n"
        "JSON 객체만 그대로 출력하세요. 마크다운 울타리 없이, 키는 이렇게:\n"
        '{"title": "한국어 제목", "keyword": "한국어 검색어", "series": "무릎 신호", '
        '"area": "무릎", "activity": "러닝", "signal": "독자가 겪는 상황 한 문장", '
        '"hook": "한 줄 결론", "check": "10초 자가 체크 한 줄", "reason": "쉬운 이유 2~3문장", '
        '"fix": ["동작 1", "동작 2"], "image_queries": ["scene query", "fix query"]}'
    )
    try:
        raw = generate_text(prompt, max_tokens=1200, temperature=0.9)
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
    series = str(data.get("series", "") or "생활 통증 신호").strip()
    area = str(data.get("area", "") or series).strip()
    activity = str(data.get("activity", "") or "").strip()
    queries = [q.strip() for q in data.get("image_queries", []) if isinstance(q, str) and q.strip()]
    fixes = [f.strip() for f in data.get("fix", []) if isinstance(f, str) and f.strip()]

    if not title or is_duplicate_title(title, existing_titles):
        print("[Topic] LLM topic rejected (empty or duplicate)")
        return None
    if not (hook and check and reason and fixes and queries):
        print("[Topic] LLM topic rejected (missing hook/check/reason/fix/image queries)")
        return None
    if len(title) > 60:
        print("[Topic] LLM topic rejected (title too long)")
        return None

    labels = ["생활 통증"]
    for name in (area, activity):
        if name and name not in labels:
            labels.append(name)

    topic = {
        "title": title,
        "keyword": keyword or title,
        "sport": "생활 통증",
        "series": series,
        "episode": 1,
        "area": area,
        "activity": activity,
        "labels": labels[:4],
        "sports": " · ".join(x for x in (area, activity) if x),
        "signal": signal,
        "hook": hook,
        "check": check,
        "reason": reason,
        "fix": fixes[:2],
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


BODY_MIN_CHARS = 800
BODY_MAX_CHARS = 1150
# A little over the target still reads fine; anything past this gets a rewrite.
BODY_REWRITE_LIMIT = 1250
BODY_MARKER_RE = re.compile(r"\[(?:/?)(?:KEY|TABLE_START|TABLE_END|SUMMARY_START|SUMMARY_END)\]")


def body_char_count(body):
    """Visible character count: spaces included, layout markers excluded."""
    text = BODY_MARKER_RE.sub("", body or "")
    text = re.sub(r"(?m)^#{2,3}\s+", "", text)
    text = text.replace("☐", "").replace("□", "")
    return len(text)


def build_article_prompt(topic):
    """Prompt for one 3-stage everyday-signal article (Korean, 800-1,150 chars)."""
    fixes = topic.get("fix") or []
    fix_hint = " / ".join(fixes) if fixes else "1분 안에 할 동작 1~2개"
    return (
        "당신은 운동하는 일반인을 오래 가르쳐 온 재활 코치이자 트레이너입니다.\n"
        "독자 한 사람에게 옆에서 말해 주듯, 경험 많고 다정한 코치의 말투로 씁니다.\n"
        "제목과 본문은 전부 자연스러운 한국어로만 씁니다.\n\n"
        "## 이 글의 각도\n"
        "독자가 일상이나 운동에서 겪는 신호 하나만 뾰족하게 다룹니다. "
        "두 종목이나 두 상황을 억지로 엮지 마세요.\n"
        "독자가 겪는 상황: " + topic.get("signal", "") + "\n"
        "첫 문장에서 던질 한 줄 결론: " + topic.get("hook", "") + "\n"
        "10초 자가 체크: " + topic.get("check", "") + "\n"
        "쉬운 이유: " + topic.get("reason", "") + "\n"
        "오늘 할 동작: " + fix_hint + "\n\n"
        "## 구성(정확히 3단, 소제목은 두 개만)\n"
        "1) 도입(소제목 없이 2~3문장)\n"
        "   첫 문장은 질문이 아니라 결론 팩트로 시작합니다. '~하신 적 있으신가요?' 같은 질문 도입, "
        "'~하는 분들이 많습니다'처럼 돌리는 말은 금지입니다.\n"
        "   이어서 독자가 그 신호를 느끼는 순간을 한 문장으로 짚어 공감을 만듭니다.\n"
        "2) ## 10초 자가 체크\n"
        "   '☐ '로 시작하는 체크 한 줄을 먼저 씁니다. 그 아래에 왜 그런지 쉬운 이유를 2~4문장으로 풉니다.\n"
        "   비유는 한 번이면 충분하고, 같은 원리를 다른 말로 반복하지 마세요.\n"
        "3) ## 오늘 1분 동작\n"
        "   바로 해볼 동작 1~2개를 '1.' '2.'로 씁니다. 각 줄에 동작, 방법, 횟수를 한 문장으로 넣습니다.\n\n"
        "## 분량(반드시 지킬 것)\n"
        "- 본문 전체(소제목과 체크 문장 포함): 공백 포함 800~1,150자.\n"
        "- 문단은 2~3문장마다 줄바꿈하고 4문장 이상 이어 붙이지 마세요.\n"
        "- 도입부 채우기, 하려는 말 미리 요약하기, '오늘날 ~한 시대에' 같은 상투구 금지.\n\n"
        "## 말투\n"
        "- 친근한 구어체 존댓말: '~해 보세요', '~거든요', '~죠'.\n"
        "- 괄호 안 영문 의학용어 절대 금지. '어깨 외회전(external rotation)' 같은 표기를 쓰지 말고 "
        "'어깨를 밖으로 돌리는 힘'처럼 일상어로 씁니다.\n"
        "- 번역투('~에 있어서', '~하는 것이 중요합니다', '이렇습니다')와 교과서 설명문 말투 금지.\n"
        "- 어려운 말은 한 번만 쓰고 바로 뒤에 쉬운 비유로 풀어 주세요.\n\n"
        "## 금지\n"
        "- 지어낸 환자·이름·클리닉 장면 금지.\n"
        "- 표와 요약 박스는 정말 필요할 때 1개까지만. 같은 내용을 요약으로 또 쓰지 마세요.\n"
        "- 진단, 완치 약속, 가짜 경력 금지. 날카로운 통증·저림·점점 심해지는 붓기가 있으면 "
        "전문가에게 보라고 안내하세요.\n"
        "- 이미지에 대해 설명하거나 요청하지 마세요. 이미지는 따로 1장 붙습니다.\n\n"
        "핵심 검색어('" + topic.get("keyword", "") + "')를 첫 두 문장 안에 한 번 자연스럽게 넣으세요.\n\n"
        "카테고리: 생활 통증\n"
        "주제: " + topic["title"] + "\n\n"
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
    """Keep the 3-stage body inside 800-1,150 visible characters."""
    count = body_char_count(body)
    if BODY_MIN_CHARS <= count <= BODY_MAX_CHARS:
        return body
    print("[Length] Body is " + str(count) + " visible chars - requesting a rewrite")
    direction = "줄여" if count > BODY_MAX_CHARS else "채워"
    prompt = (
        "아래 한국어 글을 공백 포함 " + str(BODY_MIN_CHARS) + "~" + str(BODY_MAX_CHARS)
        + "자로 다시 써 주세요. 지금은 " + str(count) + "자입니다. 내용을 " + direction + " 주세요.\n"
        "구조는 그대로 유지하세요: 도입 2~3문장 → '## 10초 자가 체크' 소제목 + '☐' 체크 한 줄 + "
        "쉬운 이유 2~4문장 → '## 오늘 1분 동작' 소제목 + '1.' '2.' 동작 1~2개.\n"
        "괄호 안 영문 의학용어 금지, 같은 원리 반복 금지, 지어낸 인물 금지, 표와 요약 박스 금지. "
        "친근한 구어체 한국어로 쓰세요.\n"
        "제목 없이 본문만 출력하세요.\n\n"
        "ARTICLE:\n" + body
    )
    try:
        rewritten = generate_text(prompt, max_tokens=2000, temperature=0.4)
    except Exception as e:
        print("[Length] Rewrite failed, keeping original: " + str(e)[:160])
        return body
    rewritten = (rewritten or "").strip()
    if rewritten.lower().startswith("title:"):
        rewritten = rewritten.split("---", 1)[-1].strip()
    new_count = body_char_count(rewritten)
    if not (BODY_MIN_CHARS - 20 <= new_count <= BODY_REWRITE_LIMIT) or "☐" not in rewritten:
        print("[Length] Rewrite rejected (" + str(new_count) + " chars or missing check)")
        return body
    print("[Length] Rewritten to " + str(new_count) + " visible chars")
    return rewritten


def generate_post(existing_titles=None, existing_topic_ids=None):
    topic = choose_topic(existing_titles, existing_topic_ids)
    print("[Generate] Topic: " + topic["title"])

    prompt = build_article_prompt(topic)
    full_text = generate_text(prompt, max_tokens=3000, temperature=0.7)

    title, body = parse_generated_post(full_text, topic)
    body = enforce_length(body, topic)

    if len(title) > 110:
        title = title[:107].rstrip() + "..."

    print("[Done] Title: " + title)
    print("[Done] Length: " + str(len(body)) + " chars")
    return {"title": title, "body": body, "topic": topic}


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


def make_image_html(img, margin_top="0"):
    """Image block with a clean alt attribute and no visible credit line.

    Attribution stays in an HTML comment only, so the credit is recorded without
    a 'Photo by ...' line breaking up the article.
    """
    alt = clean_image_alt(img)
    html = '<div style="margin:28px 0;margin-top:' + margin_top + ';">'
    html += ('<img src="' + html_lib.escape(img["url"], quote=True) + '" alt="' + alt + '"'
             ' loading="lazy" style="width:100%;height:auto;border-radius:10px;display:block;"/>')
    credit = " ".join(x for x in [img.get("source", ""), img.get("author", ""), img.get("author_url", "")] if x)
    if credit:
        html += "<!-- image credit: " + credit.replace("--", "-") + " -->"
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
        html += make_image_html(intro_image)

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
    html += get_series_nav_html(topic)
    return html


def request_google_indexing(post_url):
    import json as json_lib, time, base64
    service_account_json = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "")
    if not service_account_json:
        print("[Indexing] GOOGLE_SERVICE_ACCOUNT_JSON not set - skipping")
        return
    try:
        sa_info = json_lib.loads(service_account_json)
        now = int(time.time())
        header = base64.urlsafe_b64encode(
            json_lib.dumps({"alg": "RS256", "typ": "JWT"}).encode()
        ).rstrip(b"=").decode()
        payload_data = {
            "iss": sa_info["client_email"],
            "scope": "https://www.googleapis.com/auth/indexing",
            "aud": "https://oauth2.googleapis.com/token",
            "exp": now + 3600,
            "iat": now
        }
        payload_b64 = base64.urlsafe_b64encode(
            json_lib.dumps(payload_data).encode()
        ).rstrip(b"=").decode()
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import padding
        private_key = serialization.load_pem_private_key(
            sa_info["private_key"].encode(), password=None
        )
        sign_input = (header + "." + payload_b64).encode()
        signature = private_key.sign(sign_input, padding.PKCS1v15(), hashes.SHA256())
        jwt_token = header + "." + payload_b64 + "." + base64.urlsafe_b64encode(signature).rstrip(b"=").decode()
        token_response = requests.post(
            "https://oauth2.googleapis.com/token",
            data={"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": jwt_token},
            timeout=10
        )
        if token_response.status_code != 200:
            print("[Indexing] Token request failed: " + token_response.text[:200])
            return
        access_token = token_response.json().get("access_token", "")
        index_response = requests.post(
            "https://indexing.googleapis.com/v3/urlNotifications:publish",
            headers={"Authorization": "Bearer " + access_token, "Content-Type": "application/json"},
            json={"url": post_url, "type": "URL_UPDATED"},
            timeout=10
        )
        if index_response.status_code == 200:
            print("[Indexing] Request sent successfully! ✅ " + post_url)
        else:
            print("[Indexing] Request failed: " + index_response.text[:200])
    except Exception as e:
        print("[Indexing error] " + str(e))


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
            print("[Telegram] Failed: " + response.text[:200])
    except Exception as e:
        print("[Telegram error] " + str(e))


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
            print("[Facebook] Failed: " + response.text[:200])
    except Exception as e:
        print("[Facebook error] " + str(e))


def send_instagram(title, post_url, image_url, topic):
    instagram_account_id = os.environ.get("INSTAGRAM_ACCOUNT_ID", "")
    if not instagram_account_id or not FACEBOOK_ACCESS_TOKEN:
        return
    if not image_url:
        print("[Instagram] No image, skipping")
        return
    sport_emoji = SPORT_EMOJI.get(topic["sport"], "🏆")
    caption = sport_emoji + " " + title + "\n\n자세히 보기 👉 " + post_url
    try:
        r1 = requests.post(
            "https://graph.facebook.com/v19.0/" + instagram_account_id + "/media",
            data={"image_url": image_url, "caption": caption, "access_token": FACEBOOK_ACCESS_TOKEN},
            timeout=30
        )
        if r1.status_code != 200:
            print("[Instagram] Container failed: " + r1.text[:200])
            return
        creation_id = r1.json().get("id", "")
        if not creation_id:
            print("[Instagram] No creation_id")
            return
        r2 = requests.post(
            "https://graph.facebook.com/v19.0/" + instagram_account_id + "/media_publish",
            data={"creation_id": creation_id, "access_token": FACEBOOK_ACCESS_TOKEN},
            timeout=30
        )
        if r2.status_code == 200:
            print("[Instagram] Shared!")
        else:
            print("[Instagram] Publish failed: " + r2.text[:200])
    except Exception as e:
        print("[Instagram error] " + str(e))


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
                "status": "LIVE"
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


if __name__ == "__main__":
    print("=" * 50)
    print("AutoBlog Everyday Signal Publisher (Korean)")
    print("Run time: " + datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    print("=" * 50)
    try:
        # 1) look at what is already live so the same topic never ships twice
        existing_titles = get_blogger_post_titles()
        existing_topic_ids = get_blogger_topic_ids()
        post = generate_post(existing_titles, existing_topic_ids)
        # 2) exactly one on-topic free stock photo
        images = get_images_for_topic(post["topic"], limit=1)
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
