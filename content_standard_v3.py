"""유엠스포츠 콘텐츠 기준 v3 (2026-12-19) — 엄지 축 · 4기둥 · 타비스포츠 양말 실물 스펙.

2026-12-19 민규님(Gold) 확정 기준과, 구름이 v3 점검 보고서에 대한 피드백 3가지를 코드로 고정한다.
이 모듈은 **프롬프트·검사기·문서가 같이 쓰는 단일 기준**이다.

  * 내부 브랜드 철학 참고(콘텐츠 표면 비노출): `INTERNAL_BRAND_PHILOSOPHY` — 영문 표기는 브랜드
    의미를 풀어 둔 내부 참고일 뿐이다. 제목·자막·캡션·본문·해시태그에는 굳이 넣지 않고
    '엄지'·'엄지발가락'·'유엠스포츠'처럼 자연스러운 한국어로만 쓴다(`brand_spelling_problems`).

  1) 엄지 축 & 4기둥(제품·이론·운동법·팀)
     - 모든 영상은 4기둥 가운데 하나에 속하고, '엄지 축 연결 문장(axis_link)'을 하나 쓴다.
     - 명언 감성(위로·응원)과 얕은 운동 상식을 섞지 않는다. 모르는 운동 팁을 지어내지 않는다.
     - '사소한 1초 공감(POV) + 3초 체감 원리 + 대화체 존댓말 구어 통일'
     - 4컷 고정: 상황(0~3초) → 원인 한 문장 → 행동 하나·수치 하나 → 결과 한 문장 (15~20초)
  2) 타비스포츠 타비 양말 실물 스펙 (실물 사진 v5-01~v5-04 기준)
     - 1:4 타비 분리 · 발등 3중 곡선 아치 심볼
     - 발목 커프 하단 뒷면(back ankle cuff)에 **가로** 'UM SPORTS' 자수, 'O'가 태극(빨강/파랑) 마크
       (종아리 뒷면 세로 각인이 아니다 — 구름이 v3 템플릿의 `UM SPORTS vertical on back calf` 오기 정정)
     - 바닥 4구역 유광 블랙 실리콘 도트, 바닥에는 로고 없음 · 앞 발목은 빈칸
  3) 컷별 프레이밍 분리
     - 1컷은 로우 앵글 실물 클로즈업(low-angle real product close-up)
     - 동작 컷은 허리 아래(waist-down) 기본, 필요하면 전신(full body) — 전신 와이드만 고집하지 않는다
  4) 영상이 부자연스럽거나 막히면 폴백
     - 억지 AI 영상 대신 고화질 실사 사진(실물 v5-01~04) 또는 카드뉴스(4컷 정지 카드)로 내려간다

검사기 연결
    - make_short.gureum_cut_problems: pillar 가 있으면 4기둥인지 검사, cut_prompts 의 양말 스펙 검사

생성 기록 저장 규칙(2026-12-19)
    - 앞으로 컷별 config.json / meta.json 에 prompt, negative_prompt, tool, seed 4키를 필수로 저장한다.
      하나라도 없으면 재현 불가로 보고 발행하지 않는다(CONFIG_REQUIRED_CUT_KEYS · CONFIG_SAVE_RULE).
    - scripts/check_short.py: 금지어(content_rules.BANNED_WORDS)와 과장·공포 표현(content_rules)을 발행 전에 막는다
"""

import re

STANDARD_VERSION = "v3"

# 컷별 config.json / meta.json 필수 저장 키 (2026-12-19 규칙) — 하나라도 없으면 재현 불가로 보고 발행하지 않는다.
# seed 는 도구가 노출하지 않으면 "n/a" + seed_note(이유)로 적는다(피클 videos/images CLI 는 --seed 옵션 없음).
CONFIG_REQUIRED_CUT_KEYS = ("prompt", "negative_prompt", "tool", "seed")
CONFIG_SAVE_RULE = (
    "컷별 config.json / meta.json 에 prompt, negative_prompt, tool, seed 4키를 필수 저장한다. "
    "하나라도 없으면 재현 불가로 보고 발행하지 않는다(도구가 seed 를 노출하지 않으면 seed='n/a' 와 이유를 적는다)."
)

