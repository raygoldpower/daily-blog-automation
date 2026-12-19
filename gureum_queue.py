"""구름이 지정 대본 큐 — 2026-12-16 대표님 지시로 만든 「지정 대본 우선」 통로.

구름이(대표님의 다른 AI 에이전트)가 `raygoldpower/gureum-pickle-bridge` 저장소의
`shorts_queue/YYYY-MM-DD-am.json` · `YYYY-MM-DD-pm.json` 에 대본을 올리면,
`make_short.py` 가 AI 대본보다 **먼저** 그 대본을 읽어 렌더링·발행한다.

2026-12-16 대표님 지시로 한 줄·4컷 제한을 풀었다 — 컷은 4~7개, 컷마다 자막은
**두 줄까지** 쓴다. 억지로 한 줄에 구겨 넣느라 "말은 되는 속도" 같은 이상한
문장이 나왔기 때문이다. 컷 문장은 **한 글자도 고치지 않고** 쓴다.

읽는 곳은 두 군데다(위에서부터 먼저 있는 것을 쓴다):
1. 이 저장소의 `shorts_queue/` — 브리지 감시 작업이 구름이 대본을 그대로 복사해 둔 사본.
   (공개 저장소라 GitHub Actions 안에서 토큰 없이 읽힌다.)
2. 브리지 저장소의 `shorts_queue/` — 토큰(`GUREUM_BRIDGE_TOKEN` 또는 `GITHUB_PAT_PICKLE`)이
   있을 때 직접 조회한다.

이 모듈은 파일을 **읽어서 모양을 맞추는 일**만 한다. 화면 규격·금지어 검사는
`make_short.gureum_cut_check` 가 맡는다(콘텐츠 규칙은 한 곳에 둔다).
"""

import json
import os
import re
import urllib.error
import urllib.request

QUEUE_DIR = "shorts_queue"
DEFAULT_REPO = "raygoldpower/gureum-pickle-bridge"
GUREUM_CUT_MIN, GUREUM_CUT_MAX = 4, 7    # 4~7컷(2026-12-16 한 줄·4컷 제한 해제)
GUREUM_MAX_LINES_PER_CUT = 2             # 컷당 두 줄까지 — 자연스러운 두 줄 자막
CAPTION_LINES = 3               # 캡션 3줄(셋째 줄에 해시태그)
SLOT_KEYS = ("am", "pm")
SLOT_LABELS = {"am": "오전", "pm": "저녁"}
TOKEN_ENVS = ("GUREUM_BRIDGE_TOKEN", "GITHUB_PAT_PICKLE", "GITHUB_TOKEN")
REPO_ENVS = ("GUREUM_BRIDGE_REPO",)


def slot_key(slot):
    """슬롯 이름(morning/evening/am/pm/오전/저녁)을 파일 이름에 쓰는 am/pm 으로."""
    text = str(slot or "").strip().lower()
    if text in ("am", "morning", "오전", "08:30"):
        return "am"
    if text in ("pm", "evening", "저녁", "20:00"):
        return "pm"
    return ""


def file_name(day, slot):
    """`YYYY-MM-DD-am.json` — day 는 date 또는 'YYYY-MM-DD' 문자열."""
    stamp = day.strftime("%Y-%m-%d") if hasattr(day, "strftime") else str(day)
    key = slot_key(slot)
    if not key:
        raise ValueError("슬롯을 알 수 없습니다: %r" % (slot,))
    return "%s-%s.json" % (stamp, key)


def _lines(value):
    """문자열(줄바꿈 포함)·목록을 줄 목록으로. 빈 줄은 버린다."""
    if value is None:
        return []
    if isinstance(value, str):
        items = value.split("\n")
    elif isinstance(value, (list, tuple)):
        items = []
        for item in value:
            if isinstance(item, (list, tuple)):
                items.extend(str(part) for part in item)
            else:
                items.append(str(item))
    else:
        items = [str(value)]
    return [re.sub(r"\s+", " ", str(item or "")).strip() for item in items
            if str(item or "").strip()]


def _hashtags(lines):
    """캡션에서 해시태그만 뽑는다(# 없이)."""
    tags = []
    for line in lines or ():
        for tag in re.findall(r"#([^\s#]+)", str(line)):
            if tag and tag not in tags:
                tags.append(tag)
    return tags


def _normalize_str(value):
    """문자열 한 줄로 정리(앞뒤 공백·줄바꿈 제거)."""
    return re.sub(r"\s+", " ", str(value or "")).strip()


