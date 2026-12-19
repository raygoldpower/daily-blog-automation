"""유엠스포츠 쇼츠 제작 — 오전 「한 문장 + 한 동작」(Q) · 저녁 「오늘의 한 동작」(B) (1080x1920, 나레이션 없음).

두 형식을 슬롯으로 나눠 내보낸다(2026-12-16 저녁 개편 — 인기 운동 채널 벤치마킹 반영).
    M  한 동작          오전 08:30  12초 세 컷. 부위 클로즈업 한 장면 위에 '오늘 할 동작' 세 문장.
                                    상단 고정 제목 2줄(줄당 5~9자) + 숫자 하나. 명언은 쓰지 않는다.
    B  오늘의 한 동작    저녁 20:00  6컷 26~30초. 상황 → 왜 → 무엇을 → 어떻게(숫자) → 오늘 할 일 → 내일 예고.
                                    컷마다 두 줄 자막(줄당 8~12자, 합 24자), 사진도 컷마다 한 장(1:1).
    A  긴 명언          (점검용)  6~7컷 31~36초. 예전 명언 형식 그대로 남겨 둔다(자동 발행에는 쓰지 않는다).
    Q  짧은 명언        (수동 전용)  SHORTS_FORMAT=Q 로 부를 때만. 번역 명언은 자동 발행에서 폐지했다.

흐름
    대본을 정한다.
      - ANTHROPIC_API_KEY 가 있으면 클로드 API 가 실행할 때마다 최근에 쓰지 않은
        인물·명언을 골라 번역·본론·킬·제목·사진 검색어를 새로 쓴다(--no-ai 로 끈다).
      - 키가 없거나 호출·규격 검증이 실패하면 저장소에 큐레이션한 '실제로 남겨진'
        명언 풀(QUOTES, 창작·왜곡 없음)에서 고른다.
      - 두 경우 모두 블로그와 무관하게 매일 독립 실행하고, 최근 쓴 명언(id)과
        인물(author), 분위기(mood)를 피한다.
      - 명언은 운동선수 발언에 한정하지 않는다. 철학자·작가·지도자·과학자·스포츠인의
        유명한 말을 고르되, 화면과 연출은 언제나 스포츠(트랙·코트·체육관·재기)다.
      - 명언마다 mood(따뜻한 피아노 / 웅장한 오케스트라 / 고독한 그릿)가 붙고
        그 mood의 BGM·색보정·비네트·사진 검색어가 함께 따라간다.
    -> 여섯 컷(총 31초, 크로스페이드 0.5초) — 한 편의 글이 소리 내어 읽히듯 이어진다
        intro  5.5s   인물 소개 + 명언 전문 (UM SPORTS / 이름 / 직함·출전 / 명언)
        body_1 5.0s   명언의 뜻을 스포츠 장면으로 여는 첫 본론
        body_2 5.0s   그 뜻이 가장 아픈 지점 — 흔들리는 순간
        body_3 5.0s   그 지점을 넘는 선택과 반복
        kill   5.5s   이야기를 받아 꽂히는 핵심 한 줄 (명언의 나머지 반쪽이 아니다)
        linger 5.0s   UM SPORTS 휘호 + "당신의 도전을 응원합니다." (한글 '유엠스포츠' 없이)
    -> 컷마다 무료 스톡 실사 사진(스포츠 장면) + 느린 Ken Burns 줌 + 크로스페이드
    -> 자막은 저장소 동봉 Pretendard ExtraBold로 PIL에서 그려 투명 PNG로 얹는다
    -> BGM은 mood별 트랙(assets/bgm_*.mp3)만. AI 음성 없음.

원칙
    - 명언은 창작·왜곡하지 않는다. QUOTES의 문장은 실제 발언이고,
      intro 컷에 올리는 문구는 그 번역문(ko) 전체다. 반토막 내지 않는다.
      body_1~3·kill은 명언의 뜻을 스포츠로 풀어 주려고 새로 쓴 연출 문구다(명언으로 표기하지 않는다).
    - 영상에는 말소리가 없다. 사진과 글자, 음악이 전부다.
    - 억지 기승전결을 만들지 않는다. 킬 포인트 뒤에는 맺음말 없이 여운만 둔다.

Usage
    python3 make_short.py --out downloads/short.mp4                 # 오늘의 명언(클로드가 새로 씀)
    python3 make_short.py --dry-run                                 # 고른 명언 + 캡션만 출력
    python3 make_short.py --no-ai --out downloads/short.mp4         # B 백업 대본에서 고르기
    python3 make_short.py --list-quotes                             # 백업 명언 풀 전체 보기
    python3 make_short.py --quote-id churchill-never-give-in --out short.mp4
    python3 make_short.py --mood quiet_grit --out short.mp4         # 분위기 지정
    python3 make_short.py --script script.json --out short.mp4      # 문구 직접 지정
    python3 make_short.py --upload --privacy public --out short.mp4
    python3 make_short.py --upload --force                          # 지금 슬롯에 다시 올리기
    python3 make_short.py --upload --slot evening                   # 수동으로 저녁 슬롯에 올리기
    python3 make_short.py --upload --reels --out short.mp4          # 유튜브 + 인스타 릴스
    python3 make_short.py --upload --reels --fb-reels --threads    # 유튜브 + 인스타·페북 릴스 + 스레드

같은 날 같은 슬롯을 두 번 올리지 않는다: 업로드에 성공하면 assets/recent_quotes.txt에
그날 날짜·슬롯(오전/저녁)과 명언 id·인물(한글·영문)·분위기·제목을 남긴다. --upload
실행에서 오늘 그 슬롯 기록이 이미 있으면 영상을 만들지 않고 `[Skip] 쇼츠 | 오늘(...)
오전 편은 이미 발행했습니다`를 출력한 뒤 exit 0으로 끝난다(--force 로 무시). 다음
실행은 이 기록을 보고 다른 명언·다른 인물을 고른다 — 금지 창은 최근 30일(최대 40편)이고,
한 사람이 같은 날 두 번 나가도 앞 기록을 덮어쓰지 않는다.

배경 사진은 어느 컷도 비우지 않는다: 그 자리 검색어 → 일반 스포츠 예비 검색어 → 다른
스톡 소스 → 이미 찾은 다른 컷 사진 재사용 순서로 채우고, 사진을 한 장도 못 구한 회차는
검정 배경 영상을 만들지 않고 멈춘다(그 회차는 발행되지 않고 다음 실행이 다시 시도한다).

발행 시각: - 워크플로는 매시간 돌고, 하루 두 슬롯(오전 SHORTS_TARGET 기본 08:30 KST,
저녁 SHORTS_TARGET_EVENING 기본 20:00 KST) 가운데 지금 문을 연 가장 늦은 슬롯을 그날
한 번만 만든다. 시각 전이면 `[Skip] 쇼츠 | 오전 목표 시각 ... 전입니다`를 출력하고
exit 0(--force 로 무시, 수동 실행은 시각 게이트를 건넌다). 오전을 놓치고 저녁이 되면
그날은 저녁 한 편만 나간다. 게이트를 먼저 건너므로 매시간 도는 실행 가운데 [Skip] 되는
회차에는 클로드 API 를 부르지 않는다(실제로 만드는 회차에만 대본을 쓴다).

Environment (all optional)
    ANTHROPIC_API_KEY                                      대본 실시간 작성(Claude API)
        (없거나 호출이 실패하면 B 형식 백업 대본(PRACTICAL_BACKUPS)으로 채운다.
         SHORTS_CLAUDE_MODEL 로 모델 지정)
    UNSPLASH_ACCESS_KEY / PEXELS_API_KEY / PIXABAY_API_KEY  stock photos
    YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN     upload (YouTube)
    IG_UMSPORTS_USER_ID / IG_UMSPORTS_ACCESS_TOKEN        --reels upload
    IG_GRAPH_VERSION (default v23.0)                        Graph API 버전
    FB_UMSPORTS_ACCESS_TOKEN / FB_UMSPORTS_PAGE_ID        --fb-reels upload
        (없으면 IG_UMSPORTS_ACCESS_TOKEN 을 그대로 쓰고, 페이지 id는 토큰의 /me 로 확인한다)
    THREADS_USER_ID / THREADS_ACCESS_TOKEN               --threads upload
        (토큰이 없으면 [Threads] Skip (no token) 으로 건너뛴다. 본문은 500자까지)
    GITHUB_TOKEN / GITHUB_REPOSITORY                     --threads 공개 영상 주소
        (워크플로가 주는 토큰으로 임시 릴리스 에셋을 만들어 쓰고, 게시 뒤 지운다)
    SHORTS_SECONDS (default 31)        영상 길이(초, 30~33 권장)
    SHORTS_FORMAT (A/B/Q)              대본 형식 강제. 기본은 슬롯별(오전 Q · 저녁 B)
    SHORTS_FALLBACK (A)                클로드 실패 때 A 명언 풀로 내리는 비상 스위치(B 슬롯 한정)
    SHORTS_BGM_VOLUME (default 1.0)
    SHORTS_QUOTE_STATE (default assets/recent_quotes.txt)   최근 명언 기록
    SHORTS_LINKS_FILE (default assets/shorts_links.json)    설명란 맨 위 재생목록 링크
        (playlist_url·playlist_title 두 줄이 설명란 첫 줄이 된다. 둘째 줄은 recent_quotes.txt 의
         가장 최근 영상 — oEmbed 로 열리는지 확인해 지워진·비공개 영상은 건너뛴다.
         인스타·페이스북·스레드 본문은 build_caption 그대로라 링크가 들어가지 않는다.)
"""

import argparse
import datetime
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

import publish_gate
import content_standard_v3 as content_v3
from content_rules import (BANNED_WORDS_RULE, EXAGGERATION_RULE, banned_word_problems,
                           exaggeration_problems, find_banned_words, find_exaggerations)
from content_standard_v3 import THUMBS_AXIS_RULE, brand_spelling_problems

try:                      # 구름이 지정 대본 큐(2026-12-16). 없으면 AI 대본으로 그대로 간다.
    import gureum_queue
except Exception:         # noqa: BLE001 - 큐 모듈이 없어도 자동 발행은 계속돼야 한다
    gureum_queue = None

DEFAULT_QUOTE_STATE = os.environ.get("SHORTS_QUOTE_STATE", "assets/recent_quotes.txt")
# 워크플로는 매시간 돌고, 슬롯마다 그 시각(한국시간)이 지난 뒤 그날 처음 도는 실행만 만든다.
PUBLISH_TARGET = os.environ.get("SHORTS_TARGET") or "08:30"
PUBLISH_TARGET_EVENING = os.environ.get("SHORTS_TARGET_EVENING") or "20:00"
# (키, 이름, 'HH:MM') — 하루 두 슬롯. 키는 상태 파일에, 이름은 로그에 쓴다.
PUBLISH_SLOTS = (("morning", "오전", PUBLISH_TARGET),
                 ("evening", "저녁", PUBLISH_TARGET_EVENING))
DEFAULT_BGM_VOLUME = float(os.environ.get("SHORTS_BGM_VOLUME", "1.0"))
KST = datetime.timezone(datetime.timedelta(hours=9))


def today_kst():
    """한국시간(Asia/Seoul) 기준 오늘 날짜."""
    return datetime.datetime.now(KST).date()


DURATION = float(os.environ.get("SHORTS_SECONDS", "31"))
# SHORTS_SECONDS 를 직접 지정했을 때만 그 길이를 따르고, 아니면 컷 수에 맞는 길이를 쓴다(6컷 31초 · 7컷 36초).
SHORTS_SECONDS_SET = bool(str(os.environ.get("SHORTS_SECONDS") or "").strip())
WIDTH, HEIGHT, FPS = 1080, 1920, 30
BRAND_HANDLE = "@umsportskorea"
KO_WORDMARK = "유엠스포츠"        # 영문 UM SPORTS 와 중복되므로 자막에는 쓰지 않는다
DEFAULT_CHEER_LINES = ("당신의 도전을 응원합니다.",)
BGM_FADE_IN = 0.4        # seconds: 조용한 도입을 살리려고 아주 짧게
BGM_FADE_OUT = 1.6       # seconds: 마지막 컷에서 여운을 남기며 사라진다
BGM_PEAK_LIMIT = 0.97    # true peak 방어(리미터)
ACT_GAP = 0.5            # 컷 사이 크로스페이드(초)
BEATS = ("intro", "body_1", "body_2", "body_3", "kill", "linger")
BODY_BEATS = ("body_1", "body_2", "body_3")     # 백업 명언 풀(QUOTES)의 본론 세 컷
# 본론은 고정 세 컷이 아니다. 클로드가 이야기 호흡에 맞춰 3~4컷으로 나누고,
# intro + 본론 3~4 + kill + linger = 6~7컷이 된다(백업 풀은 그대로 6컷).
# 2026-12-16 개편: 배경 사진은 컷마다 한 장(1:1)이다(photo_index).
# B 형식(「오늘의 한 동작」)은 6컷이다: ①상황 ②왜 ③무엇을 ④어떻게 ⑤오늘 할 일 ⑥내일 예고.
#   컷마다 두 줄 자막 — 15자로 조이던 규칙 때문에 주어·연결어가 잘려 문맥이 끊겼다
#   (12-15 '계단' 편 8회). 10~17자 안에서 문장을 끝까지 쓴다.
# A 형식(명언, 점검용)은 예전처럼 본론 3~4컷을 쓴다.
B_FORMAT = "B"
B_BODY_CUTS = 4
B_INTRO_SECONDS, B_BODY_SECONDS = 3.0, 4.6      # 첫 컷 3초 — 문제를 빨리 던진다
B_LATE_BODY_SECONDS = 5.0      # ④ 어떻게 · ⑤ 오늘 — 자세와 숫자를 읽을 시간
B_KILL_SECONDS = 4.0           # ⑥ 내일 예고
B_LINGER_SECONDS = 0.0         # 여운 컷 없음 — 6컷 합 26.2초
B_STORY_LINE_CHARS = 12        # 본문 캡션 한 줄 — 8~12자(두 줄 합 24자, 벤치마킹 §8-2)
B_KILL_LINE_CHARS = 12         # ⑥ 한 줄 — 8~12자
B_MAX_KILL_LINES = 1
B_INTRO_CHARS = 12             # ① 상황 자막 한 줄
B_MIN_LINE_CHARS = 8           # 이보다 짧으면 문장으로 읽히지 않는다
B_JOINED_MAX_CHARS = 24        # 두 줄을 붙인 한 문장 상한(줄당 12자 × 2)
# 말투·체험담·병원 — 한 편 안에서 지킨다(ai_quote_check 가 강제한다).
B_BANNED_TONES = ("합니다", "습니다", "입니다", "죠", "거든요", "더라고요")
B_FAKE_EXPERIENCE = ("저도", "해봤더니", "해보니", "제가 해보", "저는 이")
B_HOSPITAL_WORDS = ("병원", "처방", "수술", "진단", "약을 먹")
B_CONNECTIVE_ENDINGS = ("때", "면", "고", "서", "랑", "며", "지만", "으니")
B_NUMBER = re.compile(r"\d+\s*(초|회|세트|분|번|개|컷)")
B_SUBTITLE_MAX_FONT, B_SUBTITLE_MIN_FONT = 64, 40   # intro·본론 자막 크기
B_KILL_MAX_FONT, B_KILL_MIN_FONT = 72, 44           # kill(오늘 할 행동)은 조금 더 크게
BODY_CUTS_MIN, BODY_CUTS_MAX = 3, 4
# ---------------------------------------------------------------------------
# Q 형식(짧은 명언) — 2026-12-15 오전 08:30 슬롯.
# 민규님이 승인한 Veo 테스트(새벽 트랙 · 10초 · 하단 두 줄 명언)와 같은 톤으로 만든다.
#  12초 두 컷: ① 화면을 가득 채운 스포츠 장면 + 하단 그라데이션 위 명언 두 줄 + "— 인물"
#              ② 같은 계열의 두 번째 장면 + 짧은 브랜드 맺음 한 줄 + "— 유엠스포츠"
# 설명·해설·비유·체험담·면책 문구는 넣지 않는다. 화면에 올라가는 글자는 그 두 컷뿐이다.
# 배경은 무료 스톡 사진(느린 Ken Burns 줌)만 쓴다 — 자동화는 유료 Veo API 를 부르지 않는다.
# ---------------------------------------------------------------------------
# 오전 「한 동작」 (2026-12-16 저녁 벤치마킹 반영) — 12초 세 컷, 한 화면 한 생각.
#   피지오스튜디오 12초 180만 회처럼 배경·자세가 크게 바뀌지 않고, 아래 자막만 4초마다 바뀐다.
M_FORMAT = "M"
M_BEATS = ("intro", "body_1", "kill")
M_INTRO_SECONDS, M_BODY_SECONDS, M_KILL_SECONDS = 4.0, 4.0, 4.0     # 합 12.0초
M_LINE_CHARS = 16          # 자막 한 줄 — 8~16자
M_MIN_LINE_CHARS = 8
M_ACTION_LINES = 3         # ① 무엇을 ② 어떻게 ③ 결과
M_TEXT_CENTER_Y = 0.62     # 화면 중앙 아래 — 사진을 가리지 않는다
M_MAX_FONT, M_MIN_FONT = 66, 42
M_GRADIENT = (95, 0.28, 185, 0.44)

Q_FORMAT = "Q"
Q_BEATS = ("intro", "brand")       # 명언 컷 · 오늘의 동작 컷(사진 자리는 intro·brand)
Q_INTRO_SECONDS, Q_BRAND_SECONDS = 8.0, 5.5        # 합 13.5초 — 명언을 읽고 동작까지 남긴다
Q_QUOTE_LINE_CHARS = 16      # 명언 자막 한 줄 — 5~16자
Q_QUOTE_LINES = 2            # 하단 명언은 정확히 두 줄
# Q_QUOTE_MAX_CHARS(32자 압축)는 폐지했다(2026-12-16) — 32자에 맞추려 번역하다
# 직역·왜곡이 생겼다. 이제는 풀(quote_pool_ko.json)의 문장을 그대로 쓴다.
Q_BRAND_LINE_CHARS = 16      # 오늘의 동작 한 줄 — 6~16자
Q_BRAND_LINES = 2
Q_ACTION_LINE_CHARS = 16     # '오늘의 동작' 한 줄 상한
Q_ACTION_MIN_CHARS = 6
Q_TEXT_CENTER_Y = 0.60       # 화면 중앙 바로 아래 — 하단 제목·버튼·아이콘에 가리지 않는다
Q_QUOTE_MAX_FONT, Q_QUOTE_MIN_FONT = 62, 40     # 명언 두 줄
Q_BRAND_MAX_FONT, Q_BRAND_MIN_FONT = 58, 36     # 브랜드 맺음
Q_ATTRIBUTION_SIZE = 31      # "— 마이클 조던" 작은 글씨
# 위·아래 옅은 그라데이션 — 밝은 사진 위에서도 흰 글씨가 읽히게(검정 띠는 만들지 않는다).
#   (맨 위 알파, 0이 되는 높이 비율, 아래 알파, 아래가 짙어지기 시작하는 높이 비율)
Q_GRADIENT = (95, 0.28, 175, 0.46)
Q_TITLE_CENTER_Y = 0.115     # 상단 제목 블록 중심 — 위 12~14% 안전 영역
Q_TITLE_LINE_CHARS = 14      # 제목 한 줄 — 좌우 여백(140px) 안에 들어가는 폭
Q_TITLE_MAX_FONT, Q_TITLE_MIN_FONT = 56, 36     # 명언(62px)보다 한 단계 작게
DEFAULT_Q_BRAND = "핑계 대신 한 발 더."
# ---------------------------------------------------------------------------
# G 형식(구름이 지정 대본) — 2026-12-16 대표님 지시.
#   구름이가 직접 설계한 대본을 그대로 쓴다: 컷 4~7개, 컷마다 자막 **두 줄까지**,
#   캡션 3줄, 제품 pitch 없음. M(3컷)·B(6컷) 규격은 지정 대본에 강제하지 않는다.
#   한 컷 구성(예): ① 상황+문제 → ② 원인 → ③ 행동+숫자 → ④ 결과.
#   검사는 금지어·줄 수(두 줄까지)·화면 안전 길이만 본다(gureum_cut_check).
#   2026-12-16 저녁 지적: "한 줄 12~20자"·"4컷 17초"로 조이던 제한을 없앴다. 그 제한
#   때문에 "숨은 차지만 말은 되는 속도가 정답이에요"처럼 국어가 망가진 문장이 나갔다.
# ---------------------------------------------------------------------------
G_FORMAT = "G"
G_CUTS_MIN, G_CUTS_MAX = 4, 7          # 컷 4~7개(한 줄·4컷 제한 해제)
G_CUT_SECONDS = float(os.environ.get("SHORTS_G_CUT_SECONDS") or 5.5)   # 컷당 5~6초
G_MIN_SECONDS, G_MAX_SECONDS = 20.0, 45.0    # 컷 수에 따른 총 길이 허용 범위
G_MAX_LINES_PER_CUT = 2        # 컷당 자막 두 줄까지 — 두 줄이면 한 줄 길이 압박이 사라진다
G_LINE_CHARS = 22              # 화면 한 줄 렌더 안전 상한(공백 제외) — 넘으면 반려
G_LINE_WARN_CHARS = 18         # 이보다 길면 경고만(잘리지는 않는다)
G_TEXT_CHARS = 60          # 내부 처리용 상한 — 지정 대본은 절대 접거나 자르지 않는다
G_MIN_LINE_CHARS = 4
G_CAPTION_LINES = 3
G_PINNED_MAX_CHARS = 14    # 상단 제목 한 줄 권고 폭(넘어도 글자가 잘리지는 않는다)
G_CUT_LABELS = ("①상황", "②원인", "③행동", "④결과", "⑤", "⑥", "⑦")
G_SUBTITLE_MAX_FONT, G_SUBTITLE_MIN_FONT = 60, 32
G_TEXT_CENTER_Y = 0.50     # B 와 같은 자리 — 사진 박스 안쪽
# 제품 pitch(구름이 지정 대본은 제품 이야기를 하지 않는다) — 경고만 남긴다.
G_PITCH_WORDS = ("보호대", "구매", "구입", "할인", "쿠폰", "가격", "제품",
                 "링크", "주문", "사러", "세일")
# 브랜드 맺음말 — 광고 문구는 AI 가 쓰지 않는다. 정해 둔 짧은 문구를 날짜로 돌려 쓴다.
# (이번 실행에서 클로드가 "오늘 하루를 채워라."로 명언을 그대로 되풀이했다 — 그 자리를 없앤다.)
BRAND_SIGNOFFS = (
    "핑계 대신 한 발 더.",
    "오늘 한 번만 더.",
    "멈추지 않으면 된다.",
    "다시 일어나면 된다.",
    "잘 될 때까지 한다.",
    "오늘이 그 하루다.",
)
# 로그·요약에 쓰는 형식 이름.
FORMAT_LABELS = {M_FORMAT: "한 동작", Q_FORMAT: "짧은 명언", B_FORMAT: "오늘의 한 동작",
                  G_FORMAT: "구름이 지정 대본",
                 "A": "명언"}
BEAT_SECONDS = (5.5, 5.0, 5.0, 5.0, 5.5, 5.0)  # 합 31초 — 여는 컷·킬 포인트에 시간을 더 준다
INTRO_SECONDS, BODY_SECONDS = 3.0, 5.0      # 첫 컷 3초 — 인기 채널은 1~2초에 후킹한다(벤치마킹 §8-2)
KILL_SECONDS, LINGER_SECONDS = 5.5, 5.0
MAX_LINE_CHARS = 17      # 화면 한 줄 길이 (intro 명언)
MAX_BUILD_LINES = 5      # intro 컷에 올리는 최대 줄 수 — 명언 전문이 잘리지 않을 만큼
STORY_LINE_CHARS = 24    # 본론 컷 한 줄 길이 (20 → 24: 온전한 문장이 들어가게)
BODY_LINES_PER_CUT = 2   # 본론 한 컷에 올리는 줄 수(보통 2줄)
BODY_LINES_MAX_PER_CUT = 3   # 한 컷에 세 줄까지는 허용(2줄 내외)
MIN_STORY_LINES = BODY_LINES_PER_CUT * BODY_CUTS_MIN      # 6줄
MAX_STORY_LINES_AI = 8   # 본론 전체 줄 수 상한(3~4컷 × 2줄 내외)
MAX_STORY_LINES = BODY_LINES_PER_CUT * len(BODY_BEATS)    # 6 — 백업 풀의 본론 줄 수
KILL_LINE_CHARS = 22     # kill 컷 한 줄 길이 (14 → 22: 끊긴 직역 대신 온전한 문장)
MAX_KILL_LINES = 3       # kill 컷에 올리는 최대 줄 수
MAX_PART_LINES = MAX_KILL_LINES   # --script 로 온 문구를 나눌 때의 한 컷 최대 줄 수
MAX_QUOTE_WIDTH = 940    # 좌우 70px 여백 사이 사용 폭
MIN_FONT_SIZE, MAX_FONT_SIZE = 48, 92
BUILD_MAX_FONT, BUILD_MIN_FONT = 74, 42
# kill 은 가장 큰 글씨다. 한 줄이 22자까지 늘어난 만큼 최대 크기를 살짝 낮추고,
# 긴 줄도 좌우 여백 안에서 잘리지 않도록 최소 크기의 여유를 둔다.
KILL_MAX_FONT, KILL_MIN_FONT = 96, 34
BODY_MAX_FONT, BODY_MIN_FONT = 54, 32   # 본론 한 줄 24자까지 여백 안에 들어간다
# ---------------------------------------------------------------------------
# 화면 구도 (2026-12-15 레퍼런스 '불평만 하던 내가 / 생각을 바꾼 영상')
# 9:16 전체에 사진을 꽉 채우지 않는다. 위아래는 완전한 검정 여백으로 두고, 가운데
# 1080×864(≈5:4 가로형) 박스에만 사진을 깐다. 제목은 위 검정 여백, 자막은 사진 박스
# 한가운데의 검정 반투명 네모 위에 올린다.
# ---------------------------------------------------------------------------
PHOTO_BOX_TOP = 0.27          # 사진 박스 위쪽(화면 높이 비율) — 518px
PHOTO_BOX_HEIGHT = 0.45       # 사진 박스 높이(화면 높이 비율) — 864px (아래 1382px)
SUBTITLE_CENTER_Y = 0.50      # 자막 블록 중심 — 사진 박스(27~72%) 안쪽
QUOTE_CENTER_Y = SUBTITLE_CENTER_Y   # intro 자막 블록 중심
KILL_CENTER_Y = SUBTITLE_CENTER_Y    # kill 자막 블록 중심
INTRO_CENTER_Y = SUBTITLE_CENTER_Y   # intro 자막 블록 중심
SUBTITLE_BOX_ALPHA = 178      # 자막 뒤 검정 반투명 네모의 불투명도
SUBTITLE_BOX_RADIUS = 18      # 네모 모서리 둥글기(px)
SUBTITLE_BOX_PAD_X, SUBTITLE_BOX_PAD_Y = 46, 30
WATERMARK_CENTER_Y = 0.855    # 아래 검정 여백 한가운데(작고 은은하게)
# 영상 끝까지 붙어 있는 2줄 훅 제목(위 검정 여백). 1줄 흰색 + 2줄 밝은 시안.
PINNED_TITLE_CENTER_Y = 0.135       # 상단 제목 블록 중심(화면 높이 비율)
PINNED_TITLE_MAX_LINES = 2
PINNED_TITLE_LINE_CHARS = 9         # 한 줄 공백 포함 9자 — 인기 채널 상위작이 6~8자(벤치마킹 §5)
PINNED_TITLE_MIN_CHARS = 5          # 한 줄 5자 미만이면 제목으로 읽히지 않는다
PINNED_TITLE_MAX_FONT, PINNED_TITLE_MIN_FONT = 64, 40
PINNED_TITLE_ACCENT = (92, 219, 255, 255)   # 밝은 시안 — 둘째 줄 강조
PINNED_TITLE_FADE = (0.05, 0.25)            # (시작 초, 페이드 길이) — 첫 프레임부터 보인다
INTRO_QUOTE_MAX_FONT, INTRO_QUOTE_MIN_FONT = 48, 34   # intro 명언 줄 크기
SAFE_MARGIN_X = 140      # 좌우 안전 여백(px) — 우측 쇼츠 아이콘 영역을 침범하지 않는다
EYEBROW_SIZE, SUB_SIZE = 30, 33
WATERMARK_SIZE = 26      # @umsportskorea 작은 워터마크
WATERMARK_MARGIN = 54    # 오른쪽·아래 여백(px)
# 최근 쓴 명언·인물은 넉넉히 피한다. 기록 한 줄이 한 편이므로 40줄은 하루 두 편 기준 20일치다.
# (예전 14·8줄은 나흘치라, 같은 인물이 금세 다시 나왔다.)
RECENT_QUOTE_HISTORY = 40    # 같은 명언이 다시 나오지 않는 기록 수
RECENT_AUTHOR_HISTORY = 40   # 같은 인물이 다시 나오지 않는 기록 수
RECENT_WINDOW_DAYS = 30      # 이보다 오래된 기록은 중복 검사에서 뺀다(최근 30일)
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
# 검색어에서 뜻이 얕은 꾸밈말. 이것만 맞았다고 사진을 채택하지 않는다
# ('martial arts training'에 'Art Training' 그림이 걸리는 것을 막는다).
GENERIC_QUERY_WORDS = frozenset(
    "training practice match competition player team session workout exercise "
    "fitness sport sports game games athlete athletic championship league "
    "tournament event competition host".split())
# 사진이 실제 운동 장면인지 판정할 때 쓰는 낱말(어간). alt·태그에 이 가운데 하나도 없으면
# 도시·건물·풍경 사진으로 보고 버린다. 'gym window dawn'이 모스크바 시가지 사진을
# 데려오던 구멍을 막는 마지막 관문이다.
SPORT_WORDS = (
    "gym", "barbell", "dumbbell", "kettlebell", "athlet", "runner", "running",
    "sprint", "marathon", "jog", "swimmer", "swimming", "swim", "boxer", "boxing",
    "weightlift", "weight", "squat", "deadlift", "workout", "training", "fitness",
    "exercise", "cyclist", "cycling", "bicycle", "bike", "rower", "rowing",
    "climber", "climbing", "gymnast", "gymnastics", "soccer", "football", "tennis",
    "basketball", "baseball", "volleyball", "rugby", "hockey", "archery", "archer",
    "martial", "karate", "judo", "taekwondo", "wrestling", "wrestler", "fencing",
    "yoga", "pilates", "treadmill", "stadium", "arena", "referee", "medal", "podium",
    "trophy", "league", "tournament", "match", "halftime", "relay", "hurdle",
    "javelin", "discus", "dojo", "dribble", "dunk", "hoop", "goalie", "sports",
    "sport", "punch", "kickbox", "sparring", "heavy bag", "jump rope", "pitch",
    "locker room", "kayak", "canoe", "paddle", "surfer", "skiing", "skier",
    "skating", "ice rink", "caddie", "golf", "marathoner", "sprinter", "team huddle",
    "throw", "layup", "weight room", "free throw", "physique", "pull-up",
    "push-up", "squat rack", "barbell rack", "arrow", "bullseye", "target practice",
    "lifting", "powerlift", "bench press", "bodybuild", "dumbbells",
)
# 스포츠 낱말이 하나도 없을 때, 이 낱말이 보이면 풍경·도시 사진으로 확정해 버린다.
SCENERY_WORDS = (
    "city", "cityscape", "skyline", "building", "skyscraper", "street", "downtown",
    "architecture", "landscape", "scenery", "sky", "window view", "view from",
    "rooftop", "bridge", "tower", "church", "cathedral", "mountain range", "forest",
    "beach", "ocean view", "river view", "sunset over", "aerial view", "panorama",
)
# 운동 장면이 아닌 취재·의전 사진. 운동 동작 낱말이 함께 있지 않으면 버린다.
NON_ACTION_PHRASES = (
    "press conference", "press room", "press briefing", "interview", "award ceremony",
    "podium ceremony", "prize giving", "team photo", "group photo", "portrait of",
    "headshot", "selfie", "conference",
)
ACTION_WORDS = (
    "training", "running", "lifting", "playing", "jumping", "swimming", "cycling",
    "boxing", "workout", "squat", "sprint", "rowing", "climbing", "sparring",
    "dribble", "dunk", "punch", "racing", "competing", "competition", "match",
    "practice", "warmup", "warm-up", "runner", "swimmer", "boxer", "cyclist",
    "sprinter", "rower", "climber", "goalie", "weightlifter", "player",
    # 킬 컷(라켓을 쥔다·서브를 넣는다)처럼 '쥐고·던지고·휘두르는' 동작도 운동 장면이다.
    "grip", "gripping", "holds", "holding", "serving", "serve", "swing",
    "swinging", "throwing", "throw",
)
# 주제와 다른 운동 사진을 걸러 내는 낱말 (2026-12-16: 러닝·심박수 편에 공원 요가 사진이 깔린 문제).
# 검색어가 그 낱말을 직접 부르지 않았는데 사진 설명(alt·태그)에 있으면, 그 사진은 다른 운동이다.
# yoga·pilates 는 SPORT_WORDS 에도 들어 있어 '운동 사진'으로는 통과해 버린다 — 그 구멍을 막는다.
OFF_TOPIC_STUDIO_WORDS = (
    "yoga", "yogi", "pilates", "meditation", "meditate", "meditating", "namaste",
    "tai chi", "tai-chi", "stretching", "stretch", "foam rolling", "foam roller",
    "mat exercise", "exercise mat", "ballet", "acrobat", "wellness retreat",
)
# '뛰는' 검색이면 더더욱 요가·명상 사진을 쓰지 않는다(요가를 부르지 않았을 때만).
RUNNING_QUERY_WORDS = ("run", "runs", "running", "runner", "runners", "jog", "jogging",
                       "sprint", "sprinting", "sprinter", "marathon", "treadmill",
                       "heart rate", "pace", "track")
RUNNING_CONFLICT_WORDS = ("yoga", "yogi", "pilates", "meditation", "meditate",
                          "meditating", "namaste", "tai chi", "stretching", "stretch",
                          "foam rolling", "foam roller", "mat exercise", "exercise mat",
                          "walking group", "birdwatching")
# 장비 진열 사진(라켓이 쌓인 매장, 운동화 선반)은 동작이 없어 배경으로 쓰지 않는다.
# 2026-12-13 킬 컷에 Wilson·HEAD·Babolat 라켓 진열 사진이 깔린 문제(REPORT 3-1 (d)).
OBJECT_ONLY_PHRASES = (
    "rackets stacked", "rackets in a row", "rackets hanging", "equipment", "gear",
    "shoes shelf", "balls basket", "trophy shelf",
)
# 상표가 크게 잡히는 사진은 쓰지 않는다(기준 v2 [4]). 낱말 단위로만 본다('headband' 는 통과).
BRAND_WORDS = (
    "wilson", "head", "babolat", "yonex", "nike", "adidas", "asics",
    "prince", "dunlop",
)
# 배경 사진은 세 장만 쓴다 — intro 한 장 · 본론 전체 한 장 · kill/linger 한 장.
# 자막 컷이 6~7개로 나뉘어도 배경이 계속 바뀌지 않아 차분하고, 스톡 크레딧도 세 줄이다.
PHOTO_SLOT_ORDER = ("intro", "body", "outro")
# 검색어가 종목을 이름으로 잡았는데 결과 사진이 다른 종목이면 후보에서 뺀다
# ('baseball' 검색에 'golfer' 사진이 섞여 오던 문제). 같은 종목의 낱말끼리 묶어 둔다.
SPORT_KEYWORDS = {
    "baseball": ("baseball", "baseballs", "softball", "pitcher", "pitchers", "batter",
                 "batters", "batting", "home run", "shortstop", "catcher"),
    "basketball": ("basketball", "basketballs", "hoop", "hoops", "dunk", "dunks",
                   "dunking", "layup", "layups", "free throw", "free throws"),
    "boxing": ("boxing", "boxer", "boxers", "heavy bag", "punching bag", "sparring"),
    "soccer": ("soccer", "football", "footballer", "goalkeeper", "goalkeepers", "goalie",
               "striker", "strikers", "midfielder"),
    "swimming": ("swimming", "swim", "swims", "swimmer", "swimmers", "freestyle",
                 "backstroke", "butterfly stroke", "pool lane", "pool lanes"),
    "golf": ("golf", "golfer", "golfers", "golfing", "caddie", "tee off",
             "putting green", "fairway"),
    "tennis": ("tennis", "racket", "rackets", "racquet", "racquets"),
    "running": ("running", "run", "runs", "runner", "runners", "jogging", "sprint",
                "sprints", "sprinting", "sprinter", "sprinters", "marathon", "marathons",
                "hurdle", "hurdles", "relay", "track"),
    "cycling": ("cycling", "cyclist", "cyclists", "bicycle", "bicycles", "peloton",
                "road bike"),
    "weightlifting": ("weightlifting", "weightlifter", "weightlifters",
                      "barbell", "barbells", "dumbbell", "dumbbells", "deadlift",
                      "deadlifts", "squat", "squats", "powerlifting", "bench press",
                      "kettlebell", "kettlebells"),
    "rowing": ("rowing", "rower", "rowers", "ergometer"),
    "climbing": ("climbing", "climber", "climbers", "bouldering"),
    "gymnastics": ("gymnastics", "gymnast", "gymnasts", "balance beam"),
    "archery": ("archery", "archer", "archers", "bullseye"),
    "skiing": ("skiing", "skier", "skiers", "snowboarding", "snowboarder"),
    "skating": ("skating", "skater", "skaters", "ice rink"),
    "volleyball": ("volleyball", "volleyballs"),
    "rugby": ("rugby",),
    "hockey": ("hockey", "puck"),
    "martial arts": ("martial arts", "karate", "judo", "taekwondo", "wrestling", "wrestler"),
}


# ---------------------------------------------------------------------------
# 분위기(mood): BGM · 색보정 · 비네트 · 줌을 한 묶음으로 정한다
# ---------------------------------------------------------------------------
# warm_piano     위로·격려·다시 일어남 — 따뜻한 피아노와 스트링, 새벽빛 골든톤
# epic_orchestra 한계 돌파·결의·승부 — 묵직한 오케스트라, 높은 대비의 밤 경기장
# quiet_grit     고독한 훈련·인내·버팀 — 절제된 첼로와 피아노 맥박, 어두운 체육관
MOODS = {
    "warm_piano": {
        "label": "위로 · 격려 · 다시 일어남",
        "bgm": "assets/bgm_warm_piano.mp3",
        "eq": "eq=saturation=1.04:contrast=1.04:brightness=0.03:gamma=1.03",
        "colorbalance": "colorbalance=rs=0.06:gs=0.02:bs=-0.06:rm=0.03:bm=-0.02",
        "zoom": 0.05,
        "vignette": 0.85,
    },
    "epic_orchestra": {
        "label": "한계 돌파 · 결의 · 승부",
        "bgm": "assets/bgm_epic_orchestra.mp3",
        "eq": "eq=saturation=0.92:contrast=1.18:brightness=-0.06:gamma=0.94",
        "colorbalance": "colorbalance=rs=-0.02:bs=0.06:rm=-0.01:bm=0.03",
        "zoom": 0.09,
        "vignette": 1.05,
    },
    "quiet_grit": {
        "label": "고독한 훈련 · 인내 · 버팀",
        "bgm": "assets/bgm_quiet_grit.mp3",
        "eq": "eq=saturation=0.68:contrast=1.20:brightness=-0.09:gamma=0.92",
        "colorbalance": "colorbalance=rs=-0.05:gs=0.01:bs=0.05:rm=-0.03:bm=0.04",
        "zoom": 0.065,
        "vignette": 1.15,
    },
}
DEFAULT_MOOD = "warm_piano"

# 명언에 queries가 없을 때 mood별로 쓰는 스포츠 장면(intro · body_1 · body_2 · body_3 · kill · linger).
# 7컷(본론 넷)까지 채울 수 있도록 여덟 개를 두고 앞에서부터 쓴다.
MOOD_QUERIES = {
    "warm_piano": ("running track sunrise", "runner stretching dawn",
                    "marathon runner training", "runner tying shoes track",
                    "runner crossing finish", "runner golden hour",
                    "runner water stop race", "runner medal finish dawn"),
    "epic_orchestra": ("stadium tunnel empty", "team huddle pitch",
                      "athlete sprint training", "athlete first step track",
                      "sprint finish line", "stadium floodlights night",
                      "athlete starting blocks", "stadium roar finish"),
    "quiet_grit": ("gym weights dark", "athlete training sweat",
                   "runner rain training", "barbell chalk hands",
                   "barbell lockout", "barbell rack lift",
                   "athlete chalk hands barbell", "runner stairs dawn"),
}
# 옛 데이터(검색어 네다섯 개)를 여섯 박자에 맞출 때 본론 자리에 끼워 넣는 장면.
STORY_QUERY_BY_MOOD = {
    "warm_piano": "runner stretching dawn",
    "epic_orchestra": "athlete stadium walk",
    "quiet_grit": "runner lone road",
}


def _fresh_query(candidates, used):
    """이미 쓴 검색어를 피해 후보에서 하나(없으면 빈 문자열)."""
    for candidate in candidates:
        text = str(candidate or "").strip()
        if text and text not in used:
            return text
    return ""


def script_format(source):
    """그 대본의 형식 — G(구름이 지정 대본) · M(오전 한 동작) · B(저녁 오늘의 한 동작) · Q(짧은 명언, 수동) · A(긴 명언, 점검용)."""
    value = str((source or {}).get("format") or "A").strip().upper()
    if value in (G_FORMAT, "GUREUM", "구름이"):
        return G_FORMAT
    if value == B_FORMAT:
        return B_FORMAT
    if value == M_FORMAT:
        return M_FORMAT
    if value == Q_FORMAT:
        return Q_FORMAT
    return "A"


def body_cut_range(fmt="A"):
    """형식별 본론 컷 범위 — B 는 4컷 고정, G 는 3~6컷(합 4~7컷), Q 는 1컷(오늘의 동작), A 는 3~4컷."""
    if str(fmt).upper() == G_FORMAT:
        return G_CUTS_MIN - 1, G_CUTS_MAX - 1
    if str(fmt).upper() == B_FORMAT:
        return B_BODY_CUTS, B_BODY_CUTS
    if str(fmt).upper() in (M_FORMAT, Q_FORMAT):
        return 1, 1
    return BODY_CUTS_MIN, BODY_CUTS_MAX


def body_beat_names(count, fmt="A"):
    """본론 컷 이름(3 → body_1·body_2·body_3, B 는 body_1·body_2)."""
    low, high = body_cut_range(fmt)
    count = max(low, min(high, int(count or low)))
    return tuple("body_%d" % (index + 1) for index in range(count))


def _as_lines(value):
    """문자열·줄 목록·줄 목록의 목록을 한 층 펼친 줄 목록으로."""
    if isinstance(value, str):
        text = _normalize_space(value)
        return [text] if text else []
    lines = []
    for item in value or ():
        if isinstance(item, (list, tuple)):
            lines.extend(_as_lines(item))
        else:
            text = _normalize_space(str(item or ""))
            if text:
                lines.append(text)
    return lines


def body_cut_count(source):
    """본론 컷 수 — 컷별 묶음이 있으면 그 수, 없으면 본론 줄 수로 정한다.

    B 형식은 4컷 고정(컷당 두 줄), A 형식은 3~4컷이다.
    """
    source = source or {}
    fmt = script_format(source)
    low, high = body_cut_range(fmt)
    per_cut = BODY_LINES_PER_CUT
    groups = source.get("body_lines") or source.get("body_cuts")
    if groups:
        return max(low, min(high, len(groups)))
    lines = _as_lines(source.get("story_lines") or source.get("story") or ())
    count = -(-len(lines) // per_cut)      # A: 두 줄이 한 컷 · B: 한 줄이 한 컷
    return max(low, min(high, count or low))


def gureum_cut_groups(source=None):
    """G 대본의 컷 자막 묶음 — [[첫 컷 줄들], [둘째 컷 줄들], ...].

    body_lines 가 컷 묶음이다(컷마다 한 줄 또는 두 줄). 컷이 하나도 없으면 빈 목록.
    """
    source = source or {}
    groups = [list(group or []) for group in (source.get("body_lines") or [])]
    intro = [str(line) for line in (source.get("intro_lines") or []) if str(line).strip()]
    return ([intro] if intro else []) + groups


def gureum_cut_count(source=None):
    """G 대본의 컷 수(4~7) — 본문 묶음 수 + 첫 컷."""
    groups = gureum_cut_groups(source)
    count = len(groups) or G_CUTS_MIN
    return max(G_CUTS_MIN, min(G_CUTS_MAX, count))


def gureum_beats(source=None):
    """G 대본의 컷 이름 — intro + body_1~body_(n-1) (n = 컷 수 4~7)."""
    count = gureum_cut_count(source)
    return ("intro",) + tuple("body_%d" % index for index in range(1, count))


def gureum_weights(beats=None):
    """G 대본의 컷별 초 — 컷당 G_CUT_SECONDS(5.5초), 총 길이는 20~45초 안으로 맞춘다.

    컷을 적게 쓰면 컷당 시간이 늘어나 읽을 여유가 생기고, 많이 쓰면 그대로 나간다.
    """
    count = len(tuple(beats or ())) or G_CUTS_MIN
    total = G_CUT_SECONDS * count
    if total and (total < G_MIN_SECONDS or total > G_MAX_SECONDS):
        total = max(G_MIN_SECONDS, min(G_MAX_SECONDS, total))
    per_cut = round(total / count, 3)
    return tuple(per_cut for _ in range(count))


def beats_for(source):
    """그 대본의 컷 이름 목록 — intro + 본론 + kill(+ linger).

    G 형식은 컷 수(4~7)에 따라 intro + body_1~body_(n-1) 이다.
    B 형식은 intro·body_1~4·kill(6컷)이다 — ⑥ kill 이 '내일 예고 + 유엠스포츠' 맺음이다.
    A 형식은 본론 3~4컷 + kill + linger.
    Q 형식은 두 컷뿐이다 — 명언(intro) · 오늘의 동작(brand).
    """
    fmt = script_format(source)
    if fmt == G_FORMAT:
        return gureum_beats(source)
    if fmt == M_FORMAT:
        return M_BEATS
    if fmt == Q_FORMAT:
        return Q_BEATS
    if fmt == B_FORMAT:
        return ("intro",) + body_beat_names(body_cut_count(source), fmt) + ("kill",)
    return (("intro",) + body_beat_names(body_cut_count(source), fmt)
            + ("kill", "linger"))


def beat_weights(beats=None, fmt="A"):
    """컷마다의 길이 비중(초). G 는 컷당 5.5초(4컷 22초 · 7컷 38.5초), B 6컷 30초, Q 2컷 13.5초."""
    if str(fmt).upper() == G_FORMAT:
        return gureum_weights(beats)
    if str(fmt).upper() == B_FORMAT:
        seconds = {"intro": B_INTRO_SECONDS, "kill": B_KILL_SECONDS,
                   "body_3": B_LATE_BODY_SECONDS, "body_4": B_LATE_BODY_SECONDS}
        return tuple(seconds.get(name, B_BODY_SECONDS) for name in (beats or BEATS))
    if str(fmt).upper() == M_FORMAT:
        seconds = {"intro": M_INTRO_SECONDS, "body_1": M_BODY_SECONDS,
                   "kill": M_KILL_SECONDS}
        return tuple(seconds.get(name, M_BODY_SECONDS) for name in (beats or M_BEATS))
    if str(fmt).upper() == Q_FORMAT:
        seconds = {"intro": Q_INTRO_SECONDS, "brand": Q_BRAND_SECONDS}
        return tuple(seconds.get(name, Q_BRAND_SECONDS) for name in (beats or Q_BEATS))
    weights = []
    for name in (beats or BEATS):
        if name == "intro":
            weights.append(INTRO_SECONDS)
        elif name == "kill":
            weights.append(KILL_SECONDS)
        elif name == "linger":
            weights.append(LINGER_SECONDS)
        else:
            weights.append(BODY_SECONDS)
    return tuple(weights)


def scene_total(beats=None, fmt="A"):
    """컷 구성에 따른 영상 길이 — G 4~7컷 22~38.5초, A 6컷 31초·7컷 36초, B 6컷 30초, Q 2컷 13.5초."""
    return round(sum(beat_weights(beats, fmt)), 3)


def beat_zoom(beats=None, index=0):
    """컷마다 Ken Burns 줌 강도 배율 — 킬 포인트 컷을 가장 세게 민다."""
    beats = tuple(beats or BEATS)
    name = beats[index] if 0 <= index < len(beats) else ""
    if name == "intro":
        return 0.7
    if name == "linger":
        return 0.6
    if name == "kill":
        return 1.3
    body = [item for item in beats if item.startswith("body_")]
    position = body.index(name) if name in body else 0
    if len(body) <= 1:
        return 1.0
    return round(0.85 + (0.35 * position) / (len(body) - 1), 3)


def align_beat_queries(queries, mood=None, story_query=None, fallback=None, beats=None):
    """검색어를 그 대본의 컷 수(intro·본론 3~5·kill·linger)에 정확히 맞춘다.

    6컷 데이터는 그대로 쓰고, 예전 데이터(다섯 개 = intro·build·story·kill·linger,
    네 개 = intro·build·kill·linger)는 빈 본론 자리에 스포츠 장면을 끼워 넣는다.
    그래서 kill·linger 사진이 한 칸씩 밀리는 일이 없다.
    """
    beats = tuple(beats or BEATS)
    total = len(beats)
    plan = [str(query or "").strip() for query in (queries or [])
            if str(query or "").strip()]
    mood_queries = MOOD_QUERIES.get(mood) or fallback or MOOD_QUERIES[DEFAULT_MOOD]
    story = _fresh_query([story_query or "", STORY_QUERY_BY_MOOD.get(mood) or "",
                          mood_queries[2]], plan) or mood_queries[2]
    if len(plan) == total:
        return plan
    if len(plan) == 5 and total == 6:      # 다섯 박자 → 본론 세 번째 자리에 한 장을 끼운다
        plan = plan[:3] + [story] + plan[3:]
    elif len(plan) == 4 and total == 6:    # 네 박자 → 본론 두 자리를 끼운다
        second = _fresh_query([mood_queries[3], mood_queries[4]], plan + [story])
        plan = plan[:2] + [story, second] + plan[2:]
    elif len(plan) == 2:                   # intro·kill 처럼 두 개만: 본론 자리를 끼운다
        plan = plan[:1] + [story] + plan[1:]
    # 모자란 본론 자리는 kill·linger 앞에 채운다(끝 두 칸은 언제나 kill·linger).
    while len(plan) < total:
        position = max(1, len(plan) - 2)
        spare = _fresh_query(mood_queries, plan) or story
        plan.insert(position, spare)
    return plan[:total]


# 컷마다 Ken Burns 줌 강도 배율 — 킬 포인트 컷을 가장 세게 민다.
BEAT_ZOOM = (0.7, 0.85, 1.0, 1.15, 1.3, 0.6)
# 빈 경기장·빈 관중석 사진은 쓰지 않는다(2026-12-15: 'stadium' 검색이 빈 의자를 데려옴).
EMPTY_VENUE_PHRASES = ("empty stadium", "empty arena", "empty seat", "empty seats",
                       "empty bleacher", "empty bleachers", "bleachers", "vacant stadium",
                       "vacant arena", "deserted stadium", "no crowd", "empty gym")
# 빈 경기장을 부르는 검색어 낱말 — 이런 검색어는 아예 쓰지 않는다.
EMPTY_VENUE_QUERY_WORDS = ("empty stadium", "empty arena", "empty seat", "empty seats",
                           "bleachers", "vacant stadium", "vacant arena", "deserted")
# 명언 검색어가 비었을 때 마지막으로 쓰는 스포츠 장면(사람이 움직이는 장면만).
ACT_FALLBACK_QUERIES = ("athlete training", "runner track",
                        "athlete gym bar", "athlete stretching mat",
                        "athlete competition", "athlete finish line",
                        "athlete locker room", "runner finish tape")


def mood_of(quote):
    """명언의 분위기 이름. 모르는 값이면 기본값."""
    mood = str((quote or {}).get("mood") or "").strip()
    return mood if mood in MOODS else DEFAULT_MOOD


def mood_bgm(quote):
    """그 분위기의 BGM 경로(저장소 기준 상대 경로)."""
    return MOODS[mood_of(quote)]["bgm"]


# ---------------------------------------------------------------------------
# 명언 데이터베이스 (실제 발언만. 화면 문구는 아래 번역문에서 잘라 쓴다)
# ---------------------------------------------------------------------------
# 각 항목
#   id       상태 파일에 남는 식별자
#   author   화면·설명란에 쓰는 이름 / author_en 영문 이름
#   role     한 줄 소개
#   mood     warm_piano · epic_orchestra · quiet_grit
#   original 원문. 확인된 원문이 없으면 빈 문자열
#   ko       번역 전문(설명란에 그대로 싣고, intro 컷에 그대로 올린다)
#   display  화면 intro 컷에 올릴 문구. 없으면 ko 전문을 쓴다. 아주 긴 명언만
#            문장이 끊기지 않는 선에서 앞뒤를 덜어 낸다(설명란은 ko 전문 그대로).
#   story    intro 명언의 뜻을 스포츠·훈련으로 이어 주는 6줄 — 본론 세 컷(body_1~3)에
#            두 줄씩 올린다(새로 쓴 연출 문구)
#   kill     본론을 받아 꽂히는 핵심 한 줄(새로 쓴 연출 문구)
#   context  이 말이 나온 자리(설명란 한 줄)
#   themes   결(설명·검색용)
#   queries  스포츠 장면 사진 검색어 여섯 개 — intro · body_1 · body_2 · body_3 · kill · linger 순서
#            (본론 컷 사진은 그 편 이야기가 말하는 운동과 같은 종목으로 고른다)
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
        "story": ("전반에 두 골을 내줬다.", "관중은 자리를 떴다.",
                  "선수들은 유니폼을 고쳐 입고", "하프라인을 다시 밟았다.",
                  "후반 45분을 버틴 팀에게", "기회는 한 번 왔다."),
        "kill": ("무너진 뒤에", "다시 서는 팀이 이긴다."),
        "context": "1941년 10월 29일 해로우 스쿨 연설. '결코 굴하지 마라'로 남은 문장.",
        "themes": ["perseverance", "courage", "resilience"],
        "queries": ("stadium tunnel players", "soccer player sprint",
                    "soccer players locker room", "soccer team huddle",
                    "soccer player tackle", "stadium floodlights night"),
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
        "story": ("러닝화 끈을 묶기 전이", "가장 무겁고 귀찮은 순간이다.",
                  "현관을 나서는 그 한 걸음이", "오늘 훈련의 절반이다.",
                  "한 발만 내딛으면", "나머지는 따라온다."),
        "kill": ("미룰수록 일은", "더 어려워진다."),
        "context": "세네카가 루킬리우스에게 보낸 편지 104번.",
        "themes": ["courage", "action", "fear"],
        "queries": ("running track dawn", "athlete lacing shoes",
                    "runner tying shoes", "athlete first step",
                    "sprinter starting blocks", "running track dusk"),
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
        "story": ("시간이 없다는 날에도", "스무 분이면 물에 들어간다.",
                  "짧은 세션도 흔적을 남기고", "몸은 그걸 기억한다.",
                  "그 스무 분이 쌓여", "기록이 된다."),
        "kill": ("짧은 건 시간이 아니라", "흘려보낸 하루다."),
        "context": "세네카 『삶의 짧음에 대하여』 첫머리.",
        "themes": ["time", "focus", "habit"],
        "queries": ("swimming pool lane", "swimmer training laps",
                    "swimmer freestyle stroke", "swimmer breathing stroke",
                    "swimmer racing dive", "swimmer flip turn"),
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
        "ko": "당신은 마음을 다스릴 수 있다. 바깥의 일은 그렇지 않다. 이것을 알면 "
              "힘이 생긴다.",
        "story": ("바람과 컨디션은 내 몫이 아니다.", "바벨의 무게도 정해져 있다.",
                  "그 앞에서 흔들리는 건", "내가 고를 수 있는 몫이다.",
                  "오늘 하기로 한 훈련을", "끝내는 일에만 집중한다."),
        "kill": ("내 안을 세우면", "바깥은 흔들어도 된다."),
        "context": "마르쿠스 아우렐리우스 『명상록』.",
        "themes": ["focus", "resilience", "mind"],
        "queries": ("gym weights dark", "powerlifting chalk",
                    "barbell squat set", "barbell chalk hands",
                    "barbell deadlift", "barbell rack lift"),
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
        "story": ("같은 루트 앞에서도", "표정이 갈린다.",
                  "누군가는 한계라 하고,", "누군가는 다음 목표라 한다.",
                  "벽은 그대로인데", "잡는 손의 힘이 달라진다."),
        "kill": ("사람을 가르는 건", "벽이 아니라 눈이다."),
        "context": "에픽테토스 『엥키리디온』 5장의 가르침.",
        "themes": ["mind", "resilience", "focus"],
        "queries": ("climbing wall gym", "climber training grip",
                    "climber grip strength", "climber chalk hands",
                    "climber summit reach", "climbing wall holds"),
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
        "story": ("경기에 지고, 몸이 안 따라주고,", "그만두고 싶은 날은 온다.",
                  "그런 날에도 트랙에 나오는 건", "상처 없는 몸이 아니다.",
                  "완벽해서 끝까지 남는", "사람은 없다."),
        "kill": ("무너진 자리에서", "다시 끈을 묶는 사람들."),
        "context": "헬렌 켈러의 수필 『낙천주의』(1903).",
        "themes": ["resilience", "hope", "courage"],
        "queries": ("running track sunrise", "runner stretching dawn",
                    "runner recovery run track", "runner tying shoes track",
                    "runner crossing finish", "runner warmup track"),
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
        "story": ("기록이 안 나오는 날이", "석 달을 넘긴 적도 있다.",
                  "그래도 매일 산에 오르면", "감각은 조금씩 돌아온다.",
                  "어두운 구간을 지나면", "능선 위로 해가 뜬다."),
        "kill": ("끝나지 않는", "슬럼프는 없다."),
        "context": "빅토르 위고 『레 미제라블』에 나오는 문장.",
        "themes": ["hope", "resilience", "time"],
        "queries": ("trail runner mountain", "trail runner climbing hill",
                    "trail runner ridge", "trail runner descending",
                    "runner mountain summit", "trail runner sunrise"),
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
        "story": ("마지막 라운드에 다리가 떨린다.", "링 위에서 혼자 버티는 시간.",
                  "그 라운드를 넘긴 선수는", "다음 경기에서 덜 흔들린다.",
                  "그 시간은 근육이 되고", "맷집으로 남는다."),
        "kill": ("견딘 밤들이", "다음을 견디게 한다."),
        "context": "니체 『우상의 황혼』 잠언 8번.",
        "themes": ["endurance", "resilience", "growth"],
        "queries": ("boxing gym heavy bag", "boxer training sweat",
                    "boxer sparring ring", "boxer corner rest",
                    "boxer punching bag", "boxing gym dark"),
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
        "story": ("새 동작은 열 번 넘어지고", "열한 번째에 다시 선다.",
                  "넘어질 때마다 착지가", "조금씩 달라진다.",
                  "넘어진 횟수가 그 동작을", "완성한다."),
        "kill": ("잘 실패하는 것도", "실력이다."),
        "context": "베케트의 산문 『Worstward Ho』(1983).",
        "themes": ["failure", "perseverance", "effort"],
        "queries": ("gymnastics gym chalk", "gymnast practice fall",
                    "gymnast landing mat", "gymnast balance beam routine",
                    "gymnast chalk hands", "gymnast training beam"),
        "title": "더 잘 실패해라",
        "keywords": ["실패", "재도전", "성장"],
    },
    {
        "id": "maya-defeats",
        "author": "마야 안젤로", "author_en": "Maya Angelou",
        "role": "미국 시인 · 작가",
        "mood": "warm_piano",
        "original": "You may encounter many defeats, but you must not be defeated.",
        "ko": "패배를 여러 번 겪어도, 패배자가 되지는 마라.",
        "story": ("예선에서 탈락한 날에도", "오늘 진 건 이 한 경기뿐이다.",
                  "기록판의 이름이 지워져도", "다음 트랙은 남아 있다.",
                  "내일 다시 서면 된다.", "그 한 걸음이 선수를 만든다."),
        "kill": ("지는 날은 있어도", "진 사람은 아니다."),
        "context": "마야 안젤로가 인터뷰에서 남긴 말.",
        "themes": ["failure", "resilience", "courage"],
        "queries": ("running track rain", "runner hill repeats",
                    "runner race start", "runner recovery walk",
                    "runner finish line", "runner rain training"),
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
        "story": ("점수 차가 벌어진 후반에도", "벤치를 보지 않고 공을 쫓는다.",
                  "그 순간의 선택이", "그 사람을 보여 준다.",
                  "편할 때의 실력은 반쪽,", "힘들 때가 나머지다."),
        "kill": ("버티는 순간이", "그 사람의 가치다."),
        "context": "마틴 루서 킹 『사랑의 힘』(1963)의 한 구절.",
        "themes": ["courage", "purpose", "pressure"],
        "queries": ("soccer player warmup", "team huddle pitch",
                    "soccer player defense", "soccer player pressing",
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
        "story": ("타고난 것만 믿으면", "한 번의 슬럼프에 멈춘다.",
                  "매일 같은 시간에 나가", "같은 동작을 되풀이한 사람은 다르다.",
                  "그 시간이 쌓이면", "기록으로 돌아온다."),
        "kill": ("끝까지 남는 건", "재능이 아니라 땀이다."),
        "context": "에디슨이 1903년 인터뷰에서 한 말.",
        "themes": ["effort", "discipline", "perseverance"],
        "queries": ("gym weights floor", "athlete sweat towel",
                    "barbell squat rack", "athlete water break",
                    "heavy barbell squat", "barbell deadlift gym"),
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
        "ko": "자전거처럼, 계속 움직여야 넘어지지 않는다.",
        "story": ("몸이 무거운 날 하루를 쉬면", "다시 타기가 두 배 힘들다.",
                  "짧게라도 페달을 밟으면", "리듬은 살아난다.",
                  "중심은 서 있을 때가 아니라", "움직일 때 잡힌다."),
        "kill": ("멈추는 순간", "중심부터 잃는다."),
        "context": "아인슈타인이 1930년 아들 에두아르에게 보낸 편지.",
        "themes": ["action", "perseverance", "habit"],
        "queries": ("cycling road sunrise", "cyclist climbing hill",
                    "cyclist pedaling road", "cyclist cornering road",
                    "cyclist sprint finish", "cyclist group ride"),
        "title": "움직여야 넘어지지 않는다",
        "keywords": ["계속", "중심", "전진"],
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
        "story": ("자세 영상만 백 개 저장해도", "몸은 한 뼘도 안 바뀐다.",
                  "물에 들어가 팔을 뻗어 봐야", "어디가 막히는지 안다.",
                  "오늘 한 번의 입수가", "백 번의 영상보다 낫다."),
        "kill": ("아는 것과 하는 것", "그 사이가 전부다."),
        "context": "괴테 『빌헬름 마이스터의 편력시대』.",
        "themes": ["action", "discipline", "effort"],
        "queries": ("swimming pool blocks", "swimmer underwater turn",
                    "swimmer freestyle lane", "swimmer push off wall",
                    "swimmer touch wall", "swimmer lane pool"),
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
        "story": ("체격이 작은 선수도", "마지막까지 노를 놓지 않는다.",
                  "그 한 번의 스퍼트가", "상대 리듬을 먼저 무너뜨린다.",
                  "힘은 팔이 아니라", "포기하지 않겠다는 마음에서 온다."),
        "kill": ("끝까지 젓는 쪽이", "이긴다."),
        "context": "간디가 1920년 『영 인디아』에 쓴 글 '칼의 교리'.",
        "themes": ["courage", "resilience", "mind"],
        "queries": ("rowing river dawn", "rower training erg",
                    "rower oars water", "rower race start",
                    "rowing race sprint", "rowing team boat"),
        "title": "의지에서 나오는 힘",
        "keywords": ["의지", "힘", "버팀"],
    },
    {
        "id": "wooden-do",
        "author": "존 우든", "author_en": "John Wooden",
        "role": "농구 감독 · NCAA 10회 우승",
        "mood": "warm_piano",
        "original": "Do not let what you cannot do interfere with what you can do.",
        "ko": "할 수 없는 것이 할 수 있는 일을 가로막게 하지 마라.",
        "story": ("비가 와서 코트를 못 쓰는 날", "실내에서 자유투 백 개를 던진다.",
                  "안 되는 이유를 세는 대신", "되는 일을 먼저 고른다.",
                  "그 하루가 쌓이면", "못 하던 일이 줄어든다."),
        "kill": ("오늘 할 수 있는 일", "하나면 충분하다."),
        "context": "존 우든 감독이 선수들에게 남긴 말.",
        "themes": ["focus", "growth", "effort"],
        "queries": ("basketball gym morning", "basketball free throws",
                    "basketball free throw practice", "basketball player dribble drill",
                    "basketball layup drill", "basketball hoop net"),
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
        "story": ("첫 하프 마라톤에서", "15km 지점에 멈춰 섰다.",
                  "그날 알게 된 건 한계였고,", "숨은 아직 남아 있었다.",
                  "다시 뛰기 시작하면", "그 선은 지워진다."),
        "kill": ("멈춘 자리도", "다음 출발점이다."),
        "context": "정주영 현대그룹 창업자의 말로 널리 알려진 문장.",
        "themes": ["perseverance", "courage", "action"],
        "queries": ("marathon start line", "runner early miles",
                    "runner long run road", "runner water station",
                    "runner final stretch", "runner finish tape"),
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
        "story": ("체력이 바닥난 마지막 시위,", "손끝이 흔들린다.",
                  "한 번 더 당기겠다는 마음이", "화살을 앞으로 보낸다.",
                  "과녁을 맞히는 건", "기술이 아니라 각오다."),
        "kill": ("끝까지 당기는 쪽이", "살아 돌아온다."),
        "context": "이순신 장군의 『난중일기』에 남은 말.",
        "themes": ["courage", "risk", "purpose"],
        "queries": ("archery range dawn", "archer drawing bow",
                    "archer steady aim", "archer aiming target",
                    "arrow hitting target", "archer releasing arrow"),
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
        "display": "나는 인생에서 계속, 계속, 또 계속 실패했다. 그래서 내가 성공한 것이다.",
        "story": ("결승슛을 놓친 밤에도", "다음 날 새벽 다시 던졌다.",
                  "지워지지 않는 기록 위에", "성공도 그만큼 쌓였다.",
                  "숫자를 세는 동안에도", "그는 코트에 있었다."),
        "kill": ("실패한 밤들이", "지금의 그를 만들었다."),
        "context": "나이키 'Failure' 광고에서 자신의 실패 기록을 직접 읊은 문장.",
        "themes": ["failure", "perseverance", "effort"],
        "queries": ("basketball player dribbling", "basketball training",
                    "basketball buzzer shot", "basketball player free throw",
                    "basketball game dunk", "basketball player shooting"),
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
        "ko": "나는 실패를 받아들일 수 있다. 누구나 무언가에 실패한다. "
              "하지만 시도하지 않는 것은 받아들일 수 없다.",
        "story": ("기록이 깎일까 봐 미루면", "성장도 멈춘다.",
                  "일단 코트에 올라가 부딪혀야", "내가 뭘 못하는지 안다.",
                  "넘어진 자리는", "다음 동작의 출발점이다."),
        "kill": ("실패는 괜찮다,", "안 하는 것만 문제다."),
        "context": "조던이 여러 인터뷰에서 되풀이한 말.",
        "themes": ["failure", "courage", "action"],
        "queries": ("basketball player defense", "basketball training",
                    "basketball court practice", "basketball player hustle",
                    "basketball player jump shot", "basketball player dribbling"),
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
        "ko": "어떤 사람은 일이 일어나길 바란다. 어떤 사람은 일어나길 빌기만 하고, "
              "어떤 사람은 일어나게 만든다.",
        "story": ("말만 하는 사람과", "오늘 이미 공을 들고 나선 사람.",
                  "한 달 뒤 둘은", "완전히 다른 선수가 된다.",
                  "바라는 사람은 기다리고,", "만드는 사람은 오늘 움직인다."),
        "kill": ("바람은 말로 끝나고,", "결과는 손에 남는다."),
        "context": "조던이 자신의 훈련 태도를 설명하며 남긴 말.",
        "themes": ["action", "discipline", "effort"],
        "queries": ("basketball player tunnel", "basketball training",
                    "basketball player shooting practice", "basketball player early workout",
                    "basketball game dunk", "basketball player dribbling"),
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
        "story": ("야유가 쏟아지는 자유투 라인.", "숨이 차오른다.",
                  "그 자리에서 숨을 고르는 사람은", "압박을 연습으로 쓴다.",
                  "많이 던져 본 사람만", "그 순간 조용해진다."),
        "kill": ("압박이 클수록", "더 높이 오른다."),
        "context": "코비가 압박을 대하는 태도를 설명하며 한 말.",
        "themes": ["courage", "pressure", "resilience"],
        "queries": ("basketball player tunnel", "basketball training",
                    "basketball free throw line", "basketball player focus",
                    "basketball game dunk", "basketball player shooting"),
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
        "story": ("동료들이 일어나기 전 새벽,", "셔츠는 이미 땀에 젖어 있었다.",
                  "아무도 보지 않는 시간이", "차이를 만든다.",
                  "그 새벽이 쌓여", "우승이 된다."),
        "kill": ("변명하는 순간", "그 하루는 사라진다."),
        "context": "코비가 '맘바 멘탈리티'를 설명할 때 자주 쓴 문장.",
        "themes": ["effort", "discipline", "perseverance"],
        "queries": ("basketball gym dawn", "basketball training",
                    "basketball empty gym", "basketball player gym alone",
                    "basketball game dunk", "basketball player shooting"),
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
        "ko": "훈련의 모든 순간이 싫었다. 하지만 나는 말했다. 그만두지 마. 지금 고통을 "
              "견디고, 남은 인생을 챔피언으로 살아.",
        "story": ("아무도 보지 않는 새벽 훈련은", "즐겁지도, 짧지도 않다.",
                  "그래서 거기서 그만두는 사람이", "대부분이다.",
                  "견딘 사람만 링에 오래 선다.", "그게 실력의 차이다."),
        "kill": ("그만두지 않은 사람이", "결국 챔피언이다."),
        "context": "알리가 훈련을 견디며 스스로에게 한 말.",
        "themes": ["endurance", "effort", "perseverance"],
        "queries": ("boxing gym", "boxer training",
                    "boxer roadwork running", "boxer skipping rope",
                    "boxing match ring", "boxer punching bag"),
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
        "story": ("큰 부상보다 먼저 무너뜨리는 건", "매일 흘려 넘긴 준비다.",
                  "미뤄 둔 작은 관리,", "대충 감은 붕대가",
                  "경기장에서 제일 먼저", "그 손목을 놓는다."),
        "kill": ("큰 산은 그대로여도", "돌은 뺄 수 있다."),
        "context": "알리가 어려움의 정체를 짚으며 남긴 말.",
        "themes": ["focus", "patience", "habit"],
        "queries": ("boxing gym", "boxer training",
                    "boxer wrapping hands", "boxer hand wraps",
                    "boxing match ring", "boxer punching bag"),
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
        "story": ("연패 끝에 라켓을 내리고 싶던 밤.", "다음 날 다시 코트에 섰다.",
                  "그 반복이 우승 횟수를", "결국 바꿔 놓았다.",
                  "이긴 경기보다 진 경기에서", "더 배웠다고 그녀는 말한다."),
        "kill": ("다시 일어선 횟수가", "진짜 기록이다."),
        "context": "2012년 US오픈 우승 직후 인터뷰에서 한 말.",
        "themes": ["resilience", "failure", "perseverance"],
        "queries": ("tennis player rally", "tennis training",
                    "tennis player baseline", "tennis player footwork",
                    "tennis serve", "tennis player backhand"),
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
        "story": ("숨이 턱까지 차오르는 마지막 바퀴,", "다들 속도를 줄인다.",
                  "그 지점에서 보폭을", "한 뼘 더 넓힌다.",
                  "그 한 뼘을 견딘 몸이", "다음 기록을 만든다."),
        "kill": ("그 한 걸음이", "한계를 옮긴다."),
        "context": "배니스터가 4분의 벽을 깬 뒤 한 말.",
        "themes": ["endurance", "effort", "resilience"],
        "queries": ("running track dusk", "runner mid race",
                    "runner track final lap", "runner grit face",
                    "runner final sprint", "runner track finish"),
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
        "story": ("삼십 킬로를 넘기면", "몸보다 마음이 먼저 꺾인다.",
                  "그 지점을 지나야", "다른 사람이 된다.",
                  "그 너머는 말로", "배울 수 없다."),
        "kill": ("그 벽을 넘은 사람만", "다른 삶을 산다."),
        "context": "자토펙이 마라톤의 의미를 설명하며 한 말.",
        "themes": ["endurance", "journey", "running"],
        "queries": ("marathon road dawn", "runner early miles",
                    "runner snow training", "marathon runner uphill",
                    "runner final stretch", "marathon finish line runner"),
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
        "story": ("양말 공을 차던 아이는", "매일 벽을 향해 패스를 반복했다.",
                  "화려함의 바탕은", "지독한 기본기였다.",
                  "재능은 시작일 뿐이고,", "나머지는 연습이다."),
        "kill": ("기본은 지루하다.", "그 지루함이 전부다."),
        "context": "펠레가 성공의 조건을 정리해 남긴 말.",
        "themes": ["effort", "love", "perseverance"],
        "queries": ("soccer player dribbling", "soccer training",
                    "soccer player juggling ball", "soccer player first touch",
                    "soccer match goal", "soccer player celebration"),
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
        "story": ("큰 무대를 앞둔 날에도", "모래주머니를 차고 뛰었다.",
                  "꿈은 결심으로 끝나지 않고", "그 뒤의 하루들로 자란다.",
                  "자기 절제가 쌓인 만큼", "무대가 가까워진다."),
        "kill": ("꿈은 말한 날이 아니라", "지킨 날에 온다."),
        "context": "오언스가 꿈과 노력에 대해 남긴 말.",
        "themes": ["discipline", "dream", "effort"],
        "queries": ("athletics track", "sprinter start",
                    "sprinter sandbag training", "sprinter drive phase",
                    "sprint race finish", "sprinter finish tape"),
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
        "ko": "어떤 것에도 한계를 정할 수 없다. 더 크게 꿈꿀수록 더 멀리 간다.",
        "story": ("생일에도 크리스마스에도", "그는 물속에 있었다.",
                  "한계는 남이 그어 둔 선이고,", "기록은 매일 다시 썼다.",
                  "꿈이 큰 만큼", "레인이 길어졌다."),
        "kill": ("한계는 정하는 순간", "생긴다."),
        "context": "펠프스가 올림픽을 앞두고 한 말.",
        "themes": ["dream", "limits", "courage"],
        "queries": ("swimmer butterfly stroke", "swimmer training",
                    "swimmer pool training", "swimmer underwater glide",
                    "swimming race dive", "swimmer lane pool"),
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
              "재능을 넘어서는 노력을 한다.",
        "story": ("왼발 오른발 슈팅 천 개를", "매일 반복했다.",
                  "그 시간이 하나하나", "실력 위에 쌓였다.",
                  "지금도 마지막까지", "훈련장에 남는다."),
        "kill": ("재능을 넘어선 만큼", "프로로 선다."),
        "context": "가디언 단독 인터뷰(2019)에서 호날두를 보며 한 말.",
        "themes": ["effort", "discipline", "growth"],
        "queries": ("soccer player dribbling", "soccer training",
                    "soccer player shooting practice", "soccer player finishing drill",
                    "soccer match goal", "soccer player celebration"),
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
        "story": ("기술 백 개를 훑는 건", "겉멋일 뿐이다.",
                  "기본 동작 하나를 만 번 밟아야", "몸이 기억한다.",
                  "어제보다 조금 더 정확하게", "같은 동작을 다시 밟는다."),
        "kill": ("하나를 깊게 파는", "사람이 강하다."),
        "context": "이소룡이 반복의 힘을 설명하며 남긴 말.",
        "themes": ["discipline", "repetition", "effort"],
        "queries": ("martial arts dojo", "martial arts training",
                    "martial arts stance training", "martial arts repetition drill",
                    "martial arts kick", "martial arts punch bag"),
        "title": "한 동작을 1만 번",
        "keywords": ["반복", "기본기", "깊이"],
    },
]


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
                if next_unit.startswith(("못하", "않", "아니", "것이", "것은", "줄", "듯", "데",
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


def wrap_balanced(text, max_chars=MAX_LINE_CHARS, max_lines=MAX_KILL_LINES):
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


PRESS_PORTRAIT_HINTS = (
    "press conference", "press photo", "news agency", "getty", "reuters",
    "associated press", "afp", "epa images", "portrait of", "headshot",
    "official portrait", "press release",
)


def _looks_press_or_portrait(*hints):
    """언론사·인물 초상 사진으로 보이는 후보를 거른다(기준 v2 [4] 이미지 규칙)."""
    text = " ".join(str(hint or "") for hint in hints).lower()
    return any(hint in text for hint in PRESS_PORTRAIT_HINTS)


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
            if _looks_press_or_portrait(title, creator):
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
        if _looks_press_or_portrait(
                page.get("title", ""),
                re.sub(r"<[^>]+>", " ", meta.get("Categories", {}).get("value", ""))):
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


def search_stock_photos(query, count=4, timeout=15, all_sources=False):
    """무료 스톡에서 세로 사진 후보를 찾는다(키가 없으면 Commons로 내려간다).

    all_sources=True 면 첫 소스가 답을 했더라도 나머지 소스까지 함께 본다. 한 소스의
    후보가 모두 '한 종목'·'운동 장면' 필터에서 떨어졌을 때 다른 소스 후보를 얻으려는
    것으로, 부르는 쪽(prepare_act_photos)이 결국 쓸 사진이 없을 때만 쓴다.
    """
    query = str(query or "").strip()
    if not query:
        return []
    keys = (("Pexels", _pexels_portrait),
            ("Unsplash", _unsplash_portrait),
            ("Pixabay", _pixabay_portrait))
    if all_sources:
        found = []
        for name, fetcher in keys:
            images = fetcher(query, count, timeout=timeout)
            if images:
                print("[Stock] %s '%s' %d장" % (name, query, len(images)))
                found.extend(images)
        if found:
            return found
        for name, fetcher in (("Openverse", _openverse_portrait),
                              ("Commons", search_commons)):
            images = fetcher(query, count, timeout=max(timeout + 10, 25))
            if images:
                print("[Stock] %s '%s' %d장" % (name, query, len(images)))
                found.extend(images)
        if not found:
            print("[Stock] '%s' 사진 없음" % query)
        return found
    for name, fetcher in keys:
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
    """검색어를 2~4단어의 짧은 동작 키워드로 다듬는다(문장형·추상어 방지).

    첫 컷의 "close up"은 부위 클로즈업을 부르는 핵심 말이라 잘라 내지 않는다
    (2026-12-16 벤치마킹: 첫 프레임은 몸의 그 부위가 화면을 채운다).
    """
    text = str(query or "").lower()
    text = re.sub(r"['’]s\b", "", text)
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    closeup = " ".join(text.split()).startswith(("close up", "closeup"))
    words = [word for word in text.split() if word not in STOCK_QUERY_STOPWORDS]
    if not words:
        return "close up" if closeup else ""
    if closeup:
        words = [word for word in words if word not in ("close", "up", "closeup")]
        return "close up " + " ".join(words[:max_words])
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
            fresh, _off_topic = _drop_off_topic(fresh, candidate)
            if fresh:
                picked.append(fresh[0])
                used.add(fresh[0]["url"])
                break
    return picked[:count]


def image_matches_query(image, query):
    """사진의 제목·태그가 검색어와 실제로 맞물리는지 본다.

    키 없는 경로(Openverse·Commons)는 검색어와 무관한 사진(가령 '기찻길', '무지개')을
    섞어 돌려주기 때문에, 검색어의 핵심 단어가 하나도 안 나오면 버린다.
    'gym'·'run'·'bar'처럼 짧지만 핵심인 세 글자 낱말도 검사에 넣는다.
    """
    words = [word for word in re.split(r"\W+", str(query or "").lower())
             if len(word) >= 3 and word not in STOCK_QUERY_STOPWORDS]
    if not words:
        return True
    haystack = (str(image.get("alt") or "") + " " + str(image.get("tags") or "")).lower()
    # 'training' 같은 꾸밈말만 스친 사진은 버리고, 검색어의 핵심 낱말을 본다.
    distinctive = [word for word in words if word not in GENERIC_QUERY_WORDS]
    return any(word in haystack for word in (distinctive or words))


def image_is_sports(image):
    """사진이 실제 운동·경기 장면인지 본다.

    alt·태그에 스포츠 낱말이 하나도 없으면 도시·건물·풍경 사진으로 보고 버린다.
    ('gym window dawn' → 모스크바 시가지처럼 검색어 단어만 스쳐 통과하던 사진 차단)
    """
    haystack = (str(image.get("alt") or "") + " " + str(image.get("tags") or "")).lower()
    if not haystack.strip():
        return False
    if any(phrase in haystack for phrase in NON_ACTION_PHRASES):
        return any(word in haystack for word in ACTION_WORDS)
    # 스포츠 낱말이 있어도 도시·건물·풍경이 주인 사진(경기장 스카이라인 등)은 버린다.
    if any(word in haystack for word in SCENERY_WORDS) \
            and not any(word in haystack for word in ACTION_WORDS):
        return False
    return any(word in haystack for word in SPORT_WORDS)


def _photo_haystack(image):
    """사진 설명(alt·태그)을 낱말 단위 문자열로 — ' head ' 처럼 경계를 붙여 비교한다."""
    return _words(str(image.get("alt") or "") + " " + str(image.get("tags") or ""))


def _has_action_word(image):
    """사진 설명에 운동 동작 낱말이 있는가(kill·linger 컷 필수 조건)."""
    haystack = _photo_haystack(image)
    return any((" " + word + " ") in haystack for word in ACTION_WORDS)


def _is_object_only(image):
    """장비만 늘어선 사진인가 — 라켓이 쌓인 매장, 운동화 선반, 트로피 진열 등."""
    haystack = _photo_haystack(image)
    return any((" " + phrase + " ") in haystack for phrase in OBJECT_ONLY_PHRASES)


def _is_empty_venue(image):
    """빈 경기장·빈 관중석 사진인가 — 자막이 올라갈 자리에 사람이 없는 사진은 뺀다."""
    haystack = _photo_haystack(image)
    return any((" " + phrase + " ") in haystack for phrase in EMPTY_VENUE_PHRASES)


def closeup_query(query):
    """첫 컷 검색어에 'close up'을 붙인다 — 인기 채널은 첫 프레임을 부위 클로즈업으로 채운다.

    이미 close up·closeup 이 들어 있으면 그대로 둔다.
    """
    text = str(query or "").strip()
    if not text:
        return text
    low = text.lower()
    if "close up" in low or "closeup" in low or "close-up" in low:
        return text
    return "close up " + text


def sanitize_queries(queries, fallback=None):
    """빈 경기장을 부르는 검색어를 걸러 낸다(남는 자리는 쓰지 않는다)."""
    fallback = tuple(fallback or ACT_FALLBACK_QUERIES)
    kept = []
    for query in queries or ():
        text = str(query or "").strip()
        if not text:
            continue
        low = " " + re.sub(r"[^a-z0-9]+", " ", text.lower()).strip() + " "
        if any(word in low for word in EMPTY_VENUE_QUERY_WORDS):
            continue
        kept.append(text)
    return kept or list(fallback[:1])


def _has_brand_word(image):
    """상표가 설명에 찍혀 있는가(Wilson·HEAD·Babolat …). 낱말 단위로만 본다."""
    haystack = _photo_haystack(image)
    return any((" " + word + " ") in haystack for word in BRAND_WORDS)


# 컷 이름 → 사진 번호. 2026-12-16부터 사진은 컷마다 한 장(1:1)이다.
# 예전에는 사진 세 장으로 6~7컷을 채우면서 body_2 가 kill 사진을 쓰는 바람에
# '동작' 자막이 '결과' 사진 위에 깔렸다 — 그 어긋남을 없앤다.
BEAT_PHOTO_ORDER = ("intro", "body_1", "body_2", "body_3", "body_4", "kill", "linger")


def photo_slot(beat):
    """그 컷이 사진을 받아 오는 자리 — 컷 이름 그대로(컷마다 한 장).

    prepare_act_photos 는 이 자리마다 그 컷의 검색어로 사진 한 장을 찾는다.
    """
    name = str(beat or "")
    return name or "intro"


def photo_index(beat):
    """그 컷에 깔 사진 번호(photos 목록의 자리) — 컷 순서와 1:1.

    intro 0 · body_1..body_4 1~4 · kill 5 · linger 6. Q 형식은 명언 0 · 오늘의 동작 1.
    """
    name = str(beat or "")
    if name == "brand":        # Q 형식의 '오늘의 동작' 컷 — 두 번째 사진
        return 1
    if name in BEAT_PHOTO_ORDER:
        return BEAT_PHOTO_ORDER.index(name)
    if name.startswith("body_"):
        try:
            return max(1, int(name.split("_", 1)[1]))
        except (IndexError, ValueError):
            return 1
    return 0


def photo_slots(beats):
    """그 대본이 사진을 찾아야 할 자리 목록(중복 없이, 컷 순서대로)."""
    slots = []
    for beat in beats or ():
        slot = photo_slot(beat)
        if slot not in slots:
            slots.append(slot)
    return slots


def beat_photo(photos, beat):
    """컷 하나에 깔 사진 — photo_index 가 고른 자리의 사진."""
    index = photo_index(beat)
    return photos[index] if 0 <= index < len(photos) else None


def photo_segments(beats):
    """[(사진 이름, 시작 컷, 끝 컷), ...] — 사진 한 장이 덮는 자막 컷 구간.

    컷마다 사진이 한 장이므로 구간도 컷 수만큼 생긴다(1:1). 같은 자리가 이어지면
    한 구간으로 묶어 클립을 한 번만 만든다.
    """
    segments = []
    keys = []
    for index, beat in enumerate(beats or ()):
        key = photo_index(beat)
        if segments and keys[-1] == key:
            segments[-1] = (segments[-1][0], segments[-1][1], index)
        else:
            label = photo_slot(beat) + ("#%d" % (key + 1) if key else "")
            segments.append((label, index, index))
            keys.append(key)
    return segments


def segment_seconds(seconds, segments):
    """사진 구간마다의 길이 — 그 안의 자막 컷 길이를 더한다."""
    return [round(sum(seconds[start:end + 1]), 3) for _, start, end in segments]


def _segment_zoom(beats, start, end):
    """사진 한 장이 덮는 구간의 줌 강도 — 그 구간 컷들의 평균."""
    values = [beat_zoom(beats, index) for index in range(start, end + 1)]
    return round(sum(values) / len(values), 3)


def _words(text):
    """소문자로 바꾸고 글자가 아닌 문자를 공백으로 바꾼 '단어 단위' 문자열."""
    return " " + re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()).strip() + " "


def sports_in_text(text):
    """텍스트에 이름으로 나온 종목 키 집합(예: {'baseball'})."""
    haystack = _words(text)
    found = set()
    for sport, keywords in SPORT_KEYWORDS.items():
        if any((" " + word + " ") in haystack for word in keywords):
            found.add(sport)
    return found


def image_matches_sport(image, query):
    """검색어가 잡은 종목과 사진 설명(alt·url·태그)의 종목이 어긋나면 False.

    검색어가 'baseball batting'인데 결과 설명에 'golfer'만 있으면 다른 종목 사진이므로 뺀다.
    사진이 어느 종목인지 설명하지 않으면(종목 낱말 없음) 판단하지 않고 통과시키고,
    검색어가 종목을 잡지 않았으면('athlete training') 늘 통과시킨다.
    """
    wanted = sports_in_text(query)
    if not wanted:
        return True
    text = " ".join(str(image.get(key) or "") for key in ("alt", "url", "tags"))
    shown = sports_in_text(text)
    return bool(wanted & shown) if shown else True


def _script_sport(queries):
    """대본 검색어들이 가리키는 종목 — 가장 많이 나온 종목 하나(동률이면 그 묶음).

    'home run'처럼 한 검색어에만 스치는 낱말(run)이 종목을 흔들지 않게 다수결로 정한다.
    """
    counts = {}
    for query in queries or ():
        for sport in sports_in_text(query):
            counts[sport] = counts.get(sport, 0) + 1
    if not counts:
        return set()
    top = max(counts.values())
    return {sport for sport, seen in counts.items() if seen == top}


def _photo_sport(image):
    """사진 설명(alt·url·태그)에 이름으로 나온 종목 집합."""
    return sports_in_text(" ".join(str(image.get(key) or "") for key in ("alt", "url", "tags")))


def _photo_fits_sport(image, wanted):
    """사진이 그 대본의 종목과 어긋나지 않는지 본다.

    대본이 종목을 정했으면(baseball) 사진이 '다른 종목'을 이름으로 달고 있을 때만 뺀다.
    사진 설명에 종목이 없으면(스타디움·트랙처럼 종목을 말하지 않는 장면) 판단하지 않고 쓴다.
    """
    if not wanted:
        return True
    shown = _photo_sport(image)
    return bool(wanted & shown) if shown else True


def _inside_words(needle, haystack):
    """낱말 단위로 들어 있는지 — ' head ' 처럼 경계를 붙여 본다('headband' 통과)."""
    return (" " + str(needle or "").strip() + " ") in haystack


def _query_words(query):
    return _words(query)


def _photo_off_topic(image, query):
    """검색어가 부르지 않은 다른 운동(요가·필라테스·명상·스트레칭) 사진인가.

    2026-12-16 지적: '러닝·심박수' 편에 공원 요가 사진(Noval Gani, 40237583)이 깔렸다.
    alt 에 yoga 가 있어도 SPORT_WORDS 에 걸려 '운동 사진'으로 통과했기 때문이다.
    규칙은 하나다 — 검색어가 그 낱말을 직접 부르지 않았는데 사진 설명에 있으면 뺀다.
    """
    haystack = _photo_haystack(image)
    if not haystack.strip():
        return False
    asked = _query_words(query)
    for word in OFF_TOPIC_STUDIO_WORDS:
        if _inside_words(word, haystack) and not _inside_words(word, asked):
            return True
    if any(_inside_words(word, asked) for word in RUNNING_QUERY_WORDS):
        for word in RUNNING_CONFLICT_WORDS:
            if _inside_words(word, haystack) and not _inside_words(word, asked):
                return True
    return False


def _drop_off_topic(images, query):
    """후보 목록에서 다른 운동 사진을 빼고 (남은 사진, 뺀 사진) 을 돌려준다."""
    kept, dropped = [], []
    for item in images or ():
        (dropped if _photo_off_topic(item, query) else kept).append(item)
    return kept, dropped


def _sporty_candidate(images, candidate, used, wanted=(), require_action=False):
    """후보 목록에서 그 자리에 쓸 사진을 고른다(검색어와 맞물리는 것 → 운동 장면).

    (관련 사진, 예비 운동 사진) 두 값을 돌려준다. wanted 는 그 대본의 종목 집합으로,
    다른 종목을 달고 있는 사진은 후보에서 뺀다. 장비 진열 사진·상표 노출 사진은
    어느 자리에도 쓰지 않고, require_action 이면 운동 동작 낱말이 있는 사진만 쓴다
    (kill·linger 컷).
    """
    fresh = [item for item in images
             if item.get("url") and item["url"] not in used
             and not _is_object_only(item)
             and not _has_brand_word(item)
             and not _is_empty_venue(item)
             and _photo_fits_sport(item, wanted)
             and (not require_action or _has_action_word(item))]
    # 검색어가 부르지 않은 다른 운동(요가·필라테스·명상·스트레칭) 사진은 어느 자리에도 쓰지 않는다.
    fresh, off_topic = _drop_off_topic(fresh, candidate)
    if off_topic:
        print("[Photo] '%s' — 다른 운동 사진 %d장을 걸렀습니다: %s"
              % (candidate, len(off_topic),
                 " | ".join(str(item.get("alt") or "")[:40] for item in off_topic[:2])),
              flush=True)
    related = [item for item in fresh
               if image_matches_query(item, candidate) and image_is_sports(item)]
    sporty = [item for item in fresh if image_is_sports(item)]
    return (related[0] if related else None), (sporty[0] if sporty else None)


def _search_stock_more(query, count=4, timeout=15):
    """다른 스톡 소스까지 함께 찾는다(첫 소스 후보가 모두 필터에서 떨어졌을 때).

    테스트에서 search_stock_photos 를 세 인자짜리 가짜 함수로 바꿔도 그대로 돌도록
    all_sources 인자를 못 받으면 조용히 빈 목록으로 물러난다.
    """
    try:
        return search_stock_photos(query, count, timeout=timeout, all_sources=True)
    except TypeError:
        return []


def _donor_photo(photos, index):
    """빈 자리에 재사용할 사진 — 다른 자리에서 이미 찾은 사진 가운데 가장 가까운 것.

    사진을 하나도 못 찾은 자리를 검정 배경으로 두지 않기 위한 안전장치다. 같은 대본의
    사진이라 종목이 같고(한 영상 한 종목), 다른 소스에서 다시 찾는 것보다 확실하다.
    """
    order = sorted((other for other in range(len(photos))
                    if photos[other]), key=lambda other: abs(other - index))
    return photos[order[0]] if order else None


def fill_act_photos(photos):
    """사진이 빈 자리를 다른 컷 사진으로 채운다. 한 장도 없으면 만들지 않고 멈춘다.

    검정 배경(사진 없는 컷)으로 영상을 내보내지 않기 위한 마지막 관문이다.
    같은 대본의 사진을 그대로 쓰므로 종목이 섞이지 않는다.
    """
    filled = [dict(photo) if photo else None for photo in photos or ()]
    for index in range(len(filled)):
        if filled[index]:
            continue
        donor = _donor_photo(filled, index)
        if donor:
            filled[index] = dict(donor)
            print("[Photo] %d번째 자리: 사진이 없어 다른 컷 사진으로 채웁니다 — %s"
                  % (index + 1, donor.get("credit") or "-"), flush=True)
    if not any(filled):
        raise ValueError("배경 사진을 한 장도 구하지 못했습니다 — 검정 배경 영상은 만들지 않습니다")
    return filled


def prepare_act_photos(script, timeout=25, queries=None):
    """이 대본의 배경 사진을 컷마다 한 장씩 고른다(1:1).

    B 6컷이면 사진도 6장이다. 사진 자리마다 그 컷의 검색어를 쓴다(한 자리에 검색어가
    여럿이면 첫 검색어가 비었을 때 다음 것을 본다).
    후보 설명에 다른 종목이 찍혀 있으면(baseball 검색 → golfer 사진) 후보에서 빼고,
    그래도 남는 사진이 없으면 ① 일반 스포츠 예비 검색어 ② 같은 검색어를 다른 스톡
    소스에서 더 찾기 ③ 이미 찾은 다른 컷 사진 재사용 순서로 채운다.
    어느 자리도 사진 없이(검정 배경으로) 남기지 않는 것이 원칙이다.
    """
    beats = beats_for(script)
    plan = sanitize_queries(queries or script.get("queries") or script.get("act_queries") or [])
    plan = align_beat_queries(plan, mood=script.get("mood"),
                              fallback=ACT_FALLBACK_QUERIES, beats=beats)
    if plan:
        # 첫 사진은 부위 클로즈업 — "무엇에 대한 영상인지"를 글자보다 그림으로 먼저 보여 준다.
        plan[0] = closeup_query(plan[0])
    slots = photo_slots(beats)
    # 대본 전체가 고른 종목 — 짧게 다듬은 검색어가 종목 낱말을 잃어도 이 값으로 지킨다.
    wanted = _script_sport(plan)
    slot_queries = {}
    for beat, query in zip(beats, plan):
        text = str(query or "").strip()
        if text:
            slot_queries.setdefault(photo_slot(beat), []).append(text)
    photos, used = [], set()
    for index, slot in enumerate(slots):
        own_queries = slot_queries.get(slot) or []
        own_chain = []
        for query in own_queries:
            own_chain.extend(candidate for candidate in stock_query_chain(query)
                             if candidate not in own_chain)
        spare_chain = [candidate for candidate in stock_query_chain(
            ACT_FALLBACK_QUERIES[index % len(ACT_FALLBACK_QUERIES)])
            if candidate not in own_chain]
        image, fallback = None, None
        # kill·linger 컷은 '동작하는' 사진만 깐다(장비 진열·상표 사진 금지).
        # Q 형식(짧은 명언)은 두 컷 모두 사진 한 장이 화면을 가득 채우므로 두 자리 다 동작 사진만 쓴다.
        need_action = slot in ("kill", "linger") or script_format(script) == Q_FORMAT
        for candidate in own_chain + spare_chain:
            found, sporty = _sporty_candidate(
                search_stock_photos(candidate, 4, timeout=timeout),
                candidate, used, wanted=wanted, require_action=need_action)
            if found:
                image = found
                break
            if fallback is None and sporty:
                fallback = sporty
        if image is None:
            # 1차 소스 후보가 전부 필터에서 떨어졌을 수 있다 — 다른 소스까지 함께 본다.
            for candidate in own_chain + spare_chain:
                found, sporty = _sporty_candidate(
                    _search_stock_more(candidate, 4, timeout),
                    candidate, used, wanted=wanted, require_action=need_action)
                if found:
                    image = found
                    break
                if fallback is None and sporty:
                    fallback = sporty
        image = image or fallback
        if image:
            used.add(image["url"])
        photos.append(image)
    # 그래도 빈 자리는 이 대본에서 이미 찾은 사진을 그대로 쓴다(검정 배경 금지).
    for index, slot in enumerate(slots):
        if photos[index]:
            continue
        donor = _donor_photo(photos, index)
        if donor:
            photos[index] = dict(donor)
            print("[Photo] %s 사진: 새 사진을 못 찾아 다른 컷 사진을 그대로 씁니다 — %s"
                  % (slot, donor.get("credit") or "-"), flush=True)
    found = sum(1 for photo in photos if photo)
    print("[Photo] %d/%d장 사진: %s" % (
        found, len(slots),
        ", ".join((photo or {}).get("credit", "-") for photo in photos)))
    for slot, photo in zip(slots, photos):
        if not photo:
            print("[Photo] %s 사진: 운동 장면 사진을 하나도 찾지 못했습니다" % slot)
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


def quote_for(day=None, recent=(), recent_authors=(), recent_moods=()):
    """그날 쓸 명언 하나.

    날짜로 회전 순서를 정하고, 최근에 쓴 명언(id)·인물(author)·분위기(mood)를 피한다.
    조건을 다 만족하는 명언이 없으면 분위기 → 인물 순서로 조건을 풀고, 그래도 없으면
    id만 피한다. 블로그 글과는 무관하다(명언 영상 단독 파이프라인).
    """
    day = day or today_kst()
    recent = {str(item) for item in (recent or ()) if item}
    authors = {str(item) for item in (recent_authors or ()) if item}
    moods = {str(item) for item in (recent_moods or ()) if item}
    total = len(QUOTES)
    start = day.toordinal() % total

    def rotated():
        for offset in range(total):
            yield QUOTES[(start + offset) % total]

    # (인물 피하기, 분위기 피하기)를 엄격한 쪽부터 푼다.
    # 금지 단어가 든 백업 항목은 어떤 경우에도 고르지 않는다(기준 v2 [4]).
    for avoid_authors, avoid_moods in ((True, True), (True, False), (False, False)):
        for quote in rotated():
            if script_banned_words(quote):
                continue
            if quote["id"] in recent:
                continue
            if avoid_authors and quote["author"] in authors:
                continue
            if avoid_moods and mood_of(quote) in moods:
                continue
            return quote
    for quote in rotated():      # 최근 것만 남았다면 회전 순서대로 하나
        if quote["id"] not in recent and not script_banned_words(quote):
            return quote
    for quote in rotated():
        if not script_banned_words(quote):
            return quote
    return QUOTES[start]


def quote_for_mood(mood, day=None, recent=(), recent_authors=()):
    """지정한 분위기 안에서 그날 쓸 명언 하나."""
    if mood not in MOODS:
        raise SystemExit("알 수 없는 mood: " + str(mood))
    pool = [quote for quote in QUOTES
            if mood_of(quote) == mood and not script_banned_words(quote)]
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
    """발행 해시태그. B 형식(실용 정보)에는 '운동명언'을 달지 않는다(2026-12-14)."""
    practical = str((quote or {}).get("format") or "A").strip().upper() in ("B", G_FORMAT)
    base = ["운동정보", "생활운동", "유엠스포츠"] if practical else [
        "운동명언", "동기부여", "유엠스포츠"]
    tags = []
    for tag in list((quote or {}).get("keywords") or []) + base:
        tag = re.sub(r"\s+", "", str(tag or "").replace("#", ""))
        if tag and tag not in tags:
            tags.append(tag)
    return tags[:limit]


def _script_published_texts(source):
    """대본에서 발행물로 나가는 텍스트만 모은다(제목·자막·설명란 재료·키워드·태그).

    프롬프트 지시문이나 내부 메모는 발행물이 아니므로 보지 않는다.
    """
    source = source or {}
    return (
        source.get("title"), source.get("ko"), source.get("screen"),
        source.get("quote"), source.get("story"), source.get("body_lines"),
        source.get("story_lines"), source.get("kill"), source.get("kill_lines"),
        source.get("answer"), source.get("pose"), source.get("muscles"),
        source.get("context"), source.get("keywords"), source.get("tags"),
        source.get("author"), source.get("role"),
        source.get("hook_lines"), source.get("hook"),
        source.get("caption_lines"),
    )


def script_banned_words(source):
    """대본에서 발행물로 나가는 텍스트만 모아 금지 단어를 찾는다(기준 v2 [4])."""
    return find_banned_words(*_script_published_texts(source))


def script_exaggerations(source):
    """대본에서 발행물로 나가는 텍스트만 모아 과장·공포 표현을 찾는다(기준 v3, 2026-12-19)."""
    return find_exaggerations(*_script_published_texts(source))


def script_brand_spelling(source):
    """대본에서 발행물로 나가는 텍스트에 영문 브랜드 표기(thUMbs)가 있으면 찾는다(기준 v3, 2026-12-19).

    표면에는 '엄지'·'엄지발가락'·'유엠스포츠'처럼 자연스러운 한국어만 쓴다.
    """
    return brand_spelling_problems(*_script_published_texts(source))


def quote_screen(quote):
    """화면 intro 컷에 올리는 명언 전문. 항목에 display 가 있으면 그 문구."""
    return _normalize_space(quote.get("display") or quote.get("ko") or "")


def fit_quote_lines(text, max_chars=MAX_LINE_CHARS, max_lines=MAX_BUILD_LINES):
    """명언 전문을 줄로 나눈다. 한 글자도 잘라내면 ValueError(반토막 금지)."""
    text = _normalize_space(text)
    if not text:
        return []
    lines = wrap_balanced(text, max_chars, max_lines)
    if _normalize_space(" ".join(lines)) != text:
        raise ValueError("명언이 %d줄 안에 다 들어가지 않습니다: %s" % (max_lines, text))
    return lines


def _cheer_lines(source):
    """마지막 컷의 응원 문구. 영문 UM SPORTS 휘호와 겹치는 한글 "유엠스포츠"는 뺀다.

    명언 항목에 cheer_lines 가 없으면 기본 응원 문구 한 줄만 쓴다.
    """
    lines = []
    for raw in source.get("cheer_lines") or []:
        text = str(raw).strip()
        if not text or text.replace(" ", "") == KO_WORDMARK:
            continue
        text = _normalize_space(text.replace(KO_WORDMARK, " ")).strip(" ·,")
        if text:
            lines.append(text)
    return lines or list(DEFAULT_CHEER_LINES)

def _field_lines(value, max_chars, max_lines):
    """명언 항목의 화면 줄(문자열 또는 줄 묶음)을 정리한다.

    데이터는 사람이 끊은 줄을 그대로 쓴다. 한 줄이 너무 길면 그 줄만 다시 나눈다.
    """
    if isinstance(value, str):
        raw = [_normalize_space(value)] if value.strip() else []
    else:
        raw = [_normalize_space(str(item)) for item in (value or ()) if str(item).strip()]
    lines = []
    for line in raw:
        if len(line) <= max_chars:
            lines.append(line)
            continue
        lines.extend(wrap_balanced(line, max_chars, max_lines))
    if len(lines) > max_lines:      # 넘치면 잘라내지 않고 알린다(글자가 사라지면 안 된다)
        raise ValueError("화면 문구가 %d줄을 넘습니다: %s" % (max_lines, " / ".join(lines)))
    return lines


def body_cut_lines(lines, cuts=len(BODY_BEATS)):
    """본론 자막 줄을 본론 컷 수만큼 나눈다(6줄 → 2·2·2, 남는 줄은 앞 컷부터)."""
    lines = [str(line) for line in (lines or []) if str(line).strip()]
    if not lines:
        return [[] for _ in range(cuts)]
    size, extra = divmod(len(lines), cuts)
    groups, cursor = [], 0
    for index in range(cuts):
        take = size + (1 if index < extra else 0)
        groups.append(lines[cursor:cursor + take])
        cursor += take
    return groups


def line_limits(source):
    """형식별 화면 규격 — (본론 한 줄 자수, 본론 한 컷 줄 수, kill 한 줄 자수, kill 줄 수).

    M 형식은 컷마다 한 줄(8~16자)이고, B 형식은 컷마다 두 줄(줄당 8~12자), ⑥ kill 은 한 줄이다.
    G 형식은 컷마다 두 줄까지 — 한 줄 길이는 렌더 안전 상한만 둔다.
    """
    fmt = script_format(source)
    if fmt == G_FORMAT:
        return G_TEXT_CHARS, G_MAX_LINES_PER_CUT, G_TEXT_CHARS, G_MAX_LINES_PER_CUT
    if fmt == M_FORMAT:
        return M_LINE_CHARS, 1, M_LINE_CHARS, 1
    if fmt == B_FORMAT:
        return B_STORY_LINE_CHARS, 2, B_KILL_LINE_CHARS, B_MAX_KILL_LINES
    if fmt == Q_FORMAT:
        return Q_BRAND_LINE_CHARS, 1, Q_BRAND_LINE_CHARS, Q_BRAND_LINES
    return STORY_LINE_CHARS, BODY_LINES_PER_CUT, KILL_LINE_CHARS, MAX_KILL_LINES


def quote_kill_text(quote):
    """kill 컷 문구를 한 줄 문자열로(제목·목록·설명용)."""
    _, _, kill_chars, kill_lines = line_limits(quote)
    return _normalize_space(" ".join(_field_lines(quote.get("kill"), kill_chars, kill_lines)))


def body_groups(source, beats=None):
    """본론 컷별 줄 목록. 컷별 묶음이 있으면 그대로, 없으면 본론 줄을 나눈다.

    B 형식은 한 컷에 한 줄(12~15자), A 형식은 한 컷에 두 줄이다.
    """
    beats = tuple(beats or beats_for(source))
    story_chars, per_cut, _, _ = line_limits(source)
    count = len([name for name in beats if name.startswith("body_")])
    given = list(source.get("body_lines") or source.get("body_cuts") or ())
    if given:
        groups = [_field_lines(group, story_chars, per_cut)
                  for group in given[:count]]
        return groups + [[] for _ in range(count - len(groups))]
    lines = _field_lines(source.get("story_lines") or source.get("story") or (),
                         story_chars, per_cut * count)
    return body_cut_lines(lines, count)


def quote_script(quote):
    """명언 항목 → 렌더링용 스크립트 dict.

    컷 한 흐름(6~7컷):
        intro   인물 이름(+직함·출전)과 명언 전문(ko). 반으로 자르지 않는다.
        body_1~N 그 명언이 스포츠에서 왜 진짜인지 이어 가는 본론(3~4컷, 컷당 두 줄 내외)
        kill   이야기를 받아 꽂히는 핵심 한 줄(1~3줄)
    """
    mood = mood_of(quote)
    preset = MOODS[mood]
    build = quote_screen(quote)
    story_chars, _, kill_chars, kill_count = line_limits(quote)
    kill_lines = _field_lines(quote.get("kill"), kill_chars, kill_count)
    kill = _normalize_space(" ".join(kill_lines))
    build_lines = fit_quote_lines(build, MAX_LINE_CHARS, MAX_BUILD_LINES)
    beats = beats_for(quote)
    bodies = body_groups(quote, beats)
    story_lines = [line for group in bodies for line in group]
    cheer_lines = _cheer_lines(quote)
    queries = align_beat_queries(quote.get("queries") or MOOD_QUERIES[mood],
                                 mood=mood, story_query=STORY_QUERY_BY_MOOD[mood],
                                 beats=beats)
    script = {
        "id": quote.get("id", ""),
        "format": quote.get("format") or "A",
        "answer": quote.get("answer", ""),
        "pose": quote.get("pose", ""),
        "muscles": quote.get("muscles", ""),
        "quote": quote.get("ko", ""),
        "screen": build,
        "build": build,
        # 상단 고정 제목(AI가 쓴 두 줄 훅). 없으면 그릴 때 이미 있는 문구에서 뽑는다.
        "hook_lines": _pinned_given(quote),
        # 구름이 지정 대본(G)이면 캡션 3줄을 그대로 쓴다 — 한 글자도 고치지 않는다.
        "source": quote.get("source") or "",
        "caption_lines": [str(line) for line in quote.get("caption_lines") or []
                          if str(line).strip()],
        "story": _normalize_space(" ".join(story_lines)),
        "kill": kill,
        "build_lines": list(build_lines),
        "story_lines": list(story_lines),
        "body_lines": [list(group) for group in bodies],
        # B 의 ①상황은 두 줄을 그대로 쓴다(없으면 ko 를 나눈다).
        "intro_lines": [str(line) for line in quote.get("intro_lines") or []
                        if str(line).strip()],
        "kill_lines": list(kill_lines),
        "cheer_lines": list(cheer_lines),
        # 화면에 올린 명언 전문(설명란·메타데이터에 그대로 남긴다).
        "quote_lines": list(build_lines),
        # --script 로 만든 예전 스크립트와 같은 이름도 채워 둔다.
        "part1_lines": list(build_lines),
        "part2_lines": list(kill_lines),
        "author": quote.get("author", ""),
        "author_en": quote.get("author_en", ""),
        "role": quote.get("role", ""),
        "original": quote.get("original", ""),
        "context": quote.get("context", ""),
        "title": quote.get("title") or _normalize_space(kill or build),
        "keywords": list(quote.get("keywords") or []),
        "themes": list(quote.get("themes") or []),
        "mood": mood,
        "mood_label": preset["label"],
        "bgm": preset["bgm"],
        "tone": {key: preset[key] for key in ("eq", "colorbalance", "zoom", "vignette")},
        # M·B 는 운동 정보라 '운동명언·동기부여' 태그를 붙이지 않는다.
        "tags": [tag for tag in quote_tags(quote)
                 if script_format(quote) not in (M_FORMAT, B_FORMAT)
                 or tag not in ("운동명언", "동기부여")],
        "beats": list(beats),
        "queries": list(queries[:len(beats)]),
        "act_queries": list(queries[:len(beats)]),
        "photo_queries": list(queries[:len(beats)]),
    }
    # 예전 키(body_1_lines~body_3_lines)도 그대로 둔다(본론이 더 많으면 뒤에 이어 붙인다).
    for index, group in enumerate(bodies, start=1):
        script["body_%d_lines" % index] = list(group)
    return script


def _sentence_lines(text, max_chars=MAX_LINE_CHARS, max_lines=MAX_BUILD_LINES,
                    strict=False):
    """직접 만든 문구를 줄로 나눈다. strict 면 한 글자도 잘리지 않아야 한다."""
    text = _normalize_space(text)
    if not text:
        return []
    lines = wrap_balanced(text, max_chars, max_lines)
    if strict and _normalize_space(" ".join(lines)) != text:
        raise ValueError("문구가 %d줄 안에 다 들어가지 않습니다: %s" % (max_lines, text))
    return lines


def load_script(path):
    """--script JSON: 직접 만든 문구. 명언 풀과 같은 모양이면 그대로 쓴다."""
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("script must be a JSON object: " + path)
    if str(data.get("format") or "").upper() in (G_FORMAT, "GUREUM") and data.get("cuts"):
        # 구름이 지정 대본(컷 4~7개 · 컷당 두 줄까지 · 캡션 3줄) — 한 글자도 고치지 않고 싣는다.
        quote, problems = gureum_from_payload(data, day=today_kst(),
                                              slot=data.get("slot") or "manual")
        if problems:
            print("[Script] 지정 대본 문제: " + " / ".join(problems), flush=True)
        return quote_script(quote)
    if (data.get("cuts") and not (data.get("build") or data.get("screen") or data.get("quote"))
            and str(data.get("format") or "").upper() not in (M_FORMAT, B_FORMAT)):
        # format 없이 cuts 네 줄만 있는 파일도 구름이 지정 대본으로 읽는다.
        quote, problems = gureum_from_payload(data, day=today_kst(),
                                              slot=data.get("slot") or "manual")
        if problems:
            print("[Script] 지정 대본 문제: " + " / ".join(problems), flush=True)
        return quote_script(quote)
    if str(data.get("format") or "").upper() == M_FORMAT and data.get("cuts"):
        # 오전 12초 한 동작(3컷) 대본 — 검사기·프롬프트와 같은 모양.
        quote, problems = action_from_payload(data, day=today_kst(), slot="manual")
        if problems:
            print("[Script] 규격 경고: " + " / ".join(problems), flush=True)
        return quote_script(quote)
    if str(data.get("format") or "").upper() == B_FORMAT and data.get("cuts"):
        # 6컷 대본(cuts)을 그대로 받는다 — 검사기·프롬프트와 같은 모양.
        quote, problems = practical_from_payload(data, day=today_kst(), slot="manual")
        if problems:
            print("[Script] 규격 경고: " + " / ".join(problems), flush=True)
        return quote_script(quote)
    build = data.get("build") or data.get("screen") or data.get("quote") or ""
    if isinstance(build, (list, tuple)):
        build = " ".join(str(line) for line in build)
    if not build and data.get("quote_lines"):
        build = " ".join(str(line) for line in data["quote_lines"])
    if not build:
        raise ValueError("script has no quote: " + path)
    data["screen"] = _normalize_space(build)
    data.setdefault("build", data["screen"])
    data["build_lines"] = _sentence_lines(build, MAX_LINE_CHARS, MAX_BUILD_LINES)
    # 형식을 먼저 정한다 — 아래 줄 규격(B 는 한 줄 한 컷)이 형식을 본다.
    if not data.get("format"):
        # 한 컷에 한 줄씩 적어 둔 대본만 B(4컷 간증)로 본다. 여러 줄짜리 예전 대본은 A 로 둔다.
        groups = data.get("body_cuts") or data.get("body_lines") or []
        snug = bool(groups) and all(isinstance(group, (list, tuple)) and len(group) == 1
                                    for group in groups)
        data["format"] = B_FORMAT if snug else "A"
    kill = data.get("kill") or ""
    story_chars, per_cut, kill_chars, kill_count = line_limits(data)
    data["kill_lines"] = _field_lines(kill, kill_chars, kill_count)
    data["kill"] = _normalize_space(" ".join(data["kill_lines"]))
    story = data.get("story") or data.get("story_lines") or ()
    cuts = body_cut_count(data)
    data["story_lines"] = _field_lines(story, story_chars, per_cut * cuts)
    given_bodies = data.get("body_cuts") or data.get("body_lines") or []
    if len(given_bodies) == cuts:
        bodies = [_field_lines(group, story_chars, per_cut)
                  for group in given_bodies]
    else:
        bodies = body_cut_lines(data["story_lines"], cuts)
    data["body_lines"] = [list(group) for group in bodies]
    for index, group in enumerate(bodies, start=1):
        data["body_%d_lines" % index] = list(group)
    data["quote_lines"] = data["build_lines"]
    data["part1_lines"] = data["build_lines"]
    data["part2_lines"] = data["kill_lines"]
    # --script 로 직접 적은 훅(hook / hook_lines)이 있으면 그대로 쓴다.
    data["hook_lines"] = _pinned_given(data)
    data.setdefault("format", "B" if str(data.get("answer") or "").strip() else "A")
    data.setdefault("quote", data["screen"])
    data.setdefault("title", _normalize_space(data["kill"] or data["screen"]))
    data.setdefault("tags", [])
    data.setdefault("keywords", [])
    for key in ("author", "author_en", "role", "original", "context"):
        data.setdefault(key, "")
    mood = data.get("mood") if data.get("mood") in MOODS else DEFAULT_MOOD
    data["mood"] = mood
    queries = data.get("queries") or data.get("act_queries") or []
    queries = align_beat_queries(queries, mood=mood, fallback=ACT_FALLBACK_QUERIES,
                                 beats=beats_for(data))
    data["queries"] = list(queries)
    data["act_queries"] = list(queries)
    data["photo_queries"] = list(queries)
    data["mood_label"] = MOODS[mood]["label"]
    data.setdefault("bgm", MOODS[mood]["bgm"])
    data.setdefault("tone", {key: MOODS[mood][key]
                            for key in ("eq", "colorbalance", "zoom", "vignette")})
    if not data.get("author"):
        data["author"] = ""
    return data


def youtube_title(script, limit=95):
    """제목 = "{핵심 명언} — {인물}"."""
    core = _normalize_space(script.get("title") or " ".join(script.get("quote_lines") or []))
    author = _normalize_space(script.get("author") or "")
    title = (core + " — " + author) if author else core
    return re.sub(r"\s+", " ", title)[:limit]


DISCLAIMER = "※ 일반적인 운동 정보이며 의학적 판단을 대신하지 않습니다."
# 설명란 마지막 조용한 연결 한 줄 (기준 v2 [3]). 노골적인 링크 노출은 하지 않는다.
PROFILE_LINK_LINE = "자세한 제품 정보는 프로필 링크에서 확인해 주세요."
# 숏폼 유입을 블로그·자사몰과 구분해 재기 위한 추적값(기준 v2 [5]).
# 채널·인스타 프로필의 대표 링크 주소에 이 값을 붙인다(설명란에 링크를 늘어놓지는 않는다).
PROFILE_LINK_UTM = "utm_source=shorts&utm_medium=social&utm_campaign=shorts-profile"


def tracked_profile_url(base=None):
    """프로필 대표 링크 주소에 숏폼 UTM 을 붙인다. 기준 주소가 없으면 빈 문자열.

    주소는 저장소 환경변수 SHORTS_PROFILE_URL 로 넣는다
    (예: https://umsports.kr).
    """
    base = str(base or os.environ.get("SHORTS_PROFILE_URL") or "").strip()
    if not base:
        return ""
    joiner = "&" if "?" in base else "?"
    return base + joiner + PROFILE_LINK_UTM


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


def b_caption_lines(script):
    """B 형식 캡션 — ①~⑤를 그대로 옮기고 프로필 링크로 맺는다.

    설명란만 읽어도 해결법을 알 수 있게 다섯 컷을 모두 넣는다(2026-12-16).
    ⑥ 내일 예고는 영상에서만 보여 준다.
    """
    rows = []
    intro = [str(line).strip() for line in (script.get("intro_lines") or [])
             if str(line).strip()]
    if not intro:
        intro = _field_lines([script.get("ko") or ""], B_INTRO_CHARS, 2)
    if intro:
        rows.append(" ".join(intro))
    for group in (script.get("body_lines") or [])[:4]:
        text = _normalize_space(" ".join(str(line) for line in group if str(line).strip()))
        if text:
            rows.append(text)
    return [line for line in rows + [PROFILE_LINK_LINE] if line]


def caption_tag_list(script, limit=3):
    """캡션 해시태그 — 핵심 낱말 두엇 + 유엠스포츠, 3개까지."""
    tags = []
    for tag in list(script.get("keywords") or []) + [KO_WORDMARK]:
        tag = re.sub(r"\s+", "", str(tag or "").replace("#", ""))
        if tag and tag not in tags:
            tags.append(tag)
    return tags[:limit]


def gureum_caption_lines(script):
    """G 형식 캡션 — 구름이가 준 3줄을 한 글자도 고치지 않는다.

    캡션이 없으면 화면 컷 네 줄에서 앞 세 줄을 그대로 옮긴다(지어내지 않는다).
    """
    lines = [str(line).strip() for line in (script.get("caption_lines") or [])
             if str(line).strip()]
    if lines:
        return lines[:G_CAPTION_LINES]
    rows = [str(line).strip() for line in (script.get("intro_lines") or [])
            if str(line).strip()]
    for group in script.get("body_lines") or []:
        for line in group or []:
            text = str(line).strip()
            if text:
                rows.append(text)
    return rows[:G_CAPTION_LINES]


def build_caption(script):
    """SNS(인스타·페북·스레드) 캡션.

    B 형식: 3줄(훅·행동·프로필 링크) + 해시태그 3개. 사진 출처·면책은 넣지 않는다.
    Q 형식(짧은 명언): 명언 두 줄 +”— 인물” · 맺음말 · 프로필 링크 + 해시태그 3개.
    A 형식(명언, 점검용): 예전처럼 인용·인물·키워드·태그·사진 출처를 모두 넣는다.
    """
    if script_format(script) == Q_FORMAT:
        blocks = []
        lines = [str(line).strip() for line in (script.get("lines") or []) if str(line).strip()]
        quote = _normalize_space(" ".join(lines) or script.get("quote") or "")
        author = _normalize_space(script.get("author") or "")
        if quote:
            text = "\u201c" + quote + "\u201d"
            if author:
                text += "\n— " + author
            blocks.append(text)
        brand = _normalize_space(" ".join(script.get("brand_lines") or []))
        if brand:
            blocks.append(brand + " — " + KO_WORDMARK)
        signoff = _normalize_space(" ".join(script.get("signoff_lines") or []))
        if signoff:
            blocks.append(signoff)
        blocks.append(PROFILE_LINK_LINE)
        tags = caption_tag_list(script)
        if tags:
            blocks.append(" ".join("#" + tag for tag in tags))
        return "\n\n".join(block for block in blocks if block).strip()
    if script_format(script) == G_FORMAT:
        # 구름이 지정 대본: 캡션 3줄 그대로. 링트·해시태그를 덧붙이지 않는다.
        return "\n".join(gureum_caption_lines(script)).strip()
    if script_format(script) == M_FORMAT:
        blocks = []
        intro = _normalize_space(" ".join(script.get("intro_lines") or []))
        body = _normalize_space(" ".join((script.get("body_lines") or [[]])[0]
                                         if script.get("body_lines") else []))
        kill = _normalize_space(" ".join(script.get("kill_lines") or []))
        rows = [line for line in (intro, body, kill) if line]
        if rows:
            blocks.append("\n".join(rows))
        blocks.append(PROFILE_LINK_LINE)
        tags = caption_tag_list(script)
        if tags:
            blocks.append(" ".join("#" + tag for tag in tags))
        return "\n\n".join(block for block in blocks if block).strip()
    if script_format(script) == B_FORMAT:
        blocks = ["\n".join(b_caption_lines(script))]
        tags = caption_tag_list(script)
        if tags:
            blocks.append(" ".join("#" + tag for tag in tags))
        return "\n\n".join(block for block in blocks if block).strip()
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
    blocks.append(PROFILE_LINK_LINE)
    return "\n\n".join(block for block in blocks if block).strip()


def build_description(script):
    """유튜브 설명란 = SNS 캡션 + 맨 아래 사진 출처·면책 한 줄.

    사진 출처와 면책 문구는 유튜브 설명란 바닥에만 둔다(2026-12-15 지적).
    Q 형식(짧은 명언)은 운동 정보가 아니라서 면책 없이 사진 출처만 붙인다.
    """
    caption = build_caption(script)
    fmt = script_format(script)
    if fmt == Q_FORMAT:      # Q(수동 명언)만 면책 없이 사진 출처만 붙인다
        credits = []
        for image in script.get("images") or []:
            credit = str(image.get("credit") or "").strip()
            if credit and credit not in credits:
                credits.append(credit)
        return caption + ("\n\n" + " | ".join(credits) if credits else "")
    if fmt not in (B_FORMAT, M_FORMAT, G_FORMAT):
        return caption
    credits = []
    for image in script.get("images") or []:
        credit = str(image.get("credit") or "").strip()
        if credit and credit not in credits:
            credits.append(credit)
    tail = []
    if credits:
        tail.append(" | ".join(credits))
    tail.append(DISCLAIMER)
    return caption + "\n\n" + "\n".join(tail)


def build_youtube_description(script, description=None, state_file=None, links_file=None,
                              fetch=None):
    """유튜브 설명란 = 맨 위 링크 두 줄 + 빈 줄 + 설명란 본문(build_description).

    링크 두 줄은 설명란 첫 줄에 온다(2026-12-17 대표님 지시). 인스타 릴스·
    페이스북 릴스·스레드 본문에는 링크가 눌리지 않고 글자만 남으므로 그쪽은
    링크 없는 build_caption 을 그대로 쓴다.
    """
    body = str(description if description is not None
               else build_description(script) or "").strip()
    links = series_link_lines(state_file=state_file, links_file=links_file, fetch=fetch)
    if not links:
        return body
    return "\n".join(links) + "\n\n" + body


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


def _draw_tracked(draw, center_x, center_y, text, font, fill, tracking=0.0,
                  stroke_width=0, stroke_fill=None):
    """자간(tracking)을 직접 적용해 가운데 정렬로 한 줄을 그린다."""
    widths = [draw.textlength(char, font=font) for char in text]
    total = sum(widths) + tracking * max(len(text) - 1, 0)
    x = center_x - total / 2
    for char, width in zip(text, widths):
        draw.text((x, center_y), char, font=font, fill=fill, anchor="lm",
                  stroke_width=stroke_width, stroke_fill=stroke_fill)
        x += width + tracking
    return total


def _line_color(value, default=(255, 255, 255, 255)):
    """줄별 글자 색 — (r, g, b[, a]) 튜플 또는 '#RRGGBB'/'#RRGGBBAA' 문자열."""
    if not value:
        return default
    if isinstance(value, str):
        text = value.strip().lstrip("#")
        if len(text) not in (6, 8):
            return default
        try:
            parts = [int(text[index:index + 2], 16) for index in range(0, len(text), 2)]
        except ValueError:
            return default
    else:
        try:
            parts = [int(part) for part in value]
        except (TypeError, ValueError):
            return default
    if len(parts) == 3:
        parts.append(255)
    if len(parts) < 3:
        return default
    return tuple(max(0, min(255, part)) for part in parts[:4])


def subtitle_text_width(width=WIDTH, box=True):
    """자막 글자가 쓸 수 있는 폭 — 박스가 있으면 좌우 여백+박스 여백까지 뺀다.

    유튜브 쇼츠는 오른쪽에 좋아요·댓글·공유 버튼이 세로로 떠 있다. 자막 박스가 그 자리를
    침범하지 않도록, 글자 폭과 박스 폭을 모두 SAFE_MARGIN_X(140px) 안에 가둔다
    (2026-12-16: 긴 자막이 오른쪽 버튼 위까지 차던 문제).
    """
    limit = width - 2 * SAFE_MARGIN_X
    if box:
        limit -= 2 * SUBTITLE_BOX_PAD_X
    return max(240, limit)


def render_overlay(layer, out_path, width=WIDTH, height=HEIGHT):
    """자막 한 장(투명 PNG). layer = lines · eyebrow · sub · watermark · center · 크기 범위.

    line_colors 로 줄마다 색을 따로 줄 수 있다(상단 고정 제목: 1줄 흰색, 2줄 시안).
    저장소에 동봉한 Pretendard ExtraBold로 그리므로 로컬과 GitHub Actions가 같은
    글자를 쓰고, 그림자는 PIL 가우시안 블러로 부드럽게 깐다.
    watermark(@umsportskorea)는 글자 블록과 무관하게 오른쪽 아래에 작게 그린다.
    """
    from PIL import Image, ImageDraw, ImageFilter

    lines = [str(line).strip() for line in layer.get("lines") or [] if str(line).strip()]
    line_colors = [_line_color(value) for value in (layer.get("line_colors") or [])]
    quote_lines = [str(line).strip() for line in layer.get("quote_lines") or []
                   if str(line).strip()]
    eyebrow = str(layer.get("eyebrow") or "").strip()
    sub = str(layer.get("sub") or "").strip()
    watermark = str(layer.get("watermark") or "").strip()
    if not (lines or quote_lines or eyebrow or watermark):
        raise ValueError("자막이 비어 있습니다")

    center = float(layer.get("center", QUOTE_CENTER_Y))
    max_size = int(layer.get("max_size", MAX_FONT_SIZE))
    min_size = int(layer.get("min_size", MIN_FONT_SIZE))
    sub_size = int(layer.get("sub_size") or SUB_SIZE)
    measure = lambda text, size: _load_font(size).getlength(text)  # noqa: E731
    text_width = subtitle_text_width(width, box=bool(layer.get("box")))
    size = fit_font_size(lines or [eyebrow], width=text_width,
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
        color = line_colors[index] if index < len(line_colors) else (255, 255, 255, 255)
        rows.append((line, font, color, tracking, gap, size))
    if quote_lines:
        quote_size = fit_font_size(
            quote_lines, width=width - 2 * SAFE_MARGIN_X,
            minimum=int(layer.get("quote_min_size", INTRO_QUOTE_MIN_FONT)),
            maximum=int(layer.get("quote_max_size", INTRO_QUOTE_MAX_FONT)),
            measure=measure)
        quote_font = _load_font(quote_size)
        quote_leading = int(round(quote_size * 1.42))
        quote_tracking = -round(quote_size * 0.012, 2)
        for index, line in enumerate(quote_lines):
            gap = 38 if index == 0 else quote_leading - quote_size
            rows.append((line, quote_font, (255, 255, 255, 242), quote_tracking,
                         gap, quote_size))
    if sub:
        # "— 인물" 같은 귀속 줄은 본문보다 작게 붙인다(Q 형식·작은 출처 표기).
        rows.append((sub, _load_font(sub_size), (238, 238, 238, 225), 1.6,
                     32 if sub_size < SUB_SIZE else 40, sub_size))

    total = sum(row[5] + row[4] for row in rows)
    cursor = height * center - total / 2

    layer_image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    shadow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer_image)
    shadow_draw = ImageDraw.Draw(shadow)
    # 밝은 사진 위에서도 읽히도록 글자 테두리를 두를 수 있다(상단 고정 제목).
    stroke = max(0, int(layer.get("stroke") or 0))
    stroke_fill = _line_color(layer.get("stroke_color"), (0, 0, 0, 130)) if stroke else None

    # 자막 뒤에 검정 반투명 네모를 깐다(레퍼런스 구도: 사진 위 흰 글씨 + 검정 박스).
    if layer.get("scrim") and rows:
        block_width = max(
            draw.textlength(text, font=row_font)
            + row_tracking * max(len(text) - 1, 0) for text, row_font, _, row_tracking, _, _ in rows)
        block_width = min(width - 2 * SAFE_MARGIN_X, block_width + 96)
        block_height = total + 56
        box = ((width - block_width) / 2, height * center - block_height / 2,
               (width + block_width) / 2, height * center + block_height / 2)
        scrim = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        scrim_draw = ImageDraw.Draw(scrim)
        scrim_alpha = int(layer.get("scrim_alpha") or 125)
        scrim_draw.rounded_rectangle(box, radius=34,
                                     fill=(0, 0, 0, max(0, min(255, scrim_alpha))))
        scrim = scrim.filter(ImageFilter.GaussianBlur(34))
        layer_image = Image.alpha_composite(scrim, layer_image)
        draw = ImageDraw.Draw(layer_image)
    if layer.get("box") and rows:
        # 네모는 글자 폭에 맞춰 좁게, 모서리는 살짝만 둥글게(레퍼런스와 같은 모양).
        block_text_width = max(
            draw.textlength(text, font=row_font)
            + row_tracking * max(len(text) - 1, 0) for text, row_font, _, row_tracking, _, _ in rows)
        # 박스는 좌우 안전 여백(140px)을 넘지 않는다 — 오른쪽 쇼츠 버튼을 가리지 않게.
        box_width = min(width - 2 * SAFE_MARGIN_X,
                        block_text_width + 2 * SUBTITLE_BOX_PAD_X)
        box_height = total + 2 * SUBTITLE_BOX_PAD_Y
        left = (width - box_width) / 2
        top = height * center - box_height / 2
        draw.rounded_rectangle((left, top, left + box_width, top + box_height),
                               radius=SUBTITLE_BOX_RADIUS,
                               fill=(0, 0, 0, max(0, min(255, int(layer.get("box_alpha")
                                                                 or SUBTITLE_BOX_ALPHA)))))
    for text, row_font, color, row_tracking, gap, row_height in rows:
        cursor += gap
        baseline = cursor + row_height / 2
        # 자간은 한 글자씩 그려서 넣는다(픽셀 단위로 동일하게 재현된다).
        _draw_tracked(shadow_draw, width / 2, baseline + 7, text, row_font,
                      (0, 0, 0, 170), row_tracking)
        _draw_tracked(draw, width / 2, baseline, text, row_font, color, row_tracking,
                      stroke_width=stroke, stroke_fill=stroke_fill)
        cursor += row_height

    if watermark:
        mark_font = _load_font(WATERMARK_SIZE)
        if str(layer.get("watermark_pos") or "") == "bottom_center":
            # 아래 검정 여백 한가운데에 작고 은은하게(레퍼런스에는 없다 — 있어도 눈에 안 띄게).
            draw.text((width / 2 + 1, height * WATERMARK_CENTER_Y + 2), watermark,
                      font=mark_font, fill=(0, 0, 0, 110), anchor="mm")
            draw.text((width / 2, height * WATERMARK_CENTER_Y), watermark,
                      font=mark_font, fill=(255, 255, 255, 120), anchor="mm")
        else:
            mark_x = width - WATERMARK_MARGIN
            mark_y = height - WATERMARK_MARGIN
            draw.text((mark_x + 1, mark_y + 2), watermark, font=mark_font,
                      fill=(0, 0, 0, 120), anchor="rs")
            draw.text((mark_x, mark_y), watermark, font=mark_font,
                      fill=(255, 255, 255, 165), anchor="rs")

    shadow = shadow.filter(ImageFilter.GaussianBlur(13))
    composed = Image.alpha_composite(shadow, layer_image)
    composed.save(out_path)
    print("      자막 %d줄 · %dpx · %s" % (len(lines), size,
                                          os.path.basename(find_font_file() or "")))
    return out_path


def act_seconds(total=None, weights=BEAT_SECONDS):
    """전체 길이를 컷 비중대로 나눈 각 컷 길이(합이 정확히 total).

    total 을 주지 않으면 그 컷 구성의 기본 길이(6컷 31초 · 7컷 36초).
    """
    weights = tuple(weights or BEAT_SECONDS)
    total = float(total) if total else round(sum(weights), 3)
    ratio = sum(weights)
    values = [round(total * weight / ratio, 3) for weight in weights]
    values[-1] = round(total - sum(values[:-1]), 3)
    return tuple(values)


def act_windows(total=None, weights=BEAT_SECONDS):
    """[(시작, 끝), ...] 각 컷의 시간 구간."""
    windows, cursor = [], 0.0
    for length in act_seconds(total, weights):
        windows.append((round(cursor, 3), round(cursor + length, 3)))
        cursor += length
    return windows


def act_layers(script, total=None):
    """이 대본의 모든 컷(intro·본론 3~4·kill·linger) 자막 정의(그릴 내용 + 시간 + 페이드).

    intro 에는 인물 이름·직함과 함께 명언 전문을 올려, 첫 컷에서 누가 무슨 말을 했는지
    한눈에 보이게 한다. 마지막 linger 컷에는 UM SPORTS 휘호와 응원 문구
    ("당신의 도전을 응원합니다.")만 남긴다. 한글 "유엠스포츠"는 영문 휘호와 겹치므로 쓰지 않는다.
    """
    beats = beats_for(script)
    fmt = script_format(script)
    weights = beat_weights(beats, fmt)
    total = total or round(sum(weights), 3)
    windows = act_windows(total, weights)
    build_lines = [str(line) for line in script.get("build_lines") or [] if str(line).strip()]
    body_names = [name for name in beats if name.startswith("body_")]
    bodies = [list(group or []) for group in list(script.get("body_lines") or [])]
    if not bodies:       # 본론 묶음이 없는 예전 스크립트는 줄 목록으로 나눈다
        story_lines = [str(line) for line in script.get("story_lines") or []
                       if str(line).strip()]
        bodies = body_cut_lines(story_lines, len(body_names))
    bodies = (bodies + [[] for _ in body_names])[:len(body_names)]
    kill_lines = [str(line) for line in script.get("kill_lines") or [] if str(line).strip()]
    cheer_lines = _cheer_lines(script)
    if not kill_lines:       # --script 로 만든 예전 스크립트
        kill_lines = [str(line) for line in script.get("part2_lines") or [] if str(line).strip()]
        build_lines = [str(line) for line in script.get("part1_lines") or [] if str(line).strip()]
    author = _normalize_space(script.get("author") or "")
    body_specs = [{"name": name, "lines": lines, "center": QUOTE_CENTER_Y,
                   "max_size": BODY_MAX_FONT, "min_size": BODY_MIN_FONT, "box": True}
                  for name, lines in zip(body_names, bodies)]
    if fmt == M_FORMAT:
        # M 형식(오전 한 동작): 3컷 · 컷마다 한 줄. 사진이 화면을 가득 채우고 그 위에 짧은 문장만.
        intro_line = (_as_lines(script.get("intro_lines") or [script.get("ko") or ""]) or [""])[0]
        body_line = (_as_lines(script.get("body_lines") or []) or [""])[0]
        kill_line = _normalize_space(" ".join(script.get("kill_lines") or []))
        specs = [
            {"name": name, "lines": [line], "center": M_TEXT_CENTER_Y,
             "max_size": M_MAX_FONT, "min_size": M_MIN_FONT,
             "box": True, "box_alpha": 165}
            for name, line in (("intro", intro_line), ("body_1", body_line),
                               ("kill", kill_line)) if line
        ]
        fades = {"intro": (0.2, 0.25), "body_1": (0.15, 0.2), "kill": (0.2, 0.3)}
    elif fmt == Q_FORMAT:
        # Q 형식(한 문장 + 한 동작): 위아래 검정 여백 없이 사진이 화면을 가득 채우고,
        # 명언 두 줄 + "— 인물"은 화면 중앙 바로 아래(0.60)에 둔다. 상단 제목은 없다(2026-12-16).
        # 마지막 컷은 '오늘의 동작' 한 줄 + "— 유엠스포츠".
        quote_lines = [str(line) for line in (script.get("lines") or script.get("quote_lines") or [])
                       if str(line).strip()]
        brand_lines = [str(line) for line in (script.get("brand_lines") or []) if str(line).strip()]
        attribution_line = ("— " + author) if author else ""
        specs = [
            {"name": "intro", "lines": quote_lines, "center": Q_TEXT_CENTER_Y,
             "max_size": Q_QUOTE_MAX_FONT, "min_size": Q_QUOTE_MIN_FONT,
             "box": False, "stroke": 0, "sub": attribution_line,
             "sub_size": Q_ATTRIBUTION_SIZE},
            {"name": "brand", "lines": brand_lines, "center": Q_TEXT_CENTER_Y,
             "max_size": Q_BRAND_MAX_FONT, "min_size": Q_BRAND_MIN_FONT,
             "box": False, "stroke": 0, "sub": "— " + KO_WORDMARK,
             "sub_size": Q_ATTRIBUTION_SIZE},
        ]
        fades = {"intro": (0.6, 0.45), "brand": (0.3, 0.0)}
    elif fmt == G_FORMAT:
        # G 형식(구름이 지정 대본): 컷 4~7개 · 컷마다 두 줄까지. B 와 같은 화면 문법(사진 박스 + 자막 박스)을
        # 쓰되 컷 수와 길이는 지정 대본을 따른다(컷당 5.5초 — 4컷 22초). 인물 소개·아울트로·응원 문구는 없다.
        intro_lines = [str(line) for line in (script.get("intro_lines") or [])
                       if str(line).strip()]
        if not intro_lines:
            intro_lines = _field_lines([script.get("ko") or script.get("screen") or ""],
                                       G_TEXT_CHARS, G_MAX_LINES_PER_CUT)
        specs = [
            {"name": "intro", "lines": intro_lines, "center": G_TEXT_CENTER_Y,
             "max_size": G_SUBTITLE_MAX_FONT, "min_size": G_SUBTITLE_MIN_FONT,
             "box": True},
            *body_specs,
        ]
        fades = {"intro": (0.25, 0.3)}
    elif fmt == B_FORMAT:
        # B 형식(「오늘의 한 동작」 6컷): ①상황 → ②왜 ③무엇을 ④어떻게 ⑤오늘(두 줄) → ⑥내일(한 줄).
        # 인물 소개·아울트로는 없다. ⑥ 끝에 "— 유엠스포츠"를 작게 붙여 맺는다.
        intro_lines = [str(line) for line in (script.get("intro_lines") or [])
                       if str(line).strip()]
        if not intro_lines:
            intro_lines = _field_lines([script.get("ko") or script.get("screen") or ""],
                                       B_INTRO_CHARS, 2)
        specs = [
            {"name": "intro", "lines": intro_lines, "center": INTRO_CENTER_Y,
             "max_size": B_SUBTITLE_MAX_FONT, "min_size": B_SUBTITLE_MIN_FONT,
             "box": True},
            *body_specs,
            {"name": "kill", "lines": kill_lines, "center": KILL_CENTER_Y,
             "max_size": B_KILL_MAX_FONT, "min_size": B_KILL_MIN_FONT, "box": True,
             "sub": "— " + KO_WORDMARK, "sub_size": Q_ATTRIBUTION_SIZE},
        ]
        fades = {"intro": (0.25, 0.3), "kill": (0.2, 0.3)}
    else:
        # A 형식(명언, 점검용): intro 에 인물 소개와 명언 전문, 마지막에 응원 문구 한 줄.
        specs = [
            {"name": "intro", "lines": [author] if author else [],
             "eyebrow": "UM SPORTS", "sub": _normalize_space(script.get("role") or ""),
             "quote_lines": build_lines,
             "quote_max_size": INTRO_QUOTE_MAX_FONT, "quote_min_size": INTRO_QUOTE_MIN_FONT,
             "center": INTRO_CENTER_Y, "max_size": BUILD_MAX_FONT, "min_size": BUILD_MIN_FONT,
             "box": True},
            *body_specs,
            {"name": "kill", "lines": kill_lines, "center": KILL_CENTER_Y,
             "max_size": KILL_MAX_FONT, "min_size": KILL_MIN_FONT, "box": True},
            {"name": "linger", "lines": cheer_lines, "eyebrow": "UM SPORTS",
             "center": KILL_CENTER_Y, "max_size": 56, "min_size": 38, "box": True},
        ]
        fades = {"intro": (0.5, 0.4), "kill": (0.28, 0.4), "linger": (0.5, 0.0)}
    layers = []
    for spec, (start, end) in zip(specs, windows):
        name = spec["name"]
        fade_in, fade_out = fades.get(name, (0.3, 0.3))
        layer = {
            **spec,
            # Q 형식은 명언 컷에 워터마크를 두지 않고, 맺음 컷에만 핸돌을 남긴다.
            "watermark": (BRAND_HANDLE if name == "brand" else "") \
                if fmt == Q_FORMAT else BRAND_HANDLE,
            "watermark_pos": "bottom_center",
            "start": start,
            "end": end,
            "fade_in_at": round(start + (0.25 if name == "intro" else 0.12), 3),
            "fade_in": fade_in,
        }
        if fade_out:
            layer["fade_out_at"] = round(max(start + 0.2, end - fade_out - 0.12), 3)
            layer["fade_out"] = fade_out
        else:
            layer["fade_out_at"] = round(end - 0.05, 3)
            layer["fade_out"] = 0.0
        layers.append(layer)
    # 그릴 내용이 없는 레이어(작가 이름 없음 등)는 통째로 건너뛴다.
    return [layer for layer in layers
            if layer.get("lines") or layer.get("quote_lines")
            or layer.get("eyebrow") or layer.get("watermark")]


# ---------------------------------------------------------------------------
# 상단 고정 제목 (2026-12-13 레퍼런스: '불평만 하던 내가 / 생각을 바꾼 영상')
# 첫 화면에서 사람이 머물게 하는 2줄 훅을 화면 맨 위에 붙여 영상 끝까지 둔다.
# 본문 자막은 54%로 내려 두 블록이 절대 겹치지 않는다.
# ---------------------------------------------------------------------------
def _pinned_given(source):
    """대본이 직접 가진 훅 줄(hook_lines / hook). 없으면 빈 목록."""
    source = source or {}
    value = source.get("hook_lines") or source.get("hook") or []
    if isinstance(value, str):
        value = re.split(r"\r?\n+|\s+/\s+", value)
    lines = []
    for item in value or ():
        if isinstance(item, (list, tuple)):
            continue
        text = _normalize_space(str(item or "")).strip(" -·")
        if text:
            lines.append(text)
    return lines[:PINNED_TITLE_MAX_LINES]


def _pinned_fit(text):
    """문구를 훅 제목 2줄(각 12자)로 나눈다. 한 글자도 잃지 않고 들어갈 때만 돌려준다."""
    text = re.sub(r"[.!?。]+$", "", _normalize_space(text)).strip(" -·")
    if not text:
        return []
    lines = [line for line in wrap_balanced(text, PINNED_TITLE_LINE_CHARS,
                                            PINNED_TITLE_MAX_LINES) if line]
    if not lines or len(lines) > PINNED_TITLE_MAX_LINES:
        return []
    if _normalize_space(" ".join(lines)) != text:
        return []
    if any(len(line) > PINNED_TITLE_LINE_CHARS for line in lines):
        return []
    return lines


def _pinned_author_line(script):
    """A 형식 훅의 둘째 줄로 쓸 '처칠의 한마디' 같은 짧은 귀속 문구."""
    author = _normalize_space(script.get("author") or "")
    if not author or author.replace(" ", "") == KO_WORDMARK:
        return ""
    short = author.split()[-1]
    for suffix in ("의 한마디", "이 남긴 말"):
        line = short + suffix
        if PINNED_TITLE_MIN_CHARS <= len(line) <= PINNED_TITLE_LINE_CHARS:
            return line
    return ""


def pinned_title_lines(script):
    """상단에 영상 끝까지 붙는 2줄 훅 제목을 정한다.

    AI 가 쓴 대본은 hook 두 줄을 그대로 쓴다. AI 없이 백업 풀·--script 로 만든 대본은
    이미 있는 문구(제목 → 제목+kill → 제목+인물 → kill → 명언)에서 잃는 글자 없이 두 줄을 뽑는다.
    """
    given = _pinned_given(script)
    if len(given) >= PINNED_TITLE_MAX_LINES:
        return given[:PINNED_TITLE_MAX_LINES]
    if given:      # 한 줄만 직접 적어 둔 대본은 그 문구를 그대로 존중한다
        return given
    title = _normalize_space(script.get("title") or "")
    kill = " ".join(str(line) for line in (script.get("kill_lines") or [])
                    if str(line).strip())
    quote = _normalize_space(script.get("screen") or script.get("quote") or "")
    title_lines = _pinned_fit(title)
    if len(title_lines) == PINNED_TITLE_MAX_LINES:
        return title_lines
    if title_lines:
        combined = _pinned_fit(" ".join(part for part in (title, kill) if part))
        if len(combined) == PINNED_TITLE_MAX_LINES:
            return combined
        author_line = _pinned_author_line(script)
        if author_line:
            return [title_lines[0], author_line]
    for text in (kill, quote):
        lines = _pinned_fit(text)
        if len(lines) == PINNED_TITLE_MAX_LINES:
            return lines
    return title_lines or _pinned_fit(kill) or _pinned_fit(quote)


def q_title_lines(script):
    """Q 형식 상단 제목 — 대본의 title 을 1~2줄로. 들어가지 않으면 붙이지 않는다.

    명언을 제목으로 되풀이하지 않는다(화면 두 줄과 제목이 겹치면 같은 말이 두 번 보인다).
    """
    title = re.sub(r"[.!?。]+$", "", _normalize_space(script.get("title") or "")).strip(" -·,")
    if not title:
        return []
    quote = _normalize_space(script.get("screen") or script.get("quote") or "")
    if quote and title == quote:
        return []
    if len(title) <= Q_TITLE_LINE_CHARS:
        return [title]
    lines = [line for line in wrap_balanced(title, Q_TITLE_LINE_CHARS, 2) if line]
    if len(lines) != 2:
        return []
    if _normalize_space(" ".join(lines)) != title:      # 한 글자라도 잃으면 붙이지 않는다
        return []
    if any(len(line) > Q_TITLE_LINE_CHARS for line in lines):
        return []
    return lines


def top_title_lines(script):
    """영상 위에 붙는 제목 줄 — 2026-12-16부터 Q·B 는 상단 제목을 쓰지 않는다.

    Q: 위 제목이 자막과 다른 말을 해서 한 영상에 두 개의 번역이 뜨던 문제(12-16).
    B: ①컷이 상황을 두 줄로 직접 말하므로 훅 제목이 같은 말을 두 번 하게 된다.
    A(점검용)만 예전처럼 훅 두 줄을 붙인다.
    """
    if script_format(script) == Q_FORMAT:
        return []
    if script_format(script) == G_FORMAT:
        # 구름이 지정 대본은 자막 네 줄이 전부다 — 상단 제목은 지정 대본이 준 두 줄만 쓴다.
        return _pinned_given(script)
    return pinned_title_lines(script)


def pinned_title_layer(script, total=None):
    """상단 고정 제목 한 장(0초부터 영상 끝까지). 붙일 문구가 없으면 None.

    2026-12-16부터 Q·B 는 상단 제목을 붙이지 않는다 — 화면 글자는 자막뿐이다.
    A(점검용)만 예전처럼 1줄 흰색, 2줄 시안으로 붙인다.
    """
    fmt = script_format(script)
    if fmt == Q_FORMAT:
        return None          # Q(수동 명언)는 상단 제목 없이 예전 그대로 둔다
    if fmt == G_FORMAT and not _pinned_given(script):
        return None          # 지정 대본은 자막 네 줄만 — 제목을 지어내지 않는다
    lines = pinned_title_lines(script)
    if not lines:
        return None
    total = float(total or scene_total(beats_for(script), script_format(script)))
    start_after, fade = PINNED_TITLE_FADE
    colors = [(255, 255, 255, 255)] + [PINNED_TITLE_ACCENT] * (len(lines) - 1)
    return {
        "name": "title_hook",
        "lines": list(lines),
        "line_colors": colors,
        "center": PINNED_TITLE_CENTER_Y,
        "max_size": PINNED_TITLE_MAX_FONT,
        "min_size": PINNED_TITLE_MIN_FONT,
        "scrim": False,
        # 위 검정 여백 위에 서므로 테두리 없이 깔끔하게 둔다(2026-12-15 레퍼런스 구도).
        "stroke": 0,
        "stroke_color": (0, 0, 0, 130),
        "start": 0.0,
        "end": total,
        "fade_in_at": start_after,
        "fade_in": fade,
        "fade_out_at": round(max(start_after + fade, total - 0.05), 3),
        "fade_out": 0.0,
    }


def render_text_layers(script, workdir, total=None):
    """컷 자막 + 상단 고정 제목을 각각 투명 PNG로 그리고, 파일 경로를 붙여 돌려준다."""
    rendered = []
    for layer in act_layers(script, total):
        path = os.path.join(workdir, "text_%s.png" % layer["name"])
        render_overlay(layer, path)
        rendered.append({**layer, "path": path})
    pinned = pinned_title_layer(script, total)
    if pinned:      # 항상 맨 마지막에 굽는다 — 어떤 컷 위에서도 제목이 가장 위에 온다
        path = os.path.join(workdir, "text_%s.png" % pinned["name"])
        render_overlay(pinned, path)
        rendered.append({**pinned, "path": path})
        print("      상단 고정 제목: " + " / ".join(pinned["lines"]))
    if not rendered:
        raise ValueError("자막이 비어 있습니다")
    return rendered


def probe_duration(path):
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", path],
        capture_output=True, text=True, check=True,
    )
    return float(result.stdout.strip())


def make_gradient(path, width=WIDTH, height=HEIGHT, strength=1.0,
                  top_alpha=70, top_fade=0.16, bottom_alpha=215, bottom_start=0.40):
    """어두운 그라데이션 + 비네트. strength로 mood마다 짙기를 바꾼다.

    top_alpha·top_fade·bottom_alpha·bottom_start 로 위·아래 그라데이션을 따로 조절한다.
    Q 형식은 밝은 하늘 사진 위에 상단 제목을 올리고, 명언은 화면 중앙 아래(0.60)에
    서므로 위는 조금 짙게·아래는 더 부드럽게 잡아 검정 띠처럼 보이지 않게 한다.
    """
    from PIL import Image

    image = Image.new("RGBA", (width, height))
    pixels = image.load()
    strength = max(0.0, min(float(strength), 1.6))
    top_alpha = max(0, int(top_alpha))
    top_fade = min(0.9, max(0.02, float(top_fade)))
    bottom_alpha = max(0, int(bottom_alpha))
    bottom_start = min(0.95, max(top_fade, float(bottom_start)))
    for y in range(height):
        ratio = y / max(height - 1, 1)
        if ratio < top_fade:
            vertical = int(top_alpha * (1 - ratio / top_fade))     # 위쪽만 부드럽게 어둡게
        elif ratio < bottom_start:
            vertical = 0
        else:
            vertical = int(bottom_alpha * ((ratio - bottom_start)
                                           / max(1e-6, 1.0 - bottom_start)) ** 1.15)
        for x in range(0, width, 1):
            nx = (x - width / 2) / (width / 2)
            ny = (y - height / 2) / (height / 2)
            edge = min(1.0, (nx * nx * 0.55 + ny * ny * 0.45) ** 0.5)
            vignette = int(58 * max(0.0, edge - 0.55) / 0.45 * strength)
            pixels[x, y] = (0, 0, 0, min(245, int((vertical + vignette) * min(strength, 1.15))))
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


def photo_box_rect(width=WIDTH, height=HEIGHT):
    """사진 박스 (왼쪽, 위, 너비, 높이) — 화면 가운데의 가로형 박스.

    2026-12-15 레퍼런스처럼 위아래는 검정으로 비우고, 1080×864(≈″5:4) 박스에만 사진을 깐다.
    """
    box_height = int(round(height * PHOTO_BOX_HEIGHT))
    box_height += box_height % 2          # h264 인코딩을 위해 짝수로 맞춘다
    top = int(round(height * PHOTO_BOX_TOP))
    top += top % 2
    return 0, top, width, box_height


# ---------------------------------------------------------------------------
# 움직이는 클립(Veo 등) — 정지 사진 대신 동작 컷에 영상 클립을 깐다 (2026-12-16)
# ---------------------------------------------------------------------------
# 정지 사진만 돌리면 '동작'이 보이지 않는다. 클립 폴더(기본 assets/clips)에 mp4 가 있고
# manifest.json 이 컷 이름을 가리키면 그 컷은 움직이는 영상으로 만든다.
#   assets/clips/manifest.json  {"body_1": "veo_ankle_brace.mp4"}
# 대본에 "veo_clip": "경로" 한 줄만 있어도 그 클립을 동작 컷(기본 body_3)에 쓴다.
# 클립이 없으면 지금처럼 무료 스톡 사진으로 만든다(실패해도 사진으로 계속 간다).
# ---------------------------------------------------------------------------
CLIP_DIR = os.environ.get("SHORTS_CLIP_DIR") or os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "assets", "clips")
CLIP_EXTENSIONS = (".mp4", ".mov", ".m4v", ".webm")


def _clip_path(value, clip_dir=None):
    """클립 경로를 절대 경로로(저장소 기준 상대경로도 받는다)."""
    text = str(value or "").strip()
    if not text:
        return ""
    if os.path.isabs(text):
        return text if os.path.isfile(text) else ""
    for base in (clip_dir or CLIP_DIR, os.path.dirname(os.path.abspath(__file__)),
                 os.getcwd()):
        candidate = os.path.join(base, text)
        if os.path.isfile(candidate):
            return candidate
    return ""


def load_clip_manifest(clip_dir=None):
    """클립 폴더의 manifest.json → {컷 이름: 클립 경로}."""
    folder = clip_dir or CLIP_DIR
    path = os.path.join(folder, "manifest.json")
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except Exception as exc:      # noqa: BLE001 - 클립이 없어도 사진으로 계속 간다
        print("[Clip] manifest 를 읽지 못했습니다: " + _short_error(exc), flush=True)
        return {}
    mapping = {}
    for beat, value in (data or {}).items():
        resolved = _clip_path(value, folder)
        if resolved:
            mapping[str(beat)] = resolved
    return mapping


def clip_map_for(script, clip_dir=None, single=None, beat=None):
    """이 대본에서 움직이는 클립을 쓸 컷 → {컷 이름: 경로}."""
    mapping = dict(load_clip_manifest(clip_dir))
    if script_format(script) == G_FORMAT:
        # 구름이 지정 대본은 컷마다 다른 부위·상황을 말한다. 저장소에 고정으로 들어 있는
        # 클립(발목 보호대 장면)을 어느 주제에나 깔면 사진과 말이 어긋난다.
        # 그래서 지정 대본에서는 그 슬롯에 직접 지정된 클립만 쓰고, 나머지는 스톡 사진으로 채운다.
        mapping = {name: path for name, path in mapping.items()
                   if name in (script.get("clip_beats") or ())}
    if single:
        resolved = _clip_path(single, clip_dir)
        if resolved:
            mapping[beat or str(script.get("veo_clip_beat") or "body_3")] = resolved
    elif script.get("veo_clip"):
        resolved = _clip_path(script.get("veo_clip"), clip_dir)
        if resolved:
            mapping[str(script.get("veo_clip_beat") or "body_3")] = resolved
    return mapping


def render_clip_backdrop(clip_path, duration, out_path, gradient=None, grade=None,
                         full_frame=False):
    """영상 클립 한 개 → 그 컷 길이에 맞춘 배경 클립(움직임 그대로, 색보정만).

    클립이 짧으면 이어 붙여 길이를 채우고(loop), 길면 잘라 낸다. 소리는 지우고 BGM 만 남긴다.
    """
    frames = max(int(round(duration * FPS)), 2)
    grade = grade or {}
    if full_frame:
        frame_width, frame_height = WIDTH, HEIGHT
    else:
        _, _top, frame_width, frame_height = photo_box_rect()
    graph = ("[0:v]scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,"
             "fps=%d,%s,setsar=1[bg]"
             % (frame_width, frame_height, frame_width, frame_height, FPS,
                grade.get("eq") or "eq=saturation=0.82:contrast=1.08:brightness=-0.03"))
    command = ["ffmpeg", "-y", "-stream_loop", "-1", "-t", "%.3f" % (frames / float(FPS)),
               "-i", clip_path]
    index = 1
    if gradient:
        command += ["-loop", "1", "-i", gradient]
        graph += ";[%d:v]format=rgba,scale=%d:%d[ov]" % (index, frame_width, frame_height)
        if full_frame:
            graph += ";[bg][ov]overlay=0:0:shortest=1[v]"
        else:
            graph += ";[%d:v]format=rgba[blank];[blank][bg]overlay=0:%d:shortest=1[t];"                      "[t][ov]overlay=0:0:shortest=1[v]" % (index + 1, _top_for_overlay())
            command += ["-f", "lavfi", "-i", "color=c=black:s=%dx%d:d=%.3f"
                        % (WIDTH, HEIGHT, frames / float(FPS))]
            index += 1
        index += 1
    else:
        if full_frame:
            graph += ";[bg]null[v]"
        else:
            # 그라데이션 없이도 사진 박스는 1080x1920 화면 안에 들어가야 한다.
            # (박스 크기 클립을 그대로 내보내면 사진 컷과 크기가 달라 크로스페이드가 깨졌다 — 2026-12-16)
            graph += ";[bg]pad=%d:%d:0:%d:color=black[v]" % (WIDTH, HEIGHT, _top_for_overlay())
    command += ["-filter_complex", graph, "-map", "[v]", "-an",
                "-t", "%.3f" % (frames / float(FPS)), "-r", str(FPS),
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                "-pix_fmt", "yuv420p", out_path]
    subprocess.run(command, check=True, capture_output=True)
    return out_path


def _top_for_overlay():
    """사진 박스가 시작하는 y(짝수)."""
    return photo_box_rect()[1]


def render_backdrop(image_path, duration, out_path, gradient=None, zoom=0.07,
                    grade=None, full_frame=False):
    """사진 한 장 → 느린 줌인 + mood 색보정 클립.

    기본은 가운데 박스(위아래는 검정). full_frame=True 면 9:16 화면을 사진으로 가득
    채운다 — Q 형식(짧은 명언)이 승인된 Veo 테스트와 같은 구도로 나가게 한다.
    """
    frames = max(int(round(duration * FPS)), 2)
    grade = grade or {}
    if full_frame:
        frame_width, frame_height, box_top = WIDTH, HEIGHT, None
    else:
        _, box_top, frame_width, frame_height = photo_box_rect()
    filters = ["scale=%d:%d:force_original_aspect_ratio=increase" % (frame_width, frame_height),
               "crop=%d:%d" % (frame_width, frame_height)]
    filters.append(grade.get("eq") or "eq=saturation=0.78:contrast=1.10:brightness=-0.05:gamma=0.95")
    if grade.get("colorbalance"):
        filters.append(grade["colorbalance"])
    if image_path:
        rate = zoom / max(frames, 1)
        filters.append("zoompan=z='min(1+%.6f*on,%.3f)':d=1:"
                       "x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=%dx%d:fps=%d"
                       % (rate, 1 + zoom, frame_width, frame_height, FPS))
        graph = "[0:v]" + ",".join(filters) + ",setsar=1[zoom]"
        if box_top is None:
            # 화면 가득: 검정 여백 없이 사진이 그대로 올라간다(Q 형식).
            graph += ";[zoom]format=yuv420p[vpad]"
        else:
            # 가운데 박스 밖(위·아래)은 완전한 검정으로 채운다.
            graph += ";[zoom]pad=%d:%d:0:%d:color=black[vpad]" % (WIDTH, HEIGHT, box_top)
        command = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                   "-loop", "1", "-i", image_path]
        if gradient:
            command += ["-loop", "1", "-i", gradient]
            graph += ";[vpad][1:v]overlay=0:0:format=auto,format=yuv420p[vout]"
        else:
            graph += ";[vpad]format=yuv420p[vout]"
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
    """영상 + BGM + 여섯 컷 자막을 한 번에 굽는다(컷마다 알파 페이드 인/아웃).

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
# ---------------------------------------------------------------------------
# 최근 명언 기록 (같은 명언·같은 인물이 연달아 나오지 않게 한다)
# ---------------------------------------------------------------------------
RECENT_HEADER = ("# 최근 사용한 명언 (최신이 위) — 날짜 · id · 인물 · 분위기 · 영상 URL · 슬롯"
                 " · 영문명 · 제목 · 형식(A 명언/B 실용 정보)")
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
                # 칸이 비어 있어도(		) 자리가 밀리지 않게 탭 하나를 한 칸으로 센다.
                parts = [part.strip() for part in
                         (line.split("\t") if "\t" in line else re.split(r"\s{2,}", line))]
                if len(parts) < 2:
                    continue
                rows.append({
                    "date": parts[0],
                    "id": parts[1],
                    "author": parts[2] if len(parts) > 2 else "",
                    "mood": parts[3] if len(parts) > 3 else "",
                    "url": parts[4] if len(parts) > 4 else "",
                    "slot": parts[5] if len(parts) > 5 else "",
                    "author_en": parts[6] if len(parts) > 6 else "",
                    "title": parts[7] if len(parts) > 7 else "",
                    "format": parts[8] if len(parts) > 8 else "",
                })
    except OSError:
        pass
    return rows


def _row_day(row):
    """기록 한 줄의 날짜(없거나 깨졌으면 None)."""
    try:
        return datetime.date.fromisoformat(str(row.get("date") or ""))
    except ValueError:
        return None


def recent_rows(state_file=None, days=RECENT_WINDOW_DAYS, limit=None):
    """최근 기록 — days 일 안의 줄만 최신 순으로. limit 이 있으면 그 수까지.

    기록이 넓어도(최대 80줄) 중복 검사는 최근 30일만 본다. 날짜를 읽을 수 없는 줄은
    남겨 둔다(모르는 기록을 무시해 같은 인물이 다시 나오는 편이 더 나쁘다).
    """
    today = _state_today()
    rows = []
    for row in read_recent_quotes(state_file):
        day = _row_day(row)
        if day is not None and (today - day).days > days:
            continue
        rows.append(row)
        if limit and len(rows) >= limit:
            break
    return rows


def recent_quote_ids(state_file=None, limit=RECENT_QUOTE_HISTORY):
    ids = []
    for row in recent_rows(state_file, limit=limit):
        if row["id"] and row["id"] not in ids:
            ids.append(row["id"])
    return ids


def recent_authors(state_file=None, limit=RECENT_AUTHOR_HISTORY):
    """최근에 쓴 인물 이름(한글 표기, 최신 순)."""
    authors = []
    for row in recent_rows(state_file, limit=limit):
        if row["author"] and row["author"] not in authors:
            authors.append(row["author"])
    return authors


def _person_key(name):
    """인물 이름 비교용 열쇠 — 띄어쓰기·가운뎃점·마침표·대소문자 차이를 없앤다.

    같은 사람을 '베이브 루스'로도 'Babe Ruth'로도 쓸 수 있으므로 두 표기를 같은
    열쇠로 맞춰 본다.
    """
    text = re.sub(r"[\s\.\-·,'’]+", "", str(name or "").lower())
    return text


def recent_people(state_file=None, limit=RECENT_AUTHOR_HISTORY):
    """최근에 쓴 인물의 비교 열쇠 집합(한글 이름 + 영문 표기)."""
    keys = set()
    for row in recent_rows(state_file, limit=limit):
        for name in (row.get("author"), row.get("author_en")):
            key = _person_key(name)
            if key:
                keys.add(key)
    return keys


def recent_moods(state_file=None, limit=2):
    moods = []
    for row in recent_rows(state_file, limit=limit):
        if row["mood"] and row["mood"] not in moods:
            moods.append(row["mood"])
    return moods


def record_quote(quote, state_file=None, day=None, url="", slot=""):
    """명언을 쓴 날짜·슬롯을 기록한다(맨 위에 추가). 업로드에 성공한 뒤에만 부른다."""
    day = day or _state_today()
    path = _state_path(state_file)
    rows = read_recent_quotes(state_file)
    quote_id = str(quote.get("id") or "")
    author = str(quote.get("author") or "")
    # 같은 작품을 다시 올렸을 때만 앞 기록을 지운다. AI 대본의 id 는 날짜·슬롯이라
    # 같은 날 같은 슬롯에 다른 인물이 나가면 id 가 같아진다 — 그때 앞 기록까지 지우면
    # 다음 회차가 그 인물을 '처음 보는 사람'으로 알고 또 고른다(12-10 베이브 루스 사고).
    rows = [row for row in rows
            if not (row["id"] == quote_id
                    and _person_key(row.get("author")) == _person_key(author))]
    rows.insert(0, {"date": day.isoformat(), "id": quote_id,
                    "author": author,
                    "mood": mood_of(quote), "url": str(url or ""),
                    "slot": str(slot or ""),
                    "author_en": str(quote.get("author_en") or ""),
                    "title": _normalize_space(quote.get("title") or ""),
                    "format": str(quote.get("format") or "A")})
    rows = rows[:STATE_LINE_LIMIT]
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(RECENT_HEADER + "\n")
        for row in rows:
            handle.write("\t".join([row["date"], row["id"], row["author"],
                                    row["mood"], row["url"], row.get("slot") or "",
                                    row.get("author_en") or "",
                                    row.get("title") or "",
                                    row.get("format") or ""]).rstrip("\t") + "\n")
    return path


# ---------------------------------------------------------------------------
# 설명란 맨 위 링크 — 재생목록 · 지난 편 (2026-12-17 대표님 지시)
# ---------------------------------------------------------------------------
# 첫 줄은 늘 재생목록(같은 자리, 같은 문장), 둘째 줄은 지난 편이다. 둘 다 유튜브 안에서
# 도는 주소라(자사몰·판매처 같은 바깥 주소가 아니다) 설명란에 넣어도 12-16 정리한
# 바이마 심사 소지와 무관하다. 재생목록 주소는 assets/shorts_links.json 에서 읽는다.
DEFAULT_SHORTS_LINKS = os.environ.get("SHORTS_LINKS_FILE", "assets/shorts_links.json")
OEMBED_ENDPOINT = "https://www.youtube.com/oembed"
PREVIOUS_LOOKBACK = 6      # 지난 편을 찾을 때 거슬러 보는 기록 수(지워진 영상은 건너뛴다)


def load_shorts_links(links_file=None):
    """assets/shorts_links.json — {"playlist_url", "playlist_title"}. 없거나 깨졌으면 {}. """
    path = str(links_file or DEFAULT_SHORTS_LINKS)
    if not os.path.isabs(path):
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), path)
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


_VIDEO_ID_RE = re.compile(r"(?:youtu\.be/|/shorts/|/embed/|[?&]v=)([A-Za-z0-9_-]{6,})")


def youtube_video_id(url):
    """https://youtu.be/ID · /shorts/ID · watch?v=ID → ID (모르는 형식이면 '')."""
    match = _VIDEO_ID_RE.search(str(url or ""))
    return match.group(1) if match else ""


def oembed_title(video_id, fetch=None, timeout=8):
    """(제목, 아직 열리는지) — 공개 영상이면 제목, 지워졌거나 비공개면 ('', False).

    설명란에 죽은 링크를 남기지 않으려고 oEmbed(공개 조회, 인증 없음)로 확인한다.
    401·404만 '없는 영상'으로 본다. 403이나 연결 실패는 확인하지 못한 것뿐이므로
    링크는 그대로 쓰고 제목만 기록에서 채운다(그 영상이 지워졌다고 단정하지 않는다).
    """
    if fetch is not None:
        return fetch(video_id)
    try:
        response = requests.get(
            OEMBED_ENDPOINT,
            params={"url": "https://www.youtube.com/watch?v=" + video_id,
                    "format": "json"},
            timeout=timeout)
    except requests.RequestException:
        return "", True
    if response.status_code in (401, 404):
        return "", False
    if response.status_code >= 400:
        return "", True
    try:
        return str((response.json() or {}).get("title") or ""), True
    except ValueError:
        return "", True


def _previous_title(title):
    """지난 편 제목에서 채널 이름 꼬리와 해시태그를 덜어 낸다."""
    text = re.sub(r"\s*#\S+", "", str(title or ""))
    text = re.sub(r"\s*[—\-–]\s*유엠스포츠\s*$", "", text)
    return text.strip()


def previous_short(state_file=None, fetch=None, limit=PREVIOUS_LOOKBACK):
    """설명란 둘째 줄에 넣을 지난 편 — 가장 최근에 올린, 아직 열리는 (제목, URL)."""
    for row in read_recent_quotes(state_file)[:limit]:
        url = str(row.get("url") or "").strip()
        video_id = youtube_video_id(url)
        if not video_id:
            continue
        title, alive = oembed_title(video_id, fetch=fetch)
        if not alive:
            print("[Link] 지난 편이 열리지 않아 건너뜁니다: " + url, flush=True)
            continue
        return _previous_title(title or row.get("title")), url
    return "", ""


def series_link_lines(state_file=None, links_file=None, fetch=None):
    """설명란 맨 위 두 줄 — ① 재생목록 ② 지난 편. 넣을 것이 없으면 빈 목록.

    금지어(content_rules.BANNED_WORDS)가 섞인 줄은 넣지 않는다 — 발행물 검사와 같은 규칙이다.
    """
    lines = []
    links = load_shorts_links(links_file)
    playlist_url = str(links.get("playlist_url") or "").strip()
    if playlist_url:
        label = str(links.get("playlist_title") or "").strip()
        lines.append("▶ " + (label or "전체 편 모아보기") + ": " + playlist_url)
    title, url = previous_short(state_file=state_file, fetch=fetch)
    if url:
        lines.append("▷ 지난 편 이어보기: " + ((title + " ") if title else "") + url)
    kept = [line for line in lines if not find_banned_words(line)]
    for line in kept:
        print("[Link] " + line, flush=True)
    return kept


def _state_today():
    """상태 파일의 '오늘' — 슬롯을 정하는 시계(publish_gate.now_kst)와 같은 시계를 쓴다.

    슬롯 판단과 '이미 올렸나' 판단이 서로 다른 시계를 보면 자정 무렵에
    한 슬롯을 두 번 올리거나 건너뛰게 된다.
    """
    return publish_gate.now_kst().date()


def already_published_today(state_file=None, day=None):
    """오늘 날짜로 올린 기록이 있는지."""
    day = (day or _state_today()).isoformat()
    return any(row["date"] == day for row in read_recent_quotes(state_file))


def published_in_slot(state_file=None, slot="", day=None):
    """오늘 그 슬롯(morning/evening)으로 올린 기록이 있는지."""
    day = (day or _state_today()).isoformat()
    return any(row["date"] == day and (row.get("slot") or "") == slot
               for row in read_recent_quotes(state_file))


def publish_slot(now=None, prefer=""):
    """이번 차례의 (키, 이름, 'HH:MM').

    아직 어떤 슬롯도 열리지 않았으면 첫 슬롯을 돌려주고, 시각 게이트가 [Skip] 으로 막는다.
    prefer 로 슬롯을 직접 고르면(수동 실행) 시각과 상관없이 그 슬롯으로 만든다.
    """
    if prefer:
        for slot in PUBLISH_SLOTS:
            if slot[0] == prefer:
                return slot
        raise SystemExit("알 수 없는 슬롯입니다: " + str(prefer))
    opened = publish_gate.slot_of([(slot[0], slot[2]) for slot in PUBLISH_SLOTS], now=now)
    if opened is None:
        return PUBLISH_SLOTS[0]
    for slot in PUBLISH_SLOTS:
        if slot[0] == opened[0]:
            return slot
    return PUBLISH_SLOTS[-1]


# ---------------------------------------------------------------------------
# Claude API 로 그 자리에서 새 대본 쓰기
# ---------------------------------------------------------------------------
# 실행할 때마다 클로드가 최근에 쓰지 않은 인물·명언을 골라 번역·본론·킬·제목·사진
# 검색어를 새로 쓴다(같은 33편을 돌려쓰지 않는다). 아래 QUOTES 는 API 키가 없거나
# 호출·검증이 실패했을 때만 쓰는 백업이다.
# main.py 의 generate_with_claude 와 같은 엔드포인트·모델·타임아웃을 쓴다.
CLAUDE_API_URL = "https://api.anthropic.com/v1/messages"
CLAUDE_API_VERSION = "2023-06-01"
CLAUDE_MODEL = os.environ.get("SHORTS_CLAUDE_MODEL") or "claude-sonnet-4-6"
CLAUDE_TIMEOUT = 300
CLAUDE_MAX_TOKENS = 2000
CLAUDE_TEMPERATURE = 0.7
CLAUDE_HISTORY_LINES = 40      # 프롬프트에 넣는 최근 기록 줄 수(중복 회피)
CLAUDE_KO_CHARS = MAX_LINE_CHARS * MAX_BUILD_LINES      # 1컷 명언 번역 85자
CLAUDE_SYSTEM_PROMPT = """당신은 유엠스포츠(@umsportskorea)의 세로형 쇼츠(6~7컷, 31~36초) 대본 작가다.
이 영상은 A 형식(명언)이다. 실존 인물이 실제로 남긴 명언 하나를 골라, 스포츠 장면과 이어 한 편의 이야기로 쓴다.

[이 영상의 목적]
명언과 대입해서 영상을 보는 이들에게 힘을 주고, 격려하고, 힘이 되어주는 응원의 글귀를 선물한다.
정보를 전하는 영상이 아니다. 오늘 지친 사람이 이 30여 초를 보고 다시 한 번 해볼 마음을 먹게 하는 것이 목적이다.

[명언 고르기]
- 실존 인물이 실제로 남긴 말만 쓴다. 창작하거나 각색해서 새 말을 만들지 않는다.
- 철학자, 작가, 과학자, 예술가, 지도자, 운동선수, 코치 등 분야를 가리지 않는다. 스포츠인만 고르지 않는다.
- 뜻이 분명하고 오늘의 시청자에게 바로 와닿는 것. 지나치게 뻔한 것보다 진심이 느껴지는 것을 고른다.
- 최근 영상에 쓴 인물·명언은 다시 쓰지 않는다. 아래 [최근 사용] 목록(최근 30일)을 반드시 확인한다.
  목록에 있는 사람은 이름 표기(한글·영문)가 달라도 같은 사람이므로 쓰지 않는다.
  같은 사람의 다른 명언으로 바꾸는 것도 안 된다. 인물 자체를 새로 골라야 한다.
- 인물 이름은 한국어 표기로 쓴다(예: 마르쿠스 아우렐리우스).

[말투 — 이 대본에서 가장 중요하다]
- 자연스러운 한국어. 소리 내어 읽었을 때 한국인이 바로 고개를 끄덕이는 문장만 쓴다.
- 2컷부터 마지막 응원까지는 한 편의 이어지는 이야기다. 앞 줄이 던진 장면을 다음 줄이 받아
  밀고 나가듯 물 흐르듯 이어지고, 컷과 컷이 따로 놀면 안 된다.
- "~다. ~다." 하고 단문으로 뚝뚝 끊지 않는다. 한 컷의 두 줄은 한 호흡으로 읽히게 쓴다.
  좋은 예: "관중이 빠진 밤의 트랙에" / "혼자 남아 스파이크 끈을 다시 묶는다."
- 영어 직역투를 절대 쓰지 않는다. "뛰는 자만이 틀릴 수 있다" 같은 어색한 압축,
  "~하는 것은 중요하다", "~하게 만든다" 같은 번역체 대신 뜻을 살려 한국어로 다시 쓴다.
- 주어를 흘리지 않는다. 누가 무엇을 하는지 한 번에 잡혀야 한다.
- 일기장 말투 금지: "나는 오늘 ~했다"처럼 자기 하루를 고백하는 문장을 쓰지 않는다.
- 시청자에게 말을 건다. "당신"은 꼭 필요한 때 한 번만. 가르치려 들지 말고 옆에서 응원한다.
- 스포츠 장면은 구체적인 동작으로 쓴다(예: "하프라인을 다시 밟았다", "마지막 100m에서 어깨를 열었다").
  뻔한 응원 문구("최선을 다하자")로 채우지 않는다.
- 같은 단어·어미를 기계적으로 반복하지 않는다. 모든 줄이 "~한다"로 끝나면 안 된다.

[컷 구성 — 6~7컷]
1컷 intro: 인물 소개 + 명언 전문. 화면에는 이름과 번역문만 올라간다.
본론(3~4컷): 명언의 뜻을 스포츠로 풀어 가는 대목. 이야기가 자연스럽게 흐르는 자리에서 나눈다.
  짧고 또렷하게 끊어야 힘이 실리면 3컷, 장면을 쌓아 올려야 하면 4컷. 두 줄이 한 컷이고,
  길게 이어져야 하는 대목은 세 줄도 좋다(각 컷 2줄 내외, 전체 6~8줄).
  고정된 세 컷에 맞추려고 문장을 억지로 자르지 않는다. 자를 바에야 한 컷을 더 만든다.
  본론은 네 컷을 넘기지 않는다(intro + 본론 4 + kill + linger = 7컷이 마지막).
kill: 앞 이야기를 받아 꽂히는 핵심 한 마디(2~3줄). 시청자를 응원하며 맺는다.
linger: 자막 없음. "당신의 도전을 응원합니다."만 나온다(대본에 쓰지 않는다).

[상단 고정 제목 — hook]
영상 맨 위에 처음부터 끝까지 붙어 있는 2줄 제목이다. 스크롤을 멈추게 하는 문구다.
- 두 줄 모두 8~12자(공백 포함). 첫 줄은 흰색, 둘째 줄은 시안색으로 강조된다.
- 첫 줄: 시청자가 지금 겪는 상황·마음을 그대로 짚는다. 예: "불평만 하던 내가"
- 둘째 줄: 이 영상이 건네는 것을 한마디로 맺는다. 예: "생각을 바꾼 영상"
- 두 줄을 이어 읽으면 한 문장처럼 자연스러워야 한다. 따로 놀면 다시 쓴다.
- 명언 원문을 그대로 옮기지 않는다(원문은 1컷에 이미 올라간다). 인물 이름을 넣지 않는다.
- 낚시성 과장, 물음표·느낌표, 숫자 나열, AI 번역투, 주어가 빠진 문장을 쓰지 않는다.
- 금지 단어는 여기에도 쓰지 않는다.

[출력 형식]
아래 키를 가진 JSON 객체 하나만 출력한다. 설명·인사말·코드블록 표시를 붙이지 않는다.
story 는 본론 컷을 묶은 목록이다. 컷 수만큼 묶어 낸다(아래 예는 3묶음, 본론이 네 컷이면 묶음을 하나 더한다).

{
  "author": "인물 이름 (한국어)",
  "author_en": "인물 이름 영문 표기 (모르면 빈 문자열)",
  "context": "인물 직함·시대 한 줄 (예: 로마 철학자 · 스토아)",
  "original": "명언 원문 (원어, 아는 경우)",
  "ko": "명언의 한국어 번역 — 1컷용, 공백 포함 85자 이내, 화면에서 최대 5줄",
  "hook": ["상단 고정 제목 첫 줄 (8~12자)", "상단 고정 제목 둘째 줄 (8~12자)"],
  "story": [["본론 1컷 1줄", "본론 1컷 2줄"], ["본론 2컷 1줄", "본론 2컷 2줄"], ["본론 3컷 1줄", "본론 3컷 2줄"]],
  "kill": ["kill 1줄", "kill 2줄"],
  "title": "유튜브·릴스 제목 (한국어, 30자 이내)",
  "source": "출전 한 줄 (예: 『명상록』 5권 16절, 모르면 빈 문자열)",
  "mood": "warm_piano | epic_orchestra | quiet_grit",
  "keywords": ["핵심 낱말", "핵심 낱말", "핵심 낱말"],
  "queries": ["영문 검색어 1", "영문 검색어 2", "영문 검색어 3", "영문 검색어 4", "영문 검색어 5", "영문 검색어 6"]
}

[길이 규칙 — 화면에 그대로 올라간다. 넘기면 다시 써야 한다]
- ko: 공백 포함 85자 이내. 17자 안팎에서 끊어 읽어도 자연스러운 문장.
- ko 는 영어 어순을 옮기지 않는다. 'get it right'를 '제대로 되다'로 옮기면 뜻이 흐려진다
  → '제대로 해낼 때까지'. 동사구는 한국인이 실제로 쓰는 말로 다시 쓴다.
  (예: "Champions keep playing until they get it right." → "챔피언은 제대로 해낼 때까지 계속 친다.")
- story: 컷 묶음 목록. 3~4묶음, 묶음마다 2줄(필요한 컷만 3줄), 전체 6~8줄.
  한 줄 공백 포함 24자 이내. 글자 수를 맞추려고 문장을 토막 내지 말고, 길면 컷을 하나 더 만든다.
- kill: 2~3줄. 한 줄 공백 포함 22자 이내. 온전한 문장으로 끝난다("~합니다." "~됩니다.").
- hook: 정확히 2줄, 각 줄 8~12자(공백 포함).
- title: 30자 이내. 인물 이름은 넣지 않는다(영상 제목이 "제목 — 인물"로 붙는다).

[mood 고르기]
- warm_piano: 위로·격려·다시 일어남 (따뜻한 피아노)
- epic_orchestra: 한계 돌파·결의·승부 (웅장한 오케스트라)
- quiet_grit: 고독한 훈련·인내·버팀 (절제된 첼로와 피아노)
명언의 결에 맞는 하나만 고른다.

[queries — 사진 검색어]
- 개수는 컷 수와 같다(6~7개). 순서: intro · body_1 … body_N · kill · linger.
- 배경 사진은 이 가운데 세 개(intro · body_1 · kill)만 쓴다. 나머지는 예비로 남긴다.
- **한 영상은 한 종목**: 이 명언에 어울리는 종목 하나를 먼저 정하고(예: baseball, boxing,
  swimming, basketball, soccer, running, weightlifting), 첫 컷(intro)부터 마지막 컷(linger)까지
  모든 검색어에 그 종목 낱말을 반드시 넣는다. 야구 이야기에 "running track"을 섞거나
  골프·테니스처럼 다른 종목을 끼워 넣지 않는다. 종목을 정할 수 없을 때만 종목 없이 쓴다.
- 영문 3~5단어. 실제 스톡 사진(Pexels·Unsplash)에서 검색되는 흔한 표현.
- 그 컷의 장면과 맞는 구체적 동작·장소: "sprinter starting blocks", "boxer wrapping hands",
  "swimmer flip turn", "baseball batter swing", "stadium tunnel empty".
- 서로 다른 장면. 도시·풍경·건물 사진이 나올 검색어("city skyline" 등)는 쓰지 않는다.
- 무료 스톡에 흔한 종목(달리기·수영·복싱·역도·농구·축구·야구·사이클·체조·등산) 쪽으로 고른다.

[내보내기 전 자체 검수 — 반드시 한다]
JSON 을 쓰기 전에 대본을 처음부터 소리 내어 읽어 보고, 아래에 하나라도 걸리면 그 줄을 다시 쓴다.
1. 한국인이 읽었을 때 어색한 직역·번역투가 없는가? ("뛰는 자만이 틀릴 수 있다" 같은 압축 금지)
2. 주어가 빠져 누가 무엇을 하는지 흐려진 줄이 없는가?
3. 2컷부터 kill 까지 문맥이 끊기지 않고 한 편의 이야기로 이어지는가? "~다. ~다." 단문만 늘어서 있지는 않은가?
4. 화면에 올렸을 때(24자·22자) 뜻이 잘리지 않는가?
5. 마지막 kill 이 시청자에게 하는 응원으로 자연스럽게 맺히는가?
6. 검색어 6~7개가 모두 같은 종목 낱말을 갖고 있는가(다른 종목이 섞이지 않았는가)?
7. hook 두 줄이 이어서 한 문장처럼 읽히고, 각각 8~12자인가? 둘째 줄만 읽어도 무슨 영상인지 잡히는가?
8. 아래 상투 문장으로 맺지 않았는가? — '가장 강한 사람이 아니라 가장 오래 버틴 사람',
   '포기할 이유가 백 가지여도', '최선을 다하자', '끝이 아니라 시작이다'.
   뜻은 살리되 그 종목·그 장면에만 있는 구체적 동작(예: '타이브레이크 5-5에서 첫 서브를 다시 넣는다')으로
   다시 쓴다. 이런 문장이 kill 에 올라오면 그 컷을 처음부터 새로 쓴다.
9. 아래 절대 금지 단어가 제목·자막·키워드 어디에도 없는가? 명언 원문에 그 단어가 있어도
   번역·연출 문구에서는 다른 말로 풀어 쓴다. 그런 명언은 아예 고르지 않는 편이 좋다.
10. 자막에도 그 종목 말만 썼는가? 미식축구 이야기에 '허들'(육상)을 끼워 넣지 않는다.
   2026-12-13 실제 발행: NFL 빈스 롬바르디 편의 kill 이 "다시 허들 안으로 걸어 들어가세요"였다.
   다른 종목의 장면 말이 나왔으면 그 종목의 장면(스냅·하이크·킥오프)으로 바꾼다.
검수를 마친 최종 JSON 하나만 출력한다.

[절대 금지 단어]
""" + BANNED_WORDS_RULE + """

""" + EXAGGERATION_RULE + """

[형식 경계 — 기준 v3]
이 A 형식은 명언 감성만 다룬다 — 얕은 운동 상식·운동 팁을 섞지 않는다. 자동 발행에는 쓰지 않는다.
"""


def claude_api_key():
    return str(os.environ.get("ANTHROPIC_API_KEY") or "").strip()


def _recent_entry_line(row):
    """최근 기록 한 줄 — 프롬프트에 넣을 '날짜 · 인물(id) · 분위기'.

    id 는 백업 풀의 영문 표기라 명언이 무엇이었는지 힌트가 된다(hugo-night 등).
    """
    if isinstance(row, dict):
        name = str(row.get("author") or "")
        english = str(row.get("author_en") or "").strip()
        quote_id = str(row.get("id") or "")
        if english and english not in name:
            name = "%s (%s)" % (name, english) if name else english
        elif name and quote_id and not quote_id.startswith("ai-"):
            name = "%s (%s)" % (name, quote_id)
        parts = [str(row.get("date") or ""), name, str(row.get("mood") or "")]
        title = _normalize_space(row.get("title") or "")
        if title:
            parts.append(title)
    else:
        parts = [str(row or "")]
    return " · ".join(part for part in parts if part).strip()


def claude_user_prompt(recent_entries=(), day=None, slot=""):
    """클로드에게 보내는 이번 회차 요청. 최근에 쓴 인물 목록을 함께 넘긴다."""
    day = day or today_kst()
    weekday = "월화수목금토일"[day.weekday()]
    label = dict((key, name) for key, name, _ in PUBLISH_SLOTS).get(slot or "")
    when = "%s(%s) %s 편" % (day.isoformat(), weekday, label or "자동")
    lines = []
    for row in recent_entries or ():
        line = _recent_entry_line(row)
        if line:
            lines.append("- " + line)
    lines = lines[:CLAUDE_HISTORY_LINES]
    history = "\n".join(lines) if lines else "- (최근 기록 없음 — 어떤 인물이든 좋다)"
    return ("오늘은 %s이다.\n\n"
            "[최근 사용 — 최근 %d일 기록이다. 이 인물·명언은 다시 쓰지 않는다]\n%s\n\n"
            "위 규칙대로 새 명언 하나를 골라 JSON 하나만 출력한다."
            % (when.strip(), RECENT_WINDOW_DAYS, history))


def claude_repair_prompt(problems):
    """규격을 어긴 초안을 한 번만 고쳐 달라고 할 때 보내는 문장."""
    lines = "\n".join("- " + str(problem) for problem in problems)
    return ("방금 출력이 아래 규격을 어겼다.\n%s\n\n"
            "고친 전체 JSON 하나만 다시 출력한다. 다른 말은 쓰지 않는다. "
            "글자 수를 줄일 때는 문장을 억지로 자르지 말고 뜻이 살아 있게 다시 쓴다.\n"
            "고친 대본은 처음부터 소리 내어 읽어 본다. 한국인이 읽었을 때 어색한 직역·번역투,"
            "주어가 빠진 줄, 앞뒤 문맥이 끊기는 줄(\"~다. ~다.\" 단문만 이어지는 모습)이"
            "하나라도 있으면 그 줄도 함께 자연스럽게 다시 쓴다. 뜻은 그대로 두고 말만 다듬는다."
            % lines)


def _claude_text(system, messages, timeout=CLAUDE_TIMEOUT, api_key="",
                 max_tokens=CLAUDE_MAX_TOKENS):
    """Claude Messages API 한 번 호출 → 본문 텍스트(main.py 와 같은 방식)."""
    key = api_key or claude_api_key()
    if not key:
        raise RuntimeError("ANTHROPIC_API_KEY 가 없습니다.")
    response = requests.post(
        CLAUDE_API_URL,
        headers={
            "x-api-key": key,
            "anthropic-version": CLAUDE_API_VERSION,
            "content-type": "application/json",
        },
        json={
            "model": CLAUDE_MODEL,
            "max_tokens": max_tokens,
            "temperature": CLAUDE_TEMPERATURE,
            "system": system,
            "messages": messages,
        },
        timeout=timeout,
    )
    if response.status_code != 200:
        raise RuntimeError("Claude error: " + str(response.status_code) + " "
                           + str(response.text)[:200])
    blocks = response.json().get("content") or []
    text = "".join(str(block.get("text") or "") for block in blocks
                   if isinstance(block, dict) and block.get("type") == "text")
    if not text.strip():
        raise RuntimeError("Claude 응답이 비었습니다.")
    return text


def parse_claude_json(text):
    """응답에서 JSON 객체 하나를 꺼낸다(코드블록·앞뒤 설명을 걷어 낸다)."""
    raw = str(text or "").strip()
    raw = re.sub(r"^```[a-zA-Z]*\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw).strip()
    start = raw.find("{")
    if start < 0:
        raise ValueError("JSON 객체를 찾지 못했습니다")
    try:
        payload, _ = json.JSONDecoder().raw_decode(raw[start:])
    except ValueError:
        raise ValueError("JSON 을 읽지 못했습니다: " + _short_error(raw[start:start + 120]))
    if not isinstance(payload, dict):
        raise ValueError("JSON 이 객체가 아닙니다")
    return payload


def _claude_lines(value):
    """모델이 준 줄 묶음(문자열 / 목록 / 목록의 목록)을 평평한 줄 목록으로."""
    items = []
    if isinstance(value, str):
        items = re.split(r"\r?\n+|\s+/\s+", value)
    else:
        for item in value or ():
            if isinstance(item, (list, tuple)):
                items.extend(item)
            else:
                items.append(item)
    lines = []
    for item in items:
        text = _normalize_space(str(item or "")).strip(" -·")
        if text:
            lines.append(text)
    return lines


def _claude_groups(value):
    """모델이 준 본론 대본을 컷별 줄 묶음([[줄, 줄], ...])으로 정리한다.

    컷별로 묶어서(목록의 목록) 주면 그 묶음을 그대로 살리고, 줄만 납작하게 주면
    두 줄씩 묶어 본론 컷을 만든다.
    """
    if isinstance(value, str):
        flat = _claude_lines(value)
        return [flat[index:index + BODY_LINES_PER_CUT]
                for index in range(0, len(flat), BODY_LINES_PER_CUT)]
    items = list(value or ())
    if items and all(isinstance(item, (list, tuple)) for item in items):
        return [lines for lines in (_claude_lines(item) for item in items) if lines]
    flat = _claude_lines(items)
    return [flat[index:index + BODY_LINES_PER_CUT]
            for index in range(0, len(flat), BODY_LINES_PER_CUT)]


B_CUT_LABELS = ("①상황", "②왜", "③무엇을", "④어떻게", "⑤오늘", "⑥내일")


def _joined_lines(lines):
    """두 줄을 붙인 한 문장(공백 하나)."""
    return _normalize_space(" ".join(str(line) for line in lines or [] if str(line).strip()))


def script_cuts(source):
    """B 대본의 6컷 줄 목록 — ①상황(intro_lines) + ②~⑤(body_lines) + ⑥(kill)."""
    source = source or {}
    intro = [str(line).strip() for line in (source.get("intro_lines") or []) if str(line).strip()]
    if not intro:
        ko = _normalize_space(source.get("ko") or "")
        intro = _field_lines([ko], B_INTRO_CHARS, 2) if ko else []
    bodies = [[str(line).strip() for line in (group or []) if str(line).strip()]
              for group in (source.get("body_lines") or [])]
    kill = [str(line).strip() for line in (source.get("kill") or source.get("kill_lines") or ())
            if str(line).strip()]
    return [list(intro)] + bodies + [list(kill)]


def _cut_line_problems(label, lines, max_chars, want_lines=(2,), min_chars=B_MIN_LINE_CHARS,
                       require_period=True):
    """컷 하나의 줄 수·글자 수·문장 완결성 — 문제 목록."""
    problems = []
    lines = [str(line).strip() for line in lines or [] if str(line).strip()]
    if len(lines) not in want_lines:
        problems.append("%s 자막은 %s줄이어야 합니다(지금 %d줄)"
                        % (label, "/".join(str(value) for value in want_lines), len(lines)))
        return problems
    for line in lines:
        if len(line) > max_chars:
            problems.append("%s 줄이 %d자를 넘습니다: '%s' (%d자)"
                            % (label, max_chars, line, len(line)))
        elif len(line) < min_chars:
            problems.append("%s 줄이 %d자보다 짧습니다: '%s'" % (label, min_chars, line))
    joined = _joined_lines(lines)
    bare = joined.rstrip(" .!?")
    if bare.endswith(B_CONNECTIVE_ENDINGS):
        problems.append("%s가 연결형으로 끝납니다(문장을 끝까지 쓰세요): '%s'" % (label, joined))
    elif require_period and not joined.rstrip().endswith((".", "!", "?")):
        problems.append("%s가 마침표로 끝나지 않습니다: '%s'" % (label, joined))
    return problems


def practical_cut_check(quote):
    """B 형식 「오늘의 한 동작」 6컷 검사 — 완결성·말투·체험담·숫자를 함께 본다."""
    quote = quote or {}
    problems = []
    cuts = script_cuts(quote)
    if len(cuts) != 6:
        problems.append("컷이 6개가 아닙니다(지금 %d개) — ①상황②왜③무엇을④어떻게⑤오늘⑥내일"
                        % len(cuts))
    for index, lines in enumerate(cuts[:6]):
        label = B_CUT_LABELS[index]
        if index == 5:
            problems.extend(_cut_line_problems(label, lines, B_KILL_LINE_CHARS, want_lines=(1,)))
        else:
            problems.extend(_cut_line_problems(label, lines, B_STORY_LINE_CHARS))
            joined = _joined_lines(lines)
            if len(joined) > B_JOINED_MAX_CHARS:
                problems.append("%s 두 줄을 붙이면 %d자입니다(합 %d자까지): '%s'"
                                % (label, len(joined), B_JOINED_MAX_CHARS, joined))
    body = _joined_lines([_joined_lines(lines) for lines in cuts])
    for tone in B_BANNED_TONES:
        if tone in body:
            problems.append("말투가 섞였습니다('%s' 사용) — 한 편은 '~해요/~하세요'체 하나로 씁니다"
                            % tone)
    for word in B_FAKE_EXPERIENCE:
        if word in body:
            problems.append("지어낸 체험담 표현이 있습니다: '%s'" % word)
    for word in B_HOSPITAL_WORDS:
        if word in body:
            problems.append("병원·치료 이야기가 들어갔습니다: '%s'" % word)
    numbers = sorted(set(B_NUMBER.findall(body)))
    if len(numbers) != 1:
        problems.append("숫자는 영상 전체에 정확히 1개여야 합니다(지금 %d개: %s)"
                        % (len(numbers), ", ".join(numbers) or "없음"))
    queries = [str(query).strip() for query in quote.get("queries") or [] if str(query).strip()]
    if len(queries) != 6:
        problems.append("사진 검색어(queries)가 6개가 아닙니다(지금 %d개) — 컷 ①~⑥ 에 하나씩 1:1"
                        % len(queries))
    hook = [str(line).strip() for line in (quote.get("hook_lines") or []) if str(line).strip()]
    if len(hook) != PINNED_TITLE_MAX_LINES:
        problems.append("상단 고정 제목(hook)은 %d줄이어야 합니다(지금 %d줄)"
                        % (PINNED_TITLE_MAX_LINES, len(hook)))
    for line in hook:
        if len(line) > PINNED_TITLE_LINE_CHARS:
            problems.append("hook 줄이 %d자를 넘습니다: '%s' (%d자)"
                            % (PINNED_TITLE_LINE_CHARS, line, len(line)))
        elif len(line) < PINNED_TITLE_MIN_CHARS:
            problems.append("hook 줄이 %d자보다 짧습니다: '%s'" % (PINNED_TITLE_MIN_CHARS, line))
    title = _normalize_space(quote.get("title") or "")
    if not title:
        problems.append("title 이 비었습니다")
    elif len(title) > 30:
        problems.append("title 이 30자를 넘습니다: '%s'" % title)
    problems.extend(banned_word_problems(title, cuts, hook, quote.get("keywords"),
                                         quote.get("answer"), quote.get("pose"),
                                         quote.get("muscles")))
    # 기준 v3(2026-12-19): 과장·공포 표현 차단 — '찢어진다/날아간다/무너진다' 류
    problems.extend(exaggeration_problems(title, cuts, hook, quote.get("keywords"),
                                          quote.get("answer"), quote.get("pose"),
                                          quote.get("muscles")))
    # 기준 v3(2026-12-19): 영문 브랜드 표기는 내부 의미일 뿐 — 콘텐츠 표면에는 한국어로만
    problems.extend(brand_spelling_problems(title, cuts, hook, quote.get("keywords"),
                                            quote.get("answer"), quote.get("pose"),
                                            quote.get("muscles")))
    return problems


def gureum_cut_lines(quote):
    """G 대본의 컷 네 줄 — ① intro_lines + ②~④ body_lines(컷당 한 줄)."""
    quote = quote or {}
    intro = [str(line).strip() for line in (quote.get("intro_lines") or []) if str(line).strip()]
    if not intro:
        ko = _normalize_space(quote.get("ko") or "")
        intro = [ko] if ko else []
    groups = [intro]
    groups.extend([[str(line).strip() for line in (group or []) if str(line).strip()]
                   for group in (quote.get("body_lines") or [])])
    return [group for group in groups if group]


def gureum_cut_problems(quote):
    """G 형식(구름이 지정 대본) 검사 — 문제 목록과 경고 목록.

    구름이가 쓴 문장은 고치지 않는다. 막는 것은 세 가지뿐이다:
      ① 컷이 4~7개가 아님  ② 한 컷이 세 줄 이상  ③ 한 줄이 화면 안전 상한(22자)을 넘음
    그리고 금지어 9개(기준 v2 [4])와 병원·수술 같은 의료 단어는 막는다.
    한 줄 12~20자·4컷 17초로 조이던 제한은 없앴다(2026-12-16) — 그 제한 때문에 두 줄로
    나눠야 할 문장을 한 줄에 구겨 넣어 "말은 되는 속도" 같은 이상한 말이 나갔다.
    M·B 의 '숫자 1개·8~12자' 규칙은 지정 대본에 적용하지 않는다(그 규칙은 AI 대본용).
    '관절'과 제품 pitch 낱말은 막지 않고 경고만 남긴다(구름이 대본을 그대로 쓰는 것이 원칙).
    """
    quote = quote or {}
    problems, warnings = [], []
    groups = gureum_cut_lines(quote)
    if not G_CUTS_MIN <= len(groups) <= G_CUTS_MAX:
        problems.append("컷이 %d~%d개여야 합니다(지금 %d개) — 4컷이면 ①상황 ②원인 ③행동 ④결과"
                        % (G_CUTS_MIN, G_CUTS_MAX, len(groups)))
    lines = []
    for index, group in enumerate(groups):
        label = G_CUT_LABELS[index] if index < len(G_CUT_LABELS) else "%d컷" % (index + 1)
        if len(group) > G_MAX_LINES_PER_CUT:
            problems.append("%s 자막이 %d줄입니다 — 한 컷은 두 줄까지입니다"
                            % (label, len(group)))
        for line in group:
            lines.append(line)
            compact = re.sub(r"\s+", "", line)
            if "\n" in line:
                problems.append("%s에 줄바꿈이 한 줄 안에 들어 있습니다" % label)
            if len(compact) > G_LINE_CHARS:
                problems.append("%s 줄이 공백을 뺀 %d자를 넘습니다(지금 %d자): '%s'"
                                % (label, G_LINE_CHARS, len(compact), line))
            elif len(compact) > G_LINE_WARN_CHARS:
                warnings.append("%s 줄이 %d자입니다(권고 %d자 이하)"
                                % (label, len(compact), G_LINE_WARN_CHARS))
            if len(compact) < G_MIN_LINE_CHARS:
                problems.append("%s 줄이 %d자보다 짧습니다: '%s'"
                                % (label, G_MIN_LINE_CHARS, line))
    problems.extend(banned_word_problems(
        quote.get("title"), groups, quote.get("hook_lines"), quote.get("caption_lines"),
        quote.get("keywords"), quote.get("tags")))
    problems.extend(exaggeration_problems(
        quote.get("title"), groups, quote.get("hook_lines"), quote.get("caption_lines"),
        quote.get("keywords"), quote.get("tags")))
    problems.extend(brand_spelling_problems(
        quote.get("title"), groups, quote.get("hook_lines"), quote.get("caption_lines"),
        quote.get("keywords"), quote.get("tags")))
    # 기준 v3(2026-12-19): 4기둥·엄지 축 연결·컷별 프롬프트(실물 양말 스펙)
    problems.extend(content_v3.pillar_problems(quote.get("pillar")))
    if not str(quote.get("pillar") or "").strip():
        warnings.append("[v3] 4기둥(제품·이론·운동법·팀)이 적혀 있지 않습니다 — 기획서에 하나를 정해 주세요")
    if not str(quote.get("axis_link") or "").strip():
        warnings.append("[v3] 엄지 축 연결 문장(axis_link)이 없습니다 — 모든 영상은 엄지 축에 연결돼야 합니다")
    prompts = [str(item or "") for item in (quote.get("cut_prompts") or [])
               if str(item or "").strip()]
    if not prompts:
        warnings.append("[v3] 컷별 생성 프롬프트가 없습니다 — 양말이 나오면 실물 스펙(발목 커프 가로·태극)을 꼭 넣어 주세요")
    for index, prompt in enumerate(prompts, start=1):
        problems.extend("%d컷 %s" % (index, note)
                        for note in content_v3.sock_prompt_problems(prompt))
        warnings.extend("%d컷 %s" % (index, note)
                        for note in content_v3.sock_prompt_warnings(prompt))
    whole = " ".join(lines)
    for word in B_HOSPITAL_WORDS:
        if word in whole:
            problems.append("병원·치료 이야기가 들어갔습니다: '%s'" % word)
    for word in list(B_FAKE_EXPERIENCE) + ["관절"]:
        if word in whole:
            warnings.append("주의 낱말이 있습니다: '%s'" % word)
    for word in G_PITCH_WORDS:
        if word in whole:
            warnings.append("제품 pitch 낱말이 있습니다: '%s'" % word)
    hook = [str(line).strip() for line in (quote.get("hook_lines") or []) if str(line).strip()]
    for line in hook:
        if len(line) > G_PINNED_MAX_CHARS:
            warnings.append("상단 제목 줄이 %d자입니다(권고 %d자): '%s'"
                            % (len(line), G_PINNED_MAX_CHARS, line))
    return problems, warnings


def gureum_cut_check(quote):
    """G 형식 검사 — 문제 목록만(ai_quote_check 가 이 함수를 쓴다)."""
    return gureum_cut_problems(quote)[0]


def gureum_from_payload(data, day=None, slot="", normalized=False):
    """구름이 지정 대본(큐 JSON) → 이 파이프라인의 quote dict + 문제 목록.

    문장은 한 글자도 바꾸지 않는다 — 컷마다 한 줄 또는 두 줄·캠션 3줄·상단 제목 2줄을 그대로 싣는다.
    normalized=True 면 이미 gureum_queue.normalize 를 거친 dict 를 그대로 쓴다.
    """
    day = day or today_kst()
    if gureum_queue is None:
        raise ValueError("구름이 큐 모듈(gureum_queue.py)이 없습니다")
    payload = data if normalized else gureum_queue.normalize(data, day=day, slot=slot)
    texts = [cut["text"] for cut in payload["cuts"]]
    # 컷마다의 자막 줄 — 두 줄이면 두 줄 그대로 화면에 올린다.
    cut_lines = [list(cut.get("lines") or [cut.get("text") or ""])
                 for cut in payload["cuts"]]
    queries = gureum_queue.guess_queries(payload["cuts"])
    quote = {
        "id": (str(payload.get("id") or "").strip()
               or "gureum-%s-%s" % (day.strftime("%Y%m%d"),
                                    gureum_queue.slot_key(slot) or "auto")),
        "format": G_FORMAT,
        "source": payload.get("source") or "gureum",
        # 기준 v3(2026-12-19): 4기둥·엄지 축 연결 문장·컷별 생성 프롬프트
        "pillar": payload.get("pillar") or "",
        "axis_link": payload.get("axis_link") or "",
        "cut_prompts": [str(cut.get("prompt") or "") for cut in payload["cuts"]],
        "author": "유엠스포츠",
        "author_en": "",
        "role": "",
        "original": "",
        "context": "",
        "ko": texts[0],
        "intro_lines": cut_lines[0],
        "story": tuple(texts[1:]),
        "body_lines": [list(lines) for lines in cut_lines[1:]],
        "cut_lines": [list(lines) for lines in cut_lines],
        "kill": tuple(),
        "hook_lines": list(payload.get("pinned_title") or []),
        "caption_lines": list(payload.get("caption") or []),
        "answer": "",
        "pose": "",
        "muscles": "",
        "mood": DEFAULT_MOOD,
        "title": payload.get("title") or texts[0],
        "keywords": list(payload.get("tags") or [])[:4],
        "themes": [],
        "queries": tuple(queries[:len(texts)]),
        "ai": False,
        "queue_warnings": list(payload.get("warnings") or []),
    }
    problems = gureum_cut_check(quote)
    return quote, problems


def ai_quote_check(quote):
    """대본이 화면 규격(컷 수·줄 수·글자 수)에 맞는지 본다. 문제 목록을 돌려준다."""
    problems = []
    fmt = script_format(quote)
    if fmt == G_FORMAT:
        return gureum_cut_check(quote)
    if fmt == B_FORMAT:
        return practical_cut_check(quote)
    story_chars, _, kill_chars, kill_count = line_limits(quote)
    low, high = body_cut_range(fmt)
    # A 형식은 한 컷에 세 줄까지 허용하고 전체 6~8줄, B 형식은 한 컷 한 줄(합 2줄)이다.
    per_cut_cap = 1 if fmt == B_FORMAT else BODY_LINES_MAX_PER_CUT
    min_lines, max_lines = ((low, high) if fmt == B_FORMAT
                            else (MIN_STORY_LINES, MAX_STORY_LINES_AI))
    if not quote.get("author"):
        problems.append("author 가 비었습니다")
    if not quote.get("ko"):
        problems.append("ko(첫 자막)가 비었습니다")
    elif fmt == B_FORMAT:
        # B 형식의 ko 는 첫 컷(상황) 한 줄이다 — 짧고 바로 꽂히게 쓴다.
        if len(quote["ko"]) > B_INTRO_CHARS:
            problems.append("ko(첫 컷 한 줄)가 %d자입니다(최대 %d자)"
                            % (len(quote["ko"]), B_INTRO_CHARS))
    else:
        if len(quote["ko"]) > CLAUDE_KO_CHARS:
            problems.append("ko 가 %d자입니다(최대 %d자)" % (len(quote["ko"]), CLAUDE_KO_CHARS))
        try:
            fit_quote_lines(quote["ko"])
        except ValueError:
            problems.append("ko 가 1컷 %d줄(한 줄 %d자) 안에 들어가지 않습니다: %s"
                            % (MAX_BUILD_LINES, MAX_LINE_CHARS, quote["ko"]))
    groups = [list(group or ()) for group in (quote.get("body_lines") or ())]
    total_lines = sum(len(group) for group in groups)
    if not (low <= len(groups) <= high):
        problems.append("본론은 %d~%d컷(지금 %d컷)이어야 합니다"
                        % (low, high, len(groups)))
    if not (min_lines <= total_lines <= max_lines):
        problems.append("본론 줄은 모두 %d~%d줄이어야 합니다(지금 %d줄)"
                        % (min_lines, max_lines, total_lines))
    for index, group in enumerate(groups, start=1):
        if not group:
            problems.append("%d번째 본론 컷이 비었습니다" % index)
        if len(group) > per_cut_cap:
            problems.append("%d번째 본론 컷이 %d줄입니다(한 컷 %d줄까지)"
                            % (index, len(group), per_cut_cap))
        for line in group:
            if len(line) > story_chars:
                problems.append("본론 줄이 %d자를 넘습니다: '%s' (%d자)"
                                % (story_chars, line, len(line)))
    kill = list(quote.get("kill") or ())
    if not kill:
        problems.append("kill 이 비었습니다")
    for line in kill:
        if len(line) > kill_chars:
            problems.append("kill 줄이 %d자를 넘습니다: '%s' (%d자)"
                            % (kill_chars, line, len(line)))
    if len(kill) > kill_count:
        problems.append("kill 은 %d줄까지만 됩니다(지금 %d줄)" % (kill_count, len(kill)))
    # 상단 고정 제목(2줄 훅): AI 가 쓴 대본은 반드시 두 줄이 있어야 화면 위가 비지 않는다.
    hook = [str(line).strip() for line in (quote.get("hook_lines") or ()) if str(line).strip()]
    if quote.get("ai") and not hook:
        problems.append("hook(상단 고정 제목 2줄)이 비었습니다")
    if hook and len(hook) != PINNED_TITLE_MAX_LINES:
        problems.append("hook(상단 고정 제목)은 %d줄이어야 합니다(지금 %d줄)"
                        % (PINNED_TITLE_MAX_LINES, len(hook)))
    for line in hook:
        if len(line) > PINNED_TITLE_LINE_CHARS:
            problems.append("hook 줄이 %d자를 넘습니다: '%s' (%d자)"
                            % (PINNED_TITLE_LINE_CHARS, line, len(line)))
        elif len(line) < PINNED_TITLE_MIN_CHARS:
            problems.append("hook 줄이 %d자보다 짧습니다: '%s'"
                            % (PINNED_TITLE_MIN_CHARS, line))
    problems.extend(banned_word_problems(
        quote.get("title"), quote.get("ko"), quote.get("story"),
        quote.get("body_lines"), quote.get("kill"), quote.get("context"),
        quote.get("keywords"), quote.get("answer"), quote.get("pose"),
        quote.get("muscles"), quote.get("hook_lines")))
    problems.extend(exaggeration_problems(
        quote.get("title"), quote.get("ko"), quote.get("story"),
        quote.get("body_lines"), quote.get("kill"), quote.get("context"),
        quote.get("keywords"), quote.get("answer"), quote.get("pose"),
        quote.get("muscles"), quote.get("hook_lines")))
    problems.extend(brand_spelling_problems(
        quote.get("title"), quote.get("ko"), quote.get("story"),
        quote.get("body_lines"), quote.get("kill"), quote.get("context"),
        quote.get("keywords"), quote.get("answer"), quote.get("pose"),
        quote.get("muscles"), quote.get("hook_lines")))
    return problems


def _entry_people(entries):
    """최근 기록 줄들에서 인물 비교 열쇠를 모은다(한글 이름 + 영문 표기)."""
    keys = set()
    for row in entries or ():
        if not isinstance(row, dict):
            continue
        for name in (row.get("author"), row.get("author_en")):
            key = _person_key(name)
            if key:
                keys.add(key)
    return keys


def ai_quote_from_payload(data, day=None, slot="", recent_authors=(), recent_people=None):
    """클로드가 준 JSON → 명언 풀(QUOTES)과 같은 모양의 항목 + 문제 목록.

    문제가 있어도 읽을 수 있는 값은 모두 채워 돌려준다(보정 요청에 쓰기 위해서).
    """
    day = day or today_kst()
    data = data if isinstance(data, dict) else {}
    author = _normalize_space(data.get("author") or "")
    role = _normalize_space(data.get("context") or "")
    ko = _normalize_space(data.get("ko") or "")
    # 본론은 컷별 묶음으로 받는다("body"/"body_cuts" 가 있으면 그쪽을 본다).
    raw_body = data.get("body") or data.get("body_cuts") or data.get("story")
    body_groups = _claude_groups(raw_body)
    story = [line for group in body_groups for line in group]
    kill = _claude_lines(data.get("kill"))
    mood = data.get("mood") if data.get("mood") in MOODS else DEFAULT_MOOD
    title = _normalize_space(data.get("title") or "")
    queries = [query for query in _claude_lines(data.get("queries")) if query]
    keywords = [word for word in _claude_lines(data.get("keywords")) if word][:4]
    # 상단 고정 제목(2줄 훅). 필드 이름은 hook — 예전 응답의 hook_lines 도 받아 준다.
    hook = _claude_lines(data.get("hook") or data.get("hook_lines")
                         or data.get("pinned_title"))[:PINNED_TITLE_MAX_LINES]
    beats = beats_for({"format": "A", "body_lines": body_groups})
    quote = {
        "id": "ai-%s-%s" % (day.strftime("%Y%m%d"), slot or "auto"),
        "format": "A",
        "author": author,
        "author_en": _normalize_space(data.get("author_en") or ""),
        "role": role,
        "original": _normalize_space(data.get("original") or ""),
        "ko": ko,
        "story": tuple(story),
        "body_lines": [list(group) for group in body_groups],
        "kill": tuple(kill),
        # 캡션의 배경 한 줄은 출전(source). 없으면 비워 둔다.
        "context": _normalize_space(data.get("source") or ""),
        "hook_lines": list(hook),
        "mood": mood,
        "title": title or _normalize_space(" ".join(kill or story[:2])),
        "keywords": keywords,
        "themes": [],
        "queries": tuple(align_beat_queries(queries, mood=mood, beats=beats)),
        "ai": True,
    }
    problems = ai_quote_check(quote)
    # 인물 중복은 한글 이름만이 아니라 영문 표기까지 같은 사람으로 보고 막는다.
    banned = {_person_key(name) for name in (recent_authors or ()) if str(name).strip()}
    banned |= {key for key in (recent_people or ()) if key}
    banned.discard("")
    if banned and (_person_key(author) in banned
                   or _person_key(quote.get("author_en")) in banned):
        problems.append("최근에 쓴 인물입니다: " + author)
    return quote, problems


def generate_quote_with_claude(recent_entries=(), day=None, slot="",
                               timeout=CLAUDE_TIMEOUT):
    """최근 기록을 피해 새 명언·대본을 클로드에게 받는다.

    성공하면 QUOTES 항목과 같은 모양의 dict, 실패하면 None(부르는 쪽이 백업 풀을 쓴다).
    규격 위반은 한 번만 보정 요청을 보내고, 그래도 안 맞으면 포기한다(영상은 백업으로 나간다).
    """
    key = claude_api_key()
    if not key:
        print("[AI] Skip (no ANTHROPIC_API_KEY)", flush=True)
        return None
    day = day or today_kst()
    # 프롬프트에 보여 준 만큼만 중복으로 본다(모델이 볼 수 없는 기록을 위반으로 잡지 않는다).
    entries = list(recent_entries or ())[:CLAUDE_HISTORY_LINES]
    authors = []
    for row in entries:
        name = row.get("author") if isinstance(row, dict) else ""
        if name and name not in authors:
            authors.append(name)
    people = _entry_people(entries)
    messages = [{"role": "user", "content": claude_user_prompt(entries, day=day, slot=slot)}]
    try:
        draft = _claude_text(CLAUDE_SYSTEM_PROMPT, messages, timeout=timeout, api_key=key)
    except Exception as exc:
        print("[AI] 실패: " + _short_error(exc), flush=True)
        return None
    try:
        payload = parse_claude_json(draft)
    except ValueError as exc:
        print("[AI] 실패: " + _short_error(exc), flush=True)
        return None
    quote, problems = ai_quote_from_payload(payload, day=day, slot=slot,
                                            recent_authors=authors, recent_people=people)
    if problems:
        print("[AI] 보정 1회: " + " / ".join(problems), flush=True)
        messages = messages + [
            {"role": "assistant", "content": draft},
            {"role": "user", "content": claude_repair_prompt(problems)},
        ]
        try:
            fixed = _claude_text(CLAUDE_SYSTEM_PROMPT, messages, timeout=timeout, api_key=key)
            quote, problems = ai_quote_from_payload(parse_claude_json(fixed), day=day,
                                                    slot=slot, recent_authors=authors,
                                                    recent_people=people)
        except Exception as exc:
            print("[AI] 보정 실패: " + _short_error(exc), flush=True)
            return None
        if problems:
            print("[AI] 보정 뒤에도 규격 위반: " + " / ".join(problems), flush=True)
            return None
    print("[AI] 작성: %s — %s" % (quote.get("author") or "", quote.get("title") or ""),
          flush=True)
    return quote


# ---------------------------------------------------------------------------
# Q 형식(한 문장 + 한 동작) — 2026-12-16 오전 08:30 슬롯
# ---------------------------------------------------------------------------
# 13.5초 두 컷: ① 화면 가득한 운동 장면 + 한국어 명언 두 줄 + "— 손흥민"
#               ② 같은 계열 장면 + '오늘의 동작' 한 줄 + "— 유엠스포츠"
# 상단 제목·아울트로·면책 없음. 화면에 올라가는 글자는 그 두 컷뿐이다.
#
# 2026-12-16 개편의 핵심: **AI 는 번역하지 않는다.**
#   - 12-16 08:33 영상은 위 제목 "쏘지 않으면 아무것도 없다" / 자막 "던지지 않은 슛은
#     백이면 백 안 들어간다" 로 한 영상에 두 개의 번역이 떴다. "Don't count the days..." 는
#     뜻(날짜를 세지 말고 하루를 채워라)이 사라졌다.
#   - 원인은 프롬프트가 "32자 안에 번역하라" 고 시킨 것이다. 그 규칙을 없애고,
#     사람이 출처까지 확인해 확정한 문장 풀(assets/quote_pool_ko.json)에서 quote_id 로
#     고르게 한다. AI 가 준 lines 가 풀과 한 글자라도 다르면 반려한다.
#   - 한국 선수가 한국어로 남긴 말이 1순위, 외국 선수는 정착 번역만.
# ---------------------------------------------------------------------------
QUOTE_POOL_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "assets", "quote_pool_ko.json")
_QUOTE_POOL_CACHE = []


def load_quote_pool(path=None):
    """사람이 확정한 명언 풀. 파일이 없으면 빈 목록(부르는 쪽이 백업으로 간다)."""
    global _QUOTE_POOL_CACHE
    path = path or QUOTE_POOL_FILE
    if path == QUOTE_POOL_FILE and _QUOTE_POOL_CACHE:
        return _QUOTE_POOL_CACHE
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except Exception as exc:   # noqa: BLE001 - 풀이 없어도 앱은 죽지 않는다
        print("[Pool] 명언 풀을 읽지 못했습니다: " + _short_error(exc), flush=True)
        return []
    entries = [row for row in (data.get("entries") or [])
               if isinstance(row, dict) and str(row.get("id") or "").strip()]
    if path == QUOTE_POOL_FILE:
        _QUOTE_POOL_CACHE = entries
    return entries


def quote_pool_entry(quote_id, pool=None):
    """풀에서 id 로 한 항목(없으면 None)."""
    key = str(quote_id or "").strip()
    for row in (pool if pool is not None else load_quote_pool()):
        if str(row.get("id") or "") == key:
            return row
    return None


def quote_pool_prompt_text(entries=None):
    """프롬프트에 넣는 문장 풀 — id | 인물 | 화면 두 줄 | 동작 예."""
    rows = []
    for row in (entries if entries is not None else load_quote_pool()):
        rows.append("- %s | %s | %s | 동작 예: %s"
                    % (row.get("id"), row.get("author"),
                       " / ".join(row.get("lines") or []), row.get("action") or "-"))
    return "\n".join(rows) or "- (빈 풀)"


CLAUDE_LEAN_SYSTEM_PROMPT = """당신은 유엠스포츠(@umsportskorea) 쇼츠의 대본을 고르는 사람이다.
13초 세로 영상, 두 컷. 한국 선수가 한국어로 남긴 문장 하나와, 오늘 바로 해볼 동작 한 줄만 올라간다.
문장은 새로 쓰지도, 번역하지도 않는다. 아래 [문장 풀]에서 하나를 고르기만 한다.

[이 영상]
- ① 운동 장면을 화면 가득 깔고, 그 아래 선수의 문장 두 줄. 문장 밑에 "— 손흥민" 작게.
- ② 같은 계열의 다른 장면 위에 오늘의 동작 한 줄, 그 밑에 "— 유엠스포츠".
- 설명·해설·비유·체험담·면책은 넣지 않는다. 화면 글자는 그 두 컷뿐이고 상단 제목도 없다.

[문장 — 새로 쓰지 않는다]
- [문장 풀]에 있는 것만 쓴다. 번역하지 않는다. 요약하지 않는다. 낱말을 바꾸지 않는다.
- 풀의 lines 를 그대로 쓴다(화면에서 두 줄로 나뉜 그대로).
- 풀에 없는 인물·문장을 만들지 않는다. 확인하지 못한 출처를 지어내지 않는다.
- [최근 사용] 목록의 id·인물은 다시 쓰지 않는다. 풀에서 아직 안 쓴 것을 고른다.

[오늘의 동작 — 한 줄]
- 6~16자 한 줄. 동작과 숫자만. 예) "오늘 3세트 즐겨요." "오늘 잽 30초."
- 문장의 뜻과 이어져야 한다. '노력' 문장이면 동작도 한 세트 더 하는 쪽으로 고른다.
- 숫자는 하나만 쓴다(초 또는 회 또는 세트).
- 진단·치료·교정·예방을 말하지 않는다. 병원·약·수술 이야기를 넣지 않는다.

[화면 규격]
- title: 영상 제목. 20자 이내. 인물 이름을 넣지 않는다. 문장을 그대로 되풀이하지 않는다.
- queries: 영문 사진 검색어 정확히 2개 — ① 문장 컷 ② 동작 컷. 한 영상은 한 종목·한 장면 계열.
  빈 경기장·빈 관중석·장비 진열(empty stadium, empty seats, bleachers, shoes shelf) 금지.
- mood: warm_piano | epic_orchestra | quiet_grit

[절대 지킬 선]
- """ + BANNED_WORDS_RULE + """
- 확인하지 않은 수치·연구·사례를 지어내지 않는다. 병원·치료 이야기, 면책 문구를 넣지 않는다.
""" + EXAGGERATION_RULE + """

[출력]
아래 키를 가진 JSON 객체 하나만 출력한다. 설명·인사말·코드블록 표시를 붙이지 않는다.
{
  "quote_id": "문장 풀의 id",
  "author": "풀의 인물 이름",
  "lines": ["풀의 첫 줄", "풀의 둘째 줄"],
  "action": "오늘의 동작 한 줄 (6~16자, 숫자 하나)",
  "title": "제목 (20자 이내)",
  "mood": "warm_piano | epic_orchestra | quiet_grit",
  "keywords": ["낱말", "낱말"],
  "queries": ["영문 검색어 1", "영문 검색어 2"]
}
"""


def lean_user_prompt(recent_entries=(), day=None, slot="", pool=None):
    """Q 형식 요청 — 최근 기록 + 문장 풀. 모델은 풀에서 고르기만 한다."""
    base = claude_user_prompt(recent_entries, day=day, slot=slot)
    return (base + "\n\n[문장 풀 — 이 안에서 quote_id 로 하나만 고른다. 새로 쓰지 않는다]\n"
            + quote_pool_prompt_text(pool))


# ---------------------------------------------------------------------------
# M 형식(오전 「한 동작」) — 12초 세 컷, 명언 없이 오늘 할 동작만
# ---------------------------------------------------------------------------
# 인기 운동 채널(피지오스튜디오 12초 180만 회 등)은 한 화면에 한 생각만 담는다.
# 우리도 오전은 문장 세 개(①상황 ②동작 ③결과)와 숫자 하나로 끝낸다.
# 상단 고정 제목 2줄(줄당 5~9자)이 후킹을 맡고, 첫 사진은 부위 클로즈업이다.
# ---------------------------------------------------------------------------
M_CUT_LABELS = ("①상황", "②동작", "③결과")

CLAUDE_ACTION_SYSTEM_PROMPT = """당신은 유엠스포츠(@umsportskorea) 쇼츠의 대본을 쓰는 사람이다.
12초 세로 영상, 세 컷. 오늘 바로 따라 할 동작 하나만 다룬다. 명언·비유·설명은 없다.

[이 영상]
- ① 부위 클로즈업 사진 위에 한 문장 — "너 지금 이렇지?" 하고 자기 몸을 대입하게 만든다.
- ② 같은 부위의 동작 사진 위에 한 문장 — 무엇을 어떻게 하는지.
- ③ 결과 사진 위에 한 문장 — 하면 어떻게 되는지.
- 화면 글자는 이 세 문장과 위 고정 제목 두 줄뿐이다. 인사·자기소개·면책은 없다.

[상단 고정 제목 — 두 줄, 줄당 5~9자]
- 1줄: 증상이나 상황. 예) "발목이 자꾸 접히면"
- 2줄: 할 일과 숫자. 예) "3분만 확인해요"
- 두 줄 모두 9자를 넘기지 않는다. 물음표로 끝내도 된다.

[말투]
- 전부 "~해요 / ~하세요"체 하나로 쓴다. ("~합니다"체, "~죠", "~거든요", "~더라고요" 금지)
- 주어를 뺀 결과문을 쓰지 않는다. "엉덩이 힘이 빠져서예요"(X) → "발목이 버티질 못해서예요"(O)
- 지어낸 체험담("저도 그랬는데", "해봤더니")·병원·약·수술 이야기를 넣지 않는다.
- 진단하거나 낫는다고 약속하지 않는다.

[숫자 — 하나]
- 세 문장을 통틀어 아라비아 숫자를 정확히 하나만 쓴다. "3분", "30초", "10회" 가운데 하나.
- 숫자는 지불할 시간을 먼저 정해 준다(인기 채널의 공통점).

[주제]
- 오전은 가벼운 스트레칭·생활 습관·장비 점검처럼 부담 없이 따라 할 수 있는 것.
  (발목·종아리·어깨·손목·허리·발바닥, 양말·신발끈·보호대처럼 매일 쓰는 장비)
- 최근 영상과 같은 부위를 반복하지 않는다.

""" + THUMBS_AXIS_RULE + """

""" + EXAGGERATION_RULE + """

[절대 지킬 선]
- """ + BANNED_WORDS_RULE + """
- 확인하지 않은 수치·연구를 지어내지 않는다.

[출력]
아래 키를 가진 JSON 객체 하나만 출력한다. 설명·인사말·코드블록 표시를 붙이지 않는다.
{
  "topic": "주제 한 줄",
  "hook": ["위 제목 1줄 (5~9자)", "위 제목 2줄 (5~9자)"],
  "cuts": [["① 상황 한 줄 (8~16자)"], ["② 동작 한 줄 (8~16자)"], ["③ 결과 한 줄 (8~16자)"]],
  "title": "유튜브 제목 (30자 이내)",
  "mood": "warm_piano | epic_orchestra | quiet_grit",
  "keywords": ["낱말", "낱말", "낱말"],
  "queries": ["close up ① 부위 클로즈업", "② 동작 장면", "③ 결과 장면"]
}

[queries — 사진 검색어]
3개 — 컷 ①~③ 에 하나씩 1:1. ①은 반드시 "close up"으로 시작하고 부위 명사(ankle, calf, knee,
shoulder, wrist, foot, sock, lace, insole)를 넣는다. 한 영상은 한 장면 계열로 통일한다.
빈 경기장·빈 의자(empty stadium, empty seats, bleachers)는 쓰지 않는다.
"""


def action_from_payload(data, day=None, slot=""):
    """클로드 M 형식 JSON → 명언 항목과 같은 모양의 dict + 문제 목록(세 컷)."""
    day = day or today_kst()
    data = data if isinstance(data, dict) else {}
    raw = data.get("cuts") or []
    groups = [_claude_lines(cut) for cut in raw] if isinstance(raw, (list, tuple)) else []
    groups = [group for group in groups if group]
    intro = groups[0] if len(groups) > 0 else []
    body = groups[1] if len(groups) > 1 else []
    kill = groups[2] if len(groups) > 2 else []
    mood = data.get("mood") if data.get("mood") in MOODS else DEFAULT_MOOD
    hook = _claude_lines(data.get("hook") or data.get("hook_lines"))[:PINNED_TITLE_MAX_LINES]
    title = _normalize_space(data.get("title") or "")
    queries = [query for query in _claude_lines(data.get("queries")) if query]
    quote = {
        "id": "ai-action-%s-%s" % (day.strftime("%Y%m%d"), slot or "auto"),
        "format": M_FORMAT,
        "author": KO_WORDMARK,
        "author_en": "",
        "role": "",
        "original": "",
        "ko": _normalize_space(" ".join(intro)),
        "intro_lines": list(intro),
        "story": tuple(body),
        "body_lines": [list(body)] if body else [],
        "kill": tuple(kill),
        "kill_lines": list(kill),
        "context": "",
        "hook_lines": list(hook),
        "mood": mood,
        "title": title or _normalize_space(" ".join(hook)),
        "keywords": [word for word in _claude_lines(data.get("keywords")) if word][:3],
        "queries": tuple(align_beat_queries(queries, mood=mood, beats=M_BEATS)),
        "ai": True,
    }
    return quote, action_check(quote)


def action_check(quote):
    """M 형식(오전 한 동작) 검사 — 세 컷·한 줄·완결성·말투·숫자 하나·제목 두 줄."""
    quote = quote or {}
    problems = []
    cuts = [list(quote.get("intro_lines") or []),
            list((quote.get("body_lines") or [[]])[0] if quote.get("body_lines") else []),
            list(quote.get("kill_lines") or quote.get("kill") or [])]
    if any(not cut for cut in cuts):
        problems.append("세 컷(①상황 ②동작 ③결과)이 모두 차 있어야 합니다")
    for index, (label, lines) in enumerate(zip(M_CUT_LABELS, cuts), start=1):
        problems.extend(_cut_line_problems(label, lines, M_LINE_CHARS, want_lines=(1,),
                                           min_chars=M_MIN_LINE_CHARS,
                                           require_period=(index == 3)))
    body = _joined_lines([_normalize_space(" ".join(cut)) for cut in cuts])
    for tone in B_BANNED_TONES:
        if tone in body:
            problems.append("말투가 섞였습니다('%s' 사용) — 한 편은 '~해요/~하세요'체 하나로" % tone)
    for word in B_FAKE_EXPERIENCE:
        if word in body:
            problems.append("지어낸 체험담 표현이 있습니다: '%s'" % word)
    for word in B_HOSPITAL_WORDS:
        if word in body:
            problems.append("병원·치료 이야기가 들어갔습니다: '%s'" % word)
    numbers = sorted(set(B_NUMBER.findall(body)))
    if len(numbers) != 1:
        problems.append("숫자는 영상 전체에 정확히 1개여야 합니다(지금 %d개: %s)"
                        % (len(numbers), ", ".join(numbers) or "없음"))
    hook = [str(line).strip() for line in (quote.get("hook_lines") or []) if str(line).strip()]
    if len(hook) != PINNED_TITLE_MAX_LINES:
        problems.append("상단 고정 제목(hook)은 %d줄이어야 합니다(지금 %d줄)"
                        % (PINNED_TITLE_MAX_LINES, len(hook)))
    for line in hook:
        if len(line) > PINNED_TITLE_LINE_CHARS:
            problems.append("hook 줄이 %d자를 넘습니다: '%s' (%d자)"
                            % (PINNED_TITLE_LINE_CHARS, line, len(line)))
        elif len(line) < PINNED_TITLE_MIN_CHARS:
            problems.append("hook 줄이 %d자보다 짧습니다: '%s'" % (PINNED_TITLE_MIN_CHARS, line))
    title = _normalize_space(quote.get("title") or "")
    if not title:
        problems.append("title 이 비었습니다")
    elif len(title) > 30:
        problems.append("title 이 30자를 넘습니다: '%s'" % title)
    queries = [str(query).strip() for query in quote.get("queries") or [] if str(query).strip()]
    if len(queries) != len(M_BEATS):
        problems.append("사진 검색어(queries)가 %d개가 아닙니다(지금 %d개)"
                        % (len(M_BEATS), len(queries)))
    problems.extend(banned_word_problems(title, cuts, hook, quote.get("keywords")))
    problems.extend(exaggeration_problems(title, cuts, hook, quote.get("keywords")))
    problems.extend(brand_spelling_problems(title, cuts, hook, quote.get("keywords")))
    return problems


def generate_action_with_claude(recent_entries=(), day=None, slot="", timeout=CLAUDE_TIMEOUT):
    """M 형식 대본을 클로드에게 받는다. 실패하면 None(부르는 쪽이 백업으로 간다)."""
    key = claude_api_key()
    if not key:
        print("[AI-M] Skip (no ANTHROPIC_API_KEY)", flush=True)
        return None
    day = day or today_kst()
    entries = list(recent_entries or ())[:CLAUDE_HISTORY_LINES]
    messages = [{"role": "user",
                 "content": practical_user_prompt(entries, day=day, slot=slot)}]
    try:
        draft = _claude_text(CLAUDE_ACTION_SYSTEM_PROMPT, messages,
                             timeout=timeout, api_key=key)
        quote, problems = action_from_payload(parse_claude_json(draft), day=day, slot=slot)
    except Exception as exc:
        print("[AI-M] 실패: " + _short_error(exc), flush=True)
        return None
    if problems:
        print("[AI-M] 보정 1회: " + " / ".join(problems), flush=True)
        messages = messages + [
            {"role": "assistant", "content": draft},
            {"role": "user", "content": claude_repair_prompt(problems)},
        ]
        try:
            fixed = _claude_text(CLAUDE_ACTION_SYSTEM_PROMPT, messages,
                                 timeout=timeout, api_key=key)
            quote, problems = action_from_payload(parse_claude_json(fixed), day=day, slot=slot)
        except Exception as exc:
            print("[AI-M] 보정 실패: " + _short_error(exc), flush=True)
            return None
        if problems:
            print("[AI-M] 보정 뒤에도 규격 위반: " + " / ".join(problems), flush=True)
            return None
    print("[AI-M] 작성: %s" % (quote.get("title") or ""), flush=True)
    return quote


ACTION_BACKUPS = (
    {
        "id": "m-backup-ankle-sock",
        "format": M_FORMAT,
        "author": KO_WORDMARK,
        "intro_lines": ["발목이 자주 접히는 사람은"],
        "body_lines": [["양말 바닥을 3분만 봐요."]],
        "kill": ("미끄러우면 발목이 못 버텨요.",),
        "kill_lines": ["미끄러우면 발목이 못 버텨요."],
        "hook_lines": ["발목이 접히면", "3분만 확인해요"],
        "title": "발목이 자꾸 접히면 양말 바닥부터 확인하세요",
        "ko": "발목이 자주 접히는 사람은",
        "mood": "warm_piano",
        "keywords": ["발목", "양말"],
        "queries": ("close up ankle sock foot", "close up sock sole floor",
                    "close up shoe insole inside"),
    },
    {
        "id": "m-backup-calf-30",
        "format": M_FORMAT,
        "author": KO_WORDMARK,
        "intro_lines": ["오래 걸으면 종아리가"],
        "body_lines": [["벽에 뒤꿈치를 붙여요."]],
        "kill": ("30초만 버티면 풀려요.",),
        "kill_lines": ["30초만 버티면 풀려요."],
        "hook_lines": ["종아리 뻐근할 때", "벽에서 30초"],
        "title": "오래 걸은 뒤 종아리 뻐근할 때 30초 스트레칭",
        "ko": "오래 걸으면 종아리가",
        "mood": "quiet_grit",
        "keywords": ["종아리", "스트레칭"],
        "queries": ("close up calf leg runner", "close up heel wall stretch",
                    "close up calf stretching wall"),
    },
    {
        "id": "m-backup-shoulder-door",
        "format": M_FORMAT,
        "author": KO_WORDMARK,
        "intro_lines": ["하루 앉아 있으면 어깨가"],
        "body_lines": [["문틀에 팔꿈치를 대고 서요."]],
        "kill": ("20초만 숨 쉬면 열려요.",),
        "kill_lines": ["20초만 숨 쉬면 열려요."],
        "hook_lines": ["어깨가 굳을 때", "문틀에서 20초"],
        "title": "앉아 있어 어깨가 굳을 때 문틀 스트레칭 20초",
        "ko": "하루 앉아 있으면 어깨가",
        "mood": "warm_piano",
        "keywords": ["어깨", "스트레칭"],
        "queries": ("close up shoulder neck sitting", "close up elbow doorway stretch",
                    "close up chest stretch doorway"),
    },
)


def action_backup_for(day=None, recent=()):
    """클로드가 실패한 회차에 쓸 M 백업 대본 하나(없으면 None)."""
    day = day or today_kst()
    recent = {str(item) for item in (recent or ()) if item}
    pool = [row for row in ACTION_BACKUPS if not script_banned_words(row)]
    if not pool:
        return None
    start = day.toordinal() % len(pool)
    for offset in range(len(pool)):
        row = pool[(start + offset) % len(pool)]
        if str(row.get("id") or "") not in recent:
            return row
    return pool[start]


def lean_quote_lines(quote):
    """Q 형식 명언의 화면 두 줄 — 대본이 가진 줄을 쓰고, 없으면 번역문을 나눈다."""
    lines = [_normalize_space(str(line)) for line in (quote or {}).get("lines") or []
             if str(line).strip()]
    if lines:
        return lines[:Q_QUOTE_LINES]
    text = _normalize_space((quote or {}).get("ko") or "")
    return wrap_balanced(text, Q_QUOTE_LINE_CHARS, Q_QUOTE_LINES) if text else []


def lean_quote_check(quote):
    """Q 형식 대본 검사 — 풀 대조·두 줄·오늘의 동작·금지어.

    AI 가 준 lines 가 풀과 한 글자라도 다르면 반려한다(번역·요약 금지).
    """
    quote = quote or {}
    problems = []
    pool = load_quote_pool()
    entry = quote_pool_entry(quote.get("quote_id") or quote.get("id"), pool) or {}
    author = _normalize_space(quote.get("author") or "")
    lines = [str(line).strip() for line in quote.get("lines") or [] if str(line).strip()]
    action = _normalize_space(quote.get("action") or "")
    if not pool:
        problems.append("명언 풀(assets/quote_pool_ko.json)이 없습니다")
    elif not entry:
        problems.append("quote_id 가 풀에 없습니다: '%s'"
                        % (quote.get("quote_id") or quote.get("id") or ""))
    else:
        pool_lines = [str(line).strip() for line in entry.get("lines") or [] if str(line).strip()]
        if lines and lines != pool_lines:
            problems.append("lines 가 풀과 다릅니다(한 글자도 바꾸지 않는다): %s / 풀: %s"
                            % (" / ".join(lines), " / ".join(pool_lines)))
        pool_author = _normalize_space(entry.get("author") or "")
        if author and pool_author and author != pool_author:
            problems.append("author 가 풀의 인물과 다릅니다: '%s' (풀: %s)" % (author, pool_author))
    if len(lines) != Q_QUOTE_LINES:
        problems.append("lines 는 정확히 %d줄이어야 합니다(지금 %d줄)"
                        % (Q_QUOTE_LINES, len(lines)))
    for line in lines:
        if len(line) > Q_QUOTE_LINE_CHARS:
            problems.append("명언 줄이 %d자를 넘습니다: '%s' (%d자)"
                            % (Q_QUOTE_LINE_CHARS, line, len(line)))
        elif len(line) < 5:
            problems.append("명언 줄이 너무 짧습니다: '%s'" % line)
    if lines:
        joined = _normalize_space(" ".join(lines))
        if joined.rstrip(" .!?").endswith(B_CONNECTIVE_ENDINGS):
            problems.append("명언이 연결형으로 끝납니다(문장이 완결되지 않음): '%s'" % joined)
    if not action:
        problems.append("오늘의 동작(action)이 비었습니다")
    elif not (Q_ACTION_MIN_CHARS <= len(action) <= Q_ACTION_LINE_CHARS):
        problems.append("오늘의 동작이 %d자입니다(%d~%d자): '%s'"
                        % (len(action), Q_ACTION_MIN_CHARS, Q_ACTION_LINE_CHARS, action))
    elif not re.search(r"\d", action):
        problems.append("오늘의 동작에 숫자가 없습니다(초·회·세트 하나): '%s'" % action)
    for word in B_FAKE_EXPERIENCE:
        if word in action or word in " ".join(lines):
            problems.append("지어낸 체험담 표현이 있습니다: '%s'" % word)
    for word in B_HOSPITAL_WORDS:
        if word in action or word in " ".join(lines):
            problems.append("병원·치료 이야기가 들어갔습니다: '%s'" % word)
    title = _normalize_space(quote.get("title") or "")
    if not title:
        problems.append("title 이 비었습니다")
    elif len(title) > 30:
        problems.append("title 이 30자를 넘습니다: '%s'" % title)
    elif lines and title == _normalize_space(" ".join(lines)):
        problems.append("title 이 명언을 그대로 되풀이합니다: '%s'" % title)
    queries = [str(query).strip() for query in quote.get("queries") or []
               if str(query).strip()]
    if len(queries) != len(Q_BEATS):
        problems.append("queries 는 %d개여야 합니다(지금 %d개)"
                        % (len(Q_BEATS), len(queries)))
    for query in queries:
        low = " " + re.sub(r"[^a-z0-9]+", " ", query.lower()).strip() + " "
        if any(word in low for word in EMPTY_VENUE_QUERY_WORDS):
            problems.append("빈 경기장을 부르는 검색어입니다: " + query)
    problems.extend(banned_word_problems(
        title, lines, action, quote.get("keywords"), quote.get("context"),
        quote.get("original")))
    problems.extend(exaggeration_problems(
        title, lines, action, quote.get("keywords"), quote.get("context"),
        quote.get("original")))
    problems.extend(brand_spelling_problems(
        title, lines, action, quote.get("keywords"), quote.get("context"),
        quote.get("original")))
    return problems


def lean_quote_from_payload(data, day=None, slot="", recent_authors=(), recent_people=None):
    """클로드가 준 JSON → Q 형식 항목 + 문제 목록.

    문장은 풀에서 온다. 모델이 준 lines 는 풀과 맞는지 볼 뿐이고(다르면 problems),
    화면에 올리는 값은 풀의 값으로 채운다. 모델이 고르는 것은 quote_id·동작·제목·분위기·검색어다.
    """
    day = day or today_kst()
    data = data if isinstance(data, dict) else {}
    pool = load_quote_pool()
    quote_id = str(data.get("quote_id") or "").strip()
    entry = quote_pool_entry(quote_id, pool) or {}
    given_lines = [_normalize_space(str(line)) for line in _claude_lines(data.get("lines"))
                   if str(line).strip()]
    pool_lines = [_normalize_space(str(line)) for line in entry.get("lines") or []
                  if str(line).strip()]
    lines = pool_lines or given_lines
    action = _normalize_space(data.get("action") or "")
    mood = data.get("mood") if data.get("mood") in MOODS else DEFAULT_MOOD
    quote = {
        "id": quote_id or ("ai-q-%s-%s" % (day.strftime("%Y%m%d"), slot or "auto")),
        "quote_id": quote_id,
        "format": Q_FORMAT,
        "author": _normalize_space(entry.get("author") or data.get("author") or ""),
        "author_en": _normalize_space(entry.get("author_en") or data.get("author_en") or ""),
        "role": _normalize_space(entry.get("role") or ""),
        "original": _normalize_space(entry.get("original") or data.get("original") or ""),
        "ko": _normalize_space(" ".join(lines)),
        "lines": lines,
        "action": action,
        # 설명란에 남기는 출전 한 줄 — 풀의 출처를 그대로 쓴다.
        "context": _normalize_space(entry.get("source") or data.get("source") or ""),
        "mood": mood,
        "title": _normalize_space(data.get("title") or ""),
        "keywords": [word for word in _claude_lines(data.get("keywords")) if word][:3],
        "queries": [query for query in _claude_lines(data.get("queries")) if query],
        "ai": True,
    }
    problems = []
    if given_lines and pool_lines and given_lines != pool_lines:
        problems.append("lines 가 풀과 다릅니다(번역·요약 금지): %s"
                        % (" / ".join(given_lines)))
    problems.extend(lean_quote_check(quote))
    # 인물 중복은 한글 이름만이 아니라 영문 표기까지 같은 사람으로 보고 막는다.
    banned = {_person_key(name) for name in (recent_authors or ()) if str(name).strip()}
    banned |= {key for key in (recent_people or ()) if key}
    banned.discard("")
    if banned and (_person_key(quote.get("author")) in banned
                   or _person_key(quote.get("author_en")) in banned):
        problems.append("최근에 쓴 인물입니다: " + quote.get("author", ""))
    return quote, problems


def generate_lean_quote_with_claude(recent_entries=(), day=None, slot="",
                                    timeout=CLAUDE_TIMEOUT):
    """Q 형식(짧은 명언) 대본을 클로드에게 받는다. 실패하면 None(부르는 쪽이 백업으로 간다)."""
    key = claude_api_key()
    if not key:
        print("[AI-Q] Skip (no ANTHROPIC_API_KEY)", flush=True)
        return None
    day = day or today_kst()
    entries = list(recent_entries or ())[:CLAUDE_HISTORY_LINES]
    authors = []
    for row in entries:
        name = row.get("author") if isinstance(row, dict) else ""
        if name and name not in authors:
            authors.append(name)
    people = _entry_people(entries)
    # 문장 풀을 프롬프트에 넣는다 — 모델은 번역하지 않고 이 안에서 고르기만 한다.
    messages = [{"role": "user",
                 "content": lean_user_prompt(entries, day=day, slot=slot)}]
    try:
        draft = _claude_text(CLAUDE_LEAN_SYSTEM_PROMPT, messages,
                             timeout=timeout, api_key=key)
        quote, problems = lean_quote_from_payload(
            parse_claude_json(draft), day=day, slot=slot,
            recent_authors=authors, recent_people=people)
    except Exception as exc:
        print("[AI-Q] 실패: " + _short_error(exc), flush=True)
        return None
    if problems:
        print("[AI-Q] 보정 1회: " + " / ".join(problems), flush=True)
        messages = messages + [
            {"role": "assistant", "content": draft},
            {"role": "user", "content": claude_repair_prompt(problems)},
        ]
        try:
            fixed = _claude_text(CLAUDE_LEAN_SYSTEM_PROMPT, messages,
                                 timeout=timeout, api_key=key)
            quote, problems = lean_quote_from_payload(
                parse_claude_json(fixed), day=day, slot=slot,
                recent_authors=authors, recent_people=people)
        except Exception as exc:
            print("[AI-Q] 보정 실패: " + _short_error(exc), flush=True)
            return None
        if problems:
            print("[AI-Q] 보정 뒤에도 규격 위반: " + " / ".join(problems), flush=True)
            return None
    print("[AI-Q] 작성: %s — %s" % (quote.get("title") or "", quote.get("author") or ""),
          flush=True)
    return quote


def brand_signoff_for(day=None, avoid=()):
    """그날 붙일 브랜드 맺음말 하나 — 날짜로 돌려 쓰고 어제 쓴 문구는 피한다."""
    pool = [line for line in BRAND_SIGNOFFS if not find_banned_words(line)]
    if not pool:
        return DEFAULT_Q_BRAND
    day = day or today_kst()
    avoid = {str(line).strip() for line in (avoid or ()) if str(line).strip()}
    start = day.toordinal() % len(pool)
    for offset in range(len(pool)):
        line = pool[(start + offset) % len(pool)]
        if line not in avoid:
            return line
    return pool[start]


def lean_quote_script(quote):
    """Q 형식 명언 항목 → 렌더링용 스크립트 dict(두 컷)."""
    quote = quote or {}
    mood = mood_of(quote)
    preset = MOODS[mood]
    lines = lean_quote_lines(quote)
    # ②컷은 '오늘의 동작' 한 줄이다. 정해 둔 브랜드 맺음 문구는 화면에서 빠지고
    # 설명란(캡션)에만 남는다 — 초반 세팅(고정 6문구)은 그대로 유지된다.
    action = _normalize_space(quote.get("action") or "")
    signoff = brand_signoff_for()
    if action:
        brand_lines = _field_lines([action], Q_ACTION_LINE_CHARS, 1)
        signoff_lines = _field_lines([signoff], Q_BRAND_LINE_CHARS, Q_BRAND_LINES)
    else:
        brand_lines = _field_lines(quote.get("brand") or signoff,
                                   Q_BRAND_LINE_CHARS, Q_BRAND_LINES)
        signoff_lines = []
    beats = beats_for({"format": Q_FORMAT})
    queries = align_beat_queries(quote.get("queries") or MOOD_QUERIES[mood],
                                 mood=mood, beats=beats)
    text = _normalize_space(" ".join(lines))
    return {
        "id": quote.get("id", ""),
        "format": Q_FORMAT,
        "author": _normalize_space(quote.get("author") or ""),
        "author_en": quote.get("author_en", ""),
        "role": "",
        "original": quote.get("original", ""),
        "context": quote.get("context", ""),
        "quote": quote.get("ko") or text,
        "screen": text,
        "build": text,
        # 화면 두 줄(명언) · 브랜드 맺음.
        "lines": list(lines),
        "quote_lines": list(lines),
        "part1_lines": list(lines),
        "brand_lines": list(brand_lines),
        "action_lines": list(brand_lines),
        "signoff_lines": list(signoff_lines),
        "kill": _normalize_space(" ".join(brand_lines)),
        # kill 자리에 '오늘의 동작'이 온다(검사기·캡션이 같은 키를 본다).
        "kill_lines": list(brand_lines),
        "part2_lines": list(brand_lines),
        "story": "",
        "story_lines": [],
        "body_lines": [],
        "cheer_lines": [],
        "title": _normalize_space(quote.get("title") or text),
        "keywords": list(quote.get("keywords") or []),
        "themes": [],
        "mood": mood,
        "mood_label": preset["label"],
        "bgm": preset["bgm"],
        "tone": {key: preset[key] for key in ("eq", "colorbalance", "zoom", "vignette")},
        "tags": quote_tags(quote),
        "beats": list(beats),
        "queries": list(queries[:len(beats)]),
        "act_queries": list(queries[:len(beats)]),
        "photo_queries": list(queries[:len(beats)]),
    }


# Q 형식 백업 명언 — 클로드가 대본을 못 쓴 회차에도 오전은 짧은 명언으로 나간다.
# 실제 발언만 올렸다(창작·각색·왜곡 없음). 규격을 벗어난 항목은 테스트가 잡는다.
# Q 형식 백업 — 문장 풀(assets/quote_pool_ko.json)에서 고른다. 풀은 사람이 출처까지 확인한
# 문장만 담는다(창작·번역 없음). 풀 파일을 못 읽는 회차를 위해 손흥민 한 편만 코드에 남긴다.
LEAN_QUOTE_FALLBACK = (
    {
        "id": "ko-son-bloody-effort",
        "author": "손흥민",
        "author_en": "Son Heung-min",
        "role": "축구 국가대표 주장",
        "original": "처음부터 그 지점에서 슈팅을 잘한 게 아니다. 훈련을 정말 많이 했다. "
                    "좋아하게 만든 위치인데 그야말로 피나는 노력일 뿐",
        "lines": ["훈련을 정말 많이 했다.", "피나는 노력일 뿐."],
        "action": "오늘 1세트 더 해요.",
        "context": "토트넘 통산 100골 기념 인터뷰(2021-01-12) 보도: 데일리안 2021-01-13",
        "mood": "quiet_grit",
        "title": "손흥민이 100골을 만든 방법",
        "keywords": ["훈련", "노력"],
        "queries": ("soccer player shooting training", "soccer player running training evening"),
    },
)
LEAN_QUOTES = tuple(load_quote_pool()) or LEAN_QUOTE_FALLBACK


def lean_quote_backup_for(day=None, recent=(), recent_people=None):
    """클로드가 실패한 회차에 쓸 Q 형식 백업 명언 하나(없으면 None).

    날짜로 회전 순서를 정하고 최근에 쓴 id·인물은 피한다. 금지 단어가 든 항목은 고르지 않는다.
    """
    day = day or today_kst()
    recent = {str(item) for item in (recent or ()) if item}
    people = {key for key in (recent_people or ()) if key}
    pool = [row for row in LEAN_QUOTES if not script_banned_words(row)]
    if not pool:
        return None
    start = day.toordinal() % len(pool)
    for offset in range(len(pool)):
        row = pool[(start + offset) % len(pool)]
        if str(row.get("id") or "") in recent:
            continue
        if _person_key(row.get("author")) in people and len(pool) > 1:
            continue
        return row
    return pool[start]



# ---------------------------------------------------------------------------
# B 형식(생활 속 실용 정보) — 2026-12-14 오전·저녁 전면 전환.
# (오전 A 명언 · 저녁 B 실용 정보 1:1 교대는 폐지. A 형식 함수·백업 풀 QUOTES 는 점검·비상용으로 남긴다.)
# 규칙을 길게 나열하면 모델이 규칙 맞추기에 급급해 말이 어색해진다(민규님 지적).
# 그래서 금지 목록은 압축하고, 사람이 쓴 완성 대본 세 편의 말투·호흡을 그대로 따라 쓰게 한다.
# 예시도 실제 대본과 같은 규격 검사(practical_from_payload → ai_quote_check)를 통과해야 한다.
# 2026-12-15: 민규님 지적으로 "~어요/~거든요/~더라고요" 어미 규칙을 빼고, 사실대로
# 담백하고 자연스러운 한국어 기준으로 말투 절과 예시 3편을 다시 썼다.
# ---------------------------------------------------------------------------
PRACTICAL_PROMPT_EXAMPLES = (
    {
        "topic": "계단 오를 때 무릎 앞이 당길 때",
        "hook": ["계단 오를 때", "무릎이 당길 때"],
        "cuts": [
            ["계단 오르면 무릎이", "당겨서 멈춰요."],
            ["엉덩이 힘을 못 쓰고", "허벅지로 버텨요."],
            ["의자에 앉아 한 발", "들고 버텨 볼게요."],
            ["한 발로 10초만", "그대로 서 있어요."],
            ["계단 앞에서 한 번", "이 자세로 서 봐요."],
            ["내일은 발목에서 봐요."],
        ],
        "title": "계단 오를 때 무릎 당길 때, 한 발로 10초",
        "keywords": ["무릎", "계단"],
    },
    {
        "topic": "풋살화 끈이 자꾸 풀릴 때",
        "hook": ["풋살화 끈이", "자꾸 풀릴 때"],
        "cuts": [
            ["풋살화 끈이 자꾸", "풀릴 때 있어요."],
            ["끈이 발등을 못 잡고", "위로 올라가요."],
            ["발등 위에서 끈을", "한 바퀴 더 감아요."],
            ["남은 끈은 발목 뒤로", "10초만 당겨 묶어요."],
            ["경기 전에 이렇게", "묶으면 안 풀려요."],
            ["내일은 양말에서 봐요."],
        ],
        "title": "풋살화 끈 안 풀리게 묶는 법",
        "keywords": ["풋살화", "신발끈"],
    },
    {
        "topic": "하루 앉아 있어 어깨가 굳을 때",
        "hook": ["어깨가 굳을 때", "문틀에서 20초"],
        "cuts": [
            ["하루 앉아 있으면", "어깨가 안 올라가요."],
            ["팔을 앞으로 쓰면", "가슴 앞이 짧아져요."],
            ["문틀에 팔꿈치를", "대고 앞으로 가요."],
            ["가슴이 열릴 때까지", "20초만 숨 쉬어요."],
            ["일어날 때마다 한 번", "문틀 앞에 서요."],
            ["내일은 허리에서 봐요."],
        ],
        "title": "앉아 있으면 어깨 굳을 때, 문틀에서 20초",
        "keywords": ["어깨", "스트레칭"],
    },
)

def _example_json_text(example):
    """예시 하나를 읽기 좋은 JSON 모양으로(짧은 배열은 한 줄에)."""
    def inline(value):
        return json.dumps(value, ensure_ascii=False)

    lines = ["{"]
    keys = [key for key in example]
    for position, key in enumerate(keys):
        comma = "," if position < len(keys) - 1 else ""
        value = example[key]
        if key in ("story", "cuts") and value:
            lines.append('  "' + key + '": [')
            for index, group in enumerate(value):
                tail = "," if index < len(value) - 1 else ""
                lines.append("    " + inline(group) + tail)
            lines.append("  ]" + comma)
        else:
            lines.append("  " + inline(key) + ": " + inline(value) + comma)
    lines.append("}")
    return "\n".join(lines)


def practical_examples_text(examples=None):
    """프롬프트에 그대로 넣는 예시 블록(예시 JSON + 컷 수)."""
    blocks = []
    for index, example in enumerate(examples or PRACTICAL_PROMPT_EXAMPLES, start=1):
        cuts = len(example.get("cuts") or [])
        blocks.append("[예시 %d — %d컷]\n%s" % (index, cuts, _example_json_text(example)))
    return "\n\n".join(blocks)


CLAUDE_PRACTICAL_SYSTEM_PROMPT = """당신은 유엠스포츠(@umsportskorea) 쇼츠의 대본을 쓰는 사람이다.
26~30초 세로 영상, 여섯 컷. 오늘 하나를 골라 '왜 그런지'와 '어떻게 하는지'를 끝까지 알려 준다.
운동을 처음 하는 사람도 보면서 그대로 따라 할 수 있어야 한다.

[이 영상의 여섯 컷]
① 상황  — 누구나 겪는 장면 한 문장 (두 줄, 첫 컷은 3초)
② 왜    — 몸에서 벌어지는 일 한 문장 (두 줄). 주어를 반드시 쓴다.
③ 무엇을 — 그래서 무엇을 하면 되는지 (두 줄)
④ 어떻게 — 자세와 숫자. 30초, 10회, 3세트 가운데 하나만 (두 줄)
⑤ 오늘  — 오늘 할 일 한 문장 (두 줄)
⑥ 내일  — "내일은 어깨에서 봐요." 처럼 다음 편 예고 (한 줄)

[상단 고정 제목 — 두 줄, 줄당 5~9자]
인기 운동 채널은 화면 위 2줄로 시선을 잡는다. 1줄은 상황, 2줄은 할 일과 숫자.
예) "달리기 끝나고"(7자) / "종아리가 굳을 때"(9자)

[주제 — 이 풀 안에서만 고른다]
생활: 일어날 때 무릎 소리 · 오래 걸으면 발바닥 · 앉아 있으면 어깨 · 아침에 허리 뻣뻣 ·
산 내려올 때 무릎 · 휴대폰 보면 손목 · 계단 오를 때 무릎
스포츠·장비: 풋살화 끈이 안 풀리게 묶는 법 · 논슬립 양말과 보통 양말의 차이 ·
발목 보호대를 접는 위치 · 러닝 전후 루틴 · 경기 전 물 마시는 타이밍 ·
발등 테이핑 감는 순서 · 인솔을 갈아야 할 때 · 양말이 두꺼워 신발이 헐거울 때
생활과 스포츠 장비를 번갈아 고르고, 최근 영상 제목과 같은 주제는 피한다.
풀에 없는 주제를 지어내지 않고, 확인하지 않은 제품 효과·수치도 쓰지 않는다.

[말투 — 이게 전부다]
- 한 편 안에서 말투를 섞지 않는다. 전부 "~해요 / ~하세요"체로 쓴다.
  ("~합니다"체, "~죠"체, "~거든요", "~더라고요"를 섞지 않는다.)
- 각 컷은 앞 컷의 마지막 말을 받아 시작한다. 컷만 따로 읽어도 말이 되게 쓴다.
- 주어를 뺀 결과문을 쓰지 않는다. "엉덩이 힘이 빠져서예요"(X) → "계단에서 엉덩이 힘을
  못 써서 그래요"(O)
- 지어낸 체험담·연구·수치를 쓰지 않는다("저도 그랬는데", "해봤더니" 금지).
- 병원·약·수술 이야기를 넣지 않는다. 진단하거나 낫는다고 약속하지 않는다.
- 가르치려 들지 않는다. 옆에서 같이 해 주는 사람처럼 담백하게 쓴다.

[이 말투로 쓴 완성 대본 3편]
주제만 다를 뿐 말투·호흡·구성이 기준이다. 주제는 베끼지 말고 다른 상황을 고른다.

""" + practical_examples_text() + """

""" + THUMBS_AXIS_RULE + """

""" + EXAGGERATION_RULE + """

[규격 — 화면에 그대로 올라간다]
- cut1~cut6: ①~⑤는 정확히 두 줄, ⑥은 한 줄. 한 줄 8~12자(공백 포함), 두 줄 합 24자 이하.
  두 줄을 붙이면 한 문장이 되고, 그 문장은 마침표로 끝까지 맺는다
  ("~때", "~면", "~고", "~서"로 끝나면 안 된다).
- 숫자는 영상 전체에서 정확히 하나. "30초" 또는 "10회" 또는 "3세트" 하나뿐이다
  (두 개 이상이면 반려되고, 하나도 없으면 반려된다).
- title: 30자 이내. 부위 + 상황 + 동작이 드러나게. 예) "계단 오를 때 무릎 당길 때, 한 발로 10초"
- 응원 문구·아울트로("당신의 도전을 응원합니다" 같은 말)는 쓰지 않는다.
- 상단 제목(hook)은 정확히 두 줄, 줄당 5~9자. 첫 화면에서 이 두 줄이 후킹을 맡는다.

[절대 지킬 선]
- """ + BANNED_WORDS_RULE + """
- 확인하지 않은 수치·연구·사례를 지어내지 않는다. 진단하거나 낫는다고 약속하지 않는다.

[출력]
아래 키를 가진 JSON 객체 하나만 출력한다. 설명·인사말·코드블록 표시를 붙이지 않는다.
{
  "topic": "주제 한 줄",
  "hook": ["위 제목 1줄 (5~9자)", "위 제목 2줄 (5~9자)"],
  "cuts": [["① 첫 줄", "① 둘째 줄"], ["② 첫 줄", "② 둘째 줄"], ["③ 첫 줄", "③ 둘째 줄"],
           ["④ 첫 줄", "④ 둘째 줄"], ["⑤ 첫 줄", "⑤ 둘째 줄"], ["⑥ 한 줄"]],
  "title": "유튜브·릴스 제목 (30자 이내)",
  "mood": "warm_piano | epic_orchestra | quiet_grit",
  "keywords": ["핵심 낱말", "핵심 낱말", "핵심 낱말"],
  "queries": ["영문 검색어 1", "2", "3", "4", "5", "6"]
}

[queries — 사진 검색어]
6개 — 컷 ①~⑥ 에 하나씩 1:1. 첫 검색어(①)는 반드시 "close up"으로 시작하고 부위 명사
(knee, calf, ankle, shoulder, wrist, back, sock, lace)를 넣는다 — 첫 프레임이 부위 클로즈업이어야 한다.
한 영상은 한 장면 계열(짐·집 안·길거리·트랙)로 통일한다.
사람이 실제로 동작하는 장면이 나오는 흔한 영문 3~5단어를 쓴다.
빈 경기장·빈 의자·빈 관중석(empty stadium, empty seats, bleachers, vacant arena)이
나오는 검색어는 쓰지 않는다.

[내보내기 전]
처음부터 소리 내어 읽는다. 어긋난 줄, 번역투, 주어가 빠진 줄은 다시 쓴다.
"""


def practical_from_payload(data, day=None, slot=""):
    """클로드 B 형식 JSON → 명언 항목과 같은 모양의 dict + 문제 목록.

    2026-12-16 개편: 6컷(cuts)으로 받는다. cuts[0] 이 ①상황(두 줄), cuts[1:5] 가 ②~⑤,
    cuts[5] 가 ⑥내일 예고(한 줄)다. 예전 payload(ko·story·kill)도 같은 모양으로 옮긴다.
    """
    day = day or today_kst()
    data = data if isinstance(data, dict) else {}
    raw_cuts = data.get("cuts")
    groups = []
    if isinstance(raw_cuts, (list, tuple)) and raw_cuts:
        groups = [_claude_lines(cut) for cut in raw_cuts]
    elif data.get("intro_lines") or data.get("body_lines"):
        # 백업 대본(사람이 쓴 6컷)은 컷별 키로 들어 있다 — 그대로 6컷으로 옮긴다.
        groups = [_claude_lines(data.get("intro_lines"))]
        groups.extend([_claude_lines(group) for group in data.get("body_lines") or []])
        groups.append(_claude_lines(data.get("kill")))
    else:
        ko = _normalize_space(data.get("ko") or "")
        if ko:
            groups.append(_claude_lines(ko))
        groups.extend(_claude_groups(data.get("story") or data.get("body")))
        kill = _claude_lines(data.get("kill"))
        if kill:
            groups.append(kill)
    groups = [group for group in groups if group]
    intro = groups[0] if groups else []
    bodies = [list(group) for group in groups[1:5]]
    kill = groups[5] if len(groups) > 5 else []
    mood = data.get("mood") if data.get("mood") in MOODS else DEFAULT_MOOD
    title = _normalize_space(data.get("title") or "")
    queries = [query for query in _claude_lines(data.get("queries")) if query]
    keywords = [word for word in _claude_lines(data.get("keywords")) if word][:4]
    # 상단 고정 제목 두 줄(줄당 5~9자) — 첫 화면 후킹을 맡는다(벤치마킹 §5).
    hook = _claude_lines(data.get("hook") or data.get("hook_lines")
                         or data.get("pinned_title"))[:PINNED_TITLE_MAX_LINES]
    beats = beats_for({"format": "B", "body_lines": bodies})
    quote = {
        "id": "ai-practical-%s-%s" % (day.strftime("%Y%m%d"), slot or "auto"),
        "format": "B",
        "author": "유엠스포츠",
        "author_en": "",
        "role": "",
        "original": "",
        "ko": _normalize_space(" ".join(intro)),
        "intro_lines": list(intro),
        "story": tuple(line for group in bodies for line in group),
        "body_lines": [list(group) for group in bodies],
        "kill": tuple(kill),
        "context": "",
        "hook_lines": list(hook),
        "answer": _normalize_space(data.get("answer") or ""),
        "pose": _normalize_space(data.get("pose") or ""),
        "muscles": _normalize_space(data.get("muscles") or ""),
        "mood": mood,
        "title": title or _normalize_space(kill[0] if kill else ""),
        "keywords": keywords,
        "themes": [],
        "queries": tuple(align_beat_queries(queries, mood=mood, beats=beats)),
        "ai": True,
    }
    problems = ai_quote_check(quote)
    return quote, problems


def practical_user_prompt(recent_entries=(), day=None, slot=""):
    day = day or today_kst()
    weekday = "월화수목금토일"[day.weekday()]
    label = dict((key, name) for key, name, _ in PUBLISH_SLOTS).get(slot or "")
    titles = []
    for row in recent_entries or ():
        title = _normalize_space(row.get("title") or "") if isinstance(row, dict) else ""
        if title and title not in titles:
            titles.append(title)
    history = "\n".join("- " + title for title in titles[:CLAUDE_HISTORY_LINES]) \
        or "- (최근 기록 없음)"
    return ("오늘은 %s(%s) %s 편이다.\n\n"
            "[최근 영상 제목 — 같은 주제를 반복하지 않는다]\n%s\n\n"
            "위 규칙대로 실용 정보 주제 하나를 골라 JSON 하나만 출력한다."
            % (day.isoformat(), weekday, label or "자동", history))


def generate_practical_with_claude(recent_entries=(), day=None, slot="",
                                   timeout=CLAUDE_TIMEOUT):
    """B 형식 대본을 클로드에게 받는다. 실패하면 None(부르는 쪽이 A 백업으로 간다)."""
    key = claude_api_key()
    if not key:
        print("[AI-B] Skip (no ANTHROPIC_API_KEY)", flush=True)
        return None
    day = day or today_kst()
    entries = list(recent_entries or ())[:CLAUDE_HISTORY_LINES]
    messages = [{"role": "user",
                 "content": practical_user_prompt(entries, day=day, slot=slot)}]
    try:
        draft = _claude_text(CLAUDE_PRACTICAL_SYSTEM_PROMPT, messages,
                             timeout=timeout, api_key=key)
        quote, problems = practical_from_payload(
            parse_claude_json(draft), day=day, slot=slot)
    except Exception as exc:
        print("[AI-B] 실패: " + _short_error(exc), flush=True)
        return None
    if problems:
        print("[AI-B] 보정 1회: " + " / ".join(problems), flush=True)
        messages = messages + [
            {"role": "assistant", "content": draft},
            {"role": "user", "content": claude_repair_prompt(problems)},
        ]
        try:
            fixed = _claude_text(CLAUDE_PRACTICAL_SYSTEM_PROMPT, messages,
                                 timeout=timeout, api_key=key)
            quote, problems = practical_from_payload(
                parse_claude_json(fixed), day=day, slot=slot)
        except Exception as exc:
            print("[AI-B] 보정 실패: " + _short_error(exc), flush=True)
            return None
        if problems:
            print("[AI-B] 보정 뒤에도 규격 위반: " + " / ".join(problems),
                  flush=True)
            return None
    print("[AI-B] 작성: %s" % (quote.get("title") or ""), flush=True)
    return quote


def slot_format(slot_key):
    """슬롯별 형식 — 2026-12-15부터 오전 08:30 은 Q(짧은 명언), 저녁 20:00 은 B(실용 정보).

    민규님이 승인한 Veo 명언 테스트를 오전에 넣고(2026-12-15), "무릎/손목만 있냐" 지적을 받은
    실용 정보는 저녁에 그대로 둔다. A 형식 함수·백업 풀(QUOTES)은 참고·비상용으로 남긴다.
    SHORTS_FORMAT 환경변수(A/B/Q)로 강제할 수 있다(수동 실행·점검용).
    """
    forced = str(os.environ.get("SHORTS_FORMAT") or "").strip().upper()
    if forced in ("A", "B", Q_FORMAT, M_FORMAT):
        return forced
    return M_FORMAT if str(slot_key or "").strip() == "morning" else B_FORMAT


# ---------------------------------------------------------------------------
# B 형식 백업 대본 — 클로드가 대본을 못 쓴 회차에도 A 명언으로 바꿔 내보내지 않고
# 같은 B 형식으로 한 편을 채운다. 날짜로 돌려 쓰고 최근에 쓴 id 는 피한다.
# ---------------------------------------------------------------------------
PRACTICAL_BACKUPS = (
    {
        "id": "b-backup-stairs",
        "format": "B",
        "author": KO_WORDMARK,
        "ko": "계단 오르면 무릎이 당겨서 멈춰요.",
        "intro_lines": ["계단 오르면 무릎이", "당겨서 멈춰요."],
        "hook_lines": ["계단 오를 때", "무릎이 당길 때"],
        "body_lines": [
            ["엉덩이 힘을 못 쓰고", "허벅지로 버텨요."],
            ["의자에 앉아 한 발", "들고 버텨 볼게요."],
            ["한 발로 10초만", "그대로 서 있어요."],
            ["계단 앞에서 한 번", "이 자세로 서 봐요."],
        ],
        "kill": ("내일은 발목에서 봐요.",),
        "title": "계단 오를 때 무릎 당길 때, 한 발로 10초",
        "mood": "warm_piano",
        "keywords": ["무릎", "계단"],
        "queries": ("close up knee leg stairs", "person sitting chair leg raise",
                    "person standing balance exercise", "person doing leg exercise indoor",
                    "person walking up stairs outdoor", "person stretching morning room"),
    },
    {
        "id": "b-backup-calf",
        "format": "B",
        "author": KO_WORDMARK,
        "ko": "달리기 끝나면 종아리가 돌처럼 굳어요.",
        "intro_lines": ["달리기 끝나면 종아리가", "돌처럼 굳어요."],
        "hook_lines": ["달리기 끝나고", "종아리가 굳을 때"],
        "body_lines": [
            ["바로 앉으면 종아리가", "수축한 채 굳어요."],
            ["먼저 벽을 짚고", "종아리를 늘여요."],
            ["뒤꿈치를 붙이고", "30초만 버텨요."],
            ["달리기 뒤엔 앉지 말고", "벽부터 짚어요."],
        ],
        "kill": ("내일은 어깨에서 봐요.",),
        "title": "달리기 후 종아리 굳을 때, 벽 짚고 30초",
        "mood": "quiet_grit",
        "keywords": ["종아리", "스트레칭"],
        "queries": ("close up calf leg runner", "runner sitting after run track",
                    "athlete calf stretch wall", "runner heel stretch pavement",
                    "runner cooling down stretch", "athlete stretching arms wall"),
    },
    {
        "id": "b-backup-shoulder",
        "format": "B",
        "author": KO_WORDMARK,
        "ko": "하루 앉아 있으면 어깨가 안 올라가요.",
        "intro_lines": ["하루 앉아 있으면", "어깨가 안 올라가요."],
        "hook_lines": ["어깨가 굳을 때", "문틀에서 20초"],
        "body_lines": [
            ["팔을 앞으로 쓰면", "가슴 앞이 짧아져요."],
            ["문틀에 팔꿈치를", "대고 앞으로 가요."],
            ["가슴이 열릴 때까지", "20초만 숨 쉬어요."],
            ["일어날 때마다 한 번", "문틀 앞에 서요."],
        ],
        "kill": ("내일은 허리에서 봐요.",),
        "title": "앉아 있으면 어깨 굳을 때, 문틀에서 20초",
        "mood": "warm_piano",
        "keywords": ["어깨", "가슴"],
        "queries": ("close up shoulder neck sitting", "person typing desk close up",
                    "person stretching chest doorway", "person breathing stretch indoor",
                    "person standing doorway stretch", "person lying floor stretching"),
    },
    {
        "id": "b-backup-morning-back",
        "format": "B",
        "author": KO_WORDMARK,
        "ko": "아침에 일어나면 허리가 굽어서 안 펴져요.",
        "intro_lines": ["아침에 일어나면 허리가", "굽어서 안 펴져요."],
        "hook_lines": ["아침에 허리가", "뻣뻣할 때"],
        "body_lines": [
            ["밤새 옆으로 자면", "허리가 굳어 있어요."],
            ["누워서 무릎을 세우고", "허리를 붙여요."],
            ["숨을 내쉬며 5번만", "허리를 눌러요."],
            ["일어나기 전에 한 번", "이 동작을 해 봐요."],
        ],
        "kill": ("내일은 손목에서 봐요.",),
        "title": "아침에 허리 뻣뻣할 때, 누워서 5번",
        "mood": "warm_piano",
        "keywords": ["허리", "아침"],
        "queries": ("close up lower back lying", "person sleeping side bed",
                    "person lying floor knees bent", "person breathing floor exercise",
                    "person getting up bed morning", "person wrist stretch indoor"),
    },
    {
        "id": "b-backup-futsal-lace",
        "format": "B",
        "author": KO_WORDMARK,
        "ko": "풋살화 끈이 뛰다 보면 자꾸 풀려요.",
        "intro_lines": ["풋살화 끈이 자꾸", "풀릴 때 있어요."],
        "hook_lines": ["풋살화 끈이", "자꾸 풀릴 때"],
        "body_lines": [
            ["끈이 발등을 못 잡고", "위로 올라가요."],
            ["발등 위에서 끈을", "한 바퀴 더 감아요."],
            ["남은 끈은 발목 뒤로", "10초만 당겨 묶어요."],
            ["경기 전에 이렇게", "묶으면 안 풀려요."],
        ],
        "kill": ("내일은 양말에서 봐요.",),
        "title": "풋살화 끈 안 풀리게 묶는 법",
        "mood": "quiet_grit",
        "keywords": ["풋살화", "신발끈"],
        "queries": ("close up soccer cleats laces", "soccer player lacing boots close up",
                    "futsal player indoor court", "soccer player boots close up",
                    "futsal player dribbling indoor", "soccer player socks shin guards"),
    },
)


def practical_backup_for(day=None, recent=()):
    """클로드가 실패한 회차에 쓸 B 형식 백업 대본 하나(없으면 None).

    날짜로 회전 순서를 정하고 최근에 쓴 id 는 피한다. 금지 단어가 든 항목은 고르지 않는다.
    """
    day = day or today_kst()
    recent = {str(item) for item in (recent or ()) if item}
    pool = [row for row in PRACTICAL_BACKUPS if not script_banned_words(row)]
    if not pool:
        return None
    start = day.toordinal() % len(pool)
    for offset in range(len(pool)):
        row = pool[(start + offset) % len(pool)]
        if str(row.get("id") or "") not in recent:
            return row
    return pool[start]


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
              # AI 고지(알터드/합성 콘텐츠) — 대본·이미지 편집에 AI를 쓰므로 업로드마다 '예'로 표시한다
              "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False,
                         "containsSyntheticMedia": True}},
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
# 인스타는 같은 요청이 갑자기 HTTP 412 'A temporary failure has occurred. Please try again.'
# 로 떨어질 때가 있다(2026-12-09 01:09 실행). 영상은 그대로인데 잠깐 막힌 것이라
# 조금 기다렸다 다시 보내면 지나간다. 5초 → 10초 → 15초로 세 번까지 시도한다.
IG_RETRY_ATTEMPTS = 3
IG_RETRY_FIRST_WAIT = 5
IG_RETRY_MAX_WAIT = 15
_TRANSIENT_REELS_MARKERS = ("temporary failure", "try again", "timeout", "timed out",
                             "connection reset", "connection aborted", "remote end closed",
                             # 2026-12-10 09:40 실행: HTTP 400 Request processing failed —
                             # 인스타 처리 큐가 잠깐 막힌 것이라 2차 시도에서 바로 통과했다.
                             "processing failed")


def is_transient_reels_error(message):
    """다시 보내면 될 만한 인스타 오류인가.

    HTTP 412/429/5xx 와 '잠시 후 다시' 계열 문구를 일시 오류로 본다.
    인스타가 처리 큐에서 잠깐 튕길 때 오는 'Request processing failed'(HTTP 400)도 일시 오류다.
    권한·형식 오류((10), (100), (9004) 등)는 다시 보내도 같으므로 그대로 올린다.
    """
    text = str(message or "")
    for status in ("412", "429", "500", "502", "503", "504"):
        if ("HTTP " + status) in text:
            return True
    lowered = text.lower()
    return any(marker in lowered for marker in _TRANSIENT_REELS_MARKERS)


def reels_retry_wait(attempt):
    """재시도 대기 초. 1회 5초, 2회 10초, 3회 15초(최대 15초)."""
    return min(IG_RETRY_FIRST_WAIT * (2 ** (max(1, int(attempt)) - 1)), IG_RETRY_MAX_WAIT)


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


def upload_reel(video_path, caption, ig_user_id=None, token=None, sleep=None, **kwargs):
    """MP4 한 개를 인스타그램 릴스로 게시한다. 게시물 id를 돌려준다.

    HTTP 412 같은 일시 오류는 컨테이너를 새로 만들어 최대 3회까지 다시 시도한다
    (5초 → 10초 → 15초). 같은 영상·같은 캡션이므로 사용자에게는 한 편으로 보인다.
    """
    env_id, env_token = reels_credentials()
    ig_user_id = ig_user_id or env_id
    token = token or env_token
    if not (ig_user_id and token):
        raise RuntimeError("IG_UMSPORTS_USER_ID / IG_UMSPORTS_ACCESS_TOKEN 이 없습니다.")
    if not os.path.exists(video_path):
        raise RuntimeError("영상 파일이 없습니다: " + str(video_path))
    sleep = sleep or time.sleep
    for attempt in range(1, IG_RETRY_ATTEMPTS + 1):
        try:
            container_id, uri = create_reel_container(ig_user_id, token, caption, **kwargs)
            print("[Reels] 컨테이너 " + container_id)
            size = upload_reel_bytes(uri, token, video_path)
            print("[Reels] 영상 업로드 %d bytes" % size)
            wait_reel_container(container_id, token)
            media_id = publish_reel(container_id, ig_user_id, token)
            print("[Reels] media id=" + media_id)
            return media_id
        except RuntimeError as exc:
            if attempt >= IG_RETRY_ATTEMPTS or not is_transient_reels_error(str(exc)):
                raise
            wait = reels_retry_wait(attempt)
            print("[Reels] 일시 오류(%s) — %d초 후 재시도합니다 (%d/%d)"
                  % (str(exc)[:200], wait, attempt + 1, IG_RETRY_ATTEMPTS))
            sleep(wait)


# ---------------------------------------------------------------------------
# Facebook Reels upload (Page video_reels, resumable upload)
# ---------------------------------------------------------------------------
# 인스타 릴스와 같은 MP4를 유엠스포츠 페이스북 페이지(UM Sports, 61596876766579)에
# 릴스로 올린다. 인스타와 같은 페이지 액세스 토큰으로 되므로 새 시크릿 없이 동작한다.
#  1) POST /{page-id}/video_reels   upload_phase=start           -> video_id + upload_url
#  2) POST {upload_url}             Authorization: OAuth <token>, offset/file_size 헤더 + 바이너리
#     (rupload.facebook.com, Content-Type: application/octet-stream)
#  3) POST /{page-id}/video_reels   upload_phase=finish, video_state=PUBLISHED, description
# 페이지 id를 주지 않으면 알려진 UM Sports 페이지 id 를 먼저 쓰고, 그 id 로 시작이 안 되면
# GET /me/accounts 의 페이지 목록(이름이 UM Sports 인 페이지)과 GET /me 순서로 넘어간다.
# (시스템 사용자 토큰의 /me 는 페이지가 아니라 시스템 사용자를 돌려준다.)
# 블로그 1번의 FACEBOOK_PAGE_ID(thanktsgiving)와는 다른 페이지이므로 그 값을 기본값으로 쓰지 않는다.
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


# 2026-12-09 확인: 토큰이 관리하는 UM Sports 페이지는 1543750795480525 이고, 예전에
# 적힌 61596876766579 는 이 토큰으로 조회되지 않는다(다른 페이지이거나 삭제됨).
# IG_UMSPORTS_ACCESS_TOKEN 은 앱의 시스템 사용자 토큰이라 GET /me 가 페이지가 아니라
# 'umsports_auto' 라는 시스템 사용자를 돌려준다. 그 id 로 video_reels 를 부르면
# (100) Unsupported post request 가 나고, 시스템 사용자 토큰 그대로 페이지를 부르면
# (200) 권한 없음이 나서, 페이지별 액세스 토큰(/ {page-id}?fields=access_token)을
# 먼저 쓴다. 2026-12-09 실제 토큰으로 확인함.
FB_UMSPORTS_KNOWN_PAGE_ID = "1543750795480525"
FB_UMSPORTS_LEGACY_PAGE_ID = "61596876766579"
FB_PAGE_NAME_WORDS = ("um sports", "umsports", "um_sports", "유엠스포츠")


def facebook_page_access_token(page_id, token, timeout=60):
    """페이지 자체 액세스 토큰. 받지 못하면 빈 문자열.

    시스템 사용자 토큰으로 페이지 API 를 직접 부르면 (200) 권한 오류가 나므로,
    페이지 토큰을 받아 그 토큰으로 video_reels 를 부른다(2026-12-09 확인).
    """
    try:
        payload = graph_get(GRAPH_BASE + "/%s" % page_id,
                            {"fields": "access_token", "access_token": token},
                            timeout=timeout)
    except RuntimeError as exc:
        print("[Facebook Reels] %s 의 페이지 토큰을 받지 못했습니다: %s"
              % (page_id, str(exc)[:160]))
        return ""
    return str(payload.get("access_token") or "").strip()


def _facebook_page_name_matches(name):
    text = str(name or "").strip().lower()
    return bool(text) and any(word in text for word in FB_PAGE_NAME_WORDS)


def _facebook_page_rank(name):
    """페이지 이름이 얼마나 UM Sports 에 가까운가(작을수록 먼저).

    'UM Sports' · '유엠스포츠' 를 'umsports_auto' 같은 이름보다 앞세운다.
    """
    text = str(name or "").strip().lower()
    if text in ("um sports", "유엠스포츠", "um sports page"):
        return 0
    if "um sports" in text or "유엠스포츠" in text:
        return 1
    return 2


def facebook_page_candidates(token, page_id="", timeout=60):
    """릴스를 올릴 (페이지 id, 토큰, 이름) 후보를 시도 순서대로 만든다.

    1) 설정된 페이지 id(시크릿 FB_UMSPORTS_PAGE_ID 또는 인자)
    2) GET /me/accounts 에서 이름이 UM Sports 인 페이지
    3) 위에서 확인한 UM Sports 페이지 id(목록을 못 읽었을 때)
    4) GET /me 가 실제 페이지를 돌려줄 때 그 페이지(마지막 수단)
    페이지마다 페이지 액세스 토큰을 먼저 쓰고, 없으면 넘겨받은 토큰을 쓴다.
    """
    candidates = []

    def add(pid, ptoken=None, name=""):
        pid = str(pid or "").strip()
        use_token = (ptoken or token or "").strip()
        if not pid or not use_token:
            return
        if any(pid == known_id and use_token == known_token
               for known_id, known_token, _ in candidates):
            return
        candidates.append((pid, use_token, str(name or "")))

    def add_page(pid, ptoken=None, name=""):
        """페이지 토큰을 먼저, 그다음 넘겨받은 토큰으로 같은 페이지를 한 번 더."""
        pid = str(pid or "").strip()
        if not pid:
            return
        page_token = str(ptoken or "").strip() or facebook_page_access_token(pid, token, timeout=timeout)
        if page_token:
            add(pid, page_token, name)
        add(pid, token, name)

    if page_id:
        add_page(page_id)
    try:
        payload = graph_get(GRAPH_BASE + "/me/accounts",
                            {"fields": "id,name,access_token,tasks", "limit": 100,
                             "access_token": token}, timeout=timeout)
        pages = payload.get("data") or []
        matched = [page for page in pages if _facebook_page_name_matches(page.get("name"))]
        matched.sort(key=lambda page: _facebook_page_rank((page or {}).get("name")))
        for page in matched:
            add_page(page.get("id"), page.get("access_token"), page.get("name"))
        if not matched and pages:
            names = ", ".join(str((page or {}).get("name") or "") for page in pages[:10])
            print("[Facebook Reels] UM Sports 페이지를 목록에서 찾지 못했습니다: " + names[:300])
    except RuntimeError as exc:
        print("[Facebook Reels] 페이지 목록을 읽지 못했습니다: " + str(exc)[:200])
    add_page(FB_UMSPORTS_KNOWN_PAGE_ID, None, "UM Sports")
    try:
        payload = graph_get(GRAPH_BASE + "/me", {"fields": "id,name", "access_token": token},
                            timeout=timeout)
        if payload.get("id") and payload.get("name"):
            add(payload.get("id"), token, payload.get("name"))
    except RuntimeError as exc:
        print("[Facebook Reels] 토큰 주인을 확인하지 못했습니다: " + str(exc)[:200])
    return candidates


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
    """MP4 한 개를 페이스북 페이지 릴스로 게시한다. video_id를 돌려준다.

    페이지 후보를 위에서부터 시도하고, (100) Unsupported post request 처럼
    '이 id 로는 안 된다'는 오류면 다음 후보로 넘어간다(다시 올리지 않는다).
    """
    env_page, env_token = facebook_reels_credentials()
    token = (token or env_token or "").strip()
    if not token:
        raise RuntimeError("FB_UMSPORTS_ACCESS_TOKEN / IG_UMSPORTS_ACCESS_TOKEN 이 없습니다.")
    if not os.path.exists(video_path):
        raise RuntimeError("영상 파일이 없습니다: " + str(video_path))
    candidates = facebook_page_candidates(token, page_id or env_page)
    if not candidates:
        raise RuntimeError("릴스를 올릴 페이스북 페이지를 찾지 못했습니다.")
    errors = []
    for candidate_id, candidate_token, name in candidates:
        label = ("%s (%s)" % (name, candidate_id)) if name else candidate_id
        print("[Facebook Reels] 페이지 " + label)
        try:
            video_id, upload_url = start_facebook_reel(candidate_id, candidate_token)
        except RuntimeError as exc:
            errors.append(str(exc))
            print("[Facebook Reels] %s 로 시작하지 못했습니다: %s" % (label, str(exc)[:200]))
            continue
        print("[Facebook Reels] 업로드 세션 " + video_id)
        size = upload_reel_bytes(upload_url, candidate_token, video_path,
                                 content_type="application/octet-stream")
        print("[Facebook Reels] 영상 업로드 %d bytes" % size)
        finish_facebook_reel(candidate_id, video_id, candidate_token,
                             description=reels_caption("", caption, FB_REELS_CAPTION_LIMIT))
        print("[Facebook Reels] video id=" + video_id)
        return video_id
    raise RuntimeError(errors[-1] if errors else "게시할 페이지를 찾지 못했습니다.")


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
def log_script_cuts(script, total=None):
    """대본 6~7컷 문구를 로그에 남긴다(검사기 check_short.py --script 가 읽을 수 있게).

    2026-12-13 meta json 에 본론·킬 문구가 없어 발행 뒤 검수가 불가능했던 문제(REPORT 3-1 (e)).
    """
    for layer in act_layers(script, total):
        lines = layer.get("quote_lines") or layer.get("lines") or []
        text = " / ".join(str(line).strip() for line in lines if str(line).strip())
        if text:
            print("[Script] %s: %s" % (layer["name"], text), flush=True)


def publish_check(video_path, script_path, timeout=300):
    """발행 직전 검사기(check_short.py)를 돌린다 — 불합격이면 업로드를 막는다.

    2026-12-16 개편: 경고 모드(|| true)를 없앴다. 12-15 08:31 편은 지어낸 체험담과
    '병원에 가 보세요'가 들어간 채 검사를 통과해 발행됐고, 나중에 지워졌다.
    이제 검사기 종료 코드가 0이 아니면(불합격) 업로드하지 않는다.
    검사기가 없거나 실행 자체가 실패하면(파일 없음·ffmpeg 없음) 로그만 남기고 진행한다.
    """
    if os.environ.get("SHORTS_SKIP_PUBLISH_CHECK", "").strip().lower() in ("1", "true", "yes"):
        print("[Check] 건너뜀 (SHORTS_SKIP_PUBLISH_CHECK=1)", flush=True)
        return None
    here = os.path.dirname(os.path.abspath(__file__))
    checker = os.path.join(here, "scripts", "check_short.py")
    if not (os.path.isfile(checker) and os.path.isfile(video_path)):
        print("[Check] 검사기(scripts/check_short.py) 또는 영상 파일이 없어 검사를 건너뜁니다",
              flush=True)
        return None
    report = os.path.splitext(video_path)[0] + "-report.txt"
    command = [sys.executable, checker, video_path, "--out", report]
    if script_path and os.path.isfile(script_path):
        command += ["--script", script_path]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    except Exception as exc:  # noqa: BLE001 - 검사 실패로 발행을 막지 않는다
        print("[Check] 검사기 실행 실패(발행은 계속합니다): " + _short_error(exc), flush=True)
        return None
    lines = [line for line in (result.stdout or "").splitlines() if line.strip()]
    for line in lines[-14:]:
        print("[Check] " + line, flush=True)
    if result.returncode == 0:
        print("[Check] 통과 · 리포트 %s" % report, flush=True)
        return report
    if result.returncode != 1:      # 2 = 검사기 사용법/파일 오류 — 검사 자체를 못 한 경우
        print("[Check] 검사를 마치지 못했습니다(종료 코드 %d) — 이번 발행은 그대로 진행합니다: %s"
              % (result.returncode, report), flush=True)
        return None
    print("[Check] 불합격 · 리포트 %s — 이번 회차는 발행하지 않습니다" % report, flush=True)
    return False


def render(script, out_path, workdir, total=None, bgm=None,
           bgm_volume=DEFAULT_BGM_VOLUME, photos=None, preview=None,
           clip_dir=None, clip=None, clip_beat=None):
    """대본 하나를 그 컷 수(2~7컷)의 세로 영상으로 만든다(나레이션 없음, BGM만).

    배경 사진은 컷마다 한 장(1:1)이다 — 자막이 말하는 장면과 사진이 어긋나지 않는다.
    """
    beats = beats_for(script)
    fmt = script_format(script)
    weights = beat_weights(beats, fmt)
    total = total or round(sum(weights), 3)
    # 움직이는 클립이 있는 컷 — 사진 대신 영상으로 깐다.
    clips_map = clip_map_for(script, clip_dir=clip_dir, single=clip, beat=clip_beat)
    script["clips"] = clips_map
    script["clip_beats"] = [name for name in beats if name in clips_map]
    build_lines = script.get("build_lines") or []
    kill_lines = script.get("kill_lines") or []
    if fmt == Q_FORMAT:
        if not (script.get("lines") or script.get("quote_lines")):
            raise ValueError("화면 명언이 비어 있습니다")
    elif not (build_lines or kill_lines):
        raise ValueError("화면 문구가 비어 있습니다")

    tone = dict(script.get("tone") or {})
    seconds = act_seconds(total, weights)
    segments = photo_segments(beats)
    clip_beats = set(script.get("clip_beats") or [])
    # 움직이는 클립이 있는 컷은 사진을 받아 오지 않는다.
    if photos is None and all(beats[start] in clip_beats for _, start, _ in segments):
        photos = []
    else:
        photos = photos if photos is not None else prepare_act_photos(script)
        photos = fill_act_photos(photos)
    script["images"] = [photo for photo in photos if photo]
    segment_lengths = segment_seconds(seconds, segments)
    durations = clip_durations(segment_lengths)
    gradient = None
    if fmt not in (B_FORMAT, G_FORMAT):      # B·G 형식은 사진을 그대로 보여 준다(자막은 자기 검정 박스 위에).
        try:
            top_alpha, top_fade, bottom_alpha, bottom_start = (
                Q_GRADIENT if fmt in (Q_FORMAT, M_FORMAT) else (70, 0.16, 215, 0.40))
            gradient = make_gradient(os.path.join(workdir, "gradient.png"),
                                     strength=float(tone.get("vignette", 1.0)),
                                     top_alpha=top_alpha, top_fade=top_fade,
                                     bottom_alpha=bottom_alpha,
                                     bottom_start=bottom_start)
        except Exception as exc:
            print("[Render] 그라데이션 생략: " + _short_error(exc))
    full_frame = fmt in (Q_FORMAT, M_FORMAT)      # Q·M 형식은 화면을 사진/클립으로 가득 채운다

    print("[1/4] 배경 사진 %d장 · 자막 %d컷 (%.0fs: %s)" % (
        len(segments), len(beats), total,
        " / ".join("%s %.0fs" % (slot, length)
                   for (slot, _, _), length in zip(segments, segment_lengths))))
    base_zoom = float(tone.get("zoom", 0.07) or 0.07)
    clips = []
    fallback_local = None      # 이미 받아 둔 사진 — 내려받기가 실패한 컷은 이 사진으로 채운다(검정 배경 금지)
    for index, duration in enumerate(durations):
        clip = os.path.join(workdir, "clip_%02d.mp4" % index)
        _, start, end = segments[index]
        beat_name = beats[start]
        moving = (script.get("clips") or {}).get(beat_name)
        if moving:
            # 움직이는 클립(Veo 등) — 정지 사진보다 먼저 쓴다.
            print("      [Clip] %s ← %s" % (beat_name, os.path.basename(moving)), flush=True)
            render_clip_backdrop(moving, duration, clip, gradient=gradient,
                                 grade=tone, full_frame=full_frame)
            clips.append(clip)
            continue
        photo = beat_photo(photos, beats[start])
        local = None
        if photo:
            local = resolve_local_image(photo.get("url"))
            if local is None and photo.get("url"):
                local = download(photo["url"], os.path.join(workdir, "photo_%02d.jpg" % index))
        if local:
            fallback_local = fallback_local or local
        elif fallback_local:
            local = fallback_local
            print("      사진 파일을 받지 못해 다른 컷 사진으로 채웁니다 — %s" % beat_name, flush=True)
        render_backdrop(local, duration, clip, gradient=gradient,
                        zoom=base_zoom * _segment_zoom(beats, start, end),
                        grade=tone, full_frame=full_frame)
        clips.append(clip)

    print("[2/4] 크로스페이드 %.1fs" % ACT_GAP if len(clips) > 1 else "[2/4] 배경")
    base = merge_clips(clips, durations, os.path.join(workdir, "base.mp4"))

    print("[3/4] BGM")
    audio = build_music_bed(bgm, os.path.join(workdir, "bed.m4a"),
                            total=total, volume=bgm_volume)
    if bgm:
        print("      BGM %.0f%%: %s" % (bgm_volume * 100, bgm))

    print("[4/4] 자막 %d컷" % len(beats))
    layers = render_text_layers(script, workdir, total=total)
    burn_and_mux(base, audio, layers, out_path, total=total)

    if preview:
        frames = []
        for index, (start, end) in enumerate(act_windows(total, weights)):
            frame = os.path.join(workdir, "frame_%02d.png" % index)
            extract_frame(out_path, frame, seconds=start + (end - start) * 0.6)
            frames.append(frame)
        preview_strip(frames, preview)
        print("[Preview] " + preview)
    return out_path


def build_parser():
    parser = argparse.ArgumentParser(
        description="유명 명언 -> 스포츠 명언 릴스 (여섯 컷, 나레이션 없음)")
    parser.add_argument("--script", help="JSON script file (skip the quote pool)")
    parser.add_argument("--quote-id", help="명언 풀에서 쓸 id (예: churchill-never-give-in)")
    parser.add_argument("--mood", choices=sorted(MOODS), help="분위기로 고르기")
    parser.add_argument("--list-quotes", action="store_true",
                        help="명언 풀 전체를 JSON으로 출력하고 끝낸다")
    parser.add_argument("--out", help="output mp4 path")
    parser.add_argument("--frame", help="output representative PNG path")
    parser.add_argument("--preview-strip", help="여섯 컷 대표 프레임을 붙인 미리보기 PNG 경로")
    parser.add_argument("--work-dir", help="scratch directory (kept for inspection)")
    parser.add_argument("--bgm", help="music bed (기본: 명언의 mood 트랙)")
    parser.add_argument("--bgm-volume", type=float, default=DEFAULT_BGM_VOLUME,
                        help="BGM level (0.6-1.2)")
    parser.add_argument("--no-bgm", action="store_true", help="render without BGM")
    parser.add_argument("--seconds", type=float, default=None,
                        help="video length in seconds (기본: 컷 수에 따라 31·36·41초)")
    parser.add_argument("--dry-run", action="store_true", help="print the quote and stop")
    parser.add_argument("--upload", action="store_true")
    parser.add_argument("--privacy", default="public",
                        choices=["private", "unlisted", "public"])
    parser.add_argument("--quote-state", default=DEFAULT_QUOTE_STATE,
                        help="최근 쓴 명언 기록 파일 (default: %s)" % DEFAULT_QUOTE_STATE)
    parser.add_argument("--links-file", default=DEFAULT_SHORTS_LINKS,
                        help="설명란 맨 위 재생목록 링크 파일 (default: %s)"
                             % DEFAULT_SHORTS_LINKS)
    parser.add_argument("--force", action="store_true",
                        help="오늘 이미 올렸어도 다시 만들고 올린다")
    parser.add_argument("--slot", choices=[slot[0] for slot in PUBLISH_SLOTS],
                        help="수동 실행에서 기록할 슬롯을 직접 고른다 (기본: 지금 문을 연 슬롯)")
    parser.add_argument("--format", choices=["auto", "M", "Q", "A", "B"], default="auto",
                        help="대본 형식: auto=슬롯별(오전 M 한 동작 12초·저녁 B 오늘의 한 동작 6컷)")
    parser.add_argument("--no-ai", action="store_true",
                        help="클로드 API 로 새로 쓰지 않고 백업 명언 풀에서 고른다")
    parser.add_argument("--no-queue", action="store_true",
                        help="구름이 지정 대본 큐(shorts_queue/)를 보지 않고 AI 대본으로 만든다")
    parser.add_argument("--queue-dir", help="구름이 지정 대본 큐 폴더 (기본: shorts_queue)")
    parser.add_argument("--clip-dir", help="움직이는 클립 폴더 (기본: assets/clips)")
    parser.add_argument("--clip", help="동작 컷 하나에 쓸 mp4 클립 경로")
    parser.add_argument("--clip-beat", help="그 클립을 깔 컷 이름 (기본: body_3)")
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


def _fallback_quote(args):
    """A 형식 백업 명언 풀에서 하나(SHORTS_FALLBACK=A·A 형식 강제일 때만 쓴다)."""
    return quote_script(quote_for(
        recent=recent_quote_ids(args.quote_state),
        recent_authors=recent_authors(args.quote_state),
        recent_moods=recent_moods(args.quote_state)))


def _action_fallback(args):
    """M 형식(오전 한 동작) 백업 — 클로드가 못 쓴 회차에도 같은 형식으로 채운다."""
    backup = action_backup_for(recent=recent_quote_ids(args.quote_state))
    if backup:
        print("[AI-M] 폴백: M 백업 대본 '%s'"
              % _normalize_space(backup.get("title") or ""), flush=True)
        return quote_script(backup)
    print("[AI-M] 폴백: 쓸 백업 대본이 없습니다", flush=True)
    return None


def _lean_fallback(args):
    """Q 형식(짧은 명언) 백업 — 클로드가 못 쓴 회차에도 오전은 짧은 명언으로 나간다.

    B 백업으로 바꿔 내보내면 오전·저녁 형식이 뒤섞이므로, 같은 Q 형식 안에서 채운다.
    """
    backup = lean_quote_backup_for(
        recent=recent_quote_ids(args.quote_state),
        recent_people=recent_people(args.quote_state))
    if backup:
        print("[AI-Q] 폴백: Q 백업 명언 '%s' — %s"
              % (backup.get("author") or "", _normalize_space(backup.get("ko") or "")),
              flush=True)
        return lean_quote_script(backup)
    print("[AI-Q] 폴백: 쓸 백업 명언이 없습니다", flush=True)
    return None


def _practical_fallback(args):
    """클로드가 못 쓴 회차의 대본 — 기본은 같은 B 형식 백업 대본이다.

    A 명언으로 바꿔 내보내면 "전부 실용 정보"로 정한 방향을 어긴다. 비상시에는
    SHORTS_FALLBACK=A 한 줄로 예전 동작(A 풀)으로 돌릴 수 있다.
    """
    if str(os.environ.get("SHORTS_FALLBACK") or "").strip().upper() == "A":
        print("[AI-B] 폴백: SHORTS_FALLBACK=A — 백업 명언 풀(A 형식)에서 고릅니다", flush=True)
        return _fallback_quote(args)
    backup = practical_backup_for(recent=recent_quote_ids(args.quote_state))
    if backup:
        print("[AI-B] 폴백: B 백업 대본 '%s'"
              % _normalize_space(backup.get("title") or ""), flush=True)
        return quote_script(backup)
    print("[AI-B] 폴백: 쓸 백업 대본이 없습니다", flush=True)
    return None


def _gureum_script(args, slot=None):
    """구름이 지정 대본 큐에서 그 슬롯 대본을 찾는다(없으면 None).

    큐는 이 저장소 `shorts_queue/` 사본을 먼저 보고, 토큰이 있으면 브리지 저장소를 직접 본다.
    2026-12-16 대표님 지시: 구름이 지정 대본이 있으면 AI 생성보다 먼저 그것을 쓴다.
    """
    if gureum_queue is None or getattr(args, "no_queue", False):
        return None
    if str(os.environ.get("SHORTS_GUREUM_QUEUE", "on")).strip().lower() in (
            "0", "off", "false", "no", "끔"):
        return None
    slot_name = (slot[0] if slot else "") or getattr(args, "slot", "") or publish_slot()[0]
    slot_key = gureum_queue.slot_key(slot_name)
    try:
        source, payload = gureum_queue.load_for_slot(
            today_kst(), slot_key, queue_dir=getattr(args, "queue_dir", None))
    except Exception as exc:      # noqa: BLE001 - 큐를 못 읽어도 AI 대본으로 계속 간다
        print("[Queue] 구름이 지정 대본을 읽지 못했습니다: " + _short_error(exc), flush=True)
        return None
    if not payload:
        return None
    quote, problems = gureum_from_payload(payload, day=today_kst(), slot=slot_key,
                                          normalized=True)
    for note in quote.get("queue_warnings") or []:
        print("[Queue] 참고: " + note, flush=True)
    if problems:
        # 지정 대본이 규격을 어기면 그리지 않는다 — 문장을 고치지 않는 것이 원칙이라
        # 대신 AI 대본으로 넘기고, 무엇이 틀렸는지는 로그에 남긴다.
        print("[Queue] 구름이 지정 대본이 규격에 걸렸습니다: " + " / ".join(problems), flush=True)
        return None
    print("[Queue] 구름이 지정 대본 사용: %s — %d컷 %.1f초 · 컷당 두 줄까지 · 캡션 %d줄"
          % (source, gureum_cut_count(quote),
             sum(gureum_weights(gureum_beats(quote))),
             len(quote.get("caption_lines") or [])), flush=True)
    if quote.get("pillar") or quote.get("axis_link"):
        print("[Queue] 기준 v3 기둥: %s · 엄지 축 연결: %s"
              % (quote.get("pillar") or "-", quote.get("axis_link") or "-"), flush=True)
    return quote_script(quote)


def _chosen_script(args, slot=None):
    """--script / --quote-id / --mood / 클로드 API / 백업 대본 순서로 오늘의 대본을 정한다.

    키(ANTHROPIC_API_KEY)가 있고 --no-ai 가 없으면 클로드가 그 자리에서 새로 쓴다.
    클로드 호출·검증이 실패하면 같은 B 형식 백업 대본으로 채운다(2026-12-14 전면 전환).
    """
    if args.script:
        return load_script(args.script)
    if args.quote_id:
        return quote_script(find_quote(args.quote_id))
    if args.mood:
        return quote_script(quote_for_mood(
            args.mood,
            recent=recent_quote_ids(args.quote_state),
            recent_authors=recent_authors(args.quote_state)))
    # 구름이 지정 대본이 있으면 AI·백업보다 먼저 쓴다(2026-12-16).
    queued = _gureum_script(args, slot=slot)
    if queued:
        return queued
    fmt = getattr(args, "format", "auto") or "auto"
    if fmt == "auto":
        fmt = slot_format(slot[0] if slot else "")
    print("[Format] %s 형식 (%s)" % (fmt, FORMAT_LABELS.get(fmt, "명언")), flush=True)
    if not getattr(args, "no_ai", False):
        if fmt == M_FORMAT:
            quote = generate_action_with_claude(
                recent_rows(args.quote_state), slot=slot[0] if slot else "")
            if quote:
                return quote_script(quote)
            return _action_fallback(args)
        if fmt == Q_FORMAT:
            quote = generate_lean_quote_with_claude(
                recent_rows(args.quote_state), slot=slot[0] if slot else "")
            if quote:
                return lean_quote_script(quote)
            return _lean_fallback(args)
        if fmt == "B":
            quote = generate_practical_with_claude(
                recent_rows(args.quote_state), slot=slot[0] if slot else "")
            if quote:
                return quote_script(quote)
            return _practical_fallback(args)
        quote = generate_quote_with_claude(
            recent_rows(args.quote_state), slot=slot[0] if slot else "")
        if quote:
            return quote_script(quote)
        print("[AI] 폴백: 백업 명언 풀에서 고릅니다", flush=True)
        return _fallback_quote(args)
    if fmt == M_FORMAT:
        return _action_fallback(args)
    if fmt == Q_FORMAT:
        return _lean_fallback(args)
    if fmt == "B":
        return _practical_fallback(args)
    return _fallback_quote(args)


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.list_quotes:
        print(json.dumps([{
            "id": quote["id"], "author": quote["author"], "mood": mood_of(quote),
            "title": quote.get("title", ""), "kill": quote_kill_text(quote),
            "queries": list(quote.get("queries") or []),
        } for quote in QUOTES], ensure_ascii=False, indent=2))
        return 0

    # 게이트를 먼저 건넌다. 매시간 도는 실행 대부분은 여기서 [Skip] 으로 끝나므로,
    # 클로드 API 를 부르는 일은 실제로 영상을 만드는 회차에만 일어난다.
    slot = publish_slot(prefer=args.slot) if args.upload else None
    if not args.dry_run and args.upload and not args.force:
        allowed = publish_gate.apply_gate(
            slot[2],
            published_today=lambda: published_in_slot(args.quote_state, slot[0]),
            scheduled=publish_gate.is_scheduled_run(),
            label="쇼츠",
            slot=slot[1],
        )
        if not allowed:
            return 0
        print("[Slot] %s %s KST" % (slot[1], slot[2]), flush=True)

    script = _chosen_script(args, slot=slot)
    if not script:
        print("[Script] 대본을 정하지 못해 이번 회차는 만들지 않습니다", flush=True)
        return 2
    # 발행 직전 마지막 관문(기준 v2 [4]): 금지 단어가 있으면 만들지도 올리지도 않는다.
    banned = script_banned_words(script)
    if banned:
        print("[Gate] 금지 단어가 있어 이번 회차 발행을 중단합니다: "
              + ", ".join(banned), flush=True)
        return 1
    # 기준 v3(2026-12-19): 과장·공포 표현도 발행 전에 막는다.
    exaggerated = script_exaggerations(script)
    if exaggerated:
        print("[Gate] 과장·공포 표현이 있어 이번 회차 발행을 중단합니다: "
              + ", ".join(exaggerated), flush=True)
        return 1
    # 기준 v3(2026-12-19): 브랜드 영문 표기는 내부 의미일 뿐 — 콘텐츠 표면에 나오면 막는다.
    brand_spelling = script_brand_spelling(script)
    if brand_spelling:
        print("[Gate] 콘텐츠 표면에 영문 브랜드 표기가 있어 이번 회차 발행을 중단합니다: "
              + ", ".join(brand_spelling), flush=True)
        return 1
    beats = beats_for(script)
    weights = beat_weights(beats, script_format(script))
    # --seconds 나 SHORTS_SECONDS 가 있으면 그 길이를, 없으면 컷 수·형식에 맞는 길이.
    total = float(args.seconds or (DURATION if SHORTS_SECONDS_SET else round(sum(weights), 3)))
    title = youtube_title(script)
    print("[Quote] %s — %s (%s)" % (script.get("title") or "",
                                    script.get("author") or "",
                                    script.get("mood_label") or ""))
    # 컷문을 로그·meta 에 남긴다 — 발행 뒤에 검사기가 같은 문구로 검수할 수 있게.
    log_script_cuts(script, total)
    pinned_lines = top_title_lines(script)
    if pinned_lines:
        print("[Title] 상단 고정: " + " / ".join(pinned_lines), flush=True)
    profile_url = tracked_profile_url()
    if profile_url:
        print("[Link] 프로필 대표 링크: " + profile_url, flush=True)

    bgm = None if args.no_bgm else resolve_local_image(args.bgm or script.get("bgm") or "")
    if not args.no_bgm and not bgm:
        print("[BGM] not found - rendering a silent bed: " + str(args.bgm or script.get("bgm")))

    if args.dry_run:
        print(json.dumps({"title": title, "format": script.get("format") or "A",
                          "quote": script.get("quote_lines", []),
                          "lines": script.get("lines", []),
                          "brand": script.get("brand_lines", []),
                          "hook": pinned_lines,
                          "quote_id": script.get("id", ""),
                          "screen": script.get("screen", ""),
                          "build": script.get("build", ""),
                          "story": script.get("story_lines", []),
                          "body_cuts": script.get("body_lines", []),
                          "kill": script.get("kill_lines", []),
                          "author": script.get("author", ""),
                          "role": script.get("role", ""),
                          "original": script.get("original", ""),
                          "context": script.get("context", ""),
                          "mood": script.get("mood", ""),
                          "bgm": script.get("bgm", ""),
                          "keywords": script.get("keywords", []),
                          "tags": script.get("tags", []),
                          "queries": script.get("queries", []),
                          "seconds": total,
                          "beats": list(beats),
                          "beat_windows": act_windows(total, weights),
                          "caption": build_caption(script),
                          "description": build_youtube_description(
                              script, state_file=args.quote_state,
                              links_file=args.links_file)},
                         ensure_ascii=False, indent=2))
        return 0

    out_path = args.out or os.path.join("downloads", "short.mp4")
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    workdir = args.work_dir or tempfile.mkdtemp(prefix="short_")
    os.makedirs(workdir, exist_ok=True)
    render(script, out_path, workdir, total=total, bgm=bgm,
           bgm_volume=args.bgm_volume, preview=args.preview_strip,
           clip_dir=args.clip_dir, clip=args.clip, clip_beat=args.clip_beat)
    if args.frame:
        # 대표 프레임은 마지막 자막 컷에서 뽑는다(B·A 는 kill, Q 는 브랜드 맺음 컷).
        frame_index = beats.index("kill") if "kill" in beats else len(beats) - 1
        start_seconds, end_seconds = act_windows(total, weights)[frame_index]
        extract_frame(out_path, args.frame,
                      seconds=start_seconds + (end_seconds - start_seconds) * 0.6)
        print("[Frame] " + args.frame)
    # render가 실제로 쓴 사진의 credit을 채운 뒤 캡션을 만든다.
    # 캡션(SNS)은 3줄로 짧게, 유튜브 설명란은 그 아래 사진 출처·면책을 붙인다.
    caption = build_caption(script)
    description = build_description(script)
    # 유튜브 설명란은 그 본문 앞에 재생목록·지난 편 링크 두 줄을 붙인다(다른 채널은 캡션 그대로).
    description = build_youtube_description(script, description=description,
                                            state_file=args.quote_state,
                                            links_file=args.links_file)
    meta_path = os.path.splitext(out_path)[0] + ".json"
    with open(meta_path, "w", encoding="utf-8") as handle:
        json.dump({"title": title, "caption": caption, "description": description,
                   "format": script.get("format") or "A",
                   "quote_id": script.get("id", ""),
                   "quote": script.get("quote_lines", []),
                   # 화면 두 줄은 "quote" 에 그대로 담긴다(같은 문구를 두 번 넣으면 검사기가 중복으로 본다).
                   "brand": script.get("brand_lines", []),
                   "hook_lines": pinned_lines,
                   "screen": script.get("screen", ""),
                   "author": script.get("author", ""),
                   "role": script.get("role", ""),
                   "original": script.get("original", ""),
                   "context": script.get("context", ""),
                   "mood": script.get("mood", ""),
                   "bgm": script.get("bgm", ""),
                   "keywords": script.get("keywords", []),
                   "tags": script.get("tags", []), "queries": script.get("queries", []),
                   "body_lines": script.get("body_lines", []),
                   "kill": script.get("kill_lines", []),
                   "screen_lines": script.get("quote_lines", []),
                   "seconds": total, "beats": list(beats),
                   "beat_seconds": act_seconds(total, weights),
                   "beat_windows": act_windows(total, weights),
                   "images": script.get("images", [])}, handle, ensure_ascii=False, indent=2)
    print("[Done] " + out_path)
    print("[Meta] " + meta_path)

    if args.upload:
        # 발행 직전 기계 검사 — 불합격이면 여기서 멈추고 올리지 않는다(2026-12-16).
        if publish_check(out_path, meta_path) is False:
            print("[Check] 검사에 걸려 이번 회차는 올리지 않습니다(다음 정규 실행에서 다시 시도합니다).",
                  flush=True)
            return 1
        url, data = upload_video(out_path, title, description,
                                 script.get("tags", []), privacy=args.privacy)
        print("[Upload] " + url + " (" + data["status"]["privacyStatus"] + ")")
        # 업로드에 성공한 뒤에만 기록한다(다음 날 다른 명언을 고르도록).
        saved = record_quote(script, args.quote_state, url=url,
                             slot=slot[0] if slot else "")
        print("[State] " + script.get("id", "") + " -> " + saved)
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