# 내부 브랜드 철학 참고용 — 콘텐츠 표면(제목·자막·캡션·본문·해시태그)과 대본 생성 프롬프트에는 넣지 않는다.
INTERNAL_BRAND_PHILOSOPHY = (
    "thUMbs — UM(유엠스포츠) + thumbs(엄지): 발 엄지에서 시작하는 움직임. 내부 의미로만 쓴다."
)

# 브랜드 축 (내부 기준어는 콘텐츠 표면에 쓰지 않는다 — content_rules.BANNED_WORDS 가 금지,
# 영문 브랜드 표기는 brand_spelling_problems 가 막는다)
BRAND_AXIS = (
    "발 엄지에서 시작하는 움직임. 제품·이론·운동법·팀 4기둥으로 정보를 주며, "
    "모든 발행은 마케팅 목적이기도 하다."
)

PILLARS = ("제품", "이론", "운동법", "팀")

PILLAR_GUIDE = {
    "제품": "타비스포츠 양말·보호대·인솔이 엄지 움직임을 어떻게 돕는지 (제품 pitch 는 이 기둥에서만)",
    "이론": "엄지-발바닥-무릎-골반으로 이어지는 몸의 원리",
    "운동법": "엄지 누르기·발가락 힘·턴/스텝 드릴처럼 바로 해 볼 수 있는 동작",
    "팀": "한마음FC 같은 실제 팀 장면·이야기",
}

# 4컷 고정 구조와 길이
CUT_STRUCTURE = (
    "①상황 — 운동하는 사람이 겪는 사소한 1초 공감(POV), 0~3초",
    "②원인 — 한 문장",
    "③행동 — 행동 하나 + 수치 하나",
    "④결과 — 한 문장",
)
TARGET_SECONDS = (15, 20)

# 이 문구 그대로 대본 생성 프롬프트에 들어간다.
TONE_RULE = "사소한 1초 공감(POV) + 3초 체감 원리 + 대화체 존댓말 구어 통일"

THUMBS_AXIS_RULE = """[엄지 축 기준 v3 — 4기둥]
· 브랜드 축: 발 엄지에서 시작하는 움직임. 제품·이론·운동법·팀 4기둥으로 정보를 주며, 모든 발행은 마케팅 목적이기도 하다.
· 표기: 브랜드 축의 영문 표기는 내부 의미일 뿐이므로 제목·자막·캡션·본문·해시태그에 쓰지 않는다. 표현이 필요하면 '엄지'·'엄지발가락'·'유엠스포츠'처럼 자연스러운 한국어로만 쓴다.
· 모든 영상은 아래 4기둥 가운데 하나에 속하고, '엄지 축 연결 문장(axis_link)'을 하나 쓴다. 연결하지 못하면 그 기획은 버린다.
  ① 제품 — 타비스포츠 양말·보호대·인솔이 엄지 움직임을 어떻게 돕는지 (제품 pitch 는 이 기둥에서만)
  ② 이론 — 엄지-발바닥-무릎-골반으로 이어지는 몸의 원리
  ③ 운동법 — 엄지 누르기·발가락 힘·턴/스텝 드릴처럼 바로 해 볼 수 있는 동작
  ④ 팀 — 한마음FC 같은 실제 팀 장면·이야기
· 명언 감성(위로·응원)과 얕은 운동 상식을 섞지 않는다. 한 편은 한 기둥·한 메시지만 다룬다.
· 모르는 운동 팁을 지어내지 않는다. 출처를 확인할 수 없는 운동법·수치·연구·효과는 쓰지 않고, 아는 원리와 일반적인 동작만 담백하게 쓴다.
· 순서는 '사소한 1초 공감(POV) → 3초 체감 원리 → 행동 하나 → 결과'다. ①상황은 운동하는 사람이 겪는 사소한 장면을 0~3초에 짚고, ②원인은 한 문장, ③행동은 하나(숫자도 하나), ④결과는 한 문장으로 15~20초에 끝낸다.
· 말투는 대화체 존댓말 구어 하나로 통일한다('~해요/~하세요'). 사람에게 말하듯 소리 내어 읽어 어색하면 다시 쓰고, 한 자막에는 한 가지만 말한다.
· 화면에 보이는 것과 자막이 말하는 것은 컷마다 같아야 한다. 제목·상단 제목에 있는 낱말은 1컷 화면에 있어야 한다.
· 정보를 먼저 주고, 마케팅 연결은 마지막에 조용한 한 줄로만 한다."""


