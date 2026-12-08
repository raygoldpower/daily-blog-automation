"""유명 명언 → 한지·수채화 5컷 스포츠 동기부여 릴스 (1080x1920, 나레이션 없음).

흐름
    명언 하나를 고른다(저장소에 큐레이션한 '실제로 남겨진' 명언, 창작·왜곡 없음).
      - 블로그와 무관하게 매일 독립 실행한다. 요일 회전으로 시작해 최근 쓴
        명언(id)과 인물(author), 분위기(mood)를 피한다.
      - 명언은 운동선수 발언에 한정하지 않는다. 철학자·작가·지도자·과학자·스포츠인의
        유명한 말을 고르되, 화면과 연출은 언제나 스포츠(트랙·코트·체육관·재기)다.
      - 명언마다 mood가 붙고 그 mood의 BGM이 함께 따라간다.
    -> 명언 하나를 다섯 컷 스토리로 푼다(총 24.0초).
        1  표지   4.5s  오늘의 한 줄 + 명언 + 인물 + 노란 형광펜 한 줄
        2  원칙1  4.5s  번호가 붙은 실천 원칙 + 훈련·루틴 장면 + 한 줄 마무리
        3  원칙2  4.5s
        4  원칙3  4.5s
        5  원칙4  6.0s  마지막 컷. 묵직한 한 방으로 끝낸다
    -> 배경은 한지(#F6F0E5→#EDE4D3) 질감, 컷마다 상단에 수채화 일러스트 한 장
    -> 글자는 저장소 동봉 명조체(Noto Serif KR, OFL). 제목은 살짝 굵게(stroke 1px)
    -> 컷 경계는 0.24초 한지 디졸브(글자 겹침 없음), 컷마다 1.00→1.045 미세 줌
    -> BGM은 mood별 트랙(assets/bgm_*.mp3)만. AI 음성 없음.

스토리
    - GEMINI_API_KEY가 있으면 명언에 맞는 5컷 스토리(표지 한 줄·마무리 한 줄·실천 원칙 4개)를
      생성해 검증한다. 검증을 통과하지 못하거나 키가 없으면 저장소에 큐레이션한
      STORY_POOL로 대체한다(같은 명언 id의 스토리).
    - 명언 인용은 창작·왜곡하지 않는다. 화면의 명언은 QUOTES의 번역문(build + kill)에서
      잘라 온 부분만 쓰고, 생성 모델이 만든 문장은 인용이 아니라 우리말 원칙에만 쓴다.
    - 수채화 일러스트: GEMINI_API_KEY + SHORTS_AI_ART=auto(기본)면 컷마다 생성하고,
      실패하거나 꺼져 있으면 assets/watercolor/의 5장을 순서대로 쓴다.

Usage
    python3 make_short.py --out downloads/short.mp4                 # 오늘의 명언
    python3 make_short.py --dry-run                                 # 고른 명언 + 스토리 + 캡션만 출력
    python3 make_short.py --list-quotes                             # 명언 풀 전체 보기
    python3 make_short.py --quote-id churchill-never-give-in --out short.mp4
    python3 make_short.py --mood quiet_grit --out short.mp4         # 분위기 지정
    python3 make_short.py --script story.json --out short.mp4       # 스토리 직접 지정
    python3 make_short.py --upload --privacy public --out short.mp4
    python3 make_short.py --upload --force                          # 오늘 이미 올렸어도 다시
    python3 make_short.py --upload --reels --out short.mp4          # 유튜브 + 인스타 릴스
    python3 make_short.py --upload --reels --fb-reels --threads    # 유튜브 + 인스타·페북 릴스 + 스레드

같은 날 두 번 올리지 않는다: 업로드에 성공하면 assets/recent_quotes.txt에 그날 날짜와
명언 id·인물·분위기를 남긴다. --upload 실행에서 오늘 날짜 기록이 이미 있으면 영상을
만들지 않고 `[Skip] Already published today (...)`를 출력한 뒤 exit 0으로 끝난다
(--force 로 무시). 다음 날 실행은 이 기록을 보고 다른 명언·다른 인물을 고른다.

Environment (all optional)
    GEMINI_API_KEY / GEMINI_MODEL                          스토리·일러스트 생성
    SHORTS_AI_ART (auto|0|1, default auto)                 AI 수채화 생성 여부
    YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN     upload (YouTube)
    IG_UMSPORTS_USER_ID / IG_UMSPORTS_ACCESS_TOKEN        --reels upload
    IG_GRAPH_VERSION (default v23.0)                        Graph API 버전
    FB_UMSPORTS_ACCESS_TOKEN / FB_UMSPORTS_PAGE_ID        --fb-reels upload
        (없으면 IG_UMSPORTS_ACCESS_TOKEN 을 그대로 쓰고, 페이지 id는 토큰의 /me 로 확인한다)
    THREADS_USER_ID / THREADS_ACCESS_TOKEN               --threads upload
        (토큰이 없으면 [Threads] Skip (no token) 으로 건너뛴다. 본문은 500자까지)
    GITHUB_TOKEN / GITHUB_REPOSITORY                     --threads 공개 영상 주소
        (워크플로가 주는 토큰으로 임시 릴리스 에셋을 만들어 쓰고, 게시 뒤 지운다)
    SHORTS_SECONDS (default 24)        영상 길이(초). 기본 구성은 4.5+4.5+4.5+4.5+6.0
    SHORTS_BGM_VOLUME (default 1.0)
    SHORTS_QUOTE_STATE (default assets/recent_quotes.txt)   최근 명언 기록
"""

import argparse
import base64
import datetime
import http.client
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.parse

import requests

DEFAULT_QUOTE_STATE = os.environ.get("SHORTS_QUOTE_STATE", "assets/recent_quotes.txt")
DEFAULT_BGM_VOLUME = float(os.environ.get("SHORTS_BGM_VOLUME", "1.0"))
KST = datetime.timezone(datetime.timedelta(hours=9))


def today_kst():
    """한국시간(Asia/Seoul) 기준 오늘 날짜."""
    return datetime.datetime.now(KST).date()
# 다섯 컷: 앞 네 컷 4.5초, 마지막 컷만 6.0초 — 마지막에 여운을 더 준다.
SLIDE_SECONDS = (4.5, 4.5, 4.5, 4.5, 6.0)
DURATION = float(os.environ.get("SHORTS_SECONDS", str(sum(SLIDE_SECONDS))))
WIDTH, HEIGHT, FPS = 1080, 1920, 30
BRAND_HANDLE = "@umsportskorea"
BGM_FADE_IN = 0.4        # seconds: 조용한 도입을 살리려고 아주 짧게
BGM_FADE_OUT = 1.6       # seconds: 마지막 컷에서 여운을 남기며 사라진다
BGM_PEAK_LIMIT = 0.97    # true peak 방어(리미터)
RECENT_QUOTE_HISTORY = 14    # 같은 명언이 다시 나오지 않는 기간(일)
RECENT_AUTHOR_HISTORY = 8    # 같은 인물이 다시 나오지 않는 기간(일)

# --- 한지·수채화 스타일 토큰 (시안 work/quote-reels-preview 와 같은 값) --------
SLIDE_NAMES = ("cover", "1", "2", "3", "4")
DIP = 0.24               # 컷 경계 한지 디졸브 반폭(초)
ZOOM = 0.045             # 컷마다 1.00 → 1.045 미세 줌
MARGIN = 110             # 좌우 여백(px)
TEXT_W = WIDTH - MARGIN * 2          # 860px
TEXT_TOP = 878           # 글자 블록이 시작하는 y
TEXT_BOTTOM = 1748       # 워터마크 위로 글자가 넘지 않는 한계
ART_HEIGHT = 700         # 상단 수채화 일러스트 높이
ART_FADE = 0.70          # 일러스트가 한지로 녹아드는 지점(높이 비율)
PAPER_TOP = (246, 240, 229)      # #F6F0E5
PAPER_BOTTOM = (237, 228, 211)   # #EDE4D3
INK = (44, 38, 32)               # #2C2620
INK_SOFT = (74, 66, 58)          # #4A423A
INK_ATTR = (128, 116, 101)       # #807465
INK_MARK = (166, 156, 140)       # #A69C8C
HILITE = (250, 205, 76)          # #FACD4C
WATERMARK_SIZE = 25
WATERMARK_Y = 1816
LINE_FACTOR = 1.24       # 줄 간격 = 글자 크기 × 1.24
# 종류별 글자 크기(px)와 자간, 굵기(stroke) — 시안 값 그대로
TYPE = {
    "hook": {"size": 60, "tracking": 2.0, "color": INK, "stroke": 1},
    "quote": {"size": 46, "tracking": 1.0, "color": INK_SOFT, "stroke": 0},
    "attr": {"size": 27, "tracking": 4.0, "color": INK_ATTR, "stroke": 0},
    "close": {"size": 46, "tracking": 1.0, "color": INK, "stroke": 0, "highlight": True},
    "cheer": {"size": 34, "tracking": 1.5, "color": INK_ATTR, "stroke": 0},
    "head": {"size": 54, "tracking": 1.0, "color": INK, "stroke": 1},
    "body": {"size": 46, "tracking": 1.0, "color": INK_SOFT, "stroke": 0},
}
# 컷마다 오는 글자 블록 사이의 여백(px)
GAP_AFTER = {"hook": 74, "quote": 16, "attr": 86, "head": 76, "body": 80, "close": 44}
MIN_FONT_SIZE = 24       # 넘칠 때 줄여 내려가는 하한
# 한 컷에 올릴 수 있는 (최대 줄 수, 줄당 최대 글자) — 생성 문장 검증에도 같은 값을 쓴다.
TEXT_LIMITS = {
    "hook": (2, 12),
    "quote": (3, 17),
    "close": (1, 18),
    "head": (2, 12),
    "body": (3, 18),
}
ART_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "watercolor")
FALLBACK_ART = tuple(os.path.join(ART_DIR, name) for name in (
    "01_dawn_run.png", "02_shoes_door.png", "03_desk_candle.png",
    "04_court_dawn.png", "05_hill_sunrise.png"))
# 저장소에 명조체(OFL)를 함께 두어 로컬·GitHub Actions가 같은 글자를 쓴다.
FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "fonts")
FONT_FILE_HINTS = (
    os.path.join(FONT_DIR, "NotoSerifKR-Regular.otf"),
    "/usr/share/fonts/pickle-hwp/NotoSerifCJKkr-Regular.otf",
    "/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSerifCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSerifCJKkr-Regular.otf",
    "/usr/share/fonts/truetype/nanum/NanumMyeongjo.ttf",
    "/usr/share/fonts/truetype/nanum/NanumMyeongjoBold.ttf",
)
YOUTUBE_UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos"
TRANSIENT_STATUS = (429, 500, 502, 503, 504)
GEMINI_TEXT_MODELS = tuple(model for model in (
    os.environ.get("GEMINI_MODEL") or "gemini-2.5-flash",
    "gemini-flash-latest",
    "gemini-2.5-flash-lite",
    "gemini-2.0-flash") if model)
IMAGE_MODELS = tuple(model for model in (
    os.environ.get("SHORTS_IMAGE_MODEL") or "gemini-3.1-flash-lite-image",
    "gemini-3.1-flash-image",
    "gemini-2.5-flash-image") if model)
IMAGE_PROMPT_SUFFIX = ("soft watercolor and gouache illustration on warm cream korean "
                       "hanji paper, muted pastel palette, gentle morning light, "
                       "no text, no letters, no logo, no watermark")


# ---------------------------------------------------------------------------
# 분위기(mood): BGM 한 곡을 고른다
# ---------------------------------------------------------------------------
# warm_piano     위로·격려·다시 일어남 — 따뜻한 피아노와 스트링
# epic_orchestra 한계 돌파·결의·승부 — 묵직한 오케스트라
# quiet_grit     고독한 훈련·인내·버팀 — 절제된 첼로와 피아노 맥박
MOODS = {
    "warm_piano": {"label": "위로 · 격려 · 다시 일어남",
                   "bgm": "assets/bgm_warm_piano.mp3"},
    "epic_orchestra": {"label": "한계 돌파 · 결의 · 승부",
                       "bgm": "assets/bgm_epic_orchestra.mp3"},
    "quiet_grit": {"label": "고독한 훈련 · 인내 · 버팀",
                   "bgm": "assets/bgm_quiet_grit.mp3"},
}
DEFAULT_MOOD = "warm_piano"


def mood_of(quote):
    """명언의 분위기 이름. 모르는 값이면 기본값."""
    mood = str((quote or {}).get("mood") or "").strip()
    return mood if mood in MOODS else DEFAULT_MOOD


