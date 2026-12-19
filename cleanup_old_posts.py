#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
블로그1(curiousmantor)·블로그2(insaplayer) 옛 글 일괄 휴지통 이동 (일회용).

- 대상: cleanup_targets.json 에 고정된 Post ID 목록만 (블로그1 516 + 블로그2 400 = 916).
- 방법: Blogger API v3  DELETE /blogger/v3/blogs/{blogId}/posts/{postId}?useTrash=true
  (useTrash=true 라서 영구 삭제가 아니라 휴지통으로 이동. Blogger 휴지통은 약 90일 보관 후 자동 삭제)
- 속도: 호출 사이 SLEEP_SECONDS(기본 1.0초) 대기 → 초당 1회 미만(쿼터 100회/100초 안전).
- 재시도: 429/5xx/네트워크 오류는 지수 백오프(2,4,8,16,32초, Retry-After 있으면 그 값)로 최대 6회.
  401 은 액세스 토큰을 새로 받아 재시도.
- 404/410 은 "이미 휴지통/없음"으로 따로 집계(함수 재실행 시 멱등).
- 끝난 뒤 posts.list(status=live) 로 검증:
    * 삭제 대상 916개 중 아직 live 인 ID 가 0개인지
    * 보존 대상(keep)이 모두 live 인지
- DRY_RUN=true 이면 토큰 확인 + 현재 live 개수만 출력하고 삭제는 하지 않음.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

TARGETS_PATH = os.environ.get("CLEANUP_TARGETS", "cleanup_targets.json")
DRY_RUN = os.environ.get("DRY_RUN", "false").strip().lower() == "true"
SLEEP_SECONDS = float(os.environ.get("SLEEP_SECONDS", "1.0"))
MAX_ATTEMPTS = 6
API = "https://www.googleapis.com/blogger/v3"


def log(msg):
    print(msg, flush=True)