# ---------------------------------------------------------------------------
# 타비스포츠 타비 양말 — 실물 스펙 (실물 사진 work/tabi/v5-01~04 기준, 2026-12-19)
# ---------------------------------------------------------------------------
TAVISPORTS_SOCK_SPEC = {
    "toe_split": "1:4 타비 분리 — 엄지발가락 하나만 분리하고 나머지 네 발가락은 한 칸",
    "instep_symbol": "발등 중앙에 3중 곡선 아치 심볼(곡선 3겹)",
    "ankle_logo": ("발목 커프(밴드) 하단 뒷면(back ankle cuff)에 가로 방향 'UM SPORTS' 자수 — "
                   "'O'가 태극(빨강/파랑) 마크. 종아리 뒷면 세로 각인이 아니다"),
    "front_ankle": "앞 발목은 빈칸",
    "sole": "바닥 4구역에 유광 블랙 실리콘 도트 그립 — 바닥에는 로고 없음",
    "colors": "블랙·화이트",
    "reference": "실물 사진 v5-01~v5-04 (work/tabi/) 기준",
}

TAVISPORTS_SOCK_RULE = """[타비스포츠 타비 양말 — 실물 스펙 (v5-01~04 사진 기준)]
· 1:4 타비 분리 — 엄지발가락 하나만 분리, 나머지 네 발가락은 한 칸 (오지양말이 아니다)
· 발등 중앙에 3중 곡선 아치 심볼
· 발목 커프 하단 뒷면(back ankle cuff)에 가로 방향 'UM SPORTS' 자수 — 'O'가 태극(빨강/파랑) 마크. 종아리 뒷면 세로(vertical on back calf) 각인이 아니다
· 바닥 4구역에 유광 블랙 실리콘 도트 그립, 바닥에는 로고 없음
· 앞 발목은 빈칸 · 블랙·화이트 두 가지
· 영상에 양말이 나오면 이 스펙에서 한 치도 바꾸지 않는다."""

# ---------------------------------------------------------------------------
# 컷별 프레이밍 (1컷 실물 클로즈업 · 동작 컷은 허리 아래/전신)
# ---------------------------------------------------------------------------
FRAMING_RULE = """[컷별 프레이밍 — 2026-12-19]
· 1컷: 로우 앵글 실물 클로즈업(low-angle real product close-up) — 타비 분리·발등 아치 심볼·발목 커프 'UM SPORTS' 자수·바닥 실리콘 도트가 보이게.
· 동작 컷(2컷~): 허리 아래(waist-down) 기본, 필요하면 전신(full body). 발과 양말이 항상 화면 안에 들어오게 하고, 전신 와이드만 고집하지 않는다.
· 컷마다 '화면에 보이는 것 = 자막이 말하는 것'을 맞춘다. 제목·상단 제목에 있는 낱말은 1컷 화면에 있어야 한다."""