# ---------------------------------------------------------------------------
# 명언 데이터베이스 (실제 발언만. 화면 문구는 아래 번역문에서 잘라 쓴다)
# ---------------------------------------------------------------------------
# 각 항목
#   id       상태 파일에 남는 식별자
#   author   화면·설명란에 쓰는 이름 / author_en 영문 이름
#   role     한 줄 소개
#   mood     warm_piano · epic_orchestra · quiet_grit
#   original 원문. 확인된 원문이 없으면 빈 문자열
#   ko       번역 전문(설명란에 그대로 싣는다)
#   build    화면 build 컷에 올리는 앞부분: ko에서 잘라낸 연속 구간
#   kill     화면 kill 컷에 올리는 킬 포인트: build 뒤에 바로 이어지는 구간
#   context  이 말이 나온 자리(설명란 한 줄)
#   themes   결(설명·검색용)
#   queries  스포츠 장면 사진 검색어 네 개 — intro · build · kill · linger 순서
#   title    유튜브 제목용 핵심 구절
#   keywords 설명란 핵심 키워드
QUOTES = [
    # --- 다시 일어남 · 포기 직전의 버팀 -------------------------------------
    {
        "id": "churchill-never-give-in",
        "author": "윈스턴 처칠", "author_en": "Winston Churchill",
        "role": "영국 총리 · 제2차 세계대전 지도자",
        "mood": "epic_orchestra",
        "original": "…never give in, never give in, never, never, never—in nothing, "
                    "great or small, large or petty—never give in except to "
                    "convictions of honour and good sense.",
        "ko": "크든 작든, 어떤 일에도 결코 굴하지 마라. 결코, 결코, 결코. "
              "명예와 양심에 어긋나는 일이 아니라면 결코 굴하지 마라.",
        "build": "크든 작든, 어떤 일에도",
        "kill": "결코 굴하지 마라.",
        "context": "1941년 10월 29일 해로우 스쿨 연설. '결코 굴하지 마라'로 남은 문장.",
        "themes": ["perseverance", "courage", "resilience"],
        "queries": ("stadium tunnel players", "athlete stair sprint",
                    "boxing training ring", "stadium floodlights night"),
        "title": "결코 굴하지 마라",
        "keywords": ["버팀", "용기", "포기"],
    },
    {
        "id": "seneca-difficult",
        "author": "세네카", "author_en": "Seneca",
        "role": "로마 철학자 · 스토아",
        "mood": "epic_orchestra",
        "original": "It is not because things are difficult that we do not dare; "
                    "it is because we do not dare that they are difficult.",
        "ko": "일이 어려워서 시작하지 못하는 것이 아니다. 시작하지 않아서 "
              "그 일이 어려워지는 것이다.",
        "build": "일이 어려워서 시작하지 못하는 것이 아니다.",
        "kill": "시작하지 않아서 그 일이 어려워지는 것이다.",
        "context": "세네카가 루킬리우스에게 보낸 편지 104번.",
        "themes": ["courage", "action", "fear"],
        "queries": ("running track dawn", "athlete lacing shoes",
                    "sprinter starting blocks", "empty track dusk"),
        "title": "시작하지 않아서 어려워진다",
        "keywords": ["시작", "용기", "도전"],
    },
    {
        "id": "seneca-time",
        "author": "세네카", "author_en": "Seneca",
        "role": "로마 철학자 · 스토아",
        "mood": "quiet_grit",
        "original": "It is not that we have a short time to live, but that we "
                    "waste a lot of it.",
        "ko": "삶이 짧은 것이 아니라, 우리가 그것을 많이 흘려보내는 것이다.",
        "build": "삶이 짧은 것이 아니라,",
        "kill": "우리가 그것을 많이 흘려보내는 것이다.",
        "context": "세네카 『삶의 짧음에 대하여』 첫머리.",
        "themes": ["time", "focus", "habit"],
        "queries": ("swimming pool lane", "swimmer training laps",
                    "swimmer racing dive", "pool water surface"),
        "title": "삶이 짧은 게 아니라 흘려보낸다",
        "keywords": ["시간", "오늘", "집중"],
    },
    {
        "id": "aurelius-mind",
        "author": "마르쿠스 아우렐리우스", "author_en": "Marcus Aurelius",
        "role": "로마 황제 · 『명상록』",
        "mood": "quiet_grit",
        "original": "You have power over your mind — not outside events. Realize "
                    "this, and you will find strength.",
        "ko": "당신은 마음은 다스릴 수 있다. 바깥의 일은 그렇지 않다. 이것을 알면 "
              "힘이 생긴다.",
        "build": "당신은 마음은 다스릴 수 있다. 바깥의 일은 그렇지 않다.",
        "kill": "이것을 알면 힘이 생긴다.",
        "context": "마르쿠스 아우렐리우스 『명상록』.",
        "themes": ["focus", "resilience", "mind"],
        "queries": ("weight room dark", "barbell chalk lift",
                    "deadlift lockout", "gym window dawn"),
        "title": "마음은 다스릴 수 있다",
        "keywords": ["마음", "멘탈", "집중"],
    },
    {
        "id": "epictetus-view",
        "author": "에픽테토스", "author_en": "Epictetus",
        "role": "그리스 철학자 · 스토아",
        "mood": "warm_piano",
        "original": "Men are disturbed not by things, but by the views which they "
                    "take of them.",
        "ko": "사람을 흔드는 것은 일이 아니라, 그 일을 보는 생각이다.",
        "build": "사람을 흔드는 것은 일이 아니라,",
        "kill": "그 일을 보는 생각이다.",
        "context": "에픽테토스 『엥키리디온』 5장의 가르침.",
        "themes": ["mind", "resilience", "focus"],
        "queries": ("climbing wall gym", "climber training grip",
                    "climber summit reach", "climbing gym quiet"),
        "title": "사람을 흔드는 것은 생각이다",
        "keywords": ["반응", "마음", "태도"],
    },
    {
        "id": "helen-keller-overcoming",
        "author": "헬렌 켈러", "author_en": "Helen Keller",
        "role": "작가 · 활동가",
        "mood": "warm_piano",
        "original": "Although the world is full of suffering, it is full also of "
                    "the overcoming of it.",
        "ko": "세상은 고통으로 가득하지만, 그것을 이겨내는 사람들로도 가득하다.",
        "build": "세상은 고통으로 가득하지만,",
        "kill": "그것을 이겨내는 사람들로도 가득하다.",
        "context": "헬렌 켈러의 수필 『낙천주의』(1903).",
        "themes": ["resilience", "hope", "courage"],
        "queries": ("running track sunrise", "runner stretching dawn",
                    "runner crossing finish", "track golden hour"),
        "title": "고통을 이겨내는 사람들",
        "keywords": ["위로", "회복", "사람"],
    },
    {
        "id": "hugo-night",
        "author": "빅토르 위고", "author_en": "Victor Hugo",
        "role": "프랑스 작가 · 『레 미제라블』",
        "mood": "warm_piano",
        "original": "Even the darkest night will end and the sun will rise.",
        "ko": "가장 어두운 밤도 끝나고, 해는 뜬다.",
        "build": "가장 어두운 밤도 끝나고,",
        "kill": "해는 뜬다.",
        "context": "빅토르 위고 『레 미제라블』에 나오는 문장.",
        "themes": ["hope", "resilience", "time"],
        "queries": ("mountain trail dawn", "trail runner climbing",
                    "runner crest ridge", "trail ridge sunrise"),
        "title": "가장 어두운 밤도 끝난다",
        "keywords": ["희망", "새벽", "재기"],
    },
    {
        "id": "nietzsche-stronger",
        "author": "프리드리히 니체", "author_en": "Friedrich Nietzsche",
        "role": "독일 철학자",
        "mood": "quiet_grit",
        "original": "What does not kill me makes me stronger.",
        "ko": "나를 죽이지 못하는 것은 나를 더 강하게 만든다.",
        "build": "나를 죽이지 못하는 것은",
        "kill": "나를 더 강하게 만든다.",
        "context": "니체 『우상의 황혼』 잠언 8번.",
        "themes": ["endurance", "resilience", "growth"],
        "queries": ("boxing gym heavy bag", "boxer training sweat",
                    "boxer sparring ring", "boxing gym dark"),
        "title": "나를 더 강하게 만든다",
        "keywords": ["인내", "강함", "회복"],
    },
    {
        "id": "beckett-fail-better",
        "author": "사무엘 베케트", "author_en": "Samuel Beckett",
        "role": "아일랜드 작가 · 노벨문학상",
        "mood": "quiet_grit",
        "original": "Try again. Fail again. Fail better.",
        "ko": "또 시도해라. 또 실패해라. 더 잘 실패해라.",
        "build": "또 시도해라. 또 실패해라.",
        "kill": "더 잘 실패해라.",
        "context": "베케트의 산문 『Worstward Ho』(1983).",
        "themes": ["failure", "perseverance", "effort"],
        "queries": ("gymnastics gym chalk", "gymnast practice fall",
                    "gymnast landing mat", "gym empty evening"),
        "title": "더 잘 실패해라",
        "keywords": ["실패", "재도전", "성장"],
    },
    {
        "id": "maya-defeats",
        "author": "마야 안젤로", "author_en": "Maya Angelou",
        "role": "미국 시인 · 작가",
        "mood": "warm_piano",
        "original": "You may encounter many defeats, but you must not be defeated.",
        "ko": "패배는 여러 번 만나도, 패배자가 되지는 마라.",
        "build": "패배는 여러 번 만나도,",
        "kill": "패배자가 되지는 마라.",
        "context": "마야 안젤로가 인터뷰에서 남긴 말.",
        "themes": ["failure", "resilience", "courage"],
        "queries": ("running track rain", "runner hill repeats",
                    "runner finish line", "track rain dusk"),
        "title": "패배자가 되지는 마라",
        "keywords": ["패배", "재기", "버팀"],
    },
    {
        "id": "mlk-measure",
        "author": "마틴 루서 킹", "author_en": "Martin Luther King Jr.",
        "role": "목사 · 시민권 운동 지도자",
        "mood": "epic_orchestra",
        "original": "The ultimate measure of a man is not where he stands in "
                    "moments of comfort and convenience, but where he stands at "
                    "times of challenge and controversy.",
        "ko": "사람의 가치는 편안할 때가 아니라, 도전과 논쟁의 한가운데서 드러난다.",
        "build": "사람의 가치는 편안할 때가 아니라,",
        "kill": "도전과 논쟁의 한가운데서 드러난다.",
        "context": "마틴 루서 킹 『사랑의 힘』(1963)의 한 구절.",
        "themes": ["courage", "purpose", "pressure"],
        "queries": ("stadium crowd dusk", "team huddle pitch",
                    "soccer tackle match", "stadium lights night"),
        "title": "가치는 도전 한가운데서",
        "keywords": ["가치", "도전", "용기"],
    },
    {
        "id": "edison-perspiration",
        "author": "토머스 에디슨", "author_en": "Thomas Edison",
        "role": "발명가",
        "mood": "quiet_grit",
        "original": "Genius is one percent inspiration and ninety-nine percent "
                    "perspiration.",
        "ko": "천재는 1퍼센트의 영감과 99퍼센트의 땀이다.",
        "build": "천재는 1퍼센트의 영감과",
        "kill": "99퍼센트의 땀이다.",
        "context": "에디슨이 1903년 인터뷰에서 한 말.",
        "themes": ["effort", "discipline", "perseverance"],
        "queries": ("gym weights floor", "athlete sweat towel",
                    "heavy barbell squat", "gym mirror steam"),
        "title": "99퍼센트의 땀",
        "keywords": ["땀", "노력", "훈련"],
    },
    {
        "id": "einstein-moving",
        "author": "알베르트 아인슈타인", "author_en": "Albert Einstein",
        "role": "물리학자",
        "mood": "warm_piano",
        "original": "It is the same with people as it is with riding a bike. Only "
                    "when moving can one comfortably maintain one's balance.",
        "ko": "자전거처럼, 계속 움직여야 균형을 잡는다.",
        "build": "자전거처럼,",
        "kill": "계속 움직여야 균형을 잡는다.",
        "context": "아인슈타인이 1930년 아들 에두아르에게 보낸 편지.",
        "themes": ["action", "perseverance", "habit"],
        "queries": ("cycling road sunrise", "cyclist climbing hill",
                    "cyclist sprint finish", "road bike sunset"),
        "title": "움직여야 균형을 잡는다",
        "keywords": ["계속", "균형", "전진"],
    },
    {
        "id": "goethe-apply",
        "author": "요한 볼프강 폰 괴테", "author_en": "Johann Wolfgang von Goethe",
        "role": "독일 작가 · 『파우스트』",
        "mood": "epic_orchestra",
        "original": "Es ist nicht genug zu wissen, man muss auch anwenden; es ist "
                    "nicht genug zu wollen, man muss auch tun.",
        "ko": "아는 것만으로는 부족하다. 적용해야 한다. 바라는 것만으로는 부족하다. "
              "해야 한다.",
        "build": "아는 것만으로는 부족하다. 적용해야 한다.",
        "kill": "바라는 것만으로는 부족하다. 해야 한다.",
        "context": "괴테 『빌헬름 마이스터의 편력시대』.",
        "themes": ["action", "discipline", "effort"],
        "queries": ("swimming pool blocks", "swimmer underwater turn",
                    "swimmer touch wall", "pool lane lines"),
        "title": "알아도 해야 한다",
        "keywords": ["실행", "행동", "결심"],
    },
    {
        "id": "gandhi-will",
        "author": "마하트마 간디", "author_en": "Mahatma Gandhi",
        "role": "인도 독립운동 지도자",
        "mood": "epic_orchestra",
        "original": "Strength does not come from physical capacity. It comes from "
                    "an indomitable will.",
        "ko": "힘은 몸에서 나오지 않는다. 굴하지 않는 의지에서 나온다.",
        "build": "힘은 몸에서 나오지 않는다.",
        "kill": "굴하지 않는 의지에서 나온다.",
        "context": "간디가 1920년 『영 인디아』에 쓴 글 '칼의 교리'.",
        "themes": ["courage", "resilience", "mind"],
        "queries": ("rowing river dawn", "rower training erg",
                    "rowing race sprint", "river rowing dusk"),
        "title": "의지에서 나오는 힘",
        "keywords": ["의지", "힘", "버팀"],
    },
    {
        "id": "wooden-do",
        "author": "존 우든", "author_en": "John Wooden",
        "role": "농구 감독 · NCAA 10회 우승",
        "mood": "warm_piano",
        "original": "Do not let what you cannot do interfere with what you can do.",
        "ko": "할 수 없는 것이, 할 수 있는 일을 가로막게 하지 마라.",
        "build": "할 수 없는 것이,",
        "kill": "할 수 있는 일을 가로막게 하지 마라.",
        "context": "존 우든 감독이 선수들에게 남긴 말.",
        "themes": ["focus", "growth", "effort"],
        "queries": ("basketball gym morning", "player free throws",
                    "player layup drill", "empty court night"),
        "title": "할 수 있는 일에 집중하라",
        "keywords": ["집중", "최선", "성장"],
    },
    {
        "id": "jeong-ju-young",
        "author": "정주영", "author_en": "Chung Ju-yung",
        "role": "현대그룹 창업자",
        "mood": "epic_orchestra",
        "original": "시련은 있어도 실패는 없다.",
        "ko": "시련은 있어도 실패는 없다.",
        "build": "시련은 있어도",
        "kill": "실패는 없다.",
        "context": "정주영 현대그룹 창업자의 말로 널리 알려진 문장.",
        "themes": ["perseverance", "courage", "action"],
        "queries": ("marathon start line", "runner early miles",
                    "runner final stretch", "finish line crowd"),
        "title": "시련은 있어도 실패는 없다",
        "keywords": ["시련", "실패", "도전"],
    },
    {
        "id": "yi-sun-sin",
        "author": "이순신", "author_en": "Yi Sun-sin",
        "role": "조선 수군 장군",
        "mood": "epic_orchestra",
        "original": "죽고자 하면 살고, 살고자 하면 죽는다.",
        "ko": "죽고자 하면 살고, 살고자 하면 죽는다.",
        "build": "죽고자 하면 살고,",
        "kill": "살고자 하면 죽는다.",
        "context": "이순신 장군의 『난중일기』에 남은 말.",
        "themes": ["courage", "risk", "purpose"],
        "queries": ("archery range dawn", "archer drawing bow",
                    "arrow hitting target", "archery range quiet"),
        "title": "죽고자 하면 살고",
        "keywords": ["결의", "용기", "각오"],
    },
    # --- 스포츠인 -----------------------------------------------------------
    {
        "id": "jordan-failure",
        "author": "마이클 조던", "author_en": "Michael Jordan",
        "role": "농구 · NBA 6회 우승",
        "mood": "quiet_grit",
        "original": "I've missed more than 9,000 shots in my career. I've lost almost "
                    "300 games. Twenty-six times, I've been trusted to take the "
                    "game-winning shot and missed. I've failed over and over and over "
                    "again in my life. And that is why I succeed.",
        "ko": "나는 커리어에서 9,000개가 넘는 슛을 놓쳤다. 경기에서 거의 300번 졌다. "
              "결승슛을 맡은 26번의 순간에도 놓쳤다. 나는 인생에서 계속, 계속, 또 계속 "
              "실패했다. 그래서 내가 성공한 것이다.",
        "build": "나는 인생에서 계속, 계속, 또 계속 실패했다.",
        "kill": "그래서 내가 성공한 것이다.",
        "context": "나이키 'Failure' 광고에서 자신의 실패 기록을 직접 읊은 문장.",
        "themes": ["failure", "perseverance", "effort"],
        "queries": ("basketball arena", "basketball training",
                    "basketball game dunk", "basketball court night"),
        "title": "계속 실패했기에 성공했다",
        "keywords": ["실패", "끈기", "도전"],
    },
    {
        "id": "jordan-accept",
        "author": "마이클 조던", "author_en": "Michael Jordan",
        "role": "농구 · NBA 6회 우승",
        "mood": "epic_orchestra",
        "original": "I can accept failure, everyone fails at something. "
                    "But I can't accept not trying.",
        "ko": "나는 실패는 받아들일 수 있다. 누구나 무언가에 실패한다. "
              "하지만 시도하지 않는 것은 받아들일 수 없다.",
        "build": "누구나 무언가에 실패한다.",
        "kill": "하지만 시도하지 않는 것은 받아들일 수 없다.",
        "context": "조던이 여러 인터뷰에서 되풀이한 말.",
        "themes": ["failure", "courage", "action"],
        "queries": ("basketball arena", "basketball training",
                    "basketball game dunk", "basketball court night"),
        "title": "시도하지 않는 것만은 못 받아들인다",
        "keywords": ["시도", "실패", "도전"],
    },
    {
        "id": "jordan-make-it-happen",
        "author": "마이클 조던", "author_en": "Michael Jordan",
        "role": "농구 · NBA 6회 우승",
        "mood": "epic_orchestra",
        "original": "Some people want it to happen, some wish it would happen, "
                    "others make it happen.",
        "ko": "어떤 사람은 일이 일어나길 바란다. 어떤 사람은 일어나길 빌고, "
              "어떤 사람은 일어나게 만든다.",
        "build": "어떤 사람은 일어나길 빌고,",
        "kill": "어떤 사람은 일어나게 만든다.",
        "context": "조던이 자신의 훈련 태도를 설명하며 남긴 말.",
        "themes": ["action", "discipline", "effort"],
        "queries": ("basketball arena", "basketball training",
                    "basketball game dunk", "basketball court night"),
        "title": "일어나게 만드는 사람",
        "keywords": ["행동", "실행", "태도"],
    },
    {
        "id": "kobe-pressure",
        "author": "코비 브라이언트", "author_en": "Kobe Bryant",
        "role": "농구 · NBA 5회 우승",
        "mood": "epic_orchestra",
        "original": "Everything negative — pressure, challenges — is all an "
                    "opportunity for me to rise.",
        "ko": "모든 부정적인 것, 압박과 도전은 나를 더 높이 올려줄 기회일 뿐이다.",
        "build": "모든 부정적인 것, 압박과 도전은",
        "kill": "나를 더 높이 올려줄 기회일 뿐이다.",
        "context": "코비가 압박을 대하는 태도를 설명하며 한 말.",
        "themes": ["courage", "pressure", "resilience"],
        "queries": ("basketball arena", "basketball training",
                    "basketball game dunk", "basketball court night"),
        "title": "압박은 나를 올려줄 기회일 뿐",
        "keywords": ["압박", "멘탈", "반등"],
    },
    {
        "id": "kobe-work",
        "author": "코비 브라이언트", "author_en": "Kobe Bryant",
        "role": "농구 · NBA 5회 우승",
        "mood": "quiet_grit",
        "original": "Great things come from hard work and perseverance. No excuses.",
        "ko": "위대한 일은 노력과 끈기에서 나온다. 변명은 없다.",
        "build": "위대한 일은 노력과 끈기에서 나온다.",
        "kill": "변명은 없다.",
        "context": "코비가 '맘바 멘탈리티'를 설명할 때 자주 쓴 문장.",
        "themes": ["effort", "discipline", "perseverance"],
        "queries": ("basketball arena", "basketball training",
                    "basketball game dunk", "basketball court night"),
        "title": "위대한 일은 노력과 끈기에서",
        "keywords": ["노력", "끈기", "훈련"],
    },
    {
        "id": "ali-suffer",
        "author": "무하마드 알리", "author_en": "Muhammad Ali",
        "role": "복싱 · 헤비급 세계 챔피언",
        "mood": "quiet_grit",
        "original": "I hated every minute of training, but I said, 'Don't quit. "
                    "Suffer now and live the rest of your life as a champion.'",
        "ko": "훈련의 매 순간이 싫었다. 하지만 나는 말했다. 그만두지 마. 지금 고통을 "
              "견디고, 남은 인생을 챔피언으로 살아.",
        "build": "그만두지 마.",
        "kill": "지금 고통을 견디고, 남은 인생을 챔피언으로 살아.",
        "context": "알리가 훈련을 견디며 스스로에게 한 말.",
        "themes": ["endurance", "effort", "perseverance"],
        "queries": ("boxing gym", "boxer training",
                    "boxing match ring", "boxing ring night"),
        "title": "지금 견디고, 챔피언으로 살아라",
        "keywords": ["인내", "훈련", "챔피언"],
    },
    {
        "id": "ali-pebble",
        "author": "무하마드 알리", "author_en": "Muhammad Ali",
        "role": "복싱 · 헤비급 세계 챔피언",
        "mood": "quiet_grit",
        "original": "It isn't the mountains ahead to climb that wear you out; "
                    "it's the pebble in your shoe.",
        "ko": "너를 지치게 하는 것은 눈앞의 큰 산이 아니라, 신발 속의 작은 돌멩이다.",
        "build": "너를 지치게 하는 것은 눈앞의 큰 산이 아니라,",
        "kill": "신발 속의 작은 돌멩이다.",
        "context": "알리가 어려움의 정체를 짚으며 남긴 말.",
        "themes": ["focus", "patience", "habit"],
        "queries": ("boxing gym", "boxer training",
                    "boxing match ring", "boxing ring night"),
        "title": "신발 속 작은 돌멩이",
        "keywords": ["집중", "습관", "디테일"],
    },
    {
        "id": "serena-recover",
        "author": "세레나 윌리엄스", "author_en": "Serena Williams",
        "role": "테니스 · 그랜드슬램 23회 우승",
        "mood": "warm_piano",
        "original": "I really think a champion is defined not by their wins but by "
                    "how they can recover when they fall.",
        "ko": "챔피언은 이긴 횟수가 아니라, 넘어진 뒤 어떻게 다시 일어서는지로 결정된다.",
        "build": "챔피언은 이긴 횟수가 아니라,",
        "kill": "넘어진 뒤 어떻게 다시 일어서는지로 결정된다.",
        "context": "2012년 US오픈 우승 직후 인터뷰에서 한 말.",
        "themes": ["resilience", "failure", "perseverance"],
        "queries": ("tennis court", "tennis training",
                    "tennis serve", "tennis court night"),
        "title": "넘어진 뒤에 결정된다",
        "keywords": ["재기", "회복", "끈기"],
    },
    {
        "id": "bannister-pain",
        "author": "로저 배니스터", "author_en": "Roger Bannister",
        "role": "육상 · 1마일 4분 벽을 처음 깬 선수",
        "mood": "quiet_grit",
        "original": "The man who can drive himself further once the effort gets "
                    "painful is the man who will win.",
        "ko": "힘겨워진 뒤에도 스스로를 더 밀어붙이는 사람이 결국 이긴다.",
        "build": "힘겨워진 뒤에도 스스로를 더 밀어붙이는 사람이",
        "kill": "결국 이긴다.",
        "context": "배니스터가 4분의 벽을 깬 뒤 한 말.",
        "themes": ["endurance", "effort", "resilience"],
        "queries": ("running track dusk", "runner mid race",
                    "runner final sprint", "running track night"),
        "title": "힘겨워진 뒤에 한 걸음 더",
        "keywords": ["인내", "러닝", "한계"],
    },
    {
        "id": "zatopek-marathon",
        "author": "에밀 자토펙", "author_en": "Emil Zátopek",
        "role": "육상 · 올림픽 금메달 4개",
        "mood": "warm_piano",
        "original": "If you want to run, run a mile. If you want to experience a "
                    "different life, run a marathon.",
        "ko": "달리고 싶다면 1마일을 뛰어라. 다른 삶을 겪고 싶다면 마라톤을 뛰어라.",
        "build": "달리고 싶다면 1마일을 뛰어라.",
        "kill": "다른 삶을 겪고 싶다면 마라톤을 뛰어라.",
        "context": "자토펙이 마라톤의 의미를 설명하며 한 말.",
        "themes": ["endurance", "journey", "running"],
        "queries": ("marathon road dawn", "runner early miles",
                    "runner final stretch", "finish line crowd"),
        "title": "다른 삶을 겪고 싶다면 마라톤",
        "keywords": ["마라톤", "러닝", "지구력"],
    },
    {
        "id": "pele-success",
        "author": "펠레", "author_en": "Pelé",
        "role": "축구 · 월드컵 3회 우승",
        "mood": "warm_piano",
        "original": "Success is no accident. It is hard work, perseverance, learning, "
                    "studying, sacrifice and most of all, love of what you are doing "
                    "or learning to do.",
        "ko": "성공은 우연이 아니다. 노력과 끈기, 배움, 희생, 그리고 그 일에 대한 "
              "사랑이다.",
        "build": "성공은 우연이 아니다.",
        "kill": "노력과 끈기, 배움, 희생, 그리고 그 일에 대한 사랑이다.",
        "context": "펠레가 성공의 조건을 정리해 남긴 말.",
        "themes": ["effort", "love", "perseverance"],
        "queries": ("soccer stadium", "soccer training",
                    "soccer match goal", "soccer stadium night"),
        "title": "성공은 우연이 아니다",
        "keywords": ["노력", "사랑", "꾸준함"],
    },
    {
        "id": "owens-dreams",
        "author": "제시 오언스", "author_en": "Jesse Owens",
        "role": "육상 · 1936년 올림픽 금메달 4개",
        "mood": "epic_orchestra",
        "original": "We all have dreams. But in order to make dreams come into reality, "
                    "it takes an awful lot of determination, dedication, "
                    "self-discipline, and effort.",
        "ko": "누구나 꿈이 있다. 하지만 꿈을 현실로 만들려면 엄청난 결심과 헌신, "
              "자기 절제와 노력이 필요하다.",
        "build": "꿈을 현실로 만들려면",
        "kill": "엄청난 결심과 헌신, 자기 절제와 노력이 필요하다.",
        "context": "오언스가 꿈과 노력에 대해 남긴 말.",
        "themes": ["discipline", "dream", "effort"],
        "queries": ("athletics track", "sprinter start",
                    "sprint race finish", "stadium night"),
        "title": "꿈을 현실로 만드는 네 가지",
        "keywords": ["결심", "절제", "꾸준함"],
    },
    {
        "id": "phelps-limit",
        "author": "마이클 펠프스", "author_en": "Michael Phelps",
        "role": "수영 · 올림픽 금메달 23개",
        "mood": "epic_orchestra",
        "original": "You can't put a limit on anything. The more you dream, the "
                    "farther you get.",
        "ko": "무엇에도 한계를 정할 수 없다. 더 크게 꿈꿀수록 더 멀리 간다.",
        "build": "무엇에도 한계를 정할 수 없다.",
        "kill": "더 크게 꿈꿀수록 더 멀리 간다.",
        "context": "펠프스가 올림픽을 앞두고 한 말.",
        "themes": ["dream", "limits", "courage"],
        "queries": ("swimming pool", "swimmer training",
                    "swimming race dive", "swimming pool night"),
        "title": "더 크게 꿈꿀수록 더 멀리",
        "keywords": ["꿈", "한계", "도전"],
    },
    {
        "id": "son-talent",
        "author": "손흥민", "author_en": "Son Heung-min",
        "role": "축구 · 토트넘 통산 100골",
        "mood": "quiet_grit",
        "original": "",
        "ko": "프로가 되려면 재능 이상의 노력이 필요하다. 호날두는 지금도 자신의 "
              "재능 이상의 노력을 한다.",
        "build": "프로가 되려면 재능 이상의 노력이 필요하다.",
        "kill": "호날두는 지금도 자신의 재능 이상의 노력을 한다.",
        "context": "가디언 단독 인터뷰(2019)에서 호날두를 보며 한 말.",
        "themes": ["effort", "discipline", "growth"],
        "queries": ("soccer stadium", "soccer training",
                    "soccer match goal", "soccer stadium night"),
        "title": "재능 이상의 것이 필요하다",
        "keywords": ["노력", "재능", "프로"],
    },
    {
        "id": "bruce-lee-kick",
        "author": "이소룡", "author_en": "Bruce Lee",
        "role": "무술 · 배우",
        "mood": "quiet_grit",
        "original": "I fear not the man who has practiced 10,000 kicks once, but I "
                    "fear the man who has practiced one kick 10,000 times.",
        "ko": "1만 가지 발차기를 한 번씩 연습한 사람이 두렵지 않다. 한 가지 발차기를 "
              "1만 번 연습한 사람이 두렵다.",
        "build": "1만 가지 발차기를 한 번씩 연습한 사람이 두렵지 않다.",
        "kill": "한 가지 발차기를 1만 번 연습한 사람이 두렵다.",
        "context": "이소룡이 반복의 힘을 설명하며 남긴 말.",
        "themes": ["discipline", "repetition", "effort"],
        "queries": ("martial arts dojo", "martial arts training",
                    "martial arts kick", "dojo window"),
        "title": "한 동작을 1만 번",
        "keywords": ["반복", "기본기", "깊이"],
    },
]