def normalize(data, day=None, slot=""):
    """구름이 JSON → 이 파이프라인이 쓰는 모양.

    반환 dict: slot · day · id · cuts([{text, lines, search}]) · caption([줄]) · tags ·
              pinned_title · title · warnings([사람이 읽는 메모])
    컷은 **두 줄까지** 그대로 둔다(2026-12-16 한 줄 제한 해제). 줄을 붙이거나 자르지 않는다 —
    화면에 올라가는 문장은 구름이가 쓴 그대로다.
    """
    if not isinstance(data, dict):
        raise ValueError("대본 JSON 은 객체여야 합니다")
    warnings = []
    raw_cuts = data.get("cuts")
    if not isinstance(raw_cuts, (list, tuple)) or not raw_cuts:
        raise ValueError("cuts 가 비었습니다 — 4~7컷 대본을 넣어 주세요")
    cuts = []
    for index, raw in enumerate(raw_cuts):
        if isinstance(raw, dict):
            text = raw.get("text") or raw.get("line") or raw.get("subtitle") or ""
            given = _lines(raw.get("lines"))
            search = raw.get("search") or raw.get("query") or raw.get("stock") or ""
            prompt = str(raw.get("prompt") or raw.get("video_prompt") or "").strip()
            framing = _normalize_str(raw.get("framing"))
        else:
            text, given, search = raw, [], ""
            prompt, framing = "", ""
        lines = given or _lines(text)
        if not lines:
            raise ValueError("%d번째 컷이 비었습니다" % (index + 1))
        if len(lines) > GUREUM_MAX_LINES_PER_CUT:
            warnings.append("%d번째 컷이 %d줄입니다 — 한 컷은 두 줄까지 씁니다"
                            % (index + 1, len(lines)))
        cuts.append({"text": " ".join(lines), "lines": lines,
                     "search": " ".join(_lines(search)),
                     # 기준 v3(2026-12-19): 컷별 생성 프롬프트·프레이밍 — 있으면 그대로 보존한다.
                     "prompt": prompt, "framing": framing})
    if not GUREUM_CUT_MIN <= len(cuts) <= GUREUM_CUT_MAX:
        raise ValueError("컷은 %d~%d개여야 합니다(지금 %d개) — 4컷이면 ①상황 ②원인 ③행동 ④결과"
                         % (GUREUM_CUT_MIN, GUREUM_CUT_MAX, len(cuts)))
    caption = _lines(data.get("caption") or data.get("captions"))
    if len(caption) > CAPTION_LINES:
        warnings.append("캡션이 %d줄이라 앞 %d줄만 씁니다" % (len(caption), CAPTION_LINES))
        caption = caption[:CAPTION_LINES]
    tags = []
    for tag in data.get("tags") or ():
        name = re.sub(r"\s+", "", str(tag or "").replace("#", ""))
        if name and name not in tags:
            tags.append(name)
    for tag in _hashtags(caption):
        if tag not in tags:
            tags.append(tag)
    pinned = _lines(data.get("pinned_title") or data.get("hook") or data.get("hook_lines"))[:2]
    if pinned and len(pinned) != 2:
        warnings.append("pinned_title 은 두 줄을 권합니다(지금 %d줄)" % len(pinned))
    title = " ".join(_lines(data.get("title"))) or cuts[0]["text"]
    return {
        "slot": slot_key(data.get("slot") or slot),
        # 대본이 스스로 정한 id(quote_id)를 그대로 쓴다 — 재발행본은 -v2 처럼 따로 적는다.
        "id": str(data.get("quote_id") or data.get("id") or "").strip(),
        "day": (day.strftime("%Y-%m-%d") if hasattr(day, "strftime") else str(day or "")) or "",
        "source": str(data.get("source") or "gureum").strip() or "gureum",
        "format": str(data.get("format") or "G").strip().upper() or "G",
        # 기준 v3(2026-12-19): 4기둥(제품·이론·운동법·팀)과 엄지 축 연결 문장 — 선택 키, 있으면 보존.
        "pillar": str(data.get("pillar") or "").strip(),
        "axis_link": str(data.get("axis_link") or "").strip(),
        "cuts": cuts,
        "caption": caption,
        "tags": tags,
        "pinned_title": pinned,
        "title": title,
        "warnings": warnings,
    }


def read_file(path):
    """큐 파일 하나를 읽는다(없으면 None)."""
    if not path or not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def local_path(day, slot, queue_dir=None):
    """이 저장소 안 사본의 경로."""
    return os.path.join(queue_dir or QUEUE_DIR, file_name(day, slot))


def load_local(day, slot, queue_dir=None):
    """이 저장소 `shorts_queue/` 사본에서 읽는다 → (경로, 정리된 대본) 또는 (None, None)."""
    path = local_path(day, slot, queue_dir)
    data = read_file(path)
    if data is None:
        return None, None
    return path, normalize(data, day=day, slot=slot)


