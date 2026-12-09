"""목표 시각 이후 하루 한 번만 실제로 발행하는 게이트.

GitHub Actions 의 `schedule` 은 정시에 정확히 돌지 않는다. 같은 시각에 몰리는
러너가 많으면 10~40분, 심하면 그 이상 늦게 시작한다. 그래서 워크플로의 cron 을
매시간으로 돌리고, 실제 발행 여부는 이 모듈이 정한다.

판정 규칙
  1. 지금이 목표 시각(한국시간) 이후인가
  2. 오늘(한국시간) 아직 발행하지 않았는가

  - 예약(schedule) 실행: 1)과 2)를 모두 만족할 때만 실행한다.
  - 수동(workflow_dispatch) 실행: 시각 게이트는 건너뛰고(누르면 바로 실행),
    중복 발행만 막는다.
  - force: 두 게이트를 모두 건너뛴다.

하루 두 번(오전·저녁) 나가는 스크립트는 `slots` 를 넘겨 슬롯마다 한 번씩 발행한다.
`slot_of()` 가 지금 문을 연 가장 늦은 슬롯을 고르고, 부르는 쪽은 그 슬롯의 목표
시각과 '그 슬롯에 오늘 이미 올렸는지'를 게이트에 넘긴다.

이 모듈은 네트워크를 쓰지 않는다. '오늘 이미 발행했는지'는 부르는 쪽이
Blogger 조회나 상태 파일로 확인해 `published_today` 로 넘긴다.
"""

import json
import os
import re
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))

# 기본 목표 시각 (한국시간). 스크립트마다 자기 값을 넘긴다.
DEFAULT_TARGET = "08:00"

TARGET_PATTERN = re.compile(r"^(\d{1,2}):(\d{2})$")


def now_kst(now=None):
    """지금 시각(한국시간). `now` 를 주면 그 시각을 한국시간으로 바꿔 돌려준다."""
    if now is None:
        return datetime.now(KST)
    return as_kst(now)


def as_kst(value):
    """aware/naive datetime 을 한국시간 aware datetime 으로."""
    if value.tzinfo is None:
        # 시간대 없는 값은 이미 한국시간으로 적힌 것으로 본다(테스트·수동 입력).
        return value.replace(tzinfo=KST)
    return value.astimezone(KST)


def parse_target(value):
    """'08:00' → (8, 0). 형식이 틀리면 ValueError."""
    text = (value or "").strip()
    match = TARGET_PATTERN.match(text)
    if not match:
        raise ValueError("목표 시각은 'HH:MM' 형식이어야 합니다: " + repr(value))
    hour, minute = int(match.group(1)), int(match.group(2))
    if hour > 23 or minute > 59:
        raise ValueError("목표 시각의 범위를 벗어났습니다: " + repr(value))
    return hour, minute


def target_datetime(now=None, target=DEFAULT_TARGET):
    """`now` 가 속한 날의 목표 시각(한국시간)."""
    current = now_kst(now)
    hour, minute = parse_target(target)
    return current.replace(hour=hour, minute=minute, second=0, microsecond=0)


def is_after_target(now=None, target=DEFAULT_TARGET):
    """목표 시각이 지났는가(같은 시각이면 지난 것으로 본다)."""
    return now_kst(now) >= target_datetime(now, target)


def slot_of(slots, now=None):
    """[(키, 'HH:MM'), ...] 가운데 지금 문을 연 가장 늦은 슬롯. 아직 없으면 None.

    오전 슬롯을 놓치고 저녁이 되면 저녁 슬롯만 남는다(두 편을 몰아 올리지 않는다).
    """
    current = now_kst(now)
    opened = [slot for slot in slots if current >= target_datetime(current, slot[1])]
    return opened[-1] if opened else None


def is_scheduled_run(environ=None):
    """예약 실행인가. workflow_dispatch 면 False.

    `GITHUB_EVENT_NAME` 이 없으면(로컬 실행) 예약 실행으로 본다. 발행 시각을
    지키는 쪽이 안전하고, 로컬에서 당겨 볼 때는 FORCE=1 로 넘긴다.
    """
    env = os.environ if environ is None else environ
    event = (env.get("GITHUB_EVENT_NAME") or "").strip().lower()
    return event in ("", "schedule")


def stamp(value=None):
    """로그용 '2026-12-09 08:07 KST'."""
    return now_kst(value).strftime("%Y-%m-%d %H:%M KST")