# ---------------------------------------------------------------------------
# 영상 생성이 부자연스럽거나 막힐 때의 폴백
# ---------------------------------------------------------------------------
FALLBACK_LADDER = ("AI 영상", "고화질 실사 사진(실물 v5-01~04)", "카드뉴스(4컷 정지 카드)")

FALLBACK_RULE = """[영상 생성이 막히면 폴백 — 2026-12-19]
· AI 영상이 부자연스럽거나(발가락 5개 변형, 오지양말, 로고 위치 틀림, 축구화 앞코 갈라짐, 손·발 뒤틀림) 생성이 막히면 억지로 AI 영상을 뽑지 않는다.
· 순서대로 내려간다: AI 영상 → 고화질 실사 사진(실물 v5-01~04) → 카드뉴스(4컷 정지 카드).
· 폴백으로 바꿔도 컷 자막·4컷 구조·금지어 0건 규칙은 그대로다."""

# ---------------------------------------------------------------------------
# 컷별 영상 생성 프롬프트 (v3 — 구름이 템플릿의 양말 로고 오기 정정판)
# ---------------------------------------------------------------------------
NEGATIVE_PROMPT = (
    "five-toe socks, five separated toes, vertical logo on back calf, logo on sole, "
    "deformed feet, extra toes, split cleat toe, twisted hands, text, watermark, cartoon, plastic skin"
)

SUBJECT_PROMPT = (
    "Korean amateur futsal player wearing black tabi socks — 1:4 tabi split (big toe separated only), "
    "3-curve arch symbol on instep, horizontal 'UM SPORTS' embroidery on back ankle cuff bottom "
    "with 'O' as red-and-blue taegeuk mark, glossy black silicone grip dots on 4 sole zones, "
    "blank front ankle, no logo on sole, NO five-toe socks, NO vertical logo on back calf"
)


def cut_framing(cut_no):
    """컷 번호별 프레이밍 — 1컷은 로우 앵글 실물 클로즈업, 동작 컷은 허리 아래(waist-down)."""
    try:
        number = int(cut_no)
    except (TypeError, ValueError):
        number = 0
    if number <= 1:
        return "low-angle real product close-up, camera at floor level looking slightly up"
    return "waist-down medium shot, waist and below, feet always in frame"


def cut_camera(cut_no):
    """컷 번호별 카메라 — 1컷은 천천히 밀어 넣기, 동작 컷은 발이 화면 밖으로 나가지 않게."""
    try:
        number = int(cut_no)
    except (TypeError, ValueError):
        number = 0
    if number <= 1:
        return "slow low-angle push-in, product stays sharp, never crop the toes out of frame"
    return "locked-off or slow pan, feet always in frame, no close-up crop that hides the sock"


def build_cut_prompt(cut_no, subtitle, action, *, framing=None, tool="", seed="", date=""):
    """v3 컷 프롬프트 한 블록 — 실물 양말 스펙·프레이밍·네거티브·자막 대조를 함께 남긴다.

    컷마다 이 프롬프트를 config 에 저장한다(프롬프트·네거티브·도구·시드·대조 자막).
    """
    shot = framing or cut_framing(cut_no)
    camera = cut_camera(cut_no)
    return (
        "[Shot] vertical 9:16, %s\n"
        "[Subject] %s\n"
        "[Action] %s\n"
        "[Camera] %s\n"
        "[Negative] %s\n"
        "[Meta] tool=%s; seed=%s; date=%s; script line this cut must match: \"%s\""
        % (shot, SUBJECT_PROMPT, str(action or "").strip(), camera, NEGATIVE_PROMPT,
           str(tool or ""), str(seed or ""), str(date or ""), str(subtitle or "").strip())
    )


