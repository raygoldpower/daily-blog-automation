"""Search Console URL 검사(조회) 스크립트.

중요: 이 스크립트는 색인을 "요청"하지 않습니다.
Google Search Console의 URL Inspection API
(``urlInspection/index:inspect``)는 특정 URL의 현재 색인 상태를
"조회(검사)"만 하는 읽기 전용 API입니다. 색인 생성/재크롤링을 요청하는
API가 아니므로, 결과는 ``verdict``/``coverageState`` 같은 상태 값으로만
돌아옵니다.

파일 이름(``request_indexing.py``)과 결과 파일(``indexed_urls.json``)은
기존 GitHub Actions 워크플로와의 호환을 위해 그대로 두었지만, 실제 동작은
"블로그 글 URL의 색인 상태를 하루 200개씩 조회해서 기록"하는 것입니다.
"""

import os
import requests
import time
import json

import publish_gate
import indexing_api
from datetime import datetime, timedelta, timezone

GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "")
GOOGLE_REFRESH_TOKEN = os.environ.get("GOOGLE_REFRESH_TOKEN", "")
BLOG_ID = "4393162034375416055"
SITE_URL = "https://curiousmantor.blogspot.com"

# 워크플로는 매시간 돌고, 이 시각(한국시간)이 지난 뒤 오늘 처음 도는 실행만 조회한다.
INDEX_TARGET = os.environ.get("INDEX_TARGET", "11:00")
INDEX_STATE = os.environ.get("INDEX_STATE", "assets/index_run_state.json")
INDEX_STATE_KEY = "index_run"
FORCE = publish_gate.force_from_env()

# URL Inspection API 일일 한도(속성당 2,000건)를 넘지 않도록 한 번에 조회할 개수
BATCH_SIZE = 200


def get_access_token():
    print("[인증] Google Access Token 발급 중...")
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
        raise Exception("토큰 발급 실패: " + response.text)
    print("[인증] 완료!")
    return response.json()["access_token"]


def get_all_post_urls(access_token):
    """블로그 전체 글 URL 수집"""
    urls = []
    page_token = None
    url = "https://www.googleapis.com/blogger/v3/blogs/" + BLOG_ID + "/posts"

    while True:
        params = {
            "maxResults": 500,
            "fields": "items(url),nextPageToken",
            "status": "live"
        }
        if page_token:
            params["pageToken"] = page_token

        response = requests.get(
            url,
            headers={"Authorization": "Bearer " + access_token},
            params=params,
            timeout=30
        )

        if response.status_code != 200:
            print("[오류] 글 목록 가져오기 실패: " + response.text[:200])
            break

        data = response.json()
        items = data.get("items", [])
        for item in items:
            post_url = item.get("url", "")
            if post_url:
                urls.append(post_url)

        print("[수집] 총 " + str(len(urls)) + "개 URL 수집됨...")

        page_token = data.get("nextPageToken")
        if not page_token:
            break
        time.sleep(0.5)

    return urls


def inspect_index_status(access_token, post_url):
    """URL Inspection API로 색인 상태를 '조회'한다 (색인 요청 아님).

    Returns:
        (status_code, response_json)
    """
    response = requests.post(
        "https://searchconsole.googleapis.com/v1/urlInspection/index:inspect",
        headers={
            "Authorization": "Bearer " + access_token,
            "Content-Type": "application/json"
        },
        json={
            "inspectionUrl": post_url,
            "siteUrl": SITE_URL + "/"
        },
        timeout=15
    )
    result = response.json() if response.content else {}
    return response.status_code, result


def load_done_urls():
    """이미 색인 상태를 조회한 URL 목록 로드"""
    try:
        with open("indexed_urls.json", "r") as f:
            return json.load(f)
    except Exception:
        return []


def save_done_urls(urls):
    """조회 완료 URL 저장 (파일명은 기존 워크플로 호환용)"""
    try:
        with open("indexed_urls.json", "w") as f:
            json.dump(urls, f, ensure_ascii=False)
    except Exception as e:
        print("[저장 오류] " + str(e))


