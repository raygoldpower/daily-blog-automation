"""블로그 글 -> 22초 기승전결 스포츠 명언 릴스 (1080x1920, 나레이션 없음).

흐름
    블로그 1(curiousmantor) 최신 글 1편
      -> 저장소에 큐레이션한 '실제 명언' 하나를 고른다(지어낸 문구 없음).
         글 주제(요일)와 어울리는 명언을 고르고, 최근 쓴 명언은 피한다.
      -> 4컷 기승전결(각 5·6·6·5초, 총 22초, 크로스페이드 0.5초)
           기 0~5초   고요한 준비 장면 + 인물 소개 ("SPORTS QUOTE / 마이클 조던 / 농구 …")
           승 5~11초  훈련·땀 장면 + 명언 앞부분
           전 11~17초 한계 돌파 장면 + 명언 뒷부분 + "— 인물"
           결 17~22초 고요한 마무리 장면 + 여운 한 줄 + @umsportskorea
      -> 컷마다 무료 스톡 실사 사진(세로) + 느린 Ken Burns 줌 + 크로스페이드
      -> 자막은 저장소 동봉 Pretendard ExtraBold로 PIL에서 그려 투명 PNG 4장으로 얹는다
      -> BGM(assets/umsports_bgm.mp3)만 소리로 흐른다(자체 생성 오리지널, AI 음성 없음)
      -> 설명란: 명언 원문 + 인물 소개 + 배경 한 줄 + 핵심 키워드 + 해시태그
      -> (선택) 유튜브 쇼츠 업로드, 같은 파일을 유엠스포츠 인스타(@umsportskorea) 릴스로도 게시

원칙
    - 명언은 창작·왜곡하지 않는다. QUOTES 풀의 문장은 실제 발언이고,
      화면에 올리는 글(screen)은 그 번역문에서 잘라낸 부분만 쓴다.
    - 영상에는 말소리가 없다. 사진과 글자, 음악이 전부다.

Usage
    python3 make_short.py --out downloads/short.mp4                 # 오늘의 명언
    python3 make_short.py --dry-run                                 # 고른 명언 + 캡션만 출력
    python3 make_short.py --quote-id jordan-failure --out short.mp4 # 명언 지정
    python3 make_short.py --script script.json --out short.mp4      # 문구 직접 지정
    python3 make_short.py --upload --privacy public --out short.mp4   # 기본값 public
    python3 make_short.py --upload --force                          # 이미 올린 글도 다시 만들기
    python3 make_short.py --upload --reels --out short.mp4          # 유튜브 + 인스타 릴스

같은 글을 두 번 올리지 않는다: --state-file(기본 assets/last_short_url.txt)에 기록된
글 URL과 최신 글이 같으면 영상 생성·업로드를 건너뛰고 `[Skip] Already uploaded for ...`
를 출력한 뒤 exit 0으로 끝난다. 업로드에 성공하면 그 글 URL과 쓴 명언 id를 기록한다.

Environment (all optional)
    UNSPLASH_ACCESS_KEY / PEXELS_API_KEY / PIXABAY_API_KEY  stock photos
    YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN     upload (YouTube)
    IG_UMSPORTS_USER_ID / IG_UMSPORTS_ACCESS_TOKEN        --reels upload
    IG_GRAPH_VERSION (default v23.0)                        Graph API 버전
    SHORTS_SECONDS (default 22)        영상 길이(초)
    SHORTS_BGM (default assets/umsports_bgm.mp3), SHORTS_BGM_VOLUME (default 1.0)
    SHORTS_STATE_FILE (default assets/last_short_url.txt)   already-uploaded post URL
"""

import argparse
import datetime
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
# 동봉 BGM은 자체 생성 오리지널을 -14 LUFS로 맞춰 두었다. 그 위에 사용자가 조절하는 배율만 곱한다.
DEFAULT_BGM_VOLUME = float(os.environ.get("SHORTS_BGM_VOLUME", "1.0"))
DURATION = float(os.environ.get("SHORTS_SECONDS", "22"))
WIDTH, HEIGHT, FPS = 1080, 1920, 30
BRAND_HANDLE = "@umsportskorea"
BGM_FADE_IN = 0.4        # seconds: 조용한 도입을 살리려고 아주 짧게
BGM_FADE_OUT = 1.6       # seconds: 마지막 컷에서 여운을 남기며 사라진다
BGM_PEAK_LIMIT = 0.97    # true peak 방어(리미터)
ACT_GAP = 0.5            # 컷 사이 크로스페이드(초)
ACTS = ("기", "승", "전", "결")
ACT_SECONDS = (5.0, 6.0, 6.0, 5.0)     # 합 22초
ACT_ZOOM = (0.05, 0.08, 0.11, 0.045)   # 컷마다 Ken Burns 줌 강도(전에서 가장 세게)
MAX_LINE_CHARS = 15      # 화면 한 줄 길이
MAX_PART_LINES = 3       # 승·전 각 컷에 올리는 최대 줄 수
MAX_QUOTE_WIDTH = 940    # 좌우 70px 여백 사이 사용 폭
MIN_FONT_SIZE, MAX_FONT_SIZE = 48, 92
QUOTE_CENTER_Y = 0.715   # 승·전 자막 블록 중심(화면 높이 비율)
INTRO_CENTER_Y = 0.47    # 기: 인물 소개 블록 중심
LINGER_CENTER_Y = 0.70   # 결: 여운 한 줄 중심
EYEBROW_SIZE, SUB_SIZE, BRAND_SIZE = 30, 33, 28
QUOTE_ROTATION_WINDOW = 12   # 회전 순서에서 이 안쪽에서 글 주제와 맞는 명언을 찾는다
RECENT_QUOTE_HISTORY = 7     # 상태 파일에 남겨 두는 최근 명언 수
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

STOCK_QUERY_STOPWORDS = frozenset(
    "a an the of at in on with and or to for from by off over under into "
    "photo image stock picture shot".split())


