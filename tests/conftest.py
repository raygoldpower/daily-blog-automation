"""테스트 전역 설정 — 지정 대본 큐는 기본으로 끈다.

`shorts_queue/` 에 오늘 날짜 파일이 있으면(구름이가 매일 올린다) 기존 테스트의
`main()` 실행이 AI 대본 대신 지정 대본을 쓰게 되어 날짜에 따라 결과가 달라진다.
그래서 테스트 세션에서는 큐를 기본 '끔'으로 두고, 큐를 검사하는 테스트만
`mock.patch.dict(os.environ, {"SHORTS_GUREUM_QUEUE": "on"})` 으로 켠다.
"""

import os

os.environ["SHORTS_GUREUM_QUEUE"] = "off"