def get_access_token():
    data = urllib.parse.urlencode(
        {
            "client_id": os.environ["GOOGLE_CLIENT_ID"],
            "client_secret": os.environ["GOOGLE_CLIENT_SECRET"],
            "refresh_token": os.environ["GOOGLE_REFRESH_TOKEN"],
            "grant_type": "refresh_token",
        }
    ).encode()
    req = urllib.request.Request(
        "https://oauth2.googleapis.com/token",
        data=data,
        method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        d = json.load(r)
    if "access_token" not in d:
        raise RuntimeError("토큰 응답에 access_token 없음: %s" % str(d)[:200])
    return d["access_token"], d.get("scope", "")


def _read_error(e):
    try:
        body = e.read().decode("utf-8", "replace")
    except Exception:
        body = ""
    return body[:300].replace("\n", " ")


def _backoff_sleep(attempt, retry_after=None):
    if retry_after:
        try:
            wait = float(retry_after)
        except ValueError:
            wait = None
        if wait is not None:
            return max(1.0, min(wait, 120.0))
    return min(2 ** (attempt + 1), 60.0)


def delete_post(token_box, blog_id, post_id):
    """returns (result, detail)
    result: 'trashed' | 'already_gone' | 'error'
    """
    url = "%s/blogs/%s/posts/%s?useTrash=true" % (API, blog_id, post_id)
    last = ""
    for attempt in range(MAX_ATTEMPTS):
        req = urllib.request.Request(
            url,
            method="DELETE",
            headers={"Authorization": "Bearer " + token_box[0]},
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                code = r.status
                if code in (200, 204):
                    return "trashed", ""
                last = "HTTP %s" % code
                if attempt < MAX_ATTEMPTS - 1:
                    time.sleep(_backoff_sleep(attempt))
                    continue
                break
        except urllib.error.HTTPError as e:
            code = e.code
            body = _read_error(e)
            last = "HTTP %s %s" % (code, body)
            if code in (404, 410):
                return "already_gone", body
            if code == 401:
                try:
                    token_box[0], _ = get_access_token()
                except Exception as te:
                    last = "401 후 토큰 갱신 실패: %s" % te
                    time.sleep(_backoff_sleep(attempt))
                continue
            if code == 429 or code >= 500 or (code == 403 and ("rate" in body.lower() or "quota" in body.lower() or "limit" in body.lower())):
                wait = _backoff_sleep(attempt, e.headers.get("Retry-After") if e.headers else None)
                log("    [retry %d/%d] post %s -> HTTP %s, %.1fs 후 재시도" % (attempt + 1, MAX_ATTEMPTS, post_id, code, wait))
                time.sleep(wait)
                continue
            # 그 밖의 4xx (400, 403 권한/스코프 등) 는 재시도 무의미
            return "error", last
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last = "network %s" % e
            wait = _backoff_sleep(attempt)
            log("    [retry %d/%d] post %s -> %s, %.1fs 후 재시도" % (attempt + 1, MAX_ATTEMPTS, post_id, e, wait))
            time.sleep(wait)
            continue
    return "error", last


def list_live_ids(token_box, blog_id):
    ids = []
    page_token = None
    pages = 0
    while True:
        q = {"status": "live", "maxResults": "500", "fields": "items(id),nextPageToken"}
        if page_token:
            q["pageToken"] = page_token
        url = "%s/blogs/%s/posts?%s" % (API, blog_id, urllib.parse.urlencode(q))
        for attempt in range(MAX_ATTEMPTS):
            req = urllib.request.Request(url, headers={"Authorization": "Bearer " + token_box[0]})
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    d = json.load(r)
                break
            except urllib.error.HTTPError as e:
                if e.code == 401 and attempt < MAX_ATTEMPTS - 1:
                    token_box[0], _ = get_access_token()
                    continue
                if (e.code == 429 or e.code >= 500) and attempt < MAX_ATTEMPTS - 1:
                    time.sleep(_backoff_sleep(attempt))
                    continue
                raise
        for it in d.get("items", []) or []:
            ids.append(str(it["id"]))
        pages += 1
        page_token = d.get("nextPageToken")
        if not page_token:
            break
    return ids


def main():
    with open(TARGETS_PATH, encoding="utf-8") as f:
        targets = json.load(f)

    total_delete = 0
    for b in targets["blogs"]:
        assert len(b["delete"]) == b["expected_delete"], b["name"]
        assert len(b["keep"]) == b["expected_keep"], b["name"]
        assert not (set(b["delete"]) & set(b["keep"])), b["name"]
        assert all(str(x).isdigit() for x in b["delete"]), b["name"]
        total_delete += len(b["delete"])
    log("대상 검증 완료: 삭제(휴지통) %d건, 보존 %d건" % (total_delete, sum(b["expected_keep"] for b in targets["blogs"])))

    token_box = [None]
    token_box[0], scope = get_access_token()
    log("OAuth 액세스 토큰 발급 성공 (scope: %s)" % scope)
    if "blogger" not in scope:
        log("경고: scope 에 blogger 가 없습니다.")

    summary = {"dry_run": DRY_RUN, "started_at": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()), "blogs": []}

    if DRY_RUN:
        for b in targets["blogs"]:
            live = list_live_ids(token_box, b["blog_id"])
            log("[DRY RUN] %s live 글 %d개 (예상 전체 %d)" % (b["name"], len(live), b["expected_delete"] + b["expected_keep"]))
            summary["blogs"].append({"name": b["name"], "live_now": len(live)})
        summary["finished_at"] = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())
        log("CLEANUP_SUMMARY_JSON=" + json.dumps(summary, ensure_ascii=False))
        return 0

    total_errors = 0
    for b in targets["blogs"]:
        name, blog_id = b["name"], b["blog_id"]
        delete_ids = [str(x) for x in b["delete"]]
        stats = {"name": name, "blog_id": blog_id, "target": len(delete_ids), "trashed": 0, "already_gone": 0, "error": 0, "errors": []}
        t0 = time.time()
        log("=== %s (%s): 휴지통 이동 시작 %d건, %.1f초 간격 ===" % (name, blog_id, len(delete_ids), SLEEP_SECONDS))
        for i, pid in enumerate(delete_ids, 1):
            result, detail = delete_post(token_box, blog_id, pid)
            if result == "trashed":
                stats["trashed"] += 1
            elif result == "already_gone":
                stats["already_gone"] += 1
            else:
                stats["error"] += 1
                if len(stats["errors"]) < 50:
                    stats["errors"].append({"id": pid, "detail": detail})
                log("    [ERROR] %s post %s: %s" % (name, pid, detail))
            if i % 20 == 0 or i == len(delete_ids):
                el = time.time() - t0
                log("[%s] %d/%d trashed=%d already_gone=%d error=%d elapsed=%.1fs" % (name, i, len(delete_ids), stats["trashed"], stats["already_gone"], stats["error"], el))
                time.sleep(SLEEP_SECONDS)
            else:
                time.sleep(SLEEP_SECONDS)
        log("=== %s 완료: trashed=%d already_gone=%d error=%d (%.1fs) ===" % (name, stats["trashed"], stats["already_gone"], stats["error"], time.time() - t0))
        total_errors += stats["error"]
        summary["blogs"].append(stats)

    # ---- 검증: API 로 live 목록 조회 ----
    log("=== 검증: posts.list(status=live) ===")
    for b, st in zip(targets["blogs"], summary["blogs"]):
        try:
            live = list_live_ids(token_box, b["blog_id"])
            live_set = set(live)
            remain_removed = [pid for pid in map(str, b["delete"]) if pid in live_set]
            missing_keep = [pid for pid in map(str, b["keep"]) if pid not in live_set]
            st["verify_live_total"] = len(live)
            st["verify_removed_still_live"] = len(remain_removed)
            st["verify_removed_sample"] = remain_removed[:10]
            st["verify_keep_missing"] = len(missing_keep)
            st["verify_keep_missing_ids"] = missing_keep[:10]
            log("[%s] live=%d, 삭제대상 중 아직 live=%d, 보존대상 중 live 아님=%d" % (b["name"], len(live), len(remain_removed), len(missing_keep)))
        except Exception as e:
            st["verify_error"] = str(e)
            log("[%s] 검증 오류: %s" % (b["name"], e))

    summary["finished_at"] = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())
    summary["total_trashed"] = sum(s.get("trashed", 0) for s in summary["blogs"])
    summary["total_already_gone"] = sum(s.get("already_gone", 0) for s in summary["blogs"])
    summary["total_error"] = total_errors
    log("CLEANUP_SUMMARY_JSON=" + json.dumps(summary, ensure_ascii=False))
    return 0 if total_errors == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