# ---------------------------------------------------------------------------
# 명언 데이터베이스 (실제 발언만. 화면 문구는 아래 번역문에서 잘라 쓴다)
# ---------------------------------------------------------------------------
# 각 항목
#   id       상태 파일에 남는 식별자
#   author   화면·설명란에 쓰는 이름 / author_en 영문 이름
#   role     한 줄 소개(종목·기록)
#   original 원문(영문 등). 확인된 원문이 없으면 빈 문자열
#   ko       번역 전문(설명란에 그대로 싣는다)
#   screen   화면에 올리는 부분: ko에서 잘라낸 연속 구간
#   context  이 말이 나온 자리(설명란 한 줄)
#   themes   글 주제와 맞출 결
#   category 사진 검색 묶음
#   title    유튜브 제목용 핵심 구절
#   linger   마지막 컷의 여운 한 줄(우리 문장. 인물에게 돌리지 않는다)
#   keywords 설명란 핵심 키워드
QUOTES = [
    {
        "id": "jordan-failure",
        "author": "마이클 조던", "author_en": "Michael Jordan",
        "role": "농구 · NBA 6회 우승",
        "original": "I've missed more than 9,000 shots in my career. I've lost almost "
                    "300 games. Twenty-six times, I've been trusted to take the "
                    "game-winning shot and missed. I've failed over and over and over "
                    "again in my life. And that is why I succeed.",
        "ko": "나는 커리어에서 9,000개가 넘는 슛을 놓쳤다. 경기에서 거의 300번 졌다. "
              "결승슛을 맡은 26번의 순간에도 놓쳤다. 나는 인생에서 계속, 계속, 또 계속 "
              "실패했다. 그래서 내가 성공한 것이다.",
        "screen": "나는 인생에서 계속, 계속, 또 계속 실패했다. 그래서 내가 성공한 것이다.",
        "context": "나이키 'Failure' 광고에서 자신의 실패 기록을 직접 읊은 문장.",
        "themes": ["failure", "perseverance", "effort"],
        "category": "basketball",
        "title": "계속 실패했기에 성공했다",
        "linger": "실패는 끝이 아니라 기록이다",
        "keywords": ["실패", "끈기", "도전"],
    },
    {
        "id": "jordan-accept",
        "author": "마이클 조던", "author_en": "Michael Jordan",
        "role": "농구 · NBA 6회 우승",
        "original": "I can accept failure, everyone fails at something. "
                    "But I can't accept not trying.",
        "ko": "나는 실패는 받아들일 수 있다. 누구나 무언가에 실패한다. "
              "하지만 시도하지 않는 것은 받아들일 수 없다.",
        "screen": "누구나 무언가에 실패한다. 하지만 시도하지 않는 것은 받아들일 수 없다.",
        "context": "조던이 여러 인터뷰에서 되풀이한 말.",
        "themes": ["failure", "courage", "action"],
        "category": "basketball",
        "title": "시도하지 않는 것만은 못 받아들인다",
        "linger": "오늘의 한 걸음이 내일의 답이 된다",
        "keywords": ["시도", "실패", "도전"],
    },
    {
        "id": "jordan-make-it-happen",
        "author": "마이클 조던", "author_en": "Michael Jordan",
        "role": "농구 · NBA 6회 우승",
        "original": "Some people want it to happen, some wish it would happen, "
                    "others make it happen.",
        "ko": "어떤 사람은 일이 일어나길 바란다. 어떤 사람은 일어나길 빌고, "
              "어떤 사람은 일어나게 만든다.",
        "screen": "어떤 사람은 일어나길 빌고, 어떤 사람은 일어나게 만든다.",
        "context": "조던이 자신의 훈련 태도를 설명하며 남긴 말.",
        "themes": ["action", "discipline", "effort"],
        "category": "basketball",
        "title": "일어나게 만드는 사람",
        "linger": "바라는 사람과 만드는 사람",
        "keywords": ["행동", "실행", "태도"],
    },
    {
        "id": "kobe-pressure",
        "author": "코비 브라이언트", "author_en": "Kobe Bryant",
        "role": "농구 · NBA 5회 우승",
        "original": "Everything negative — pressure, challenges — is all an "
                    "opportunity for me to rise.",
        "ko": "모든 부정적인 것, 압박과 도전은 나를 더 높이 올려줄 기회일 뿐이다.",
        "screen": "모든 부정적인 것, 압박과 도전은 나를 더 높이 올려줄 기회일 뿐이다.",
        "context": "코비가 압박을 대하는 태도를 설명하며 한 말.",
        "themes": ["courage", "pressure", "resilience"],
        "category": "basketball",
        "title": "압박은 나를 올려줄 기회일 뿐",
        "linger": "무게가 나를 들어 올린다",
        "keywords": ["압박", "멘탈", "반등"],
    },
    {
        "id": "kobe-work",
        "author": "코비 브라이언트", "author_en": "Kobe Bryant",
        "role": "농구 · NBA 5회 우승",
        "original": "Great things come from hard work and perseverance. No excuses.",
        "ko": "위대한 일은 노력과 끈기에서 나온다. 변명은 없다.",
        "screen": "위대한 일은 노력과 끈기에서 나온다. 변명은 없다.",
        "context": "코비가 '맘바 멘탈리티'를 설명할 때 자주 쓴 문장.",
        "themes": ["effort", "discipline", "perseverance"],
        "category": "basketball",
        "title": "위대한 일은 노력과 끈기에서",
        "linger": "변명 없는 하루가 쌓인다",
        "keywords": ["노력", "끈기", "훈련"],
    },
    {
        "id": "kobe-inspire",
        "author": "코비 브라이언트", "author_en": "Kobe Bryant",
        "role": "농구 · NBA 5회 우승",
        "original": "The most important thing is to try and inspire people so that "
                    "they can be great in whatever they want to do.",
        "ko": "가장 중요한 것은 노력하고, 사람들이 무엇을 하든 위대해질 수 있도록 "
              "영감을 주는 것이다.",
        "screen": "사람들이 무엇을 하든 위대해질 수 있도록 영감을 주는 것이다.",
        "context": "은퇴를 앞둔 코비가 남긴 말.",
        "themes": ["dream", "leadership", "growth"],
        "category": "basketball",
        "title": "누군가를 위대하게 만드는 일",
        "linger": "먼저 걸어간 사람의 몫",
        "keywords": ["영감", "리더십", "성장"],
    },
    {
        "id": "ali-suffer",
        "author": "무하마드 알리", "author_en": "Muhammad Ali",
        "role": "복싱 · 헤비급 세계 챔피언",
        "original": "I hated every minute of training, but I said, 'Don't quit. "
                    "Suffer now and live the rest of your life as a champion.'",
        "ko": "훈련의 매 순간이 싫었다. 하지만 나는 말했다. 그만두지 마. 지금 고통을 "
              "견디고, 남은 인생을 챔피언으로 살아.",
        "screen": "그만두지 마. 지금 고통을 견디고, 남은 인생을 챔피언으로 살아.",
        "context": "알리가 훈련을 견디며 스스로에게 한 말.",
        "themes": ["endurance", "effort", "perseverance"],
        "category": "boxing",
        "title": "지금 견디고, 챔피언으로 살아라",
        "linger": "오늘의 땀이 남은 인생을 바꾼다",
        "keywords": ["인내", "훈련", "챔피언"],
    },
    {
        "id": "ali-pebble",
        "author": "무하마드 알리", "author_en": "Muhammad Ali",
        "role": "복싱 · 헤비급 세계 챔피언",
        "original": "It isn't the mountains ahead to climb that wear you out; "
                    "it's the pebble in your shoe.",
        "ko": "너를 지치게 하는 것은 눈앞의 큰 산이 아니라, 신발 속의 작은 돌멩이다.",
        "screen": "너를 지치게 하는 것은 눈앞의 큰 산이 아니라, 신발 속의 작은 돌멩이다.",
        "context": "알리가 어려움의 정체를 짚으며 남긴 말.",
        "themes": ["focus", "patience", "habit"],
        "category": "boxing",
        "title": "신발 속 작은 돌멩이",
        "linger": "큰 산보다 작은 돌이 먼저다",
        "keywords": ["집중", "습관", "디테일"],
    },
    {
        "id": "ali-service",
        "author": "무하마드 알리", "author_en": "Muhammad Ali",
        "role": "복싱 · 헤비급 세계 챔피언",
        "original": "Service to others is the rent you pay for your room here on earth.",
        "ko": "남을 돕는 일은 이 땅에서 살아가는 방세다.",
        "screen": "남을 돕는 일은 이 땅에서 살아가는 방세다.",
        "context": "알리가 은퇴 뒤 사회 활동에서 자주 인용한 말.",
        "themes": ["humility", "teamwork", "purpose"],
        "category": "boxing",
        "title": "이 땅에서 살아가는 방세",
        "linger": "혼자 잘해서는 못 사는 하루",
        "keywords": ["나눔", "겸손", "태도"],
    },
    {
        "id": "serena-recover",
        "author": "세레나 윌리엄스", "author_en": "Serena Williams",
        "role": "테니스 · 그랜드슬램 23회 우승",
        "original": "I really think a champion is defined not by their wins but by "
                    "how they can recover when they fall.",
        "ko": "챔피언은 이긴 횟수가 아니라, 넘어진 뒤 어떻게 다시 일어서는지로 결정된다.",
        "screen": "챔피언은 이긴 횟수가 아니라, 넘어진 뒤 어떻게 다시 일어서는지로 결정된다.",
        "context": "세레나가 패배 뒤의 재기에 대해 한 말.",
        "themes": ["resilience", "failure", "perseverance"],
        "category": "tennis",
        "title": "넘어진 뒤에 결정된다",
        "linger": "일어서는 방식이 실력이다",
        "keywords": ["재기", "회복", "끈기"],
    },
    {
        "id": "bruce-lee-kick",
        "author": "이소룡", "author_en": "Bruce Lee",
        "role": "무술 · 배우",
        "original": "I fear not the man who has practiced 10,000 kicks once, but I "
                    "fear the man who has practiced one kick 10,000 times.",
        "ko": "1만 가지 발차기를 한 번씩 연습한 사람이 두렵지 않다. 한 가지 발차기를 "
              "1만 번 연습한 사람이 두렵다.",
        "screen": "1만 가지 발차기를 한 번씩 연습한 사람이 두렵지 않다. "
                  "한 가지 발차기를 1만 번 연습한 사람이 두렵다.",
        "context": "이소룡이 반복의 힘을 설명하며 남긴 말.",
        "themes": ["discipline", "repetition", "effort"],
        "category": "martial",
        "title": "한 동작을 1만 번",
        "linger": "넓이보다 깊이",
        "keywords": ["반복", "기본기", "깊이"],
    },
    {
        "id": "bruce-lee-endure",
        "author": "이소룡", "author_en": "Bruce Lee",
        "role": "무술 · 배우",
        "original": "Don't pray for an easy life; pray for the strength to endure a "
                    "difficult one.",
        "ko": "편안한 삶을 빌지 마라. 어려운 삶을 견딜 힘을 빌어라.",
        "screen": "편안한 삶을 빌지 마라. 어려운 삶을 견딜 힘을 빌어라.",
        "context": "이소룡이 남긴 말로 전해지는 문장.",
        "themes": ["endurance", "resilience", "courage"],
        "category": "martial",
        "title": "견딜 힘을 빌어라",
        "linger": "편한 길 대신 단단한 마음",
        "keywords": ["인내", "마음", "태도"],
    },
    {
        "id": "seneca-difficult",
        "author": "세네카", "author_en": "Seneca",
        "role": "로마 철학자 · 스토아",
        "original": "It is not because things are difficult that we do not dare; "
                    "it is because we do not dare that they are difficult.",
        "ko": "일이 어려워서 우리가 시작하지 못하는 것이 아니다. 시작하지 않아서 "
              "그 일이 어려워지는 것이다.",
        "screen": "일이 어려워서 우리가 시작하지 못하는 것이 아니다. 시작하지 않아서 "
                  "그 일이 어려워지는 것이다.",
        "context": "세네카가 루킬리우스에게 보낸 편지 104번.",
        "themes": ["courage", "action", "fear"],
        "category": "philosophy",
        "title": "시작하지 않아서 어려워진다",
        "linger": "어려움은 시작 전에 자란다",
        "keywords": ["시작", "용기", "도전"],
    },
    {
        "id": "seneca-time",
        "author": "세네카", "author_en": "Seneca",
        "role": "로마 철학자 · 스토아",
        "original": "It is not that we have a short time to live, but that we waste "
                    "a lot of it.",
        "ko": "삶이 짧은 것이 아니라, 우리가 그것을 많이 흘려보내는 것이다.",
        "screen": "삶이 짧은 것이 아니라, 우리가 그것을 많이 흘려보내는 것이다.",
        "context": "세네카 『삶의 짧음에 대하여』.",
        "themes": ["time", "focus", "habit"],
        "category": "philosophy",
        "title": "삶이 짧은 게 아니라 흘려보낸다",
        "linger": "오늘은 아직 남아 있다",
        "keywords": ["시간", "오늘", "집중"],
    },
    {
        "id": "aurelius-mind",
        "author": "마르쿠스 아우렐리우스", "author_en": "Marcus Aurelius",
        "role": "로마 황제 · 『명상록』",
        "original": "You have power over your mind — not outside events. Realize "
                    "this, and you will find strength.",
        "ko": "당신은 마음은 다스릴 수 있다. 바깥의 일은 그렇지 않다. 이것을 알면 "
              "힘이 생긴다.",
        "screen": "당신은 마음은 다스릴 수 있다. 바깥의 일은 그렇지 않다. "
                  "이것을 알면 힘이 생긴다.",
        "context": "마르쿠스 아우렐리우스 『명상록』.",
        "themes": ["focus", "resilience", "mind"],
        "category": "philosophy",
        "title": "마음은 다스릴 수 있다",
        "linger": "바깥이 아니라 안을 본다",
        "keywords": ["마음", "멘탈", "집중"],
    },
    {
        "id": "epictetus-react",
        "author": "에픽테토스", "author_en": "Epictetus",
        "role": "그리스 철학자 · 스토아",
        "original": "It's not what happens to you, but how you react to it that matters.",
        "ko": "중요한 것은 무슨 일이 일어났느냐가 아니라, 그 일에 어떻게 반응하느냐다.",
        "screen": "중요한 것은 무슨 일이 일어났느냐가 아니라, 그 일에 어떻게 반응하느냐다.",
        "context": "에픽테토스의 가르침을 옮긴 문장.",
        "themes": ["mind", "resilience", "focus"],
        "category": "philosophy",
        "title": "반응이 결과를 바꾼다",
        "linger": "상황보다 반응을 고른다",
        "keywords": ["반응", "마음", "태도"],
    },
    {
        "id": "messi-sacrifice",
        "author": "리오넬 메시", "author_en": "Lionel Messi",
        "role": "축구 · 발롱도르 8회",
        "original": "You have to fight to reach your dream. You have to sacrifice and "
                    "work hard for it.",
        "ko": "꿈에 닿으려면 싸워야 한다. 그것을 위해 희생하고 치열하게 노력해야 한다.",
        "screen": "꿈에 닿으려면 싸워야 한다. 그것을 위해 희생하고 치열하게 노력해야 한다.",
        "context": "메시가 어린 시절을 돌아보며 한 말.",
        "themes": ["dream", "effort", "sacrifice"],
        "category": "soccer",
        "title": "꿈에 닿으려면 싸워야 한다",
        "linger": "꿈에는 값이 있다",
        "keywords": ["꿈", "노력", "희생"],
    },
    {
        "id": "senna-gap",
        "author": "아이르통 세나", "author_en": "Ayrton Senna",
        "role": "포뮬러 원 · 세계 챔피언 3회",
        "original": "If you no longer go for a gap that exists, you're no longer a "
                    "racing driver.",
        "ko": "존재하는 틈으로 더 이상 달려들지 않는다면, 그 사람은 더 이상 레이서가 아니다.",
        "screen": "존재하는 틈으로 더 이상 달려들지 않는다면, 그 사람은 더 이상 레이서가 아니다.",
        "context": "세나가 1990년대 인터뷰에서 한 말.",
        "themes": ["courage", "risk", "action"],
        "category": "motorsport",
        "title": "틈으로 달려들지 않으면 레이서가 아니다",
        "linger": "기회는 비집고 들어갈 때 열린다",
        "keywords": ["용기", "과감함", "기회"],
    },
    {
        "id": "owens-dreams",
        "author": "제시 오언스", "author_en": "Jesse Owens",
        "role": "육상 · 1936년 올림픽 금메달 4개",
        "original": "We all have dreams. But in order to make dreams come into reality, "
                    "it takes an awful lot of determination, dedication, "
                    "self-discipline, and effort.",
        "ko": "누구나 꿈이 있다. 하지만 꿈을 현실로 만들려면 엄청난 결심과 헌신, "
              "자기 절제와 노력이 필요하다.",
        "screen": "누구나 꿈이 있다. 하지만 꿈을 현실로 만들려면 엄청난 결심과 헌신, "
                  "자기 절제와 노력이 필요하다.",
        "context": "오언스가 꿈과 노력에 대해 남긴 말.",
        "themes": ["discipline", "dream", "effort"],
        "category": "track",
        "title": "꿈을 현실로 만드는 네 가지",
        "linger": "결심은 매일의 형태로 남는다",
        "keywords": ["결심", "절제", "꾸준함"],
    },
    {
        "id": "bannister-pain",
        "author": "로저 배니스터", "author_en": "Roger Bannister",
        "role": "육상 · 1마일 4분 벽을 처음 깬 선수",
        "original": "The man who can drive himself further once the effort gets "
                    "painful is the man who will win.",
        "ko": "힘겨워진 뒤에도 스스로를 더 밀어붙이는 사람이 결국 이긴다.",
        "screen": "힘겨워진 뒤에도 스스로를 더 밀어붙이는 사람이 결국 이긴다.",
        "context": "배니스터가 4분의 벽을 깬 뒤 한 말.",
        "themes": ["endurance", "effort", "resilience"],
        "category": "running",
        "title": "힘겨워진 뒤에 한 걸음 더",
        "linger": "고통 다음에 순서가 바뀐다",
        "keywords": ["인내", "러닝", "한계"],
    },
    {
        "id": "zatopek-marathon",
        "author": "에밀 자토펙", "author_en": "Emil Zátopek",
        "role": "육상 · 올림픽 금메달 4개",
        "original": "If you want to run, run a mile. If you want to experience a "
                    "different life, run a marathon.",
        "ko": "달리고 싶다면 1마일을 뛰어라. 다른 삶을 겪고 싶다면 마라톤을 뛰어라.",
        "screen": "달리고 싶다면 1마일을 뛰어라. 다른 삶을 겪고 싶다면 마라톤을 뛰어라.",
        "context": "자토펙이 마라톤의 의미를 설명하며 한 말.",
        "themes": ["endurance", "journey", "running"],
        "category": "running",
        "title": "다른 삶을 겪고 싶다면 마라톤",
        "linger": "긴 길이 사람을 바꾼다",
        "keywords": ["마라톤", "러닝", "지구력"],
    },
    {
        "id": "pele-success",
        "author": "펠레", "author_en": "Pelé",
        "role": "축구 · 월드컵 3회 우승",
        "original": "Success is no accident. It is hard work, perseverance, learning, "
                    "studying, sacrifice and most of all, love of what you are doing "
                    "or learning to do.",
        "ko": "성공은 우연이 아니다. 노력과 끈기, 배움과 공부, 희생, 그리고 무엇보다 "
              "자신이 하는 일에 대한 사랑이다.",
        "screen": "성공은 우연이 아니다. 노력과 끈기, 배움과 공부, 희생, 그리고 무엇보다 "
                  "자신이 하는 일에 대한 사랑이다.",
        "context": "펠레가 성공의 조건을 정리해 남긴 말.",
        "themes": ["effort", "love", "perseverance"],
        "category": "soccer",
        "title": "성공은 우연이 아니다",
        "linger": "사랑하는 일은 오래 간다",
        "keywords": ["노력", "사랑", "꾸준함"],
    },
    {
        "id": "mandela-impossible",
        "author": "넬슨 만델라", "author_en": "Nelson Mandela",
        "role": "남아프리카공화국 대통령",
        "original": "It always seems impossible until it's done.",
        "ko": "무슨 일이든 해내고 나면, 그 전까지는 늘 불가능해 보인다.",
        "screen": "무슨 일이든 해내고 나면, 그 전까지는 늘 불가능해 보인다.",
        "context": "만델라가 여러 연설에서 되풀이한 문장.",
        "themes": ["perseverance", "limits", "courage"],
        "category": "leadership",
        "title": "해내기 전까지는 불가능해 보인다",
        "linger": "끝나고 나면 아무 일도 아니다",
        "keywords": ["불가능", "끈기", "도전"],
    },
    {
        "id": "wooden-success",
        "author": "존 우든", "author_en": "John Wooden",
        "role": "농구 감독 · NCAA 10회 우승",
        "original": "Success is peace of mind which is a direct result of "
                    "self-satisfaction in knowing you did your best to become the "
                    "best you are capable of becoming.",
        "ko": "성공은 남보다 나은 것이 아니다. 자신이 할 수 있는 최선을 다했다는 자각에서 "
              "오는 마음의 평화다.",
        "screen": "성공은 남보다 나은 것이 아니다. 자신이 할 수 있는 최선을 다했다는 "
                  "자각에서 오는 마음의 평화다.",
        "context": "우든 감독이 직접 정의한 '성공'의 뜻.",
        "themes": ["growth", "effort", "mind"],
        "category": "basketball",
        "title": "성공은 최선을 다했다는 자각",
        "linger": "비교 대신 최선",
        "keywords": ["성공", "최선", "평화"],
    },
    {
        "id": "son-talent",
        "author": "손흥민", "author_en": "Son Heung-min",
        "role": "축구 · 토트넘 통산 100골",
        "original": "",
        "ko": "프로가 되는 것은 재능 이상의 것이 필요하다는 것을 알고 있다. "
              "호날두는 지금도 자신이 가진 재능 이상의 노력을 하고 있다.",
        "screen": "프로가 되는 것은 재능 이상의 것이 필요하다는 것을 알고 있다. "
                  "호날두는 지금도 자신이 가진 재능 이상의 노력을 하고 있다.",
        "context": "가디언 단독 인터뷰(2019)에서 호날두를 보며 한 말.",
        "themes": ["effort", "discipline", "growth"],
        "category": "soccer",
        "title": "재능 이상의 것이 필요하다",
        "linger": "재능 다음에 오는 것",
        "keywords": ["노력", "재능", "프로"],
    },
    {
        "id": "phelps-limit",
        "author": "마이클 펠프스", "author_en": "Michael Phelps",
        "role": "수영 · 올림픽 금메달 23개",
        "original": "You can't put a limit on anything. The more you dream, the "
                    "farther you get.",
        "ko": "무엇에도 한계를 정할 수 없다. 더 크게 꿈꿀수록 더 멀리 간다.",
        "screen": "무엇에도 한계를 정할 수 없다. 더 크게 꿈꿀수록 더 멀리 간다.",
        "context": "펠프스가 올림픽을 앞두고 한 말.",
        "themes": ["dream", "limits", "courage"],
        "category": "swimming",
        "title": "더 크게 꿈꿀수록 더 멀리",
        "linger": "한계선은 내가 긋는다",
        "keywords": ["꿈", "한계", "도전"],
    },
]