# ---------------------------------------------------------------------------
# 검사 — 프롬프트에 양말 로고가 '종아리 세로'로 잘못 적혔는지, 4기둥이 맞는지
# ---------------------------------------------------------------------------
_VERTICAL_CALF = re.compile(
    r"(?:UM\s*SPORTS\s+)?vertical[^\n]{0,40}(?:back\s*)?calf"
    r"|(?:back\s*)?calf[^\n]{0,40}vertical"
    r"|종아리[^\n]{0,20}세로|세로[^\n]{0,20}종아리",
    re.IGNORECASE,
)
_NEGATION_BEFORE = re.compile(r"\bno\b|\bnot\b|\bnever\b|없|금지|아닌|아님|말 것|빼고", re.IGNORECASE)
_NEGATION_AFTER = re.compile(r"아닌|아님|아니|없|금지|말 것|빼고")
_SOCK_HINTS = re.compile(r"tabi|타비|양말|sock", re.IGNORECASE)
_ANKLE_CUFF = re.compile(r"ankle\s*cuff|back\s*ankle|발목\s*커프", re.IGNORECASE)


def sock_prompt_problems(text):
    """컷 프롬프트에 양말 로고를 '종아리 세로'로 적은 오기를 찾는다(없으면 빈 목록).

    [Negative] 줄과 'NO vertical ...' 처럼 부정하는 문장은 통과시킨다.
    """
    problems = []
    for line in str(text or "").splitlines():
        stripped = line.strip()
        if not stripped or stripped.lower().startswith("[negative]") or "negative" in stripped.lower():
            continue
        for match in _VERTICAL_CALF.finditer(line):
            before = line[max(0, match.start() - 28):match.start()]
            after = line[match.end():match.end() + 12]
            if not (_NEGATION_BEFORE.search(before) or _NEGATION_AFTER.search(after)):
                problems.append(
                    "양말 로고가 종아리 세로로 적혀 있습니다 — 실제는 발목 커프 하단 뒷면 가로 "
                    "'UM SPORTS'(O=태극)입니다: '%s'" % stripped[:90])
    return problems


def sock_prompt_warnings(text):
    """양말이 나오는 프롬프트에 발목 커프 가로 자수 스펙이 빠졌으면 경고를 남긴다."""
    value = str(text or "")
    if _SOCK_HINTS.search(value) and not _ANKLE_CUFF.search(value):
        return ["양말 프롬프트에 발목 커프(back ankle cuff) 'UM SPORTS' 가로 자수 스펙이 없습니다"]
    return []


def pillar_problems(pillar):
    """4기둥 가운데 하나인지 본다. 빈 값은 통과(부르는 쪽에서 경고로 안내)."""
    value = str(pillar or "").strip()
    if value and value not in PILLARS:
        return ["4기둥(제품·이론·운동법·팀) 가운데 하나여야 합니다: '%s'" % value]
    return []


# ---------------------------------------------------------------------------
# 검사 — 콘텐츠 표면에 영문 브랜드 표기(thUMbs)가 노출됐는지
# ---------------------------------------------------------------------------
_BRAND_EN = re.compile(r"\bth\s*umbs?\b", re.IGNORECASE)


def _surface_texts(value):
    if value is None:
        return
    if isinstance(value, str):
        if value:
            yield value
        return
    if isinstance(value, dict):
        for item in value.values():
            yield from _surface_texts(item)
        return
    if isinstance(value, (list, tuple, set)):
        for item in value:
            yield from _surface_texts(item)
        return
    yield str(value)


def brand_spelling_problems(*values):
    """제목·자막·캡션·본문 등 콘텐츠 표면에 영문 브랜드 표기가 나오면 문제를 돌려준다.

    브랜드 영문 표기는 내부 의미일 뿐 출력물 표면에 쓰지 않는다 —
    '엄지'·'엄지발가락'·'유엠스포츠'처럼 자연스러운 한국어로 쓴다.
    """
    if any(_BRAND_EN.search(text) for text in _surface_texts(values)):
        return ["콘텐츠 표면에 영문 브랜드 표기가 있습니다 — '엄지'·'엄지발가락'·'유엠스포츠'처럼 한국어로 쓰세요"]
    return []