def main():
    print("=" * 60)
    print("Search Console 색인 상태 조회 스크립트")
    print("(URL Inspection API - 색인 '요청'이 아니라 상태 '조회'입니다)")
    print("블로그1: curiousmantor.blogspot.com")
    print("=" * 60)

    # 매시간 워크플로 중 11:00 KST 이후 오늘 처음 도는 실행만 하루 200개를 조회한다
    # (URL Inspection API 한도는 속성당 하루 2,000건).
    if not publish_gate.apply_gate(
            INDEX_TARGET,
            published_today=lambda: publish_gate.done_today(INDEX_STATE, INDEX_STATE_KEY),
            force=FORCE,
            scheduled=publish_gate.is_scheduled_run(),
            label="색인 상태 조회",
            publish_word="조회"):
        print("[게이트] 이번 실행은 색인 상태를 조회하지 않습니다 - 다음 실행에서 확인합니다")
        return

    access_token = get_access_token()

    print("\n[1단계] 전체 글 URL 수집 중...")
    all_urls = get_all_post_urls(access_token)
    print("[완료] 총 " + str(len(all_urls)) + "개 URL 발견\n")

    done_urls = load_done_urls()
    try:
        status_map = json.load(open("assets/index_status.json", encoding="utf-8"))
    except Exception:
        status_map = {}
    cutoff = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
    pending_urls = [u for u in all_urls if u not in done_urls
                    or (status_map.get(u, {}).get("verdict") != "PASS"
                        and status_map.get(u, {}).get("last_checked", "") < cutoff)]
    print("[대기] 아직 상태를 조회하지 않은 URL: " + str(len(pending_urls)) + "개")
    print("[완료] 이미 조회한 URL: " + str(len(done_urls)) + "개\n")

    if not pending_urls:
        print("모든 글의 색인 상태를 한 번 이상 조회했습니다. 더 볼 URL이 없어요.")
        publish_gate.mark_done(INDEX_STATE, INDEX_STATE_KEY, extra={"result": "no-pending"})
        return

    batch = pending_urls[:BATCH_SIZE]
    print("[시작] 이번 실행에서 조회할 URL: " + str(len(batch)) + "개\n")

    inspected = 0
    failed = 0
    newly_done = list(done_urls)
    indexed_count = 0

    for i, url in enumerate(batch):
        if i > 0 and i % 50 == 0:
            print("\n[토큰 갱신] 재발급 중...")
            access_token = get_access_token()

        status_code, result = inspect_index_status(access_token, url)

        if status_code == 200:
            status = result.get("inspectionResult", {}).get("indexStatusResult", {})
            verdict = status.get("verdict", "") or "-"
            coverage = status.get("coverageState", "") or "-"
            inspected += 1
            if verdict == "PASS":
                indexed_count += 1
            if url not in newly_done:
                newly_done.append(url)
            prev = status_map.get(url, {})
            status_map[url] = {"verdict": verdict, "coverage": coverage,
                               "last_checked": datetime.now(timezone.utc).isoformat(),
                               "attempts": prev.get("attempts", 0) + 1}
            if verdict != "PASS":
                indexing_api.request_google_indexing(url, tag="[recheck]")
            print("[조회] " + str(i + 1) + "/" + str(len(batch)) + " | 색인상태: " + verdict
                  + " | " + coverage + " | " + url[-55:])
        else:
            failed += 1
            error_msg = str(result)[:100] if result else str(status_code)
            print("[실패] " + str(i + 1) + "/" + str(len(batch)) + " | " + error_msg)

        save_done_urls(newly_done)
        os.makedirs("assets", exist_ok=True)
        json.dump(status_map, open("assets/index_status.json", "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
        time.sleep(1)  # API 한도 초과 방지

    print("\n" + "=" * 60)
    print("색인 상태 조회 완료 (색인 요청을 보낸 것이 아닙니다)")
    print("조회 성공: " + str(inspected) + "개 (그중 색인됨 판정: " + str(indexed_count) + "개) / 실패: " + str(failed) + "개")
    print("남은 URL: " + str(len(pending_urls) - len(batch)) + "개 (다음 실행에서 자동 처리)")
    print("=" * 60)
    publish_gate.mark_done(INDEX_STATE, INDEX_STATE_KEY,
                           extra={"result": "batch", "inspected": inspected,
                                  "failed": failed, "batch_size": len(batch)})


if __name__ == "__main__":
    main()