# 명언의 종목에 맞춰 기·승·전·결 네 컷의 사진 검색어를 고른다.
# 스톡 검색이 실제로 찾아내도록 2~3단어로 짧고 구체적으로 둔다.
ACT_QUERIES = {
    "basketball": ("basketball arena", "basketball training",
                   "basketball game dunk", "basketball court night"),
    "boxing": ("boxing gym", "boxer training",
               "boxing match ring", "boxing ring night"),
    "running": ("running track dawn", "runner training",
                "runner finish line", "running track night"),
    "track": ("athletics track", "sprinter start",
              "sprint race finish", "stadium night"),
    "tennis": ("tennis court", "tennis training",
               "tennis serve", "tennis court night"),
    "soccer": ("soccer stadium", "soccer training",
               "soccer match goal", "soccer stadium night"),
    "swimming": ("swimming pool", "swimmer training",
                 "swimming race dive", "swimming pool night"),
    "martial": ("martial arts dojo", "martial arts training",
                "martial arts kick", "dojo window"),
    "motorsport": ("race track", "race garage",
                   "race car corner", "race track night"),
    "philosophy": ("mountain ridge dawn", "stairs training",
                   "summit sunrise", "empty road dusk"),
    "leadership": ("stadium empty", "team huddle",
                   "athletes victory", "stadium tunnel"),
}
ACT_FALLBACK_QUERIES = ("stadium dawn empty", "athlete training",
                        "athlete competition", "stadium night")

