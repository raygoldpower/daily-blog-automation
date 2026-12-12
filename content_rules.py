"""유엠스포츠 콘텐츠 안전 규칙(기준 v2 [4]) — 금지 단어의 단일 정의.

의료법·표시광고법 위험 단어와 '기어(Gear)' 표현은 제목·본문·자막·해시태그·
라벨 어디에도 들어가면 안 된다. 이 목록은 데이터와 무관하게 수정하지 않는다.

블로그(main.py)와 숏폼(make_short.py)이 이 모듈 하나를 함께 쓴다:
- 프롬프트에는 BANNED_WORDS_RULE 을 넣어 생성 단계에서 막고,
- 발행 직전에는 find_banned_words 로 발행물 텍스트만 검사해 마지막으로 막는다.
프롬프트 지시문 자체는 발행물이 아니므로 검사 대상에 넣지 않는다.
"""

import re

# 순서가 곧 보고 순서다. '자세교정'은 '교정'보다 먼저 잡히도록 앞에 둔다.
BANNED_WORDS = (
    "치료",
    "완치",
    "자세교정",
    "교정",
    "밸런스",
    "균형",
    "안정성",
    "부상 예방",
    "기어",
)

# 영문 Gear 는 단어 경계로만 잡는다('gearbox' 같은 다른 단어는 제외).
_BANNED_GEAR_EN = re.compile(r"\bgear\b", re.IGNORECASE)


def _iter_texts(value):
    """문자열/목록/튜플/딕셔너리 값들을 검사할 텍스트 조각으로 펼친다."""
    if value is None:
        return
    if isinstance(value, str):
        if value:
            yield value
        return
    if isinstance(value, dict):
        for item in value.values():
            yield from _iter_texts(item)
        return
    if isinstance(value, (list, tuple, set)):
        for item in value:
            yield from _iter_texts(item)
        return
    text = str(value)
    if text:
        yield text


def find_banned_words(*values):
    """발행물 텍스트에서 금지 단어를 찾아 목록으로 돌려준다(없으면 빈 목록).

    공백을 지운 형태로도 검사해 '부상  예방', '자세 교정' 같은 띄어쓰기
    변형까지 잡는다. 반환 순서는 BANNED_WORDS 순서를 따른다.
    """
    found = []
    texts = list(_iter_texts(values))
    squashed = [re.sub(r"\s+", "", text) for text in texts]
    for word in BANNED_WORDS:
        needle = re.sub(r"\s+", "", word)
        if any(needle in text for text in squashed):
            found.append(word)
    if any(_BANNED_GEAR_EN.search(text) for text in texts):
        if "기어" not in found:
            found.append("기어")
    return found


def banned_word_problems(*values):
    """검증 문제 목록 형태의 금지 단어 보고(다른 규격 문제와 합쳐 쓰기 좋다)."""
    return ["금지 단어가 들어 있습니다: " + word
            for word in find_banned_words(*values)]


# 생성 프롬프트에 그대로 넣는 지시문. 이 문장 자체는 발행물이 아니다.
BANNED_WORDS_RULE = (
    "절대 금지 단어: " + ", ".join("'" + word + "'" for word in BANNED_WORDS)
    + ", 'Gear'. 이 단어들은 제목·본문·자막·해시태그 어디에도 쓰지 않습니다. "
    "띄어쓰기를 바꿔 쓰는 것도 금지입니다. 같은 뜻이 필요하면 다른 말로 풀어 씁니다. "
    "이 금지 목록 자체를 출력에 옮겨 적지 않습니다."
)
