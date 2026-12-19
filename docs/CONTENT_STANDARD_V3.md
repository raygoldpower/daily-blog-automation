# 유엠스포츠 콘텐츠 기준 v3 (2026-12-19)

- 근거: 2026-12-19 민규님(Gold) 확정 기준 + 구름이 v3 점검 보고서 피드백 3가지
- 코드 단일 기준: `content_standard_v3.py`(축·4기둥·양말 스펙·프레이밍·폴백·프롬프트 템플릿),
  `content_rules.py`(금지어·과장 표현)
- 발행 관문: `make_short.py`(대본 검사) + `scripts/check_short.py`(발행 전 검사)

## 1. 엄지 축과 4기둥

브랜드 축은 **발 엄지**다. 모든 영상은 아래 4기둥 가운데 하나에 속하고,
기획서에 **엄지 축 연결 문장(`axis_link`)** 을 하나 적는다. 연결하지 못하면 그 기획은 버린다.
(내부 기준어로 쓰는 금지어는 콘텐츠 표면에 쓰지 않는다 — `content_rules.BANNED_WORDS`)

> **내부 브랜드 철학 참고(콘텐츠 표면 비노출)**: `content_standard_v3.INTERNAL_BRAND_PHILOSOPHY`
> — 브랜드 영문 표기(thUMbs)는 브랜드 의미를 풀어 둔 내부 참고일 뿐이다. 제목·자막·캡션·본문·해시태그에는
> 굳이 넣지 않고 '엄지'·'엄지발가락'·'유엠스포츠'처럼 자연스러운 한국어로만 쓴다
> (`content_standard_v3.brand_spelling_problems` 가 발행물 표면의 영문 표기를 불합격으로 잡는다).

| 기둥 | 내용 |
| --- | --- |
| 제품 | 타비스포츠 양말·보호대·인솔이 엄지 움직임을 어떻게 돕는지 (제품 pitch 는 이 기둥에서만) |
| 이론 | 엄지-발바닥-무릎-골반으로 이어지는 몸의 원리 |
| 운동법 | 엄지 누르기·발가락 힘·턴/스텝 드릴처럼 바로 해 볼 수 있는 동작 |
| 팀 | 한마음FC 같은 실제 팀 장면·이야기 |

- 명언 감성(위로·응원)과 얕은 운동 상식을 섞지 않는다. 한 편은 한 기둥·한 메시지만 다룬다.
- 모르는 운동 팁을 지어내지 않는다. 출처를 확인할 수 없는 운동법·수치·연구·효과는 쓰지 않는다.

## 2. 구조·톤

- **4컷 고정**: ①상황(0~3초, 사소한 1초 공감 POV) → ②원인 한 문장 → ③행동 하나 + 수치 하나 → ④결과 한 문장. 15~20초.
- **톤**: `사소한 1초 공감(POV) + 3초 체감 원리 + 대화체 존댓말 구어 통일`(`~해요/~하세요`).
  소리 내어 읽어 어색하면 다시 쓰고, 한 자막에는 한 가지만 말한다.
- 수치는 근거가 있을 때만. 지어낸 체험담·병원·수술 이야기 금지.
- **영상-자막 일치 게이트**: 컷마다 '화면에 보이는 것 = 자막이 말하는 것'. 제목·상단 제목에 있는 낱말은 1컷 화면에 있어야 한다.
- 마케팅 연결은 정보를 먼저 주고 마지막에 조용한 한 줄로만 한다.

### 과장·공포 표현 금지 (`content_rules.EXAGGERATION_PATTERNS`)

`찢어진다`, `날아간다`, `무너진다`, `부러진다`, `터진다`, `끊어진다`, `박살` — 몸에 벌어지는 일을
단정하고 겁주는 말을 쓰지 않는다. `무너지지 않게`, `찢어지지 않게` 같은 부정형 안내는 통과한다.

### 금지어 0건 (`content_rules.BANNED_WORDS`)

`치료`, `완치`, `자세교정`, `교정`, `밸런스`, `균형`, `안정성`, `부상 예방`, `기어`(+ 영문 `\bgear\b`).
제목·캡션·설명·자막·해시태그·태그 어디에도 쓰지 않는다.

## 3. 타비스포츠 타비 양말 실물 스펙 (실물 사진 v5-01~v5-04 기준)

| 부위 | 스펙 |
| --- | --- |
| 발가락 | **1:4 타비 분리** — 엄지발가락 하나만 분리, 나머지 네 발가락은 한 칸 (오지양말 아님) |
| 발등 | 3중 곡선 아치 심볼(곡선 3겹) |
| 발목 로고 | **발목 커프 하단 뒷면(back ankle cuff)에 가로 방향 `UM SPORTS` 자수 — `O`가 태극(빨강/파랑) 마크** |
| 앞 발목 | 빈칸 |
| 바닥 | 4구역 유광 블랙 실리콘 도트 그립, 바닥에는 로고 없음 |
| 색상 | 블랙·화이트 |