# 블로그 글 제목·본문에 이 말이 있으면 그 결의 명언을 먼저 고른다.
THEME_KEYWORDS = {
    "failure": ("실패", "실수", "넘어", "좌절", "fail", "mistake"),
    "perseverance": ("꾸준", "계속", "포기", "버티", "persist", "consistent"),
    "effort": ("노력", "훈련", "연습", "땀", "effort", "train", "practice"),
    "endurance": ("지구력", "마라톤", "러닝", "달리", "오래", "endurance", "run"),
    "running": ("러닝", "달리기", "조깅", "뛰", "running", "jog"),
    "journey": ("여정", "긴 길", "과정", "journey"),
    "discipline": ("습관", "루틴", "규칙", "절제", "discipline", "routine", "habit"),
    "courage": ("두려", "용기", "겁", "도전", "fear", "courage", "challenge"),
    "fear": ("무서", "두려움", "겁이", "fear"),
    "focus": ("집중", "focus", "attention"),
    "mind": ("멘탈", "마음", "스트레스", "불안", "mind", "stress"),
    "dream": ("꿈", "목표", "goal", "dream"),
    "resilience": ("회복", "재활", "통증", "아프", "부상", "recover", "injury", "pain"),
    "habit": ("자세", "정렬", "posture", "alignment"),
    "growth": ("성장", "근육", "근력", "strength", "muscle", "growth"),
    "teamwork": ("팀", "함께", "team", "together"),
    "time": ("시간", "아침", "루틴", "morning", "time"),
    "sacrifice": ("희생", "식단", "다이어트", "diet", "sacrifice"),
    "love": ("즐기", "재미", "좋아", "fun", "love", "enjoy"),
    "limits": ("한계", "한 번 더", "limit"),
    "action": ("시작", "행동", "실행", "start", "action"),
    "pressure": ("압박", "시합", "경기", "pressure", "game"),
    "risk": ("위험", "모험", "risk"),
    "humility": ("겸손", "배움", "humility"),
    "purpose": ("목적", "의미", "purpose", "meaning"),
    "leadership": ("리더", "지도", "leader", "coach"),
    "patience": ("기다", "천천히", "patience"),
    "repetition": ("반복", "기본", "repeat", "basics"),
}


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