def check_gate(target=DEFAULT_TARGET, *, now=None, published_today=False,
               force=False, scheduled=True, label="", publish_word="발행", slot=""):
    """(실행해도 되는가, 로그 한 줄) 을 돌려준다.

    검사 순서는 force → 시각 → 오늘 발행 여부다. 시각에서 걸러지는 실행이
    Blogger 조회나 API 호출을 하지 않도록, `published_today` 에 함수를 넣으면
    시각 게이트를 통과했을 때만 부른다.

    Args:
        target: 목표 시각 'HH:MM' (한국시간).
        now: 판정 기준 시각. 없으면 지금.
        published_today: 오늘(한국시간) 이미 발행했는가.
            True/False, 또는 그 값을 돌려주는 함수. None 은 '확인하지 못했다'이며
            중복 발행을 막기 위해 건너뛴다.
        force: True 면 모든 게이트를 건너뛴다.
        scheduled: 예약 실행이면 True, 수동 실행이면 False.
        label: 로그에 붙일 이름 (예: '블로그 1').
        publish_word: 로그에 쓸 동작 이름 (예: '발행', '조회').
        slot: 하루 두 번 나가는 스크립트의 슬롯 이름 (예: '오전', '저녁'). 로그에만 쓴다.
    """
    current = now_kst(now)
    prefix = ""
    if label:
        prefix = label + " | "

    if force:
        return True, ("[Run] " + prefix + "force=true — 시각·중복 게이트를 건너뜁니다 (현재 "
                      + stamp(current) + ")")

    slot_prefix = (slot + " ") if slot else ""

    if scheduled and current < target_datetime(current, target):
        return False, ("[Skip] " + prefix + slot_prefix + "목표 시각 " + target
                       + " KST 전입니다 (현재 " + stamp(current) + ")")

    state = _resolve(published_today)
    if state is None:
        # 발행 여부를 확인하지 못했으면 다음 정시 실행에서 다시 확인한다.
        # 매시간 도는 워크플로라 한 시간 뒤 재시도되므로, 중복 발행보다 안전한 쪽을 고른다.
        return False, ("[Skip] " + prefix + "오늘 " + publish_word + " 여부를 확인하지 못했습니다"
                       + " — 다음 실행에서 다시 확인합니다 (현재 " + stamp(current) + ")")

    if state:
        return False, ("[Skip] " + prefix + "오늘(" + current.date().isoformat() + ") "
                       + (slot + " 편은 " if slot else "") + "이미 "
                       + publish_word + "했습니다 — 다음 실행에서 확인합니다. "
                       + "(force=true 이면 다시 " + publish_word + ")")

    if scheduled:
        return True, ("[Run] " + prefix + slot_prefix + "목표 시각 " + target
                      + " KST 지났고 오늘 " + publish_word + " 전입니다 (현재 "
                      + stamp(current) + ")")

    return True, ("[Run] " + prefix + "수동 실행" + ("(" + slot + ")" if slot else "")
                  + " — 시각 게이트를 건너뜁니다 (현재 " + stamp(current) + ")")


def _resolve(value):
    """bool 또는 bool 을 돌려주는 함수를 값으로 바꿔 준다(None 은 '확인 불가')."""
    return value() if callable(value) else value


def apply_gate(target=DEFAULT_TARGET, **kwargs):
    """check_gate 를 실행하고 로그를 찍은 뒤, 실행해도 되는지 bool 로 돌려준다."""
    allowed, message = check_gate(target, **kwargs)
    print(message, flush=True)
    return allowed


def parse_iso_datetime(value):
    """RFC3339 문자열('2026-12-09T00:05:00.000+09:00', '...Z') → aware datetime.

    읽을 수 없으면 None.
    """
    text = (value or "").strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        try:
            parsed = datetime.strptime(text[:19], "%Y-%m-%dT%H:%M:%S")
        except ValueError:
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def date_kst(value):
    """RFC3339 문자열이나 datetime 을 한국시간 날짜(date)로. 못 읽으면 None."""
    if isinstance(value, datetime):
        return as_kst(value).date()
    parsed = parse_iso_datetime(value)
    return as_kst(parsed).date() if parsed else None


def read_state(path):
    """JSON 상태 파일. 없거나 깨졌으면 빈 dict."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def write_state(path, data):
    """JSON 상태 파일 저장. 실패해도 예외를 올리지 않는다(게이트는 로그로 판단)."""
    try:
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=1)
        return True
    except Exception as e:
        print("[Gate] 상태 저장 실패: " + str(e), flush=True)
        return False


def done_today(path, key, now=None):
    """상태 파일의 `key` 가 오늘(한국시간) 날짜로 찍혀 있는가."""
    return (read_state(path).get(key) or "") == now_kst(now).date().isoformat()


def mark_done(path, key, now=None, extra=None):
    """`key` 를 오늘 날짜로 기록한다."""
    state = read_state(path)
    state[key] = now_kst(now).date().isoformat()
    if extra:
        state.update(extra)
    return write_state(path, state)


def force_from_env(environ=None):
    """FORCE=1 / true / yes 이면 True."""
    env = os.environ if environ is None else environ
    return (env.get("FORCE") or "").strip().lower() in ("1", "true", "yes", "y", "on")