# ---------------------------------------------------------------------------
# 5컷 스토리 (큐레이션 폴백)
# ---------------------------------------------------------------------------
# 생성 모델(Gemini)이 없거나 검증에 실패했을 때 쓰는 손으로 쓴 스토리.
#   hook        표지 맨 위 두 줄 (오늘의 한 줄)
#   close       표지 노란 형광펜 한 줄
#   principles  실천 원칙 4개: (제목 줄들, 본문 줄들, 형광펜 한 줄)
#   sport       수채화 일러스트 프롬프트에 쓰는 종목
# 명언 인용은 여기 쓰지 않는다 — 화면의 명언은 QUOTES의 번역문에서만 잘라 온다.
STORY_POOL = {
    "kobe-work": {
        "sport": "basketball",
        "hook": ("재능은 하루를", "못 이긴다"),
        "close": "코트는 새벽 4시에 열린다",
        "principles": (
            (("남들 자는 시간에", "먼저 나가라"),
             ("경기장 불은 새벽 4시에도", "켜져 있었다.", "먼저 서는 쪽이 이긴다."),
             "한 시간 먼저가 하루를 바꾼다"),
            (("연습은", "아무도 안 볼 때도"),
             ("관중이 없는 체육관에서", "던진 슛만 남는다.", "기록은 거기서 갈린다."),
             "보이지 않는 시간이 실력을 만든다"),
            (("변명을", "메모하지 마라"),
             ("몸이 무겁고 일정이 꼬여도", "오늘 할 몫은 줄지 않는다.", "줄이면 그게 습관이 된다."),
             "변명 한 줄에 하루가 샌다"),
            (("끝까지", "해보고 말해라"),
             ("안 될 이유는 어디에나 있다.", "해본 사람만 아는 이유도 있다.", "둘은 다르게 생겼다."),
             "안 해본 쪽이 더 잘 안다"),
        ),
    },
    "seneca-difficult": {
        "sport": "running",
        "hook": ("어려운 건", "일이 아니라 시작이다"),
        "close": "신발 끈을 묶는 순간 끝난다",
        "principles": (
            (("완벽한 날을", "기다리지 마라"),
             ("바람이 세도 트랙은 그대로다.", "먼저 발을 올려놓으면 된다.", "나머지는 몸이 따라온다."),
             "시작이 절반이 아니라 전부다"),
            (("1킬로미터를", "가볍게 뛰어라"),
             ("거창한 계획은", "첫 주에 무너진다.", "오늘 1킬로면 충분하다."),
             "작게 시작한 사람이 오래 간다"),
            (("몸이", "싫다고 할 때가 진짜다"),
             ("3킬로쯤 다리가 무거워진다.", "그때 멈추면 매번 그 자리다.", "한 걸음만 더 딛는다."),
             "멈추는 지점은 매번 같다"),
            (("기록은", "어제의 너와 겨룬다"),
             ("남의 기록은 남의 것이다.", "어제보다 10초 빠르면 충분하다.", "그 10초가 쌓여 1분이 된다."),
             "겨룰 상대는 어제의 나뿐이다"),
        ),
    },
    "jordan-failure": {
        "sport": "basketball",
        "hook": ("실패한 슛이", "나를 만들었다"),
        "close": "그래서 오늘도 다시 던진다",
        "principles": (
            (("놓친 슛을", "세어 봐라"),
             ("9천 개가 넘는다.", "그 숫자만큼 코트에 섰다.", "안 서면 0개다."),
             "던진 사람만 놓친다"),
            (("결승슛을", "두려워하지 마라"),
             ("26번은 그 슛을 놓쳤다.", "그래도 27번째에 또 섰다.", "다음 공은 언제나 온다."),
             "다음 공은 준비한 사람에게 온다"),
            (("실패를", "설명하지 마라"),
             ("이유를 붙이면 핑계가 된다.", "핑계는 다음 실패를 부른다.", "기록만 남기고 다시 던져라."),
             "핑계 대신 숫자를 남겨라"),
            (("끝난 경기를", "다시 보지 마라"),
             ("잘못한 장면만 돌려보면", "몸이 먼저 굳는다.", "다음 경기가 남아 있다."),
             "다음 경기가 진짜 실력이다"),
        ),
    },
    "bruce-lee-kick": {
        "sport": "martial arts",
        "hook": ("1만 가지보다", "1만 번이다"),
        "close": "한 동작이 무기가 된다",
        "principles": (
            (("기본 동작을", "하나 골라라"),
             ("도장에서 제일 지루한 동작.", "그게 제일 세다.", "매일 같은 각도로 다시."),
             "지루함을 이긴 동작만 남는다"),
            (("한 번을", "완벽하게 반복해라"),
             ("1만 가지를 한 번씩 하면", "남는 게 없다.", "하나를 1만 번 하면 몸이 안다."),
             "몸이 기억하면 실전에서 나온다"),
            (("속도를", "나중에 붙여라"),
             ("정확하지 않은 빠름은", "그냥 흔들림이다.", "각도가 먼저, 속도가 다음이다."),
             "각도가 맞으면 속도는 따라온다"),
            (("할 수 없는 걸", "탓하지 마라"),
             ("오늘 몸이 안 따라주면", "오늘 할 수 있는 만큼만.", "그것도 훈련이다."),
             "탓하는 동안 몸은 그대로다"),
        ),
    },
    "bannister-pain": {
        "sport": "athletics track",
        "hook": ("4분의 벽은", "머릿속에 있었다"),
        "close": "한 걸음이 벽을 지운다",
        "principles": (
            (("힘든 순간을", "지나쳐 봐라"),
             ("숨이 터지는 그 지점.", "넘기면 몸이 달라진다.", "다들 거기서 멈춘다."),
             "멈춘 자리 바로 위가 진짜다"),
            (("1초를", "먼저 계산해라"),
             ("4분 벽은 하루에 안 무너졌다.", "래프 한 바퀴씩 1초를 깎았다.", "큰 기록도 그렇게 온다."),
             "1초가 모여 4분의 벽이 된다"),
            (("숨이 차면", "리듬을 세라"),
             ("발 소리에 맞춰 숨을 쉰다.", "숨이 리듬이 되면", "다리가 다시 움직인다."),
             "리듬을 잡으면 다리가 따라온다"),
            (("오늘의 기록을", "의심하지 마라"),
             ("몸은 생각보다 늦게 답한다.", "그래도 매일 적어라.", "숫자는 거짓말하지 않는다."),
             "숫자는 배신하지 않는다"),
        ),
    },
    "ali-suffer": {
        "sport": "boxing",
        "hook": ("지금의 고통이", "나중의 나다"),
        "close": "오늘 견디면 내일이 바뀐다",
        "principles": (
            (("싫은 훈련을", "먼저 해라"),
             ("샌드백 앞에 서기 싫은 날.", "그날 먼저 장갑을 낀다.", "그 하루가 실력을 만든다."),
             "싫은 것부터 하는 게 실력이다"),
            (("고통을", "설명하지 마라"),
             ("아픈 이유를 찾느라", "시간을 다 쓰지 마라.", "오늘 할 몫은 정해져 있다."),
             "몸은 이유보다 반복을 기억한다"),
            (("챔피언을", "오늘 하루로 봐라"),
             ("벨트는 하루에 생기지 않는다.", "오늘 3라운드, 내일 4라운드.", "그렇게 쌓인다."),
             "하루가 쌓여 12라운드가 된다"),
            (("링 밖에서도", "같이 살아라"),
             ("경기 끝나면 관중은 없다.", "혼자 남는다.", "그때도 할 일을 하면 이긴다."),
             "혼자 있을 때 실력이 보인다"),
        ),
    },
    "hugo-night": {
        "sport": "trail running",
        "hook": ("어두운 밤도", "끝이 있다"),
        "close": "오늘 밤도 지나간다",
        "principles": (
            (("잠이 안 오면", "일어나 앉아라"),
             ("뒤척이는 시간보다 낫다.", "한 줄이라도 적어라.", "내일이 달라진다."),
             "적어 둔 한 줄이 나를 붙잡는다"),
            (("새벽을", "기다리지 마라"),
             ("해는 기다려도 빨리 뜨지 않는다.", "그래도 시간은 간다.", "그 사이에 준비하면 된다."),
             "밤은 준비하는 사람에게 짧다"),
            (("창밖을", "한 번 보아라"),
             ("도시 불빛도 다 꺼진 시간.", "그때 쓴 글이 진짜다.", "낮에는 말할 수 없는 것들."),
             "아무도 안 볼 때 쓴 게 남는다"),
            (("아침이 오면", "다시 걸어라"),
             ("밤에 정리한 마음을 들고", "문을 나선다.", "오늘도 한 걸음이면 된다."),
             "걸을 수 있으면 아직 끝이 아니다"),
        ),
    },
    "edison-perspiration": {
        "sport": "weight training",
        "hook": ("1퍼센트는", "반짝임일 뿐"),
        "close": "나머지 99퍼센트를 채운다",
        "principles": (
            (("반복을", "세어라"),
             ("오늘 몇 개를 들었는지", "숫자로 남겨라.", "느낌은 두고두고 거짓말한다."),
             "기록된 반복만 실력이 된다"),
            (("감이 없을 때", "더 해라"),
             ("몸이 안 좋아도 10세트.", "감은 하다 보면 온다.", "안 하면 계속 없다."),
             "감은 기다리는 게 아니다"),
            (("한 동작을", "끝까지 다시"),
             ("1세트를 대충 하면", "50분도 대충이 된다.", "마지막 한 개까지 정확하게."),
             "마지막 한 개가 몸을 바꾼다"),
            (("안 된 시도를", "적어 둬라"),
             ("전구가 안 켜진 이유도", "다음 실험의 재료다.", "실패는 데이터다."),
             "쓸모없는 시도는 없었다"),
        ),
    },
    "serena-recover": {
        "sport": "tennis",
        "hook": ("이긴 횟수가 아니라", "일어난 횟수다"),
        "close": "넘어지면 다시 서면 된다",
        "principles": (
            (("실점을", "빨리 잊어라"),
             ("다음 포인트가 먼저 온다.", "아쉬운 랠리를 곱씹으면", "다음 공도 놓친다."),
             "다음 공을 보는 사람이 이긴다"),
            (("코트에", "한 번 더 서라"),
             ("지고 나서 드는 생각은", "코트에 서야 정리된다.", "복기는 다음 경기에서."),
             "생각보다 몸이 먼저 안다"),
            (("약점을", "숨기지 마라"),
             ("상대는 내 약점을 안다.", "숨기면 더 맞는다.", "먼저 인정하면 준비하게 된다."),
             "인정한 약점만 고칠 수 있다"),
            (("이기는 법보다", "다시 서는 법"),
             ("신발 끈을 다시 묶는다.", "라켓을 챙긴다.", "그 두 동작이면 충분하다."),
             "다시 서는 법을 먼저 배워라"),
        ),
    },
    "wooden-do": {
        "sport": "basketball court",
        "hook": ("할 수 있는 일에", "불을 켜라"),
        "close": "오늘은 그 하나만 한다",
        "principles": (
            (("기본을", "지루해하지 마라"),
             ("자유투 500개를 던진다.", "끝나도 어제와 비슷하다.", "그 비슷함이 쌓인다."),
             "비슷한 하루가 쌓이면 다르다"),
            (("못하는 걸", "세지 마라"),
             ("안 되는 목록은 길다.", "그 목록은 나를 못하게 한다.", "할 수 있는 것부터 적어라."),
             "할 수 있는 것 하나로 시작한다"),
            (("코트를", "정리해라"),
             ("공은 제자리에 둔다.", "신발은 나란히.", "기본은 늘 같은 자리에서 온다."),
             "정리된 하루가 정확한 슛을 만든다"),
            (("세월을", "두려워하지 마라"),
             ("매일 같은 걸 해도", "매일 조금씩 다르다.", "그게 늙지 않는 방법이다."),
             "매일이 어제와 같아지지 않게"),
        ),
    },
    "son-talent": {
        "sport": "soccer training",
        "hook": ("재능은", "입장권일 뿐"),
        "close": "오늘 훈련이 나를 증명한다",
        "principles": (
            (("재능을", "자랑하지 마라"),
             ("터널을 나오면 숫자만 남는다.", "어제 뛴 거리, 오늘 슈팅 수.", "그게 실력이다."),
             "경기장은 재능을 세지 않는다"),
            (("남보다", "한 번 더 뛰어라"),
             ("추가 시간의 달리기 30분.", "누구도 안 보는 시간이다.", "그 시간이 다리가 된다."),
             "안 보이는 시간이 경기력이 된다"),
            (("컨디션을", "핑계로 삼지 마라"),
             ("몸이 무거우면 기술로 뛴다.", "기술도 없으면 머리로 뛴다.", "뛰는 방법은 여러 가지다."),
             "뛰는 법은 하나가 아니다"),
            (("매일", "같은 루틴을 지켜라"),
             ("아침 스트레칭 10분.", "경기 전 같은 준비 동작.", "루틴이 흔들리면 경기도 흔들린다."),
             "루틴이 나를 대신해 준비한다"),
        ),
    },
    "epictetus-view": {
        "sport": "climbing",
        "hook": ("흔드는 건", "일이 아니라 생각이다"),
        "close": "생각을 놓으면 손이 편해진다",
        "principles": (
            (("결과가 아니라", "다음을 봐라"),
             ("떨어지면 다음 홀드가 보인다.", "벽은 그대로 있다.", "바뀐 건 내 표정뿐이다."),
             "벽은 내가 흔들린다고 안 흔들린다"),
            (("두려움을", "소리 내어 말해라"),
             ("무섭다고 말하면", "팔에 들어오던 힘이 풀린다.", "말하는 순간 작아진다."),
             "말해 버리면 절반은 끝난다"),
            (("오늘의 등반만", "생각해라"),
             ("정상은 멀리 있다.", "다음 홀드 하나만 잡으면 된다.", "그게 반복되면 정상이다."),
             "다음 홀드 하나면 충분하다"),
            (("내 손에", "없는 건 놓아라"),
             ("날씨, 컨디션, 남의 기록.", "내가 못 정하는 것들이다.", "내가 정하는 건 다음 동작."),
             "내 손에 있는 것에만 힘을 쓴다"),
        ),
    },
}