def _looks_synthetic(*hints):
    """AI 생성 그림·표지·로고는 실사 사진이 아니므로 걸러 낸다."""
    text = " ".join(str(hint or "") for hint in hints).lower()
    banned = ("midjourney", "stable diffusion", "dall-e", "dalle", "craiyon",
              "ai generated", "ai-generated", "generated by ai", "text-to-image",
              "book cover", "novel cover", "poster", "logo", "illustration",
              "drawing", "painting", "caricature", "clip art", "clipart")
    return any(word in text for word in banned)


def _openverse_portrait(query, count, timeout=25):
    """키 없이 쓸 수 있는 Openverse(CC0·BY·BY-SA) 실사 사진. 세로 사진만 받는다."""
    try:
        response = requests.get(
            "https://api.openverse.org/v1/images/",
            params={"q": str(query or "").strip(), "page_size": max(count * 2, 6),
                    "license": "cc0,by,by-sa", "aspect_ratio": "tall",
                    "size": "large", "mature": "false"},
            headers=UA, timeout=timeout,
        )
        if response.status_code != 200:
            return []
        found = []
        for item in response.json().get("results", []) or []:
            width, height = item.get("width") or 0, item.get("height") or 0
            if width < 640 or height <= width:
                continue
            title = item.get("title") or ""
            creator = item.get("creator") or ""
            licence = (item.get("license") or "").upper()
            version = item.get("license_version") or ""
            if _looks_synthetic(title, creator, " ".join(
                    tag.get("name", "") for tag in item.get("tags") or [])):
                continue
            credit = stock_credit("Openverse", creator)
            if licence:
                credit += (" (CC %s %s)" % (licence, version)) if version else " (CC %s)" % licence
            found.append({
                "url": item.get("url"),
                "credit": credit,
                "alt": title or query,
                "tags": " ".join(tag.get("name", "") for tag in item.get("tags") or []),
                "fit": "cover",
            })
        return found[:count]
    except Exception as exc:
        print("[Openverse] " + _short_error(exc))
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
        if _looks_synthetic(page.get("title", ""), meta.get("Artist", {}).get("value", "")):
            continue
        width, height = info.get("width", 0), info.get("height", 0)
        if min(width, height) < 700 or width * height < 1000000:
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
            "tags": re.sub(r"<[^>]+>", " ", meta.get("Categories", {}).get("value", ""))[:400],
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
    images = _openverse_portrait(query, count, timeout=max(timeout + 10, 25))
    if images:
        print("[Stock] Openverse '%s' %d장" % (query, len(images)))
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


def pick_photos(queries, count=4, timeout=25):
    """검색어 순서대로 사진 한 장씩(최대 count장). 같은 사진은 두 번 쓰지 않는다."""
    queries = [str(query or "").strip() for query in (queries or []) if str(query or "").strip()]
    picked, used = [], set()
    for query in queries:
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


def image_matches_query(image, query):
    """사진의 제목·궤테고리가 검색어와 실제로 맞물리는지 본다.

    키 없는 경로(Openverse·Commons)는 검색어와 무관한 사진(가령 '기찻길', '무지개')을
    섞어 돌려주기 때문에, 검색어의 핵심 단어가 하나도 안 나오면 버린다.
    """
    words = [word for word in re.split(r"\W+", str(query or "").lower())
             if len(word) >= 4 and word not in STOCK_QUERY_STOPWORDS]
    if not words:
        return True
    haystack = (str(image.get("alt") or "") + " " + str(image.get("tags") or "")).lower()
    return any(word in haystack for word in words)


def prepare_act_photos(script, timeout=25, queries=None):
    """기·승·전·결 네 컷에 쓸 사진을 컷 순서대로 고른다(못 찾은 컷은 None)."""
    plan = list(queries or script.get("act_queries") or [])
    plan = [str(query or "").strip() for query in plan][:len(ACTS)]
    while len(plan) < len(ACTS):
        plan.append(ACT_FALLBACK_QUERIES[len(plan)])
    photos, used = [], set()
    for index, query in enumerate(plan):
        image = None
        for candidate in stock_query_chain(query) + stock_query_chain(
                ACT_FALLBACK_QUERIES[index]):
            images = search_stock_photos(candidate, 4, timeout=timeout)
            fresh = [item for item in images
                     if item.get("url") and item["url"] not in used]
            related = [item for item in fresh if image_matches_query(item, candidate)]
            if related:
                image = related[0]
            elif fresh:
                image = fresh[0]
            if image:
                used.add(image["url"])
                break
        photos.append(image)
    found = sum(1 for photo in photos if photo)
    print("[Photo] %d/%d컷 사진: %s" % (
        found, len(ACTS),
        ", ".join((photo or {}).get("credit", "-") for photo in photos)))
    return photos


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