**금지된 오기**: 구름이 v3 템플릿의 `UM SPORTS vertical on back calf`(종아리 뒷면 세로 각인).
실제는 발목 커프의 가로 자수다. 프롬프트에 이 오기가 있으면 `content_standard_v3.sock_prompt_problems` 가 잡는다.

## 4. 컷별 프레이밍

- **1컷**: 로우 앵글 실물 클로즈업(low-angle real product close-up) — 타비 분리·발등 아치 심볼·발목 커프 `UM SPORTS`·바닥 실리콘 도트가 보이게.
- **동작 컷(2컷~)**: 허리 아래(waist-down) 기본, 필요하면 전신(full body). 발과 양말이 항상 화면 안에.
  전신 와이드만 고집하지 않는다.

## 5. 영상 생성이 막힐 때의 폴백

1. AI 영상
2. 고화질 실사 사진(실물 v5-01~v5-04)
3. 카드뉴스(4컷 정지 카드)

발가락 5개 변형·오지양말·로고 위치 틀림·축구화 앞코 갈라짐·손발 뒤틀림처럼 AI 영상이 부자연스럽거나
생성이 막히면 **억지로 AI 영상을 뽑지 않는다.** 폴백으로 바꿔도 컷 자막·4컷 구조·금지어 0건 규칙은 그대로다.

## 6. 컷별 프롬프트 템플릿

`content_standard_v3.build_cut_prompt(cut_no, subtitle, action, tool=..., seed=..., date=...)` 가 만든다.

```text
[Shot] vertical 9:16, low-angle real product close-up, camera at floor level looking slightly up
[Subject] Korean amateur futsal player wearing black tabi socks — 1:4 tabi split (big toe separated only),
3-curve arch symbol on instep, horizontal 'UM SPORTS' embroidery on back ankle cuff bottom with
'O' as red-and-blue taegeuk mark, glossy black silicone grip dots on 4 sole zones, blank front ankle,
no logo on sole, NO five-toe socks, NO vertical logo on back calf
[Action] {이 컷의 동작 하나}
[Camera] slow low-angle push-in, product stays sharp, never crop the toes out of frame
[Negative] five-toe socks, five separated toes, vertical logo on back calf, logo on sole,
deformed feet, extra toes, split cleat toe, twisted hands, text, watermark, cartoon, plastic skin
[Meta] tool=...; seed=...; date=...; script line this cut must match: "{자막 원문}"
```

2컷~: `[Shot]` 이 `waist-down medium shot, waist and below, feet always in frame`,
`[Camera]` 가 `locked-off or slow pan, feet always in frame, no close-up crop that hides the sock`.

## 7. 지정 대본 큐(`shorts_queue/*.json`)의 v3 선택 키

| 키 | 내용 |
| --- | --- |
| `pillar` | `제품`·`이론`·`운동법`·`팀` 중 하나. 다른 값이면 불합격 |
| `axis_link` | 엄지 축 연결 문장 한 줄 |
| `cuts[i].prompt` | 그 컷의 생성 프롬프트. 양말 로고를 종아리 세로로 적었으면 불합격 |
| `cuts[i].framing` | 프레이밍 메모(예: `low-angle close-up`, `waist-down`) |

세 키는 아직 없어도 경고만 남기고 발행한다(문장을 고치지 않는 기존 원칙 유지).
값을 넣은 회차부터 검사기(`make_short.gureum_cut_problems`)가 검사한다.

```json
{
  "pillar": "제품",
  "axis_link": "엄지가 바닥을 잡아야 풋살 턴에서 발이 밀리지 않는다",
  "cuts": [
    {"text": "턴할 때, 발이 자꾸 밀릴 때", "framing": "low-angle close-up",
     "prompt": "[Shot] vertical 9:16, low-angle real product close-up ..."}
  ]
}
```

## 8. 검사기 연결

- `make_short.py`: 대본 생성 프롬프트(M·B·A·Q)에 `THUMBS_AXIS_RULE`·`EXAGGERATION_RULE` 을 넣는다.
  `gureum_cut_problems`·`practical_cut_check`·`action_check`·`ai_quote_check`·`lean_quote_check` 가
  금지어와 과장·공포 표현, 영문 브랜드 표기(`content_standard_v3.brand_spelling_problems`)를 불합격으로 잡고,
  `main()` 발행 게이트에서 한 번 더 막는다(`[Gate]`).
- `scripts/check_short.py`: 발행 전 검사에 `[7] 금지어·과장 표현` 항목을 추가했다.
  대본 json의 제목·캡션·설명·훅·태그·자막에서 `content_rules.find_banned_words`·`find_exaggerations`·
  `content_standard_v3.brand_spelling_problems` 로 찾고, 하나라도 있으면 불합격(발행 중단)이다.