def _line_units(sentence):
    """한 글자 관형어(이·그·한·두)가 다음 단어와 떨어지지 않게 묶은 단어 목록."""
    determiners = {"이", "그", "한", "저", "두", "세", "네", "몇", "온", "옛"}
    units, pending = [], ""
    for word in sentence.split():
        if pending:
            units.append(pending + " " + word)
            pending = ""
        elif word in determiners:
            pending = word
        elif len(word) == 1 and units and len(units[-1]) > 1:
            units[-1] = units[-1] + " " + word
        else:
            units.append(word)
    if pending:
        units.append(pending)
    return units


def _partition(units, lines, max_chars):
    """단어 경계를 지키며 lines줄로 나누는 가장 고른 분할(각 줄 <= max_chars)."""
    count = len(units)
    if lines > count:
        return None
    prefix = [0]
    for index, unit in enumerate(units):
        prefix.append(prefix[-1] + len(unit) + (1 if index else 0))

    def width(start, end):
        return prefix[end] - prefix[start]

    target = max_chars * 0.75
    infinity = float("inf")
    best = [[infinity] * (lines + 1) for _ in range(count + 1)]
    back = [[None] * (lines + 1) for _ in range(count + 1)]
    best[0][0] = 0.0
    for line in range(1, lines + 1):
        for end in range(1, count + 1):
            for start in range(0, end):
                current = width(start, end)
                if current > max_chars or best[start][line - 1] == infinity:
                    continue
                cost = (current - target) ** 2
                # "시작하지 / 못하는", "할 수 / 있다"처럼 말이 끊기는 자리를 피한다.
                next_unit = units[end] if end < count else ""
                if next_unit.startswith(("못하", "않", "것이", "것은", "줄", "듯", "데",
                                         "이상", "대한", "위한", "관한", "같은", "통한")) \
                        or units[end - 1].endswith(("할", "될", "인", "ㄹ")):
                    cost += 2500
                # 마지막 줄에 한 단어만 덜렁 남는 모양을 피한다.
                if line == lines and end == count and lines > 1 and current < 4:
                    cost += 10000
                total = best[start][line - 1] + cost
                if total < best[end][line]:
                    best[end][line] = total
                    back[end][line] = start
    if best[count][lines] == infinity:
        return None
    rows, end = [], count
    for line in range(lines, 0, -1):
        start = back[end][line]
        rows.append(" ".join(units[start:end]))
        end = start
    return list(reversed(rows))


def wrap_balanced(text, max_chars=TEXT_LIMITS["quote"][1],
                  max_lines=TEXT_LIMITS["quote"][0]):
    """문장을 가장 고른 줄로 나눈다(킬 포인트가 마지막 한 단어로 떨어지지 않게)."""
    rows = []
    for sentence in split_sentences(_normalize_space(text)):
        units = _line_units(sentence)
        if not units:
            continue
        chosen = None
        for lines in range(1, max_lines + 1):
            chosen = _partition(units, lines, max_chars)
            if chosen:
                break
        if chosen is None:      # 한 단어가 줄 폭보다 긴 경우: 글자로 자른다
            joined = " ".join(units)
            chosen = [joined[i:i + max_chars] for i in range(0, len(joined), max_chars)]
        rows.extend(chosen)
    return rows[:max_lines]


def find_quote(quote_id):
    for quote in QUOTES:
        if quote["id"] == quote_id:
            return quote
    raise SystemExit("알 수 없는 명언 id: " + str(quote_id))
# ---------------------------------------------------------------------------
# 수채화 일러스트: Gemini 생성(켜져 있으면) -> 저장소 동봉 5장
# ---------------------------------------------------------------------------
def _short_error(exc, limit=160):
    return re.sub(r"\s+", " ", str(exc))[:limit]


def ai_art_enabled():
    """AI 수채화 생성 여부.

    SHORTS_AI_ART=0 이면 절대 생성하지 않고, 1 이면 키가 없어도 시도한다.
    auto(기본)는 GEMINI_API_KEY 가 있을 때만 생성한다.
    """
    flag = str(os.environ.get("SHORTS_AI_ART", "auto")).strip().lower()
    if flag in ("0", "false", "off", "no"):
        return False
    if flag in ("1", "true", "on", "yes"):
        return True
    return bool(os.environ.get("GEMINI_API_KEY"))


# 생성 모델이 장면 프롬프트를 주지 않았을 때 쓰는 다섯 장면(표지 + 원칙 1~4).
ART_SCENES = (
    "{sport} at dawn, an athlete walking toward the light",
    "athlete's shoes and water bottle by an open door in the morning",
    "desk with an open notebook, a small candle and a window at night",
    "empty {sport} court at sunrise, long shadows on the ground",
    "a lone runner climbing a hill toward the rising sun",
)


def art_prompts(story):
    """컷 다섯 장의 영어 프롬프트(표지 + 원칙 1~4)."""
    given = [str(item or "").strip() for item in (story.get("art") or [])]
    given += [""] * max(0, len(SLIDE_NAMES) - len(given))
    sport = str(story.get("sport") or "athletics").strip() or "athletics"
    built = [scene.format(sport=sport) for scene in ART_SCENES]
    return [given[index] or built[index] for index in range(len(SLIDE_NAMES))]


def fallback_art(index):
    """저장소에 동봉한 수채화 한 장(없으면 None -> 그림 없이 한지만)."""
    if not FALLBACK_ART:
        return None
    path = FALLBACK_ART[index % len(FALLBACK_ART)]
    return path if os.path.isfile(path) else None


def _image_request_error(response, model):
    error = RuntimeError("%s HTTP %s: %s" % (model, response.status_code,
                                            _short_error(response.text, 200)))
    error.status = response.status_code
    return error


def _gemini_image_bytes(prompt, model, timeout=120):
    """gemini-*-image 계열: generateContent 로 그림 한 장(3:2, 수채화)."""
    key = os.environ.get("GEMINI_API_KEY")
    url = ("https://generativelanguage.googleapis.com/v1beta/models/"
           + model + ":generateContent")
    configs = (
        {"responseModalities": ["IMAGE"],
         "imageConfig": {"aspectRatio": "3:2", "imageSize": "1K"}},
        {"responseModalities": ["TEXT", "IMAGE"],
         "imageConfig": {"aspectRatio": "3:2", "imageSize": "1K"}},
        {"responseModalities": ["TEXT", "IMAGE"]},
    )
    last = None
    for config in configs:
        response = requests.post(url, params={"key": key},
                                 json={"contents": [{"parts": [{"text": prompt}]}],
                                       "generationConfig": config},
                                 timeout=timeout)
        if response.status_code == 200:
            for candidate in response.json().get("candidates", []) or []:
                for part in (candidate.get("content") or {}).get("parts", []) or []:
                    inline = part.get("inlineData") or part.get("inline_data") or {}
                    if inline.get("data"):
                        return base64.b64decode(inline["data"])
            last = _image_request_error(response, model)
            break       # 200인데 그림이 없으면 설정을 바꿔도 같다
        last = _image_request_error(response, model)
        if response.status_code != 400:
            break       # 400(설정 문제)만 다음 config 로 다시
    raise last or RuntimeError(model + " 응답 없음")


# 한 번 모든 모델이 거절하면 이 실행에서는 더 시도하지 않는다(컷마다 15번씩 재시도 방지).
_ART_STATE = {"failed": False}


def generate_art(prompt, out_path, timeout=120):
    """수채화 한 장. 꺼져 있거나 실패하면 None(저장소 동봉 그림으로 대체)."""
    if not ai_art_enabled() or _ART_STATE["failed"]:
        return None
    text = _normalize_space(prompt)
    if not text:
        return None
    if "watercolor" not in text.lower():
        text = text + ", " + IMAGE_PROMPT_SUFFIX
    for model in IMAGE_MODELS:
        for attempt in range(2):
            try:
                data = _gemini_image_bytes(text, model, timeout)
            except Exception as exc:  # noqa: BLE001
                print("[Art] " + model + " 사용 불가: " + _short_error(exc))
                data = None
                if getattr(exc, "status", None) in TRANSIENT_STATUS and attempt == 0:
                    time.sleep(8)
                    continue
            break
        if data and len(data) > 1000:
            os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
            with open(out_path, "wb") as handle:
                handle.write(data)
            print("[Art] Gemini 수채화: " + model)
            return out_path
    _ART_STATE["failed"] = True
    print("[Art] Gemini 수채화 실패 — 이번 영상은 동봉 그림으로 만듭니다")
    return None


def prepare_art(story, workdir):
    """컷마다 쓸 수채화 한 장. 생성이 안 되면 저장소 동봉 그림을 순서대로 쓴다."""
    prompts = art_prompts(story)
    paths, made = [], 0
    for index, prompt in enumerate(prompts):
        out_path = os.path.join(workdir, "art_%02d.png" % index)
        if generate_art(prompt, out_path):
            paths.append(out_path)
            made += 1
            continue
        paths.append(fallback_art(index))
    if made:
        print("[Art] 수채화 %d/%d장 생성, 나머지는 동봉 그림" % (made, len(prompts)))
    else:
        print("[Art] 동봉 수채화 %d장 사용" % len([path for path in paths if path]))
    return paths


# ---------------------------------------------------------------------------
# 명언 고르기 / 화면 문구 나누기
# ---------------------------------------------------------------------------
def _normalize_space(text):
    return re.sub(r"\s+", " ", str(text or "")).strip()


def split_sentences(text):
    text = _normalize_space(text)
    if not text:
        return []
    parts = re.split(r"(?<=[.!?。])\s+", text)
    return [part.strip() for part in parts if part.strip()]