def wrap_lines(text, max_chars=MAX_LINE_CHARS):
    """문장 단위로 끊고, 문장 안에서는 줄 길이를 고르게 맞춰 나눈다.

    "그래서 내가 성공한 / 것이다." 처럼 꼬리를 잘라먹지 않도록, 줄 수를 먼저 정하고
    (글자수 / 최대길이) 각 줄이 같은 폭이 되도록 단어 경계에서 나눈다.
    """
    lines = []
    for sentence in split_sentences(text):
        words = sentence.split()
        if not words:
            continue
        # "이·그·한" 같은 한 글자 관형어가 다음 단어와 떨어지지 않게 묶는다.
        units = []
        for word in words:
            if len(word) == 1 and units:
                units[-1] = units[-1] + " " + word
            else:
                units.append(word)
        joined = " ".join(units)
        count = max(1, -(-len(joined) // max_chars))
        target = len(joined) / count
        current, made = [], 0
        for unit in units:
            candidate = " ".join(current + [unit])
            need_more = made < count - 1
            if current and (len(candidate) > max_chars
                            or (need_more and len(candidate) > target)):
                lines.append(" ".join(current))
                current = [unit]
                made += 1
            else:
                current.append(unit)
        if current:
            lines.append(" ".join(current))
    return lines


def split_display(screen, max_chars=MAX_LINE_CHARS, max_lines=MAX_PART_LINES):
    """화면 문구 → (승 컷 줄들, 전 컷 줄들).

    먼저 문장 경계에서 반으로 가른다(문장이 여러 개고, 양쪽이 각 3줄 안에 들어갈 때).
    한 문장짜리이거나 한쪽이 너무 길면, 줄을 같은 폭으로 나눠 절반씩 싣는다.
    줄이 너무 많으면 앞부분만 쓰고 말줄임표를 붙인다(발취임을 밝힌다).
    """
    sentences = split_sentences(screen)
    if len(sentences) >= 2:
        best = min(range(1, len(sentences)),
                   key=lambda k: abs(len(" ".join(sentences[:k]))
                                    - len(" ".join(sentences[k:]))))
        first = wrap_lines(" ".join(sentences[:best]), max_chars)
        second = wrap_lines(" ".join(sentences[best:]), max_chars)
        if first and second and len(first) <= max_lines and len(second) <= max_lines:
            return first, second
    # 한 문장이면 쉼표에서 한 번 끊어 본다("삶이 짧은 것이 아니라, / 우리가 ...").
    text = _normalize_space(screen)
    commas = [index for index, char in enumerate(text) if char in ",、"]
    commas = [index for index in commas
              if index >= 6 and len(text) - index >= 8]
    if commas:
        middle = len(text) / 2
        cut = min(commas, key=lambda index: abs(index - middle))
        first = wrap_lines(text[:cut + 1], max_chars)
        second = wrap_lines(text[cut + 1:], max_chars)
        if first and second and len(first) <= max_lines and len(second) <= max_lines:
            return first, second
    lines = wrap_lines(screen, max_chars)
    if len(lines) > max_lines * 2:
        lines = lines[:max_lines * 2]
        lines[-1] = lines[-1].rstrip(".,") + "…"
    if len(lines) < 2:
        return lines, []
    cut = (len(lines) + 1) // 2
    return lines[:cut], lines[cut:]


def post_themes(post):
    """블로그 글 제목·본문에서 명언 주제(결)를 뽑는다."""
    if not post:
        return set()
    haystack = (_normalize_space(post.get("title", "")) + " "
                + _normalize_space(post_text(post, limit=2000))).lower()
    return {theme for theme, words in THEME_KEYWORDS.items()
            if any(word.lower() in haystack for word in words)}


def quote_for(day=None, post=None, recent=()):
    """그날 쓸 명언 하나. 날짜로 회전하고, 최근에 쓴 것과 글 주제에 맞춰 고른다."""
    day = day or datetime.date.today()
    recent = {str(item) for item in (recent or []) if item}
    total = len(QUOTES)
    start = day.toordinal() % total
    themes = post_themes(post)
    best, best_score = None, -1
    for offset in range(min(QUOTE_ROTATION_WINDOW, total)):
        quote = QUOTES[(start + offset) % total]
        if quote["id"] in recent:
            continue
        score = len(themes & set(quote.get("themes") or ()))
        if score > best_score:
            best, best_score = quote, score
    if best is None:      # 최근 것만 남았다면 회전 순서대로 하나
        for offset in range(total):
            quote = QUOTES[(start + offset) % total]
            if quote["id"] not in recent:
                return quote
        return QUOTES[start]
    return best


def quote_tags(quote, limit=6):
    tags = []
    for tag in list(quote.get("keywords") or []) + [
            "운동명언", "동기부여", "유엠스포츠"]:
        tag = re.sub(r"\s+", "", str(tag or "").replace("#", ""))
        if tag and tag not in tags:
            tags.append(tag)
    return tags[:limit]


def quote_script(quote):
    """명언 항목 → 렌더링용 스크립트 dict."""
    screen = quote.get("screen") or quote.get("ko") or ""
    part1, part2 = split_display(screen)
    category = quote.get("category") or ""
    act_queries = quote.get("act_queries") or ACT_QUERIES.get(category) or ACT_FALLBACK_QUERIES
    return {
        "id": quote.get("id", ""),
        "quote": quote.get("ko", ""),
        "screen": screen,
        "quote_lines": list(part1) + list(part2),
        "part1_lines": list(part1),
        "part2_lines": list(part2),
        "author": quote.get("author", ""),
        "author_en": quote.get("author_en", ""),
        "role": quote.get("role", ""),
        "original": quote.get("original", ""),
        "context": quote.get("context", ""),
        "title": quote.get("title") or _normalize_space(screen),
        "linger": quote.get("linger", ""),
        "keywords": list(quote.get("keywords") or []),
        "themes": list(quote.get("themes") or []),
        "category": category,
        "tags": quote_tags(quote),
        "act_queries": list(act_queries),
        "photo_queries": list(act_queries),
    }


def find_quote(quote_id):
    for quote in QUOTES:
        if quote["id"] == quote_id:
            return quote
    raise SystemExit("알 수 없는 명언 id: " + str(quote_id))


def load_script(path):
    """--script JSON: 직접 만든 문구. 명언 풀과 같은 모양이면 그대로 쓴다."""
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("script must be a JSON object: " + path)
    screen = data.get("screen") or data.get("quote") or ""
    lines = data.get("quote_lines") or data.get("sentences")
    if not lines and not screen:
        raise ValueError("script has no quote: " + path)
    if lines and not screen:
        screen = " ".join(str(line) for line in lines)
    part1 = data.get("part1_lines")
    part2 = data.get("part2_lines")
    if not isinstance(part1, list) or not isinstance(part2, list):
        part1, part2 = split_display(screen)
    data["screen"] = _normalize_space(screen)
    data["part1_lines"] = [str(line).strip() for line in part1 if str(line).strip()]
    data["part2_lines"] = [str(line).strip() for line in part2 if str(line).strip()]
    data["quote_lines"] = data["part1_lines"] + data["part2_lines"]
    data.setdefault("quote", data["screen"])
    data.setdefault("title", data["screen"])
    data.setdefault("tags", [])
    data.setdefault("keywords", [])
    data.setdefault("act_queries", list(ACT_FALLBACK_QUERIES))
    data.setdefault("photo_queries", data["act_queries"])
    for key in ("author", "author_en", "role", "original", "context", "linger"):
        data.setdefault(key, "")
    if not data.get("author"):
        data["author"] = ""
    return data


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

    quote = _normalize_space(script.get("quote") or script.get("screen") or "")
    if quote:
        text = "“" + quote + "”"
        who = attribution(script)
        if who:
            text += "\n— " + who
        blocks.append(text)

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
# Typography (rendered with PIL from the shipped Pretendard ExtraBold)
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
    """화면 글꼴 파일. 저장소 assets/fonts/Pretendard-ExtraBold.otf 를 먼저 쓴다."""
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


def render_overlay(layer, out_path, width=WIDTH, height=HEIGHT):
    """자막 한 장(투명 PNG). layer = lines · eyebrow · sub · brand · center · 크기 범위.

    저장소에 동봉한 Pretendard ExtraBold로 그리므로 로컬과 GitHub Actions가 같은
    글자를 쓰고, 그림자는 PIL 가우시안 블러로 부드럽게 깐다.
    """
    from PIL import Image, ImageDraw, ImageFilter

    lines = [str(line).strip() for line in layer.get("lines") or [] if str(line).strip()]
    eyebrow = str(layer.get("eyebrow") or "").strip()
    sub = str(layer.get("sub") or "").strip()
    brand = str(layer.get("brand") or "").strip()
    if not (lines or eyebrow):
        raise ValueError("자막이 비어 있습니다")

    center = float(layer.get("center", QUOTE_CENTER_Y))
    max_size = int(layer.get("max_size", MAX_FONT_SIZE))
    min_size = int(layer.get("min_size", MIN_FONT_SIZE))
    measure = lambda text, size: _load_font(size).getlength(text)  # noqa: E731
    size = fit_font_size(lines or [eyebrow], width=width - 140,
                         minimum=min_size, maximum=max_size, measure=measure)
    font = _load_font(size)
    tracking = -round(size * 0.012, 2)      # 큰 글씨는 살짝 조여야 단단해 보인다
    leading = int(round(size * 1.42))

    rows = []      # (text, font, color, tracking, gap_before, row_height)
    if eyebrow:
        rows.append((eyebrow.upper(), _load_font(EYEBROW_SIZE),
                     (255, 255, 255, 205), 7.0, 0, EYEBROW_SIZE))
    for index, line in enumerate(lines):
        gap = (26 if eyebrow else 0) if index == 0 else leading - size
        rows.append((line, font, (255, 255, 255, 255), tracking, gap, size))
    if sub:
        rows.append((sub, _load_font(SUB_SIZE), (238, 238, 238, 225), 1.6, 26, SUB_SIZE))
    if brand:
        rows.append((brand, _load_font(BRAND_SIZE), (255, 255, 255, 180), 5.0,
                     34 if (lines or sub) else 0, BRAND_SIZE))

    total = sum(row[5] + row[4] for row in rows)
    cursor = height * center - total / 2

    layer_image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    shadow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer_image)
    shadow_draw = ImageDraw.Draw(shadow)
    for text, row_font, color, row_tracking, gap, row_height in rows:
        cursor += gap
        baseline = cursor + row_height / 2
        # 자간은 한 글자씩 그려서 넣는다(픽셀 단위로 동일하게 재현된다).
        _draw_tracked(shadow_draw, width / 2, baseline + 7, text, row_font,
                      (0, 0, 0, 170), row_tracking)
        _draw_tracked(draw, width / 2, baseline, text, row_font, color, row_tracking)
        cursor += row_height

    shadow = shadow.filter(ImageFilter.GaussianBlur(13))
    composed = Image.alpha_composite(shadow, layer_image)
    composed.save(out_path)
    print("      자막 %d줄 · %dpx · %s" % (len(lines), size,
                                          os.path.basename(find_font_file() or "")))
    return out_path


def act_seconds(total=DURATION, weights=ACT_SECONDS):
    """전체 길이를 기·승·전·결 비율로 나눈 각 컷 길이(합이 정확히 total)."""
    ratio = sum(weights)
    values = [round(total * weight / ratio, 3) for weight in weights]
    values[-1] = round(total - sum(values[:-1]), 3)
    return tuple(values)


def act_windows(total=DURATION, weights=ACT_SECONDS):
    """[(시작, 끝), ...] 네 컷의 시간 구간."""
    windows, cursor = [], 0.0
    for length in act_seconds(total, weights):
        windows.append((round(cursor, 3), round(cursor + length, 3)))
        cursor += length
    return windows


def act_layers(script, total=DURATION):
    """기·승·전·결 네 컷의 자막 정의(그릴 내용 + 시간 + 페이드)."""
    windows = act_windows(total)
    part1 = [str(line) for line in script.get("part1_lines") or [] if str(line).strip()]
    part2 = [str(line) for line in script.get("part2_lines") or [] if str(line).strip()]
    author = _normalize_space(script.get("author") or "")
    linger = _normalize_space(script.get("linger") or "")
    specs = [
        {"name": "gi", "lines": [author] if author else [],
         "eyebrow": "SPORTS QUOTE", "sub": _normalize_space(script.get("role") or ""),
         "center": INTRO_CENTER_Y, "max_size": 88, "min_size": 56},
        {"name": "seung", "lines": part1, "center": QUOTE_CENTER_Y},
        {"name": "jeon", "lines": part2 or part1,
         "sub": ("— " + author) if author else "", "center": QUOTE_CENTER_Y},
        {"name": "gyeol", "lines": [linger] if linger else [],
         "brand": BRAND_HANDLE, "center": LINGER_CENTER_Y,
         "max_size": 76, "min_size": 48},
    ]
    layers = []
    for spec, (start, end) in zip(specs, windows):
        fade_in = 0.5 if spec["name"] in ("gi", "gyeol") else 0.4
        fade_out = 0.8 if spec["name"] == "gyeol" else 0.45
        layers.append({
            **spec,
            "start": start,
            "end": end,
            "fade_in_at": round(start + (0.25 if spec["name"] == "gi" else 0.15), 3),
            "fade_in": fade_in,
            "fade_out_at": round(max(start + 0.2, end - fade_out - 0.15), 3),
            "fade_out": fade_out,
        })
    # 그릴 내용이 없는 레이어(작가 이름 없음 등)는 통째로 건너뛴다.
    return [layer for layer in layers
            if layer.get("lines") or layer.get("eyebrow") or layer.get("brand")]


def render_text_layers(script, workdir, total=DURATION):
    """네 컷의 자막을 각각 투명 PNG로 그리고, 파일 경로를 붙여 돌려준다."""
    rendered = []
    for layer in act_layers(script, total):
        path = os.path.join(workdir, "text_%s.png" % layer["name"])
        render_overlay(layer, path)
        rendered.append({**layer, "path": path})
    if not rendered:
        raise ValueError("자막이 비어 있습니다")
    return rendered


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


def clip_durations(seconds, gap=ACT_GAP):
    """크로스페이드로 이을 때 클립마다 필요한 길이(합에서 겹치는 만큼 빠진다)."""
    lengths = list(seconds)
    return [round(length + gap, 3) for length in lengths[:-1]] + [round(lengths[-1], 3)]


def clip_offsets(durations, gap=ACT_GAP):
    """크로스페이드가 겹치는 만큼 앞당긴 클립 시작 시각."""
    offsets, cursor = [], 0.0
    for length in durations:
        offsets.append(round(cursor, 3))
        cursor += length - gap
    return offsets


def render_backdrop(image_path, duration, out_path, gradient=None, zoom=0.07):
    """사진 한 장 → 느린 줌인 + 그라데이션 9:16 클립(오디오 없음)."""
    frames = max(int(round(duration * FPS)), 2)
    if image_path:
        rate = zoom / max(frames, 1)
        graph = (
            "[0:v]scale=2160:3840:force_original_aspect_ratio=increase,"
            "crop=2160:3840,"
            "eq=saturation=0.78:contrast=1.10:brightness=-0.05:gamma=0.95,"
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


def merge_clips(clip_paths, durations, out_path, gap=ACT_GAP):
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


def burn_and_mux(video_path, audio_path, layers, out_path, total=DURATION):
    """영상 + BGM + 네 컷 자막을 한 번에 굽는다(컷마다 알파 페이드 인/아웃).

    자막 PNG는 한 장씩만 디코드해 loop 필터로 늘린다. `-loop 1` 입력은 1080x1920
    RGBA를 네 벌 동시에 돌려 메모리가 터졌으므로(2026-12-08 실측) 쓰지 않는다.
    """
    inputs = ["-i", video_path]
    filters = []
    for index, layer in enumerate(layers):
        inputs += ["-i", layer["path"]]
        filters.append(
            "[%d:v]format=rgba,loop=loop=-1:size=1:start=0,fps=%d,settb=AVTB,"
            "setpts=N/(%d*TB),"
            "fade=t=in:st=%.2f:d=%.2f:alpha=1,"
            "fade=t=out:st=%.2f:d=%.2f:alpha=1[t%d]"
            % (index + 1, FPS, FPS, layer["fade_in_at"], layer["fade_in"],
               layer["fade_out_at"], layer["fade_out"], index))
    previous = "[0:v]"
    for index, layer in enumerate(layers):
        label = "[v%d]" % index
        filters.append("%s[t%d]overlay=0:0:enable='between(t,%.2f,%.2f)':format=auto%s"
                       % (previous, index, layer["start"], layer["end"], label))
        previous = label
    filters.append(previous + "format=yuv420p[v]")
    audio_index = len(layers) + 1
    subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"] + inputs
        + ["-i", audio_path,
           "-filter_complex", ";".join(filters), "-map", "[v]", "-map", "%d:a" % audio_index,
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
           "-pix_fmt", "yuv420p", "-r", str(FPS), "-threads", "2",
           "-c:a", "aac", "-b:a", "192k", "-shortest", "-t", "%.3f" % total,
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


def preview_strip(frames, out_path, columns=None):
    """컷별 대표 프레임을 한 장에 나란히 붙인 미리보기(휴대폰에서 바로 확인용)."""
    from PIL import Image

    frames = [path for path in frames if path and os.path.exists(path)]
    if not frames:
        raise ValueError("미리보기에 넣을 프레임이 없습니다")
    columns = columns or len(frames)
    tile_w, tile_h = WIDTH // 4, HEIGHT // 4
    rows = (len(frames) + columns - 1) // columns
    strip = Image.new("RGB", (tile_w * columns, tile_h * rows), (10, 12, 16))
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


def download(url, out_path, timeout=60):
    response = requests.get(url, headers=UA, timeout=timeout)
    response.raise_for_status()
    with open(out_path, "wb") as handle:
        handle.write(response.content)
    return out_path


# ---------------------------------------------------------------------------
# Upload state (skip a post that already went out, remember used quotes)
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


def read_recent_quote_ids(state_file=None):
    """상태 파일 주석 줄에 남긴 최근 명언 id 목록(최근 것이 앞)."""
    try:
        with open(_state_path(state_file), encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if line.lower().startswith("# recent quotes:"):
                    return [item.strip() for item in
                            line.split(":", 1)[1].split(",") if item.strip()]
    except OSError:
        pass
    return []


def write_last_url(url, state_file=None, quote_id="", history=RECENT_QUOTE_HISTORY):
    """Record `url` (and the quote used) as uploaded; returns the file written."""
    path = _state_path(state_file)
    recent = read_recent_quote_ids(state_file)
    if quote_id:
        recent = [str(quote_id)] + [item for item in recent if item != str(quote_id)]
    recent = recent[:max(int(history), 0)]
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(str(url).strip() + "\n")
        if recent:
            handle.write("# recent quotes: " + ", ".join(recent) + "\n")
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
def render(script, post, out_path, workdir, total=DURATION, bgm=None,
           bgm_volume=DEFAULT_BGM_VOLUME, photos=None, preview=None):
    """명언 하나를 기승전결 22초 세로 영상으로 만든다(나레이션 없음, BGM만)."""
    part1 = script.get("part1_lines") or []
    part2 = script.get("part2_lines") or []
    if not (part1 or part2):
        raise ValueError("화면 문구가 비어 있습니다")

    photos = photos if photos is not None else prepare_act_photos(script)
    script["images"] = [photo for photo in photos if photo]
    seconds = act_seconds(total)
    durations = clip_durations(seconds)
    gradient = None
    try:
        gradient = make_gradient(os.path.join(workdir, "gradient.png"))
    except Exception as exc:
        print("[Render] 그라데이션 생략: " + _short_error(exc))

    print("[1/4] 사진 %d컷 (%.0fs: %s)" % (
        len(photos), total, " / ".join("%s %.0fs" % (act, length)
                                       for act, length in zip(ACTS, seconds))))
    clips = []
    for index, duration in enumerate(durations):
        clip = os.path.join(workdir, "clip_%02d.mp4" % index)
        photo = photos[index] if index < len(photos) else None
        local = None
        if photo:
            local = resolve_local_image(photo.get("url"))
            if local is None and photo.get("url"):
                local = download(photo["url"], os.path.join(workdir, "photo_%02d.jpg" % index))
        render_backdrop(local, duration, clip, gradient=gradient,
                        zoom=ACT_ZOOM[index % len(ACT_ZOOM)])
        clips.append(clip)

    print("[2/4] 크로스페이드 %.1fs" % ACT_GAP if len(clips) > 1 else "[2/4] 배경")
    base = merge_clips(clips, durations, os.path.join(workdir, "base.mp4"))

    print("[3/4] BGM")
    audio = build_music_bed(bgm, os.path.join(workdir, "bed.m4a"),
                            total=total, volume=bgm_volume)
    if bgm:
        print("      BGM %.0f%%: %s" % (bgm_volume * 100, bgm))

    print("[4/4] 자막 4컷")
    layers = render_text_layers(script, workdir, total=total)
    burn_and_mux(base, audio, layers, out_path, total=total)

    if preview:
        frames = []
        for index, (start, end) in enumerate(act_windows(total)):
            frame = os.path.join(workdir, "frame_%02d.png" % index)
            extract_frame(out_path, frame, seconds=start + (end - start) * 0.6)
            frames.append(frame)
        preview_strip(frames, preview)
        print("[Preview] " + preview)
    return out_path


def build_parser():
    parser = argparse.ArgumentParser(description="블로그 글 -> 22초 기승전결 스포츠 명언 릴")
    parser.add_argument("--feed", default=DEFAULT_FEED)
    parser.add_argument("--post-index", type=int, default=0)
    parser.add_argument("--script", help="JSON script file (skip the quote pool)")
    parser.add_argument("--quote-id", help="명언 풀에서 쓸 id (예: jordan-failure)")
    parser.add_argument("--out", help="output mp4 path")
    parser.add_argument("--frame", help="output representative PNG path")
    parser.add_argument("--preview-strip", help="네 컷 대표 프레임을 붙인 미리보기 PNG 경로")
    parser.add_argument("--work-dir", help="scratch directory (kept for inspection)")
    parser.add_argument("--bgm", default=DEFAULT_BGM, help="music bed (no narration)")
    parser.add_argument("--bgm-volume", type=float, default=DEFAULT_BGM_VOLUME,
                        help="BGM level (0.6-1.2)")
    parser.add_argument("--no-bgm", action="store_true", help="render without BGM")
    parser.add_argument("--seconds", type=float, default=DURATION,
                        help="video length in seconds (default 22)")
    parser.add_argument("--dry-run", action="store_true", help="print the quote and stop")
    parser.add_argument("--upload", action="store_true")
    parser.add_argument("--privacy", default="public",
                        choices=["private", "unlisted", "public"])
    parser.add_argument("--state-file", default=DEFAULT_STATE_FILE,
                        help="file remembering the blog post and quotes already used "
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
        if args.quote_id:
            quote = find_quote(args.quote_id)
        else:
            quote = quote_for(post=post, recent=read_recent_quote_ids(args.state_file))
        script = quote_script(quote)
    script.setdefault("post_title", post["title"])
    script.setdefault("post_url", post["url"])
    print("[Quote] %s — %s" % (script.get("title") or "", script.get("author") or ""))
    title = youtube_title(script)

    if args.dry_run:
        print(json.dumps({"title": title, "quote": script.get("quote_lines", []),
                          "quote_id": script.get("id", ""),
                          "screen": script.get("screen", ""),
                          "author": script.get("author", ""),
                          "role": script.get("role", ""),
                          "original": script.get("original", ""),
                          "context": script.get("context", ""),
                          "linger": script.get("linger", ""),
                          "keywords": script.get("keywords", []),
                          "tags": script.get("tags", []),
                          "act_queries": script.get("act_queries", []),
                          "caption": build_caption(script)},
                         ensure_ascii=False, indent=2))
        return 0

    bgm = None if args.no_bgm else resolve_local_image(args.bgm)
    if not args.no_bgm and not bgm:
        print("[BGM] not found - rendering a silent bed: " + str(args.bgm))

    out_path = args.out or os.path.join("downloads", "short.mp4")
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    render(script, post, out_path, workdir, total=args.seconds, bgm=bgm,
           bgm_volume=args.bgm_volume, preview=args.preview_strip)
    # render가 실제로 쓴 사진의 credit을 채운 뒤 캡션을 만든다.
    caption = build_caption(script)
    meta_path = os.path.splitext(out_path)[0] + ".json"
    with open(meta_path, "w", encoding="utf-8") as handle:
        json.dump({"title": title, "caption": caption,
                   "quote_id": script.get("id", ""),
                   "quote": script.get("quote_lines", []),
                   "screen": script.get("screen", ""),
                   "author": script.get("author", ""),
                   "role": script.get("role", ""),
                   "original": script.get("original", ""),
                   "context": script.get("context", ""),
                   "linger": script.get("linger", ""),
                   "keywords": script.get("keywords", []),
                   "tags": script.get("tags", []), "post_url": post["url"],
                   "seconds": args.seconds, "acts": list(ACTS),
                   "act_windows": act_windows(args.seconds),
                   "images": script.get("images", [])}, handle, ensure_ascii=False, indent=2)
    print("[Done] " + out_path)
    print("[Meta] " + meta_path)

    if args.upload:
        url, data = upload_video(out_path, title, caption,
                                 script.get("tags", []), privacy=args.privacy)
        print("[Upload] " + url + " (" + data["status"]["privacyStatus"] + ")")
        # 업로드에 성공한 뒤에만 기록한다(다음 실행이 같은 글을 다시 올리지 않도록).
        saved = write_last_url(post["url"], args.state_file, script.get("id", ""))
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