def bridge_token():
    """브리지를 직접 읽을 때 쓸 토큰(없으면 빈 문자열)."""
    for name in TOKEN_ENVS:
        value = str(os.environ.get(name) or "").strip()
        if value:
            return value
    return ""


def bridge_repo():
    for name in REPO_ENVS:
        value = str(os.environ.get(name) or "").strip()
        if value:
            return value
    return DEFAULT_REPO


def fetch_remote(day, slot, repo=None, token=None, timeout=20):
    """브리지 저장소에서 그 슬롯의 큐 파일을 읽는다(토큰 없으면 None).

    실패는 조용히 None — 대본을 못 받아도 자동 발행이 멈추면 안 된다.
    """
    token = token if token is not None else bridge_token()
    if not token:
        return None
    repo = repo or bridge_repo()
    url = ("https://api.github.com/repos/%s/contents/%s/%s"
           % (repo, QUEUE_DIR, file_name(day, slot)))
    request = urllib.request.Request(url, headers={
        "Authorization": "Bearer " + token,
        "Accept": "application/vnd.github.raw",
        "User-Agent": "make-short-gureum-queue",
    })
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8", "replace")
    except (urllib.error.URLError, urllib.error.HTTPError, OSError, ValueError):
        return None
    try:
        data = json.loads(body)
    except ValueError:
        return None
    return normalize(data, day=day, slot=slot)


def load_for_slot(day, slot, queue_dir=None):
    """그 슬롯의 지정 대본 — (출처 설명, 정리된 대본) 또는 (None, None).

    순서: 이 저장소 사본 → 브리지 직접 조회(토큰 있을 때).
    """
    path, payload = load_local(day, slot, queue_dir)
    if payload:
        return path, payload
    payload = fetch_remote(day, slot)
    if payload:
        return "bridge:%s/%s" % (bridge_repo(), file_name(day, slot)), payload
    return None, None


# ---------------------------------------------------------------------------
# 사진 검색어 — 구름이 대본에는 검색어가 없을 수 있다. 대본에 나온 낱말로 영어 검색어를 만든다.
# (첫 컷은 make_short 쪽에서 'close up' 을 붙여 부위 클로즈업으로 만든다.)
BODY_HINTS = (
    (("심박수", "심장", "유산소", "살이", "지방", "체지방"), "runner heart rate watch close up"),
    (("전력질주", "스프린트", "인터벌", "질주", "젖산", "크레아틴"), "sprinter running track close up"),
    (("종아리", "발목", "발바닥", "아킬레스"), "runner calf ankle close up"),
    (("무릎", "대퇴", "허벅지", "햄스트링", "쿼드"), "runner knee thigh close up"),
    (("둔근", "엉덩이", "고관절", "골반"), "athlete hip glute stretch close up"),
    (("흉추", "등", "어깨", "승모", "견갑"), "athlete shoulder back close up"),
    (("허리", "코어", "복부", "배"), "athlete core plank close up"),
    (("팔", "손목", "악력", "그립"), "athlete grip wrist close up"),
    (("스쿼트", "런지", "하체", "계단"), "athlete squat lunge close up"),
    (("폼롤러", "마사지", "스트레칭", "가동성", "풀어"), "athlete foam rolling stretch close up"),
    (("점프", "파워", "민첩", "방향전환", "풋살", "축구"), "athlete jump agility training close up"),
)
ACTION_HINTS = (
    (("뛰", "달리", "러닝", "조깅", "심박", "인터벌", "질주"), "runner jogging park close up"),
    (("벤치", "웨이트", "바벨", "덤벨", "근력"), "athlete gym barbell close up"),
    (("스트레칭", "풀어", "굴려", "폼롤러"), "athlete stretching mat close up"),
    (("점프", "민첩", "방향전환", "풋살", "축구"), "athlete agility drill close up"),
)


def _hint(text, table, fallback):
    for words, value in table:
        if any(word in text for word in words):
            return value
    return fallback


def guess_queries(cuts):
    """컷 문장으로 배경 사진 검색어를 만든다(구름이가 검색어를 안 줬을 때).

    반환: 컷 수와 같은 길이의 문자열 목록. 각 컷의 `search` 가 있으면 그것을 먼저 쓴다.
    """
    texts = [str((cut or {}).get("text") or "") for cut in cuts or ()]
    whole = " ".join(texts)
    queries = []
    for index, cut in enumerate(cuts or ()):
        given = str((cut or {}).get("search") or "").strip()
        if given:
            queries.append(given)
            continue
        text = texts[index] if index < len(texts) else whole
        hints = ACTION_HINTS if index in (1, 2) else BODY_HINTS
        fallback = _hint(whole, BODY_HINTS, "athlete training close up")
        queries.append(_hint(text, hints, fallback))
    return queries