def quote_for(day=None, recent=(), recent_authors=(), recent_moods=(), pool=None):
    """그날 쓸 명언 하나.

    날짜로 회전 순서를 정하고, 최근에 쓴 명언(id)·인물(author)·분위기(mood)를 피한다.
    조건을 다 만족하는 명언이 없으면 분위기 → 인물 순서로 조건을 풀고, 그래도 없으면
    id만 피한다. 블로그 글과는 무관하다(명언 영상 단독 파이프라인).
    """
    day = day or today_kst()
    recent = {str(item) for item in (recent or ()) if item}
    authors = {str(item) for item in (recent_authors or ()) if item}
    moods = {str(item) for item in (recent_moods or ()) if item}
    quotes = list(pool or QUOTES)
    total = len(quotes)
    start = day.toordinal() % total

    def rotated():
        for offset in range(total):
            yield quotes[(start + offset) % total]

    # (인물 피하기, 분위기 피하기)를 엄격한 쪽부터 푼다.
    for avoid_authors, avoid_moods in ((True, True), (True, False), (False, False)):
        for quote in rotated():
            if quote["id"] in recent:
                continue
            if avoid_authors and quote["author"] in authors:
                continue
            if avoid_moods and mood_of(quote) in moods:
                continue
            return quote
    for quote in rotated():      # 최근 것만 남았다면 회전 순서대로 하나
        if quote["id"] not in recent:
            return quote
    return quotes[start]


def quote_for_mood(mood, day=None, recent=(), recent_authors=(), pool=None):
    """지정한 분위기 안에서 그날 쓸 명언 하나."""
    if mood not in MOODS:
        raise SystemExit("알 수 없는 mood: " + str(mood))
    pool = [quote for quote in (pool or QUOTES) if mood_of(quote) == mood]
    if not pool:
        raise SystemExit("그 분위기의 명언이 없습니다: " + mood)
    day = day or today_kst()
    recent = {str(item) for item in (recent or ()) if item}
    authors = {str(item) for item in (recent_authors or ()) if item}
    start = day.toordinal() % len(pool)

    def rotated():
        for offset in range(len(pool)):
            yield pool[(start + offset) % len(pool)]

    for avoid_authors in (True, False):
        for quote in rotated():
            if quote["id"] in recent:
                continue
            if avoid_authors and quote["author"] in authors:
                continue
            return quote
    return pool[start]
def quote_tags(quote, limit=6):
    tags = []
    for tag in list(quote.get("keywords") or []) + [
            "운동명언", "동기부여", "유엠스포츠"]:
        tag = re.sub(r"\s+", "", str(tag or "").replace("#", ""))
        if tag and tag not in tags:
            tags.append(tag)
    return tags[:limit]


def quote_screen(quote):
    """화면에 올리는 문구 = build + kill (ko에서 연속으로 잘라 온 부분)."""
    return _normalize_space((quote.get("build") or "") + " " + (quote.get("kill") or ""))


# ---------------------------------------------------------------------------
# 스토리 만들기: Gemini 생성 -> 검증 -> 큐레이션 폴백
# ---------------------------------------------------------------------------
# 생성 모델은 '인용'이 아니라 우리말 원칙만 쓴다. 화면의 명언은 QUOTES의 번역문에서
# 잘라 오므로, 모델이 명언을 바꿔 쓰거나 만들어 낼 여지가 없다.
STORY_PROMPT = """너는 '유엠스포츠'의 스포츠 동기부여 릴스 작가다.
아래 명언 하나로 24초짜리 다섯 컷 스토리를 쓴다.

[구성]
- cover: hook 은 명언을 꺼내기 전에 시선을 잡는 두 줄(각 12자 이내, 마침표 없이),
  close 는 표지 마지막에 노란 형광펜으로 그어질 한 줄(18자 이내).
- principles: 실천 원칙 네 개. 각 원칙은
  head(명령형 제목 1~2줄, 각 12자 이내),
  body(구체적인 훈련·루틴·경기 장면 2~3줄, 각 18자 이내),
  close(그 원칙을 남기는 형광펜 한 줄, 18자 이내).
- 네 번째 원칙의 close 가 영상의 마지막 문장이다. 묵직한 한 방으로 끝낸다.
  설명하지 말고 짧게 끊는다. (예: "먼저 멈춰서 지는 사람만 있다")

[문체]
- 짧고 단정한 한국어. 한 문장은 15자 안팎. 존댓말이 아니라 명령형·단정형.
- 영어, 한자, 이모지, 따옴표 인용은 쓰지 않는다.
- 인물의 말이나 일화를 새로 만들지 않는다. 명언 인용은 우리가 따로 붙인다.
  확인되지 않은 기록을 사실처럼 쓰지 말고, 누구나 겪는 훈련 장면으로 쓴다.
- 같은 단어와 문장 구조를 반복하지 않는다. 네 원칙은 서로 다른 장면이어야 한다.
- 숫자는 '1만', '30분', '10초'처럼 한 줄에 하나만.

[형식] 설명 없이 아래 JSON 만 출력한다.
{{"hook": ["...", "..."], "close": "...",
 "principles": [{{"head": ["..."], "body": ["...", "...", "..."], "close": "..."}},
                {{"head": ["..."], "body": ["...", "..."], "close": "..."}},
                {{"head": ["..."], "body": ["...", "..."], "close": "..."}},
                {{"head": ["..."], "body": ["...", "..."], "close": "..."}}],
 "art": ["english watercolor scene for the cover", "...", "...", "...",
         "english watercolor scene for principle 4"],
 "sport": "basketball"}}

[오늘의 명언] {author}
{ko}

[원문] {original}
[주제] {keywords}
"""


def quote_lines_for(quote):
    """표지에 올릴 명언 줄. 번역문에서 잘라 온 부분만 쓰고, 길면 킬 포인트만 남긴다."""
    screen = _normalize_space(quote_screen(quote)) or _normalize_space(quote.get("ko") or "")
    lines = wrap_balanced(screen, TEXT_LIMITS["quote"][1], TEXT_LIMITS["quote"][0])
    if screen and _normalize_space(" ".join(lines)) == screen:
        return lines
    kill = _normalize_space(quote.get("kill") or "")
    lines = wrap_balanced(kill, TEXT_LIMITS["quote"][1], TEXT_LIMITS["quote"][0]) if kill else []
    return lines or wrap_balanced(screen, TEXT_LIMITS["quote"][1],
                                  TEXT_LIMITS["quote"][0])


def story_base(quote):
    """명언 항목 -> 스토리 공통 필드(인물·번역·배경·분위기·BGM)."""
    mood = mood_of(quote)
    preset = MOODS[mood]
    return {
        "id": str(quote.get("id") or ""),
        "author": str(quote.get("author") or ""),
        "author_en": str(quote.get("author_en") or ""),
        "role": str(quote.get("role") or ""),
        "original": str(quote.get("original") or ""),
        "ko": str(quote.get("ko") or ""),
        "context": str(quote.get("context") or ""),
        "title": str(quote.get("title") or "") or _normalize_space(quote.get("kill") or ""),
        "keywords": list(quote.get("keywords") or []),
        "themes": list(quote.get("themes") or []),
        "mood": mood,
        "mood_label": preset["label"],
        "bgm": preset["bgm"],
        "tags": quote_tags(quote),
        "cover": {"hook": [], "quote": quote_lines_for(quote), "close": ""},
        "principles": [],
        "art": [],
        "sport": "",
    }


def curated_story(quote):
    """저장소에 손으로 쓴 5컷 스토리(없으면 None)."""
    seed = STORY_POOL.get(str(quote.get("id") or ""))
    if not seed:
        return None
    story = story_base(quote)
    story["cover"] = {"hook": list(seed["hook"]), "quote": quote_lines_for(quote),
                      "close": seed["close"]}
    story["principles"] = [
        {"head": list(head), "body": list(body), "close": close}
        for head, body, close in seed["principles"]]
    story["sport"] = seed.get("sport", "")
    story["source"] = "curated"
    return story


def _text_lines(value, kind, label):
    """한 필드를 줄 목록으로 바꾸고 길이를 검사한다(넘치면 ValueError).

    모델이 준 줄바꿈이 규칙에 맞으면 그대로 살리고, 넘치면 같은 문장을 다시 나눈다.
    """
    max_lines, max_chars = TEXT_LIMITS[kind]
    given = []
    if isinstance(value, (list, tuple)):
        given = [_normalize_space(item) for item in value if _normalize_space(item)]
    flat = _normalize_space(" ".join(given) if given else value)
    if not flat:
        raise ValueError(label + " 가 비었습니다")

    def fits(rows):
        return (rows and len(rows) <= max_lines
                and all(len(row) <= max_chars for row in rows)
                and not any(re.search(r"[A-Za-z]", row) for row in rows))

    if given and fits(given):
        return given
    rows = wrap_balanced(flat, max_chars, max_lines)
    if fits(rows) and _normalize_space(" ".join(rows)) == flat:
        return rows
    raise ValueError("%s 가 너무 깁니다: %s" % (label, flat[:24]))


def normalize_story(data, quote, source="gemini"):
    """생성·직접 지정 스토리를 검증해 렌더링용 스토리로 만든다."""
    if not isinstance(data, dict):
        raise ValueError("스토리가 JSON 객체가 아닙니다")
    story = story_base(quote)
    cover = data.get("cover") if isinstance(data.get("cover"), dict) else {}
    hook = _text_lines(cover.get("hook") or data.get("hook"), "hook", "표지 한 줄")
    close = _text_lines(cover.get("close") or data.get("close"), "close", "표지 형광펜")
    quote_lines = cover.get("quote") or data.get("quote_lines")
    if quote_lines:
        quote_lines = _text_lines(quote_lines, "quote", "명언 줄")
    else:
        quote_lines = quote_lines_for(quote)
    principles = data.get("principles")
    if not isinstance(principles, list) or len(principles) != len(SLIDE_NAMES) - 1:
        count = len(principles) if isinstance(principles, list) else 0
        raise ValueError("실천 원칙은 네 개여야 합니다(지금 %d개)" % count)
    rows = []
    for index, principle in enumerate(principles):
        if not isinstance(principle, dict):
            raise ValueError("%d번 원칙이 객체가 아닙니다" % (index + 1))
        rows.append({
            "head": _text_lines(principle.get("head"), "head", "%d번 원칙 제목" % (index + 1)),
            "body": _text_lines(principle.get("body"), "body", "%d번 원칙 본문" % (index + 1)),
            "close": " ".join(_text_lines(principle.get("close"), "close",
                                          "%d번 원칙 마무리" % (index + 1))),
        })
    seen = set()
    for line in hook + [close[0]] + [text for row in rows for text in row["head"]
                                     + row["body"] + [row["close"]]]:
        if line in seen:
            raise ValueError("같은 문장이 두 번 나옵니다: " + line)
        seen.add(line)
    story["cover"] = {"hook": hook, "quote": quote_lines, "close": close[0]}
    story["principles"] = rows
    art = data.get("art")
    art = [str(item or "").strip() for item in art] if isinstance(art, list) else []
    story["art"] = [item for item in art if item][:len(SLIDE_NAMES)]
    story["sport"] = _normalize_space(data.get("sport") or "")
    story["source"] = source
    return story


def parse_story_json(raw):
    """모델 응답에서 JSON 객체만 골라낸다."""
    text = str(raw or "").strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    match = re.search(r"\{.*\}", text, flags=re.S)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def _call_gemini_text(prompt, timeout=90):
    """Gemini 텍스트 생성. 429/5xx 는 한 번 기다렸다 다시, 모델도 여러 개 시도한다."""
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return ""
    last = None
    for model in GEMINI_TEXT_MODELS:
        url = ("https://generativelanguage.googleapis.com/v1beta/models/"
               + model + ":generateContent")
        for attempt in range(2):
            try:
                response = requests.post(
                    url, params={"key": key},
                    json={"contents": [{"parts": [{"text": prompt}]}],
                          "generationConfig": {"temperature": 1.0,
                                               "responseMimeType": "application/json",
                                               "maxOutputTokens": 1600}},
                    timeout=timeout,
                )
                if response.status_code in TRANSIENT_STATUS and attempt == 0:
                    time.sleep(8)
                    continue
                response.raise_for_status()
                parts = response.json()["candidates"][0]["content"].get("parts", [])
                text = "".join(part.get("text", "") for part in parts).strip()
                if text:
                    return text
            except Exception as exc:  # noqa: BLE001
                last = exc
                status = getattr(getattr(exc, "response", None), "status_code", None)
                if status in TRANSIENT_STATUS and attempt == 0:
                    time.sleep(8)
                    continue
                print("[Story] " + model + " 실패: " + _short_error(exc))
                break
    if last:
        print("[Story] 생성 실패: " + _short_error(last))
    return ""


def generate_story(quote, timeout=90):
    """명언 하나로 5컷 스토리를 생성한다. 실패하면 None."""
    if not os.environ.get("GEMINI_API_KEY"):
        return None
    prompt = STORY_PROMPT.format(
        author=str(quote.get("author") or ""),
        ko=str(quote.get("ko") or ""),
        original=str(quote.get("original") or "(원문 미확인)"),
        keywords=" · ".join(str(word) for word in quote.get("keywords") or []))
    raw = _call_gemini_text(prompt, timeout=timeout)
    data = parse_story_json(raw)
    if not data:
        print("[Story] JSON 을 읽지 못했습니다")
        return None
    try:
        story = normalize_story(data, quote, source="gemini")
    except ValueError as exc:
        print("[Story] 검증 실패: " + _short_error(exc))
        return None
    print("[Story] Gemini 생성: %s" % story["cover"]["hook"][0])
    return story


def story_for_quote(quote, allow_ai=True):
    """생성 -> 큐레이션 순서로 스토리를 고른다(둘 다 없으면 None)."""
    if allow_ai:
        story = generate_story(quote)
        if story:
            return story
    return curated_story(quote)


def quotes_with_story():
    """큐레이션 스토리가 있는 명언만(생성 모델이 없을 때 자동 선택 풀)."""
    return [quote for quote in QUOTES if quote["id"] in STORY_POOL]


def load_script(path):
    """--script JSON: 직접 쓴 5컷 스토리.

    quote(명언 원문) + cover(hook · close) + principles(4개) + art(선택) 를 읽는다.
    """
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("script must be a JSON object: " + path)
    quote = {
        "id": data.get("id") or "script",
        "author": data.get("author") or "",
        "author_en": data.get("author_en") or "",
        "role": data.get("role") or "",
        "original": data.get("original") or "",
        "ko": data.get("quote") or data.get("ko") or "",
        "build": data.get("build") or "",
        "kill": data.get("kill") or "",
        "context": data.get("context") or "",
        "title": data.get("title") or "",
        "keywords": data.get("keywords") or [],
        "themes": data.get("themes") or [],
        "mood": data.get("mood") if data.get("mood") in MOODS else DEFAULT_MOOD,
    }
    if not quote["ko"]:
        raise ValueError("script has no quote: " + path)
    quote.setdefault("author", "")
    story = normalize_story(data, quote, source="script")
    if data.get("tags"):
        story["tags"] = [str(tag) for tag in data["tags"]]
    return story


def youtube_title(script, limit=95):
    """제목 = "{핵심 명언} — {인물}"."""
    core = _normalize_space(script.get("title") or " ".join(script.get("quote_lines") or []))
    author = _normalize_space(script.get("author") or "")
    title = (core + " — " + author) if author else core
    return re.sub(r"\s+", " ", title)[:limit]


DISCLAIMER = "※ 일반적인 운동 정보이며 진단·치료를 대신하지 않습니다."


def caption_answer_block(script):
    """설명란 맨 위 '답' 블록: 증상에 대한 결론 · 자세 이름 · 근육 이름.

    운동 자세를 다루는 문구일 때만 쓴다(순수 동기부여 명언은 비워 둔다).
    """
    rows = []
    if str(script.get("answer") or "").strip():
        rows.append("🎯 핵심 답: " + str(script["answer"]).strip())
    if str(script.get("pose") or "").strip():
        rows.append("🏃 자세·동작 이름: " + str(script["pose"]).strip())
    if str(script.get("muscles") or "").strip():
        rows.append("💪 관련 근육·부위: " + str(script["muscles"]).strip())
    return "\n".join(rows)


def attribution(script):
    """"마이클 조던 (Michael Jordan) · 농구 · NBA 6회 우승" 형태의 한 줄."""
    author = _normalize_space(script.get("author") or "")
    author_en = _normalize_space(script.get("author_en") or "")
    role = _normalize_space(script.get("role") or "")
    name = author
    if author_en and author_en != author:
        name = (name + " (" + author_en + ")") if name else author_en
    return " · ".join(part for part in (name, role) if part)


def build_caption(script):
    """캡션 = (운동 자세 답 블록) + 명언 원문 + 인물 소개 + 배경 + 키워드 + 태그 + 사진 출처."""
    blocks = []
    answer = caption_answer_block(script)
    if answer:
        blocks.append(answer)

    quote = _normalize_space(script.get("ko") or script.get("quote")
                             or script.get("screen") or "")
    if quote:
        text = "“" + quote + "”"
        who = attribution(script)
        if who:
            text += "\n— " + who
        blocks.append(text)

    principles = script.get("principles") or []
    if principles:
        rows = []
        for index, principle in enumerate(principles, start=1):
            head = _normalize_space(" ".join(principle.get("head") or []))
            close = _normalize_space(principle.get("close") or "")
            row = "%d. %s" % (index, head)
            if close:
                row += " — " + close
            rows.append(row)
        blocks.append("\n".join(rows))

    context = _normalize_space(script.get("context") or "")
    if context:
        blocks.append(context)

    keywords = [re.sub(r"\s+", "", str(word)) for word in script.get("keywords") or []
                if str(word).strip()]
    if keywords:
        blocks.append("핵심 키워드: " + " · ".join(keywords[:4]))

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
    if answer:
        blocks.append(DISCLAIMER)
    return "\n\n".join(block for block in blocks if block).strip()


# ---------------------------------------------------------------------------
# 한지 배경 · 명조체 조판 (PIL)
# ---------------------------------------------------------------------------
_FONT_CACHE = {}


def find_font_file():
    """화면 글꼴 파일. 저장소 assets/fonts/NotoSerifKR-Regular.otf 를 먼저 쓴다."""
    for hint in FONT_FILE_HINTS:
        if os.path.exists(hint):
            return hint
    return None


def _load_font(size):
    from PIL import ImageFont

    size = max(8, int(size))
    if size not in _FONT_CACHE:
        path = find_font_file()
        if not path:
            raise RuntimeError("명조체 글꼴 파일이 없습니다: assets/fonts/NotoSerifKR-Regular.otf")
        _FONT_CACHE[size] = ImageFont.truetype(path, size)
    return _FONT_CACHE[size]


def text_width(text, font, tracking=0.0):
    """자간을 포함한 한 줄의 폭(px)."""
    if not text:
        return 0.0
    return sum(font.getlength(char) for char in text) + tracking * (len(text) - 1)


def fit_font_line(text, size, tracking=0.0, width=TEXT_W):
    """한 줄이 width 안에 들어오는 글자 크기와 폰트(넘치면 줄인다)."""
    size = int(size)
    for _ in range(5):
        font = _load_font(size)
        measured = text_width(text, font, tracking)
        if measured <= width or size <= MIN_FONT_SIZE:
            return font, size
        size = max(MIN_FONT_SIZE, int(size * width / measured) - 1)
    return _load_font(size), size


def draw_spaced(draw, center_x, top_y, text, font, fill, tracking=0.0, stroke=0):
    """자간을 직접 적용해 가운데 정렬로 한 줄을 그린다."""
    total = text_width(text, font, tracking)
    x = center_x - total / 2
    for char in text:
        draw.text((x, top_y), char, font=font, fill=fill,
                  stroke_width=stroke, stroke_fill=fill)
        x += font.getlength(char) + tracking
    return total


def make_paper(path, width=WIDTH, height=HEIGHT, seed=7):
    """따뜻한 한지 질감 배경(세로 그라데이션 + 얼룩 + 섬유 + 미세 노이즈)."""
    import random

    from PIL import Image, ImageChops, ImageDraw, ImageFilter

    rnd = random.Random(seed)
    base = Image.new("RGB", (1, 2))
    base.putpixel((0, 0), PAPER_TOP)
    base.putpixel((0, 1), PAPER_BOTTOM)
    canvas = base.resize((width, height), Image.BILINEAR)

    # 큰 붓 번짐(얼룩): 작은 판에 그리고 늘려서 블러 -> 부드럽고 빠르다.
    small = (max(2, width // 8), max(2, height // 8))
    blot = Image.new("L", small, 0)
    blot_draw = ImageDraw.Draw(blot)
    for _ in range(140):
        cx = rnd.randint(-30, small[0] + 30)
        cy = rnd.randint(-30, small[1] + 30)
        rx = rnd.randint(8, 34)
        ry = rnd.randint(6, 26)
        blot_draw.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=rnd.randint(10, 26))
    blot = blot.resize((width, height), Image.BILINEAR).filter(ImageFilter.GaussianBlur(46))
    blot = blot.point(lambda value: min(255, value * 2))
    paper_dark = Image.new("RGB", (width, height), (222, 210, 188))
    canvas = Image.composite(paper_dark, canvas, blot.point(lambda value: int(value * 0.55)))

    # 가는 섬유 결
    fibers = Image.new("L", (width, height), 0)
    fiber_draw = ImageDraw.Draw(fibers)
    for _ in range(600):
        x, y = rnd.randint(0, width), rnd.randint(0, height)
        fiber_draw.line([(x, y), (x + rnd.randint(-30, 30), y + rnd.randint(-8, 8))],
                        fill=rnd.randint(5, 14), width=1)
    fibers = fibers.filter(ImageFilter.GaussianBlur(0.8)).point(lambda value: int(value * 0.7))
    canvas = Image.composite(Image.new("RGB", (width, height), (255, 252, 244)),
                             canvas, fibers)

    # 미세 종이 노이즈
    noise = Image.effect_noise((width, height), 3).convert("RGB")
    canvas = ImageChops.add(canvas, noise, scale=1.0, offset=-128)
    canvas.save(path, "PNG")
    return path


def paste_art(canvas, path, height=ART_HEIGHT, fade=ART_FADE):
    """상단에 수채화 한 장을 붙이고 아래로 한지에 녹인다."""
    from PIL import Image, ImageDraw

    art = Image.open(path).convert("RGB")
    width = canvas.width
    art = art.resize((width, int(round(art.height * width / art.width))), Image.LANCZOS)
    if art.height > height:
        top = max(0, (art.height - height) // 2)
        art = art.crop((0, top, width, min(art.height, top + height)))
    if art.height != height:
        art = art.resize((width, height), Image.LANCZOS)

    mask = Image.new("L", (width, height), 255)
    mask_draw = ImageDraw.Draw(mask)
    fade_start = int(height * fade)
    for y in range(fade_start, height):
        t = (y - fade_start) / max(height - fade_start - 1, 1)
        mask_draw.line([(0, y), (width, y)], fill=int(255 * (1 - t) ** 2.1))
    canvas.paste(art, (0, 0), mask)


def _layout(spec):
    """컷 하나의 글자 줄과 크기를 미리 계산한다(세로 가운데 정렬용)."""
    rows, total = [], 0
    for item in spec["items"]:
        kind = item["kind"]
        style = TYPE[kind]
        lines = [str(line).strip() for line in item["lines"] if str(line).strip()]
        for index, line in enumerate(lines):
            font, size = fit_font_line(line, style["size"], style["tracking"])
            rows.append({"kind": kind, "text": line, "font": font,
                         "size": size, "style": style,
                         "gap_after": GAP_AFTER.get(kind, 0)
                         if index == len(lines) - 1 else 0})
            total += int(size * LINE_FACTOR) + rows[-1]["gap_after"]
    return rows, total


def draw_slide(canvas, spec):
    """한 컷의 글자를 한지 위에 그린다(형광펜은 글자 뒤에 깔린다)."""
    from PIL import Image, ImageDraw, ImageFilter

    rows, total = _layout(spec)
    if not rows:
        raise ValueError("컷에 올릴 글자가 없습니다")
    start = int(min(TEXT_TOP, max(820, 1160 - total / 2)))
    if start + total > TEXT_BOTTOM:
        start = max(760, TEXT_BOTTOM - total)

    draw = ImageDraw.Draw(canvas)
    cursor = start
    for row in rows:
        style = row["style"]
        ascent, _ = row["font"].getmetrics()
        if style.get("highlight"):
            track = style["tracking"]
            measured = text_width(row["text"], row["font"], track)
            band_height = int(row["size"] * 0.98)
            band = Image.new("L", (canvas.width, canvas.height), 0)
            band_draw = ImageDraw.Draw(band)
            top = cursor + ascent - int(row["size"] * 0.74)
            band_draw.rounded_rectangle(
                [(canvas.width - measured) / 2 - 16, top,
                 (canvas.width + measured) / 2 + 16, top + band_height],
                radius=band_height // 2, fill=190)
            band = band.filter(ImageFilter.GaussianBlur(2.5))
            canvas.paste(Image.new("RGB", canvas.size, HILITE), (0, 0), band)
            draw = ImageDraw.Draw(canvas)
        stroke = int(style.get("stroke") or 0)
        draw_spaced(draw, canvas.width / 2, cursor, row["text"], row["font"],
                    style["color"], tracking=style["tracking"], stroke=stroke)
        cursor += int(row["size"] * LINE_FACTOR) + row["gap_after"]
    mark_font = _load_font(WATERMARK_SIZE)
    draw_spaced(ImageDraw.Draw(canvas), canvas.width / 2, WATERMARK_Y,
                BRAND_HANDLE, mark_font, INK_MARK, tracking=4.0)
    return canvas


def cover_items(story):
    """표지(1번 컷)의 글자 블록."""
    cover = story.get("cover") or {}
    items = []
    hook = [str(line).strip() for line in cover.get("hook") or [] if str(line).strip()]
    if hook:
        items.append({"kind": "hook", "lines": hook})
    quote = [str(line).strip() for line in cover.get("quote") or [] if str(line).strip()]
    if quote:
        quote[0] = "“" + quote[0]
        quote[-1] = quote[-1] + "”"
        items.append({"kind": "quote", "lines": quote})
    if str(story.get("author") or "").strip():
        items.append({"kind": "attr", "lines": [str(story["author"]).strip()]})
    close = str(cover.get("close") or "").strip()
    if close:
        items.append({"kind": "close", "lines": [close]})
    return items


def slide_specs(story):
    """다섯 컷의 글자 구성: 표지 + 번호가 붙은 실천 원칙 4개."""
    specs = [{"name": SLIDE_NAMES[0], "items": cover_items(story)}]
    principles = story.get("principles") or []
    if len(principles) != len(SLIDE_NAMES) - 1:
        raise ValueError("실천 원칙은 네 개여야 합니다(지금 %d개)" % len(principles))
    for index, principle in enumerate(principles):
        head = [str(line).strip() for line in principle.get("head") or [] if str(line).strip()]
        body = [str(line).strip() for line in principle.get("body") or [] if str(line).strip()]
        if not head or not body:
            raise ValueError("%d번 원칙에 제목이나 본문이 비었습니다" % (index + 1))
        head[0] = "%d. %s" % (index + 1, head[0])
        items = [{"kind": "head", "lines": head}, {"kind": "body", "lines": body}]
        close = str(principle.get("close") or "").strip()
        if close:
            items.append({"kind": "close", "lines": [close]})
        if index == len(principles) - 1:
            cheer = str(story.get("cheer") or "").strip() or "당신의 도전을 응원합니다. 유엠스포츠"
            items.append({"kind": "cheer", "lines": [cheer]})
        specs.append({"name": SLIDE_NAMES[index + 1], "items": items})
    return specs


def render_slides(story, workdir, art_paths=None, paper_path=None):
    """다섯 컷 PNG를 그린다. 배경 한지는 한 장만 만들어 복사해 쓴다."""
    from PIL import Image

    paper_path = paper_path or make_paper(os.path.join(workdir, "paper.png"))
    paper = Image.open(paper_path).convert("RGB")
    art_paths = art_paths if art_paths is not None else prepare_art(story, workdir)
    paths = []
    for index, spec in enumerate(slide_specs(story)):
        canvas = paper.copy()
        art = art_paths[index] if index < len(art_paths) else None
        if art and os.path.isfile(str(art)):
            paste_art(canvas, art)
        draw_slide(canvas, spec)
        out_path = os.path.join(workdir, "slide_%d.png" % (index + 1))
        canvas.save(out_path, "PNG")
        paths.append(out_path)
        print("[Slide] %d/%d %s" % (index + 1, len(SLIDE_NAMES), os.path.basename(out_path)))
    return paths


# ---------------------------------------------------------------------------
# 컷 길이 · 영상 합성
# ---------------------------------------------------------------------------
def slide_seconds(total=None, weights=SLIDE_SECONDS):
    """전체 길이를 다섯 컷에 나눈 각 컷 길이(합이 정확히 total)."""
    total = DURATION if total is None else float(total)
    ratio = sum(weights)
    values = [round(total * weight / ratio, 3) for weight in weights]
    values[-1] = round(total - sum(values[:-1]), 3)
    return tuple(values)


def slide_windows(total=None, weights=SLIDE_SECONDS):
    """[(시작, 끝), ...] 다섯 컷의 시간 구간."""
    windows, cursor = [], 0.0
    for length in slide_seconds(total, weights):
        windows.append((round(cursor, 3), round(cursor + length, 3)))
        cursor += length
    return windows


def probe_duration(path):
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", path],
        capture_output=True, text=True, check=True,
    )
    return float(result.stdout.strip())


def build_music_bed(bgm_path, out_path, total=DURATION, volume=DEFAULT_BGM_VOLUME,
                    fade_in=BGM_FADE_IN, fade_out=BGM_FADE_OUT):
    """BGM만 total초로 잘라 페이드인/아웃. BGM이 없으면 같은 길이의 무음을 만든다.

    음악 자체에 기승전결이 있어야 하므로 loudnorm 같은 자동 음량 보정은 쓰지 않는다
    (그 곡의 조용한 도입과 클라이맥스를 눌러 버린다). 대신 고정 배율과 리미터만 건다.
    """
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
        "volume=%.3f,alimiter=limit=%.2f:level=false,"
        "afade=t=in:st=0:d=%.2f,afade=t=out:st=%.2f:d=%.2f[a]"
        % (total, volume, BGM_PEAK_LIMIT, min(fade_in, total), fade_start, fade_out)
    )
    subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
         "-stream_loop", "-1", "-i", bgm_path,
         "-filter_complex", graph, "-map", "[a]",
         "-c:a", "aac", "-b:a", "192k", "-ar", "44100",
         "-t", "%.3f" % total, out_path],
        check=True,
    )
    return out_path


def slide_filter(duration, index=1, zoom=ZOOM, dip=DIP):
    """컷 하나의 필터: 1.08배 여유 확대 -> 미세 줌 -> 한지로 알파 페이드."""
    frames = max(int(round(duration * FPS)), 2)
    return (
        "[%d:v]scale=1167:2075,"
        "zoompan=z='1.000+%.3f*on/%d':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
        ":d=1:s=%dx%d:fps=%d,setsar=1,format=rgba,"
        "fade=t=in:st=0:d=%.2f:alpha=1,fade=t=out:st=%.3f:d=%.2f:alpha=1"
        % (index, zoom, frames, WIDTH, HEIGHT, FPS, dip, max(duration - dip, 0.0), dip)
    )


def clip_graph(duration):
    """컷 하나: 0번 입력(한지) 위에 1번 입력(컷 PNG)을 알파 페이드로 얹는다."""
    return ("[0:v]format=rgb24[bg];" + slide_filter(duration, 1) + "[z];"
            "[bg][z]overlay=0:0:format=auto,format=yuv420p[v]")


def render_slide_clip(slide_path, paper_path, out_path, duration):
    """컷 하나를 mp4 로 만든다(메모리를 아끼려고 한 컷씩 따로 인코딩한다)."""
    subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
         "-loop", "1", "-framerate", str(FPS), "-t", "%.3f" % duration, "-i", paper_path,
         "-loop", "1", "-framerate", str(FPS), "-t", "%.3f" % duration, "-i", slide_path,
         "-filter_complex", clip_graph(duration), "-map", "[v]",
         "-c:v", "libx264", "-profile:v", "high", "-preset", "medium", "-crf", "18",
         "-pix_fmt", "yuv420p", "-r", str(FPS), "-threads", "1",
         "-t", "%.3f" % duration, out_path],
        check=True,
    )
    return out_path


def concat_clips(clip_paths, out_path):
    """컷 클립을 다시 인코딩하지 않고 이어 붙인다(모두 같은 설정으로 만든 것)."""
    list_path = os.path.join(os.path.dirname(out_path) or ".", "clips.txt")
    with open(list_path, "w", encoding="utf-8") as handle:
        for path in clip_paths:
            handle.write("file '%s'\n" % os.path.abspath(path).replace("'", "'\\''"))
    subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
         "-f", "concat", "-safe", "0", "-i", list_path,
         "-c", "copy", "-movflags", "+faststart", out_path],
        check=True,
    )
    return out_path


def mux_audio(video_path, audio_path, out_path, total=None):
    """영상은 그대로 두고 BGM만 입힌다."""
    command = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
               "-i", video_path, "-i", audio_path,
               "-map", "0:v", "-map", "1:a", "-c:v", "copy",
               "-c:a", "aac", "-b:a", "192k", "-shortest",
               "-movflags", "+faststart", out_path]
    if total:
        command += ["-t", "%.3f" % total]
    subprocess.run(command, check=True)
    return out_path


def render_video(slide_paths, paper_path, out_path, seconds=None, total=None,
                 bgm=None, bgm_volume=DEFAULT_BGM_VOLUME, bed_path=None, workdir=None):
    """다섯 컷 PNG와 BGM으로 한 편의 세로 영상을 만든다.

    컷마다 따로 인코딩해 이어 붙인다. 다섯 컷을 한 필터 그래프에 동시에 올리면
    1080x1920 버퍼가 겹쳐 메모리가 모자란다(2026-12-09 로컬 실측).
    """
    seconds = tuple(seconds or slide_seconds(total))
    total = float(total if total is not None else sum(seconds))
    workdir = workdir or os.path.dirname(out_path) or "."
    clips = []
    for index, (path, duration) in enumerate(zip(slide_paths, seconds)):
        clip = os.path.join(workdir, "clip_%d.mp4" % (index + 1))
        render_slide_clip(path, paper_path, clip, duration)
        clips.append(clip)
        print("[Video] %d/%d 컷 %.1fs" % (index + 1, len(seconds), duration))
    video = concat_clips(clips, os.path.join(workdir, "video.mp4"))
    print("[Video] 이어 붙임 %.1f초" % total)
    bed = build_music_bed(bgm, bed_path or os.path.join(workdir, "bed.m4a"),
                          total=total, volume=bgm_volume)
    mux_audio(video, bed, out_path, total=total)
    try:
        print("[Video] 완성 %.1f초" % probe_duration(out_path))
    except Exception as exc:  # noqa: BLE001 - 길이 확인은 실패해도 영상은 남는다
        print("[Video] 길이 확인 실패: " + _short_error(exc))
    return out_path


def extract_frame(video_path, out_path, seconds=1.5):
    subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
         "-ss", "%.2f" % seconds, "-i", video_path, "-frames:v", "1", out_path],
        check=True,
    )
    return out_path


def preview_strip(frames, out_path, columns=None):
    """컷별 대표 프레임을 한 장에 나란히 붙인 미리보기(휴대폰에서 바로 확인용)."""
    from PIL import Image

    frames = [path for path in frames if path and os.path.exists(path)]
    if not frames:
        raise ValueError("미리보기에 넣을 프레임이 없습니다")
    columns = columns or len(frames)
    tile_w, tile_h = WIDTH // 4, HEIGHT // 4
    rows = (len(frames) + columns - 1) // columns
    strip = Image.new("RGB", (tile_w * columns, tile_h * rows), PAPER_TOP)
    for index, path in enumerate(frames):
        image = Image.open(path).convert("RGB").resize((tile_w, tile_h))
        x = (index % columns) * tile_w
        y = (index // columns) * tile_h
        strip.paste(image, (x, y))
    strip.save(out_path)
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


# ---------------------------------------------------------------------------
# Upload state (skip a post that already went out, remember used quotes)
# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# 최근 명언 기록 (같은 명언·같은 인물이 연달아 나오지 않게 한다)
# ---------------------------------------------------------------------------
RECENT_HEADER = ("# 최근 사용한 명언 (최신이 위) — 날짜 · id · 인물 · 분위기 · 영상 URL")
STATE_LINE_LIMIT = 80


def _state_path(state_file=None):
    """Absolute path of the state file; relative paths are read from the repo."""
    path = str(state_file or DEFAULT_QUOTE_STATE)
    if os.path.isabs(path):
        return path
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), path)


def read_recent_quotes(state_file=None):
    """[{date, id, author, mood, url}, ...] 최신이 앞. 파일이 없으면 빈 목록."""
    rows = []
    try:
        with open(_state_path(state_file), encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                parts = [part.strip() for part in re.split(r"\t+|\s{2,}", line)]
                if len(parts) < 2:
                    continue
                rows.append({
                    "date": parts[0],
                    "id": parts[1],
                    "author": parts[2] if len(parts) > 2 else "",
                    "mood": parts[3] if len(parts) > 3 else "",
                    "url": parts[4] if len(parts) > 4 else "",
                })
    except OSError:
        pass
    return rows


def recent_quote_ids(state_file=None, limit=RECENT_QUOTE_HISTORY):
    return [row["id"] for row in read_recent_quotes(state_file) if row["id"]][:limit]


def recent_authors(state_file=None, limit=RECENT_AUTHOR_HISTORY):
    authors = []
    for row in read_recent_quotes(state_file)[:limit]:
        if row["author"] and row["author"] not in authors:
            authors.append(row["author"])
    return authors


def recent_moods(state_file=None, limit=2):
    moods = []
    for row in read_recent_quotes(state_file)[:limit]:
        if row["mood"] and row["mood"] not in moods:
            moods.append(row["mood"])
    return moods


def record_quote(quote, state_file=None, day=None, url=""):
    """명언을 쓴 날짜를 기록한다(맨 위에 추가). 업로드에 성공한 뒤에만 부른다."""
    day = day or today_kst()
    path = _state_path(state_file)
    rows = read_recent_quotes(state_file)
    quote_id = str(quote.get("id") or "")
    rows = [row for row in rows if row["id"] != quote_id]
    rows.insert(0, {"date": day.isoformat(), "id": quote_id,
                    "author": str(quote.get("author") or ""),
                    "mood": mood_of(quote), "url": str(url or "")})
    rows = rows[:STATE_LINE_LIMIT]
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(RECENT_HEADER + "\n")
        for row in rows:
            handle.write("\t".join([row["date"], row["id"], row["author"],
                                    row["mood"], row["url"]]).rstrip("\t") + "\n")
    return path


def already_published_today(state_file=None, day=None):
    """오늘 날짜로 올린 기록이 있는지."""
    day = (day or today_kst()).isoformat()
    return any(row["date"] == day for row in read_recent_quotes(state_file))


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


def upload_video(video_path, title, description, tags, privacy="public", category="27"):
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


def upload_reel_bytes(uri, token, video_path, content_type="video/mp4", timeout=600):
    """2단계: 영상 파일을 rupload.facebook.com 의 업로드 주소로 그대로 올린다.

    인스타 릴스는 video/mp4, 페이스북 릴스는 application/octet-stream 을 쓴다.
    2026-12-07 실제 게시 테스트에서 두 가지가 필요했다.
    - 파일 객체를 그대로 넘기면 requests가 chunked 전송을 해 400(ProcessingFailedError)이 났다.
      바이트로 읽어 Content-Length를 붙인다(쇼츠는 수 MB라 메모리에 들어간다).
    - 인스타는 Content-Type video/mp4 와 proxy가 요구하는 X-Entity-Length 헤더가 필요했다.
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
                     "Content-Type": content_type},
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
    print("[Reels] media id=" + media_id)
    return media_id


# ---------------------------------------------------------------------------
# Facebook Reels upload (Page video_reels, resumable upload)
# ---------------------------------------------------------------------------
# 인스타 릴스와 같은 MP4를 유엠스포츠 페이스북 페이지(UM Sports, 61596876766579)에
# 릴스로 올린다. 인스타와 같은 페이지 액세스 토큰으로 되므로 새 시크릿 없이 동작한다.
#  1) POST /{page-id}/video_reels   upload_phase=start           -> video_id + upload_url
#  2) POST {upload_url}             Authorization: OAuth <token>, offset/file_size 헤더 + 바이너리
#     (rupload.facebook.com, Content-Type: application/octet-stream)
#  3) POST /{page-id}/video_reels   upload_phase=finish, video_state=PUBLISHED, description
# 페이지 id를 주지 않으면 토큰의 주인 페이지를 GET /me 로 확인해 쓴다(페이지 토큰은
# 자기 페이지를 /me 로 돌려준다). 블로그 1번의 FACEBOOK_PAGE_ID(thanktsgiving)와는
# 다른 페이지이므로 그 값을 기본값으로 쓰지 않는다.
FB_REELS_CAPTION_LIMIT = 2200


def facebook_reels_credentials():
    """(page_id, access_token) from the environment; empty strings when unset.

    토큰은 유엠스포츠 페이지 것만 쓴다(IG_UMSPORTS_ACCESS_TOKEN 이 같은 페이지 토큰이다).
    FB_ACCESS_TOKEN 은 브리프에 적힌 이름으로, 다른 페이지 토큰이 들어와 있지 않을 때만 쓴다.
    """
    page_id = (os.environ.get("FB_UMSPORTS_PAGE_ID")
               or os.environ.get("FB_PAGE_ID") or "").strip()
    token = (os.environ.get("FB_UMSPORTS_ACCESS_TOKEN")
             or os.environ.get("IG_UMSPORTS_ACCESS_TOKEN")
             or os.environ.get("FB_ACCESS_TOKEN") or "").strip()
    return page_id, token


def graph_get(url, params, timeout=60):
    response = requests.get(url, params=params, timeout=timeout)
    if response.status_code >= 400:
        raise RuntimeError(_graph_error(response))
    return response.json() or {}


def facebook_page_id(token, page_id="", timeout=60):
    """페이지 id. 비어 있으면 페이지 토큰의 주인 페이지를 /me 로 확인한다."""
    if page_id:
        return str(page_id)
    payload = graph_get(GRAPH_BASE + "/me", {"fields": "id,name", "access_token": token},
                        timeout=timeout)
    resolved = payload.get("id")
    if not resolved:
        raise RuntimeError("페이지 id를 확인하지 못했습니다: "
                           + json.dumps(payload, ensure_ascii=False)[:200])
    if payload.get("name"):
        print("[Facebook Reels] 페이지 %s (%s)" % (payload.get("name"), resolved))
    return str(resolved)


def start_facebook_reel(page_id, token, timeout=60):
    """1단계: 업로드 세션을 연다. (video_id, upload_url)"""
    payload = _post_graph(
        GRAPH_BASE + "/%s/video_reels" % page_id,
        {"upload_phase": "start", "access_token": token}, timeout=timeout,
    )
    video_id = payload.get("video_id")
    upload_url = payload.get("upload_url")
    if not (video_id and upload_url):
        raise RuntimeError("업로드 세션을 열지 못했습니다: "
                           + json.dumps(payload, ensure_ascii=False)[:200])
    return str(video_id), str(upload_url)


def finish_facebook_reel(page_id, video_id, token, description="", timeout=60):
    """3단계: 업로드를 끝내고 릴스를 게시한다."""
    payload = _post_graph(
        GRAPH_BASE + "/%s/video_reels" % page_id,
        {"upload_phase": "finish", "video_id": video_id,
         "video_state": "PUBLISHED", "description": description,
         "access_token": token}, timeout=timeout,
    )
    if payload.get("success") is False:
        raise RuntimeError("게시를 마치지 못했습니다: "
                           + json.dumps(payload, ensure_ascii=False)[:200])
    return str(video_id)


def upload_facebook_reel(video_path, caption, page_id=None, token=None, **kwargs):
    """MP4 한 개를 페이스북 페이지 릴스로 게시한다. video_id를 돌려준다."""
    env_page, env_token = facebook_reels_credentials()
    token = (token or env_token or "").strip()
    if not token:
        raise RuntimeError("FB_UMSPORTS_ACCESS_TOKEN / IG_UMSPORTS_ACCESS_TOKEN 이 없습니다.")
    if not os.path.exists(video_path):
        raise RuntimeError("영상 파일이 없습니다: " + str(video_path))
    page_id = facebook_page_id(token, page_id or env_page)
    video_id, upload_url = start_facebook_reel(page_id, token)
    print("[Facebook Reels] 업로드 세션 " + video_id)
    size = upload_reel_bytes(upload_url, token, video_path,
                             content_type="application/octet-stream")
    print("[Facebook Reels] 영상 업로드 %d bytes" % size)
    finish_facebook_reel(page_id, video_id, token,
                         description=reels_caption("", caption, FB_REELS_CAPTION_LIMIT))
    print("[Facebook Reels] video id=" + video_id)
    return video_id


# ---------------------------------------------------------------------------
# Threads video post
# ---------------------------------------------------------------------------
# 스레드는 파일 업로드를 받지 않고 공개 HTTPS URL 을 가져간다. 그래서 같은 저장소의
# 임시 릴리스 에셋에 영상을 올려 주소를 만들고, 게시가 끝나면 릴리스와 태그를 지운다.
#  1) POST /{threads-user-id}/threads       media_type=VIDEO, video_url, text(500자) -> 컨테이너 id
#  2) GET  /{container-id}?fields=status    FINISHED 가 될 때까지 확인(최소 30초 기다린 뒤 게시)
#  3) POST /{threads-user-id}/threads_publish  creation_id=컨테이너 id
THREADS_GRAPH_BASE = "https://graph.threads.net/v1.0"
THREADS_TEXT_LIMIT = 500
THREADS_POLL_ATTEMPTS = 30
THREADS_POLL_SECONDS = 10
THREADS_MIN_WAIT = 30


def threads_credentials():
    """(user_id, access_token). 토큰이 비어 있으면 ('', '') 로 건너뛴다.

    user_id 를 주지 않으면 'me' 로 둔다(스레드 API 가 토큰 주인을 쓴다).
    """
    token = (os.environ.get("THREADS_ACCESS_TOKEN") or "").strip()
    user_id = (os.environ.get("THREADS_USER_ID") or "").strip()
    if token and not user_id:
        user_id = "me"
    return user_id, token


def threads_text(caption, limit=THREADS_TEXT_LIMIT):
    """스레드 본문(500자). 넘치면 문단·문장 경계에서 자르고 말줄임표를 붙인다."""
    text = str(caption or "").strip()
    if len(text) <= limit:
        return text
    cut = text[:limit - 1]
    for separator in ("\n\n", "\n", ". ", " "):
        index = cut.rfind(separator)
        if index >= int(limit * 0.6):
            cut = cut[:index]
            break
    return cut.rstrip() + "…"


def create_threads_container(user_id, token, video_url, text, timeout=60):
    """1단계: 영상 컨테이너를 만든다. 컨테이너 id를 돌려준다."""
    payload = _post_graph(
        THREADS_GRAPH_BASE + "/%s/threads" % user_id,
        {"media_type": "VIDEO", "video_url": video_url, "text": text,
         "access_token": token}, timeout=timeout,
    )
    container_id = payload.get("id")
    if not container_id:
        raise RuntimeError("컨테이너 id를 받지 못했습니다: "
                           + json.dumps(payload, ensure_ascii=False)[:200])
    return str(container_id)


def threads_container_status(container_id, token, timeout=60):
    # 필드는 문서에 있는 status 만 요청한다(모르는 필드를 넣으면 #100 으로 거절된다).
    # 실패한 경우 응답에 error_message 가 함께 오면 그것을 읽는다.
    return graph_get(THREADS_GRAPH_BASE + "/%s" % container_id,
                     {"fields": "status", "access_token": token},
                     timeout=timeout)


def wait_threads_container(container_id, token, attempts=THREADS_POLL_ATTEMPTS,
                           seconds=THREADS_POLL_SECONDS, sleep=None,
                           min_wait=THREADS_MIN_WAIT, timeout=60):
    """2단계: 영상 처리가 FINISHED 가 될 때까지 확인하고 최소 대기 시간을 채운다."""
    sleep = sleep or time.sleep
    started = time.monotonic()
    last = ""
    payload = {}
    for attempt in range(attempts):
        payload = threads_container_status(container_id, token, timeout=timeout)
        last = str(payload.get("status") or payload.get("status_code") or "")
        if last == "FINISHED":
            break
        if last in ("ERROR", "EXPIRED"):
            raise RuntimeError("영상 처리 실패(%s) %s"
                               % (last, payload.get("error_message") or ""))
        if attempt + 1 < attempts:
            sleep(seconds)
    if last != "FINISHED":
        raise RuntimeError("영상 처리가 끝나지 않았습니다(마지막 상태: %s)" % (last or "unknown"))
    # 스레드는 컨테이너를 만든 뒤 30초는 지나야 게시를 받는다.
    elapsed = time.monotonic() - started
    if elapsed < min_wait:
        sleep(min_wait - elapsed)
    return payload


def publish_threads_container(user_id, container_id, token, timeout=60):
    """3단계: 컨테이너를 게시하고 게시물 id를 돌려준다."""
    payload = _post_graph(
        THREADS_GRAPH_BASE + "/%s/threads_publish" % user_id,
        {"creation_id": container_id, "access_token": token}, timeout=timeout,
    )
    media_id = payload.get("id")
    if not media_id:
        raise RuntimeError("게시물 id를 받지 못했습니다: "
                           + json.dumps(payload, ensure_ascii=False)[:200])
    return str(media_id)


# --- 공개 영상 주소: 같은 저장소의 임시 릴리스 에셋 -----------------------------
GITHUB_API = "https://api.github.com"
GITHUB_UPLOADS_API = "https://uploads.github.com"


def github_media_token():
    return (os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or "").strip()


def _github_headers(token):
    return {"Authorization": "Bearer " + token,
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28"}


def _github_error(response):
    message = ""
    try:
        message = ((response.json() or {}).get("message") or "")
    except ValueError:
        message = (response.text or "")[:200]
    return "HTTP %s %s" % (response.status_code, message)


def create_public_video_url(video_path, token=None, repo=None, api=GITHUB_API,
                            uploads=GITHUB_UPLOADS_API, tag=None, timeout=300):
    """영상 한 개를 임시 릴리스 에셋으로 올려 공개 HTTPS 주소를 만든다.

    {"url", "release_id", "tag"} 를 돌려준다. 게시가 끝나면 delete_public_video_url 로 지운다.
    """
    token = (token or github_media_token()).strip()
    repo = (repo or os.environ.get("GITHUB_REPOSITORY") or "").strip()
    if not token or not repo:
        raise RuntimeError("GITHUB_TOKEN / GITHUB_REPOSITORY 가 없어 공개 영상 주소를 만들 수 없습니다.")
    name = os.path.basename(video_path) or "short.mp4"
    tag = tag or ("shorts-media-" + time.strftime("%Y%m%d-%H%M%S")
                  + "-" + os.urandom(3).hex())
    response = requests.post(
        api + "/repos/" + repo + "/releases", headers=_github_headers(token),
        json={"tag_name": tag, "name": "shorts media " + tag,
              "body": "shorts.yml 이 스레드 게시용으로 잠시 올린 영상입니다. 게시가 끝나면 자동으로 지웁니다.",
              "draft": False, "prerelease": True},
        timeout=timeout,
    )
    if response.status_code >= 400:
        raise RuntimeError("임시 릴리스를 만들지 못했습니다: " + _github_error(response))
    release_id = (response.json() or {}).get("id")
    if not release_id:
        raise RuntimeError("임시 릴리스 id를 받지 못했습니다.")
    with open(video_path, "rb") as handle:
        payload = handle.read()
    headers = _github_headers(token)
    headers["Content-Type"] = "video/mp4"
    response = requests.post(
        uploads + "/repos/" + repo + "/releases/" + str(release_id) + "/assets",
        params={"name": name}, data=payload, headers=headers, timeout=timeout,
    )
    if response.status_code >= 400:
        delete_public_video_url({"release_id": release_id, "tag": tag},
                                token=token, repo=repo, api=api)
        raise RuntimeError("임시 에셋을 올리지 못했습니다: " + _github_error(response))
    url = (response.json() or {}).get("browser_download_url")
    if not url:
        raise RuntimeError("임시 에셋 주소를 받지 못했습니다.")
    return {"url": url, "release_id": release_id, "tag": tag}


def delete_public_video_url(info, token=None, repo=None, api=GITHUB_API, timeout=60):
    """임시 릴리스와 태그를 지운다. 실패해도 게시 결과를 바꾸지 않는다."""
    token = (token or github_media_token()).strip()
    repo = (repo or os.environ.get("GITHUB_REPOSITORY") or "").strip()
    if not info or not token or not repo:
        return False
    ok = True
    try:
        release_id = info.get("release_id")
        tag = info.get("tag")
        if release_id:
            response = requests.delete(
                api + "/repos/" + repo + "/releases/" + str(release_id),
                headers=_github_headers(token), timeout=timeout)
            ok = response.status_code < 400
        if tag:
            requests.delete(
                api + "/repos/" + repo + "/git/refs/tags/"
                + urllib.parse.quote(str(tag), safe=""),
                headers=_github_headers(token), timeout=timeout)
    except requests.RequestException as exc:
        print("[Threads] 임시 릴리스 정리 실패: " + str(exc)[:200])
        return False
    return ok


def upload_threads_video(video_path, caption, user_id=None, token=None,
                         public_url="", sleep=None):
    """MP4 한 개를 스레드 영상 게시물로 올린다. 게시물 id를 돌려준다."""
    env_user, env_token = threads_credentials()
    token = (token or env_token or "").strip()
    if not token:
        raise RuntimeError("THREADS_ACCESS_TOKEN 이 없습니다.")
    user_id = (user_id or env_user or "me").strip()
    if not os.path.exists(video_path):
        raise RuntimeError("영상 파일이 없습니다: " + str(video_path))
    temp = None
    url = (public_url or "").strip()
    try:
        if not url:
            temp = create_public_video_url(video_path)
            url = temp["url"]
            print("[Threads] 공개 주소 " + url)
        container_id = create_threads_container(user_id, token, url, threads_text(caption))
        print("[Threads] 컨테이너 " + container_id)
        wait_threads_container(container_id, token, sleep=sleep)
        media_id = publish_threads_container(user_id, container_id, token)
        print("[Threads] thread id=" + media_id)
        return media_id
    finally:
        if temp:
            delete_public_video_url(temp)


# ---------------------------------------------------------------------------
# SNS 별 업로드 (한 곳의 실패가 다른 곳을 막지 않도록 따로 감싼다)
# ---------------------------------------------------------------------------
def _save_meta(meta_path, key, value):
    """meta json 한 칸을 남긴다. 파일이 없거나 깨졌으면 새로 만든다."""
    try:
        with open(meta_path, encoding="utf-8") as handle:
            meta = json.load(handle)
    except (OSError, ValueError):
        meta = {}
    if not isinstance(meta, dict):
        meta = {}
    meta[key] = value
    with open(meta_path, "w", encoding="utf-8") as handle:
        json.dump(meta, handle, ensure_ascii=False, indent=2)
    return meta


def _try_instagram_reel(video_path, caption):
    ig_user_id, ig_token = reels_credentials()
    if not (ig_user_id and ig_token):
        print("[Reels] skipped: IG_UMSPORTS_USER_ID / IG_UMSPORTS_ACCESS_TOKEN 없음")
        return {"skipped": "no credentials"}
    try:
        return {"id": upload_reel(video_path, caption)}
    except Exception as exc:  # noqa: BLE001 - 다른 플랫폼·유튜브 결과를 막지 않는다
        print("[Reels] 실패: " + str(exc))
        return {"error": str(exc)[:500]}


def _try_facebook_reel(video_path, caption):
    page_id, token = facebook_reels_credentials()
    if not token:
        print("[Facebook Reels] Skip (no token)")
        return {"skipped": "no token"}
    try:
        return {"id": upload_facebook_reel(video_path, caption, page_id=page_id, token=token)}
    except Exception as exc:  # noqa: BLE001
        print("[Facebook Reels] 실패: " + str(exc))
        return {"error": str(exc)[:500]}


def _try_threads_video(video_path, caption):
    user_id, token = threads_credentials()
    if not token:
        print("[Threads] Skip (no token)")
        return {"skipped": "no token"}
    try:
        return {"id": upload_threads_video(video_path, caption, user_id=user_id, token=token)}
    except Exception as exc:  # noqa: BLE001
        print("[Threads] 실패: " + str(exc))
        return {"error": str(exc)[:500]}


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def render(story, out_path, workdir, total=None, bgm=None,
           bgm_volume=DEFAULT_BGM_VOLUME, preview=None, art_paths=None):
    """5컷 스토리 하나를 한지·수채화 세로 영상으로 만든다(나레이션 없음, BGM만)."""
    total = float(total or DURATION)
    seconds = slide_seconds(total)
    print("[Render] %.1f초 · %s" % (
        total, " / ".join("%s %.1fs" % (name, length)
                          for name, length in zip(SLIDE_NAMES, seconds))))
    paper_path = make_paper(os.path.join(workdir, "paper.png"))
    slides = render_slides(story, workdir, art_paths=art_paths, paper_path=paper_path)
    # 그림 출처: 동봉 수채화든 AI 생성이든 유엠스포츠 자체 그림이다.
    story["images"] = [{"credit": "일러스트: 유엠스포츠 수채화"}]
    print("[BGM] " + (bgm or "무음") + (" %.0f%%" % (bgm_volume * 100) if bgm else ""))
    render_video(slides, paper_path, out_path, seconds=seconds, total=total,
                 bgm=bgm, bgm_volume=bgm_volume, workdir=workdir,
                 bed_path=os.path.join(workdir, "bed.m4a"))
    if preview:
        frames = []
        for index, (start, end) in enumerate(slide_windows(total)):
            frame = os.path.join(workdir, "frame_%02d.png" % index)
            extract_frame(out_path, frame, seconds=start + (end - start) * 0.72)
            frames.append(frame)
        preview_strip(frames, preview)
        print("[Preview] " + preview)
    return out_path


def build_parser():
    parser = argparse.ArgumentParser(
        description="유명 명언 -> 스포츠 동기부여 5컷 릴스 (한지·수채화, 나레이션 없음)")
    parser.add_argument("--script", help="JSON story file (skip the quote pool)")
    parser.add_argument("--quote-id", help="명언 풀에서 쓸 id (예: churchill-never-give-in)")
    parser.add_argument("--mood", choices=sorted(MOODS), help="분위기로 고르기")
    parser.add_argument("--list-quotes", action="store_true",
                        help="명언 풀 전체를 JSON으로 출력하고 끝낸다")
    parser.add_argument("--out", help="output mp4 path")
    parser.add_argument("--frame", help="output representative PNG path")
    parser.add_argument("--preview-strip", help="다섯 컷 대표 프레임을 붙인 미리보기 PNG 경로")
    parser.add_argument("--work-dir", help="scratch directory (kept for inspection)")
    parser.add_argument("--bgm", help="music bed (기본: 스토리의 mood 트랙)")
    parser.add_argument("--bgm-volume", type=float, default=DEFAULT_BGM_VOLUME,
                        help="BGM level (0.6-1.2)")
    parser.add_argument("--no-bgm", action="store_true", help="render without BGM")
    parser.add_argument("--seconds", type=float, default=DURATION,
                        help="video length in seconds (default 24)")
    parser.add_argument("--dry-run", action="store_true", help="print the story and stop")
    parser.add_argument("--upload", action="store_true")
    parser.add_argument("--privacy", default="public",
                        choices=["private", "unlisted", "public"])
    parser.add_argument("--quote-state", default=DEFAULT_QUOTE_STATE,
                        help="최근 쓴 명언 기록 파일 (default: %s)" % DEFAULT_QUOTE_STATE)
    parser.add_argument("--force", action="store_true",
                        help="오늘 이미 올렸어도 다시 만들고 올린다")
    parser.add_argument("--reels", action="store_true",
                        help="also publish the same MP4 as an Instagram Reel "
                             "(needs IG_UMSPORTS_USER_ID / IG_UMSPORTS_ACCESS_TOKEN)")
    parser.add_argument("--fb-reels", action="store_true",
                        help="also publish the same MP4 as a Facebook Page Reel "
                             "(needs IG_UMSPORTS_ACCESS_TOKEN or FB_UMSPORTS_ACCESS_TOKEN)")
    parser.add_argument("--threads", action="store_true",
                        help="also publish the same MP4 as a Threads video "
                             "(needs THREADS_ACCESS_TOKEN)")
    return parser


def _chosen_story(args):
    """--script / --quote-id / --mood / 자동 선택 순서로 오늘의 5컷 스토리를 정한다.

    생성 모델이 없으면 큐레이션 스토리가 있는 명언만 후보로 쓴다. 생성에 실패했거나
    스토리가 없는 명언이면 큐레이션 풀에서 다시 고른다(그날 올릴 영상은 반드시 나온다).
    """
    if args.script:
        return load_script(args.script)
    allow_ai = bool(os.environ.get("GEMINI_API_KEY"))
    pool = QUOTES if allow_ai else quotes_with_story()
    recent = recent_quote_ids(args.quote_state)
    authors = recent_authors(args.quote_state)
    if args.quote_id:
        quote = find_quote(args.quote_id)
    elif args.mood:
        quote = quote_for_mood(args.mood, recent=recent, recent_authors=authors, pool=pool)
    else:
        quote = quote_for(recent=recent, recent_authors=authors,
                          recent_moods=recent_moods(args.quote_state), pool=pool)
    story = story_for_quote(quote, allow_ai=allow_ai)
    if story:
        return story
    fallback = quote_for(recent=recent, recent_authors=authors,
                         recent_moods=recent_moods(args.quote_state),
                         pool=quotes_with_story())
    story = curated_story(fallback)
    if not story:
        raise SystemExit("큐레이션된 5컷 스토리가 없습니다. --script 로 스토리를 지정하세요.")
    print("[Story] %s 는 스토리가 없어 %s 로 대체합니다" % (quote["id"], fallback["id"]))
    return story


def story_meta(story, total):
    """meta.json / --dry-run 에 싣는 스토리 요약."""
    return {
        "quote_id": story.get("id", ""),
        "quote": story.get("cover", {}).get("quote", []),
        "ko": story.get("ko", ""),
        "author": story.get("author", ""),
        "role": story.get("role", ""),
        "original": story.get("original", ""),
        "context": story.get("context", ""),
        "mood": story.get("mood", ""),
        "bgm": story.get("bgm", ""),
        "keywords": story.get("keywords", []),
        "tags": story.get("tags", []),
        "story_source": story.get("source", ""),
        "cover": story.get("cover", {}),
        "principles": story.get("principles", []),
        "seconds": total,
        "slides": list(SLIDE_NAMES),
        "slide_seconds": list(slide_seconds(total)),
        "slide_windows": slide_windows(total),
    }


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.list_quotes:
        print(json.dumps([{
            "id": quote["id"], "author": quote["author"], "mood": mood_of(quote),
            "title": quote.get("title", ""), "kill": quote.get("kill", ""),
            "story": quote["id"] in STORY_POOL,
        } for quote in QUOTES], ensure_ascii=False, indent=2))
        return 0

    story = _chosen_story(args)
    total = float(args.seconds or DURATION)
    title = youtube_title(story)
    print("[Quote] %s — %s (%s)" % (story.get("title") or "", story.get("author") or "",
                                    story.get("mood_label") or ""))
    print("[Story] %s · 표지 '%s' · 원칙 %d개" % (
        "Gemini" if story.get("source") == "gemini" else "큐레이션",
        story.get("cover", {}).get("close", ""),
        len(story.get("principles") or [])))

    if not args.dry_run and args.upload and not args.force \
            and already_published_today(args.quote_state):
        print("[Skip] Already published today (" + today_kst().isoformat() + ")")
        return 0

    bgm = None if args.no_bgm else resolve_local_image(args.bgm or story.get("bgm") or "")
    if not args.no_bgm and not bgm:
        print("[BGM] not found - rendering a silent bed: " + str(args.bgm or story.get("bgm")))

    if args.dry_run:
        payload = {"title": title, "screen": _normalize_space(
            " ".join(story.get("cover", {}).get("quote", [])))}
        payload.update(story_meta(story, total))
        payload["caption"] = build_caption(story)
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    out_path = args.out or os.path.join("downloads", "short.mp4")
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    workdir = args.work_dir or tempfile.mkdtemp(prefix="short_")
    os.makedirs(workdir, exist_ok=True)
    render(story, out_path, workdir, total=total, bgm=bgm,
           bgm_volume=args.bgm_volume, preview=args.preview_strip)
    if args.frame:
        start, end = slide_windows(total)[-1]
        extract_frame(out_path, args.frame, seconds=start + (end - start) * 0.72)
        print("[Frame] " + args.frame)
    # render가 실제로 쓴 일러스트 credit을 채운 뒤 캡션을 만든다.
    caption = build_caption(story)
    meta_path = os.path.splitext(out_path)[0] + ".json"
    meta = {"title": title, "caption": caption, "screen": _normalize_space(
        " ".join(story.get("cover", {}).get("quote", [])))}
    meta.update(story_meta(story, total))
    meta["images"] = story.get("images", [])
    with open(meta_path, "w", encoding="utf-8") as handle:
        json.dump(meta, handle, ensure_ascii=False, indent=2)
    print("[Done] " + out_path)
    print("[Meta] " + meta_path)

    if args.upload:
        url, data = upload_video(out_path, title, caption,
                                 story.get("tags", []), privacy=args.privacy)
        print("[Upload] " + url + " (" + data["status"]["privacyStatus"] + ")")
        # 업로드에 성공한 뒤에만 기록한다(다음 날 다른 명언을 고르도록).
        saved = record_quote(story, args.quote_state, url=url)
        print("[State] " + story.get("id", "") + " -> " + saved)
        # 같은 영상을 인스타 릴스·페이스북 릴스·스레드로도 올린다. 각 플랫폼 업로드는
        # 서로 격리해서, 한 곳이 실패해도 유튜브 결과와 나머지 플랫폼을 막지 않는다.
        # 이 실행을 실패로 끝내지 않고, 워크플로가 로그의 실패 줄을 보고 빨간 실행으로
        # 표시한다(게시 여부는 meta json에 남긴다).
        for key, runner in (("reels", _try_instagram_reel),
                            ("fb_reels", _try_facebook_reel),
                            ("threads", _try_threads_video)):
            if getattr(args, key, False):
                _save_meta(meta_path, key, runner(out_path, caption))
    return 0


if __name__ == "__main__":
    sys.exit(main())
